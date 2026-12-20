#!/usr/bin/env python3
"""Black-box checks for the Exposure service at Stage 3.

The S2C* checks carry the Stage 1/2 requirements that continue to apply; the S3C* checks are
derived from the words of `stage-3.md`. The checks never import or read implementation source:
they send HTTP requests and inspect responses, inspect the rendered browser page through
`data-testid` selectors, and check the presence of the two delivery files.

Usage:
    python notes/checks/stage2_checks.py --list
    python notes/checks/stage2_checks.py --base-url http://127.0.0.1:8080 \
        --out /mnt/c/df/work/own/s2-own-01.json
    python notes/checks/stage2_checks.py --base-url http://svc:8080 \
        --control-dir /out/control --heavy --ui --ui-out /mnt/c/df/work/ui \
        --repo /mnt/c/df/dark-factory --out /mnt/c/df/work/own/s2-own-final.json
    python notes/checks/stage2_checks.py --only S2C002 S2C011 --base-url ...

`--ui` enables the Playwright dashboard checks (S2C030-S2C036); without it they are SKIPped.
`--heavy` enables the full-volume timing probe (S2C019); `--control-dir` enables the restart
check (S2C020). SKIP is reported explicitly and never counted as a pass. Raw output, including
screenshots, belongs under C:\\df\\work, never inside the repository.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field

FEED, SCANNER, OPS = "feed-token", "scanner-token", "ops-token"
ECOSYSTEMS = ("plain", "wren", "heron", "crane")
LONGEST = 64
N = r"(?:0|[1-9][0-9]{0,8})"
NUM3 = re.compile(rf"({N})\.({N})\.({N})\Z")
WREN = re.compile(
    rf"({N})\.({N})\.({N})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z")
HERON = re.compile(
    rf"(?:({N})!)?({N}(?:\.{N}){{0,4}})(?:(a|b|rc)({N})|\.(post|dev)({N}))?\Z")
CRANE = re.compile(rf"(?:({N}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?\Z")
PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}\Z")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}


# --- version orders, written from the Stage 2 Versions section -------------------------

def _part(text: str) -> tuple:
    def weight(char: str) -> int:
        return {"~": -1, ".": 300, "+": 301}.get(char, ord(char))
    runs = []
    for letters, digits in re.findall(r"([^0-9]*)([0-9]*)", text):
        if letters or digits:
            runs.append(((*map(weight, letters), 0), int(digits or 0)))
    return (*runs, ((0,), 0))          # end of a part


def order(ecosystem: str, text: str) -> tuple:
    if ecosystem not in ECOSYSTEMS or not isinstance(text, str) or not text.isascii() \
            or len(text) > LONGEST:
        raise ValueError(f"not a {ecosystem} version: {text!r}")
    if ecosystem == "plain":
        found = NUM3.fullmatch(text)
        if not found:
            raise ValueError(f"not a version: {text!r}")
        return tuple(int(p) for p in found.groups())
    if ecosystem == "wren":
        found = WREN.fullmatch(text)
        if not found:
            raise ValueError(f"not a wren version: {text!r}")
        core = tuple(int(n) for n in found.group(1, 2, 3))
        pre = found.group(4)
        if pre is None:
            return core, 1, ()
        ids = []
        for identifier in pre.split("."):
            if identifier.isdigit():
                if not re.fullmatch(N, identifier):
                    raise ValueError(f"not a wren version: {text!r}")
                ids.append((1, int(identifier)))
            else:
                ids.append((0, identifier))
        return core, 0, tuple(ids)
    if ecosystem == "heron":
        found = HERON.fullmatch(text)
        if not found:
            raise ValueError(f"not a heron version: {text!r}")
        epoch, release, pre, pre_n, other, other_n = found.groups()
        numbers = [int(p) for p in release.split(".")]
        while numbers and numbers[-1] == 0:
            numbers.pop()
        kind, n = (pre, pre_n) if pre else (other, other_n)
        return int(epoch or 0), tuple(numbers), _HERON_RANK[kind], int(n or 0)
    found = CRANE.fullmatch(text)
    if not found or re.search(r"[0-9]{10}", text):
        raise ValueError(f"not a crane version: {text!r}")
    epoch, upstream, revision = found.groups()
    return int(epoch or 0), _part(upstream), _part(revision or "0")


def same(ecosystem: str, a: str, b: str) -> bool:
    return order(ecosystem, a) == order(ecosystem, b)


def inside(ecosystem: str, v: str, ranges: list) -> bool:
    at = order(ecosystem, v)
    for r in ranges:
        lo, hi = r.get("introduced"), r.get("fixed")
        if (lo is None or at >= order(ecosystem, lo)) and \
                (hi is None or at < order(ecosystem, hi)):
            return True
    return False


def fix_by(opened: int, severity: int) -> int:
    return opened + next(days for floor, days in BANDS if severity >= floor)


def named(got, want):
    if isinstance(want, dict) and isinstance(got, dict):
        return {k: named(got.get(k, "(missing)"), v) for k, v in want.items()}
    if isinstance(want, list) and isinstance(got, list) and len(got) == len(want):
        return [named(a, b) for a, b in zip(got, want)]
    return got


def keyof(row: dict) -> str:
    return f"{row.get('ecosystem', 'plain')}/{row['package']}"


def ref(ecosystem: str, package: str, version: str) -> dict:
    return {"ecosystem": ecosystem, "package": package, "version": version}


def newkey() -> str:
    return uuid.uuid4().hex


@dataclass
class Resp:
    status: int
    body: object
    text: str
    elapsed: float

    def require(self, status: int, code: str | None = None) -> "Resp":
        detail = (f"expected {status}{' ' + code if code else ''}, "
                  f"got {self.status} {self.text[:200]!r}")
        assert self.status == status, detail
        if code is not None:
            assert isinstance(self.body, dict) and isinstance(self.body.get("error"), dict), detail
            assert self.body["error"].get("code") == code, detail
        return self

    def fields(self, want: dict) -> dict:
        assert isinstance(self.body, dict), f"body is not an object: {self.text[:200]!r}"
        got = named(self.body, want)
        assert got == want, f"fields differ: {got!r} != {want!r}"
        # `named` prunes to the shape of `want`; callers pass {} for nested objects and then
        # inspect subfields, so return the full body rather than the pruned projection.
        return self.body


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def call(self, method: str, path: str, *, token: str | None = None, body=None,
             key: str | None = None, params: dict | None = None, timeout: float = 1.0,
             headers: dict | None = None) -> Resp:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        hdrs = dict(headers or {})
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        if key is not None:
            hdrs["Idempotency-Key"] = key
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode()
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        start = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw, status = resp.read(), resp.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(), exc.code
        elapsed = time.monotonic() - start
        try:
            parsed = json.loads(raw) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = None
        # Keep the full body: S3C014 inspects the dashboard HTML for data-testid attributes
        # that may appear after the first 400 characters. Error messages slice [:200] below.
        return Resp(status, parsed, raw.decode("utf-8", "replace"), elapsed)

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, **kw):
        return self.call("POST", path, **kw)


@dataclass
class Ctx:
    client: Client
    base_url: str = "http://127.0.0.1:8080"
    control_dir: str | None = None
    heavy: bool = False
    ui: bool = False
    ui_out: str | None = None
    repo: str | None = None
    report: str | None = None
    previous_base_url: str | None = None
    slowest: float = 0.0

    def call(self, method, path, *, token=None, body=None, key=None, params=None,
             timeout=1.0, headers=None) -> Resp:
        resp = self.client.call(method, path, token=token, body=body, key=key,
                                params=params, timeout=timeout, headers=headers)
        self.slowest = max(self.slowest, resp.elapsed)
        return resp

    def post(self, caller, path, body, key=None, **kw):
        return self.call("POST", path, token=caller, body=body,
                         key=newkey() if key is None else key, **kw)

    def get(self, caller, path, **kw):
        return self.call("GET", path, token=caller, **kw)

    def reset(self, body=None):
        return self.call("POST", "/_test/reset", body=body or fleet(), timeout=10).require(204)


CHECKS: list[tuple[str, list[str], object]] = []


def check(name: str, reqs: list[str]):
    def deco(fn):
        CHECKS.append((name, reqs, fn))
        return fn
    return deco


def fleet(deployments=3, teams=2) -> dict:
    team_ids = [f"t{i + 1}" for i in range(teams)]
    windows = ([0], [0, 3], list(range(7)))
    criticality = (3, 5, 1)
    return {
        "teams": [{"team_id": t, "token": f"team-token-{t}"} for t in team_ids],
        "deployments": [{"deployment_id": f"d{i + 1}", "team_id": team_ids[i % teams],
                         "criticality": criticality[i % 3], "windows": list(windows[i % 3])}
                        for i in range(deployments)],
        "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
    }


def release(ctx, ecosystem, package, version, day=0):
    body = {"package": package, "version": version, "day": day}
    if ecosystem != "plain":
        body["ecosystem"] = ecosystem
    return ctx.post(FEED, "/releases", body)


def advise(ctx, advisory_id, ecosystem, package, ranges, day=0, severity=75):
    body = {"advisory_id": advisory_id, "package": package, "ranges": ranges,
            "severity": severity, "likelihood": 100, "day": day}
    if ecosystem != "plain":
        body["ecosystem"] = ecosystem
    return ctx.post(FEED, "/advisories", body)


def scan(ctx, deployment_id, *packages, day=0):
    return ctx.post(SCANNER, f"/deployments/{deployment_id}/scans",
                    {"day": day, "packages": list(packages)})


def exposures(ctx, token=OPS, **params):
    r = ctx.get(token, "/exposures", params=params or None).require(200)
    assert isinstance(r.body, dict) and isinstance(r.body.get("exposures"), list), \
        f"bad page: {r.text[:200]!r}"
    return r.body


def summary(ctx, token=OPS):
    return ctx.get(token, "/summary").require(200).body


# ------------------------------------------------------------------ delivery (S2C001, S2C021)

@check("S2C001", ["S2-027", "S2-036", "S2-049"])
def s2c001(ctx):
    health = ctx.get(None, "/health", timeout=5).require(200)
    health.fields({"status": "ok"})
    out = {"health": "200 ok"}
    if ctx.repo:
        root = pathlib.Path(ctx.repo)
        dockerfile, runmd = root / "stage-3" / "Dockerfile", root / "stage-3" / "RUN.md"
        assert dockerfile.is_file(), f"missing {dockerfile}"
        assert runmd.is_file(), f"missing {runmd}"
        text = runmd.read_text(encoding="utf-8", errors="replace").lower()
        assert "build" in text and ("run" in text or "start" in text) and text.strip(), \
            "RUN.md must state a build and start command"
        out.update(stage3_Dockerfile=True, stage3_RUN_md=True,
                   note="English required for user-facing interface text and all room artifacts")
    else:
        out["delivery_files"] = "SKIP (no --repo)"
    return out


@check("S2C021", ["S2-050", "S2-051"])
def s2c021(ctx):
    if not ctx.report:
        return {"status": "SKIP", "reason": "no grader report path given (--report)"}
    report = json.loads(pathlib.Path(ctx.report).read_text(encoding="utf-8"))
    assert report.get("state") == "completed", "grader report is not completed: NOT RUN"
    assert "3" in (str(report.get("stage")), str(report.get("implementation_stage"))), \
        "grader report is not for stage 3"
    assert not report.get("overshoot"), \
        f"stage-3/ passes the Stage 4 probe ({report.get('overshoot')}): implement no Stage 4 features"
    assert report.get("claimed_stage") == "3", "grader did not claim stage 3"
    return {"state": "completed", "probe": report.get("probe"), "overshoot": None}


# ------------------------------------------------------------------ ecosystems (S2C002-S2C003)

@check("S2C002", ["S2-001", "S2-002", "S2-003", "S2-004", "S2-005", "S2-039", "S2-042", "S2-043"])
def s2c002(ctx):
    ctx.reset()
    for e, p, v in (("wren", "libz", "1.0.0"), ("wren", "libz", "1.1.0"),
                    ("plain", "libz", "1.0.0"), ("heron", "libz", "2.0"),
                    ("crane", "libq", "1.0-1")):
        release(ctx, e, p, v).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    scan(ctx, "d1", ref("wren", "libz", "1.0.0"), ref("plain", "libz", "1.0.0"),
         ref("heron", "libz", "2.0"), ref("crane", "libq", "1.0-1")).require(200)
    got = ctx.get("team-token-t1", "/deployments/d1").require(200).fields({"deployment": {}})
    packages = got["deployment"]["packages"]
    want = [(e, p, v) for e, p, v in (("crane", "libq", "1.0-1"), ("heron", "libz", "2.0"),
                                      ("plain", "libz", "1.0.0"), ("wren", "libz", "1.0.0"))]
    assert [(p.get("ecosystem", "plain"), p["package"], p["version"]) for p in packages] == want, \
        f"packages not in (ecosystem, package) order: {packages!r}"
    rows = exposures(ctx)["exposures"]
    assert len(rows) == 1, f"expected only the wren exposure, got {rows!r}"
    assert named(rows[0], {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren",
                           "package": "libz", "version": "1.0.0"}) == \
        {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren",
         "package": "libz", "version": "1.0.0"}
    return {"package_order": [f"{e}/{p}" for e, p, _ in want], "exposures": len(rows)}


@check("S2C003", ["S2-002", "S2-006", "S2-007"])
def s2c003(ctx):
    ctx.reset()
    ctx.post(FEED, "/releases", {"ecosystem": "pip", "package": "libz",
                                 "version": "1.0.0", "day": 0}).require(422, "validation_failed")
    ctx.post(FEED, "/advisories", {"advisory_id": "A1", "ecosystem": "pip", "package": "libz",
                                   "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                                   "severity": 50, "likelihood": 1, "day": 0}
             ).require(422, "validation_failed")
    scan(ctx, "d1", {"ecosystem": "pip", "package": "libz", "version": "1.0.0"}
         ).require(422, "validation_failed")
    ctx.get(OPS, "/exposures", params={"ecosystem": "pip"}).require(422, "validation_failed")
    return {"rejected": ["release", "advisory", "scan", "exposures filter"]}


# ------------------------------------------------------------------ grammars (S2C004-S2C008)

@check("S2C004", ["S2-007", "S2-010", "S2-011", "S2-041"])
def s2c004(ctx):
    ctx.reset()
    bad = ("01.0.0", "1.0", "1.0.0.0", "-1.0.0", "1.0.0x", "1.0.0 ", "1.0.0-alpha",
           "9" * 65, "1." + "9" * 10 + ".0")
    for v in bad:
        release(ctx, "plain", "libz", v).require(422, "validation_failed")
    release(ctx, "plain", "libz", "1.9.0").require(201)
    release(ctx, "plain", "libz", "1.10.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.10.0"}]).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.9.0")).require(200)
    scan(ctx, "d2", ref("plain", "libz", "1.10.0")).require(200)
    rows = exposures(ctx)["exposures"]
    assert [e["deployment_id"] for e in rows] == ["d1"], \
        "1.10.0 must be newer than 1.9.0; only d1 lies inside the range"
    return {"plain_ordered": True, "invalid_versions": len(bad)}


@check("S2C005", ["S2-012", "S2-008", "S2-010"])
def s2c005(ctx):
    ctx.reset()
    for v in ("1.4.0", "1.4.0-rc.2", "1.4.0-1"):
        release(ctx, "wren", "libz", v).require(201)
    # Build metadata is ignored, so these name already-released versions.
    for v in ("1.4.0+exp.7", "1.4.0-rc.2+exp.7"):
        release(ctx, "wren", "libz", v).require(409, "already_released")
    for v in ("1.4", "1.4.0-", "1.4.0-rc.01", "1.4.0+", "1.4.0-rc..2", "1.4.0-01",
              "1.4.0-rc.2+bad!char", "9" * 65):
        release(ctx, "wren", "bad", v).require(422, "validation_failed")
    # numeric pre-release is newer than alphanumeric; build metadata is ignored.
    assert order("wren", "1.4.0-1") > order("wren", "1.4.0-rc.2")
    assert order("wren", "1.4.0") > order("wren", "1.4.0-rc.2")
    assert order("wren", "1.4.0-rc.2") > order("wren", "1.4.0-rc.1")
    assert same("wren", "1.4.0+exp.7", "1.4.0")
    assert same("wren", "1.4.0-rc.2+exp.7", "1.4.0-rc.2")
    release(ctx, "wren", "libz", "1.4.0+b9").require(409, "already_released")
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.4.0"}]).require(201)
    scan(ctx, "d1", ref("wren", "libz", "1.4.0-rc.2")).require(200)
    scan(ctx, "d2", ref("wren", "libz", "1.4.0+exp.7")).require(200)
    assert [e["deployment_id"] for e in exposures(ctx)["exposures"]] == ["d1"]
    return {"valid": 5, "invalid": 8, "build_ignored": True}


@check("S2C006", ["S2-013", "S2-008", "S2-010"])
def s2c006(ctx):
    ctx.reset()
    for v in ("2.0", "1.4.2", "1!0.3", "2.0rc1", "2.0.post3", "3.1.dev0"):
        release(ctx, "heron", "libz", v).require(201)
    for v in ("2.0.0.0.0.0", "2.0foo", "2.0rc", "01!2.0", "-1.0", "2.0post", "9" * 65):
        release(ctx, "heron", "bad", v).require(422, "validation_failed")
    assert order("heron", "1!0.1") > order("heron", "9.0")             # epoch first
    assert order("heron", "2.0") > order("heron", "2.0rc1")
    assert order("heron", "2.0.post3") > order("heron", "2.0")
    assert order("heron", "3.1.dev0") < order("heron", "3.1a1")
    assert order("heron", "2.0a1") < order("heron", "2.0b1") < order("heron", "2.0rc1")
    assert same("heron", "2.0", "2.0.0") and same("heron", "0!2.0", "2.0")
    release(ctx, "heron", "libz", "2.0.0").require(409, "already_released")
    return {"valid": 6, "invalid": 7, "suffix_ranks": True}


@check("S2C007", ["S2-014", "S2-008", "S2-010"])
def s2c007(ctx):
    ctx.reset()
    for v in ("1.2", "1.2-3", "2:0.9~rc1-1", "1.10+dfsg.1", "1.0a", "1.0.1"):
        release(ctx, "crane", "libz", v).require(201)
    for v in ("x1.2", "1.2-", "1.2-3-4", "1234567890.1", "01:1.2", "1.2-3a-",
              "9" * 65):
        release(ctx, "crane", "bad", v).require(422, "validation_failed")
    assert order("crane", "1.0~rc1-1") < order("crane", "1.0-1")
    assert order("crane", "1.0-1") < order("crane", "1.0-2")
    assert order("crane", "1.0a") > order("crane", "1.0")       # letters > end of run
    assert order("crane", "1.0.1") > order("crane", "1.0a")     # '.' > letters
    assert order("crane", "1.0+dfsg.1") > order("crane", "1.0.1")
    assert order("crane", "2:0.1-1") > order("crane", "9.9-9")
    assert same("crane", "0:1.2", "1.2") and same("crane", "1.2", "1.2-0")
    release(ctx, "crane", "libz", "0:1.2").require(409, "already_released")
    return {"valid": 6, "invalid": 7, "run_order": True}


@check("S2C008", ["S2-008", "S2-009", "S2-028"])
def s2c008(ctx):
    ctx.reset()
    release(ctx, "heron", "libz", "2.0").require(201)
    release(ctx, "heron", "libz", "2.0.0").require(409, "already_released")
    got = scan(ctx, "d1", ref("heron", "libz", "2.0.0")).require(200).fields({"deployment": {}})
    assert got["deployment"]["packages"][0]["version"] == "2.0.0", \
        "a deployment must keep the spelling the latest scan wrote"
    release(ctx, "wren", "libq", "1.0.0+b7").require(201)
    scan(ctx, "d2", ref("wren", "libq", "1.0.0+b7")).require(200)
    advise(ctx, "A2", "wren", "libq", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    rows = exposures(ctx)["exposures"]
    libq = [e for e in rows if e["advisory_id"] == "A2"]
    assert libq and libq[0]["version"] == "1.0.0+b7", \
        "an exposure's version must be the spelling the latest scan wrote"
    return {"heron_spelling": "2.0.0", "wren_spelling": "1.0.0+b7"}


@check("S2C009", ["S2-007", "S2-008", "S2-011", "S2-041"])
def s2c009(ctx):
    ctx.reset()
    for v in ("2.0", "1!0.1", "2.0.post3"):
        release(ctx, "heron", "libz", v).require(201)
    advise(ctx, "A1", "heron", "libz", [{"introduced": "2.0.0", "fixed": "1!0"}]).require(201)
    ctx.post(FEED, "/advisories", {"advisory_id": "A2", "ecosystem": "heron", "package": "libz",
                                   "ranges": [{"introduced": "2.0.0-rc.1", "fixed": None}],
                                   "severity": 50, "likelihood": 1, "day": 0}
             ).require(422, "validation_failed")
    ctx.post(FEED, "/advisories", {"advisory_id": "A3", "ecosystem": "heron", "package": "libz",
                                   "ranges": [{"introduced": "1!0", "fixed": "2.0"}],
                                   "severity": 50, "likelihood": 1, "day": 0}
             ).require(422, "validation_failed")
    scan(ctx, "d1", ref("heron", "libz", "2.0.0")).require(200)
    scan(ctx, "d2", ref("heron", "libz", "1!0.1")).require(200)
    rows = exposures(ctx)["exposures"]
    assert [e["deployment_id"] for e in rows] == ["d1"], \
        "range bounds must be compared in the advisory's heron order"
    return {"heron_ranges": "introduced 2.0.0 <= fixed 1!0", "exposed": ["d1"]}


@check("S2C010", ["S2-006", "S2-044", "S2-031"])
def s2c010(ctx):
    ctx.reset()
    for e, aid in (("wren", "A1"), ("crane", "A2")):
        release(ctx, e, "libz", "1.0.0").require(201)
        release(ctx, e, "libz", "1.1.0").require(201)
        advise(ctx, aid, e, "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    # A scan replaces everything the deployment runs (§8): both packages must be in one scan.
    scan(ctx, "d1", ref("wren", "libz", "1.0.0"),
         ref("crane", "libz", "1.0.0")).require(200)
    allrows = exposures(ctx)["exposures"]
    assert {e["advisory_id"] for e in allrows} == {"A1", "A2"}
    wren = exposures(ctx, ecosystem="wren")["exposures"]
    assert [e["advisory_id"] for e in wren] == ["A1"], wren
    empty = exposures(ctx, ecosystem="plain")["exposures"]
    assert empty == [], empty
    return {"all": len(allrows), "wren": len(wren), "plain": 0}


# ------------------------------------------------------------------ plans (S2C011-S2C012)

@check("S2C011", ["S2-015", "S2-016", "S2-017", "S2-040"])
def s2c011(ctx):
    ctx.reset()
    for v in ("1.0-1", "1.0-2"):
        release(ctx, "crane", "libq", v).require(201)
    advise(ctx, "A1", "crane", "libq", [{"introduced": None, "fixed": "1.0-2"}]).require(201)
    for dep in ("d1", "d2", "d3"):
        scan(ctx, dep, ref("crane", "libq", "1.0-1")).require(200)
    plan = ctx.post(OPS, "/plans", {"day": 0, "slots": 2}).require(201).fields({"plan": {}})["plan"]
    ups = plan["upgrades"]
    assert sorted((u["deployment_id"], u.get("ecosystem"), u["package"]) for u in ups) == \
        [(d, "crane", "libq") for d in ("d1", "d2", "d3")], ups
    assert all(same("crane", u["version"], "1.0-2") for u in ups), ups
    # plain packages each take a slot of their own.
    ctx.reset()
    for p in ("liba", "libb"):
        release(ctx, "plain", p, "1.0.0").require(201)
        release(ctx, "plain", p, "1.1.0").require(201)
        advise(ctx, "A" + p[-1], "plain", p,
               [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    # A scan replaces everything (§8): both packages must be reported in one scan.
    scan(ctx, "d1", ref("plain", "liba", "1.0.0"),
         ref("plain", "libb", "1.0.0")).require(200)
    plan = ctx.post(OPS, "/plans", {"day": 0, "slots": 2}).require(201).fields({"plan": {}})["plan"]
    assert len(plan["upgrades"]) == 2, "each plain upgrade takes its own slot"
    return {"shared_slot_upgrades": 3, "shared_slot_cost": 1, "plain_upgrades": 2}


@check("S2C012", ["S2-016", "S2-040"])
def s2c012(ctx):
    ctx.reset()
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(ctx, "wren", "libz", v).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.2.0"}]).require(201)
    for dep in ("d1", "d2", "d3"):
        scan(ctx, dep, ref("wren", "libz", "1.0.0")).require(200)
    plan = ctx.post(OPS, "/plans", {"day": 0, "slots": 2}).require(201).fields({"plan": {}})["plan"]
    ups = plan["upgrades"]
    # The range is introduced=None, fixed=1.2.0, so 1.1.0 is still inside it and does not
    # close the exposure. The oldest released version that closes it is 1.2.0, and all three
    # upgrades to that one wren version share a single slot; a second slot closes nothing else,
    # so rule 4 allows the plan to take fewer than `slots` slots.
    assert len(ups) == 3 and all(same("wren", u["version"], "1.2.0") for u in ups), ups
    again = ctx.post(OPS, "/plans", {"day": 0, "slots": 2})
    again.require(409, "already_planned")
    return {"upgrades": len(ups), "slots_used": 1, "slots_allowed": 2}


# ------------------------------------------------------------------ yanks (S2C013-S2C015)

@check("S2C013", ["S2-018", "S2-019", "S2-009", "S2-004"])
def s2c013(ctx):
    ctx.reset()
    release(ctx, "heron", "libz", "2.0").require(201)
    # "3.0.0" is a valid plain version that was never released. Body validation passes and the
    # state check returns 409. (A text like "3.0" is not a plain version and would be 422 at
    # the body-validation step, which §4 places before the state check.)
    ctx.post(FEED, "/yanks", {"package": "libz", "version": "3.0.0", "day": 0}
             ).require(409, "unknown_release")
    got = ctx.post(FEED, "/yanks", {"ecosystem": "heron", "package": "libz",
                                    "version": "2.0.0", "day": 0}).require(200)
    got.fields({"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}})
    ctx.post(FEED, "/yanks", {"ecosystem": "heron", "package": "libz",
                              "version": "2.0.0", "day": 0}).require(409, "already_yanked")
    # A scan may still report the yanked release; it opens an exposure.
    advise(ctx, "A1", "heron", "libz", [{"introduced": None, "fixed": "2.1"}]).require(201)
    scan(ctx, "d1", ref("heron", "libz", "2.0")).require(200)
    assert [e["deployment_id"] for e in exposures(ctx)["exposures"]] == ["d1"]
    return {"yank_response": "2.0", "unknown_release": True, "already_yanked": True}


@check("S2C014", ["S2-020", "S2-045"])
def s2c014(ctx):
    ctx.reset()
    release(ctx, "wren", "libz", "1.0.0").require(201)
    body = {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}
    ctx.call("POST", "/yanks", token=FEED, body=body, key=None).require(422, "validation_failed")
    ctx.call("POST", "/yanks", token=FEED, body=body, key="").require(422, "validation_failed")
    ctx.call("POST", "/yanks", token=FEED, body=body, key="k" * 201
             ).require(422, "validation_failed")
    for extra in ({"extra": 1}, {"day": -1}, {"version": "bad!version"}):
        ctx.post(FEED, "/yanks", {**body, **extra}).require(422, "validation_failed")
    key = newkey()
    first = ctx.post(FEED, "/yanks", body, key=key).require(200)
    replay = ctx.post(FEED, "/yanks", body, key=key).require(200)
    assert first.body == replay.body and first.status == replay.status
    ctx.post(FEED, "/yanks", {**body, "day": 1}, key=key).require(409, "idempotency_key_reuse")
    # The rejected reuse did not overwrite the stored key: the original body still replays.
    after = ctx.post(FEED, "/yanks", body, key=key).require(200)
    assert after.body == first.body
    return {"key_required": True, "replay": True, "reuse": "409"}


@check("S2C015", ["S2-021", "S2-015"])
def s2c015(ctx):
    ctx.reset()
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(ctx, "wren", "libz", v).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    scan(ctx, "d1", ref("wren", "libz", "1.0.0")).require(200)
    ctx.post(FEED, "/yanks", {"ecosystem": "wren", "package": "libz",
                              "version": "1.1.0", "day": 0}).require(200)
    plan = ctx.post(OPS, "/plans", {"day": 0, "slots": 3}).require(201).fields({"plan": {}})["plan"]
    ups = plan["upgrades"]
    assert [(u["deployment_id"], u["version"]) for u in ups] == [("d1", "1.2.0")], ups
    return {"chosen": "1.2.0", "yanked_1.1.0": True}


# ------------------------------------------------------------------ freezes (S2C016-S2C017)

@check("S2C016", ["S2-022", "S2-023", "S2-045"])
def s2c016(ctx):
    ctx.reset()
    body = {"deployment_id": "d1", "from": 1, "until": 3}
    got = ctx.post("team-token-t1", "/freezes", {**body, "day": 0}, key=newkey()).require(201)
    got.fields({"freeze": {**body, "day": 0}})
    ctx.post("team-token-t2", "/freezes", {**body, "day": 0}, key=newkey()
             ).require(404, "not_found")
    ctx.post(OPS, "/freezes", {**body, "day": 0}, key=newkey()).require(201)
    ctx.post(OPS, "/freezes", {"deployment_id": "nope", "from": 1, "until": 2, "day": 0},
             key=newkey()).require(404, "not_found")
    for bad in ({"from": -1, "until": 2}, {"from": 2, "until": 1},
                {"from": 1, "until": "3"}):
        ctx.post(OPS, "/freezes", {"deployment_id": "d1", **bad, "day": 0}, key=newkey()
                 ).require(422, "validation_failed")
    ctx.call("POST", "/freezes", token=OPS, body={**body, "day": 0}, key=None
             ).require(422, "validation_failed")
    key = newkey()
    a = ctx.post(OPS, "/freezes", {**body, "day": 0}, key=key).require(201)
    b = ctx.post(OPS, "/freezes", {**body, "day": 0}, key=key).require(201)
    assert a.body == b.body
    return {"team_own": 201, "team_other": 404, "ops": 201, "idempotency": True}


@check("S2C017", ["S2-024", "S2-037", "S2-040"])
def s2c017(ctx):
    reset = fleet()
    reset["deployments"][0]["windows"] = list(range(7))  # d1 is upgradable every day
    ctx.reset(reset)
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.2.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.2.0"}]).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0")).require(200)
    # d1 has windows every day; freeze it on days 5..7 inclusive.
    ctx.post(OPS, "/freezes", {"deployment_id": "d1", "from": 5, "until": 7, "day": 0},
             key=newkey()).require(201)
    seen = {}
    for day in range(9):
        plan = ctx.post(OPS, "/plans", {"day": day, "slots": 3}).require(201
             ).fields({"plan": {}})["plan"]
        ups = [u for u in plan["upgrades"] if u["deployment_id"] == "d1"]
        seen[day] = bool(ups)
    assert all(not seen[d] for d in (5, 6, 7)), \
        f"d1 must have no upgrade on every frozen day: {seen}"
    assert seen[0] and seen[4] and seen[8], \
        f"d1 must still be upgradable outside the freeze: {seen}"
    return {"frozen_days": [5, 6, 7], "upgrades_by_day": seen}


# ------------------------------------------------------------------ import (S2C018)

@check("S2C018", ["S2-025", "S2-026", "S2-046"])
def s2c018(ctx):
    # A stage-1-shaped fixture: no ecosystem fields anywhere.
    reset = fleet()
    ctx.reset(reset)
    key = newkey()
    first = ctx.post(FEED, "/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                     key=key).require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0")).require(200)
    ctx.post(OPS, "/plans", {"day": 0, "slots": 1}).require(201)
    doc = ctx.call("GET", "/_test/export", token=OPS, timeout=10).require(200).body
    ctx.call("POST", "/_test/import", body=doc, timeout=10).require(204)
    # The quarter continues past the export's highest day.
    release(ctx, "plain", "libz", "1.2.0", day=1).require(201)
    scan(ctx, "d2", ref("plain", "libz", "1.0.0"), day=1).require(200)
    ctx.post(OPS, "/plans", {"day": 1, "slots": 1}).require(201)
    # A response completed before the export is repeated exactly, even at a later highest day.
    replay = ctx.post(FEED, "/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                      key=key)
    assert replay.status == first.status and replay.body == first.body, \
        f"pre-export response not repeated: {replay.status} {replay.text[:200]!r}"
    return {"import": 204, "continues_from_day": 1, "pre_export_response_replayed": True}


# ------------------------------------------------------------------ volume / restart (S2C019-S2C020)

@check("S2C019", ["S2-051", "S2-052", "S2-015", "S2-024"])
def s2c019(ctx):
    if not ctx.heavy:
        return {"status": "SKIP", "reason": "no --heavy"}
    teams = [f"t{i + 1}" for i in range(20)]
    deployments = [{"deployment_id": f"d{i:03}", "team_id": teams[i % 20],
                    "criticality": i % 5 + 1, "windows": list(range(7))}
                   for i in range(300)]
    reset = {"teams": [{"team_id": t, "token": f"team-token-{t}"} for t in teams],
             "deployments": deployments, "feed_token": FEED, "scanner_token": SCANNER,
             "ops_token": OPS}
    t0 = time.monotonic()
    ctx.reset(reset)
    reset_s = time.monotonic() - t0
    assert reset_s < 10
    packages = [f"lib{i:03}" for i in range(100)]
    ecosystems = [ECOSYSTEMS[i % 4] for i in range(100)]
    for p, e in zip(packages, ecosystems):
        for v in ("1.0.0", "1.1.0"):
            release(ctx, e, p, v).require(201)
        advise(ctx, "ADV-" + p, e, p,
               [{"introduced": None, "fixed": "1.1.0"}], severity=50).require(201)
    for i, dep in enumerate(deployments):
        p = packages[i % 100]
        scan(ctx, dep["deployment_id"], ref(ecosystems[i % 100], p, "1.0.0"), day=1
             ).require(200)
    for i in range(6):
        ctx.post(FEED, "/yanks", {"ecosystem": ecosystems[0], "package": packages[0],
                                  "version": "1.1.0", "day": 1 + i}, key=newkey()
                 ).require(200 if i == 0 else 409)
        ctx.post(OPS, "/freezes", {"deployment_id": deployments[i]["deployment_id"],
                                   "from": 3 + i, "until": 5 + i, "day": 1 + i},
                 key=newkey()).require(201)
    # The yanks/freezes above raise the highest accepted day to 6, so plans must start at 7:
    # a lower day is refused with stale_time (§3) before any plan is made.
    for day in range(7, 30):
        ctx.post(OPS, "/plans", {"day": day, "slots": 1000}).require(201)
    ctx.get(OPS, "/summary").require(200)
    exposures(ctx, limit=500)
    doc = ctx.call("GET", "/_test/export", token=OPS, timeout=10).require(200)
    t0 = time.monotonic()
    ctx.call("POST", "/_test/import", body=doc.body, timeout=10).require(204)
    import_s = time.monotonic() - t0
    assert import_s < 10
    slowest = ctx.slowest
    assert slowest < 1.0, f"slowest request at full volume: {slowest:.3f} s"
    return {"deployments": 300, "packages": 100, "releases": 200, "days": 30,
            "slowest_seconds": round(slowest, 3), "reset_seconds": round(reset_s, 3),
            "import_seconds": round(import_s, 3)}


def _restart(ctx) -> None:
    marker = pathlib.Path(ctx.control_dir) / f"restart-{time.time_ns()}.request"
    marker.write_text("ok", encoding="utf-8")
    done = marker.with_name(marker.name.replace(".request", ".done"))
    deadline = time.monotonic() + 60
    while not done.exists() and time.monotonic() < deadline:
        time.sleep(0.25)
    assert done.exists(), "no restart confirmation within 60 s"
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if ctx.get(None, "/health", timeout=5).status == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise AssertionError("service not healthy 60 s after restart")


@check("S2C020", ["S2-020", "S2-023", "S2-026", "S2-045"])
def s2c020(ctx):
    if not ctx.control_dir:
        return {"status": "SKIP", "reason": "no --control-dir"}
    ctx.reset()
    release(ctx, "wren", "libz", "1.0.0").require(201)
    ykey, fkey = newkey(), newkey()
    y = {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}
    fr = {"deployment_id": "d1", "from": 2, "until": 4, "day": 0}
    first_y = ctx.post(FEED, "/yanks", y, key=ykey).require(200).body
    first_f = ctx.post(OPS, "/freezes", fr, key=fkey).require(201).body
    _restart(ctx)
    ctx.get(None, "/health", timeout=5).require(200)
    again_y = ctx.post(FEED, "/yanks", y, key=ykey).require(200).body
    again_f = ctx.post(OPS, "/freezes", fr, key=fkey).require(201).body
    assert again_y == first_y and again_f == first_f, "yank/freeze lost across SIGKILL restart"
    return {"restart": "SIGKILL", "yank_replayed": True, "freeze_replayed": True}


# ------------------------------------------------------------------ dashboard (S2C030-S2C036)

def _ui_open(ctx, width: int, height: int):
    from playwright import sync_api as pw
    origin = urllib.parse.urlsplit(ctx.base_url)
    args = [f"--unsafely-treat-insecure-origin-as-secure={origin.scheme}://{origin.netloc}"]
    driver = pw.sync_playwright().start()
    browser = driver.chromium.launch(channel="chromium", args=args)
    context = browser.new_context(base_url=ctx.base_url,
                                  viewport={"width": width, "height": height})
    context.set_default_timeout(30_000)
    page = context.new_page()
    external = []
    page.on("request", lambda req: external.append(req.url)
            if urllib.parse.urlsplit(req.url).netloc not in ("", origin.netloc) else None)
    return driver, browser, context, page, external


def _tid(name: str) -> str:
    return f"[data-testid='{name}']"


def _visible(page, selector: str) -> bool:
    loc = page.locator(selector)
    return loc.count() > 0 and loc.first.is_visible()


def _shot(ctx, page, label: str) -> str:
    if not ctx.ui_out:
        return ""
    out = pathlib.Path(ctx.ui_out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"s2-{label}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def _contrast(page, selector: str) -> float | None:
    """Compute the WCAG contrast ratio of an element's own text against its background."""
    def lum(color: str) -> float:
        nums = [int(x) for x in re.findall(r"\d+", color)[:3]]
        if len(nums) < 3:
            return None
        ch = []
        for c in nums:
            c /= 255
            ch.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    js = """(el) => {const s=getComputedStyle(el);let bg=s.backgroundColor;
             let p=el; while((bg==='rgba(0, 0, 0, 0)'||bg==='transparent') && p.parentElement){
             p=p.parentElement; bg=getComputedStyle(p).backgroundColor;}
             if(bg==='rgba(0, 0, 0, 0)'||bg==='transparent') bg='rgb(255, 255, 255)';
             return [s.color,bg];}"""
    colors = page.locator(selector).first.evaluate(js)
    fg, bg = lum(colors[0]), lum(colors[1])
    if fg is None or bg is None:
        return None
    hi, lo = max(fg, bg), min(fg, bg)
    return round((hi + 0.05) / (lo + 0.05), 2)


