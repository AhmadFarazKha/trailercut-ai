"""Trailer policy/config: JSON-loadable, validated, sane defaults."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_WEIGHTS = {
    "action": 0.22,
    "emotion": 0.20,
    "mystery": 0.22,
    "density": 0.12,
    "punctuation": 0.10,
    "entities": 0.06,
    "position": 0.08,
}


@dataclass
class TrailerConfig:
    target_duration_s: float = 60.0
    min_cut_s: float = 2.5
    max_cut_s: float = 8.0
    title_card_s: float = 3.0
    spoiler_fraction: float = 0.10   # final 10% of source = reveal zone
    allow_spoilers: bool = False
    pad_s: float = 0.4               # breathing room around dialogue
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))

    def validate(self) -> "TrailerConfig":
        if self.target_duration_s <= 0:
            raise ValueError("target_duration_s must be positive")
        if not (0 < self.min_cut_s <= self.max_cut_s):
            raise ValueError("require 0 < min_cut_s <= max_cut_s")
        if self.title_card_s < 0 or self.title_card_s >= self.target_duration_s:
            raise ValueError("title_card_s must be in [0, target_duration_s)")
        if not (0.0 <= self.spoiler_fraction < 1.0):
            raise ValueError("spoiler_fraction must be in [0, 1)")
        unknown = set(self.weights) - set(DEFAULT_WEIGHTS)
        if unknown:
            raise ValueError(f"unknown scoring weights: {sorted(unknown)}")
        if any(v < 0 for v in self.weights.values()):
            raise ValueError("weights cannot be negative")
        if sum(self.weights.values()) <= 0:
            raise ValueError("weights must sum to a positive value")
        return self

    @property
    def normalised_weights(self) -> dict[str, float]:
        total = sum(self.weights.values())
        return {k: v / total for k, v in self.weights.items()}

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TrailerConfig":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        merged = dict(data)
        if "weights" in merged:
            weights = dict(DEFAULT_WEIGHTS)
            weights.update(merged["weights"])
            merged["weights"] = weights
        return cls(**merged).validate()

    @classmethod
    def from_json_file(cls, path: str | Path) -> "TrailerConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
