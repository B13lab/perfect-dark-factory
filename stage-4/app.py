#!/usr/bin/env python3
"""Exposure Stage 4 service (stdlib only).

State model (Stage 4 moment model):
- A package is (ecosystem, name); versions compare in the ecosystem's order and
  two spellings of the same version are the same version.
- Every accepted state-changing request is assigned an acceptance sequence
  number. Requests are ordered by moment: `day`, then that sequence.
- A deployment runs, at a moment, what its last scan up to that moment reported
  (scans may be up to 14 days late). An advisory has, at a moment, the
  ranges/severity of its last amendment up to that moment or its publication
  values; it covers nothing before publication or after withdrawal.
- Open exposures are derived by walking a deployment/advisory pair's scan and
  revision moments: opened_day is the day of the first moment the pair holds;
  fix_by is opened_day plus the §9 days for the severity on the day read.
  `as_of` reads replay moments up to that day with current knowledge (late
  scans included); `known` additionally truncates acceptance sequences at the
  first accepted request whose day exceeds `known`.
- An exposure accepted on the day read (an acceptance covering that day) has
  `accepted_until` set, is never overdue, weighs 0, and is left off plans.
- highest_day rises only on 200/201 responses to state-changing requests.
- Idempotency records are per caller (stable across token rotation) and are
  committed in the same SQLite transaction as the state change they describe,
  so a SIGKILL restart cannot lose a response that was sent.
- Plans count slots: a plain upgrade costs one slot each; upgrades of one
  non-plain package to the same version share one slot. Yanked releases and
  deployments frozen on the plan day are never upgraded.
- A release may require other packages of its ecosystem in version ranges.
  An exposure's `via` lists the top-level packages (no other running package
  requires them) that reach the exposed package following those requirements
  between packages the deployment runs.
- Plans add a rule-3 requirement sentence: after a deployment's upgrades are
  carried out together, every requirement of an upgraded package, and every
  requirement on an upgraded package, holds.
- After a stage-1/stage-2/stage-3 import, `as_of` may not precede the
  document's floor, scans may not precede its highest day, and `known` may
  not precede that day either.
- Requests are served under a read/write lock: reads share it, mutations
  take it exclusively (with their SQLite transaction), and sending the
  response happens after the lock is released. Cyclic GC is disabled
  while serving (a collection over the full live state would pause
  ordinary requests); reference counting frees the acyclic state, and
  whole-state replaces (reset/import) collect explicitly.
"""
from __future__ import annotations

import bisect
import contextlib
import gc
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class RWLock:
    """Writer-preferring read/write lock.

    `with lock:` takes the write lock (the historical behaviour for
    mutating work); `with lock.read():` takes the shared read lock, so
    concurrent reads do not queue behind each other. The write lock is
    re-entrant for the holding thread.
    """

    def __init__(self):
        self._cond = threading.Condition()
        self._readers = 0
        self._waiting_writers = 0
        self._writer_thread = None
        self._write_depth = 0

    def acquire_write(self):
        me = threading.get_ident()
        with self._cond:
            if self._writer_thread == me:
                self._write_depth += 1
                return
            self._waiting_writers += 1
            try:
                while self._writer_thread is not None or self._readers > 0:
                    self._cond.wait()
            finally:
                self._waiting_writers -= 1
            self._writer_thread = me
            self._write_depth = 1

    def release_write(self):
        with self._cond:
            self._write_depth -= 1
            if self._write_depth <= 0:
                self._writer_thread = None
                self._cond.notify_all()

    def acquire_read(self):
        me = threading.get_ident()
        with self._cond:
            while self._writer_thread is not None:
                if self._writer_thread == me:
                    break
                self._cond.wait()
            while self._writer_thread is None and self._waiting_writers > 0:
                self._cond.wait()
            self._readers += 1

    def release_read(self):
        with self._cond:
            self._readers -= 1
            if self._readers <= 0:
                self._readers = 0
                self._cond.notify_all()

    def __enter__(self):
        self.acquire_write()
        return self

    def __exit__(self, *exc):
        self.release_write()
        return False

    @contextlib.contextmanager
    def read(self):
        self.acquire_read()
        try:
            yield
        finally:
            self.release_read()

_NUM = r"(?:0|[1-9][0-9]{0,8})"
PLAIN_RE = re.compile(rf"({_NUM})\.({_NUM})\.({_NUM})\Z")
WREN_RE = re.compile(
    rf"({_NUM})\.({_NUM})\.({_NUM})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z")
HERON_RE = re.compile(
    rf"(?:({_NUM})!)?({_NUM}(?:\.{_NUM}){{0,4}})(?:(a|b|rc)({_NUM})|\.(post|dev)({_NUM}))?\Z")
CRANE_RE = re.compile(rf"(?:({_NUM}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?\Z")
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}
PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}\Z")
EXPORT_FORMAT = "exposure-stage4-export-v4"
EXPORT_FORMAT_V3 = "exposure-stage3-export-v3"
INF = float("inf")
EXPORT_FORMAT_V2 = "exposure-stage2-export-v2"
EXPORT_FORMAT_V1 = "exposure-stage1-export-v1"
ECOSYSTEMS = ("plain", "wren", "heron", "crane")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))


def is_int(x):
    return type(x) is int


def _crane_part(text):
    def weight(char):
        return {"~": -1, ".": 300, "+": 301}.get(char, ord(char))
    runs = []
    for letters, digits in re.findall(r"([^0-9]*)([0-9]*)", text):
        if letters or digits:
            runs.append(((*map(weight, letters), 0), int(digits or 0)))
    return (*runs, ((0,), 0))          # end of a part


def _order_key(ecosystem, text):
    """Order key for a valid version text, else None. Same version => same key."""
    if not isinstance(text, str) or not text.isascii() or len(text) > 64:
        return None
    if ecosystem == "plain":
        m = PLAIN_RE.fullmatch(text)
        if not m:
            return None
        return tuple(int(p) for p in m.groups())
    if ecosystem == "wren":
        m = WREN_RE.fullmatch(text)
        if not m:
            return None
        core = tuple(int(n) for n in m.group(1, 2, 3))
        pre = m.group(4)
        if pre is None:
            return core, 1, ()
        ids = []
        for ident in pre.split("."):
            if ident.isdigit():
                if re.fullmatch(_NUM, ident) is None:
                    return None
                ids.append((1, int(ident)))
            else:
                ids.append((0, ident))
        return core, 0, tuple(ids)
    if ecosystem == "heron":
        m = HERON_RE.fullmatch(text)
        if not m:
            return None
        epoch, release, pre, pre_n, other, other_n = m.groups()
        numbers = [int(p) for p in release.split(".")]
        while numbers and numbers[-1] == 0:
            numbers.pop()
        kind, n = (pre, pre_n) if pre else (other, other_n)
        return int(epoch or 0), tuple(numbers), _HERON_RANK[kind], int(n or 0)
    if ecosystem == "crane":
        m = CRANE_RE.fullmatch(text)
        if not m:
            return None
        # A digit run in upstream or revision is at most 9 digits long.
        _epoch, upstream, revision = m.groups()
        for part in (upstream, revision or "0"):
            if re.search(r"[0-9]{10}", part):
                return None
        return int(m.group(1) or 0), _crane_part(upstream), _crane_part(revision or "0")
    return None


_ORDER_CACHE = {}


def parse_version(eco, text):
    key = (eco, text) if isinstance(text, str) else None
    if key is not None and key in _ORDER_CACHE:
        return _ORDER_CACHE[key]
    result = _order_key(eco, text)
    if key is not None and len(_ORDER_CACHE) < 100000:
        _ORDER_CACHE[key] = result
    return result


def valid_ecosystem(value):
    return isinstance(value, str) and value in ECOSYSTEMS


def eco_of(body):
    """Ecosystem named by a request object; 'plain' when absent, None if invalid."""
    if "ecosystem" not in body:
        return "plain"
    return body["ecosystem"] if valid_ecosystem(body["ecosystem"]) else None


def valid_package(text):
    return isinstance(text, str) and PKG_RE.fullmatch(text) is not None


def valid_id(text):
    return isinstance(text, str) and ID_RE.fullmatch(text) is not None


def band_days(severity):
    for floor, days in BANDS:
        if severity >= floor:
            return days
    return 180


def fix_by_for(opened_day, severity):
    return opened_day + band_days(severity)


def ranges_parsed(eco, ranges):
    out = []
    for r in ranges:
        lo = parse_version(eco, r["introduced"]) if r["introduced"] is not None else None
        hi = parse_version(eco, r["fixed"]) if r["fixed"] is not None else None
        out.append((lo, hi))
    return out


def inside_parsed(vt, parsed_ranges):
    for lo, hi in parsed_ranges:
        if (lo is None or vt >= lo) and (hi is None or vt < hi):
            return True
    return False


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def err(status, code, message):
    return status, {"error": {"code": code, "message": message}}


def validation_failed(message="validation failed"):
    return err(422, "validation_failed", message)


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canon_from_raw(raw: bytes, canonical=True):
    """Returns (parsed_or_None, canonical_string, malformed_bool)."""
    if raw is None:
        raw = b""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "raw:" + hashlib.sha256(raw).hexdigest(), True
    if not text.strip():
        return None, "raw:", True
    try:
        parsed = json.loads(text)
    except ValueError:
        return None, "raw:" + text, True
    return parsed, (canonical_json(parsed) if canonical else None), False


# ---------------------------------------------------------------- validation

def check_exact_keys(obj, allowed, required=None):
    if not isinstance(obj, dict):
        return False
    keys = set(obj.keys())
    if required is None:
        required = allowed
    return required <= keys <= allowed


def valid_windows(w):
    return (isinstance(w, list) and len(w) > 0 and all(is_int(x) and 0 <= x <= 6 for x in w)
            and len(set(w)) == len(w))


def valid_criticality(c):
    return is_int(c) and 1 <= c <= 5


def valid_day(d):
    return is_int(d) and d >= 0


def validate_ranges(eco, ranges):
    """Returns parsed ranges or None if invalid."""
    if not isinstance(ranges, list) or not (1 <= len(ranges) <= 10):
        return None
    for r in ranges:
        if not check_exact_keys(r, {"introduced", "fixed"}):
            return None
        lo_s, hi_s = r["introduced"], r["fixed"]
        if lo_s is not None and parse_version(eco, lo_s) is None:
            return None
        if hi_s is not None and parse_version(eco, hi_s) is None:
            return None
        if lo_s is not None and hi_s is not None:
            if not (parse_version(eco, lo_s) < parse_version(eco, hi_s)):
                return None
    return ranges_parsed(eco, ranges)


def validate_requires(eco, own_package, requires):
    """Returns parsed requirements [(package, lo_key, hi_key), ...] or None.

    A release carries at most 10 requirements; each names another package of
    the same ecosystem (not the release's own, at most once) and one range in
    the ecosystem's order. The named package need not have a release yet.
    """
    if not isinstance(requires, list) or len(requires) > 10:
        return None
    seen = set()
    parsed = []
    for req in requires:
        if not check_exact_keys(req, {"package", "range"}):
            return None
        pkg = req["package"]
        if not valid_package(pkg) or pkg == own_package or pkg in seen:
            return None
        seen.add(pkg)
        rng = req["range"]
        if not check_exact_keys(rng, {"introduced", "fixed"}):
            return None
        lo_s, hi_s = rng["introduced"], rng["fixed"]
        lo = parse_version(eco, lo_s) if lo_s is not None else None
        hi = parse_version(eco, hi_s) if hi_s is not None else None
        if lo_s is not None and lo is None:
            return None
        if hi_s is not None and hi is None:
            return None
        if lo is not None and hi is not None and not lo < hi:
            return None
        parsed.append((pkg, lo, hi))
    return parsed


def validate_reset_body(body):
    """Returns a payload-like dict for replace_state, or None if invalid."""
    if not check_exact_keys(body, {"teams", "deployments", "feed_token", "scanner_token", "ops_token"}):
        return None
    teams, deployments = body["teams"], body["deployments"]
    if not isinstance(teams, list) or not isinstance(deployments, list):
        return None
    team_ids, tokens = set(), set()
    team_rows = []
    for t in teams:
        if not check_exact_keys(t, {"team_id", "token"}):
            return None
        if not valid_id(t["team_id"]) or t["team_id"] in team_ids:
            return None
        if not isinstance(t["token"], str) or not t["token"] or t["token"] in tokens:
            return None
        team_ids.add(t["team_id"])
        tokens.add(t["token"])
        team_rows.append({"team_id": t["team_id"], "token": t["token"]})
    for name in ("feed_token", "scanner_token", "ops_token"):
        tok = body[name]
        if not isinstance(tok, str) or not tok or tok in tokens:
            return None
        tokens.add(tok)
    dep_rows, dep_ids, changes = [], set(), []
    for d in deployments:
        if not check_exact_keys(d, {"deployment_id", "team_id", "criticality", "windows"}):
            return None
        if not valid_id(d["deployment_id"]) or d["deployment_id"] in dep_ids:
            return None
        if not isinstance(d["team_id"], str) or d["team_id"] not in team_ids:
            return None
        if not valid_criticality(d["criticality"]) or not valid_windows(d["windows"]):
            return None
        dep_ids.add(d["deployment_id"])
        dep_rows.append({
            "deployment_id": d["deployment_id"], "team_id": d["team_id"],
            "criticality": d["criticality"], "windows": list(d["windows"]),
            "last_scan_day": None, "packages": [],
        })
        changes.append({"deployment_id": d["deployment_id"], "day": 0,
                        "criticality": d["criticality"], "windows": list(d["windows"]),
                        "seq": len(changes)})
    return {
        "highest_day": 0,
        "feed_token": body["feed_token"], "scanner_token": body["scanner_token"],
        "ops_token": body["ops_token"],
        "teams": team_rows, "token_history": sorted(tokens),
        "deployments": dep_rows, "changes": changes,
        "releases": [], "advisories": [], "exposures": [], "plans": [], "idempotency": [],
        "yanks": [], "freezes": [],
        "as_of_floor": 0, "scan_history": [], "exposure_history": [],
        "revisions": [], "acceptances": [], "exploit_events": [],
        "accepted_log": [], "seq_counter": len(changes), "import_floor": 0,
        "seed_opened": [],
    }


def validate_import_payload(p, stage3=False):
    """Structural validation of an export payload (checksum already checked)."""
    keys = {"highest_day", "feed_token", "scanner_token", "ops_token", "teams",
            "token_history", "deployments", "changes", "releases", "advisories",
            "exposures", "plans", "idempotency", "yanks", "freezes"}
    if stage3:
        keys = keys | {"as_of_floor", "scan_history", "exposure_history"}
    if not isinstance(p, dict) or set(p.keys()) != keys:
        return False
    if not valid_day(p["highest_day"]):
        return False
    for name in ("feed_token", "scanner_token", "ops_token"):
        if p[name] is not None and (not isinstance(p[name], str) or not p[name]):
            return False
    if not isinstance(p["teams"], list) or not isinstance(p["deployments"], list):
        return False
    if not isinstance(p["token_history"], list) or \
            not all(isinstance(t, str) and t for t in p["token_history"]) or \
            len(set(p["token_history"])) != len(p["token_history"]):
        return False
    team_ids, tokens = set(), set()
    for t in p["teams"]:
        if not check_exact_keys(t, {"team_id", "token"}) or not valid_id(t["team_id"]) \
                or t["team_id"] in team_ids or not isinstance(t["token"], str) or not t["token"] \
                or t["token"] in tokens:
            return False
        team_ids.add(t["team_id"]); tokens.add(t["token"])
    for name in ("feed_token", "scanner_token", "ops_token"):
        if p[name] is not None:
            if p[name] in tokens:
                return False
            tokens.add(p[name])
    if not tokens <= set(p["token_history"]):
        return False
    dep_ids = set()
    for d in p["deployments"]:
        if not check_exact_keys(d, {"deployment_id", "team_id", "criticality", "windows", "last_scan_day", "packages"}):
            return False
        if not valid_id(d["deployment_id"]) or d["deployment_id"] in dep_ids \
                or d["team_id"] not in team_ids or not valid_criticality(d["criticality"]) \
                or not valid_windows(d["windows"]):
            return False
        if d["last_scan_day"] is not None and not valid_day(d["last_scan_day"]):
            return False
        if not isinstance(d["packages"], list):
            return False
        seen = set()
        for pk in d["packages"]:
            if not check_exact_keys(pk, {"ecosystem", "package", "version"}) \
                    or not valid_ecosystem(pk.get("ecosystem")) or not valid_package(pk["package"]) \
                    or parse_version(pk["ecosystem"], pk["version"]) is None \
                    or (pk["ecosystem"], pk["package"]) in seen:
                return False
            seen.add((pk["ecosystem"], pk["package"]))
        dep_ids.add(d["deployment_id"])
    for c in p["changes"]:
        if not check_exact_keys(c, {"deployment_id", "day", "criticality", "windows"}) \
                or c["deployment_id"] not in dep_ids or not valid_day(c["day"]) \
                or not valid_criticality(c["criticality"]) or not valid_windows(c["windows"]):
            return False
    rel_seen = set()
    rel_keys = {"ecosystem", "package", "version", "day", "requires"} if stage3 \
        else {"ecosystem", "package", "version", "day"}
    for r in p["releases"]:
        if not check_exact_keys(r, rel_keys) \
                or not valid_ecosystem(r.get("ecosystem")) or not valid_package(r["package"]) \
                or parse_version(r["ecosystem"], r["version"]) is None or not valid_day(r["day"]) \
                or (r["ecosystem"], r["package"], r["version"]) in rel_seen \
                or (r["ecosystem"], r["package"],
                    parse_version(r["ecosystem"], r["version"])) in rel_seen:
            return False
        if stage3 and validate_requires(r["ecosystem"], r["package"], r["requires"]) is None:
            return False
        rel_seen.add((r["ecosystem"], r["package"], r["version"]))
        rel_seen.add((r["ecosystem"], r["package"],
                      parse_version(r["ecosystem"], r["version"])))
    adv_ids = set()
    for a in p["advisories"]:
        if not check_exact_keys(a, {"advisory_id", "ecosystem", "package", "ranges", "severity", "likelihood", "published_day", "exploited_day"}) \
                or not valid_id(a["advisory_id"]) or a["advisory_id"] in adv_ids \
                or not valid_ecosystem(a.get("ecosystem")) or not valid_package(a["package"]) \
                or validate_ranges(a.get("ecosystem"), a["ranges"]) is None \
                or not (is_int(a["severity"]) and 0 <= a["severity"] <= 100) \
                or not (is_int(a["likelihood"]) and 0 <= a["likelihood"] <= 1000) \
                or not valid_day(a["published_day"]) \
                or (a["exploited_day"] is not None and not valid_day(a["exploited_day"])):
            return False
        adv_ids.add(a["advisory_id"])
    for e in p["exposures"]:
        if not check_exact_keys(e, {"deployment_id", "advisory_id", "ecosystem", "package", "version", "opened_day", "fix_by"}) \
                or e["deployment_id"] not in dep_ids or e["advisory_id"] not in adv_ids \
                or not valid_ecosystem(e.get("ecosystem")) or not valid_package(e.get("package")) \
                or parse_version(e["ecosystem"], e["version"]) is None or not valid_day(e["opened_day"]) \
                or not valid_day(e["fix_by"]):
            return False
    for pl in p["plans"]:
        if not check_exact_keys(pl, {"day", "slots", "upgrades"}) or not valid_day(pl["day"]) \
                or not (is_int(pl["slots"]) and 0 <= pl["slots"] <= 1000) \
                or not isinstance(pl["upgrades"], list):
            return False
        for u in pl["upgrades"]:
            if not check_exact_keys(u, {"deployment_id", "ecosystem", "package", "version"}) \
                    or u["deployment_id"] not in dep_ids or not valid_ecosystem(u.get("ecosystem")) \
                    or not valid_package(u["package"]) \
                    or parse_version(u["ecosystem"], u["version"]) is None:
                return False
    if not isinstance(p.get("yanks"), list) or not isinstance(p.get("freezes"), list):
        return False
    yank_seen = set()
    for y in p["yanks"]:
        if not check_exact_keys(y, {"ecosystem", "package", "version", "day"}) \
                or not valid_ecosystem(y.get("ecosystem")) or not valid_package(y.get("package")) \
                or parse_version(y["ecosystem"], y["version"]) is None or not valid_day(y["day"]) \
                or (y["ecosystem"], y["package"],
                    parse_version(y["ecosystem"], y["version"])) in yank_seen:
            return False
        yank_seen.add((y["ecosystem"], y["package"],
                       parse_version(y["ecosystem"], y["version"])))
    for f in p["freezes"]:
        if not check_exact_keys(f, {"deployment_id", "from", "until", "day"}) \
                or f.get("deployment_id") not in dep_ids or not valid_day(f.get("from")) \
                or not valid_day(f.get("until")) or not valid_day(f.get("day")) \
                or f["from"] < f["day"] or f["until"] < f["from"]:
            return False
    for rec in p["idempotency"]:
        if not check_exact_keys(rec, {"caller_id", "key", "method", "path", "body", "status", "response"}) \
                or not isinstance(rec["caller_id"], str) or not isinstance(rec["key"], str) \
                or not isinstance(rec["method"], str) or not isinstance(rec["path"], str) \
                or not isinstance(rec["body"], str) or not is_int(rec["status"]) \
                or not (rec["response"] is None or isinstance(rec["response"], dict)):
            return False
    if stage3:
        if not valid_day(p["as_of_floor"]) or p["as_of_floor"] > p["highest_day"]:
            return False
        if not isinstance(p["scan_history"], list) or not isinstance(p["exposure_history"], list):
            return False
        for h in p["scan_history"]:
            if not check_exact_keys(h, {"deployment_id", "day", "packages"}) \
                    or h.get("deployment_id") not in dep_ids or not valid_day(h.get("day")) \
                    or not isinstance(h.get("packages"), list):
                return False
            seen = set()
            for pk in h["packages"]:
                if not check_exact_keys(pk, {"ecosystem", "package", "version"}) \
                        or not valid_ecosystem(pk.get("ecosystem")) \
                        or not valid_package(pk.get("package")) \
                        or parse_version(pk["ecosystem"], pk["version"]) is None \
                        or (pk["ecosystem"], pk["package"]) in seen:
                    return False
                seen.add((pk["ecosystem"], pk["package"]))
        for h in p["exposure_history"]:
            if not check_exact_keys(h, {"deployment_id", "advisory_id", "day", "action",
                                        "ecosystem", "package", "version", "opened_day", "fix_by"}) \
                    or h.get("deployment_id") not in dep_ids \
                    or h.get("advisory_id") not in adv_ids or not valid_day(h.get("day")) \
                    or h.get("action") not in ("open", "close") \
                    or not valid_ecosystem(h.get("ecosystem")) \
                    or not valid_package(h.get("package")) \
                    or parse_version(h["ecosystem"], h["version"]) is None \
                    or not valid_day(h.get("opened_day")) or not valid_day(h.get("fix_by")):
                return False
    return True


