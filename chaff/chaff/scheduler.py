"""Timing logic: how fast to emit decoys and when to stay quiet.

A profiler that sees 200 identical-interval actions at 3am learns "this is a
bot" — which makes the noise *easier* to filter out, the opposite of what we
want. So the scheduler spreads actions out with jitter, optional burstiness,
respects a daytime activity window, and enforces a hard daily cap.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .config import Intensity, Schedule


@dataclass(frozen=True)
class Tick:
    """One scheduled emission: wait ``delay`` seconds, then act."""
    index: int
    delay: float  # seconds to sleep before this action


class Scheduler:
    def __init__(
        self,
        intensity: Intensity,
        schedule: Schedule,
        tz_offset: int = 0,
        rng: random.Random | None = None,
    ) -> None:
        self.intensity = intensity
        self.schedule = schedule
        self.tz_offset = tz_offset
        self.rng = rng or random.Random()

    # ---- timing -----------------------------------------------------------
    @property
    def mean_gap_seconds(self) -> float:
        """Average seconds between actions to hit the target hourly rate."""
        return 3600.0 / self.intensity.actions_per_hour

    def _next_gap(self) -> float:
        base = self.mean_gap_seconds
        j = self.intensity.jitter
        # Jitter multiplies the gap by a factor in [1-j, 1+j].
        factor = 1.0 + self.rng.uniform(-j, j)
        gap = base * max(0.05, factor)
        # Burstiness: occasionally collapse the gap so actions clump.
        if self.rng.random() < self.intensity.burstiness:
            gap *= self.rng.uniform(0.05, 0.35)
        return gap

    # ---- quiet hours ------------------------------------------------------
    def is_active_hour(self, local_hour: int) -> bool:
        if not self.schedule.respect_quiet_hours:
            return True
        return self.schedule.active_hour_start <= local_hour < self.schedule.active_hour_end

    def local_hour(self, epoch_seconds: float) -> int:
        shifted = epoch_seconds + self.tz_offset * 3600
        return int((shifted // 3600) % 24)

    # ---- planning ---------------------------------------------------------
    def plan(self, run_seconds: float, max_actions: int) -> list[Tick]:
        """Pre-compute the ticks for one run (used by --check for a dry preview).

        ``run_seconds <= 0`` plans up to ``max_actions`` without a time budget.
        """
        ticks: list[Tick] = []
        elapsed = 0.0
        i = 0
        while i < max_actions:
            gap = self._next_gap()
            if run_seconds > 0 and elapsed + gap > run_seconds:
                break
            elapsed += gap
            ticks.append(Tick(index=i, delay=gap))
            i += 1
        return ticks
