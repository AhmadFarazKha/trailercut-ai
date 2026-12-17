"""Core data models for TrailerCut AI (pure stdlib dataclasses)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Cue:
    """One subtitle cue from an SRT transcript."""

    index: int
    start_s: float
    end_s: float
    text: str
    speaker: str | None = None

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end_s - self.start_s)

    @property
    def words(self) -> list[str]:
        return self.text.split()


@dataclass
class Scene:
    """One scene from the optional scene list."""

    scene_id: str
    title: str
    start_s: float
    end_s: float
    location: str = ""
    description: str = ""

    def contains(self, t: float) -> bool:
        return self.start_s <= t < self.end_s


@dataclass
class ScoredSegment:
    """A cue scored as a potential trailer cut."""

    cue_index: int
    start_s: float          # proposed cut start in source time
    end_s: float            # proposed cut end in source time
    text: str
    speaker: str | None
    scene_id: str | None
    hook_score: float       # 0..100
    components: dict[str, float] = field(default_factory=dict)
    spoiler: bool = False

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    def to_dict(self) -> dict:
        d = asdict(self)
        d["duration_s"] = round(self.duration_s, 3)
        d["hook_score"] = round(self.hook_score, 2)
        d["components"] = {k: round(v, 3) for k, v in self.components.items()}
        return d


@dataclass
class TrailerCut:
    """A selected cut placed on the trailer timeline."""

    order: int
    beat: str
    cue_index: int | None   # None for the title card
    source_start_s: float | None
    source_end_s: float | None
    trailer_start_s: float
    trailer_end_s: float
    text: str
    hook_score: float
    scene_id: str | None = None

    @property
    def duration_s(self) -> float:
        return self.trailer_end_s - self.trailer_start_s

    def to_dict(self) -> dict:
        d = asdict(self)
        d["duration_s"] = round(self.duration_s, 3)
        d["hook_score"] = round(self.hook_score, 2)
        return d


@dataclass
class TrailerPlan:
    title: str
    target_duration_s: float
    source_duration_s: float
    cuts: list[TrailerCut]
    excluded_spoilers: int
    config: dict = field(default_factory=dict)

    @property
    def trailer_duration_s(self) -> float:
        return self.cuts[-1].trailer_end_s if self.cuts else 0.0

    @property
    def mean_hook_score(self) -> float:
        scored = [c.hook_score for c in self.cuts if c.cue_index is not None]
        return sum(scored) / len(scored) if scored else 0.0

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "target_duration_s": self.target_duration_s,
            "trailer_duration_s": round(self.trailer_duration_s, 3),
            "source_duration_s": round(self.source_duration_s, 3),
            "compression_ratio": round(
                self.source_duration_s / self.trailer_duration_s, 2
            ) if self.trailer_duration_s else None,
            "mean_hook_score": round(self.mean_hook_score, 2),
            "excluded_spoiler_segments": self.excluded_spoilers,
            "config": self.config,
            "cuts": [c.to_dict() for c in self.cuts],
        }