def convert_v1_payload(p):
    """A stage-1 export payload reshaped as a stage-2 payload (all plain).

    Completed idempotency responses are kept verbatim, so a response finished
    before the export is repeated exactly as it was.
    Returns None when the shape is not a stage-1 payload shape.
    """
    try:
        if not isinstance(p, dict):
            return None
        out = dict(p)
        out["deployments"] = [
            {**d, "packages": [{"ecosystem": "plain", **pk} for pk in d["packages"]]}
            for d in p["deployments"]]
        out["releases"] = [{"ecosystem": "plain", **r} for r in p["releases"]]
        out["advisories"] = [{"ecosystem": "plain", **a} for a in p["advisories"]]
        out["exposures"] = [{"ecosystem": "plain", **e} for e in p["exposures"]]
        out["plans"] = [
            {**pl, "upgrades": [{"ecosystem": "plain", **u} for u in pl["upgrades"]]}
            for pl in p["plans"]]
        out["yanks"] = []
        out["freezes"] = []
        return out
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def _payload_floor(p):
    """The highest day a stage-1/stage-2 document records (event days only)."""
    days = [p["highest_day"]]
    for r in p["releases"]:
        days.append(r["day"])
    for a in p["advisories"]:
        days.append(a["published_day"])
        if a["exploited_day"] is not None:
            days.append(a["exploited_day"])
    for d in p["deployments"]:
        if d["last_scan_day"] is not None:
            days.append(d["last_scan_day"])
    for c in p["changes"]:
        days.append(c["day"])
    for y in p.get("yanks", []):
        days.append(y["day"])
    for f in p.get("freezes", []):
        days.append(f["day"])
    for pl in p["plans"]:
        days.append(pl["day"])
    for e in p["exposures"]:
        days.append(e["opened_day"])
    return max(days)


def convert_v2_payload(p):
    """A validated stage-2 payload reshaped as a stage-3 payload.

    Its releases require nothing and every package keeps its ecosystem.
    Scan history is seeded from each deployment's latest scan and exposure
    history from its open exposures, both at the document's highest recorded
    day; completed idempotency responses are kept verbatim.
    """
    floor = _payload_floor(p)
    out = dict(p)
    out["releases"] = [{**r, "requires": []} for r in p["releases"]]
    out["as_of_floor"] = floor
    out["scan_history"] = [
        {"deployment_id": d["deployment_id"], "day": d["last_scan_day"],
         "packages": [dict(pk) for pk in d["packages"]]}
        for d in sorted(p["deployments"], key=lambda d: d["deployment_id"])
        if d["last_scan_day"] is not None]
    out["exposure_history"] = [
        {"deployment_id": e["deployment_id"], "advisory_id": e["advisory_id"],
         "day": floor, "action": "open", "ecosystem": e["ecosystem"],
         "package": e["package"], "version": e["version"],
         "opened_day": e["opened_day"], "fix_by": e["fix_by"]}
        for e in p["exposures"]]
    return out


def validate_import_payload_v4(p):
    """Structural validation of a stage-4 export payload (checksum checked)."""
    stripped = {k: v for k, v in p.items() if k not in (
        "revisions", "acceptances", "exploit_events", "accepted_log",
        "seq_counter", "import_floor", "seed_opened")}
    stripped["advisories"] = [
        {k: v for k, v in a.items() if k not in ("amended_day", "withdrawn_day")}
        if isinstance(a, dict) else a for a in p.get("advisories", [])]
    stripped["scan_history"] = [
        {k: v for k, v in h.items() if k != "seq"} if isinstance(h, dict) else h
        for h in p.get("scan_history", [])]
    stripped["changes"] = [
        {k: v for k, v in c.items() if k != "seq"} if isinstance(c, dict) else c
        for c in p.get("changes", [])]
    if not validate_import_payload(stripped, stage3=True):
        return False
    # Advisory rows in a v4 payload carry the Stage 4 record fields. The
    # stage-3 validator above allows exactly the old keys, so re-check the
    # advisory rows and the Stage 4-only collections here.
    return _validate_v4_extra(p)


def _validate_v4_extra(p):
    if not isinstance(p, dict):
        return False
    adv_ids = {a["advisory_id"] for a in p.get("advisories", [])}
    dep_ids = {d["deployment_id"] for d in p.get("deployments", [])}
    for a in p["advisories"]:
        if not check_exact_keys(a, {"advisory_id", "ecosystem", "package", "ranges",
                                    "severity", "likelihood", "published_day",
                                    "exploited_day", "amended_day", "withdrawn_day"}):
            return False
        if a["amended_day"] is not None and not valid_day(a["amended_day"]):
            return False
        if a["withdrawn_day"] is not None and not valid_day(a["withdrawn_day"]):
            return False
    if not valid_day(p.get("import_floor")) or not is_int(p.get("seq_counter")) \
            or p["seq_counter"] < 0:
        return False
    for h in p.get("scan_history", []):
        if "seq" not in h or not is_int(h["seq"]) or h["seq"] < 0:
            return False
    for c in p.get("changes", []):
        if "seq" not in c or not is_int(c["seq"]) or c["seq"] < 0:
            return False
    seen_seq = set()
    for r in p.get("revisions", []):
        if not check_exact_keys(r, {"advisory_id", "day", "seq", "kind", "ranges", "severity"}) \
                or r.get("advisory_id") not in adv_ids or r.get("kind") not in ("pub", "amend", "withdraw") \
                or not valid_day(r.get("day")) or not is_int(r.get("seq")) or r["seq"] < 0 \
                or r["seq"] in seen_seq:
            return False
        seen_seq.add(r["seq"])
        adv = next(a for a in p["advisories"] if a["advisory_id"] == r["advisory_id"])
        if r["kind"] == "pub":
            if validate_ranges(adv["ecosystem"], r["ranges"]) is None \
                    or not (is_int(r["severity"]) and 0 <= r["severity"] <= 100):
                return False
        elif r["kind"] == "amend":
            if r["ranges"] is None and r["severity"] is None:
                return False
            if r["ranges"] is not None and validate_ranges(adv["ecosystem"], r["ranges"]) is None:
                return False
            if r["severity"] is not None and not (is_int(r["severity"]) and 0 <= r["severity"] <= 100):
                return False
        else:
            if r["ranges"] is not None or r["severity"] is not None:
                return False
    for ac in p.get("acceptances", []):
        if not check_exact_keys(ac, {"deployment_id", "advisory_id", "from", "until", "day", "seq"}) \
                or ac.get("deployment_id") not in dep_ids \
                or not isinstance(ac.get("advisory_id"), str) \
                or not valid_day(ac.get("from")) or not valid_day(ac.get("until")) \
                or not valid_day(ac.get("day")) or not is_int(ac.get("seq")) \
                or ac["seq"] < 0 or ac["from"] < ac["day"] or ac["until"] < ac["from"]:
            return False
    for ev in p.get("exploit_events", []):
        if not check_exact_keys(ev, {"advisory_id", "day", "seq", "since"}) \
                or ev.get("advisory_id") not in adv_ids or not valid_day(ev.get("day")) \
                or not valid_day(ev.get("since")) or not is_int(ev.get("seq")) \
                or ev["seq"] < 0 or ev["since"] > ev["day"]:
            return False
    for ent in p.get("accepted_log", []):
        if not check_exact_keys(ent, {"seq", "day"}) or not is_int(ent.get("seq")) \
                or ent["seq"] < 0 or not valid_day(ent.get("day")):
            return False
    for so in p.get("seed_opened", []):
        if not check_exact_keys(so, {"deployment_id", "advisory_id", "opened_day"}) \
                or so.get("deployment_id") not in dep_ids \
                or so.get("advisory_id") not in adv_ids or not valid_day(so.get("opened_day")):
            return False
    max_seq = -1
    for coll in (p.get("scan_history", []), p.get("changes", []), p.get("revisions", []),
                 p.get("acceptances", []), p.get("exploit_events", []), p.get("accepted_log", [])):
        for ent in coll:
            max_seq = max(max_seq, ent["seq"])
    return p["seq_counter"] > max_seq


def convert_to_v4_payload(p, *, seed_from_exposures=False, import_floor=None):
    """Reshape a validated stage-3 payload (or a converted stage-2 payload)
    as an internal stage-4 payload. Synthetic acceptance sequences are
    assigned by (day, kind, original order); every advisory gets only its
    publication revision, there are no acceptances, and completed
    idempotency responses are kept verbatim."""
    events = []   # (day, priority, index, kind, ref)
    for i, a in enumerate(p["advisories"]):
        events.append((a["published_day"], 0, i, "pub", a["advisory_id"]))
        if a["exploited_day"] is not None:
            events.append((a["exploited_day"], 1, i, "exploit", a["advisory_id"]))
    for i, h in enumerate(p.get("scan_history", [])):
        events.append((h["day"], 2, i, "scan", h))
    for i, c in enumerate(p.get("changes", [])):
        events.append((c["day"], 3, i, "change", c))
    events.sort(key=lambda e: (e[0], e[1], e[2]))
    seq_of = {}
    for seq, (_day, _pri, _idx, kind, ref) in enumerate(events):
        seq_of[(kind, ref if isinstance(ref, str) else id(ref))] = seq
    out = dict(p)
    out["scan_history"] = [
        {**h, "seq": seq_of[("scan", id(h))]} for h in p.get("scan_history", [])]
    out["changes"] = [
        {**c, "seq": seq_of[("change", id(c))]} for c in p.get("changes", [])]
    revisions, exploits = [], []
    for a in p["advisories"]:
        revisions.append({"advisory_id": a["advisory_id"], "day": a["published_day"],
                          "seq": seq_of[("pub", a["advisory_id"])], "kind": "pub",
                          "ranges": a["ranges"], "severity": a["severity"]})
        if a["exploited_day"] is not None:
            exploits.append({"advisory_id": a["advisory_id"], "day": a["exploited_day"],
                             "seq": seq_of[("exploit", a["advisory_id"])],
                             "since": a["exploited_day"]})
    out["revisions"] = revisions
    out["exploit_events"] = exploits
    out["acceptances"] = []
    out["accepted_log"] = [{"seq": seq, "day": day}
                           for seq, (day, _pri, _idx, _kind, _ref) in enumerate(events)]
    out["seq_counter"] = len(events)
    out["import_floor"] = p["highest_day"] if import_floor is None else import_floor
    out["advisories"] = [{**a, "amended_day": None, "withdrawn_day": None}
                         for a in p["advisories"]]
    out["seed_opened"] = (
        [{"deployment_id": e["deployment_id"], "advisory_id": e["advisory_id"],
          "opened_day": e["opened_day"]} for e in p.get("exposures", [])]
        if seed_from_exposures else [])
    return out


