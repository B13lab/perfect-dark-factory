#!/usr/bin/env python3
"""Black-box Stage 1 checks for the Exposure service.

Every assertion is derived from the words of `stage-1.md`. The checks never import or
read the implementation: they only send HTTP requests and inspect responses (plus the
presence of the two delivery files for C021). A restart check uses the harness control
directory when one is supplied; without it the check is SKIPped, never guessed.

Usage:
    python notes/checks/stage1_checks.py --list
    python notes/checks/stage1_checks.py --base-url http://127.0.0.1:8080 \
        --out /mnt/c/df/work/own/s1-own-01.json
    python notes/checks/stage1_checks.py --base-url http://svc:8080 \
        --control-dir /out/control --heavy --out ... --only C001 C019
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field

FEED, SCANNER, OPS = "feed-token", "scanner-token", "ops-token"
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\Z")
PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}\Z")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))


def newkey() -> str:
    return uuid.uuid4().hex


def ver(text: str) -> tuple[int, int, int]:
    if not isinstance(text, str):
        raise ValueError(f"not a version: {text!r}")
    found = VERSION_RE.fullmatch(text)
    if not found:
        raise ValueError(f"not a version: {text!r}")
    return tuple(int(p) for p in found.groups())


def inside(v: str, ranges: list) -> bool:
    at = ver(v)
    for r in ranges:
        lo, hi = r.get("introduced"), r.get("fixed")
        if (lo is None or at >= ver(lo)) and (hi is None or at < ver(hi)):
            return True
    return False


def fix_by(opened: int, severity: int) -> int:
    return opened + next(days for floor, days in BANDS if severity >= floor)


def named(got, want):
    """Subset comparison at every depth, exactly as a record check should read it."""
    if isinstance(want, dict) and isinstance(got, dict):
        return {k: named(got.get(k, "(missing)"), v) for k, v in want.items()}
    if isinstance(want, list) and isinstance(got, list) and len(got) == len(want):
        return [named(a, b) for a, b in zip(got, want)]
    return got


@dataclass
class Resp:
    status: int
    body: object
    text: str
    elapsed: float

    def require(self, status: int, code: str | None = None) -> "Resp":
        detail = f"expected {status}{' ' + code if code else ''}, got {self.status} {self.text[:200]!r}"
        assert self.status == status, detail
        if code is not None:
            assert isinstance(self.body, dict) and isinstance(self.body.get("error"), dict), detail
            assert self.body["error"].get("code") == code, detail
        return self

    def fields(self, want: dict) -> dict:
        assert isinstance(self.body, dict), f"body is not an object: {self.text[:200]!r}"
        got = named(self.body, want)
        assert got == want, f"fields differ: {got!r} != {want!r}"
        return got


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def call(self, method: str, path: str, *, token: str | None = None, body=None,
             key: str | None = None, params: dict | None = None,
             timeout: float = 1.0, headers: dict | None = None) -> Resp:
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
        return Resp(status, parsed, raw.decode("utf-8", "replace")[:400], elapsed)

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, **kw):
        return self.call("POST", path, **kw)


@dataclass
class Ctx:
    client: Client
    control_dir: str | None = None
    heavy: bool = False
    repo: str | None = None
    slowest: float = 0.0
    notes: list = field(default_factory=list)

    def c(self, token=None):
        return self.client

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
        body = body if body is not None else fleet()
        resp = self.call("POST", "/_test/reset", body=body, timeout=10)
        return resp.require(204)


CHECKS: list[tuple[str, list[str], object]] = []


def check(name: str, reqs: list[str]):
    def deco(fn):
        CHECKS.append((name, reqs, fn))
        return fn
    return deco


def fleet(deployments=3, teams=2) -> dict:
    team_ids = [f"t{i + 1}" for i in range(teams)]
    criticality = (3, 5, 1)
    windows = ([0, 3], [0, 1, 2, 3, 4, 5, 6], [0])
    return {
        "teams": [{"team_id": t, "token": f"team-token-{t}"} for t in team_ids],
        "deployments": [
            {"deployment_id": f"d{i + 1}", "team_id": team_ids[i % teams],
             "criticality": criticality[i % 3], "windows": list(windows[i % 3])}
            for i in range(deployments)],
        "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS,
    }


def exposures(ctx, token=OPS, **params):
    resp = ctx.get(token, "/exposures", params=params or None)
    resp.require(200)
    assert isinstance(resp.body, dict) and isinstance(resp.body.get("exposures"), list) \
        and isinstance(resp.body.get("has_more"), bool), f"bad page: {resp.text[:200]!r}"
    return resp.body


def all_exposures(ctx, token=OPS, **params):
    rows, after = [], None
    while True:
        page = exposures(ctx, token, **params, **({"after": after} if after else {}))
        rows += page["exposures"]
        if not page["has_more"]:
            return rows
        assert page["exposures"], "has_more with no rows"
        after = f"{page['exposures'][-1]['deployment_id']}/{page['exposures'][-1]['advisory_id']}"


def summary(ctx, token=OPS):
    resp = ctx.get(token, "/summary")
    resp.require(200)
    return resp.body


def setup_libz(ctx, severity=75, introduced="1.0.0", fixed="1.2.0"):
    """libz 1.0.0 and 1.2.0 released; advisory A1; d1 scanned at 1.0.0, all on day 0."""
    for v in ("1.0.0", fixed):
        ctx.post(FEED, "/releases", {"package": "libz", "version": v, "day": 0}).require(201)
    ctx.post(FEED, "/advisories", {
        "advisory_id": "A1", "package": "libz",
        "ranges": [{"introduced": introduced, "fixed": fixed}],
        "severity": severity, "likelihood": 100, "day": 0}).require(201)
    ctx.post(SCANNER, "/deployments/d1/scans", {
        "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}).require(200)


# --------------------------------------------------------------------------- C001-C007

@check("C001", ["R001", "R009", "R012", "R030"])
def c001(ctx):
    t0 = time.monotonic()
    r = ctx.get(None, "/health", timeout=5)
    r.require(200)
    r.fields({"status": "ok"})
    return {"first_healthy_seconds": round(time.monotonic() - t0, 3)}


@check("C002", ["R036", "R041", "R042", "R064"])
def c002(ctx):
    ctx.reset()
    ctx.get("team-token-t1", "/deployments/d1").fields({
        "deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3],
        "packages": [], "last_scan_day": None})
    assert exposures(ctx)["exposures"] == []
    s = summary(ctx)
    assert named(s, {"day": 0, "open_exposures": 0, "overdue": 0,
                     "exploited_open": 0, "risk": 0}) == {
        "day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}, s
    return {"reset": 204, "post_reset_day": 0}


@check("C003", ["R031", "R032", "R033", "R037", "R038", "R039", "R040", "R041"])
def c003(ctx):
    good = fleet()
    bad = [
        {}, [], {"teams": []},
        {**good, "teams": [good["teams"][0], dict(good["teams"][0])]},
        {**good, "deployments": [good["deployments"][0], dict(good["deployments"][0])]},
        {**good, "deployments": [{**good["deployments"][0], "criticality": 0}]},
        {**good, "deployments": [{**good["deployments"][0], "criticality": 6}]},
        {**good, "deployments": [{**good["deployments"][0], "criticality": "3"}]},
        {**good, "deployments": [{**good["deployments"][0], "criticality": 3.5}]},
        {**good, "deployments": [{**good["deployments"][0], "windows": []}]},
        {**good, "deployments": [{**good["deployments"][0], "windows": [7]}]},
        {**good, "deployments": [{**good["deployments"][0], "windows": [-1]}]},
        {**good, "deployments": [{**good["deployments"][0], "windows": [0, 0]}]},
        {**good, "deployments": [{**good["deployments"][0], "windows": "0"}]},
        {**good, "deployments": [{**good["deployments"][0], "team_id": "missing"}]},
        {**good, "teams": [{**good["teams"][0], "token": ""}]},
        {**good, "teams": [{**good["teams"][0], "extra": 1}]},
        {**good, "extra": 1},
    ]
    ctx.reset()
    for i, body in enumerate(bad):
        ctx.call("POST", "/_test/reset", body=body, timeout=10).require(422, "validation_failed")
        # A refused reset must change nothing.
        ctx.get("team-token-t1", "/deployments/d1").fields({"deployment_id": "d1"})
        ctx.notes.append(f"rejected invalid reset {i}")
    return {"invalid_bodies": len(bad)}


@check("C004", ["R043", "R044", "R045", "R046", "R047", "R034", "R035"])
def c004(ctx):
    ctx.reset()
    ctx.call("GET", "/deployments/d1").require(401, "unauthenticated")
    ctx.get("no-such-token", "/deployments/d1").require(401, "unauthenticated")
    ctx.get(FEED, "/deployments/d1").require(403, "forbidden")
    ctx.post(SCANNER, "/releases", {"package": "p", "version": "1.0.0", "day": 0}).require(403, "forbidden")
    ctx.get("team-token-t2", "/deployments/d1").require(404, "not_found")
    ctx.get("team-token-t1", "/deployments/d2").require(404, "not_found")
    ctx.get("team-token-t1", "/deployments/d1").require(200)
    ctx.get("team-token-t1", "/exposures").require(200)
    ctx.post("team-token-t1", "/plans", {"day": 0, "slots": 1}).require(403, "forbidden")
    ctx.get(OPS, "/deployments/d2").require(200)
    ctx.post(FEED, "/releases", {"package": "p", "version": "1.0.0", "day": 0}).require(201)
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 1, "packages": []}).require(200)
    ctx.post(OPS, "/advisories", {"advisory_id": "X", "package": "p", "ranges": [
        {"introduced": None, "fixed": "1.0.0"}], "severity": 50, "likelihood": 1,
        "day": 1}).require(403, "forbidden")
    ctx.get(FEED, "/exposures").require(403, "forbidden")
    ctx.post(FEED, "/plans", {"day": 1, "slots": 1}).require(403, "forbidden")
    ctx.call("POST", "/tokens").require(401, "unauthenticated")
    # Auth is checked before the body: a known but disallowed caller gets 403, not 422.
    ctx.post(FEED, "/plans", {"day": "bad", "slots": -1}).require(403, "forbidden")
    ctx.get(OPS, "/advisories/no-such-id").require(404, "not_found")
    return {"auth_matrix": 17}


@check("C005", ["R022", "R024", "R032"])
def c005(ctx):
    ctx.reset()
    invalid = ["1.0", "1.0.0.0", "01.0.0", "1.00.0", "0.1.00", "-1.0.0", "1.0.-1",
               "1.0.0a", "v1.0.0", "1.0.0 ", " 1.0.0", "1.0.0\n", "1000000000.0.0",
               "", None, 1, "1.0.0/evil", "1..0", "1.0.0.0.0"]
    for v in invalid:
        ctx.post(FEED, "/releases", {"package": "p", "version": v, "day": 0}).require(
            422, "validation_failed")
    for v in ("0.0.0", "999999999.999999999.999999999", "1.10.0"):
        ctx.post(FEED, "/releases", {"package": "p", "version": v, "day": 0}).require(201)
    return {"invalid_versions": len(invalid), "valid_versions": 3}


@check("C006", ["R003", "R023", "R025", "R026", "R033"])
def c006(ctx):
    ctx.reset()
    for v in ("1.9.0", "1.10.0", "1.11.0"):
        ctx.post(FEED, "/releases", {"package": "libz", "version": v, "day": 0}).require(201)

    def advise(aid, ranges):
        return ctx.post(FEED, "/advisories", {"advisory_id": aid, "package": "libz",
                        "ranges": ranges, "severity": 60, "likelihood": 1, "day": 0})

    advise("A1", [{"introduced": "1.9.0", "fixed": "1.10.0"}])
    advise("A2", [{"introduced": None, "fixed": "1.10.0"}])
    advise("A3", [{"introduced": "1.10.0", "fixed": None}])
    ctx.post(SCANNER, "/deployments/d1/scans", {
        "day": 0, "packages": [{"package": "libz", "version": "1.9.0"}]}).require(200)
    ids = {e["advisory_id"] for e in all_exposures(ctx)}
    assert ids == {"A1", "A2"}, ids
    ctx.post(SCANNER, "/deployments/d1/scans", {
        "day": 1, "packages": [{"package": "libz", "version": "1.10.0"}]}).require(200)
    ids = {e["advisory_id"] for e in all_exposures(ctx)}
    assert ids == {"A3"}, ids
    # 1.10.0 must compare newer than 1.9.0: A1's fixed bound closed at 1.10.0.
    for ranges in ([{"introduced": "1.10.0", "fixed": "1.9.0"}],
                   [{"introduced": "1.10.0", "fixed": "1.10.0"}],
                   [{"introduced": "1.9.0", "fixed": "1.10.0", "extra": 1}]):
        advise("BAD", ranges).require(422, "validation_failed")
    advise("BAD2", []).require(422, "validation_failed")
    advise("BAD3", [{"introduced": None, "fixed": None} for _ in range(11)]).require(
        422, "validation_failed")
    return {"range_cases": 4, "numeric_order": "1.10.0 > 1.9.0"}


@check("C007", ["R027", "R028", "R034", "R032"])
def c007(ctx):
    ctx.reset()
    for p in ("Libz", "-libz", "libz_", "lib.z", "a" * 65, "", "a b", "a/b"):
        ctx.post(FEED, "/releases", {"package": p, "version": "1.0.0", "day": 0}).require(
            422, "validation_failed")
    for p in ("a", "a-b", "a0", "a" * 64):
        ctx.post(FEED, "/releases", {"package": p, "version": "1.0.0", "day": 0}).require(201)
    ctx.post(FEED, "/advisories", {"advisory_id": "A_1.2:3-4", "package": "a",
             "ranges": [{"introduced": None, "fixed": "1.0.0"}],
             "severity": 50, "likelihood": 1, "day": 0}).require(201)
    for path in ("/deployments/bad%20id/scans", "/advisories/bad%20id",
                 "/deployments/bad%2Fid"):
        r = ctx.call("GET" if "advisories" in path else "POST", path,
                     token=OPS if "advisories" in path else SCANNER, body={} if "advisories" not in path else None)
        assert 400 <= r.status < 500 and (r.body or {}).get("error", {}).get("code") in (
            "not_found", "validation_failed"), (path, r.status, r.text[:200])
    return {"package_names": 12, "id_forms": 4}


# --------------------------------------------------------------------------- C008-C015

@check("C008", ["R007", "R018", "R019", "R020", "R032"])
def c008(ctx):
    ctx.reset()
    ctx.post(FEED, "/releases", {"package": "p", "version": "1.0.0", "day": 5}).require(201)
    ctx.post(FEED, "/releases", {"package": "p", "version": "1.1.0", "day": 4}).require(
        409, "stale_time")
    assert summary(ctx)["day"] == 5, summary(ctx)
    ctx.post(FEED, "/releases", {"package": "p", "version": "bad", "day": 6}).require(
        422, "validation_failed")
    assert summary(ctx)["day"] == 5
    ctx.post(FEED, "/releases", {"package": "p", "version": "1.0.0", "day": 6}).require(
        409, "already_released")
    assert summary(ctx)["day"] == 5
    ctx.post(FEED, "/releases", {"package": "p", "version": "1.1.0", "day": 6}).require(201)
    assert summary(ctx)["day"] == 6
    for bad in (-1, 1.5, "6", None, True):
        ctx.post(FEED, "/releases", {"package": "q", "version": "1.0.0", "day": bad}).require(
            422, "validation_failed")
    ctx.post(FEED, "/releases", {"package": "q", "version": "1.0.0", "day": 180}).require(201)
    assert summary(ctx)["day"] == 180
    return {"highest_day_after_200_201_only": 180}


@check("C009", ["R053", "R054", "R063"])
def c009(ctx):
    ctx.reset()
    r = ctx.post(FEED, "/releases", {"package": "libz", "version": "1.2.0", "day": 0})
    r.require(201)
    r.fields({"release": {"package": "libz", "version": "1.2.0", "day": 0}})
    ctx.post(FEED, "/releases", {"package": "libz", "version": "1.2.0", "day": 0}).require(
        409, "already_released")
    ctx.post(SCANNER, "/deployments/d1/scans", {
        "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}).require(
        409, "unknown_release")
    return {"duplicate": "already_released", "unknown": "unknown_release"}


@check("C010", ["R055", "R056", "R057", "R058", "R059", "R060", "R034", "R033"])
def c010(ctx):
    ctx.reset()
    body = {"advisory_id": "A1", "package": "no-release-pkg",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 120, "day": 3}
    r = ctx.post(FEED, "/advisories", body)
    r.require(201)
    r.fields({"advisory": {"advisory_id": "A1", "package": "no-release-pkg",
              "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
              "severity": 75, "likelihood": 120, "published_day": 3,
              "exploited_day": None}})
    ctx.post(FEED, "/advisories", body).require(409, "already_exists")
    for change in ({"severity": -1}, {"severity": 101}, {"likelihood": -1},
                   {"likelihood": 1001}, {"severity": 1.5}, {"ranges": []},
                   {"ranges": [{"introduced": None, "fixed": None}] * 11},
                   {"extra": 1}, {"ranges": [{"introduced": None, "fixed": None, "x": 1}]}):
        ctx.post(FEED, "/advisories", {**body, "advisory_id": "V" + newkey()[:6], **change}
                 ).require(422, "validation_failed")
    ctx.post(OPS, "/advisories/A1/exploited", {"day": 9}).require(403, "forbidden")
    r = ctx.post(FEED, "/advisories/A1/exploited", {"day": 9})
    r.require(200)
    r.fields({"advisory": {"advisory_id": "A1", "exploited_day": 9}})
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 10}).require(409, "already_exploited")
    ctx.get(OPS, "/advisories/A1").fields({"advisory": {"advisory_id": "A1", "exploited_day": 9}})
    ctx.get(OPS, "/advisories/no-such").require(404, "not_found")
    return {"advisory_cases": 10}


@check("C011", ["R002", "R061", "R062", "R063", "R064", "R029", "R068"])
def c011(ctx):
    ctx.reset()
    for p in ("libz", "liba"):
        for v in ("1.0.0", "1.2.0"):
            ctx.post(FEED, "/releases", {"package": p, "version": v, "day": 0}).require(201)
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 2, "packages": [
        {"package": "libz", "version": "1.0.0"},
        {"package": "liba", "version": "1.0.0"}]}).require(200)
    ctx.get(OPS, "/deployments/d1").fields({"deployment_id": "d1", "last_scan_day": 2,
        "packages": [{"package": "liba", "version": "1.0.0"},
                     {"package": "libz", "version": "1.0.0"}]})
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 3, "packages": [
        {"package": "libz", "version": "1.0.0"},
        {"package": "libz", "version": "1.2.0"}]}).require(422, "validation_failed")
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 3, "packages": [
        {"package": "liba", "version": "9.9.9"}]}).require(409, "unknown_release")
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 3, "packages": []}).require(200)
    ctx.get(OPS, "/deployments/d1").fields({"last_scan_day": 3, "packages": []})
    return {"replacement": True, "empty_scan": True, "package_order": ["liba", "libz"]}


@check("C012", ["R006", "R065", "R066", "R067", "R087"])
def c012(ctx):
    ctx.reset()
    setup_libz(ctx, severity=80, fixed="1.2.0")
    e = all_exposures(ctx)[0]
    assert (e["opened_day"], e["fix_by"]) == (0, 30), e
    r = ctx.post(OPS, "/deployments/d1/changes", {"day": 2, "criticality": 5})
    r.require(200)
    r.fields({"deployment": {"deployment_id": "d1", "criticality": 5}})
    e2 = [x for x in all_exposures(ctx) if x["deployment_id"] == "d1"][0]
    assert e2["fix_by"] == 30, e2
    assert summary(ctx)["risk"] == 5 * 80, summary(ctx)
    ctx.post(OPS, "/deployments/d1/changes", {"day": 2}).require(422, "validation_failed")
    r = ctx.post(OPS, "/deployments/d1/changes", {"day": 3, "criticality": 1, "windows": [3]})
    r.require(200)
    ctx.get(OPS, "/deployments/d1").fields({"criticality": 1, "windows": [3]})
    ctx.post(OPS, "/deployments/d1/changes", {"day": 0, "criticality": 2}).require(409, "stale_time")
    return {"fix_by_unchanged": 30, "criticality_from_day": 5}


@check("C013", ["R003", "R006", "R029", "R070", "R071", "R072", "R073", "R074", "R075",
                "R076", "R077", "R078", "R079", "R080"])
def c013(ctx):
    ctx.reset()
    for sev, aid, pkg in ((95, "A1", "p1"), (75, "A2", "p2"), (45, "A3", "p3"), (20, "A4", "p4")):
        ctx.post(FEED, "/releases", {"package": pkg, "version": "1.0.0", "day": 0}).require(201)
        ctx.post(FEED, "/releases", {"package": pkg, "version": "2.0.0", "day": 0}).require(201)
        ctx.post(FEED, "/advisories", {"advisory_id": aid, "package": pkg, "ranges": [
            {"introduced": "1.0.0", "fixed": "2.0.0"}], "severity": sev,
            "likelihood": 100, "day": 0}).require(201)
    for dep, pkgs in (("d1", ["p1", "p2"]), ("d2", ["p3"]), ("d3", ["p4"])):
        ctx.post(SCANNER, f"/deployments/{dep}/scans", {"day": 0, "packages": [
            {"package": p, "version": "1.0.0"} for p in pkgs]}).require(200)
    rows = all_exposures(ctx)
    want_order = [("d1", "A1"), ("d1", "A2"), ("d2", "A3"), ("d3", "A4")]
    assert [(r["deployment_id"], r["advisory_id"]) for r in rows] == want_order, rows
    due = {"A1": 7, "A2": 30, "A3": 90, "A4": 180}
    assert all(r["fix_by"] == due[r["advisory_id"]] and r["version"] == "1.0.0"
               and r["opened_day"] == 0 and not r["exploited"] and not r["overdue"]
               for r in rows), rows
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 1}).require(200)
    assert [r for r in all_exposures(ctx) if r["advisory_id"] == "A1"][0]["exploited"] is True
    ctx.post(FEED, "/releases", {"package": "p9", "version": "1.0.0", "day": 40}).require(201)
    assert all(r["overdue"] for r in all_exposures(ctx) if r["fix_by"] < 40)
    assert not any(r["overdue"] for r in all_exposures(ctx) if r["fix_by"] >= 40)
    one = exposures(ctx, params={"deployment_id": "d1"})
    assert [r["deployment_id"] for r in one["exposures"]] == ["d1", "d1"]
    assert exposures(ctx, token="team-token-t1")["exposures"] and all(
        r["deployment_id"] in ("d1", "d3") for r in all_exposures(ctx, "team-token-t1"))
    ctx.get("team-token-t2", "/exposures", params={"deployment_id": "d1"}).require(404, "not_found")
    ctx.get(OPS, "/exposures", params={"deployment_id": "no-such"}).require(404, "not_found")
    for params in ({"limit": 0}, {"limit": 501}, {"after": "bad"}, {"after": "a/b/c"}):
        ctx.get(OPS, "/exposures", params=params).require(422, "validation_failed")
    page = exposures(ctx, params={"limit": 1})
    assert page["has_more"] is True and len(page["exposures"]) == 1, page
    nxt = exposures(ctx, params={"limit": 1, "after": "d1/A1"})
    assert nxt["exposures"][0]["advisory_id"] == "A2", nxt
    # Close A1 on d1, then reopen it later: a new exposure with a new opened_day.
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 41, "packages": [
        {"package": "p1", "version": "2.0.0"}, {"package": "p2", "version": "1.0.0"}]}).require(200)
    assert not [r for r in all_exposures(ctx) if (r["deployment_id"], r["advisory_id"]) == ("d1", "A1")]
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 42, "packages": [
        {"package": "p1", "version": "1.0.0"}, {"package": "p2", "version": "1.0.0"}]}).require(200)
    again = [r for r in all_exposures(ctx) if (r["deployment_id"], r["advisory_id"]) == ("d1", "A1")][0]
    assert again["opened_day"] == 42, again
    return {"exposure_kinds": 4, "reopened_day": 42, "page_size": 1}


@check("C014", ["R004", "R005", "R021", "R023", "R081", "R082", "R083", "R084", "R085"])
def c014(ctx):
    ctx.reset()
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        ctx.post(FEED, "/releases", {"package": "libz", "version": v, "day": 0}).require(201)
    ctx.post(FEED, "/advisories", {"advisory_id": "A1", "package": "libz", "ranges": [
        {"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 80, "likelihood": 1,
        "day": 0}).require(201)
    for dep in ("d1", "d2"):
        ctx.post(SCANNER, f"/deployments/{dep}/scans", {
            "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}).require(200)
    for bad in (-1, 1001, 1.5, "1", None):
        ctx.post(OPS, "/plans", {"day": 0, "slots": bad}).require(422, "validation_failed")
    r = ctx.post(OPS, "/plans", {"day": 0, "slots": 1})
    r.require(201)
    r.fields({"plan": {"day": 0, "slots": 1}})
    ups = r.body["plan"]["upgrades"]
    assert len(ups) <= 1, ups
    assert len({(u["deployment_id"], u["package"]) for u in ups}) == len(ups), ups
    for u in ups:
        assert u["deployment_id"] in ("d1", "d2") and u["package"] == "libz", u
        assert ver(u["version"]) > ver("1.0.0") and ver(u["version"]) < ver("1.3.0"), u
        assert not inside(u["version"], [{"introduced": "1.0.0", "fixed": "1.2.0"}]), u
    # A plan changes nothing a deployment runs.
    ctx.get(OPS, "/deployments/d1").fields({"packages": [{"package": "libz", "version": "1.0.0"}]})
    ctx.post(OPS, "/plans", {"day": 0, "slots": 1}).require(409, "already_planned")
    # Day 1 is outside d1's windows [0,3] but inside d2's: only d2 may be upgraded.
    r = ctx.post(OPS, "/plans", {"day": 1, "slots": 9})
    r.require(201)
    ups1 = r.body["plan"]["upgrades"]
    assert all(u["deployment_id"] != "d1" for u in ups1), ups1
    # Day 3 is inside both windows. Rule 4: with 2 closeable exposures and 2 slots,
    # both must be upgraded.
    r = ctx.post(OPS, "/plans", {"day": 3, "slots": 2})
    r.require(201)
    ups2 = r.body["plan"]["upgrades"]
    assert len(ups2) == 2, ups2
    assert {(u["deployment_id"], u["package"]) for u in ups2} == {
        ("d1", "libz"), ("d2", "libz")}, ups2
    # Carry out day 3's upgrades; the scanner reports the new version and exposure closes.
    for u in ups2:
        ctx.post(SCANNER, f"/deployments/{u['deployment_id']}/scans", {
            "day": 3, "packages": [{"package": "libz", "version": u["version"]}]}).require(200)
    ctx.post(FEED, "/releases", {"package": "z", "version": "1.0.0", "day": 4}).require(201)
    assert [e for e in all_exposures(ctx) if e["advisory_id"] == "A1"] == [], all_exposures(ctx)
    return {"plan0": len(ups), "plan1": len(ups2), "windows_checked": True}


@check("C015", ["R007", "R086", "R087", "R088", "R089"])
def c015(ctx):
    ctx.reset()
    setup_libz(ctx, severity=80, fixed="1.2.0")
    s = summary(ctx)
    assert named(s, {"day": 0, "open_exposures": 1, "overdue": 0,
                     "exploited_open": 0, "risk": 3 * 80}) == {
        "day": 0, "open_exposures": 1, "overdue": 0, "exploited_open": 0,
        "risk": 3 * 80}, s
    ctx.post(OPS, "/deployments/d1/changes", {"day": 1, "criticality": 5}).require(200)
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 2}).require(200)
    ctx.post(FEED, "/releases", {"package": "z", "version": "1.0.0", "day": 31}).require(201)
    s = summary(ctx)
    # day 31 > fix_by 30: overdue factor 5; exploited_day 2 <= 31: factor 10.
    want = {"day": 31, "open_exposures": 1, "overdue": 1, "exploited_open": 1,
            "risk": 5 * 80 * 10 * 5}
    assert named(s, want) == want, s
    ctx.post(SCANNER, "/deployments/d1/scans", {"day": 32, "packages": []}).require(200)
    s = summary(ctx)
    want = {"day": 32, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    assert named(s, want) == want, s
    return {"risk_factors": [3 * 80, 5 * 80 * 10 * 5]}


# --------------------------------------------------------------------------- C016-C021

@check("C016", ["R035", "R048", "R049", "R050", "R051", "R052", "R091", "R092", "R093",
                "R094", "R095"])
def c016(ctx):
    ctx.reset()
    ctx.call("POST", "/releases", token=FEED,
             body={"package": "p", "version": "1.0.0", "day": 0}).require(
        422, "validation_failed")
    for k in ("", "k" * 201):
        ctx.post(FEED, "/releases", {"package": "p", "version": "1.0.0", "day": 0}, key=k).require(
            422, "validation_failed")
    body = {"package": "p", "version": "1.0.0", "day": 0}
    k = newkey()
    first = ctx.post(FEED, "/releases", body, key=k)
    first.require(201)
    again = ctx.post(FEED, "/releases", body, key=k)
    assert (again.status, again.body) == (first.status, first.body), (first, again)
    ctx.post(FEED, "/releases", body, key=newkey()).require(409, "already_released")
    ctx.post(FEED, "/releases", {**body, "version": "1.1.0"}, key=k).require(
        409, "idempotency_key_reuse")
    ctx.post(FEED, "/advisories", {"advisory_id": "A", "package": "p", "ranges": [
        {"introduced": None, "fixed": None}], "severity": 1, "likelihood": 1, "day": 0},
        key=k).require(409, "idempotency_key_reuse")
    # A refusal is remembered too.
    kr = newkey()
    refused = ctx.post(FEED, "/releases", body, key=kr)
    refused.require(409, "already_released")
    again = ctx.post(FEED, "/releases", body, key=kr)
    assert (again.status, again.body) == (refused.status, refused.body), (refused, again)
    # A retry of an earlier request is recognised before the stale-time check.
    ks = newkey()
    older = ctx.post(FEED, "/releases", {"package": "q", "version": "2.0.0", "day": 3}, key=ks)
    older.require(201)
    ctx.post(FEED, "/releases", {"package": "z", "version": "1.0.0", "day": 10}).require(201)
    older_again = ctx.post(FEED, "/releases", {"package": "q", "version": "2.0.0", "day": 3},
                           key=ks)
    assert (older_again.status, older_again.body) == (older.status, older.body), (older, older_again)
    # /tokens: validation, unknown team, token_taken, rotation and key scope.
    ctx.post(OPS, "/tokens", {"role": "feed", "team_id": "t1", "token": "x", "day": 10}).require(
        422, "validation_failed")
    ctx.post(OPS, "/tokens", {"token": "x", "day": 10}).require(422, "validation_failed")
    ctx.post(OPS, "/tokens", {"team_id": "missing", "token": "x", "day": 10}).require(
        404, "not_found")
    ctx.post(OPS, "/tokens", {"role": "feed", "token": FEED, "day": 10}).require(
        409, "token_taken")
    # A key recorded by the feed before rotation must still be its key afterwards.
    k_scope = newkey()
    scope_body = {"package": "scope", "version": "1.0.0", "day": 10}
    scope_first = ctx.post(FEED, "/releases", scope_body, key=k_scope)
    scope_first.require(201)
    new_feed = "feed-token-new-" + newkey()[:8]
    r = ctx.post(OPS, "/tokens", {"role": "feed", "token": new_feed, "day": 10})
    r.require(200)
    assert isinstance(r.body, dict) and new_feed not in json.dumps(r.body), r.text
    ctx.post(FEED, "/releases", {"package": "z", "version": "1.1.0", "day": 10}).require(
        401, "unauthenticated")
    ctx.post(OPS, "/tokens", {"role": "scanner", "token": FEED, "day": 10}).require(
        409, "token_taken")  # held before, even though feed's current token changed
    ctx.post(new_feed, "/releases", {"package": "z", "version": "1.1.0", "day": 10}).require(201)
    scope_again = ctx.post(new_feed, "/releases", scope_body, key=k_scope)
    assert (scope_again.status, scope_again.body) == (scope_first.status, scope_first.body), \
        (scope_first, scope_again)
    return {"token_rotation": True, "key_scope": "caller", "replay_after_stale": True}


@check("C017", ["R097", "R098", "R099"])
def c017(ctx):
    ctx.reset()
    setup_libz(ctx, severity=80)
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 2}).require(200)
    ctx.post(OPS, "/deployments/d1/changes", {"day": 3, "criticality": 4}).require(200)
    ctx.post(OPS, "/plans", {"day": 4, "slots": 1}).require(201)
    key = newkey()
    first = ctx.post(FEED, "/releases", {"package": "saved", "version": "1.0.0", "day": 5}, key=key)
    first.require(201)
    before = summary(ctx)
    exp_before = all_exposures(ctx)
    doc = ctx.call("GET", "/_test/export", token=OPS, timeout=10)
    doc.require(200)
    assert isinstance(doc.body, dict) and doc.body, doc.text
    ctx.reset()
    assert summary(ctx)["day"] == 0
    imp = ctx.call("POST", "/_test/import", body=doc.body, timeout=10)
    imp.require(204)
    assert summary(ctx) == before, (summary(ctx), before)
    assert all_exposures(ctx) == exp_before, (all_exposures(ctx), exp_before)
    replay = ctx.post(FEED, "/releases", {"package": "saved", "version": "1.0.0", "day": 5},
                      key=key)
    assert (replay.status, replay.body) == (first.status, first.body), (replay, first)
    ctx.call("POST", "/_test/import", body={"not": "yours"}, timeout=10).require(
        422, "validation_failed")
    assert summary(ctx) == before, summary(ctx)
    return {"export_bytes": len(json.dumps(doc.body)), "round_trip": True}


@check("C018", ["R016", "R017", "R096"])
def c018(ctx):
    if not ctx.control_dir:
        return {"status": "SKIP", "reason": "no --control-dir; harness restart not available"}
    ctx.reset()
    setup_libz(ctx, severity=70)
    ctx.post(FEED, "/advisories/A1/exploited", {"day": 1}).require(200)
    key = newkey()
    first = ctx.post(FEED, "/releases", {"package": "rk", "version": "1.0.0", "day": 2}, key=key)
    first.require(201)
    before = summary(ctx)
    before_exp = all_exposures(ctx)
    before_dep = ctx.get(OPS, "/deployments/d1").body
    ident = f"{time.time_ns()}"
    folder = pathlib.Path(ctx.control_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"restart-{ident}.request").write_text("")
    done = folder / f"restart-{ident}.done"
    deadline = time.monotonic() + 120
    while not done.exists():
        assert time.monotonic() < deadline, "harness did not restart the service in 120 s"
        time.sleep(0.5)
    assert done.read_text().strip() == "ok", done.read_text()
    deadline = time.monotonic() + 60
    while True:
        try:
            if ctx.call("GET", "/health", timeout=5).status == 200:
                break
        except Exception:
            pass
        assert time.monotonic() < deadline, "no /health 60 s after restart"
        time.sleep(0.25)
    assert summary(ctx) == before, (summary(ctx), before)
    assert all_exposures(ctx) == before_exp, (all_exposures(ctx), before_exp)
    assert ctx.get(OPS, "/deployments/d1").body == before_dep
    replay = ctx.post(FEED, "/releases", {"package": "rk", "version": "1.0.0", "day": 2}, key=key)
    assert (replay.status, replay.body) == (first.status, first.body)
    return {"kill_restart": True, "state": "preserved", "idempotency": "preserved"}


@check("C019", ["R011", "R013", "R015"])
def c019(ctx):
    ctx.reset()
    for p in ("p1", "p2", "p3"):
        for v in ("1.0.0", "2.0.0"):
            ctx.post(FEED, "/releases", {"package": p, "version": v, "day": 0}).require(201)
    ctx.post(FEED, "/advisories", {"advisory_id": "A", "package": "p1", "ranges": [
        {"introduced": None, "fixed": None}], "severity": 50, "likelihood": 1,
        "day": 0}).require(201)
    for d in ("d1", "d2", "d3"):
        ctx.post(SCANNER, f"/deployments/{d}/scans", {"day": 0, "packages": [
            {"package": "p1", "version": "1.0.0"}]}).require(200)
    results = []
    lock = threading.Lock()

    def worker(i):
        if i % 2:
            r = ctx.get(OPS, "/exposures", timeout=1.0)
            want = 200
        else:
            r = ctx.post(SCANNER, "/deployments/d1/scans", {
                "day": 1, "packages": [{"package": "p1", "version": "1.0.0"}]},
                key=f"conc-{i}-{newkey()}", timeout=1.0)
            want = 200
        with lock:
            results.append((r.status, r.elapsed))
            assert r.status == want, f"concurrent request {i}: {r.status} {r.text[:200]!r}"

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(results) == 50 and not any(t.is_alive() for t in threads)
    slowest = max(e for _, e in results)
    assert slowest < 1.0, f"slowest of 50 in-flight requests: {slowest:.3f} s"
    return {"in_flight": 50, "slowest_seconds": round(slowest, 3)}


@check("C020", ["R011", "R014", "R015"])
def c020(ctx):
    if not ctx.heavy:
        return {"status": "SKIP", "reason": "needs --heavy for the full stated volume"}
    teams = [f"t{i:02}" for i in range(20)]
    reset = {"teams": [{"team_id": t, "token": f"tok-{t}"} for t in teams],
             "deployments": [{"deployment_id": f"d{i:03}", "team_id": teams[i % 20],
                              "criticality": i % 5 + 1, "windows": [i % 7]}
                             for i in range(300)],
             "feed_token": FEED, "scanner_token": SCANNER, "ops_token": OPS}
    t0 = time.monotonic()
    ctx.reset(reset)
    reset_s = time.monotonic() - t0
    assert reset_s < 10.0, f"reset took {reset_s:.3f} s"
    packages = [f"lib{i:03}" for i in range(100)]
    # 100 packages x 30 releases = 3,000 releases, the stated maximum.
    for p in packages:
        for i in range(30):
            ctx.post(FEED, "/releases", {"package": p, "version": f"1.0.{i}", "day": 0}).require(201)
    for i in range(600):
        ctx.post(FEED, "/advisories", {"advisory_id": f"ADV-{i:04}",
            "package": packages[i % 100], "ranges": [{"introduced": "1.0.0", "fixed": "1.0.29"}],
            "severity": i % 101, "likelihood": i % 1001, "day": 0}).require(201)
    for d in range(300):
        ctx.post(SCANNER, f"/deployments/d{d:03}/scans", {"day": 1, "packages": [
            {"package": packages[(d + j) % 100], "version": "1.0.0"} for j in range(30)]
        }).require(200)
    ctx.post(FEED, "/releases", {"package": "last", "version": "1.0.0", "day": 179}).require(201)
    ctx.post(OPS, "/plans", {"day": 179, "slots": 1000}).require(201)
    doc = ctx.call("GET", "/_test/export", token=OPS, timeout=10)
    doc.require(200)
    t0 = time.monotonic()
    ctx.call("POST", "/_test/import", body=doc.body, timeout=10).require(204)
    import_s = time.monotonic() - t0
    assert import_s < 10.0, f"import took {import_s:.3f} s"
    slowest = ctx.slowest
    assert slowest < 1.0, f"slowest request at full volume: {slowest:.3f} s"
    return {"deployments": 300, "teams": 20, "packages": 100, "releases": 3000,
            "advisories": 600, "days": 180, "slowest_seconds": round(slowest, 3),
            "reset_seconds": round(reset_s, 3), "import_seconds": round(import_s, 3)}


@check("C021", ["R001", "R008", "R009", "R010", "R102"])
def c021(ctx):
    if not ctx.repo:
        return {"status": "SKIP", "reason": "no --repo given"}
    root = pathlib.Path(ctx.repo)
    dockerfile, runmd = root / "stage-1" / "Dockerfile", root / "stage-1" / "RUN.md"
    assert dockerfile.is_file(), f"missing {dockerfile}"
    assert runmd.is_file(), f"missing {runmd}"
    text = runmd.read_text(encoding="utf-8", errors="replace").lower()
    assert "build" in text and ("run" in text or "start" in text) and text.strip(), \
        "RUN.md must state a build and start command"
    return {"Dockerfile": True, "RUN.md": True,
            "note": "Stage 1 has no browser UI; English requirement applies to room artifacts and free-text messages only"}


# --------------------------------------------------------------------------- runner

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--control-dir", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--heavy", action="store_true")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--out", default=None, help="write JSON results outside the repository")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.list:
        for name, reqs, _ in CHECKS:
            print(f"{name}\t{','.join(reqs)}")
        return 0
    selected = [(n, r, f) for n, r, f in CHECKS if not args.only or n in args.only]
    ctx = Ctx(Client(args.base_url), args.control_dir, args.heavy, args.repo)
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