@check("S2C030", ["S2-027", "S2-028", "S2-034", "S2-036"])
def s2c030(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    ctx.reset()
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        assert _visible(page, _tid("dashboard-token")), "no dashboard-token input"
        assert _visible(page, _tid("dashboard-open")), "no dashboard-open button"
        assert _visible(page, _tid("dashboard-refresh")), "no dashboard-refresh button"
        for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                     "summary-exploited-open", "summary-risk", "exposures", "exposures-ecosystem"):
            assert not _visible(page, _tid(name)), f"{name} visible before dashboard-open"
        assert page.locator("[data-testid^='exposure-d1/']").count() == 0, \
            "exposure-* element visible before dashboard-open"
        paths = [_shot(ctx, page, "desktop-before-open")]
        # A fresh phone-width look at the same state.
        page.set_viewport_size({"width": 390, "height": 844})
        paths.append(_shot(ctx, page, "phone-before-open"))
        assert not external, f"dashboard loaded another host: {external[:3]}"
        return {"elements_present": True, "fleet_hidden_before_open": True,
                "external_hosts": [], "screenshots": paths}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C031", ["S2-029", "S2-048", "S2-035"])
def s2c031(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), "not-the-ops-token")
        page.click(_tid("dashboard-open"))
        page.locator(_tid("dashboard-error")).first.wait_for(state="visible")
        msg = page.locator(_tid("dashboard-error")).first.inner_text().strip()
        assert msg, "dashboard-error visible but has no message"
        assert re.search(r"[A-Za-z]", msg), "error message must be English text"
        for name in ("summary-day", "summary-open-exposures", "summary-overdue",
                     "summary-exploited-open", "summary-risk", "exposures"):
            assert not _visible(page, _tid(name)), f"{name} shown with an error: {name}"
        assert page.locator("[data-testid^='exposure-d1/']").count() == 0, \
            "fleet rows shown with an error"
        return {"error_message": msg[:120], "fleet_hidden": True,
                "screenshot": _shot(ctx, page, "desktop-token-error")}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C032", ["S2-030", "S2-032"])
