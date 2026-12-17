#!/usr/bin/env python3
"""Run the TrailerCut AI demo on the bundled sample film.

Produces, from real output only:
  outputs/trailer_plan.json, cut_list.edl.txt, ffmpeg_manifest.json,
  outputs/trailer_captions.srt   (via the real CLI)
  outputs/storyboard_chart.png   (hook timeline + trailer beat blocks)
  outputs/cli_output.png         (real CLI text rendered dark-theme)
  outputs/measured.json          (measured numbers from this run)

The chart/CLI images need matplotlib + Pillow; the trailercut package
itself is pure stdlib with zero runtime dependencies.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trailercut.cli import load_scenes          # noqa: E402
from trailercut.config import TrailerConfig     # noqa: E402
from trailercut.planner import build_plan       # noqa: E402
from trailercut.scoring import score_segments   # noqa: E402
from trailercut.srt import parse_srt            # noqa: E402

BEAT_COLOURS = {
    "cold_open": "#F43F5E", "setup": "#38BDF8", "escalation": "#F59E0B",
    "climax_tease": "#A78BFA", "title_card": "#E2E8F0",
}


def run_cli() -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "trailercut", "plan",
         "--srt", "examples/glass_meridian_transcript.srt",
         "--scenes", "examples/glass_meridian_scenes.json",
         "--config", "examples/policy.json",
         "--title", "The Glass Meridian",
         "--source", "glass_meridian.mp4",
         "--out-dir", "outputs"],
        cwd=ROOT, capture_output=True, text=True, check=True)
    return proc.stdout


def storyboard_chart(segments, plan, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    selected = {c.cue_index: c.beat for c in plan.cuts if c.cue_index}
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(13, 7.2), gridspec_kw={"height_ratios": [3, 1.15]})
    fig.patch.set_facecolor("#0B1226")

    spoiler_start = plan.source_duration_s * 0.90 / 60
    ax1.axvspan(spoiler_start, plan.source_duration_s / 60,
                color="#F43F5E", alpha=0.13)
    ax1.text(spoiler_start + 0.04, 88, "spoiler guard\n(final 10%)",
             color="#FDA4AF", fontsize=9, va="top")
    for seg in segments:
        beat = selected.get(seg.cue_index)
        colour = BEAT_COLOURS[beat] if beat else "#475569"
        ax1.bar(seg.start_s / 60, seg.hook_score, width=0.11,
                color=colour, alpha=0.95 if beat else 0.55)
    ax1.set_facecolor("#0B1226")
    ax1.set_xlim(0, plan.source_duration_s / 60)
    ax1.set_ylim(0, 95)
    ax1.set_xlabel("source time (minutes)", color="#CBD5E1")
    ax1.set_ylabel("hook score / 100", color="#CBD5E1")
    ax1.set_title("TrailerCut AI — hook scores across the 10-minute sample "
                  "film; coloured bars are selected trailer cuts",
                  color="#F8FAFC", fontsize=12.5, loc="left")
    ax1.tick_params(colors="#94A3B8")
    for spine in ax1.spines.values():
        spine.set_color("#334155")
    ax1.grid(axis="y", color="#1E293B", linewidth=0.7)
    ax1.legend(handles=[Patch(color=c, label=b.replace("_", " "))
                        for b, c in BEAT_COLOURS.items()],
               loc="upper left", fontsize=9, facecolor="#111C38",
               labelcolor="#E2E8F0", framealpha=0.95)

    for cut in plan.cuts:
        ax2.barh(0, cut.duration_s, left=cut.trailer_start_s,
                 color=BEAT_COLOURS[cut.beat], edgecolor="#0B1226")
        label = cut.beat.replace("_", "\n") if cut.duration_s >= 5 else ""
        ax2.text(cut.trailer_start_s + cut.duration_s / 2, 0, label,
                 ha="center", va="center", fontsize=8, color="#0B1226",
                 fontweight="bold")
    ax2.set_facecolor("#0B1226")
    ax2.set_xlim(0, plan.trailer_duration_s)
    ax2.set_ylim(-0.6, 0.6)
    ax2.set_yticks([])
    ax2.set_xlabel("trailer timeline (seconds) — cold open to title card",
                   color="#CBD5E1")
    ax2.tick_params(colors="#94A3B8")
    for spine in ax2.spines.values():
        spine.set_color("#334155")
    fig.tight_layout()
    fig.savefig(path, dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)


def cli_screenshot(cli_text: str, path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    lines = ["$ python -m trailercut plan --srt examples/glass_meridian_transcript.srt \\",
             "    --scenes examples/glass_meridian_scenes.json --config examples/policy.json \\",
             '    --title "The Glass Meridian" --out-dir outputs', ""]
    lines += cli_text.rstrip().split("\n")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 21)
    bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 21)
    width = max(int(font.getlength(ln)) for ln in lines) + 56
    height = 44 + len(lines) * 30 + 28
    img = Image.new("RGB", (width, height), (8, 12, 28))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, width - 6, height - 6], 16,
                        outline=(56, 189, 248), width=2)
    for i, colour in enumerate([(244, 63, 94), (245, 158, 11), (52, 211, 153)]):
        d.ellipse([26 + i * 34, 22, 44 + i * 34, 40], fill=colour)
    y = 56
    for idx, ln in enumerate(lines):
        colour = (125, 211, 252) if idx < 3 else (226, 232, 240)
        if ln.startswith("TrailerCut AI"):
            colour = (248, 250, 252)
        d.text((28, y), ln, font=bold if ln.startswith("TrailerCut") else font,
               fill=colour)
        y += 30
    img.save(path)


def main() -> int:
    outputs = ROOT / "outputs"
    outputs.mkdir(exist_ok=True)
    cli_text = run_cli()
    print(cli_text)

    cues = parse_srt((ROOT / "examples/glass_meridian_transcript.srt")
                     .read_text(encoding="utf-8"))
    scenes = load_scenes(ROOT / "examples/glass_meridian_scenes.json")
    config = TrailerConfig.from_json_file(ROOT / "examples/policy.json")
    start = time.perf_counter()
    segments = score_segments(cues, scenes, config)
    plan = build_plan(segments, config, title="The Glass Meridian")
    runtime_ms = (time.perf_counter() - start) * 1000

    storyboard_chart(segments, plan, outputs / "storyboard_chart.png")
    cli_screenshot(cli_text, outputs / "cli_output.png")

    dialogue_cuts = [c for c in plan.cuts if c.cue_index is not None]
    measured = {
        "sample": "The Glass Meridian (original fictional film transcript)",
        "transcript_cues": len(cues),
        "scenes": len(scenes),
        "source_duration_s": round(plan.source_duration_s, 1),
        "target_trailer_s": config.target_duration_s,
        "trailer_duration_s": round(plan.trailer_duration_s, 1),
        "dialogue_cuts": len(dialogue_cuts),
        "total_cuts_incl_title_card": len(plan.cuts),
        "beats": [c.beat for c in plan.cuts],
        "mean_hook_score": round(plan.mean_hook_score, 1),
        "top_hook_score": round(max(s.hook_score for s in segments
                                    if not s.spoiler), 1),
        "spoiler_segments_excluded": plan.excluded_spoilers,
        "compression_ratio": round(
            plan.source_duration_s / plan.trailer_duration_s, 1),
        "plan_runtime_ms": round(runtime_ms, 2),
        "runtime_dependencies": 0,
    }
    (outputs / "measured.json").write_text(
        json.dumps(measured, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(measured, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
