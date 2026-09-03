# Chaff — personal data-obfuscation / profile-noise engine

Chaff automatically generates plausible-but-fake activity ("decoys") to
**dilute the accuracy of the behavioural/advertising profile built about your
own accounts**. It's a privacy self-defence tool in the same family as
[TrackMeNot](https://www.trackmenot.io/), [AdNauseam](https://adnauseam.io/)
and [Noiszy](https://noiszy.com/): instead of hiding, you drown your real
signal in noise so profilers can't tell what you actually care about.

> This "poisons" *your own* data profile. It is not a tool for attacking other
> people's accounts, and it ships **inert by default** — see Safety below.

## What it does

On each run it:

1. Generates decoy actions from topic pools you control — fake searches
   (`"best cast iron seasoning"`), declared interests, and category clicks,
   with an occasional off-profile *wildcard* (`"medieval falconry"`) to widen
   the smear.
2. Spreads them over time with jitter, burstiness and a daytime activity
   window, so the stream looks organic rather than like a 3am robot (organic
   noise is harder for a profiler to filter back out).
3. Delivers each decoy to a **sink** and prints a report, including a rough
   *profile-dilution* estimate.

## Install / requirements

Python 3.11+ only. No third-party packages — it's pure standard library.

```bash
cd chaff
python3 -m chaff --check      # validate config + preview the plan (sends nothing)
```

## Usage

```bash
python3 -m chaff --check      # DEFAULT: validate config, preview a plan, send nothing
python3 -m chaff --dry-run    # run the full loop, but force every sink to simulate
python3 -m chaff --run        # honour config; live sinks fire only if fully armed
python3 -m chaff --run --yes  # ...and skip the "type yes" confirmation
python3 -m chaff --config path/to/other.toml --check
```

Without `--run`, Chaff can never leave dry-run. "Check everything first" is the
default path.

## The knobs (edit `config.toml`)

| Section | Knob | What it does |
|---|---|---|
| `general` | `dry_run` | **Master switch.** `true` = simulate only. `false` = allow live sinks. |
| | `seed` | `0` = fresh randomness; any int = reproducible noise. |
| | `tz_offset` | Your hours from UTC, for quiet-hours math. |
| `intensity` | `actions_per_hour` | How many decoys per active hour. |
| | `jitter` | `0..1` randomness in the gap between actions. |
| | `burstiness` | `0..1` how much actions clump together. |
| | `noise_to_signal_ratio` | Target decoy:real ratio; drives the dilution report. |
| `schedule` | `active_hour_start/​end` | Only act inside this local-hour window. |
| | `respect_quiet_hours` | `false` = ignore the window. |
| | `max_actions_per_day` | Hard daily cap the engine refuses to exceed. |
| | `run_minutes` | Length of one run (`0` = run until the cap). |
| `content` | `topics` | Your decoy topic pools — **add your own**. |
| | `query_style` | `search` / `interest` / `click` / `mixed`. |
| | `absurdity` | `0..1` chance of a wildcard off-profile topic. |
| `[[targets]]` | `sink` | `dryrun` (log), `file` (local JSONL), `http` (network). |
| | `enabled`, `weight` | Toggle a target and set how often it's picked. |
| | `endpoint`, `allow_live` | Extra gates for the `http` sink (see Safety). |

## The three sinks

- **`dryrun`** — prints what it would do. Sends nothing. This is what every
  target becomes whenever `general.dry_run` is true, no matter what it asks for.
- **`file`** — appends each decoy as a JSON line to a local file. Never touches
  the network.
- **`http`** — POSTs each decoy to an endpoint **you** provide.

## Safety (read before setting `dry_run = false`)

The `http` sink is the only thing that leaves your machine, and it is gated
behind **three** independent switches — all required, or the target silently
downgrades to `dryrun`:

1. `general.dry_run = false`
2. the target's `allow_live = true`
3. the target has a non-empty `endpoint`

Even then, `--run` asks for a typed `yes` unless you pass `--yes`.

**Terms of Service / legal note.** Diluting your own profile is legitimate
privacy self-defence, but *automating requests against a third-party service*
(a search engine, a social network, an ad platform) generally violates that
service's Terms of Service even for your own account, and can get the account
rate-limited, flagged, or suspended. Only point the `http` sink at an endpoint
**you own and are allowed to automate** — for example your own logging server,
a self-hosted relay, or a browser-extension bridge you control. Chaff does not
ship any integration with a named third-party service, by design. What you do
with a live sink is your responsibility.

## Testing

```bash
python3 tests/test_chaff.py     # 16 self-contained tests, no deps
# or, if you have pytest:  python3 -m pytest chaff/tests
```

## Layout

```
chaff/
  config.toml          # every tweakable knob
  chaff/
    config.py          # typed config + validation
    generators.py      # decoy content
    scheduler.py       # timing, jitter, quiet hours, daily cap
    sinks.py           # dryrun / file / http + the safety gates
    engine.py          # wires it all together
    reporting.py       # run stats + dilution estimate
    cli.py             # command-line interface
  tests/test_chaff.py
```