def s2c032(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    ctx.reset()
    release(ctx, "wren", "libz", "1.0.0").require(201)
    release(ctx, "wren", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=75).require(201)
    scan(ctx, "d1", ref("wren", "libz", "1.0.0")).require(200)
    want = summary(ctx)
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), OPS)
        page.click(_tid("dashboard-open"))
        page.locator(_tid("summary-day")).first.wait_for(state="visible")
        shown = {}
        for name in ("day", "open_exposures", "overdue", "exploited_open", "risk"):
            text = page.locator(_tid("summary-" + name.replace("_", "-"))).first.inner_text().strip()
            assert re.fullmatch(r"\d+", text), f"summary-{name} is not a plain integer: {text!r}"
            shown[name] = int(text)
            assert shown[name] == want[name], f"summary-{name}: {shown[name]} != {want[name]}"
        return {"summary": shown}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C033", ["S2-031", "S2-006"])
def s2c033(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    ctx.reset()
    for e, aid in (("wren", "A1"), ("crane", "A2")):
        release(ctx, e, "libz", "1.0.0").require(201)
        release(ctx, e, "libz", "1.1.0").require(201)
        advise(ctx, aid, e, "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    # A scan replaces everything (§8): both packages go in one scan so both exposures open.
    scan(ctx, "d1", ref("wren", "libz", "1.0.0"),
         ref("crane", "libz", "1.0.0")).require(200)
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), OPS)
        page.click(_tid("dashboard-open"))
        page.locator(_tid("summary-day")).first.wait_for(state="visible")
        select = page.locator(_tid("exposures-ecosystem")).first
        assert select.evaluate("(e)=>e.tagName") == "SELECT", "exposures-ecosystem is not a select"
        values = select.locator("option").evaluate_all("(os)=>os.map(o=>o.value)")
        assert values == ["", "plain", "wren", "heron", "crane"], values
        select.select_option("wren")
        page.wait_for_function("""() => {
            const rows=[...document.querySelectorAll("[data-testid^='exposure-d1/']")]
              .filter(e=>!/-(package|version|due|state)$/.test(e.getAttribute('data-testid')));
            return rows.length===1 && document.querySelector(
              "[data-testid='exposure-d1/A1-package']").textContent.trim()==='wren libz';}""")
        return {"options": values, "filtered_rows": 1}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C034", ["S2-032", "S2-033", "S2-004"])