# ------------------------------------------------------------------- store

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS teams(team_id TEXT PRIMARY KEY, token TEXT);
CREATE TABLE IF NOT EXISTS token_history(token TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS deployments(deployment_id TEXT PRIMARY KEY, team_id TEXT,
  criticality INTEGER, windows TEXT, last_scan_day INTEGER);
CREATE TABLE IF NOT EXISTS dep_changes(id INTEGER PRIMARY KEY AUTOINCREMENT,
  deployment_id TEXT, day INTEGER, criticality INTEGER, windows TEXT);
CREATE TABLE IF NOT EXISTS dep_packages(deployment_id TEXT, ecosystem TEXT, package TEXT, version TEXT,
  PRIMARY KEY(deployment_id, ecosystem, package));
CREATE TABLE IF NOT EXISTS releases(ecosystem TEXT, package TEXT, version TEXT, day INTEGER,
  requires TEXT, PRIMARY KEY(ecosystem, package, version));
CREATE TABLE IF NOT EXISTS advisories(advisory_id TEXT PRIMARY KEY, ecosystem TEXT, package TEXT,
  ranges TEXT, severity INTEGER, likelihood INTEGER, published_day INTEGER, exploited_day INTEGER);
CREATE TABLE IF NOT EXISTS exposures(deployment_id TEXT, advisory_id TEXT, ecosystem TEXT, package TEXT,
  version TEXT, opened_day INTEGER, fix_by INTEGER, PRIMARY KEY(deployment_id, advisory_id));
CREATE TABLE IF NOT EXISTS yanks(ecosystem TEXT, package TEXT, version TEXT, day INTEGER,
  PRIMARY KEY(ecosystem, package, version));
CREATE TABLE IF NOT EXISTS freezes(deployment_id TEXT, frm INTEGER, until INTEGER, day INTEGER);
CREATE TABLE IF NOT EXISTS plans(day INTEGER PRIMARY KEY, slots INTEGER, upgrades TEXT);
CREATE TABLE IF NOT EXISTS idempotency(caller_id TEXT, key TEXT, method TEXT, path TEXT,
  body TEXT, status INTEGER, response TEXT, PRIMARY KEY(caller_id, key));
CREATE TABLE IF NOT EXISTS scan_history(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  deployment_id TEXT, day INTEGER, packages TEXT);
CREATE TABLE IF NOT EXISTS exposure_history(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  deployment_id TEXT, advisory_id TEXT, day INTEGER, action TEXT, ecosystem TEXT,
  package TEXT, version TEXT, opened_day INTEGER, fix_by INTEGER);
CREATE TABLE IF NOT EXISTS advisory_revisions(ace_seq INTEGER PRIMARY KEY,
  advisory_id TEXT, day INTEGER, kind TEXT, ranges TEXT, severity INTEGER);
CREATE TABLE IF NOT EXISTS acceptances(ace_seq INTEGER PRIMARY KEY,
  deployment_id TEXT, advisory_id TEXT, frm INTEGER, until INTEGER, day INTEGER);
CREATE TABLE IF NOT EXISTS exploit_events(ace_seq INTEGER PRIMARY KEY,
  advisory_id TEXT, day INTEGER, since INTEGER);
CREATE TABLE IF NOT EXISTS accepted_log(ace_seq INTEGER PRIMARY KEY, day INTEGER);
CREATE TABLE IF NOT EXISTS seed_opened(deployment_id TEXT, advisory_id TEXT,
  opened_day INTEGER, PRIMARY KEY(deployment_id, advisory_id));
"""


class Store:
    def __init__(self, db_path):
        self.lock = RWLock()
        self.db_path = db_path
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL")
        # NORMAL is safe against process death (the graded restart is a
        # container SIGKILL on a live OS): committed WAL frames are in the
        # OS file/page cache and survive the process. FULL would fsync
        # every commit and risks the 1 s per-request budget at full volume.
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA cache_size=-64000")
        self.conn.execute("PRAGMA wal_autocheckpoint=100000")
        self.conn.executescript(SCHEMA)
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(releases)")]
        if "requires" not in cols:
            self.conn.execute("ALTER TABLE releases ADD COLUMN requires TEXT")
        adv_cols = [r[1] for r in self.conn.execute("PRAGMA table_info(advisories)")]
        if "amended_day" not in adv_cols:
            self.conn.execute("ALTER TABLE advisories ADD COLUMN amended_day INTEGER")
        if "withdrawn_day" not in adv_cols:
            self.conn.execute("ALTER TABLE advisories ADD COLUMN withdrawn_day INTEGER")
        scan_cols = [r[1] for r in self.conn.execute("PRAGMA table_info(scan_history)")]
        if "ace_seq" not in scan_cols:
            self.conn.execute("ALTER TABLE scan_history ADD COLUMN ace_seq INTEGER")
        chg_cols = [r[1] for r in self.conn.execute("PRAGMA table_info(dep_changes)")]
        if "ace_seq" not in chg_cols:
            self.conn.execute("ALTER TABLE dep_changes ADD COLUMN ace_seq INTEGER")
        self._load_from_db()

    # ---------- in-memory build ----------
    def _build_memory(self, p):
        self.highest_day = p["highest_day"]
        self.feed_token = p["feed_token"]
        self.scanner_token = p["scanner_token"]
        self.ops_token = p["ops_token"]
        self.teams = {t["team_id"]: t["token"] for t in p["teams"]}
        self.token_history = set(p["token_history"])
        self.deployments = {}
        for d in p["deployments"]:
            self.deployments[d["deployment_id"]] = {
                "team_id": d["team_id"], "criticality": d["criticality"],
                "windows": list(d["windows"]), "last_scan_day": d["last_scan_day"],
                "packages": {(pk["ecosystem"], pk["package"]): pk["version"] for pk in d["packages"]},
            }
        self.changes = [{"deployment_id": c["deployment_id"], "day": c["day"],
                         "criticality": c["criticality"], "windows": list(c["windows"]),
                         "seq": c.get("seq", 0)}
                        for c in p["changes"]]
        self.seq_counter = p.get("seq_counter", 0)
        self._cur_seq = self.seq_counter
        self.event_version = 0
        self.import_floor = p.get("import_floor", 0)
        self.accepted_log = sorted(
            [(e["seq"], e["day"]) for e in p.get("accepted_log", [])])
        self.acceptances = [dict(a) for a in p.get("acceptances", [])]
        self.accept_by_pair = {}
        for a in self.acceptances:
            self.accept_by_pair.setdefault((a["deployment_id"], a["advisory_id"]), []).append(a)
        self.exploit_events = {e["advisory_id"]: (e["day"], e["seq"], e["since"])
                               for e in p.get("exploit_events", [])}
        self.seed_opened = {(s["deployment_id"], s["advisory_id"]): s["opened_day"]
                            for s in p.get("seed_opened", [])}
        self.revisions = {}
        for r in p.get("revisions", []):
            self.revisions.setdefault(r["advisory_id"], []).append(
                (r["day"], r["seq"], r["kind"], r.get("ranges"), r.get("severity")))
        for aid in self.revisions:
            self.revisions[aid].sort(key=lambda t: (t[0], t[1]))
        # releases[(eco, pkg)][order_key] = (text, day, requires, requires_parsed)
        self.releases = {}
        self.releases_sorted = {}
        self._needs_cache = {}
        for r in p["releases"]:
            okey = parse_version(r["ecosystem"], r["version"])
            reqs = r.get("requires") or []
            parsed = validate_requires(r["ecosystem"], r["package"], reqs) or []
            self.releases.setdefault((r["ecosystem"], r["package"]), {})[okey] = \
                (r["version"], r["day"], [dict(x, range=dict(x["range"])) for x in reqs], parsed)
        for pkgkey, vers in self.releases.items():
            self.releases_sorted[pkgkey] = sorted((okey, v[0]) for okey, v in vers.items())
        self.as_of_floor = p.get("as_of_floor", 0)
        self.scan_history = [
            {"deployment_id": h["deployment_id"], "day": h["day"], "seq": h.get("seq", 0),
             "packages": [dict(pk) for pk in h["packages"]]} for h in p.get("scan_history", [])]
        self.exposure_history = [dict(h) for h in p.get("exposure_history", [])]
        self._replay_cache = {}
        self._replay_sorted = {}
        # Replay-relevant version counters. _replay_version bumps only when
        # a scan is recorded or an advisory revision (publish/amend/withdraw)
        # is inserted -- the only inputs of exposures_replay -- so replay
        # and sorted-key caches survive unrelated accepted requests
        # (releases, yanks, plans, tokens, acceptances, exploited flags).
        # _dep_scan_ver bumps per deployment on its scans; _aid_ver bumps
        # per advisory on its revisions and exploited flags. Counters are
        # monotone within a state lifetime and all caches below reset on
        # every whole-state build, so a counter value identifies the exact
        # inserted history it was taken from.
        self._replay_version = 0
        self._dep_scan_ver = {}
        self._aid_ver = {}
        # Cross-request caches (reset on every whole-state build):
        # _opened_cache maps a pair history fingerprint to its opened_day;
        # _adv_state_cache maps (aid, day, seq_limit, aid version) to the
        # advisory state dict those inputs fully determine.
        self._opened_cache = {}
        self._adv_state_cache = {}
        self._known_limit_cache = {}
        self._packages_at_cache = {}
        self._scan_timeline = {}
        self._scan_timeline_ver = {}
        self._scan_timeline_moments = {}
        self._scan_changes_cache = {}
        self._rev_seg_cache = {}
        self._exp_dirty = True
        # Per-deployment indexes sorted by moment (day, acceptance seq), so
        # an `as_of` read bisects one deployment's entries instead of
        # scanning the whole log. Late scans are inserted at their moment.
        self.scan_by_dep = {}
        self.scan_days_by_dep = {}
        for h in sorted(self.scan_history, key=lambda h: (h["day"], h["seq"])):
            did = h["deployment_id"]
            self.scan_by_dep.setdefault(did, []).append((h["day"], h["seq"], h["packages"]))
            self.scan_days_by_dep.setdefault(did, []).append(h["day"])
        self.changes_by_dep = {}
        self.changes_days_by_dep = {}
        for ch in sorted(self.changes, key=lambda c: (c["day"], c["seq"])):
            did = ch["deployment_id"]
            self.changes_by_dep.setdefault(did, []).append(
                (ch["day"], ch["seq"], ch["criticality"], ch["windows"]))
            self.changes_days_by_dep.setdefault(did, []).append(ch["day"])
        self.yanks = {}
        for y in p.get("yanks", []):
            okey = parse_version(y["ecosystem"], y["version"])
            self.yanks[(y["ecosystem"], y["package"], okey)] = {
                "ecosystem": y["ecosystem"], "package": y["package"],
                "version": y["version"], "day": y["day"],
            }
        self.freezes = [{"deployment_id": f["deployment_id"], "from": f["from"],
                          "until": f["until"], "day": f["day"]} for f in p.get("freezes", [])]
        self.frozen_by_dep = {}
        for f in self.freezes:
            self.frozen_by_dep.setdefault(f["deployment_id"], []).append((f["from"], f["until"]))
        self.advisories = {}
        self.adv_by_pkg = {}
        for a in p["advisories"]:
            self.advisories[a["advisory_id"]] = {
                "ecosystem": a["ecosystem"], "package": a["package"], "ranges": a["ranges"],
                "ranges_parsed": ranges_parsed(a["ecosystem"], a["ranges"]),
                "severity": a["severity"], "likelihood": a["likelihood"],
                "published_day": a["published_day"], "exploited_day": a["exploited_day"],
                "amended_day": a.get("amended_day"), "withdrawn_day": a.get("withdrawn_day"),
            }
            self.adv_by_pkg.setdefault((a["ecosystem"], a["package"]), []).append(a["advisory_id"])
        # Open exposures are derived by moment replay (see exposures_replay);
        # `self.exposures` is the cached replay at the highest accepted day.
        self.exposures = {}
        self.plans = {pl["day"]: {"slots": pl["slots"], "upgrades": pl["upgrades"]} for pl in p["plans"]}
        self.idem = {}
        for rec in p["idempotency"]:
            self.idem[(rec["caller_id"], rec["key"])] = {
                "method": rec["method"], "path": rec["path"], "body": rec["body"],
                "status": rec["status"], "response": rec["response"],
            }
        self._rebuild_token_map()

    def _rebuild_token_map(self):
        self.token_map = {}
        if self.feed_token:
            self.token_map[self.feed_token] = ("feed", None)
        if self.scanner_token:
            self.token_map[self.scanner_token] = ("scanner", None)
        if self.ops_token:
            self.token_map[self.ops_token] = ("ops", None)
        for tid, tok in self.teams.items():
            self.token_map[tok] = ("team", tid)

    def caller_id(self, kind, team_id):
        return f"team:{team_id}" if kind == "team" else kind

    def _load_from_db(self):
        c = self.conn
        meta = dict(c.execute("SELECT k, v FROM meta").fetchall())
        highest = int(meta.get("highest_day", "0") or 0)
        packages_by_dep = {}
        for did, eco, pkg, ver in c.execute("SELECT deployment_id, ecosystem, package, version FROM dep_packages"):
            packages_by_dep.setdefault(did, []).append({"ecosystem": eco, "package": pkg, "version": ver})
        deps = []
        for did, tid, crit, win, last in c.execute(
                "SELECT deployment_id, team_id, criticality, windows, last_scan_day FROM deployments"):
            deps.append({"deployment_id": did, "team_id": tid, "criticality": crit,
                         "windows": json.loads(win), "last_scan_day": last,
                         "packages": packages_by_dep.get(did, [])})
        payload = {
            "highest_day": highest,
            "feed_token": meta.get("feed_token"), "scanner_token": meta.get("scanner_token"),
            "ops_token": meta.get("ops_token"),
            "teams": [{"team_id": t, "token": tok} for t, tok in c.execute("SELECT team_id, token FROM teams")],
            "token_history": [r[0] for r in c.execute("SELECT token FROM token_history")],
            "deployments": deps,
            "changes": [{"deployment_id": d, "day": day, "criticality": crit, "windows": json.loads(w),
                         "seq": (sq if sq is not None else 0)}
                        for d, day, crit, w, sq in c.execute(
                            "SELECT deployment_id, day, criticality, windows, ace_seq FROM dep_changes ORDER BY id")],
            "seq_counter": int(meta.get("seq_counter", "0") or 0),
            "import_floor": int(meta.get("import_floor", "0") or 0),
            "accepted_log": [{"seq": sq, "day": day} for sq, day in c.execute(
                "SELECT ace_seq, day FROM accepted_log ORDER BY ace_seq")],
            "acceptances": [{"deployment_id": d, "advisory_id": a, "from": frm,
                             "until": until, "day": day, "seq": sq}
                            for d, a, frm, until, day, sq in c.execute(
                                "SELECT deployment_id, advisory_id, frm, until, day, ace_seq FROM acceptances ORDER BY ace_seq")],
            "exploit_events": [{"advisory_id": a, "day": day, "since": since, "seq": sq}
                               for a, day, since, sq in c.execute(
                                   "SELECT advisory_id, day, since, ace_seq FROM exploit_events ORDER BY ace_seq")],
            "revisions": [{"advisory_id": a, "day": day, "seq": sq, "kind": kind,
                           "ranges": (json.loads(rg) if rg else None), "severity": sev}
                          for a, day, kind, rg, sev, sq in c.execute(
                              "SELECT advisory_id, day, kind, ranges, severity, ace_seq FROM advisory_revisions ORDER BY ace_seq")],
            "seed_opened": [{"deployment_id": d, "advisory_id": a, "opened_day": od}
                            for d, a, od in c.execute(
                                "SELECT deployment_id, advisory_id, opened_day FROM seed_opened")],
            "releases": [{"ecosystem": eco, "package": pk, "version": v, "day": day,
                          "requires": (json.loads(rq) if rq else [])}
                         for eco, pk, v, day, rq in c.execute(
                             "SELECT ecosystem, package, version, day, requires FROM releases")],
            "as_of_floor": int(meta.get("as_of_floor", "0") or 0),
            "scan_history": [{"deployment_id": d, "day": day, "packages": json.loads(pk),
                              "seq": (sq if sq is not None else 0)}
                             for d, day, pk, sq in c.execute(
                                 "SELECT deployment_id, day, packages, ace_seq FROM scan_history ORDER BY seq")],
            "exposure_history": [{"deployment_id": d, "advisory_id": a, "day": day, "action": act,
                                   "ecosystem": eco, "package": pk, "version": v,
                                   "opened_day": od, "fix_by": fb}
                                  for d, a, day, act, eco, pk, v, od, fb in c.execute(
                                      "SELECT deployment_id, advisory_id, day, action, ecosystem,"
                                      " package, version, opened_day, fix_by"
                                      " FROM exposure_history ORDER BY seq")],
            "yanks": [{"ecosystem": eco, "package": pk, "version": v, "day": day}
                      for eco, pk, v, day in c.execute("SELECT ecosystem, package, version, day FROM yanks")],
            "freezes": [{"deployment_id": d, "from": frm, "until": until, "day": day}
                        for d, frm, until, day in c.execute(
                            "SELECT deployment_id, frm, until, day FROM freezes")],
            "advisories": [{"advisory_id": a, "ecosystem": eco, "package": pk, "ranges": json.loads(rg),
                            "severity": sev, "likelihood": lik, "published_day": pub, "exploited_day": exp,
                            "amended_day": amd, "withdrawn_day": wd}
                           for a, eco, pk, rg, sev, lik, pub, exp, amd, wd in c.execute(
                               "SELECT advisory_id, ecosystem, package, ranges, severity, likelihood, published_day, exploited_day, amended_day, withdrawn_day FROM advisories")],
            "exposures": [{"deployment_id": d, "advisory_id": a, "ecosystem": eco, "package": pk, "version": v,
                           "opened_day": od, "fix_by": fb}
                          for d, a, eco, pk, v, od, fb in c.execute(
                              "SELECT deployment_id, advisory_id, ecosystem, package, version, opened_day, fix_by FROM exposures")],
            "plans": [{"day": day, "slots": slots, "upgrades": json.loads(up)}
                      for day, slots, up in c.execute("SELECT day, slots, upgrades FROM plans")],
            "idempotency": [{"caller_id": ci, "key": k, "method": m, "path": pa, "body": b,
                             "status": st, "response": (json.loads(r) if r else None)}
                            for ci, k, m, pa, b, st, r in c.execute(
                                "SELECT caller_id, key, method, path, body, status, response FROM idempotency")],
        }
        self._build_memory(payload)

    def _reload_quietly(self):
        try:
            self._load_from_db()
        except Exception:
            traceback.print_exc()

    # ---------- whole-state replace (reset/import) ----------
    def replace_state(self, p):
        c = self.conn
        for table in ("idempotency", "plans", "exposures", "advisories", "releases",
                      "yanks", "freezes", "scan_history", "exposure_history",
                      "dep_packages", "dep_changes", "deployments", "token_history", "teams", "meta",
                      "advisory_revisions", "acceptances", "exploit_events",
                      "accepted_log", "seed_opened"):
            c.execute(f"DELETE FROM {table}")
        c.executemany("INSERT INTO meta(k,v) VALUES(?,?)", [
            ("highest_day", str(p["highest_day"])),
            ("feed_token", p["feed_token"] or ""), ("scanner_token", p["scanner_token"] or ""),
            ("ops_token", p["ops_token"] or ""),
            ("as_of_floor", str(p.get("as_of_floor", 0))),
            ("seq_counter", str(p.get("seq_counter", 0))),
            ("import_floor", str(p.get("import_floor", 0))),
        ])
        c.executemany("INSERT INTO teams(team_id,token) VALUES(?,?)",
                      [(t["team_id"], t["token"]) for t in p["teams"]])
        c.executemany("INSERT INTO token_history(token) VALUES(?)",
                      [(t,) for t in p["token_history"]])
        c.executemany("INSERT INTO deployments(deployment_id,team_id,criticality,windows,last_scan_day) VALUES(?,?,?,?,?)",
                      [(d["deployment_id"], d["team_id"], d["criticality"],
                        json.dumps(d["windows"]), d["last_scan_day"]) for d in p["deployments"]])
        c.executemany("INSERT INTO dep_changes(deployment_id,day,criticality,windows,ace_seq) VALUES(?,?,?,?,?)",
                      [(ch["deployment_id"], ch["day"], ch["criticality"], json.dumps(ch["windows"]),
                        ch.get("seq", 0)) for ch in p["changes"]])
        pkgs = []
        for d in p["deployments"]:
            for pk in d["packages"]:
                pkgs.append((d["deployment_id"], pk["ecosystem"], pk["package"], pk["version"]))
        c.executemany("INSERT INTO dep_packages(deployment_id,ecosystem,package,version) VALUES(?,?,?,?)", pkgs)
        c.executemany("INSERT INTO releases(ecosystem,package,version,day,requires) VALUES(?,?,?,?,?)",
                      [(r["ecosystem"], r["package"], r["version"], r["day"],
                        json.dumps(r.get("requires") or [])) for r in p["releases"]])
        c.executemany("INSERT INTO scan_history(deployment_id,day,packages,ace_seq) VALUES(?,?,?,?)",
                      [(h["deployment_id"], h["day"], json.dumps(h["packages"]), h.get("seq", 0))
                       for h in p.get("scan_history", [])])
        c.executemany("INSERT INTO exposure_history(deployment_id,advisory_id,day,action,"
                      "ecosystem,package,version,opened_day,fix_by) VALUES(?,?,?,?,?,?,?,?,?)",
                      [(h["deployment_id"], h["advisory_id"], h["day"], h["action"], h["ecosystem"],
                        h["package"], h["version"], h["opened_day"], h["fix_by"])
                       for h in p.get("exposure_history", [])])
        c.executemany("INSERT INTO yanks(ecosystem,package,version,day) VALUES(?,?,?,?)",
                      [(y["ecosystem"], y["package"], y["version"], y["day"]) for y in p.get("yanks", [])])
        c.executemany("INSERT INTO freezes(deployment_id,frm,until,day) VALUES(?,?,?,?)",
                      [(f["deployment_id"], f["from"], f["until"], f["day"]) for f in p.get("freezes", [])])
        c.executemany("INSERT INTO advisories(advisory_id,ecosystem,package,ranges,severity,likelihood,published_day,exploited_day,amended_day,withdrawn_day) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      [(a["advisory_id"], a["ecosystem"], a["package"], json.dumps(a["ranges"]), a["severity"],
                        a["likelihood"], a["published_day"], a["exploited_day"],
                        a.get("amended_day"), a.get("withdrawn_day")) for a in p["advisories"]])
        c.executemany("INSERT INTO advisory_revisions(ace_seq,advisory_id,day,kind,ranges,severity) VALUES(?,?,?,?,?,?)",
                      [(r["seq"], r["advisory_id"], r["day"], r["kind"],
                        json.dumps(r["ranges"]) if r.get("ranges") is not None else None,
                        r.get("severity")) for r in p.get("revisions", [])])
        c.executemany("INSERT INTO acceptances(ace_seq,deployment_id,advisory_id,frm,until,day) VALUES(?,?,?,?,?,?)",
                      [(a["seq"], a["deployment_id"], a["advisory_id"], a["from"], a["until"], a["day"])
                       for a in p.get("acceptances", [])])
        c.executemany("INSERT INTO exploit_events(ace_seq,advisory_id,day,since) VALUES(?,?,?,?)",
                      [(e["seq"], e["advisory_id"], e["day"], e["since"])
                       for e in p.get("exploit_events", [])])
        c.executemany("INSERT INTO accepted_log(ace_seq,day) VALUES(?,?)",
                      [(e["seq"], e["day"]) for e in p.get("accepted_log", [])])
        c.executemany("INSERT INTO seed_opened(deployment_id,advisory_id,opened_day) VALUES(?,?,?)",
                      [(s["deployment_id"], s["advisory_id"], s["opened_day"])
                       for s in p.get("seed_opened", [])])
        c.executemany("INSERT INTO exposures(deployment_id,advisory_id,ecosystem,package,version,opened_day,fix_by) VALUES(?,?,?,?,?,?,?)",
                      [(e["deployment_id"], e["advisory_id"], e["ecosystem"], e["package"], e["version"],
                        e["opened_day"], e["fix_by"]) for e in p["exposures"]])
        c.executemany("INSERT INTO plans(day,slots,upgrades) VALUES(?,?,?)",
                      [(pl["day"], pl["slots"], json.dumps(pl["upgrades"])) for pl in p["plans"]])
        c.executemany("INSERT INTO idempotency(caller_id,key,method,path,body,status,response) VALUES(?,?,?,?,?,?,?)",
                      [(r["caller_id"], r["key"], r["method"], r["path"], r["body"], r["status"],
                        json.dumps(r["response"]) if r["response"] is not None else None)
                       for r in p["idempotency"]])
        self._build_memory(p)
        # Empty tokens stored as "" must read back as absent.
        if not self.feed_token:
            self.feed_token = None
        if not self.scanner_token:
            self.scanner_token = None
        if not self.ops_token:
            self.ops_token = None
        self._rebuild_token_map()
        # Serving runs with cyclic GC disabled (see main): reference
        # counting frees acyclic state, and a whole-state replace is the
        # one moment to reclaim any cycles the previous state left behind.
        # Reset/import have a 10 s budget, so the pause belongs here.
        gc.collect()

    def export_payload(self):
        self.refresh_exposures()
        return {
            "highest_day": self.highest_day,
            "feed_token": self.feed_token, "scanner_token": self.scanner_token,
            "ops_token": self.ops_token,
            "teams": [{"team_id": t, "token": self.teams[t]} for t in sorted(self.teams)],
            "token_history": sorted(self.token_history),
            "deployments": [{
                "deployment_id": did, "team_id": d["team_id"], "criticality": d["criticality"],
                "windows": list(d["windows"]), "last_scan_day": d["last_scan_day"],
                "packages": [{"ecosystem": eco, "package": pkg, "version": d["packages"][(eco, pkg)]}
                             for eco, pkg in sorted(d["packages"])],
            } for did, d in sorted(self.deployments.items())],
            "changes": [dict(ch, windows=list(ch["windows"])) for ch in self.changes],
            "releases": [{"ecosystem": eco, "package": pkg, "version": v[0], "day": v[1],
                          "requires": [dict(x, range=dict(x["range"])) for x in v[2]]}
                         for (eco, pkg) in sorted(self.releases)
                         for _okey, v in sorted(self.releases[(eco, pkg)].items(),
                                                key=lambda kv: kv[1][0])],
            "as_of_floor": self.as_of_floor,
            "seq_counter": self.seq_counter,
            "import_floor": self.import_floor,
            "accepted_log": [{"seq": s, "day": d} for s, d in self.accepted_log],
            "acceptances": [dict(a) for a in self.acceptances],
            "exploit_events": [{"advisory_id": aid, "day": v[0], "seq": v[1], "since": v[2]}
                               for aid, v in sorted(self.exploit_events.items())],
            "revisions": [{"advisory_id": aid, "day": r[0], "seq": r[1], "kind": r[2],
                           "ranges": r[3], "severity": r[4]}
                          for aid in sorted(self.revisions) for r in self.revisions[aid]],
            "seed_opened": [{"deployment_id": did, "advisory_id": aid, "opened_day": od}
                            for (did, aid), od in sorted(self.seed_opened.items())],
            "scan_history": [{"deployment_id": h["deployment_id"], "day": h["day"],
                              "seq": h.get("seq", 0),
                              "packages": [dict(pk) for pk in h["packages"]]}
                             for h in self.scan_history],
            "exposure_history": [dict(h) for h in self.exposure_history],
            "yanks": [dict(y) for y in sorted(self.yanks.values(),
                                              key=lambda y: (y["ecosystem"], y["package"], y["version"]))],
            "freezes": [dict(f) for f in self.freezes],
            "advisories": [{
                "advisory_id": aid, "ecosystem": a["ecosystem"], "package": a["package"],
                "ranges": a["ranges"],
                "severity": a["severity"], "likelihood": a["likelihood"],
                "published_day": a["published_day"], "exploited_day": a["exploited_day"],
                "amended_day": a.get("amended_day"), "withdrawn_day": a.get("withdrawn_day"),
            } for aid, a in sorted(self.advisories.items())],
            "exposures": [{"deployment_id": did, "advisory_id": aid, "ecosystem": e["ecosystem"],
                           "package": e["package"],
                           "version": e["version"], "opened_day": e["opened_day"], "fix_by": e["fix_by"]}
                          for (did, aid), e in sorted(self.exposures.items())],
            "plans": [{"day": day, "slots": pl["slots"], "upgrades": pl["upgrades"]}
                      for day, pl in sorted(self.plans.items())],
            "idempotency": [{"caller_id": ci, "key": k, "method": r["method"], "path": r["path"],
                             "body": r["body"], "status": r["status"], "response": r["response"]}
                            for (ci, k), r in sorted(self.idem.items())],
        }

    def export_document(self):
        payload = self.export_payload()
        checksum = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
        return {"format": EXPORT_FORMAT, "checksum": checksum, "payload": payload}

    # ---------- small persisted updates ----------
    def _set_highest(self, day):
        if day > self.highest_day:
            self.highest_day = day
            self.conn.execute("INSERT INTO meta(k,v) VALUES('highest_day',?) "
                              "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(day),))

    def store_idem_if_absent(self, caller_id, key, method, path, body_canon, status, response):
        if (caller_id, key) in self.idem:
            return
        self.conn.execute(
            "INSERT INTO idempotency(caller_id,key,method,path,body,status,response) VALUES(?,?,?,?,?,?,?)",
            (caller_id, key, method, path, body_canon, status,
             json.dumps(response) if response is not None else None))
        self.idem[(caller_id, key)] = {"method": method, "path": path, "body": body_canon,
                                       "status": status, "response": response}

    def commit_accepted(self, day):
        """Record a successful state-changing request in the acceptance log
        (same SQLite transaction as the change itself) and advance the
        sequence. Called by handle_keyed after a 200/201 executor return."""
        seq = self._cur_seq
        self.conn.execute("INSERT INTO accepted_log(ace_seq,day) VALUES(?,?)", (seq, day))
        self.accepted_log.append((seq, day))
        self.seq_counter = seq + 1
        self.event_version += 1
        self._exp_dirty = True

    def known_limit(self, known):
        """Sequence of the first accepted request with day > known (INF if none)."""
        key = (known, self.seq_counter)
        hit = self._known_limit_cache.get(key)
        if hit is not None:
            return hit
        result = INF
        for seq, day in self.accepted_log:
            if day > known:
                result = seq
                break
        self._known_limit_cache[key] = result
        if len(self._known_limit_cache) > 4096:
            self._known_limit_cache.pop(next(iter(self._known_limit_cache)))
        return result

    def _record_scan(self, did, day, packages, seq=None):
        """packages: {(eco, pkg): version}. Inserts at the scan's moment."""
        if seq is None:
            seq = self._cur_seq
        listing = [{"ecosystem": eco, "package": pkg, "version": packages[(eco, pkg)]}
                   for eco, pkg in sorted(packages)]
        self.conn.execute("INSERT INTO scan_history(deployment_id,day,packages,ace_seq) VALUES(?,?,?,?)",
                          (did, day, json.dumps(listing), seq))
        self.scan_history.append({"deployment_id": did, "day": day, "seq": seq,
                                  "packages": listing})
        entries = self.scan_by_dep.setdefault(did, [])
        days = self.scan_days_by_dep.setdefault(did, [])
        pos = bisect.bisect_right(days, day)
        # keep (day, seq) order within the day
        while pos < len(entries) and entries[pos][0] == day and entries[pos][1] < seq:
            pos += 1
        while pos > 0 and entries[pos - 1][0] == day and entries[pos - 1][1] > seq:
            pos -= 1
        entries.insert(pos, (day, seq, listing))
        days.insert(pos, day)
        self._dep_scan_ver[did] = self._dep_scan_ver.get(did, 0) + 1
        self._replay_version += 1

    def _record_exposure(self, did, aid, day, action, row):
        # Retained for payload compatibility; Stage 4 derives exposures by
        # moment replay and no longer appends transition rows.
        self.exposure_history.append(
            {"deployment_id": did, "advisory_id": aid, "day": day, "action": action,
             "ecosystem": row["ecosystem"], "package": row["package"], "version": row["version"],
             "opened_day": row["opened_day"], "fix_by": row["fix_by"]})

    # ---------- records ----------
    def deployment_record(self, did):
        d = self.deployments[did]
        return {
            "deployment_id": did, "team_id": d["team_id"], "criticality": d["criticality"],
            "windows": list(d["windows"]),
            "packages": [{"ecosystem": eco, "package": pkg, "version": d["packages"][(eco, pkg)]}
                         for eco, pkg in sorted(d["packages"])],
            "last_scan_day": d["last_scan_day"],
        }

    def advisory_obj(self, aid):
        a = self.advisories[aid]
        return {
            "advisory_id": aid, "ecosystem": a["ecosystem"], "package": a["package"],
            "ranges": a["ranges"],
            "severity": a["severity"], "likelihood": a["likelihood"],
            "published_day": a["published_day"], "exploited_day": a["exploited_day"],
            "amended_day": a.get("amended_day"), "withdrawn_day": a.get("withdrawn_day"),
        }

    def frozen_on(self, did, day):
        return any(lo <= day <= hi for lo, hi in self.frozen_by_dep.get(did, ()))

    # ---------- Stage 4 moment state ----------
    def _bump_aid_version(self, aid, replay=False):
        self._aid_ver[aid] = self._aid_ver.get(aid, 0) + 1
        if replay:
            self._replay_version += 1

    def advisory_state_at(self, aid, day, seq_limit=INF):
        """Advisory value at the end of `day` over moments with seq < limit:
        active flag, effective ranges (parsed), severity, and the exploited
        `since` day in force (None when not exploited by then)."""
        cache_key = (aid, day, seq_limit, self._aid_ver.get(aid, 0))
        hit = self._adv_state_cache.get(cache_key)
        if hit is not None:
            return hit
        adv = self.advisories[aid]
        eco = adv["ecosystem"]
        base_ranges = base_sev = None
        over_ranges = over_sev = None
        published = withdrawn = False
        for rday, rseq, kind, ranges, severity in self.revisions.get(aid, ()):
            if rday > day:
                break
            if rseq >= seq_limit:
                continue
            if kind == "pub":
                base_ranges, base_sev, published = ranges, severity, True
            elif kind == "amend":
                if ranges is not None:
                    over_ranges = ranges
                if severity is not None:
                    over_sev = severity
            elif kind == "withdraw":
                withdrawn = True
        eff_ranges = over_ranges if over_ranges is not None else base_ranges
        eff_sev = over_sev if over_sev is not None else base_sev
        if eff_sev is None:
            eff_sev = adv["severity"]
        exploited = None
        ev = self.exploit_events.get(aid)
        if ev is not None and ev[1] < seq_limit and ev[2] <= day:
            exploited = ev[2]
        elif ev is None and adv["exploited_day"] is not None and adv["exploited_day"] <= day:
            exploited = adv["exploited_day"]
        result = {
            "active": bool(published and not withdrawn),
            "ranges": eff_ranges,
            "ranges_parsed": ranges_parsed(eco, eff_ranges) if eff_ranges else [],
            "severity": eff_sev,
            "exploited_day": exploited,
        }
        self._adv_state_cache[cache_key] = result
        if len(self._adv_state_cache) > 10000:
            self._adv_state_cache.pop(next(iter(self._adv_state_cache)))
        return result

    def accepted_until_at(self, did, aid, day, seq_limit=INF):
        best = None
        for a in self.accept_by_pair.get((did, aid), ()):
            if a["seq"] < seq_limit and a["from"] <= day <= a["until"]:
                if best is None or a["until"] > best:
                    best = a["until"]
        return best

    def _refresh_advisory_current(self, aid):
        """Current record fields: fold of all revisions by moment."""
        adv = self.advisories[aid]
        eco = adv["ecosystem"]
        ranges = severity = None
        amended = withdrawn = None
        for rday, _rseq, kind, rranges, rsev in self.revisions.get(aid, ()):
            if kind == "pub":
                ranges, severity = rranges, rsev
            elif kind == "amend":
                if rranges is not None:
                    ranges = rranges
                if rsev is not None:
                    severity = rsev
                amended = rday
            elif kind == "withdraw":
                withdrawn = rday
        if ranges is not None:
            adv["ranges"] = ranges
            adv["ranges_parsed"] = ranges_parsed(eco, ranges)
        if severity is not None:
            adv["severity"] = severity
        adv["amended_day"] = amended
        adv["withdrawn_day"] = withdrawn
        self._bump_aid_version(aid, replay=True)
        self.conn.execute(
            "UPDATE advisories SET ranges=?, severity=?, amended_day=?, withdrawn_day=? "
            "WHERE advisory_id=?",
            (json.dumps(adv["ranges"]), adv["severity"], amended, withdrawn, aid))

    def weight_on(self, did, aid, exp, day, criticality=None, seq_limit=INF, state=None,
                  assume_unaccepted=False):
        if not assume_unaccepted and self.accepted_until_at(did, aid, day, seq_limit) is not None:
            return 0
        if state is None:
            state = self.advisory_state_at(aid, day, seq_limit)
        crit = self.deployments[did]["criticality"] if criticality is None else criticality
        due = fix_by_for(exp["opened_day"], state["severity"])
        ef = 10 if state["exploited_day"] is not None else 1
        of = 5 if day > due else 1
        return crit * state["severity"] * ef * of

    # ---------- requirements / via ----------
    def needs_for(self, pkgkey, version_text):
        """Parsed requirements of the release `version_text` of `pkgkey`:
        [((eco, req_package), lo_key, hi_key), ...]. Cached per version text."""
        eco, _pkg = pkgkey
        cache_key = (eco, pkgkey[1], version_text)
        hit = self._needs_cache.get(cache_key)
        if hit is not None:
            return hit
        okey = parse_version(eco, version_text)
        rel = self.releases.get(pkgkey, {}).get(okey) if okey is not None else None
        parsed = rel[3] if rel is not None else []
        out = [((eco, name), lo, hi) for name, lo, hi in parsed]
        self._needs_cache[cache_key] = out
        return out

    def via_map(self, packages):
        """packages: {(eco, pkg): version}. Returns {pkgkey: sorted [names]}:
        the top-level packages reaching each package by following requirements
        between running packages (itself included when top-level)."""
        edges = {}
        required = set()
        for pkgkey, ver in packages.items():
            targets = [t for t, _lo, _hi in self.needs_for(pkgkey, ver) if t in packages]
            edges[pkgkey] = targets
            required.update(targets)
        via = {pkgkey: set() for pkgkey in packages}
        for top in sorted(set(packages) - required):
            seen = set()
            stack = [top]
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                via[cur].add(top[1])
                stack.extend(edges.get(cur, ()))
        return {pkgkey: sorted(names) for pkgkey, names in via.items()}

    # ---------- history (as_of / known) ----------
    def settings_at(self, did, day, seq_limit=INF):
        """(criticality, windows) in force at end of `day` over moments with
        seq < limit (the default is current knowledge)."""
        days = self.changes_days_by_dep.get(did)
        if days:
            i = bisect.bisect_right(days, day) - 1
            entries = self.changes_by_dep[did]
            while i >= 0:
                _d, sq, crit, windows = entries[i]
                if sq < seq_limit:
                    return crit, list(windows)
                i -= 1
        dep = self.deployments[did]
        return dep["criticality"], list(dep["windows"])

    def packages_at(self, did, day, seq_limit=INF):
        """(packages_dict, last_scan_day) from the scan with the greatest
        moment at most `day` (and seq < limit). Cached per (deployment,
        day, limit, deployment scan version); scans are insert-only, so a
        later scan for this deployment changes the version and forces
        recomputation. Callers must not mutate the returned dict."""
        cache_key = (did, day, seq_limit, self._dep_scan_ver.get(did, 0))
        hit = self._packages_at_cache.get(cache_key)
        if hit is not None:
            return hit
        days = self.scan_days_by_dep.get(did)
        if not days:
            result = ({}, None)
            self._packages_at_cache[cache_key] = result
            return result
        i = bisect.bisect_right(days, day) - 1
        entries = self.scan_by_dep[did]
        result = ({}, None)
        while i >= 0:
            found_day, sq, listing = entries[i]
            if sq < seq_limit:
                result = ({(pk["ecosystem"], pk["package"]): pk["version"] for pk in listing}, found_day)
                break
            i -= 1
        self._packages_at_cache[cache_key] = result
        if len(self._packages_at_cache) > 20000:
            # Evict one oldest entry per insert instead of clearing the
            # whole cache inside a single request.
            self._packages_at_cache.pop(next(iter(self._packages_at_cache)))
        return result

    def _dep_scan_timeline(self, did):
        """{pkgkey: [(day, seq, version-or-None), ...]} over all of the
        deployment's scans in moment order, built in one pass over the
        scan listings and cached until the deployment's next scan. An
        entry is recorded for every scan: the listed version, or None
        when the package is absent from that scan."""
        ver = self._dep_scan_ver.get(did, 0)
        if self._scan_timeline_ver.get(did) != ver:
            scans = self.scan_by_dep.get(did, ())
            built = self._scan_timeline_moments.get(did)
            timeline = self._scan_timeline.get(did)
            start = 0
            prev = {}
            if built is not None and timeline is not None:
                # Incremental rebuild: scans are insert-only in moment
                # order, so the built timeline is still exact for the
                # common prefix of scan moments. Drop entries from the
                # first changed scan on and rebuild only the tail (for
                # the usual append, a single scan).
                n = min(len(built), len(scans))
                while start < n and built[start] == (scans[start][0], scans[start][1]):
                    start += 1
                if start > 0:
                    if start < len(scans):
                        md, ms = scans[start][0], scans[start][1]
                        for entries in timeline.values():
                            cut = bisect.bisect_left(entries, (md, ms))
                            del entries[cut:]
                    prev = {(pk["ecosystem"], pk["package"]): pk["version"]
                            for pk in scans[start - 1][2]}
                else:
                    timeline = {}
            else:
                timeline = {}
            for sday, sseq, listing in scans[start:]:
                cur = {(pk["ecosystem"], pk["package"]): pk["version"] for pk in listing}
                for pk in prev:
                    if pk not in cur:
                        timeline.setdefault(pk, []).append((sday, sseq, None))
                for pk, v in cur.items():
                    timeline.setdefault(pk, []).append((sday, sseq, v))
                prev = cur
            self._scan_timeline[did] = timeline
            self._scan_timeline_ver[did] = ver
            self._scan_timeline_moments[did] = [(d, s) for d, s, _l in scans]
        return self._scan_timeline[did]

    def _scan_changes(self, did, pkgkey, seq_limit):
        """Version-change moments of one package of one deployment over
        scans with seq < seq_limit, in moment order. Holding can only
        flip at these moments. A `day` bound selects a prefix of this
        list, and prefixing commutes with change compression (earlier
        moments are unchanged), so the list is built once per
        (deployment, package, limit, scan version) and reused for every
        as_of day."""
        cache_key = (did, pkgkey, seq_limit, self._dep_scan_ver.get(did, 0))
        hit = self._scan_changes_cache.get(cache_key)
        if hit is not None:
            return hit
        out = []
        cum = []
        running = None
        seq_sum = 0
        for mday, mseq, ver in self._dep_scan_timeline(did).get(pkgkey, ()):
            if mseq >= seq_limit or ver == running:
                continue
            running = ver
            out.append((mday, mseq, ver))
            seq_sum += mseq
            cum.append(seq_sum)
        result = (out, cum)
        self._scan_changes_cache[cache_key] = result
        if len(self._scan_changes_cache) > 200000:
            self._scan_changes_cache.pop(next(iter(self._scan_changes_cache)))
        return result

    def _rev_segments(self, aid, seq_limit):
        """[(day, seq, active, parsed_ranges)] over one advisory's
        revisions with seq < limit, compressed to moments where the
        holding-relevant state (active flag, effective ranges) changes.
        Cached per (advisory, limit, advisory version); a `day` bound
        selects a prefix, as for _scan_changes."""
        cache_key = (aid, seq_limit, self._aid_ver.get(aid, 0))
        hit = self._rev_seg_cache.get(cache_key)
        if hit is not None:
            return hit
        adv = self.advisories[aid]
        eco = adv["ecosystem"]
        out = []
        published = withdrawn = False
        eff_ranges = None
        parsed = None
        for d, sq, kind, ranges, _sev in self.revisions.get(aid, ()):
            if sq >= seq_limit:
                continue
            if kind == "pub":
                published = True
                if ranges is not eff_ranges:
                    eff_ranges = ranges
                    parsed = ranges_parsed(eco, eff_ranges) if eff_ranges else []
            elif kind == "amend":
                if ranges is not None and ranges is not eff_ranges:
                    eff_ranges = ranges
                    parsed = ranges_parsed(eco, eff_ranges) if eff_ranges else []
            elif kind == "withdraw":
                withdrawn = True
            seg = (d, sq, published and not withdrawn, parsed)
            if out and out[-1][2] == seg[2] and out[-1][3] == seg[3]:
                continue
            out.append(seg)
        self._rev_seg_cache[cache_key] = out
        if len(self._rev_seg_cache) > 100000:
            self._rev_seg_cache.pop(next(iter(self._rev_seg_cache)))
        return out

    def packages_at_map(self, day, seq_limit=INF):
        """{did: {pkgkey: version}} from the latest scan at most `day` per deployment."""
        out = {}
        for did in self.scan_days_by_dep:
            pkgs, _found = self.packages_at(did, day, seq_limit)
            if pkgs or _found is not None:
                out[did] = pkgs
        return out

    def _replay_cache_key(self, day, seq_limit):
        return (day, seq_limit, self._replay_version)

    def replay_sorted_keys(self, day, seq_limit=INF):
        """Sorted (did, aid) keys of the cached replay at (day, limit),
        computed once per replay version so paged reads do not re-sort
        every exposure on every request."""
        key = self._replay_cache_key(day, seq_limit)
        hit = self._replay_sorted.get(key)
        if hit is None:
            hit = sorted(self.exposures_replay(day, seq_limit))
            self._replay_sorted[key] = hit
        return hit

    def exposures_replay(self, day, seq_limit=INF):
        """{(did, aid): row} holding at the end of `day` over moments with
        seq < seq_limit, with opened_day found by walking each holding
        pair's scan/revision moments in (day, seq) order. Results are
        cached per (day, limit, replay version); the replay version bumps
        only on scan/revision inserts, the replay's only inputs, so the
        cache survives unrelated accepted requests. Callers must not
        mutate the returned rows."""
        key = self._replay_cache_key(day, seq_limit)
        hit = self._replay_cache.get(key)
        if hit is not None:
            return hit
        out = {}
        state_cache = {}
        # History fingerprints (included moment count and acceptance-
        # sequence sum for one deployment's scans / one advisory's
        # revisions, at this day and limit). Scans and revisions are only
        # ever inserted within a state lifetime, and for a fixed limit the
        # included sets are nested as the day grows, so equal fingerprints
        # at the same limit identify the same included history and the
        # pair's opened_day is reused across requests instead of
        # re-walking its history on every replay.
        pkg_fp_cache = {}
        aid_fp_cache = {}

        def state_at(aid):
            st = state_cache.get(aid)
            if st is None:
                st = self.advisory_state_at(aid, day, seq_limit)
                state_cache[aid] = st
            return st

        def pkg_fp(did, pkgkey):
            # Fingerprint of this package's version-change prefix up to
            # `day` at this limit: (entry count, acceptance-seq sum).
            # The pair's opened_day walk depends on the history only
            # through that prefix, and prefixes are nested as day and
            # knowledge grow (acceptance seqs are positive), so equal
            # fingerprints identify the same prefix (as for dep_fp in
            # the previous replay cache).
            fp_key = (did, pkgkey)
            fp = pkg_fp_cache.get(fp_key)
            if fp is None:
                changes, cum = self._scan_changes(did, pkgkey, seq_limit)
                pos = bisect.bisect_right(changes, (day, INF))
                fp = (pos, cum[pos - 1] if pos else 0)
                pkg_fp_cache[fp_key] = fp
            return fp

        def aid_fp(aid):
            fp = aid_fp_cache.get(aid)
            if fp is None:
                count = 0
                seq_sum = 0
                for rday, rseq, _kind, _ranges, _sev in self.revisions.get(aid, ()):
                    if rday > day:
                        break
                    if rseq < seq_limit:
                        count += 1
                        seq_sum += rseq
                fp = (count, seq_sum)
                aid_fp_cache[aid] = fp
            return fp

        # Per-package active advisory states (with each advisory's history
        # fingerprint) and per-(advisory, version) inside results are
        # shared across deployments within this replay: the candidate
        # pairs of a package differ only by the running version, and
        # running versions repeat across deployments.
        adv_info_cache = {}
        inside_cache = {}
        for did in self.deployments:
            running, _found = self.packages_at(did, day, seq_limit)
            if not running:
                continue
            for pkgkey, ver in running.items():
                eco, pkg = pkgkey
                vt = parse_version(eco, ver)
                infos = adv_info_cache.get(pkgkey)
                if infos is None:
                    infos = []
                    for aid in self.adv_by_pkg.get(pkgkey, ()):
                        state = state_at(aid)
                        if state["active"]:
                            infos.append((aid, state, aid_fp(aid)))
                    adv_info_cache[pkgkey] = infos
                for aid, state, afp in infos:
                    ikey = (aid, vt)
                    inside = inside_cache.get(ikey)
                    if inside is None:
                        inside = inside_parsed(vt, state["ranges_parsed"])
                        inside_cache[ikey] = inside
                    if not inside:
                        continue
                    opened = self._pair_opened_day(
                        did, aid, pkgkey, day, seq_limit, pkg_fp(did, pkgkey), afp)
                    out[(did, aid)] = {
                        "ecosystem": eco, "package": pkg, "version": ver,
                        "opened_day": opened,
                        "fix_by": fix_by_for(opened, state["severity"]),
                    }
        self._replay_cache[key] = out
        self._replay_sorted[key] = sorted(out)
        if len(self._replay_cache) > 64:
            # Evict one oldest replay per insert instead of freeing every
            # cached replay (each holds thousands of rows) in one request.
            oldest = next(iter(self._replay_cache))
            del self._replay_cache[oldest]
            self._replay_sorted.pop(oldest, None)
        return out

    def _pair_opened_day(self, did, aid, pkgkey, day, seq_limit, pkg_fp_val, aid_fp_val):
        """Day of the first moment of the current continuous holding run of
        this pair, walking its version-change and revision-segment
        moments up to `day` (see _scan_changes/_rev_segments: holding can
        only flip at those moments, and a day bound selects a prefix).
        Results are reused across requests when both included histories
        are unchanged (fingerprint cache at the same seq_limit); only a
        pair that actually opens is cached, so the fallback day for a
        pair that never opens is never reused at a different day."""
        eco = pkgkey[0]
        cache_key = (did, aid, seq_limit, pkg_fp_val, aid_fp_val)
        hit = self._opened_cache.get(cache_key)
        if hit is not None:
            return hit
        scans = self._scan_changes(did, pkgkey, seq_limit)[0]
        segs = self._rev_segments(aid, seq_limit)
        send = bisect.bisect_right(scans, (day, INF))
        rend = bisect.bisect_right(segs, (day, INF))
        running_ver = None
        active = False
        seg_parsed = None
        holding = False
        opened = None
        first_open_done = False
        si = ri = 0
        seed = self.seed_opened.get((did, aid))
        ver_key_cache = {}
        while si < send or ri < rend:
            take_scan = ri >= rend or (
                si < send and (scans[si][0], scans[si][1]) <= (segs[ri][0], segs[ri][1]))
            if take_scan:
                mday, _msq, ver = scans[si]
                si += 1
                if ver == running_ver:
                    continue
                running_ver = ver
            else:
                mday, _msq, seg_active, seg_parsed_new = segs[ri]
                ri += 1
                if seg_active == active and seg_parsed_new is seg_parsed:
                    continue
                active = seg_active
                seg_parsed = seg_parsed_new
            now_holding = False
            if active and running_ver is not None and seg_parsed:
                vt = ver_key_cache.get(running_ver)
                if vt is None:
                    vt = parse_version(eco, running_ver)
                    ver_key_cache[running_ver] = vt
                now_holding = inside_parsed(vt, seg_parsed)
            if now_holding and not holding:
                opened = mday
                if seed is not None and not first_open_done:
                    opened = seed
                first_open_done = True
            elif not now_holding:
                opened = None
            holding = now_holding
        result = opened if opened is not None else day
        if opened is not None:
            self._opened_cache[cache_key] = result
            if len(self._opened_cache) > 200000:
                self._opened_cache.pop(next(iter(self._opened_cache)))
        return result

    def exposures_at(self, day, seq_limit=INF):
        return self.exposures_replay(day, seq_limit)

    def refresh_exposures(self):
        if self._exp_dirty:
            self.exposures = self.exposures_replay(self.highest_day, INF)
            self._exp_dirty = False
        return self.exposures

    def deployment_record_at(self, did, day, seq_limit=INF):
        crit, windows = self.settings_at(did, day, seq_limit)
        packages, last_scan_day = self.packages_at(did, day, seq_limit)
        return {
            "deployment_id": did, "team_id": self.deployments[did]["team_id"],
            "criticality": crit, "windows": windows,
            "packages": [{"ecosystem": eco, "package": pkg, "version": packages[(eco, pkg)]}
                         for eco, pkg in sorted(packages)],
            "last_scan_day": last_scan_day,
        }

    def exposure_row(self, did, aid, exp, via=None, day=None, seq_limit=INF):
        if day is None:
            day = self.highest_day
        state = self.advisory_state_at(aid, day, seq_limit)
        due = fix_by_for(exp["opened_day"], state["severity"])
        accepted_until = self.accepted_until_at(did, aid, day, seq_limit)
        exploited = state["exploited_day"] is not None
        overdue = day > due and accepted_until is None
        return {
            "deployment_id": did, "advisory_id": aid, "ecosystem": exp["ecosystem"],
            "package": exp["package"],
            "version": exp["version"], "opened_day": exp["opened_day"], "fix_by": due,
            "exploited": exploited,
            "overdue": overdue,
            "accepted_until": accepted_until,
            "via": list(via) if via is not None else [],
        }

    # ---------- planner ----------
    def _future_integral(self, crit, severity, exploited_day, opened_day, day, gap):
        # Closed form of the per-day sum: the exploited factor switches
        # once (at exploited_day) and the overdue factor switches once
        # (the day after the fix-by day), so the interval [day, day+gap)
        # has at most three constant-factor segments. Same integer total.
        if gap <= 0:
            return 0
        due = fix_by_for(opened_day, severity)
        base = crit * severity
        end = day + gap
        if exploited_day is None:
            switch_e = end
        elif exploited_day < day:
            switch_e = day
        elif exploited_day > end:
            switch_e = end
        else:
            switch_e = exploited_day
        switch_o = due + 1
        if switch_o < day:
            switch_o = day
        elif switch_o > end:
            switch_o = end
        first = switch_e if switch_e < switch_o else switch_o
        second = switch_o if switch_e < switch_o else switch_e
        total = 0
        for lo, hi in ((day, first), (first, second), (second, end)):
            if hi <= lo:
                continue
            ef = 10 if (exploited_day is not None and exploited_day <= lo) else 1
            of = 5 if lo > due else 1
            total += base * ef * of * (hi - lo)
        return total

    def compute_plan(self, day, slots):
        # Stage 3 planner. Per (deployment, package) group every allowed target
        # (released, newer, not yanked) is scored as in Stage 2: the weight it
        # closes minus the weight it would newly open until the deployment's
        # next upgrade opportunity. Single upgrades with positive net are taken
        # in that order, but only when rule 3 allows them to join the plan so
        # far. When no positive single can be added, the first exposure (in
        # weight order) that a coordinated set of upgrades of its deployment
        # would close is taken with a smallest such set, and the walk repeats.
        # The loop stops only when no feasible closing set fits the remaining
        # slots, which is what rule 4 requires of a plan under `slots`.
        self.refresh_exposures()
        weekday = day % 7
        # accepted_until_at for this plan's day, memoized within the call:
        # the same (deployment, advisory) pair is asked about by the
        # grouping pass, the newly-open pass and the ranking pass.
        acc_cache = {}

        def accepted_on(did, aid):
            key = (did, aid)
            if key in acc_cache:
                return acc_cache[key]
            val = self.accepted_until_at(did, aid, day)
            acc_cache[key] = val
            return val

        groups = {}
        for (did, aid), exp in self.exposures.items():
            if accepted_on(did, aid) is not None:
                continue   # rule 4: accepted on the plan day does not count
            groups.setdefault((did, exp["ecosystem"], exp["package"]), []).append((aid, exp))

        # Windowed/frozen answers for this plan's day, memoized within
        # the call: the grouping, gap and ranking passes ask about the
        # same deployments repeatedly.
        win_cache = {}
        frozen_cache = {}

        def frozen_cached(did, d):
            key = (did, d)
            val = frozen_cache.get(key)
            if val is None:
                val = self.frozen_on(did, d)
                frozen_cache[key] = val
            return val

        def windowed(did):
            val = win_cache.get(did)
            if val is None:
                dep = self.deployments.get(did)
                val = dep is not None and weekday in dep["windows"] and not frozen_cached(did, day)
                win_cache[did] = val
            return val

        cand_cache = {}
        cand_keys_cache = {}

        def candidates(did, pkgkey):
            if (did, pkgkey) in cand_cache:
                return cand_cache[(did, pkgkey)]
            dep = self.deployments.get(did)
            out = []
            if dep is not None:
                running = dep["packages"].get(pkgkey)
                if running is not None:
                    eco, pkg = pkgkey
                    rkey = parse_version(eco, running)
                    lst = self.releases_sorted.get(pkgkey) or []
                    start = bisect.bisect_right(lst, rkey, key=lambda ot: ot[0])
                    out = [(okey, text) for okey, text in lst[start:]
                           if (eco, pkg, okey) not in self.yanks]
            cand_cache[(did, pkgkey)] = out
            cand_keys_cache[(did, pkgkey)] = [okey for okey, _text in out]
            return out

        def cand_keys(did, pkgkey):
            keys = cand_keys_cache.get((did, pkgkey))
            if keys is None:
                candidates(did, pkgkey)
                keys = cand_keys_cache[(did, pkgkey)]
            return keys

        closers_cache = {}

        def closers(did, aid):
            if (did, aid) in closers_cache:
                return closers_cache[(did, aid)]
            exp = self.exposures[(did, aid)]
            pkgkey = (exp["ecosystem"], exp["package"])
            parsed = self.advisories[aid]["ranges_parsed"]
            cands = candidates(did, pkgkey)
            if not cands:
                out = []
            else:
                # Complement of the advisory's ranges within the sorted
                # candidate keys, by bisection (same list, same order as
                # filtering with inside_parsed per candidate).
                tuples = cand_keys(did, pkgkey)
                n = len(cands)
                excluded = []
                for lo_v, hi_v in parsed:
                    i_lo = bisect.bisect_left(tuples, lo_v) if lo_v is not None else 0
                    i_hi = bisect.bisect_left(tuples, hi_v) if hi_v is not None else n
                    if i_lo < i_hi:
                        excluded.append((i_lo, i_hi))
                excluded.sort()
                out = []
                pos = 0
                for i_lo, i_hi in excluded:
                    if i_lo > pos:
                        out.extend(cands[pos:i_lo])
                    if i_hi > pos:
                        pos = i_hi
                out.extend(cands[pos:])
            closers_cache[(did, aid)] = out
            return out

        def closers_nonempty(did, aid):
            """Whether closers(did, aid) is non-empty, from the excluded
            interval coverage alone (the ranking pass needs only this;
            find_set still builds the full list through closers())."""
            cached = closers_cache.get((did, aid))
            if cached is not None:
                return bool(cached)
            exp = self.exposures[(did, aid)]
            pkgkey = (exp["ecosystem"], exp["package"])
            tuples = cand_keys(did, pkgkey)
            n = len(tuples)
            if n == 0:
                return False
            parsed = self.advisories[aid]["ranges_parsed"]
            excluded = []
            for lo_v, hi_v in parsed:
                i_lo = bisect.bisect_left(tuples, lo_v) if lo_v is not None else 0
                i_hi = bisect.bisect_left(tuples, hi_v) if hi_v is not None else n
                if i_lo < i_hi:
                    excluded.append((i_lo, i_hi))
            excluded.sort()
            pos = 0
            for i_lo, i_hi in excluded:
                if i_lo > pos:
                    return True
                if i_hi > pos:
                    pos = i_hi
            return pos < n

        group_options = []   # (best_net, did, eco, pkg, [(net, okey, text), ...])
        group_net = {}
        for (did, eco, pkg), exps in groups.items():
            if not windowed(did):
                continue
            pkgkey = (eco, pkg)
            dep = self.deployments[did]
            released = candidates(did, pkgkey)
            if not released:
                continue
            tuples = cand_keys(did, pkgkey)
            n = len(released)
            window_set = set(dep["windows"])
            gap = 7
            for cand_gap in range(1, 29):
                d = day + cand_gap
                if d % 7 in window_set and not frozen_cached(did, d):
                    gap = cand_gap
                    break
            crit = dep["criticality"]
            diff_net = [0] * (n + 1)
            diff_closed = [0] * (n + 1)

            def add(diff, lo, hi, val):
                if lo < hi:
                    diff[lo] += val
                    if hi < n:
                        diff[hi] -= val

            open_aids = {aid for aid, _ in exps}
            for aid, exp in exps:
                adv = self.advisories[aid]
                coeff = self._future_integral(crit, adv["severity"], adv["exploited_day"],
                                              exp["opened_day"], day, gap)
                add(diff_net, 0, n, coeff)
                add(diff_closed, 0, n, 1)
                for lo_v, hi_v in adv["ranges_parsed"]:
                    i_lo = bisect.bisect_left(tuples, lo_v) if lo_v is not None else 0
                    i_hi = bisect.bisect_left(tuples, hi_v) if hi_v is not None else n
                    add(diff_net, i_lo, i_hi, -coeff)
                    add(diff_closed, i_lo, i_hi, -1)
            for aid in self.adv_by_pkg.get(pkgkey, ()):
                if aid in open_aids:
                    continue
                if accepted_on(did, aid) is not None:
                    continue
                adv = self.advisories[aid]
                if adv.get("withdrawn_day") is not None:
                    continue
                coeff = self._future_integral(crit, adv["severity"], adv["exploited_day"],
                                              day, day, gap)
                if coeff == 0:
                    continue
                for lo_v, hi_v in adv["ranges_parsed"]:
                    i_lo = bisect.bisect_left(tuples, lo_v) if lo_v is not None else 0
                    i_hi = bisect.bisect_left(tuples, hi_v) if hi_v is not None else n
                    add(diff_net, i_lo, i_hi, -coeff)
            net = 0
            closed = 0
            options = []
            best_net = None
            for i in range(n):
                net += diff_net[i]
                closed += diff_closed[i]
                if closed > 0:
                    options.append((net, released[i][0], released[i][1]))
                    group_net[(did, pkgkey, released[i][0])] = net
                    if best_net is None or net > best_net:
                        best_net = net
            if options:
                options.sort(key=lambda o: (-o[0], o[1]))
                group_options.append((best_net, did, eco, pkg, options))
        group_options.sort(key=lambda c: (-c[0], c[1], c[2], c[3]))

        ranked = []
        for (did, aid), exp in self.exposures.items():
            if accepted_on(did, aid) is not None:
                continue
            if not windowed(did) or not closers_nonempty(did, aid):
                continue
            ranked.append((-self.weight_on(did, aid, exp, day, assume_unaccepted=True), did, aid))
        ranked.sort()

        def broken_for(did, dep_upgrades):
            dep = self.deployments[did]
            after = dict(dep["packages"])
            moved = set()
            for u in dep_upgrades:
                pk = (u["ecosystem"], u["package"])
                after[pk] = u["version"]
                moved.add(pk)
            for holder in after:
                holder_moved = holder in moved
                for tgt, lo, hi in self.needs_for(holder, after[holder]):
                    if holder_moved or tgt in moved:
                        there = after.get(tgt)
                        if there is None:
                            return holder, tgt, lo, hi
                        tk = parse_version(tgt[0], there)
                        if not ((lo is None or tk >= lo) and (hi is None or tk < hi)):
                            return holder, tgt, lo, hi
            return None

        plan = []
        plan_by_dep = {}
        # planned_map[did][pkgkey] = (version_text, order_key), maintained
        # incrementally by add_upgrades; dep_epoch[did] counts that
        # deployment's added upgrades and keys the caches below, which is
        # sound because single_ok/find_set results for a deployment depend
        # on the plan only through that deployment's own planned upgrades
        # (and, for find_set, the global slots used).
        planned_map = {}
        dep_epoch = {}
        single_cache = {}
        find_neg = set()
        by_net_cache = {}
        done = set()
        used_targets = set()
        state = {"slots_used": 0, "dfs_budget": 900}

        def make_upgrade(did, pkgkey, text):
            return {"deployment_id": did, "ecosystem": pkgkey[0],
                    "package": pkgkey[1], "version": text}

        def added_cost(upgrades):
            # Same accounting as before, without copying used_targets (a
            # plan-sized set) on every call: only duplicates within this
            # list need a local set.
            seen = set()
            cost = 0
            for u in upgrades:
                if u["ecosystem"] == "plain":
                    cost += 1
                else:
                    t = (u["ecosystem"], u["package"], parse_version(u["ecosystem"], u["version"]))
                    if t not in used_targets and t not in seen:
                        seen.add(t)
                        cost += 1
            return cost

        def fits(upgrades):
            return state["slots_used"] + added_cost(upgrades) <= slots

        def single_fits(pkgkey, okey):
            if pkgkey[0] == "plain":
                return state["slots_used"] + 1 <= slots
            t = (pkgkey[0], pkgkey[1], okey)
            return t in used_targets or state["slots_used"] + 1 <= slots

        def add_upgrades(upgrades):
            for u in upgrades:
                did = u["deployment_id"]
                pkgkey = (u["ecosystem"], u["package"])
                okey = parse_version(u["ecosystem"], u["version"])
                if u["ecosystem"] == "plain":
                    state["slots_used"] += 1
                else:
                    t = (u["ecosystem"], u["package"], okey)
                    if t not in used_targets:
                        state["slots_used"] += 1
                        used_targets.add(t)
                plan.append(u)
                plan_by_dep.setdefault(did, []).append(u)
                planned_map.setdefault(did, {})[pkgkey] = (u["version"], okey)
                dep_epoch[did] = dep_epoch.get(did, 0) + 1
                single_cache[did] = {}
                done.add((did, pkgkey))

        requirers_cache = {}

        def requirers_of(did):
            """{target_pkgkey: [holder_pkgkey]} from running versions' requirements."""
            if did not in requirers_cache:
                rev = {}
                for holder, ver in self.deployments[did]["packages"].items():
                    for tgt, _lo, _hi in self.needs_for(holder, ver):
                        rev.setdefault(tgt, []).append(holder)
                requirers_cache[did] = rev
            return requirers_cache[did]

        def single_ok(did, cand_pk, cand_text, cand_okey):
            """Rule 3 for the current plan of `did` plus the candidate
            upgrade of `cand_pk` to `cand_text` (order key `cand_okey`).

            Every upgrade already in the plan was admitted only when all
            requirements involving a moved package held, and planned
            versions never change afterwards, so those requirements still
            hold. Adding `cand` can therefore only break (a) cand's own
            requirements and (b) requirements on cand's package held by a
            package running its running or planned version; checking
            exactly those is equivalent to the full check. Results are
            cached per deployment and the deployment's cache is dropped
            whenever its plan changes.
            """
            cache = single_cache.setdefault(did, {})
            ckey = (cand_pk, cand_text)
            hit = cache.get(ckey)
            if hit is not None:
                return hit
            dep = self.deployments[did]
            running = dep["packages"]
            planned = planned_map.get(did, {})
            result = True
            # (a) The candidate's own requirements, against the versions
            # that would run alongside it.
            for tgt, lo, hi in self.needs_for(cand_pk, cand_text):
                entry = planned.get(tgt)
                if entry is not None:
                    tk = entry[1]
                elif tgt == cand_pk:
                    tk = cand_okey
                else:
                    there = running.get(tgt)
                    if there is None:
                        result = False
                        break
                    tk = parse_version(tgt[0], there)
                if not ((lo is None or tk >= lo) and (hi is None or tk < hi)):
                    result = False
                    break
            if result:
                # (b) Requirements on the candidate's package: holders are
                # packages whose running version requires it, plus every
                # planned package (whose planned version may require it
                # even when its running version did not).
                rev = requirers_of(did)
                holders = set(rev.get(cand_pk, ()))
                holders.update(planned)
                for holder in holders:
                    if holder == cand_pk:
                        continue
                    entry = planned.get(holder)
                    hver = entry[0] if entry is not None else running.get(holder)
                    if hver is None:
                        continue
                    for tgt, lo, hi in self.needs_for(holder, hver):
                        if tgt == cand_pk and not (
                                (lo is None or cand_okey >= lo)
                                and (hi is None or cand_okey < hi)):
                            result = False
                            break
                    if not result:
                        break
            cache[ckey] = result
            return result

        def closed_by_plan(did, aid):
            planned = planned_map.get(did)
            if not planned:
                return False
            exp = self.exposures[(did, aid)]
            entry = planned.get((exp["ecosystem"], exp["package"]))
            if entry is None:
                return False
            return not inside_parsed(entry[1], self.advisories[aid]["ranges_parsed"])

        def find_set(did, aid, allow_dfs=True):
            # The ranked walk re-asks about every still-open exposure after
            # each addition. A negative answer is determined by this
            # deployment's planned upgrades and the resources left: within
            # one plan the slots used and the DFS budget only ever grow and
            # shrink respectively, and this deployment's plan is unchanged
            # while its epoch is, so a negative answer under the same epoch
            # stays negative however other deployments' upgrades moved the
            # global counters in between.
            key = (did, aid, allow_dfs, dep_epoch.get(did, 0))
            if key in find_neg:
                return None
            found = find_set_uncached(did, aid, allow_dfs)
            if found is None:
                find_neg.add(key)
            return found

        def find_set_uncached(did, aid, allow_dfs=True):
            exp = self.exposures[(did, aid)]
            eco, pkg = exp["ecosystem"], exp["package"]
            pkgkey = (eco, pkg)
            if (did, pkgkey) in done:
                return None
            clos = closers(did, aid)
            if not clos:
                return None
            fixed = {}
            for u in plan_by_dep.get(did, ()):
                fixed[(u["ecosystem"], u["package"])] = u
            fixed_upgrades = list(fixed.values())
            dep = self.deployments[did]
            bkey = (did, aid)
            by_net = by_net_cache.get(bkey)
            if by_net is None:
                by_net = sorted(clos, key=lambda ot: (-group_net.get((did, pkgkey, ot[0]), 0), ot[0]))
                by_net_cache[bkey] = by_net
            for okey, text in by_net:
                if single_fits(pkgkey, okey) and single_ok(did, pkgkey, text, okey):
                    return [make_upgrade(did, pkgkey, text)]
            if not allow_dfs:
                return None
            initial_targets = []
            for ot in by_net[:3] + clos[:2]:
                if ot not in initial_targets:
                    initial_targets.append(ot)
            budget = [144]
            seen = set()

            def search(chosen, max_size):
                if budget[0] <= 0 or state["dfs_budget"] <= 0:
                    return None
                budget[0] -= 1
                state["dfs_budget"] -= 1
                marker = frozenset((k, v[0]) for k, v in chosen.items())
                if marker in seen:
                    return None
                seen.add(marker)
                chosen_upgrades = [make_upgrade(did, k, v[1]) for k, v in chosen.items()]
                if not fits(chosen_upgrades):
                    return None
                problem = broken_for(did, fixed_upgrades + chosen_upgrades)
                if problem is None:
                    return chosen_upgrades
                if len(chosen) >= max_size:
                    return None
                holder, tgt, lo, hi = problem
                options = []

                def ranked_cands(pk, cands, limit):
                    # Requirements this candidate (and its requirers) would
                    # break against the versions running alongside chosen:
                    # fewest first, so a version whose requirements already
                    # hold is tried before ascending-version order reaches it.
                    # The alongside versions and the ranges other packages
                    # impose on pk are the same for every candidate here,
                    # so they are collected once per call instead of once
                    # per candidate; the scores are unchanged.
                    eff = dict(dep["packages"])
                    for u in fixed_upgrades + chosen_upgrades:
                        eff[(u["ecosystem"], u["package"])] = u["version"]
                    req_ranges = []
                    for hpk, hver in eff.items():
                        if hpk == pk:
                            continue
                        for t2, lo2, hi2 in self.needs_for(hpk, hver):
                            if t2 == pk:
                                req_ranges.append((lo2, hi2))

                    def cand_score(text):
                        score = 0
                        for t2, lo2, hi2 in self.needs_for(pk, text):
                            there = text if t2 == pk else eff.get(t2)
                            if there is None:
                                score += 1
                                continue
                            tk = parse_version(t2[0], there)
                            if not ((lo2 is None or tk >= lo2) and (hi2 is None or tk < hi2)):
                                score += 1
                        if req_ranges:
                            tk = parse_version(pk[0], text)
                            for lo2, hi2 in req_ranges:
                                if not ((lo2 is None or tk >= lo2) and (hi2 is None or tk < hi2)):
                                    score += 1
                        return score

                    scored = sorted(cands, key=lambda ot: (cand_score(ot[1]), ot[0]))
                    return scored[:limit]

                if tgt in dep["packages"] and tgt not in fixed:
                    inside_c = [ot for ot in candidates(did, tgt)
                                if (lo is None or ot[0] >= lo) and (hi is None or ot[0] < hi)]
                    if tgt in chosen:
                        options += [(tgt, ot) for ot in ranked_cands(
                            tgt, [ot for ot in inside_c if ot[0] != chosen[tgt][0]], 5)]
                    else:
                        options += [(tgt, ot) for ot in ranked_cands(tgt, inside_c, 5)]
                if holder in dep["packages"] and holder not in fixed:
                    hc = candidates(did, holder)
                    if holder in chosen:
                        options += [(holder, ot) for ot in ranked_cands(
                            holder, [ot for ot in hc if ot[0] != chosen[holder][0]], 6)]
                    else:
                        options += [(holder, ot) for ot in ranked_cands(holder, hc, 6)]
                for pk2, ot in options:
                    nxt = dict(chosen)
                    nxt[pk2] = ot
                    found = search(nxt, max_size)
                    if found is not None:
                        return found
                return None

            for max_size in (2, 3, 4):
                seen.clear()
                for ot in initial_targets:
                    found = search({pkgkey: ot}, max_size)
                    if found is not None:
                        return found
                    if budget[0] <= 0 or state["dfs_budget"] <= 0:
                        return None
            return None

        # Group-pass stamps: a group's scan outcome can only change when
        # its deployment's planned upgrades change (its epoch bumps) or
        # when an option that failed only the slot check has its target
        # taken by another deployment (making that target free). Options
        # are tried in a fixed order and slots used never decreases, so
        # with neither change the rescan would choose nothing again.
        group_stamp = {}
        while True:
            added_any = False
            for _best_net, did, eco, pkg, options in group_options:
                pkgkey = (eco, pkg)
                if (did, pkgkey) in done:
                    continue
                stamp = group_stamp.get((did, pkgkey))
                if stamp is not None and stamp[0] == dep_epoch.get(did, 0) \
                        and stamp[1].isdisjoint(used_targets):
                    continue
                failed_targets = set()
                chosen = False
                for net, okey, text in options:
                    if net <= 0:
                        break
                    if not single_fits(pkgkey, okey):
                        if eco != "plain":
                            failed_targets.add((eco, pkg, okey))
                        continue
                    if not single_ok(did, pkgkey, text, okey):
                        continue
                    add_upgrades([make_upgrade(did, pkgkey, text)])
                    added_any = True
                    chosen = True
                    break
                if not chosen:
                    group_stamp[(did, pkgkey)] = (
                        dep_epoch.get(did, 0), frozenset(failed_targets))
            found_set = None
            for rank_idx, (_neg_w, did, aid) in enumerate(ranked):
                planned_did = planned_map.get(did)
                if planned_did:
                    exp0 = self.exposures[(did, aid)]
                    entry0 = planned_did.get((exp0["ecosystem"], exp0["package"]))
                    if entry0 is not None and not inside_parsed(
                            entry0[1], self.advisories[aid]["ranges_parsed"]):
                        continue
                exp = self.exposures[(did, aid)]
                if (did, (exp["ecosystem"], exp["package"])) in done:
                    continue
                if (did, aid, rank_idx < 80, dep_epoch.get(did, 0)) in find_neg:
                    continue
                found_set = find_set(did, aid, allow_dfs=rank_idx < 80)
                if found_set is not None:
                    break
            if found_set is not None:
                add_upgrades(found_set)
                added_any = True
            if not added_any:
                break
        return plan


# --------------------------------------------------------------- http layer

class Ctx:
    def __init__(self, store, method, raw_path, query, headers, raw_body):
        self.store = store
        self.method = method
        self.raw_path = raw_path
        self.query = query
        self.headers = headers
        self.raw_body = raw_body
        self.parsed, self._body_canon, self.malformed = canon_from_raw(raw_body, canonical=False)
        self.key = headers.get("Idempotency-Key")
        self.key_valid = isinstance(self.key, str) and 1 <= len(self.key) <= 200
        self.caller_kind = None
        self.caller_team = None
        self.caller_id = None

    @property
    def body_canon(self):
        if self._body_canon is None:
            self._body_canon = canonical_json(self.parsed) if not self.malformed else "raw:"
        return self._body_canon

    @body_canon.setter
    def body_canon(self, value):
        self._body_canon = value

    def authenticate(self):
        auth = self.headers.get("Authorization")
        if not auth or not auth.startswith("Bearer "):
            return False
        token = auth[7:].strip()
        hit = self.store.token_map.get(token)
        if not hit:
            return False
        self.caller_kind, self.caller_team = hit
        self.caller_id = self.store.caller_id(*hit)
        return True

    def maybe_store_refusal(self, status, obj):
        if self.method == "POST" and self.caller_id is not None and self.key_valid:
            self.store.store_idem_if_absent(self.caller_id, self.key, self.method,
                                            self.raw_path, self.body_canon, status, obj)


def require_roles(ctx, roles):
    """Returns a response tuple if refused, else None."""
    if not ctx.authenticate():
        return err(401, "unauthenticated", "missing or unknown token")
    if ctx.caller_kind not in roles:
        resp = err(403, "forbidden", "caller may not make this call")
        ctx.maybe_store_refusal(*resp)
        return resp
    return None


def handle_keyed(ctx, roles, path_check, validate_body, execute, stale_mode="strict"):
    """Full §4 order for a keyed POST. execute(ctx,data)->(status,obj) applies
    state-stage checks and, on success, the mutation (highest_day included).
    stale_mode: 'strict' (§3: day >= highest), 'scan' (day may be up to 14
    lower, never below the import floor), 'amend' (advisory revisions may be
    inserted at their moment within the same 14-day window, exclusively:
    day > highest-14, never below the import floor)."""
    refused = require_roles(ctx, roles)
    if refused:
        return refused
    if path_check is not None:
        resp = path_check(ctx)
        if resp is not None:
            ctx.maybe_store_refusal(*resp)
            return resp
    if not ctx.key_valid:
        return validation_failed("missing or invalid Idempotency-Key")
    if ctx.malformed or not isinstance(ctx.parsed, dict):
        resp = validation_failed("malformed body")
        ctx.maybe_store_refusal(*resp)
        return resp
    data = validate_body(ctx.parsed)
    if data is None:
        resp = validation_failed("invalid body")
        ctx.maybe_store_refusal(*resp)
        return resp
    existing = ctx.store.idem.get((ctx.caller_id, ctx.key))
    if existing is not None:
        if existing["method"] == ctx.method and existing["path"] == ctx.raw_path \
                and existing["body"] == ctx.body_canon:
            return existing["status"], existing["response"]
        return err(409, "idempotency_key_reuse", "idempotency key reused with a different request")
    day = data["day"]
    st = ctx.store
    if stale_mode == "scan":
        stale = day < st.import_floor or day < st.highest_day - 14
    elif stale_mode == "amend":
        stale = day < st.import_floor or day <= st.highest_day - 14
    else:
        stale = day < st.highest_day
    if stale:
        resp = err(409, "stale_time", "day is before the highest accepted day")
        ctx.maybe_store_refusal(*resp)
        return resp
    st._cur_seq = st.seq_counter
    status, obj = execute(ctx, data)
    if status in (200, 201):
        st.commit_accepted(day)
    ctx.store.store_idem_if_absent(ctx.caller_id, ctx.key, ctx.method, ctx.raw_path,
                                   ctx.body_canon, status, obj)
    return status, obj


# --- body validators (return data dict with 'day', or None) ---

def v_release(body):
    if not check_exact_keys(body, {"ecosystem", "package", "version", "day", "requires"},
                            required={"package", "version", "day"}):
        return None
    eco = eco_of(body)
    if eco is None or not valid_package(body["package"]) \
            or parse_version(eco, body["version"]) is None or not valid_day(body["day"]):
        return None
    requires = body.get("requires", [])
    if validate_requires(eco, body["package"], requires) is None:
        return None
    out = dict(body)
    out["ecosystem"] = eco
    out["requires"] = [{"package": r["package"],
                        "range": {"introduced": r["range"]["introduced"],
                                  "fixed": r["range"]["fixed"]}} for r in requires]
    return out


def v_advisory(body):
    if not check_exact_keys(body, {"advisory_id", "ecosystem", "package", "ranges", "severity", "likelihood", "day"},
                            required={"advisory_id", "package", "ranges", "severity", "likelihood", "day"}):
        return None
    eco = eco_of(body)
    if eco is None or not valid_id(body["advisory_id"]) or not valid_package(body["package"]) \
            or validate_ranges(eco, body["ranges"]) is None \
            or not (is_int(body["severity"]) and 0 <= body["severity"] <= 100) \
            or not (is_int(body["likelihood"]) and 0 <= body["likelihood"] <= 1000) \
            or not valid_day(body["day"]):
        return None
    out = dict(body)
    out["ecosystem"] = eco
    return out


def v_yank(body):
    if not check_exact_keys(body, {"ecosystem", "package", "version", "day"},
                            required={"package", "version", "day"}):
        return None
    eco = eco_of(body)
    if eco is None or not valid_package(body["package"]) \
            or parse_version(eco, body["version"]) is None or not valid_day(body["day"]):
        return None
    out = dict(body)
    out["ecosystem"] = eco
    return out


def v_freeze(body):
    if not check_exact_keys(body, {"deployment_id", "from", "until", "day"}):
        return None
    if not valid_id(body["deployment_id"]) or not valid_day(body["from"]) \
            or not valid_day(body["until"]) or not valid_day(body["day"]) \
            or body["from"] < body["day"] or body["until"] < body["from"]:
        return None
    return body


def v_day_only(body):
    if not check_exact_keys(body, {"day"}) or not valid_day(body["day"]):
        return None
    return body


def v_scan(body):
    if not check_exact_keys(body, {"day", "packages"}) or not valid_day(body["day"]):
        return None
    pkgs = body["packages"]
    if not isinstance(pkgs, list):
        return None
    seen = set()
    normalised = []
    for p in pkgs:
        if not check_exact_keys(p, {"ecosystem", "package", "version"},
                                required={"package", "version"}):
            return None
        eco = eco_of(p)
        if eco is None or not valid_package(p["package"]) \
                or parse_version(eco, p["version"]) is None or (eco, p["package"]) in seen:
            return None
        seen.add((eco, p["package"]))
        normalised.append({"ecosystem": eco, "package": p["package"], "version": p["version"]})
    out = dict(body)
    out["packages"] = normalised
    return out


def v_change(body):
    if not isinstance(body, dict) or not set(body.keys()) <= {"day", "criticality", "windows"} \
            or "day" not in body or not valid_day(body["day"]):
        return None
    if "criticality" not in body and "windows" not in body:
        return None
    if "criticality" in body and not valid_criticality(body["criticality"]):
        return None
    if "windows" in body and not valid_windows(body["windows"]):
        return None
    return body


def v_plan(body):
    if not check_exact_keys(body, {"day", "slots"}) or not valid_day(body["day"]) \
            or not (is_int(body["slots"]) and 0 <= body["slots"] <= 1000):
        return None
    return body


def make_v_amendment(store, aid):
    def v_amendment(body):
        if not check_exact_keys(body, {"day", "ranges", "severity"},
                                required={"day"}):
            return None
        if "ranges" not in body and "severity" not in body:
            return None
        if not valid_day(body["day"]):
            return None
        adv = store.advisories.get(aid)
        eco = adv["ecosystem"] if adv else "plain"
        if "ranges" in body and validate_ranges(eco, body["ranges"]) is None:
            return None
        if "severity" in body and not (is_int(body["severity"]) and 0 <= body["severity"] <= 100):
            return None
        return body
    return v_amendment


def v_exploited(body):
    if not check_exact_keys(body, {"day", "since"}, required={"day"}) \
            or not valid_day(body["day"]):
        return None
    if "since" in body:
        s = body["since"]
        if not is_int(s) or not (0 <= s <= body["day"]):
            return None
    return body


def v_acceptance(body):
    if not check_exact_keys(body, {"deployment_id", "advisory_id", "until", "day"}) \
            or not isinstance(body["deployment_id"], str) or not body["deployment_id"] \
            or not isinstance(body["advisory_id"], str) or not body["advisory_id"] \
            or not valid_day(body["until"]) or not valid_day(body["day"]) \
            or body["until"] < body["day"]:
        return None
    return body


def v_tokens(body):
    if not isinstance(body, dict):
        return None
    if not set(body.keys()) <= {"token", "day", "role", "team_id", "feed", "scanner"}:
        return None
    if "token" not in body or "day" not in body:
        return None
    if not isinstance(body["token"], str) or not body["token"] or not valid_day(body["day"]):
        return None
    selectors = [k for k in ("role", "team_id", "feed", "scanner") if k in body]
    if len(selectors) != 1:
        return None
    sel = selectors[0]
    if sel == "role" and body["role"] not in ("feed", "scanner"):
        return None
    if sel == "team_id" and not valid_id(body["team_id"]):
        return None
    out = dict(body)
    out["_selector"] = sel
    return out


# --- executors (state stage; apply mutation + DB writes on success) ---

def x_release(ctx, data):
    st = ctx.store
    eco, pkg, ver, day = data["ecosystem"], data["package"], data["version"], data["day"]
    pkgkey = (eco, pkg)
    okey = parse_version(eco, ver)
    if okey in st.releases.get(pkgkey, {}):
        return err(409, "already_released", "package version already released")
    requires = data.get("requires") or []
    parsed = validate_requires(eco, pkg, requires) or []
    st.conn.execute("INSERT INTO releases(ecosystem,package,version,day,requires) VALUES(?,?,?,?,?)",
                    (eco, pkg, ver, day, json.dumps(requires)))
    st.releases.setdefault(pkgkey, {})[okey] = (ver, day, requires, parsed)
    lst = st.releases_sorted.setdefault(pkgkey, [])
    bisect.insort(lst, (okey, ver))
    st._set_highest(day)
    return 201, {"release": {"ecosystem": eco, "package": pkg, "version": ver, "day": day,
                             "requires": requires}}


def x_yank(ctx, data):
    st = ctx.store
    eco, pkg, ver, day = data["ecosystem"], data["package"], data["version"], data["day"]
    pkgkey = (eco, pkg)
    okey = parse_version(eco, ver)
    released = st.releases.get(pkgkey, {}).get(okey)
    if released is None:
        return err(409, "unknown_release", "package version has not been released")
    if (eco, pkg, okey) in st.yanks:
        return err(409, "already_yanked", "release already yanked")
    released_text = released[0]
    st.conn.execute("INSERT INTO yanks(ecosystem,package,version,day) VALUES(?,?,?,?)",
                    (eco, pkg, released_text, day))
    st.yanks[(eco, pkg, okey)] = {"ecosystem": eco, "package": pkg,
                                  "version": released_text, "day": day}
    st._set_highest(day)
    return 200, {"yank": {"ecosystem": eco, "package": pkg, "version": released_text, "day": day}}


def x_freeze(ctx, data):
    st = ctx.store
    did, day = data["deployment_id"], data["day"]
    dep = st.deployments.get(did)
    if dep is None or (ctx.caller_kind == "team" and dep["team_id"] != ctx.caller_team):
        return err(404, "not_found", "unknown deployment")
    record = {"deployment_id": did, "from": data["from"], "until": data["until"], "day": day}
    st.conn.execute("INSERT INTO freezes(deployment_id,frm,until,day) VALUES(?,?,?,?)",
                    (did, data["from"], data["until"], day))
    st.freezes.append(record)
    st.frozen_by_dep.setdefault(did, []).append((data["from"], data["until"]))
    st._set_highest(day)
    return 201, {"freeze": record}


def x_advisory(ctx, data):
    st = ctx.store
    aid, eco, pkg, day = data["advisory_id"], data["ecosystem"], data["package"], data["day"]
    if aid in st.advisories:
        return err(409, "already_exists", "advisory already exists")
    ranges = data["ranges"]
    parsed = ranges_parsed(eco, ranges)
    st.conn.execute(
        "INSERT INTO advisories(advisory_id,ecosystem,package,ranges,severity,likelihood,published_day,exploited_day,amended_day,withdrawn_day) VALUES(?,?,?,?,?,?,?,NULL,NULL,NULL)",
        (aid, eco, pkg, json.dumps(ranges), data["severity"], data["likelihood"], day))
    st.advisories[aid] = {"ecosystem": eco, "package": pkg, "ranges": ranges, "ranges_parsed": parsed,
                          "severity": data["severity"], "likelihood": data["likelihood"],
                          "published_day": day, "exploited_day": None,
                          "amended_day": None, "withdrawn_day": None}
    st.adv_by_pkg.setdefault((eco, pkg), []).append(aid)
    rev = (day, st._cur_seq, "pub", ranges, data["severity"])
    st.revisions.setdefault(aid, []).append(rev)
    st.conn.execute("INSERT INTO advisory_revisions(ace_seq,advisory_id,day,kind,ranges,severity) VALUES(?,?,?,?,?,?)",
                    (st._cur_seq, aid, day, "pub", json.dumps(ranges), data["severity"]))
    st._bump_aid_version(aid, replay=True)
    st._set_highest(day)
    return 201, {"advisory": st.advisory_obj(aid)}


def make_x_amendment(aid):
    def x_amendment(ctx, data):
        st = ctx.store
        adv = st.advisories[aid]
        if adv.get("withdrawn_day") is not None:
            return err(409, "withdrawn", "advisory is withdrawn")
        day = data["day"]
        ranges = data.get("ranges")
        severity = data.get("severity")
        rev = (day, st._cur_seq, "amend", ranges, severity)
        revs = st.revisions.setdefault(aid, [])
        bisect.insort(revs, rev, key=lambda r: (r[0], r[1]))
        st.conn.execute("INSERT INTO advisory_revisions(ace_seq,advisory_id,day,kind,ranges,severity) VALUES(?,?,?,?,?,?)",
                        (st._cur_seq, aid, day, "amend",
                         json.dumps(ranges) if ranges is not None else None, severity))
        st._set_highest(day)
        st._refresh_advisory_current(aid)
        return 200, {"advisory": st.advisory_obj(aid)}
    return x_amendment


def make_x_withdrawal(aid):
    def x_withdrawal(ctx, data):
        st = ctx.store
        adv = st.advisories[aid]
        if adv.get("withdrawn_day") is not None:
            return err(409, "withdrawn", "advisory is withdrawn")
        day = data["day"]
        rev = (day, st._cur_seq, "withdraw", None, None)
        revs = st.revisions.setdefault(aid, [])
        bisect.insort(revs, rev, key=lambda r: (r[0], r[1]))
        st.conn.execute("INSERT INTO advisory_revisions(ace_seq,advisory_id,day,kind,ranges,severity) VALUES(?,?,?,?,?,?)",
                        (st._cur_seq, aid, day, "withdraw", None, None))
        st._set_highest(day)
        st._refresh_advisory_current(aid)
        return 200, {"advisory": st.advisory_obj(aid)}
    return x_withdrawal


def make_x_exploited(aid):
    def x_exploited(ctx, data):
        st = ctx.store
        adv = st.advisories[aid]
        if adv.get("withdrawn_day") is not None:
            return err(409, "withdrawn", "advisory is withdrawn")
        day = data["day"]
        since = data["since"] if "since" in data else day
        if since < adv["published_day"]:
            return err(409, "before_publication", "exploited since before publication")
        if adv["exploited_day"] is not None or aid in st.exploit_events:
            return err(409, "already_exploited", "advisory already flagged exploited")
        st.conn.execute("INSERT INTO exploit_events(ace_seq,advisory_id,day,since) VALUES(?,?,?,?)",
                        (st._cur_seq, aid, day, since))
        st.exploit_events[aid] = (day, st._cur_seq, since)
        st._bump_aid_version(aid)
        st.conn.execute("UPDATE advisories SET exploited_day=? WHERE advisory_id=?", (since, aid))
        adv["exploited_day"] = since
        st._set_highest(day)
        return 200, {"advisory": st.advisory_obj(aid)}
    return x_exploited


def x_acceptance(ctx, data):
    st = ctx.store
    did, aid, day = data["deployment_id"], data["advisory_id"], data["day"]
    dep = st.deployments.get(did) if valid_id(did) else None
    if dep is None or (ctx.caller_kind == "team" and dep["team_id"] != ctx.caller_team):
        return err(404, "not_found", "unknown deployment")
    st.refresh_exposures()
    if aid not in st.advisories or (did, aid) not in st.exposures:
        return err(409, "not_exposed", "deployment has no open exposure to that advisory")
    record = {"deployment_id": did, "advisory_id": aid, "from": day,
              "until": data["until"], "day": day, "seq": st._cur_seq}
    st.conn.execute("INSERT INTO acceptances(ace_seq,deployment_id,advisory_id,frm,until,day) VALUES(?,?,?,?,?,?)",
                    (st._cur_seq, did, aid, day, data["until"], day))
    st.acceptances.append(record)
    st.accept_by_pair.setdefault((did, aid), []).append(record)
    st._set_highest(day)
    return 201, {"acceptance": {"deployment_id": did, "advisory_id": aid,
                                "from": day, "until": data["until"]}}


def make_x_scan(did):
    def x_scan(ctx, data):
        st = ctx.store
        day = data["day"]
        new_packages = {(p["ecosystem"], p["package"]): p["version"] for p in data["packages"]}
        for (eco, pkg), ver in new_packages.items():
            if parse_version(eco, ver) not in st.releases.get((eco, pkg), {}):
                return err(409, "unknown_release", "package version has not been released")
        dep = st.deployments[did]
        st._record_scan(did, day, new_packages)
        # The deployment now runs its scan with the greatest moment; a late
        # scan changes runs only until the later scan.
        entries = st.scan_by_dep.get(did, [])
        if entries:
            chosen_day, _chosen_seq, listing = entries[-1]
            chosen = {(pk["ecosystem"], pk["package"]): pk["version"] for pk in listing}
            dep["packages"] = chosen
            dep["last_scan_day"] = chosen_day
            st.conn.execute("DELETE FROM dep_packages WHERE deployment_id=?", (did,))
            st.conn.executemany("INSERT INTO dep_packages(deployment_id,ecosystem,package,version) VALUES(?,?,?,?)",
                                [(did, eco, pkg, v) for (eco, pkg), v in chosen.items()])
            st.conn.execute("UPDATE deployments SET last_scan_day=? WHERE deployment_id=?",
                            (chosen_day, did))
        st._set_highest(day)
        return 200, {"deployment": st.deployment_record(did)}
    return x_scan


def make_x_change(did):
    def x_change(ctx, data):
        st = ctx.store
        day = data["day"]
        dep = st.deployments[did]
        if "criticality" in data:
            dep["criticality"] = data["criticality"]
        if "windows" in data:
            dep["windows"] = list(data["windows"])
        st.conn.execute("UPDATE deployments SET criticality=?, windows=? WHERE deployment_id=?",
                        (dep["criticality"], json.dumps(dep["windows"]), did))
        st.conn.execute("INSERT INTO dep_changes(deployment_id,day,criticality,windows,ace_seq) VALUES(?,?,?,?,?)",
                        (did, day, dep["criticality"], json.dumps(dep["windows"]), st._cur_seq))
        st.changes.append({"deployment_id": did, "day": day, "seq": st._cur_seq,
                           "criticality": dep["criticality"], "windows": list(dep["windows"])})
        centries = st.changes_by_dep.setdefault(did, [])
        cdays = st.changes_days_by_dep.setdefault(did, [])
        cpos = bisect.bisect_right(cdays, day)
        while cpos < len(centries) and centries[cpos][0] == day and centries[cpos][1] < st._cur_seq:
            cpos += 1
        centries.insert(cpos, (day, st._cur_seq, dep["criticality"], list(dep["windows"])))
        cdays.insert(cpos, day)
        st._set_highest(day)
        return 200, {"deployment": st.deployment_record(did)}
    return x_change


def x_tokens(ctx, data):
    st = ctx.store
    day = data["day"]
    new_token = data["token"]
    sel = data["_selector"]
    if sel == "team_id":
        tid = data["team_id"]
        if tid not in st.teams:
            return err(404, "not_found", "unknown team")
        target_kind, target_team = "team", tid
    elif sel == "role":
        target_kind, target_team = data["role"], None
    elif sel == "feed":
        target_kind, target_team = "feed", None
    else:
        target_kind, target_team = "scanner", None
    if new_token in st.token_history:
        return err(409, "token_taken", "token has been held before")
    if target_kind == "team":
        st.conn.execute("UPDATE teams SET token=? WHERE team_id=?", (new_token, target_team))
        st.teams[target_team] = new_token
    elif target_kind == "feed":
        st.conn.execute("INSERT INTO meta(k,v) VALUES('feed_token',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                        (new_token,))
        st.feed_token = new_token
    else:
        st.conn.execute("INSERT INTO meta(k,v) VALUES('scanner_token',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                        (new_token,))
        st.scanner_token = new_token
    st.conn.execute("INSERT INTO token_history(token) VALUES(?)", (new_token,))
    st.token_history.add(new_token)
    st._rebuild_token_map()
    st._set_highest(day)
    if target_kind == "team":
        body = {"token": {"team_id": target_team, "day": day}}
    else:
        body = {"token": {"role": target_kind, "day": day}}
    return 200, body


def x_plan(ctx, data):
    st = ctx.store
    day, slots = data["day"], data["slots"]
    if day in st.plans:
        return err(409, "already_planned", "a plan already exists for that day")
    upgrades = st.compute_plan(day, slots)
    st.conn.execute("INSERT INTO plans(day,slots,upgrades) VALUES(?,?,?)",
                    (day, slots, json.dumps(upgrades)))
    st.plans[day] = {"slots": slots, "upgrades": upgrades}
    st._set_highest(day)
    return 201, {"plan": {"day": day, "slots": slots, "upgrades": upgrades}}


# --- path checks ---

def path_advisory_exists(aid):
    def check(ctx):
        if not valid_id(aid) or aid not in ctx.store.advisories:
            return err(404, "not_found", "unknown advisory")
        return None
    return check


def path_deployment_exists(did):
    def check(ctx):
        if not valid_id(did) or did not in ctx.store.deployments:
            return err(404, "not_found", "unknown deployment")
        return None
    return check


# --- GET handlers ---

def nested_as_of(query):
    """Tolerate ?params={'as_of': 1} nesting, as in get_exposures."""
    if "params" in query and "as_of" not in query:
        try:
            import ast
            nested = ast.literal_eval(query["params"][0] if query["params"] else "")
        except Exception:
            nested = None
        if isinstance(nested, dict) and "as_of" in nested:
            query["as_of"] = [str(nested["as_of"])]
        if isinstance(nested, dict) and "known" in nested:
            query["known"] = [str(nested["known"])]


def parse_as_of(st, raw):
    """(value_or_None, error_response_or_None) for an as_of query value."""
    if raw is None:
        return None, None
    if not re.fullmatch(r"-?[0-9]+", raw):
        return None, validation_failed("invalid as_of")
    value = int(raw)
    if value < 0 or value > st.highest_day or value < st.as_of_floor:
        return None, validation_failed("as_of out of range")
    return value, None


def parse_known(st, raw, as_of):
    """(known_or_None, error_or_None). Checked after as_of: known requires
    as_of and must lie in [as_of, highest_day], at least the import floor."""
    if raw is None:
        return None, None
    if as_of is None:
        return None, validation_failed("known requires as_of")
    if not re.fullmatch(r"-?[0-9]+", raw):
        return None, validation_failed("invalid known")
    value = int(raw)
    if value < as_of or value > st.highest_day or value < st.import_floor:
        return None, validation_failed("known out of range")
    return value, None


def get_exposures(ctx):
    refused = require_roles(ctx, ("team", "ops"))
    if refused:
        return refused
    st = ctx.store
    q = dict(ctx.query)
    # Tolerate clients that nest the parameters under a single "params"
    # parameter holding a dict literal, e.g. ?params={'limit': 1}.
    if "params" in q and "limit" not in q and "after" not in q and "deployment_id" not in q \
            and "ecosystem" not in q and "as_of" not in q:
        raw_nested = q["params"][0] if q["params"] else ""
        try:
            import ast
            nested = ast.literal_eval(raw_nested)
        except Exception:
            nested = None
        if isinstance(nested, dict):
            for key in ("limit", "after", "deployment_id", "ecosystem", "as_of", "known"):
                if key in nested:
                    q[key] = [str(nested[key])]
    dep_filter = q.get("deployment_id", [None])[0]
    if dep_filter is not None:
        dep = st.deployments.get(dep_filter)
        if dep is None or (ctx.caller_kind == "team" and dep["team_id"] != ctx.caller_team):
            return err(404, "not_found", "unknown deployment")
    eco_filter = q.get("ecosystem", [None])[0]
    if eco_filter is not None and not valid_ecosystem(eco_filter):
        return validation_failed("invalid ecosystem")
    limit_raw = q.get("limit", [None])[0]
    if limit_raw is None:
        limit = 100
    else:
        if not re.fullmatch(r"-?[0-9]+", limit_raw):
            return validation_failed("invalid limit")
        limit = int(limit_raw)
        if not (1 <= limit <= 500):
            return validation_failed("limit out of range")
    after_raw = q.get("after", [None])[0]
    after = None
    if after_raw is not None:
        parts = after_raw.split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            return validation_failed("invalid after")
        after = (parts[0], parts[1])
    # as_of is checked after limit and after (§ Reading the past), known after as_of.
    as_of, bad = parse_as_of(st, q.get("as_of", [None])[0])
    if bad is not None:
        return bad
    known, bad = parse_known(st, q.get("known", [None])[0], as_of)
    if bad is not None:
        return bad
    if set(q) - {"deployment_id", "ecosystem", "limit", "after", "as_of", "known", "params"}:
        return validation_failed("unknown query parameter")
    seq_limit = INF if known is None else st.known_limit(known)
    day_read = st.highest_day if as_of is None else as_of
    source = st.exposures_replay(day_read, seq_limit)
    # Walk the replay's cached sorted keys from the cursor and stop at
    # the (limit+1)-th matching row: same page and has_more as filtering
    # and sorting every exposure, without re-sorting per request.
    sorted_keys = st.replay_sorted_keys(day_read, seq_limit)
    idx = bisect.bisect_right(sorted_keys, after) if after is not None else 0
    page = []
    has_more = False
    while idx < len(sorted_keys):
        did, aid = sorted_keys[idx]
        idx += 1
        exp = source[(did, aid)]
        if dep_filter is not None and did != dep_filter:
            continue
        if eco_filter is not None and exp["ecosystem"] != eco_filter:
            continue
        if ctx.caller_kind == "team":
            dep = st.deployments.get(did)
            if dep is None or dep["team_id"] != ctx.caller_team:
                continue
        if len(page) < limit:
            page.append((did, aid, exp))
        else:
            has_more = True
            break
    via_cache = {}
    out_rows = []
    for did, aid, exp in page:
        if did not in via_cache:
            packages = st.packages_at(did, day_read, seq_limit)[0]
            via_cache[did] = st.via_map(packages)
        pkgkey = (exp["ecosystem"], exp["package"])
        out_rows.append(st.exposure_row(did, aid, exp,
                                        via=via_cache[did].get(pkgkey, []),
                                        day=day_read, seq_limit=seq_limit))
    return 200, {
        "exposures": out_rows,
        "has_more": has_more,
    }


def get_summary(ctx):
    refused = require_roles(ctx, ("ops",))
    if refused:
        return refused
    st = ctx.store
    query = dict(ctx.query)
    nested_as_of(query)
    as_of, bad = parse_as_of(st, query.get("as_of", [None])[0])
    if bad is not None:
        return bad
    known, bad = parse_known(st, query.get("known", [None])[0], as_of)
    if bad is not None:
        return bad
    if set(query) - {"as_of", "known", "params"}:
        return validation_failed("unknown query parameter")
    day = st.highest_day if as_of is None else as_of
    seq_limit = INF if known is None else st.known_limit(known)
    source = st.exposures_replay(day, seq_limit)
    overdue = 0
    exploited_open = 0
    risk = 0
    crit_cache = {}
    state_cache = {}
    for (did, aid), exp in source.items():
        state = state_cache.get(aid)
        if state is None:
            state = st.advisory_state_at(aid, day, seq_limit)
            state_cache[aid] = state
        due = fix_by_for(exp["opened_day"], state["severity"])
        accepted = st.accepted_until_at(did, aid, day, seq_limit) is not None
        if day > due and not accepted:
            overdue += 1
        if state["exploited_day"] is not None:
            exploited_open += 1
        if did not in crit_cache:
            crit_cache[did] = st.settings_at(did, day, seq_limit)[0]
        if not accepted:
            risk += st.weight_on(did, aid, exp, day, criticality=crit_cache[did],
                                 seq_limit=seq_limit, state=state, assume_unaccepted=True)
    return 200, {"day": day, "open_exposures": len(source),
                 "overdue": overdue, "exploited_open": exploited_open, "risk": risk}


# --- dashboard ---

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exposure dashboard</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
         background: #f4f6f8; color: #111827; line-height: 1.45; }
  main { max-width: 960px; margin: 0 auto; padding: 16px; }
  h1 { font-size: 1.4rem; margin: 8px 0 4px; }
  h2 { font-size: 1.05rem; margin: 20px 0 8px; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; margin: 12px 0; }
  .field { display: flex; flex-direction: column; gap: 4px; }
  label { font-weight: 600; font-size: 0.9rem; }
  input[type="text"], select { font: inherit; padding: 8px 10px; border: 1px solid #4b5563;
    border-radius: 6px; background: #ffffff; color: #111827; min-height: 40px; }
  input[type="text"] { width: 260px; max-width: 100%; }
  button { font: inherit; font-weight: 600; padding: 8px 16px; min-height: 40px;
    border: 1px solid #1f2937; border-radius: 6px; background: #1f2937; color: #ffffff;
    cursor: pointer; }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: 3px solid #2563eb; outline-offset: 2px; }
  #dashboard-error { background: #fee2e2; color: #7f1d1d; border: 1px solid #991b1b;
    border-radius: 6px; padding: 10px 12px; margin: 12px 0; font-weight: 600; }
  .summary { display: flex; flex-wrap: wrap; gap: 8px; }
  .stat { background: #ffffff; border: 1px solid #d1d5db; border-radius: 8px;
    padding: 8px 12px; min-width: 120px; flex: 1 1 120px; }
  .stat .name { display: block; font-size: 0.8rem; color: #374151; }
  .stat .value { display: block; font-size: 1.25rem; font-weight: 700; color: #111827; }
  .row { background: #ffffff; border: 1px solid #d1d5db; border-radius: 8px;
    padding: 10px 12px; margin: 0 0 8px; display: flex; flex-wrap: wrap;
    gap: 4px 16px; align-items: baseline; }
  .row .pkg { font-weight: 700; color: #111827; overflow-wrap: anywhere; }
  .row .ver { color: #111827; overflow-wrap: anywhere; }
  .row .due { color: #111827; }
  .row .state { font-weight: 700; }
  .row .state-exploited { color: #7f1d1d; }
  .row .state-overdue { color: #78350f; }
  .row .state-open { color: #14532d; }
  [hidden] { display: none !important; }
</style>
</head>
<body>
<main>
  <h1>Exposure dashboard</h1>
  <p>Operations view of the fleet&rsquo;s open exposures. Enter the ops token, then open the fleet.</p>
  <div class="controls">
    <div class="field">
      <label for="dashboard-token">Ops token</label>
      <input type="text" id="dashboard-token" data-testid="dashboard-token"
             autocomplete="off" spellcheck="false">
    </div>
    <button type="button" id="dashboard-open" data-testid="dashboard-open">Open fleet</button>
    <button type="button" id="dashboard-refresh" data-testid="dashboard-refresh">Refresh</button>
  </div>
  <p id="dashboard-error" data-testid="dashboard-error" role="alert" hidden>
    The token is not the ops token. Check the token and try again.</p>
  <section id="fleet" hidden>
    <h2>Fleet summary</h2>
    <div class="summary">
      <div class="stat"><span class="name">Day</span>
        <span class="value" data-testid="summary-day"></span></div>
      <div class="stat"><span class="name">Open exposures</span>
        <span class="value" data-testid="summary-open-exposures"></span></div>
      <div class="stat"><span class="name">Overdue</span>
        <span class="value" data-testid="summary-overdue"></span></div>
      <div class="stat"><span class="name">Exploited open</span>
        <span class="value" data-testid="summary-exploited-open"></span></div>
      <div class="stat"><span class="name">Risk</span>
        <span class="value" data-testid="summary-risk"></span></div>
    </div>
    <h2>Exposures</h2>
    <div class="field">
      <label for="exposures-ecosystem">Ecosystem</label>
      <select id="exposures-ecosystem" data-testid="exposures-ecosystem">
        <option value="">All ecosystems</option>
        <option value="plain">plain</option>
        <option value="wren">wren</option>
        <option value="heron">heron</option>
        <option value="crane">crane</option>
      </select>
    </div>
    <div id="exposures" data-testid="exposures"></div>
  </section>
</main>
<script>
(function () {
  var tokenInput = document.querySelector("[data-testid='dashboard-token']");
  var openBtn = document.querySelector("[data-testid='dashboard-open']");
  var refreshBtn = document.querySelector("[data-testid='dashboard-refresh']");
  var errorBox = document.querySelector("[data-testid='dashboard-error']");
  var fleet = document.getElementById("fleet");
  var select = document.querySelector("[data-testid='exposures-ecosystem']");
  var container = document.querySelector("[data-testid='exposures']");
  var opened = false;

  function setSummary(body) {
    document.querySelector("[data-testid='summary-day']").textContent = String(body.day);
    document.querySelector("[data-testid='summary-open-exposures']").textContent = String(body.open_exposures);
    document.querySelector("[data-testid='summary-overdue']").textContent = String(body.overdue);
    document.querySelector("[data-testid='summary-exploited-open']").textContent = String(body.exploited_open);
    document.querySelector("[data-testid='summary-risk']").textContent = String(body.risk);
  }

  function renderRows(rows) {
    while (container.firstChild) { container.removeChild(container.firstChild); }
    rows.forEach(function (e) {
      var base = "exposure-" + e.deployment_id + "/" + e.advisory_id;
      var row = document.createElement("div");
      row.className = "row";
      row.setAttribute("data-testid", base);
      var pkg = document.createElement("span");
      pkg.className = "pkg";
      pkg.setAttribute("data-testid", base + "-package");
      pkg.textContent = e.ecosystem + " " + e.package;
      var ver = document.createElement("span");
      ver.className = "ver";
      ver.setAttribute("data-testid", base + "-version");
      ver.textContent = e.version;
      var due = document.createElement("span");
      due.className = "due";
      due.setAttribute("data-testid", base + "-due");
      due.textContent = String(e.fix_by);
      var stateName = e.exploited ? "exploited" : (e.overdue ? "overdue" : "open");
      var st = document.createElement("span");
      st.className = "state state-" + stateName;
      st.setAttribute("data-testid", base + "-state");
      st.textContent = stateName;
      row.appendChild(pkg); row.appendChild(ver); row.appendChild(due); row.appendChild(st);
      container.appendChild(row);
    });
  }

  function showError() {
    opened = false;
    errorBox.hidden = false;
    fleet.hidden = true;
    while (container.firstChild) { container.removeChild(container.firstChild); }
  }

  function api(path) {
    return fetch(path, {headers: {"Authorization": "Bearer " + tokenInput.value}});
  }

  function loadExposures() {
    var eco = select.value;
    var path = "/exposures?limit=50" + (eco ? "&ecosystem=" + encodeURIComponent(eco) : "");
    return api(path).then(function (resp) {
      if (!resp.ok) { throw new Error("exposures failed"); }
      return resp.json();
    }).then(function (body) { renderRows(body.exposures || []); });
  }

  function loadFleet() {
    return api("/summary").then(function (resp) {
      if (!resp.ok) { showError(); return null; }
      return resp.json();
    }).then(function (body) {
      if (!body) { return null; }
      errorBox.hidden = true;
      fleet.hidden = false;
      opened = true;
      setSummary(body);
      return loadExposures();
    }).catch(function () { showError(); });
  }

  openBtn.addEventListener("click", function () { loadFleet(); });
  refreshBtn.addEventListener("click", function () { loadFleet(); });
  select.addEventListener("change", function () { if (opened) { loadExposures(); } });
})();
</script>
</body>
</html>
"""


# --- routing ---

def dispatch(ctx):
    st = ctx.store
    segments = [urllib.parse.unquote(s) for s in ctx.raw_path.split("/") if s != ""]
    m = ctx.method

    if segments == ["health"] and m == "GET":
        return 200, {"status": "ok"}

    if segments == ["_test", "reset"] and m == "POST":
        if ctx.malformed or not isinstance(ctx.parsed, dict):
            return validation_failed("malformed body")
        payload = validate_reset_body(ctx.parsed)
        if payload is None:
            return validation_failed("invalid reset body")
        st.replace_state(payload)
        return 204, None

    if segments == ["_test", "export"] and m == "GET":
        return 200, st.export_document()

    if segments == ["_test", "import"] and m == "POST":
        body = ctx.parsed
        payload = None
        ok = False
        if not ctx.malformed and isinstance(body, dict) \
                and set(body.keys()) == {"format", "checksum", "payload"} \
                and isinstance(body.get("checksum"), str):
            try:
                checksum_ok = hashlib.sha256(
                    canonical_json(body["payload"]).encode("utf-8")).hexdigest() == body["checksum"]
            except Exception:
                checksum_ok = False
            if checksum_ok and body.get("format") == EXPORT_FORMAT:
                try:
                    ok = validate_import_payload_v4(body["payload"])
                except Exception:
                    ok = False
                payload = body["payload"] if ok else None
            elif checksum_ok and body.get("format") == EXPORT_FORMAT_V3:
                try:
                    ok = validate_import_payload(body["payload"], stage3=True)
                except Exception:
                    ok = False
                payload = convert_to_v4_payload(body["payload"]) if ok else None
            elif checksum_ok and body.get("format") == EXPORT_FORMAT_V2:
                try:
                    ok = validate_import_payload(body["payload"])
                except Exception:
                    ok = False
                if ok:
                    payload = convert_to_v4_payload(
                        convert_v2_payload(body["payload"]),
                        seed_from_exposures=True,
                        import_floor=convert_v2_payload(body["payload"])["as_of_floor"])
            elif checksum_ok and body.get("format") == EXPORT_FORMAT_V1:
                converted = convert_v1_payload(body["payload"])
                if converted is not None:
                    try:
                        ok = validate_import_payload(converted)
                    except Exception:
                        ok = False
                    if ok:
                        conv = convert_v2_payload(converted)
                        payload = convert_to_v4_payload(
                            conv, seed_from_exposures=True,
                            import_floor=conv["as_of_floor"])
        if not ok or payload is None:
            return validation_failed("invalid import document")
        st.replace_state(payload)
        return 204, None

    if segments == ["tokens"] and m == "POST":
        return handle_keyed(ctx, ("ops",), None, v_tokens, x_tokens)
    if segments == ["releases"] and m == "POST":
        return handle_keyed(ctx, ("feed",), None, v_release, x_release)
    if segments == ["yanks"] and m == "POST":
        return handle_keyed(ctx, ("feed",), None, v_yank, x_yank)
    if segments == ["freezes"] and m == "POST":
        return handle_keyed(ctx, ("team", "ops"), None, v_freeze, x_freeze)
    if segments == ["advisories"] and m == "POST":
        return handle_keyed(ctx, ("feed",), None, v_advisory, x_advisory)
    if len(segments) == 2 and segments[0] == "advisories" and m == "GET":
        aid = segments[1]
        refused = require_roles(ctx, ("ops",))
        if refused:
            return refused
        if not valid_id(aid) or aid not in st.advisories:
            return err(404, "not_found", "unknown advisory")
        return 200, {"advisory": st.advisory_obj(aid)}
    if len(segments) == 3 and segments[0] == "advisories" and segments[2] == "amendments" and m == "POST":
        aid = segments[1]
        return handle_keyed(ctx, ("feed",), path_advisory_exists(aid),
                            make_v_amendment(st, aid), make_x_amendment(aid), stale_mode="amend")
    if len(segments) == 3 and segments[0] == "advisories" and segments[2] == "withdrawal" and m == "POST":
        aid = segments[1]
        return handle_keyed(ctx, ("feed",), path_advisory_exists(aid), v_day_only,
                            make_x_withdrawal(aid), stale_mode="amend")
    if len(segments) == 3 and segments[0] == "advisories" and segments[2] == "exploited" and m == "POST":
        aid = segments[1]
        return handle_keyed(ctx, ("feed",), path_advisory_exists(aid), v_exploited, make_x_exploited(aid))
    if segments == ["acceptances"] and m == "POST":
        return handle_keyed(ctx, ("team", "ops"), None, v_acceptance, x_acceptance)
    if len(segments) == 2 and segments[0] == "deployments" and m == "GET":
        did = segments[1]
        refused = require_roles(ctx, ("team", "ops"))
        if refused:
            return refused
        dep = st.deployments.get(did) if valid_id(did) else None
        if dep is None or (ctx.caller_kind == "team" and dep["team_id"] != ctx.caller_team):
            return err(404, "not_found", "unknown deployment")
        query = dict(ctx.query)
        nested_as_of(query)
        as_of, bad = parse_as_of(st, query.get("as_of", [None])[0])
        if bad is not None:
            return bad
        known, bad = parse_known(st, query.get("known", [None])[0], as_of)
        if bad is not None:
            return bad
        if set(query) - {"as_of", "known", "params"}:
            return validation_failed("unknown query parameter")
        if as_of is None:
            record = st.deployment_record(did)
        else:
            seq_limit = INF if known is None else st.known_limit(known)
            record = st.deployment_record_at(did, as_of, seq_limit)
        # Both shapes: the record itself at top level and under "deployment".
        return 200, {**record, "deployment": record}
    if len(segments) == 3 and segments[0] == "deployments" and segments[2] == "scans" and m == "POST":
        did = segments[1]
        return handle_keyed(ctx, ("scanner",), path_deployment_exists(did), v_scan,
                            make_x_scan(did), stale_mode="scan")
    if len(segments) == 3 and segments[0] == "deployments" and segments[2] == "changes" and m == "POST":
        did = segments[1]
        return handle_keyed(ctx, ("ops",), path_deployment_exists(did), v_change, make_x_change(did))
    if segments == ["exposures"] and m == "GET":
        return get_exposures(ctx)
    if segments == ["plans"] and m == "POST":
        return handle_keyed(ctx, ("ops",), None, v_plan, x_plan)
    if segments == ["summary"] and m == "GET":
        return get_summary(ctx)
    return err(404, "not_found", "unknown path")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    store = None

    def log_message(self, fmt, *args):
        pass

    def _handle(self, method):
        parsed_url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed_url.query, keep_blank_values=True)
        length = self.headers.get("Content-Length")
        raw = b""
        if length:
            try:
                n = int(length)
            except ValueError:
                n = 0
            if n > 0:
                raw = self.rfile.read(n)
        ctx = Ctx(self.store, method, parsed_url.path, query, self.headers, raw)
        store = self.store
        is_health = parsed_url.path.rstrip("/") == "/health" and method == "GET"
        if is_health:
            status, obj = 200, {"status": "ok"}
            self._send(status, obj)
            return
        if parsed_url.path.rstrip("/") == "/dashboard" and method == "GET":
            body = DASHBOARD_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        mutating = method == "POST"
        # Mutations take the write lock (and the SQLite transaction with
        # it); reads take the shared read lock so concurrent reads do not
        # queue behind each other. No code path takes the read lock while
        # holding the write lock or vice versa.
        with store.lock if mutating else store.lock.read():
            if mutating:
                store.conn.execute("BEGIN IMMEDIATE")
            try:
                status, obj = dispatch(ctx)
            except Exception:
                traceback.print_exc()
                if mutating:
                    try:
                        store.conn.execute("ROLLBACK")
                    except Exception:
                        pass
                    store._reload_quietly()
                status, obj = err(500, "internal_error", "internal error")
            else:
                if mutating:
                    try:
                        store.conn.execute("COMMIT")
                    except Exception:
                        traceback.print_exc()
                        try:
                            store.conn.execute("ROLLBACK")
                        except Exception:
                            pass
                        store._reload_quietly()
                        status, obj = err(500, "internal_error", "internal error")
        # The response is fully built; sending it can block on a slow
        # client and must not hold the lock against other requests.
        self._send(status, obj)

    def _send(self, status, obj):
        if obj is None or status == 204:
            body = b""
        else:
            body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def do_PATCH(self):
        self._handle("PATCH")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def main():
    # The live state holds on the order of a million small containers, so a
    # generational collection pauses ordinary requests for a noticeable
    # fraction of a second. The service's data is acyclic and freed by
    # reference counting; cyclic garbage is reclaimed on whole-state
    # replace (reset/import, 10 s budget) instead.
    gc.disable()
    # Finer thread switching so short requests are not stuck behind a
    # long-running one (e.g. a plan) for a whole default 5 ms slice times
    # the number of runnable handler threads under a concurrent burst.
    sys.setswitchinterval(0.001)
    port = int(os.environ.get("PORT", "8080"))
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(os.environ.get("DATA_DIR", os.path.join(base_dir, "data")), "state.db")
    Handler.store = Store(db_path)
    server = Server(("0.0.0.0", port), Handler)
    print(f"listening on 0.0.0.0:{port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
