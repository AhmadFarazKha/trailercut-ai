"""Exporters: plan JSON, EDL, ffmpeg manifest (data), trailer captions.

The ffmpeg manifest is emitted as data — commands an editor or render
backend can review and run against the real source file. TrailerCut
itself never executes them and never fabricates footage.
"""
from __future__ import annotations

import json
import shlex

from .models import TrailerPlan
from .srt import format_clock, format_timestamp, render_srt


def plan_json(plan: TrailerPlan) -> str:
    return json.dumps(plan.to_dict(), indent=2, ensure_ascii=False) + "\n"


def edl_text(plan: TrailerPlan, source_name: str = "source.mp4") -> str:
    lines = [
        f"TITLE: {plan.title} — trailer cut list (TrailerCut AI)",
        f"SOURCE: {source_name}  TARGET: {plan.target_duration_s:.0f}s  "
        f"PLANNED: {plan.trailer_duration_s:.1f}s",
        "",
        f"{'#':>3}  {'BEAT':<13}{'SOURCE IN':>10}{'SOURCE OUT':>11}"
        f"{'TRAILER IN':>11}{'DUR':>6}  {'HOOK':>5}  LINE",
    ]
    for c in plan.cuts:
        src_in = format_clock(c.source_start_s) if c.source_start_s is not None else "--:--"
        src_out = format_clock(c.source_end_s) if c.source_end_s is not None else "--:--"
        lines.append(
            f"{c.order:>3}  {c.beat:<13}{src_in:>10}{src_out:>11}"
            f"{format_clock(c.trailer_start_s):>11}{c.duration_s:>5.1f}s"
            f"  {c.hook_score:>5.1f}  {c.text[:72]}"
        )
    return "\n".join(lines) + "\n"


def ffmpeg_manifest(plan: TrailerPlan, source_name: str = "source.mp4",
                    output_name: str = "trailer.mp4") -> dict:
    """Render manifest: per-cut trim commands + concat, as data."""
    cuts = []
    for c in plan.cuts:
        if c.source_start_s is None:
            cuts.append({
                "order": c.order, "beat": c.beat, "kind": "title_card",
                "duration_s": round(c.duration_s, 3), "text": c.text,
                "note": "Generate title card in the render backend "
                        "(drawtext / design tool); no source footage used.",
            })
            continue
        part = f"part_{c.order:02d}.mp4"
        cmd = (
            f"ffmpeg -y -ss {c.source_start_s:.3f} -i {shlex.quote(source_name)} "
            f"-t {c.duration_s:.3f} -c:v libx264 -c:a aac "
            f"-avoid_negative_ts make_zero {part}"
        )
        cuts.append({
            "order": c.order, "beat": c.beat, "kind": "source_cut",
            "source_start_s": c.source_start_s, "source_end_s": c.source_end_s,
            "duration_s": round(c.duration_s, 3), "output_part": part,
            "command": cmd,
        })
    parts = [c["output_part"] for c in cuts if c["kind"] == "source_cut"]
    return {
        "title": plan.title,
        "source": source_name,
        "output": output_name,
        "trailer_duration_s": round(plan.trailer_duration_s, 3),
        "note": "Commands are data for review/render backend. "
                "TrailerCut plans cuts; it does not render video.",
        "cuts": cuts,
        "concat_list": "".join(f"file '{p}'\n" for p in parts),
        "concat_command": (
            f"ffmpeg -y -f concat -safe 0 -i concat_list.txt "
            f"-c copy {shlex.quote(output_name)}"
        ),
    }


def ffmpeg_manifest_json(plan: TrailerPlan, **kw) -> str:
    return json.dumps(ffmpeg_manifest(plan, **kw), indent=2,
                      ensure_ascii=False) + "\n"


def trailer_captions_srt(plan: TrailerPlan) -> str:
    """Dialogue captions re-timed onto the trailer timeline."""
    triples = [
        (c.trailer_start_s, c.trailer_end_s, c.text)
        for c in plan.cuts if c.cue_index is not None
    ]
    return render_srt(triples)


def summary_lines(plan: TrailerPlan) -> list[str]:
    lines = [
        f"TrailerCut AI — {plan.title}",
        f"source {format_clock(plan.source_duration_s)} -> "
        f"trailer {plan.trailer_duration_s:.1f}s "
        f"(target {plan.target_duration_s:.0f}s, "
        f"{plan.source_duration_s / plan.trailer_duration_s:.1f}x compression)"
        if plan.trailer_duration_s else "empty plan",
        f"cuts {len(plan.cuts)}  mean hook {plan.mean_hook_score:.1f}/100  "
        f"spoiler segments excluded {plan.excluded_spoilers}",
        "",
    ]
    for c in plan.cuts:
        src = (f"{format_timestamp(c.source_start_s)}"
               if c.source_start_s is not None else "title card")
        lines.append(
            f"{c.order:>2}. [{c.beat:<12}] trailer {format_clock(c.trailer_start_s)}"
            f"  src {src}  {c.duration_s:.1f}s  hook {c.hook_score:5.1f}  "
            f"{c.text[:64]}"
        )
    return lines