def s2c034(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    n = 55
    team_ids = [f"t{i + 1}" for i in range(2)]
    reset = {"teams": [{"team_id": t, "token": f"team-token-{t}"} for t in team_ids],
             "deployments": [{"deployment_id": f"d{i:03}", "team_id": team_ids[i % 2],
                              "criticality": 3, "windows": list(range(7))}
                             for i in range(n)],
             "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS}
    ctx.reset(reset)
    for v in ("1.0.0", "1.1.0"):
        release(ctx, "plain", "libz", v).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    for i in range(n):
        scan(ctx, f"d{i:03}", ref("plain", "libz", "1.0.0")).require(200)
    want = exposures(ctx, limit=50)["exposures"][:50]
    assert len(want) == 50
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), OPS)
        page.click(_tid("dashboard-open"))
        page.locator(_tid("summary-day")).first.wait_for(state="visible")
        ids = page.locator("[data-testid^='exposure-d']").evaluate_all("""(els)=>els.map(e=>
            e.getAttribute('data-testid')).filter(t=>!/-(package|version|due|state)$/.test(t))""")
        assert ids == [f"exposure-{e['deployment_id']}/{e['advisory_id']}" for e in want], \
            f"first 50 rows out of order: {ids[:3]} ... {ids[-2:]}"
        for e in want:
            base = f"exposure-{e['deployment_id']}/{e['advisory_id']}"
            assert page.locator(_tid(base + "-package")).inner_text().strip() == "plain libz"
            assert page.locator(_tid(base + "-version")).inner_text().strip() == e["version"]
            due = page.locator(_tid(base + "-due")).inner_text().strip()
            assert re.fullmatch(r"\d+", due) and int(due) == e["fix_by"]
            state = page.locator(_tid(base + "-state")).inner_text().strip()
            expect = "exploited" if e["exploited"] else "overdue" if e["overdue"] else "open"
            assert state == expect, f"{base}-state: {state!r} != {expect!r}"
        return {"rows": len(ids), "first": ids[0], "last": ids[-1], "fields_checked": 4}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C035", ["S2-028", "S2-035"])
