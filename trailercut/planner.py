"""Beat-sheet assembly: cold open -> setup -> escalation -> climax -> title.

Selection is greedy by hook score adjusted for each beat's preferred
position in the source, with hard non-overlap in source time and a
spoiler guard over the final reveal zone. Greedy is deliberate: it is
deterministic, fast, and every choice stays explainable to an editor.
"""
from __future__ import annotations

from dataclasses import replace

from .config import TrailerConfig
from .models import ScoredSegment, TrailerCut, TrailerPlan

# beat -> (share of dialogue budget, preferred source-position window)
BEATS: list[tuple[str, float, tuple[float, float]]] = [
    ("cold_open", 0.16, (0.00, 0.90)),
    ("setup", 0.26, (0.00, 0.40)),
    ("escalation", 0.30, (0.30, 0.80)),
    ("climax_tease", 0.28, (0.55, 0.92)),
]


def _position_fit(rel_pos: float, window: tuple[float, float]) -> float:
    lo, hi = window
    if lo <= rel_pos <= hi:
        return 1.0
    distance = lo - rel_pos if rel_pos < lo else rel_pos - hi
    return max(0.15, 1.0 - 2.2 * distance)


def _overlaps(seg: ScoredSegment, chosen: list[ScoredSegment]) -> bool:
    return any(seg.start_s < c.end_s and c.start_s < seg.end_s for c in chosen)


def build_plan(segments: list[ScoredSegment], config: TrailerConfig,
               title: str = "Untitled") -> TrailerPlan:
    if not segments:
        raise ValueError("no segments to plan from (empty transcript?)")
    source_duration = max(s.end_s for s in segments)
    eligible = [s for s in segments if config.allow_spoilers or not s.spoiler]
    excluded = len(segments) - len(eligible)
    if not eligible:
        raise ValueError("spoiler guard excluded every segment; "
                         "set allow_spoilers or lower spoiler_fraction")

    dialogue_budget = config.target_duration_s - config.title_card_s
    # Quality floor: never pad a trailer with weak lines just to hit
    # the target duration — a slightly short, strong cut wins.
    hook_floor = 0.72 * max(s.hook_score for s in eligible)
    chosen: list[tuple[str, ScoredSegment]] = []
    chosen_segs: list[ScoredSegment] = []
    spent = 0.0

    for beat, share, window in BEATS:
        beat_budget = dialogue_budget * share
        beat_spent = 0.0
        ranked = sorted(
            eligible,
            key=lambda s: s.hook_score * _position_fit(
                s.start_s / source_duration if source_duration else 0.0, window),
            reverse=True,
        )
        for seg in ranked:
            if beat_spent >= beat_budget or spent + seg.duration_s > dialogue_budget:
                continue
            if beat_spent and beat_spent + seg.duration_s > beat_budget + 1.0:
                continue  # keep beats tight; top-up pass fills leftover
            if _overlaps(seg, chosen_segs) or seg.hook_score < hook_floor:
                continue
            # Cold open must be a genuine hook, not filler.
            if beat == "cold_open" and chosen:
                break
            chosen.append((beat, seg))
            chosen_segs.append(seg)
            beat_spent += seg.duration_s
            spent += seg.duration_s

    # Top up any leftover budget with the best remaining hooks so the
    # trailer lands close to target instead of stopping short.
    for seg in sorted(eligible, key=lambda s: s.hook_score, reverse=True):
        remaining = dialogue_budget - spent
        if remaining < config.min_cut_s:
            break
        if seg.duration_s > remaining:
            # Editorial trim: shorten the final strong cut to land
            # exactly on target instead of dropping it entirely.
            seg = replace(seg, end_s=round(seg.start_s + remaining, 3))
        if _overlaps(seg, chosen_segs) or seg.hook_score < hook_floor:
            continue
        beat = "escalation" if seg.start_s / source_duration < 0.75 \
            else "climax_tease"
        chosen.append((beat, seg))
        chosen_segs.append(seg)
        spent += seg.duration_s

    # Order: beat order first; within a beat, source order (story logic),
    # except the cold open which always leads.
    beat_order = {name: i for i, (name, _, _) in enumerate(BEATS)}
    chosen.sort(key=lambda bs: (beat_order[bs[0]], bs[1].start_s))

    cuts: list[TrailerCut] = []
    t = 0.0
    for i, (beat, seg) in enumerate(chosen, 1):
        cuts.append(TrailerCut(
            order=i, beat=beat, cue_index=seg.cue_index,
            source_start_s=seg.start_s, source_end_s=seg.end_s,
            trailer_start_s=round(t, 3),
            trailer_end_s=round(t + seg.duration_s, 3),
            text=seg.text, hook_score=seg.hook_score, scene_id=seg.scene_id,
        ))
        t += seg.duration_s
    if config.title_card_s > 0:
        cuts.append(TrailerCut(
            order=len(cuts) + 1, beat="title_card", cue_index=None,
            source_start_s=None, source_end_s=None,
            trailer_start_s=round(t, 3),
            trailer_end_s=round(t + config.title_card_s, 3),
            text=title, hook_score=0.0,
        ))
    return TrailerPlan(
        title=title, target_duration_s=config.target_duration_s,
        source_duration_s=source_duration, cuts=cuts,
        excluded_spoilers=excluded, config=config.to_dict(),
    )
