"""Sinks: where a decoy actually goes.

Three sinks, in ascending order of consequence:

* :class:`DryRunSink` — prints the decoy. Sends nothing. This is what you get
  whenever ``general.dry_run`` is true, no matter what a target requests.
* :class:`FileSink` — appends the decoy as a JSON line to a local file. Still
  never touches the network.
* :class:`HttpSink` — POSTs the decoy to an endpoint *you* provide. This is the
  only sink that leaves your machine, and it is gated behind three separate
  switches (see :func:`build_sink`). Automating requests against a third-party
  service usually breaks that service's Terms of Service even for your own
  account; only point it at an endpoint you own and are allowed to hit.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .config import Target
from .generators import Decoy


class SinkError(RuntimeError):
    pass


@dataclass
class SendResult:
    target: str
    sink: str
    sent: bool          # True only if it really left the machine / hit disk
    detail: str


class Sink(Protocol):
    name: str
    kind: str
    def send(self, decoy: Decoy) -> SendResult: ...
    def close(self) -> None: ...


class DryRunSink:
    kind = "dryrun"

    def __init__(self, name: str, stream=None) -> None:
        self.name = name
        self._stream = stream or sys.stdout

    def send(self, decoy: Decoy) -> SendResult:
        print(
            f"    [dryrun:{self.name}] would {decoy.kind} -> {decoy.payload!r}"
            f" ({decoy.topic}, {decoy.locale})",
            file=self._stream,
        )
        return SendResult(self.name, self.kind, sent=False, detail="simulated")

    def close(self) -> None:  # nothing to release
        return None


class FileSink:
    kind = "file"

    def __init__(self, name: str, path: str) -> None:
        self.name = name
        self.path = Path(path)
        self._fh = None

    def _ensure_open(self):
        if self._fh is None:
            self._fh = self.path.open("a", encoding="utf-8")
        return self._fh

    def send(self, decoy: Decoy) -> SendResult:
        fh = self._ensure_open()
        record = {
            "ts": time.time(),
            "target": self.name,
            "kind": decoy.kind,
            "topic": decoy.topic,
            "payload": decoy.payload,
            "locale": decoy.locale,
        }
        fh.write(json.dumps(record) + "\n")
        fh.flush()
        return SendResult(self.name, self.kind, sent=True, detail=str(self.path))

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


class HttpSink:
    kind = "http"

    def __init__(self, name: str, endpoint: str, method: str = "POST", timeout: float = 10.0) -> None:
        if not endpoint:
            raise SinkError(f"target {name!r}: http sink needs a non-empty endpoint")
        self.name = name
        self.endpoint = endpoint
        self.method = method.upper()
        self.timeout = timeout

    def send(self, decoy: Decoy) -> SendResult:
        body = json.dumps({
            "kind": decoy.kind,
            "topic": decoy.topic,
            "payload": decoy.payload,
            "locale": decoy.locale,
        }).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            method=self.method,
            headers={"Content-Type": "application/json", "User-Agent": "chaff/0.1"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status = resp.status
            return SendResult(self.name, self.kind, sent=True, detail=f"HTTP {status}")
        except Exception as exc:  # network errors shouldn't crash the whole run
            return SendResult(self.name, self.kind, sent=False, detail=f"error: {exc}")

    def close(self) -> None:
        return None


def build_sink(target: Target, global_dry_run: bool) -> Sink:
    """Instantiate the right sink for a target, applying the safety gates.

    The gates for a live (network) sink are ALL required:
      1. global ``general.dry_run`` must be false,
      2. the target's own ``allow_live`` must be true,
      3. the target must supply an ``endpoint``.
    Fail any gate and the target is transparently downgraded to a DryRunSink,
    with a printed reason, so a half-configured live target can never fire.
    """
    if global_dry_run:
        return DryRunSink(target.name)

    if target.sink == "dryrun":
        return DryRunSink(target.name)

    if target.sink == "file":
        return FileSink(target.name, target.output_file)

    if target.sink == "http":
        if not target.allow_live:
            print(f"    [gate] target {target.name!r}: http sink blocked (allow_live=false) -> dry-run")
            return DryRunSink(target.name)
        if not target.endpoint:
            print(f"    [gate] target {target.name!r}: http sink blocked (no endpoint) -> dry-run")
            return DryRunSink(target.name)
        print(f"    [gate] target {target.name!r}: LIVE http sink -> {target.endpoint}")
        return HttpSink(target.name, target.endpoint, target.method)

    raise SinkError(f"target {target.name!r}: unknown sink {target.sink!r}")