def s2c035(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    ctx.reset()
    for e, aid in (("wren", "A1"), ("crane", "A2")):
        release(ctx, e, "libz", "1.0.0").require(201)
        release(ctx, e, "libz", "1.1.0").require(201)
        advise(ctx, aid, e, "libz", [{"introduced": None, "fixed": "1.1.0"}]).require(201)
    # One scan with both packages so both exposures exist and the filter test is meaningful.
    scan(ctx, "d1", ref("wren", "libz", "1.0.0"),
         ref("crane", "libz", "1.0.0")).require(200)
    driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
    try:
        page.goto("/dashboard")
        page.fill(_tid("dashboard-token"), OPS)
        page.click(_tid("dashboard-open"))
        page.locator(_tid("summary-day")).first.wait_for(state="visible")
        # Wait for the initial (unfiltered) exposure list to render before changing the
        # filter. Otherwise two fetches are in flight and the slower all-ecosystems reply can
        # be rendered last, which is a timing edge case unrelated to whether the filter works.
        page.wait_for_function("""()=>!!document.querySelector(
            "[data-testid^='exposure-d1/']")""")
        page.locator(_tid("exposures-ecosystem")).first.select_option("crane")
        page.wait_for_function("""()=>document.querySelector(
            "[data-testid='exposure-d1/A2-package']") && !document.querySelector(
            "[data-testid='exposure-d1/A1-package']")""")
        page.click(_tid("dashboard-refresh"))
        page.wait_for_timeout(300)
        assert page.locator(_tid("dashboard-token")).first.input_value() == OPS, \
            "refresh lost the token"
        assert page.locator(_tid("exposures-ecosystem")).first.input_value() == "crane", \
            "refresh lost the ecosystem filter"
        assert page.locator(_tid("exposure-d1/A2-package")).count() == 1, \
            "refresh did not keep showing the filtered fleet"
        return {"token_kept": True, "filter_kept": "crane"}
    finally:
        context.close(); browser.close(); driver.stop()


@check("S2C036", ["S2-035", "S2-036", "S2-052"])
def s2c036(ctx):
    if not ctx.ui:
        return {"status": "SKIP", "reason": "no --ui"}
    ctx.reset()
    release(ctx, "heron", "libz", "1.0").require(201)
    release(ctx, "heron", "libz", "1.1").require(201)
    advise(ctx, "A1", "heron", "libz", [{"introduced": None, "fixed": "1.1"}],
           severity=95).require(201)
    scan(ctx, "d1", ref("heron", "libz", "1.0")).require(200)
    out = {"states": [], "contrast": {}, "screenshots": []}
    for label, width, height in (("desktop", 1280, 800), ("phone", 390, 844)):
        driver, browser, context, page, external = _ui_open(ctx, width, height)
        try:
            page.goto("/dashboard")
            for state, token in (("before-open", None),
                                 ("token-error", "wrong-token"),
                                 ("open", OPS)):
                if token is not None:
                    page.fill(_tid("dashboard-token"), token)
                    page.click(_tid("dashboard-open"))
                    page.wait_for_timeout(200)
                out["states"].append(f"{label}:{state}")
                out["screenshots"].append(_shot(ctx, page, f"{label}-{state}"))
                assert not external, f"{label}: external host loads {external[:3]}"
            # Required elements have non-zero boxes inside the viewport at both widths.
            for name in ("dashboard-token", "dashboard-open", "dashboard-refresh",
                         "summary-day", "exposures", "exposures-ecosystem",
                         "exposure-d1/A1-package", "exposure-d1/A1-state"):
                box = page.locator(_tid(name)).first.bounding_box()
                assert box and box["width"] > 0 and box["height"] > 0, \
                    f"{label}: {name} has no visible box"
                assert box["x"] >= -1 and box["x"] + box["width"] <= width + 1, \
                    f"{label}: {name} overflows the viewport horizontally"
            for name in ("summary-day", "exposure-d1/A1-package", "exposure-d1/A1-state"):
                ratio = _contrast(page, _tid(name))
                out["contrast"][f"{label}:{name}"] = ratio
                assert ratio is None or ratio >= 4.5, \
                    f"{label}: {name} contrast {ratio} below 4.5"
            # Keyboard: Tab reaches the token input and Enter activates the open button.
            page.goto("/dashboard")
            page.keyboard.press("Tab")
            focused = page.evaluate("()=>document.activeElement.getAttribute('data-testid')")
            assert focused == "dashboard-token", f"first Tab focused {focused!r}"
            page.keyboard.type(OPS)
            page.keyboard.press("Tab")
            assert page.evaluate("()=>document.activeElement.getAttribute('data-testid')") \
                == "dashboard-open", "Tab did not reach dashboard-open"
            page.keyboard.press("Enter")
            page.locator(_tid("summary-day")).first.wait_for(state="visible")
            out["keyboard"] = "Tab/Enter reaches and activates the open control"
        finally:
            context.close(); browser.close(); driver.stop()
    return out


# ------------------------------------------------------------------ runner

# =============================================================== Stage 3 (S3C001-S3C017)

def _req(package, introduced=None, fixed=None):
    return {"package": package, "range": {"introduced": introduced, "fixed": fixed}}


def _rel3(ctx, ecosystem, package, version, day=0, requires=None, key=None):
    body = {"package": package, "version": version, "day": day}
    if ecosystem != "plain":
        body["ecosystem"] = ecosystem
    if requires is not None:
        body["requires"] = requires
    return ctx.post(FEED, "/releases", body, key=key)


def _plan3(ctx, day, slots):
    r = ctx.post(OPS, "/plans", {"day": day, "slots": slots}).require(201)
    return r.body["plan"]["upgrades"]


def _row(page, dep, aid):
    return next((r for r in page.get("exposures", ())
                 if r["deployment_id"] == dep and r["advisory_id"] == aid), None)


@check("S3C001", ["S3-001", "S3-002", "S3-003", "S3-004", "S3-005"])
def s3c001(ctx):
    """Release `requires` shape, bounds, uniqueness, size and echo."""
    ctx.reset()
    _rel3(ctx, "wren", "libz", "1.0.0").require(201).fields(
        {"release": {"package": "libz", "requires": []}})
    _rel3(ctx, "wren", "api", "1.0.0", requires=[_req("libz", "1.0.0", "2.0.0")]).require(201).fields(
        {"release": {"package": "api", "requires": [
            {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]}})
    _rel3(ctx, "wren", "ghostuser", "1.0.0", requires=[_req("notyet", None, None)]).require(201)
    _rel3(ctx, "wren", "big", "1.0.0", requires=[_req(f"p{i}", None, None) for i in range(11)]
          ).require(422, "validation_failed")
    _rel3(ctx, "wren", "self", "1.0.0", requires=[_req("self", None, None)]
          ).require(422, "validation_failed")
    _rel3(ctx, "wren", "dup", "1.0.0", requires=[_req("libz", None, None),
                                                  _req("libz", "1.0.0", None)]
          ).require(422, "validation_failed")
    _rel3(ctx, "wren", "rev", "1.0.0", requires=[_req("libz", "2.0.0", "1.0.0")]
          ).require(422, "validation_failed")
    _rel3(ctx, "wren", "badver", "1.0.0", requires=[_req("libz", "01.0.0", None)]
          ).require(422, "validation_failed")
    _rel3(ctx, "wren", "badpkg", "1.0.0", requires=[_req("Bad", None, None)]
          ).require(422, "validation_failed")
    key = newkey()
    body = {"ecosystem": "wren", "package": "idem", "version": "1.0.0", "day": 0,
            "requires": [_req("libz", None, None)]}
    first = ctx.post(FEED, "/releases", body, key=key).require(201)
    same = ctx.post(FEED, "/releases", body, key=key).require(201)
    assert same.body == first.body, "release with requires is not idempotent"
    return {"release_requires_echo": True, "validation": 422, "idempotent": True}


@check("S3C002", ["S3-006", "S3-007", "S3-008", "S3-009"])
def s3c002(ctx):
    """`via` names top-level packages, in package order, deduplicated, empty for a cycle."""
    ctx.reset()
    for v in ("1.0.0", "1.1.0"):
        _rel3(ctx, "wren", "libz", v).require(201)
    _rel3(ctx, "wren", "api", "1.0.0", requires=[_req("libz", "1.0.0", "2.0.0")]).require(201)
    _rel3(ctx, "wren", "worker", "1.0.0", requires=[_req("libz", "1.0.0", None)]).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("wren", "api", "1.0.0"), ref("wren", "worker", "1.0.0"),
         ref("wren", "libz", "1.0.0"), day=0).require(200)
    scan(ctx, "d2", ref("wren", "libz", "1.0.0"), day=0).require(200)
    page = exposures(ctx)
    assert _row(page, "d1", "A1")["via"] == ["api", "worker"], page
    assert _row(page, "d2", "A1")["via"] == ["libz"], page
    # ecosystem filter and pagination still apply to rows carrying `via`
    eco = exposures(ctx, ecosystem="wren", limit=1)
    assert len(eco["exposures"]) == 1 and "via" in eco["exposures"][0], eco
    # a cycle has no top-level package, so `via` is empty
    ctx.reset()
    _rel3(ctx, "plain", "a", "1.0.0", requires=[_req("b", None, None)]).require(201)
    _rel3(ctx, "plain", "b", "1.0.0", requires=[_req("a", None, None)]).require(201)
    advise(ctx, "A2", "plain", "a", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "a", "1.0.0"), ref("plain", "b", "1.0.0"), day=0).require(200)
    assert _row(exposures(ctx), "d1", "A2")["via"] == [], exposures(ctx)
    return {"via_ordered": True, "via_empty_on_cycle": True, "filter_pagination": True}


