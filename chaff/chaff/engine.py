"""The engine: wires config -> generator + scheduler + sinks -> report."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass

from .config import Config, Target
from .generators import Generator
from .reporting import Report
from .scheduler import Scheduler, Tick
from .sinks import Sink, build_sink


@dataclass
class TargetChannel:
    target: Target
    sink: Sink


class Engine:
    def __init__(self, config: Config, sleeper=time.sleep, clock=time.time) -> None:
        self.config = config
        self._sleep = sleeper          # injectable so tests run instantly
        self._clock = clock
        seed = config.general.seed
        self.rng = random.Random(seed if seed else None)

        self.generator = Generator(
            topics=config.content.topics,
            locales=config.content.locales,
            query_style=config.content.query_style,
            absurdity=config.content.absurdity,
            rng=self.rng,
        )
        self.scheduler = Scheduler(
            intensity=config.intensity,
            schedule=config.schedule,
            tz_offset=config.general.tz_offset,
            rng=self.rng,
        )
        self.channels = [
            TargetChannel(t, build_sink(t, config.general.dry_run))
            for t in config.enabled_targets()
        ]

    # ---- target selection -------------------------------------------------
    def _pick_channel(self) -> TargetChannel | None:
        if not self.channels:
            return None
        weights = [c.target.weight for c in self.channels]
        return self.rng.choices(self.channels, weights=weights, k=1)[0]

    # ---- run --------------------------------------------------------------
    def plan_ticks(self) -> list[Tick]:
        run_seconds = self.config.schedule.run_minutes * 60.0
        return self.scheduler.plan(run_seconds, self.config.schedule.max_actions_per_day)

    def run(self) -> Report:
        report = Report()
        ticks = self.plan_ticks()
        report.planned = len(ticks)

        if not self.channels:
            print("  (no enabled targets — nothing to do)")
            return report

        now = self._clock()
        for tick in ticks:
            self._sleep(tick.delay)
            now += tick.delay

            local_hour = self.scheduler.local_hour(now)
            if not self.scheduler.is_active_hour(local_hour):
                if self.config.general.verbose:
                    print(f"    [quiet] local hour {local_hour:02d} outside active window — skipping")
                continue

            channel = self._pick_channel()
            if channel is None:
                break
            decoy = self.generator.next()
            result = channel.sink.send(decoy)
            report.record(decoy.topic, decoy.kind, result)

        for c in self.channels:
            c.sink.close()
        return report
