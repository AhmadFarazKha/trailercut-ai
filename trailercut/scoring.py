"""Hook scoring: transparent lexicon + delivery-signal heuristics.

Every component is inspectable in the output JSON, so an editor can see
*why* a segment scored highly instead of trusting a black box. This is
a planning heuristic, not a learned model — see README limitations.
"""
from __future__ import annotations

import math
import re

from .config import TrailerConfig
from .models import Cue, Scene, ScoredSegment

ACTION = {
    "run", "running", "chase", "escape", "fight", "attack", "crash",
    "explode", "explosion", "fire", "shoot", "jump", "fall", "break",
    "smash", "grab", "hide", "hunt", "kill", "die", "dead", "danger",
    "alarm", "siren", "storm", "flood", "burn", "shatter", "race",
    "scream", "shout", "now", "hurry", "stop", "go", "move", "watch out",
}
EMOTION = {
    "love", "hate", "fear", "afraid", "terrified", "hope", "dream",
    "promise", "sorry", "forgive", "heart", "tears", "cry", "laugh",
    "believe", "trust", "betray", "betrayed", "lost", "alone", "home",
    "mother", "father", "daughter", "son", "brother", "sister",
    "never", "always", "forever", "please", "remember", "goodbye",
}
MYSTERY = {
    "secret", "truth", "lie", "lied", "hidden", "who", "why", "what",
    "impossible", "strange", "vanished", "disappeared", "shadow",
    "signal", "code", "map", "key", "door", "behind", "beneath",
    "nobody", "someone", "something", "whisper", "dark", "night",
    "mirror", "name", "wait", "listen", "look", "imagine", "mystery",
}
_WORD = re.compile(r"[a-z']+")


def _lexicon_hits(words: list[str], text_lower: str, lexicon: set[str]) -> int:
    hits = sum(1 for w in words if w in lexicon)
    hits += sum(1 for phrase in lexicon if " " in phrase and phrase in text_lower)
    return hits


def _entity_count(text: str) -> int:
    """Named-entity-ish signal: capitalised words mid-sentence."""
    tokens = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    count = 0
    for i, tok in enumerate(tokens):
        if i == 0:
            continue
        prev = tokens[i - 1]
        if tok[:1].isupper() and not prev.endswith((".", "!", "?")):
            count += 1
    return count


def score_cue(cue: Cue, source_duration_s: float,
              config: TrailerConfig) -> dict[str, float]:
    """Return normalised 0..1 components for one cue."""
    text_lower = cue.text.lower()
    words = _WORD.findall(text_lower)
    n_words = max(1, len(words))

    def lex(lexicon: set[str]) -> float:
        # Saturating: first hits matter most, keyword stuffing does not.
        return 1.0 - math.exp(-_lexicon_hits(words, text_lower, lexicon) / 2.0)

    wps = n_words / cue.duration_s if cue.duration_s > 0 else 0.0
    # Dialogue density peaks around brisk-but-clear delivery (~2.6 wps).
    density = math.exp(-((wps - 2.6) ** 2) / (2 * 1.1 ** 2))
    if n_words < 3:
        density *= 0.4  # one-word cues rarely carry a trailer beat alone

    punct = min(1.0, 0.55 * cue.text.count("?") + 0.55 * cue.text.count("!")
                + 0.25 * cue.text.count("...") + 0.15 * cue.text.count("—"))
    entities = min(1.0, _entity_count(cue.text) / 2.0)
    rel = cue.start_s / source_duration_s if source_duration_s > 0 else 0.0
    # Narrative-arc prior: stakes rise toward the third act.
    position = 0.35 + 0.65 * math.sin(math.pi * min(1.0, rel * 0.92)) ** 1.2 \
        if rel < 0.9 else 0.55
    return {
        "action": lex(ACTION),
        "emotion": lex(EMOTION),
        "mystery": lex(MYSTERY),
        "density": density,
        "punctuation": punct,
        "entities": entities,
        "position": min(1.0, position),
    }


def score_segments(cues: list[Cue], scenes: list[Scene] | None,
                   config: TrailerConfig) -> list[ScoredSegment]:
    """Score every cue and propose a clamped cut window around it."""
    if not cues:
        return []
    source_duration = max(c.end_s for c in cues)
    spoiler_start = source_duration * (1.0 - config.spoiler_fraction)
    weights = config.normalised_weights
    segments: list[ScoredSegment] = []
    for cue in cues:
        components = score_cue(cue, source_duration, config)
        # Calibrated editorial scale: raw weighted evidence saturates
        # smoothly toward 100 instead of clustering in the 30-55 band.
        raw = sum(weights[k] * components[k] for k in weights)
        hook = 100.0 * (1.0 - math.exp(-2.2 * raw))
        start = max(0.0, cue.start_s - config.pad_s)
        end = cue.end_s + config.pad_s
        if end - start < config.min_cut_s:
            extra = (config.min_cut_s - (end - start)) / 2
            start = max(0.0, start - extra)
            end = start + config.min_cut_s
        if end - start > config.max_cut_s:
            mid = (start + end) / 2
            start, end = mid - config.max_cut_s / 2, mid + config.max_cut_s / 2
        scene_id = next((s.scene_id for s in (scenes or [])
                         if s.contains(cue.start_s)), None)
        segments.append(ScoredSegment(
            cue_index=cue.index, start_s=round(start, 3), end_s=round(end, 3),
            text=cue.text, speaker=cue.speaker, scene_id=scene_id,
            hook_score=hook, components=components,
            spoiler=cue.start_s >= spoiler_start,
        ))
    return segments