@check("S3C003", ["S3-007", "S3-008", "S3-009"])
def s3c003(ctx):
    """`via` follows requirement chains transitively and is updated by later scans."""
    ctx.reset()
    for p in ("leaf", "mid", "top"):
        _rel3(ctx, "wren", p, "1.0.0").require(201)
    _rel3(ctx, "wren", "mid", "1.0.0", requires=[_req("leaf", None, None)]).require(409,
                                                                                     "already_released")
    # release new versions that carry the chain
    _rel3(ctx, "wren", "mid", "2.0.0", requires=[_req("leaf", None, None)]).require(201)
    _rel3(ctx, "wren", "top", "2.0.0", requires=[_req("mid", "1.0.0", None)]).require(201)
    advise(ctx, "A1", "wren", "leaf", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("wren", "top", "2.0.0"), ref("wren", "mid", "2.0.0"),
         ref("wren", "leaf", "1.0.0"), day=0).require(200)
    assert _row(exposures(ctx), "d1", "A1")["via"] == ["top"], exposures(ctx)
    scan(ctx, "d1", ref("wren", "leaf", "1.0.0"), day=1).require(200)
    assert _row(exposures(ctx), "d1", "A1")["via"] == ["leaf"], exposures(ctx)
    return {"transitive_via": True, "via_after_scan": True}


