"""Configuration model + loader for Chaff.

All user-facing knobs live in ``config.toml``. This module parses that file
into typed dataclasses, applies safe defaults for anything omitted, and
validates the result so a bad value fails loudly instead of doing something
surprising at run time.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Raised when config.toml is missing required values or is out of range."""


def _clamp01(name: str, value: float) -> float:
    if not 0.0 <= value <= 1.0:
        raise ConfigError(f"{name} must be between 0 and 1, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class General:
    dry_run: bool = True
    seed: int = 0
    tz_offset: int = 0
    verbose: bool = True


@dataclass(frozen=True)
class Intensity:
    actions_per_hour: float = 12.0
    jitter: float = 0.6
    burstiness: float = 0.25
    noise_to_signal_ratio: float = 3.0


@dataclass(frozen=True)
class Schedule:
    active_hour_start: int = 8
    active_hour_end: int = 23
    respect_quiet_hours: bool = True
    max_actions_per_day: int = 200
    run_minutes: float = 3.0


@dataclass(frozen=True)
class Content:
    topics: list[str] = field(default_factory=lambda: ["tech", "travel", "cooking"])
    locales: list[str] = field(default_factory=lambda: ["en-US"])
    query_style: str = "mixed"
    absurdity: float = 0.15


@dataclass(frozen=True)
class Target:
    name: str
    sink: str = "dryrun"
    enabled: bool = True
    weight: float = 1.0
    output_file: str = "chaff_activity.jsonl"
    endpoint: str = ""
    allow_live: bool = False
    method: str = "POST"


@dataclass(frozen=True)
class Config:
    general: General
    intensity: Intensity
    schedule: Schedule
    content: Content
    targets: list[Target]

    # ---- construction -----------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        g = General(**_only(data.get("general", {}), General))
        it = Intensity(**_only(data.get("intensity", {}), Intensity))
        sc = Schedule(**_only(data.get("schedule", {}), Schedule))
        cn = Content(**_only(data.get("content", {}), Content))

        targets: list[Target] = []
        for raw in data.get("targets", []):
            if "name" not in raw:
                raise ConfigError("every [[targets]] needs a name")
            targets.append(Target(**_only(raw, Target)))

        cfg = cls(general=g, intensity=it, schedule=sc, content=cn, targets=targets)
        cfg.validate()
        return cfg

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        p = Path(path)
        if not p.exists():
            raise ConfigError(f"config file not found: {p}")
        with p.open("rb") as fh:
            data = tomllib.load(fh)
        return cls.from_dict(data)

    # ---- validation -------------------------------------------------------
    def validate(self) -> None:
        _clamp01("intensity.jitter", self.intensity.jitter)
        _clamp01("intensity.burstiness", self.intensity.burstiness)
        _clamp01("content.absurdity", self.content.absurdity)
        if self.intensity.actions_per_hour <= 0:
            raise ConfigError("intensity.actions_per_hour must be > 0")
        if self.intensity.noise_to_signal_ratio <= 0:
            raise ConfigError("intensity.noise_to_signal_ratio must be > 0")
        if not (0 <= self.schedule.active_hour_start <= 23):
            raise ConfigError("schedule.active_hour_start must be 0..23")
        if not (0 <= self.schedule.active_hour_end <= 24):
            raise ConfigError("schedule.active_hour_end must be 0..24")
        if self.schedule.active_hour_end <= self.schedule.active_hour_start:
            raise ConfigError("schedule.active_hour_end must be after active_hour_start")
        if self.schedule.max_actions_per_day <= 0:
            raise ConfigError("schedule.max_actions_per_day must be > 0")
        if self.schedule.run_minutes < 0:
            raise ConfigError("schedule.run_minutes must be >= 0")
        if not self.content.topics:
            raise ConfigError("content.topics must not be empty")
        if self.content.query_style not in {"search", "interest", "click", "mixed"}:
            raise ConfigError("content.query_style must be search|interest|click|mixed")
        known_sinks = {"dryrun", "file", "http"}
        for t in self.targets:
            if t.sink not in known_sinks:
                raise ConfigError(f"target {t.name!r}: unknown sink {t.sink!r}")
            if not 0.0 <= t.weight:
                raise ConfigError(f"target {t.name!r}: weight must be >= 0")

    def enabled_targets(self) -> list[Target]:
        return [t for t in self.targets if t.enabled and t.weight > 0]

    def force_dry_run(self) -> "Config":
        """Return a copy with dry-run forced on (used by --check / --dry-run)."""
        return replace(self, general=replace(self.general, dry_run=True))


def _only(raw: dict[str, Any], dc: type) -> dict[str, Any]:
    """Keep just the keys that ``dc`` accepts; reject unknown keys loudly."""
    allowed = {f.name for f in dc.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f"unknown option(s) for {dc.__name__}: {sorted(unknown)}")
    return {k: v for k, v in raw.items() if k in allowed}
