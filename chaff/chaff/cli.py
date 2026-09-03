"""Command-line interface for Chaff.

Subcommand-free by design — the common actions are flags:

    python3 -m chaff --check              # validate config + preview a plan, send nothing
    python3 -m chaff --dry-run            # full run, but every sink forced to simulate
    python3 -m chaff --run                # honour config (live sinks fire only if fully enabled)

Without --run, Chaff never leaves dry-run, so "check everything first" is the
default path, not an afterthought.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import Config, ConfigError
from .engine import Engine


def _banner() -> None:
    print("Chaff v%s — personal data-obfuscation / profile-noise engine" % __version__)


def _print_summary(cfg: Config) -> None:
    g, it, sc, cn = cfg.general, cfg.intensity, cfg.schedule, cfg.content
    print("\nEffective settings:")
    print(f"  dry_run={g.dry_run}  seed={g.seed or 'random'}  tz_offset={g.tz_offset:+d}")
    print(f"  rate={it.actions_per_hour}/h  jitter={it.jitter}  burstiness={it.burstiness}")
    print(f"  window={sc.active_hour_start:02d}:00-{sc.active_hour_end:02d}:00"
          f"  respect_quiet_hours={sc.respect_quiet_hours}  cap/day={sc.max_actions_per_day}")
    print(f"  run_minutes={sc.run_minutes}  topics={len(cn.topics)}  style={cn.query_style}"
          f"  absurdity={cn.absurdity}")
    tg = cfg.enabled_targets()
    if not tg:
        print("  targets: (none enabled)")
    else:
        print("  targets:")
        for t in tg:
            live = (not g.dry_run) and t.sink == "http" and t.allow_live and t.endpoint
            marker = "LIVE" if live else "safe"
            dest = t.endpoint if t.sink == "http" and t.endpoint else t.sink
            print(f"    - {t.name}: sink={t.sink} weight={t.weight} [{marker}] -> {dest}")


def _preflight_warnings(cfg: Config) -> list[str]:
    warns: list[str] = []
    if not cfg.general.dry_run:
        warns.append("general.dry_run is FALSE — live sinks are permitted this run.")
        for t in cfg.enabled_targets():
            if t.sink == "http" and t.allow_live and t.endpoint:
                warns.append(
                    f"target {t.name!r} will POST live to {t.endpoint} — "
                    "confirm you own it and that automating it is allowed (ToS)."
                )
    return warns


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="chaff", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="config.toml", help="path to config.toml (default: ./config.toml)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="validate config and preview the plan; send nothing (default action)")
    mode.add_argument("--dry-run", action="store_true",
                      help="execute a full run but force every sink to simulate")
    mode.add_argument("--run", action="store_true",
                      help="execute honouring config; live sinks fire only if fully enabled")
    p.add_argument("--yes", action="store_true",
                   help="skip the confirmation prompt when a live run is armed")
    p.add_argument("--version", action="version", version=f"chaff {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _banner()

    try:
        cfg = Config.load(args.config)
    except ConfigError as exc:
        print(f"\nconfig error: {exc}", file=sys.stderr)
        return 2

    # Default action, and --check/--dry-run, must never fire a live sink.
    if not args.run:
        cfg = cfg.force_dry_run()

    _print_summary(cfg)

    if args.check or (not args.dry_run and not args.run):
        # Plan preview only.
        engine = Engine(cfg, sleeper=lambda _s: None)
        ticks = engine.plan_ticks()
        total = sum(t.delay for t in ticks)
        print(f"\nplan: {len(ticks)} action(s) over ~{total/60:.1f} min "
              f"(mean gap {engine.scheduler.mean_gap_seconds:.0f}s). No actions sent (--check).")
        print("Ready. Re-run with --dry-run to simulate execution, or --run to honour config.")
        return 0

    warns = _preflight_warnings(cfg)
    if warns:
        print("\n⚠  WARNINGS:")
        for w in warns:
            print(f"   - {w}")
        if not args.yes:
            try:
                reply = input("\nProceed with a LIVE run? type 'yes' to continue: ").strip().lower()
            except EOFError:
                reply = ""
            if reply != "yes":
                print("Aborted. (no --yes and no confirmation)")
                return 1

    print("\nStarting run...\n")
    engine = Engine(cfg)
    report = engine.run()
    print(report.render(cfg.intensity.noise_to_signal_ratio))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