@check("S3C004", ["S3-010", "S3-011", "S3-012"])
def s3c004(ctx):
    """Rule 3 third sentence: an upgrade may not leave a requirement on/of it broken."""
    ctx.reset()
    for v in ("1.0.0", "1.1.0"):
        _rel3(ctx, "plain", "libz", v).require(201)
    _rel3(ctx, "plain", "api", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
    _rel3(ctx, "plain", "api", "2.0.0", requires=[_req("libz", "1.1.0", None)]).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "api", "1.0.0"), ref("plain", "libz", "1.0.0"), day=0).require(200)
    assert _plan3(ctx, 0, 1) == [], "one slot cannot carry the coordinated set"
    # a fresh plan day and reset let the two-slots set close the exposure together
    ctx.reset()
    for v in ("1.0.0", "1.1.0"):
        _rel3(ctx, "plain", "libz", v).require(201)
    _rel3(ctx, "plain", "api", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
    _rel3(ctx, "plain", "api", "2.0.0", requires=[_req("libz", "1.1.0", None)]).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "api", "1.0.0"), ref("plain", "libz", "1.0.0"), day=0).require(200)
    ups = _plan3(ctx, 0, 2)
    got = {(u["package"], u["version"]) for u in ups if u["deployment_id"] == "d1"}
    assert ("libz", "1.1.0") in got and ("api", "2.0.0") in got, ups
    return {"single_upgrade_rejected": True, "coordinated_set": True}


@check("S3C005", ["S3-011", "S3-012"])
def s3c005(ctx):
    """Rule 4: a coordinated minimal set is required when slots permit, not a partial plan."""
    def setup():
        ctx.reset()
        for v in ("1.0.0", "1.1.0", "2.0.0", "3.0.0"):
            _rel3(ctx, "wren", "libz", v).require(201)
        _rel3(ctx, "wren", "api", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
        _rel3(ctx, "wren", "api", "2.0.0", requires=[_req("libz", "1.1.0", None)]).require(201)
        _rel3(ctx, "wren", "worker", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
        _rel3(ctx, "wren", "worker", "2.0.0", requires=[_req("libz", "1.1.0", "2.0.0")]).require(201)
        advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0,
               severity=90).require(201)
        scan(ctx, "d1", ref("wren", "api", "1.0.0"), ref("wren", "worker", "1.0.0"),
             ref("wren", "libz", "1.0.0"), day=0).require(200)
    setup()
    ups = _plan3(ctx, 0, 3)
    got = {(u["package"], u["version"]) for u in ups if u["deployment_id"] == "d1"}
    assert ("libz", "1.1.0") in got and ("api", "2.0.0") in got and ("worker", "2.0.0") in got, ups
    assert ("libz", "2.0.0") not in got, "libz 2.0.0 breaks the worker requirement"
    setup()
    assert _plan3(ctx, 0, 2) == [], "no coordinated set fits in two slots"
    return {"forced_set_three_slots": True, "none_with_two_slots": True}


@check("S3C006", ["S3-010", "S3-011", "S3-012", "S3-013"])
def s3c006(ctx):
    """Coordinated sets still obey yanks, freezes and the slot budget."""
    ctx.reset()
    for v in ("1.0.0", "1.1.0"):
        _rel3(ctx, "plain", "libz", v).require(201)
    _rel3(ctx, "plain", "api", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
    _rel3(ctx, "plain", "api", "2.0.0", requires=[_req("libz", "1.1.0", None)]).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "api", "1.0.0"), ref("plain", "libz", "1.0.0"), day=0).require(200)
    ctx.post(FEED, "/yanks", {"ecosystem": "plain", "package": "libz", "version": "1.1.0",
                              "day": 0}).require(200)
    assert _plan3(ctx, 0, 2) == [], "a yanked fix cannot be part of a coordinated set"
    ctx.reset()
    for v in ("1.0.0", "1.1.0"):
        _rel3(ctx, "plain", "libz", v).require(201)
    _rel3(ctx, "plain", "api", "1.0.0", requires=[_req("libz", None, "1.1.0")]).require(201)
    _rel3(ctx, "plain", "api", "2.0.0", requires=[_req("libz", "1.1.0", None)]).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "api", "1.0.0"), ref("plain", "libz", "1.0.0"), day=0).require(200)
    ctx.post(OPS, "/freezes", {"deployment_id": "d1", "from": 0, "until": 0, "day": 0}).require(201)
    assert _plan3(ctx, 0, 2) == [], "a frozen deployment has no coordinated upgrades"
    return {"yanked_fix": True, "frozen_deployment": True}


@check("S3C007", ["S3-014", "S3-015", "S3-016"])
def s3c007(ctx):
    """`as_of` is an integer 0..highest accepted day, validated after the other params."""
    ctx.reset()
    _rel3(ctx, "plain", "libz", "1.0.0").require(201)
    for bad in (-1, 1, "x", 1.5, None, True):
        ctx.get(OPS, "/exposures", params={"as_of": bad}).require(422, "validation_failed")
    _rel3(ctx, "plain", "libz", "2.0.0", day=2).require(201)
    exposures(ctx, as_of=0)
    exposures(ctx, as_of=2)
    ctx.get(OPS, "/exposures", params={"as_of": 3}).require(422, "validation_failed")
    ctx.get(OPS, "/summary", params={"as_of": 3}).require(422, "validation_failed")
    ctx.get(OPS, "/deployments/d1", params={"as_of": 3}).require(422, "validation_failed")
    ctx.get(OPS, "/exposures", params={"as_of": 0, "limit": 0}).require(422, "validation_failed")
    ctx.get(OPS, "/exposures", params={"as_of": 0, "after": "bad"}).require(422, "validation_failed")
    return {"bounds": True, "three_endpoints": True, "order_after_other_params": True}


@check("S3C008", ["S3-017", "S3-018", "S3-019", "S3-020"])
def s3c008(ctx):
    """As-of exposures show the version, `via`, exploited and overdue of that day."""
    ctx.reset()
    _rel3(ctx, "wren", "libz", "1.0.0").require(201)
    _rel3(ctx, "wren", "api", "1.0.0", requires=[_req("libz", None, None)]).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0,
           severity=90).require(201)
    scan(ctx, "d1", ref("wren", "api", "1.0.0"), ref("wren", "libz", "1.0.0"), day=0).require(200)
    scan(ctx, "d1", ref("wren", "libz", "1.0.0"), day=2).require(200)
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 3}).require(200)
    at0 = _row(exposures(ctx, as_of=0), "d1", "A1")
    assert at0["version"] == "1.0.0" and at0["via"] == ["api"], at0
    assert at0["exploited"] is False and at0["overdue"] is False, at0
    at2 = _row(exposures(ctx, as_of=2), "d1", "A1")
    assert at2["via"] == ["libz"], at2
    at3 = _row(exposures(ctx, as_of=3), "d1", "A1")
    assert at3["exploited"] is True and at3["overdue"] is False, at3
    return {"historical_version": True, "historical_via": True, "historical_flags": True}


@check("S3C009", ["S3-021", "S3-022", "S3-023"])
def s3c009(ctx):
    """As-of summary uses that day's exposures and §11 weights on that day."""
    ctx.reset()
    _rel3(ctx, "plain", "libz", "1.0.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0,
           severity=90).require(201)          # fix_by 7
    advise(ctx, "A2", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0,
           severity=50).require(201)          # fix_by 30
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)   # criticality 3
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 2}).require(200)
    got = ctx.get(OPS, "/summary", params={"as_of": 2}).require(200).body
    assert got["day"] == 2 and got["open_exposures"] == 2, got
    assert got["exploited_open"] == 1 and got["overdue"] == 0, got
    assert got["risk"] == 3 * 90 * 10 + 3 * 50, got
    # `as_of` may not exceed the highest accepted day (§ "Reading the past"). Raise that
    # floor to 8 with an unrelated day-8 release before asking for an overdue snapshot;
    # a release does not change what any deployment runs, so the exposures stay the same.
    _rel3(ctx, "plain", "marker", "1.0.0", day=8).require(201)
    late = ctx.get(OPS, "/summary", params={"as_of": 8}).require(200).body
    assert late["day"] == 8 and late["overdue"] == 1, late
    # A1 (severity 90) has fix_by 7 and is overdue at day 8; A2 (severity 50) has
    # fix_by 30, so it is not overdue and carries no 5x factor at day 8 (§11).
    assert late["risk"] == 3 * 90 * 10 * 5 + 3 * 50, late
    return {"day": True, "counts": True, "risk_weights": True}


