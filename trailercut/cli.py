"""Command-line interface: `trailercut plan` and `trailercut score`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import TrailerConfig
from .exporters import (edl_text, ffmpeg_manifest_json, plan_json,
                        summary_lines, trailer_captions_srt)
from .models import Scene
from .planner import build_plan
from .scoring import score_segments
from .srt import format_clock, parse_srt


def load_scenes(path: str | Path | None) -> list[Scene]:
    if not path:
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    scenes = []
    for i, row in enumerate(data, 1):
        scenes.append(Scene(
            scene_id=str(row.get("scene_id", f"S{i:02d}")),
            title=str(row.get("title", "")),
            start_s=float(row["start_s"]), end_s=float(row["end_s"]),
            location=str(row.get("location", "")),
            description=str(row.get("description", "")),
        ))
    return scenes


def _load_inputs(args) -> tuple[list, list[Scene], TrailerConfig]:
    cues = parse_srt(Path(args.srt).read_text(encoding="utf-8-sig"))
    if not cues:
        raise SystemExit(f"error: no valid cues parsed from {args.srt}")
    config = (TrailerConfig.from_json_file(args.config)
              if args.config else TrailerConfig())
    if args.target is not None:
        config.target_duration_s = args.target
    if args.allow_spoilers:
        config.allow_spoilers = True
    config.validate()
    return cues, load_scenes(args.scenes), config


def cmd_plan(args) -> int:
    cues, scenes, config = _load_inputs(args)
    segments = score_segments(cues, scenes, config)
    plan = build_plan(segments, config, title=args.title)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "trailer_plan.json").write_text(plan_json(plan), encoding="utf-8")
    (out / "cut_list.edl.txt").write_text(
        edl_text(plan, source_name=args.source), encoding="utf-8")
    (out / "ffmpeg_manifest.json").write_text(
        ffmpeg_manifest_json(plan, source_name=args.source), encoding="utf-8")
    (out / "trailer_captions.srt").write_text(
        trailer_captions_srt(plan), encoding="utf-8")
    print("\n".join(summary_lines(plan)))
    print(f"\nwrote trailer_plan.json, cut_list.edl.txt, "
          f"ffmpeg_manifest.json, trailer_captions.srt -> {out}")
    return 0


def cmd_score(args) -> int:
    cues, scenes, config = _load_inputs(args)
    segments = score_segments(cues, scenes, config)
    ranked = sorted(segments, key=lambda s: s.hook_score, reverse=True)
    print(f"{'HOOK':>6}  {'AT':>6}  {'SCENE':<6}{'SPOILER':<9}LINE")
    for seg in ranked[: args.top]:
        print(f"{seg.hook_score:6.1f}  {format_clock(seg.start_s):>6}  "
              f"{(seg.scene_id or '-'):<6}{'YES' if seg.spoiler else '-':<9}"
              f"{seg.text[:76]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trailercut",
        description="Plan a trailer from a long-form transcript (SRT) "
                    "+ scene list. Plans/selects cuts and emits render "
                    "manifests; rendering stays with ffmpeg/GPU backend.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func, help_text in [
        ("plan", cmd_plan, "build a beat-sheet trailer plan + exports"),
        ("score", cmd_score, "rank transcript segments by hook score"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--srt", required=True, help="transcript .srt file")
        p.add_argument("--scenes", help="optional scenes .json file")
        p.add_argument("--config", help="optional policy/config .json file")
        p.add_argument("--target", type=float,
                       help="target trailer duration in seconds (default 60)")
        p.add_argument("--allow-spoilers", action="store_true",
                       help="allow cuts from the final reveal zone")
        p.set_defaults(func=func)
        if name == "plan":
            p.add_argument("--title", default="Untitled",
                           help="film/project title for the title card")
            p.add_argument("--source", default="source.mp4",
                           help="source video filename used in manifests")
            p.add_argument("--out-dir", default="outputs",
                           help="directory for plan exports")
        else:
            p.add_argument("--top", type=int, default=15,
                           help="how many top segments to show")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
