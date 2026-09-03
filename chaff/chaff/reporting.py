"""Run accounting and the profile-dilution estimate.

The headline number is a rough estimate of how much your *real* signal has been
diluted by the decoys emitted so far, given the noise:signal ratio you're
targeting. It is an illustrative model, not a measurement of any real ad
platform — treat it as a dial, not a guarantee.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .sinks import SendResult


@dataclass
class Report:
    planned: int = 0
    attempted: int = 0
    sent: int = 0            # really left the machine or hit disk
    simulated: int = 0       # dry-run / gated
    errors: int = 0
    by_topic: Counter = field(default_factory=Counter)
    by_kind: Counter = field(default_factory=Counter)
    by_target: Counter = field(default_factory=Counter)

    def record(self, topic: str, kind: str, result: SendResult) -> None:
        self.attempted += 1
        self.by_topic[topic] += 1
        self.by_kind[kind] += 1
        self.by_target[result.target] += 1
        if result.sent:
            self.sent += 1
        else:
            self.simulated += 1
        if result.detail.startswith("error:"):
            self.errors += 1

    def dilution_estimate(self, noise_to_signal_ratio: float, assumed_real_actions: int = 50) -> float:
        """Fraction of the profile that is now decoy, given a target ratio.

        We assume the account already carries ``assumed_real_actions`` genuine
        signals. Decoys count toward noise up to the configured ratio ceiling.
        Returns a value in [0, 1].
        """
        if assumed_real_actions <= 0:
            return 0.0
        effective_noise = min(self.attempted, noise_to_signal_ratio * assumed_real_actions)
        return effective_noise / (effective_noise + assumed_real_actions)

    def render(self, noise_to_signal_ratio: float) -> str:
        lines = [
            "",
            "── Chaff run report ─────────────────────────────",
            f"  planned actions : {self.planned}",
            f"  attempted       : {self.attempted}",
            f"  really sent      : {self.sent}",
            f"  simulated/gated  : {self.simulated}",
            f"  errors           : {self.errors}",
        ]
        if self.by_kind:
            kinds = ", ".join(f"{k}={v}" for k, v in sorted(self.by_kind.items()))
            lines.append(f"  by kind          : {kinds}")
        if self.by_topic:
            top = ", ".join(f"{k}={v}" for k, v in self.by_topic.most_common(6))
            lines.append(f"  top topics       : {top}")
        if self.by_target:
            tg = ", ".join(f"{k}={v}" for k, v in sorted(self.by_target.items()))
            lines.append(f"  by target        : {tg}")
        pct = 100 * self.dilution_estimate(noise_to_signal_ratio)
        lines.append(f"  est. profile dilution : ~{pct:.0f}% decoy (illustrative)")
        lines.append("─────────────────────────────────────────────────")
        return "\n".join(lines)