@check("S3C010", ["S3-024", "S3-025", "S3-026"])
def s3c010(ctx):
    """As-of deployment shows the criticality, windows, scan and last_scan_day of that day."""
    ctx.reset()
    _rel3(ctx, "plain", "libz", "1.0.0").require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    ctx.post(OPS, "/deployments/d1/changes", {"day": 2, "criticality": 5,
                                              "windows": [1, 4]}).require(200)
    _rel3(ctx, "plain", "libz", "2.0.0", day=3).require(201)
    scan(ctx, "d1", ref("plain", "libz", "2.0.0"), day=3).require(200)
    def at(day):
        return ctx.get(OPS, "/deployments/d1", params={"as_of": day}).require(200).fields(
            {"deployment": {"deployment_id": "d1"}})["deployment"]
    a0 = at(0)
    assert a0["criticality"] == 3 and a0["windows"] == [0] and a0["last_scan_day"] == 0, a0
    assert a0["packages"] == [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], a0
    a2 = at(2)
    assert a2["criticality"] == 5 and a2["windows"] == [1, 4] and a2["last_scan_day"] == 0, a2
    a3 = at(3)
    assert a3["last_scan_day"] == 3 and a3["packages"] == [
        {"ecosystem": "plain", "package": "libz", "version": "2.0.0"}], a3
    return {"settings_history": True, "scan_history": True}


@check("S3C011", ["S3-027", "S3-028", "S3-029", "S3-030"])
def s3c011(ctx):
    """A stage-2 export keeps ecosystems, requires nothing, restores responses and the day floor."""
    if not ctx.previous_base_url:
        return {"status": "SKIP", "reason": "no --previous-base-url (locked stage-2 service)"}
    src = Ctx(Client(ctx.previous_base_url), ctx.previous_base_url)
    src.reset()
    release(src, "wren", "libz", "1.0.0").require(201)
    release(src, "heron", "libz", "2.0").require(201)
    advise(src, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    advise(src, "A2", "heron", "libz", [{"introduced": None, "fixed": "3.0"}], day=0).require(201)
    scan(src, "d1", ref("wren", "libz", "1.0.0"), ref("heron", "libz", "2.0"), day=0).require(200)
    key = newkey()
    body = {"day": 3, "slots": 1}
    first = src.post(OPS, "/plans", body, key=key).require(201)
    exported = src.get(OPS, "/_test/export", timeout=10).require(200).body
    assert "stage2" in str(exported.get("format", "")), exported.get("format")
    floor = exported["payload"]["highest_day"]
    ctx.reset()
    ctx.call("POST", "/_test/import", body=exported, timeout=10).require(204)
    listed = exposures(ctx)
    assert {r["ecosystem"] for r in listed["exposures"]} == {"wren", "heron"}, listed
    assert all(r["via"] == [r["package"]] for r in listed["exposures"]), listed
    for eco, pkg, ver in (("wren", "libz", "1.0.0"), ("heron", "libz", "2.0")):
        # Ask at the day floor: an earlier day would be 409 stale_time before the state
        # check (§4), which would not prove the release itself was restored.
        ctx.post(FEED, "/releases", {"ecosystem": eco, "package": pkg, "version": ver,
                                     "day": floor}).require(409, "already_released")
    repeated = ctx.post(OPS, "/plans", body, key=key).require(201)
    assert repeated.body == first.body, "completed response not restored after import"
    ctx.get(OPS, "/summary", params={"as_of": floor - 1}).require(422, "validation_failed")
    ctx.get(OPS, "/summary", params={"as_of": floor}).require(200)
    return {"ecosystems_kept": True, "requires_nothing": True, "responses_restored": True,
            "as_of_floor": floor}


@check("S3C012", ["S3-031", "S3-032"])
def s3c012(ctx):
    """Requires, via and as_of survive a SIGKILL restart, with completed responses replayed."""
    if not ctx.control_dir:
        return {"status": "SKIP", "reason": "no --control-dir"}
    ctx.reset()
    _rel3(ctx, "wren", "libz", "1.0.0").require(201)
    _rel3(ctx, "wren", "api", "1.0.0", requires=[_req("libz", None, None)]).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("wren", "api", "1.0.0"), ref("wren", "libz", "1.0.0"), day=0).require(200)
    key = newkey()
    first = ctx.post(FEED, "/yanks", {"ecosystem": "wren", "package": "libz", "version": "1.0.0",
                                      "day": 0}, key=key).require(200)
    _restart(ctx)
    ctx.get(None, "/health", timeout=60).require(200).fields({"status": "ok"})
    again = ctx.post(FEED, "/yanks", {"ecosystem": "wren", "package": "libz", "version": "1.0.0",
                                      "day": 0}, key=key).require(200)
    assert again.body == first.body, "yank response lost across restart"
    assert _row(exposures(ctx), "d1", "A1")["via"] == ["api"], "via lost across restart"
    assert ctx.get(OPS, "/summary", params={"as_of": 0}).require(200).body["day"] == 0
    return {"yank_replayed": True, "via_persisted": True, "as_of_persisted": True}


@check("S3C013", ["S3-033"])
def s3c013(ctx):
    """Full-volume quarter with requirements: every response under half the 1 s limit."""
    if not ctx.heavy:
        return {"status": "SKIP", "reason": "no --heavy"}
    folder = str(pathlib.Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import stage3_loss
    q = stage3_loss.make_quarter(stage3_loss.s1.split_seed("stage3-prep", 0), size="full",
                                 kind="requires")
    entry = stage3_loss.play(q, ctx.base_url)
    assert entry["broken"] is None, entry["broken"]
    assert entry["slowest_seconds"] < 0.5, entry["slowest_seconds"]
    return {"full_volume_valid": True, "slowest_seconds": entry["slowest_seconds"]}


@check("S3C014", ["S3-034", "S3-035"])
def s3c014(ctx):
    """The Stage 2 dashboard keeps working on the Stage 3 service."""
    html = ctx.get(None, "/dashboard", timeout=5).require(200).text
    for tid in ("dashboard-token", "dashboard-open", "dashboard-refresh", "dashboard-error",
                "summary-day", "exposures-ecosystem", "exposures"):
        assert tid in html, f"missing data-testid {tid} on /dashboard"
    assert "http://" not in html.replace(ctx.base_url, "") and "https://" not in html, html[:200]
    out = {"dashboard_html": True}
    if ctx.ui:
        driver, browser, context, page, external = _ui_open(ctx, 1280, 800)
        try:
            page.goto("/dashboard")
            paths = [_shot(ctx, page, "s3-desktop-dashboard")]
            page.set_viewport_size({"width": 390, "height": 844})
            paths.append(_shot(ctx, page, "s3-phone-dashboard"))
            assert not external, f"dashboard loaded another host: {external[:3]}"
            out["screenshots"] = paths
        finally:
            context.close(); browser.close(); driver.stop()
    return out


@check("S3C015", ["S3-036", "S3-037"])
def s3c015(ctx):
    """Stage 4 surfaces must not be implemented in stage-3/ (overshoot boundary)."""
    ctx.reset()
    _rel3(ctx, "plain", "libz", "1.0.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    for method, path, body in (
            ("POST", "/advisories/A1/amendments", {"day": 1, "ranges": []}),
            ("POST", "/advisories/A1/withdrawal", {"day": 1}),
            ("POST", "/acceptances", {"deployment_id": "d1", "advisory_id": "A1",
                                      "until": 5, "day": 1}),
            ("POST", "/advisories/A1/exploited", {"day": 1, "since": 0})):
        got = ctx.call(method, path, token=FEED if "advisories" in path else OPS, body=body)
        assert got.status in (404, 422), f"Stage 4 endpoint {method} {path} answered {got.status}"
    for path in ("/exposures", "/summary", "/deployments/d1"):
        got = ctx.get(OPS, path, params={"known": 0})
        assert got.status in (404, 422), f"Stage 4 known param on {path} answered {got.status}"
    return {"stage4_absent": True}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--control-dir", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--report", default=None, help="grader report.json for the overshoot check")
    ap.add_argument("--previous-base-url", default=None,
                    help="locked stage-2 service for the S3C011 import check")
    ap.add_argument("--heavy", action="store_true")
    ap.add_argument("--ui", action="store_true")
    ap.add_argument("--ui-out", default=None, help="folder for dashboard screenshots, under C:\\df\\work")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--out", default=None, help="write JSON results outside the repository")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.list:
        for name, reqs, _ in CHECKS:
            print(f"{name}\t{','.join(reqs)}")
        return 0
    selected = [(n, r, f) for n, r, f in CHECKS if not args.only or n in args.only]
    ctx = Ctx(Client(args.base_url), args.base_url, args.control_dir, args.heavy,
              args.ui, args.ui_out, args.repo, args.report, args.previous_base_url)
    results = []
    for name, reqs, fn in selected:
        started = time.monotonic()
        rec = {"check": name, "requirements": reqs}
        try:
            evidence = fn(ctx)
            if isinstance(evidence, dict) and evidence.get("status") == "SKIP":
                rec.update(status="SKIP", evidence=evidence)
            else:
                rec.update(status="PASS", evidence=evidence)
        except Exception as exc:  # a check's failure is evidence, never a crash of the runner
            rec.update(status="FAIL", error=f"{type(exc).__name__}: {exc}")
        rec["seconds"] = round(time.monotonic() - started, 3)
        results.append(rec)
        print(f"{name}: {rec['status']}  ({rec['seconds']} s)"
              + (f"  {rec['error']}" if rec["status"] == "FAIL" else ""))
    report = {"base_url": args.base_url, "slowest_seconds_all": round(ctx.slowest, 3),
              "checks": results,
              "counts": {s: sum(c["status"] == s for c in results)
                         for s in ("PASS", "FAIL", "SKIP")}}
    if args.out:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"results: {path}")
    return 1 if report["counts"]["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
