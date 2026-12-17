"""SRT parsing and timestamp helpers."""
from __future__ import annotations

import re

from .models import Cue

_TS = re.compile(
    r"(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{1,3}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_TAG = re.compile(r"<[^>]+>")
_SPEAKER = re.compile(r"^([A-Z][A-Z0-9 .'-]{1,30}):\s*(.+)$", re.S)


def _to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000.0


def format_timestamp(seconds: float) -> str:
    """Format seconds as an SRT timestamp HH:MM:SS,mmm."""
    if seconds < 0:
        raise ValueError("timestamp cannot be negative")
    total_ms = int(round(seconds * 1000))
    ms, rem = total_ms % 1000, total_ms // 1000
    s, rem = rem % 60, rem // 60
    m, h = rem % 60, rem // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_clock(seconds: float) -> str:
    """Short MM:SS clock for reports and EDLs."""
    total = int(round(seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def parse_srt(text: str) -> list[Cue]:
    """Parse SRT content into cues.

    Tolerates BOMs, CRLF, missing numeric indices, HTML-style tags and
    ``SPEAKER:`` prefixes. Blocks without a valid timing line are
    skipped rather than crashing the whole parse; cues with
    end <= start are dropped as corrupt.
    """
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        timing_at = next((i for i, ln in enumerate(lines) if _TS.search(ln)), None)
        if timing_at is None:
            continue
        m = _TS.search(lines[timing_at])
        assert m is not None
        start = _to_seconds(*m.groups()[:4])
        end = _to_seconds(*m.groups()[4:])
        if end <= start:
            continue
        raw = " ".join(lines[timing_at + 1:])
        raw = _TAG.sub("", raw).strip()
        raw = re.sub(r"\s+", " ", raw)
        if not raw:
            continue
        speaker = None
        sm = _SPEAKER.match(raw)
        if sm and sm.group(1).strip().isupper():
            speaker = sm.group(1).strip().title()
            raw = sm.group(2).strip()
        cues.append(Cue(index=len(cues) + 1, start_s=start, end_s=end,
                        text=raw, speaker=speaker))
    cues.sort(key=lambda c: c.start_s)
    for i, cue in enumerate(cues, 1):
        cue.index = i
    return cues


def render_srt(cues: list[tuple[float, float, str]]) -> str:
    """Render (start, end, text) triples as SRT content."""
    blocks = []
    for i, (start, end, text) in enumerate(cues, 1):
        blocks.append(
            f"{i}\n{format_timestamp(start)} --> {format_timestamp(end)}\n{text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")
