"""Tests for Chaff. Run: python3 -m pytest  (or python3 chaff/tests/test_chaff.py)."""
import io
import json
import random
import sys
from pathlib import Path

# Make the package importable when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chaff.config import Config, ConfigError, Target
from chaff.generators import Generator, ACTION_KINDS
from chaff.scheduler import Scheduler
from chaff.sinks import DryRunSink, FileSink, HttpSink, build_sink
from chaff.engine import Engine


BASE = {
    "general": {"dry_run": True, "seed": 42, "verbose": False},
    "intensity": {"actions_per_hour": 3600, "jitter": 0.5, "burstiness": 0.2},
    "schedule": {"active_hour_start": 0, "active_hour_end": 24,
                 "respect_quiet_hours": False, "max_actions_per_day": 20, "run_minutes": 0},
    "content": {"topics": ["tech", "travel"], "locales": ["en-US"], "query_style": "mixed"},
    "targets": [{"name": "t1", "sink": "dryrun", "enabled": True, "weight": 1.0}],
}


def _cfg(**over):
    import copy
    d = copy.deepcopy(BASE)
    for k, v in over.items():
        d[k] = {**d.get(k, {}), **v} if isinstance(v, dict) else v
    return Config.from_dict(d)


def test_config_valid():
    cfg = _cfg()
    assert cfg.general.seed == 42
    assert len(cfg.enabled_targets()) == 1


def test_config_rejects_bad_jitter():
    try:
        _cfg(intensity={"jitter": 5})
        assert False, "should have raised"
    except ConfigError:
        pass


def test_config_rejects_unknown_key():
    try:
        Config.from_dict({**BASE, "general": {"nope": 1}})
        assert False
    except ConfigError:
        pass


def test_config_rejects_bad_window():
    try:
        _cfg(schedule={"active_hour_start": 20, "active_hour_end": 10})
        assert False
    except ConfigError:
        pass


def test_generator_is_deterministic():
    a = Generator(["tech"], ["en-US"], rng=random.Random(1))
    b = Generator(["tech"], ["en-US"], rng=random.Random(1))
    assert [a.next().payload for _ in range(5)] == [b.next().payload for _ in range(5)]


def test_generator_kinds_valid():
    g = Generator(["tech", "travel"], ["en-US"], rng=random.Random(3))
    for d in g.batch(30):
        assert d.kind in ACTION_KINDS
        assert d.payload


def test_generator_absurdity_produces_wildcards():
    g = Generator(["tech"], ["en-US"], absurdity=1.0, rng=random.Random(2))
    assert all(d.topic == "wildcard" for d in g.batch(10))


def test_scheduler_respects_quiet_hours():
    cfg = _cfg(schedule={"active_hour_start": 8, "active_hour_end": 18, "respect_quiet_hours": True})
    s = Scheduler(cfg.intensity, cfg.schedule)
    assert s.is_active_hour(9) is True
    assert s.is_active_hour(3) is False


def test_scheduler_plan_respects_cap():
    cfg = _cfg()
    s = Scheduler(cfg.intensity, cfg.schedule, rng=random.Random(5))
    ticks = s.plan(run_seconds=0, max_actions=20)
    assert len(ticks) == 20


def test_dryrun_sink_sends_nothing():
    buf = io.StringIO()
    r = DryRunSink("t", stream=buf).send(Generator(["tech"], ["en"]).next())
    assert r.sent is False
    assert "would" in buf.getvalue()


def test_file_sink_writes_jsonl(tmp_path=None):
    import tempfile, os
    d = tempfile.mkdtemp()
    path = os.path.join(d, "out.jsonl")
    sink = FileSink("t", path)
    r = sink.send(Generator(["tech"], ["en"], rng=random.Random(1)).next())
    sink.close()
    assert r.sent is True
    line = json.loads(Path(path).read_text().strip())
    assert line["target"] == "t" and line["payload"]


def test_http_sink_gated_when_dry_run():
    t = Target(name="h", sink="http", enabled=True, endpoint="http://example.invalid", allow_live=True)
    sink = build_sink(t, global_dry_run=True)   # dry-run wins over everything
    assert isinstance(sink, DryRunSink)


def test_http_sink_gated_without_allow_live():
    t = Target(name="h", sink="http", enabled=True, endpoint="http://example.invalid", allow_live=False)
    sink = build_sink(t, global_dry_run=False)
    assert isinstance(sink, DryRunSink)


def test_http_sink_built_when_fully_enabled():
    t = Target(name="h", sink="http", enabled=True, endpoint="http://example.invalid", allow_live=True)
    sink = build_sink(t, global_dry_run=False)
    assert isinstance(sink, HttpSink)


def test_engine_run_dryrun_sends_nothing():
    cfg = _cfg(schedule={"max_actions_per_day": 15, "run_minutes": 0,
                         "respect_quiet_hours": False, "active_hour_start": 0, "active_hour_end": 24})
    engine = Engine(cfg, sleeper=lambda _s: None, clock=lambda: 0.0)
    report = engine.run()
    assert report.attempted == 15
    assert report.sent == 0            # dry-run: nothing really sent
    assert report.simulated == 15
    assert 0 <= report.dilution_estimate(3.0) <= 1


def test_engine_no_targets():
    cfg = _cfg(targets=[{"name": "t1", "sink": "dryrun", "enabled": False, "weight": 1.0}])
    engine = Engine(cfg, sleeper=lambda _s: None)
    report = engine.run()
    assert report.attempted == 0


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for fn in fns:
        fn()
        passed += 1
        print(f"  ok  {fn.__name__}")
    print(f"\n{passed}/{len(fns)} tests passed")


if __name__ == "__main__":
    _run_all()
