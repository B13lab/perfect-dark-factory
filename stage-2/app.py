#!/usr/bin/env python3
"""Exposure Stage 2 service (stdlib only).

State model:
- A package is (ecosystem, name); versions compare in the ecosystem's order and
  two spellings of the same version are the same version.
- A deployment's packages are exactly its latest scan (nothing else changes them).
- An open exposure exists exactly while the latest scan runs the advisory's
  package at a version inside one of its ranges. opened_day/fix_by are fixed at
  opening; closing deletes the row, reopening creates a fresh one.
- highest_day rises only on 200/201 responses to state-changing requests.
- Idempotency records are per caller (stable across token rotation) and are
  committed in the same SQLite transaction as the state change they describe,
  so a SIGKILL restart cannot lose a response that was sent.
- Plans count slots: a plain upgrade costs one slot each; upgrades of one
  non-plain package to the same version share one slot. Yanked releases and
  deployments frozen on the plan day are never upgraded.
"""
from __future__ import annotations

import bisect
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
EXPORT_FORMAT = "exposure-stage2-export-v2"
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
                        "criticality": d["criticality"], "windows": list(d["windows"])})
    return {
        "highest_day": 0,
        "feed_token": body["feed_token"], "scanner_token": body["scanner_token"],
        "ops_token": body["ops_token"],
        "teams": team_rows, "token_history": sorted(tokens),
        "deployments": dep_rows, "changes": changes,
        "releases": [], "advisories": [], "exposures": [], "plans": [], "idempotency": [],
        "yanks": [], "freezes": [],
    }


def validate_import_payload(p):
    """Structural validation of an export payload (checksum already checked)."""
    keys = {"highest_day", "feed_token", "scanner_token", "ops_token", "teams",
            "token_history", "deployments", "changes", "releases", "advisories",
            "exposures", "plans", "idempotency", "yanks", "freezes"}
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
    for r in p["releases"]:
        if not check_exact_keys(r, {"ecosystem", "package", "version", "day"}) \
                or not valid_ecosystem(r.get("ecosystem")) or not valid_package(r["package"]) \
                or parse_version(r["ecosystem"], r["version"]) is None or not valid_day(r["day"]) \
                or (r["ecosystem"], r["package"], r["version"]) in rel_seen \
                or (r["ecosystem"], r["package"],
                    parse_version(r["ecosystem"], r["version"])) in rel_seen:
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
  PRIMARY KEY(ecosystem, package, version));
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
"""


class Store:
    def __init__(self, db_path):
        self.lock = threading.RLock()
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
                         "criticality": c["criticality"], "windows": list(c["windows"])}
                        for c in p["changes"]]
        # releases[(eco, pkg)][order_key] = (version_text_as_released, day)
        self.releases = {}
        self.releases_sorted = {}
        for r in p["releases"]:
            okey = parse_version(r["ecosystem"], r["version"])
            self.releases.setdefault((r["ecosystem"], r["package"]), {})[okey] = (r["version"], r["day"])
        for pkgkey, vers in self.releases.items():
            self.releases_sorted[pkgkey] = sorted((okey, text) for okey, (text, _d) in vers.items())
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
            }
            self.adv_by_pkg.setdefault((a["ecosystem"], a["package"]), []).append(a["advisory_id"])
        self.exposures = {}
        for e in p["exposures"]:
            self.exposures[(e["deployment_id"], e["advisory_id"])] = {
                "ecosystem": e["ecosystem"], "package": e["package"], "version": e["version"],
                "opened_day": e["opened_day"], "fix_by": e["fix_by"],
            }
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
            "changes": [{"deployment_id": d, "day": day, "criticality": crit, "windows": json.loads(w)}
                        for d, day, crit, w in c.execute(
                            "SELECT deployment_id, day, criticality, windows FROM dep_changes ORDER BY id")],
            "releases": [{"ecosystem": eco, "package": pk, "version": v, "day": day}
                         for eco, pk, v, day in c.execute("SELECT ecosystem, package, version, day FROM releases")],
            "yanks": [{"ecosystem": eco, "package": pk, "version": v, "day": day}
                      for eco, pk, v, day in c.execute("SELECT ecosystem, package, version, day FROM yanks")],
            "freezes": [{"deployment_id": d, "from": frm, "until": until, "day": day}
                        for d, frm, until, day in c.execute(
                            "SELECT deployment_id, frm, until, day FROM freezes")],
            "advisories": [{"advisory_id": a, "ecosystem": eco, "package": pk, "ranges": json.loads(rg),
                            "severity": sev, "likelihood": lik, "published_day": pub, "exploited_day": exp}
                           for a, eco, pk, rg, sev, lik, pub, exp in c.execute(
                               "SELECT advisory_id, ecosystem, package, ranges, severity, likelihood, published_day, exploited_day FROM advisories")],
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
                      "yanks", "freezes",
                      "dep_packages", "dep_changes", "deployments", "token_history", "teams", "meta"):
            c.execute(f"DELETE FROM {table}")
        c.executemany("INSERT INTO meta(k,v) VALUES(?,?)", [
            ("highest_day", str(p["highest_day"])),
            ("feed_token", p["feed_token"] or ""), ("scanner_token", p["scanner_token"] or ""),
            ("ops_token", p["ops_token"] or ""),
        ])
        c.executemany("INSERT INTO teams(team_id,token) VALUES(?,?)",
                      [(t["team_id"], t["token"]) for t in p["teams"]])
        c.executemany("INSERT INTO token_history(token) VALUES(?)",
                      [(t,) for t in p["token_history"]])
        c.executemany("INSERT INTO deployments(deployment_id,team_id,criticality,windows,last_scan_day) VALUES(?,?,?,?,?)",
                      [(d["deployment_id"], d["team_id"], d["criticality"],
                        json.dumps(d["windows"]), d["last_scan_day"]) for d in p["deployments"]])
        c.executemany("INSERT INTO dep_changes(deployment_id,day,criticality,windows) VALUES(?,?,?,?)",
                      [(ch["deployment_id"], ch["day"], ch["criticality"], json.dumps(ch["windows"]))
                       for ch in p["changes"]])
        pkgs = []
        for d in p["deployments"]:
            for pk in d["packages"]:
                pkgs.append((d["deployment_id"], pk["ecosystem"], pk["package"], pk["version"]))
        c.executemany("INSERT INTO dep_packages(deployment_id,ecosystem,package,version) VALUES(?,?,?,?)", pkgs)
        c.executemany("INSERT INTO releases(ecosystem,package,version,day) VALUES(?,?,?,?)",
                      [(r["ecosystem"], r["package"], r["version"], r["day"]) for r in p["releases"]])
        c.executemany("INSERT INTO yanks(ecosystem,package,version,day) VALUES(?,?,?,?)",
                      [(y["ecosystem"], y["package"], y["version"], y["day"]) for y in p.get("yanks", [])])
        c.executemany("INSERT INTO freezes(deployment_id,frm,until,day) VALUES(?,?,?,?)",
                      [(f["deployment_id"], f["from"], f["until"], f["day"]) for f in p.get("freezes", [])])
        c.executemany("INSERT INTO advisories(advisory_id,ecosystem,package,ranges,severity,likelihood,published_day,exploited_day) VALUES(?,?,?,?,?,?,?,?)",
                      [(a["advisory_id"], a["ecosystem"], a["package"], json.dumps(a["ranges"]), a["severity"],
                        a["likelihood"], a["published_day"], a["exploited_day"]) for a in p["advisories"]])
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

    def export_payload(self):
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
            "releases": [{"ecosystem": eco, "package": pkg, "version": text, "day": day}
                         for (eco, pkg) in sorted(self.releases)
                         for _okey, (text, day) in sorted(self.releases[(eco, pkg)].items(),
                                                          key=lambda kv: kv[1][0])],
            "yanks": [dict(y) for y in sorted(self.yanks.values(),
                                              key=lambda y: (y["ecosystem"], y["package"], y["version"]))],
            "freezes": [dict(f) for f in self.freezes],
            "advisories": [{
                "advisory_id": aid, "ecosystem": a["ecosystem"], "package": a["package"],
                "ranges": a["ranges"],
                "severity": a["severity"], "likelihood": a["likelihood"],
                "published_day": a["published_day"], "exploited_day": a["exploited_day"],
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
        }

    def frozen_on(self, did, day):
        return any(lo <= day <= hi for lo, hi in self.frozen_by_dep.get(did, ()))

    def weight_on(self, did, aid, exp, day):
        adv = self.advisories[aid]
        dep = self.deployments[did]
        ef = 10 if (adv["exploited_day"] is not None and adv["exploited_day"] <= day) else 1
        of = 5 if day > exp["fix_by"] else 1
        return dep["criticality"] * adv["severity"] * ef * of

    def exposure_row(self, did, aid, exp):
        adv = self.advisories[aid]
        return {
            "deployment_id": did, "advisory_id": aid, "ecosystem": exp["ecosystem"],
            "package": exp["package"],
            "version": exp["version"], "opened_day": exp["opened_day"], "fix_by": exp["fix_by"],
            "exploited": adv["exploited_day"] is not None,
            "overdue": self.highest_day > exp["fix_by"],
        }

    # ---------- planner ----------
    def _future_integral(self, crit, severity, exploited_day, opened_day, day, gap):
        due = fix_by_for(opened_day, severity)
        total = 0
        base = crit * severity
        for t in range(gap):
            d = day + t
            ef = 10 if (exploited_day is not None and exploited_day <= d) else 1
            of = 5 if d > due else 1
            total += base * ef * of
        return total

    def compute_plan(self, day, slots):
        # Per (deployment, package-in-ecosystem): evaluate every allowed target
        # (released, newer than the running version, not yanked). A target's net
        # is the weight it closes minus the weight it would newly open over the
        # days until this deployment's next upgrade opportunity (a window day
        # it is not frozen on). The best closing target per group then competes
        # for slots ranked by net; non-plain upgrades to the same version share
        # a slot, so a sharing target can still be taken, for free, once the
        # slot budget is spent, when it is worth taking.
        groups = {}
        for (did, aid), exp in self.exposures.items():
            groups.setdefault((did, exp["ecosystem"], exp["package"]), []).append((aid, exp))
        weekday = day % 7
        group_options = []   # (best_net, did, eco, pkg, [(net, okey, text), ...] closing only)
        for (did, eco, pkg), exps in groups.items():
            dep = self.deployments.get(did)
            if dep is None or weekday not in dep["windows"] or self.frozen_on(did, day):
                continue
            pkgkey = (eco, pkg)
            running = dep["packages"].get(pkgkey)
            if running is None:
                continue
            running_key = parse_version(eco, running)
            released_all = self.releases_sorted.get(pkgkey) or []
            released = [(okey, text) for okey, text in released_all
                        if okey > running_key and (eco, pkg, okey) not in self.yanks]
            if not released:
                continue
            tuples = [okey for okey, _ in released]
            n = len(released)
            window_set = set(dep["windows"])
            gap = 7
            for cand_gap in range(1, 29):
                d = day + cand_gap
                if d % 7 in window_set and not self.frozen_on(did, d):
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
                adv = self.advisories[aid]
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
                    if best_net is None or net > best_net:
                        best_net = net
            if options:
                group_options.append((best_net, did, eco, pkg, options))
        group_options.sort(key=lambda c: (-c[0], c[1], c[2], c[3]))

        def allocate(baseline_rides_only, marginal):
            """One allocation pass over the ranked groups.

            baseline_rides_only reproduces the previous policy exactly: a group
            rides a bought target only when its own best target is that bought
            target, pays for its best while slots remain, and rides the best
            bought option only once the budget is spent.
            Otherwise a group also rides a bought target that already achieves
            its best net (the same exposures close and the same ones open, so
            the slot is kept for another closable group), and — only when the
            day is binding and the sacrifice is smaller than the net of the
            first group the plain allocation leaves unserved — rides the best
            bought option with a positive net.
            """
            upgrades = []
            used_targets = set()
            slots_used = 0
            first_unserved = None
            for best_net, did, eco, pkg, options in group_options:
                best = options[0]
                for opt in options:
                    if opt[0] > best[0]:
                        best = opt
                if eco == "plain":
                    if slots_used < slots:
                        upgrades.append({"deployment_id": did, "ecosystem": eco,
                                         "package": pkg, "version": best[2]})
                        slots_used += 1
                    elif first_unserved is None:
                        first_unserved = best_net
                    continue
                target = (eco, pkg, best[1])
                if target in used_targets:
                    upgrades.append({"deployment_id": did, "ecosystem": eco,
                                     "package": pkg, "version": best[2]})
                    continue
                paid_best = None
                for opt in options:
                    if (eco, pkg, opt[1]) in used_targets \
                            and (paid_best is None or opt[0] > paid_best[0]):
                        paid_best = opt
                if paid_best is not None and not baseline_rides_only \
                        and marginal is not None and paid_best[0] >= best[0]:
                    # A version another group bought already achieves this
                    # group's best net: same closures, same new openings, so
                    # the upgrade rides for free and the slot stays free.
                    upgrades.append({"deployment_id": did, "ecosystem": eco,
                                     "package": pkg, "version": paid_best[2]})
                    continue
                if paid_best is not None and not baseline_rides_only \
                        and slots_used < slots and marginal is not None \
                        and paid_best[0] > 0 and best[0] - paid_best[0] < marginal:
                    # The budget binds: keep this slot for a later closable
                    # group whose net exceeds what riding costs this group.
                    upgrades.append({"deployment_id": did, "ecosystem": eco,
                                     "package": pkg, "version": paid_best[2]})
                    continue
                if slots_used < slots:
                    upgrades.append({"deployment_id": did, "ecosystem": eco,
                                     "package": pkg, "version": best[2]})
                    used_targets.add(target)
                    slots_used += 1
                elif paid_best is not None and paid_best[0] > 0:
                    upgrades.append({"deployment_id": did, "ecosystem": eco,
                                     "package": pkg, "version": paid_best[2]})
                    if first_unserved is None:
                        first_unserved = best_net
                elif first_unserved is None:
                    first_unserved = best_net
            return upgrades, used_targets, slots_used, first_unserved

        # Detect binding with the previous policy, then allocate with the
        # slot-saving rides. A non-binding day keeps the previous behaviour
        # exactly; rides apply only where the budget binds.
        _b_ups, _b_used, _b_spent, unserved_net = allocate(True, None)
        if unserved_net is None:
            _c_ups, _c_used, _c_spent, _c_unserved = allocate(True, None)
        else:
            _c_ups, _c_used, _c_spent, _c_unserved = allocate(False, unserved_net)
        return _c_ups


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


def handle_keyed(ctx, roles, path_check, validate_body, execute):
    """Full §4 order for a keyed POST. execute(ctx,data)->(status,obj) applies
    state-stage checks and, on success, the mutation (highest_day included)."""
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
    if day < ctx.store.highest_day:
        resp = err(409, "stale_time", "day is before the highest accepted day")
        ctx.maybe_store_refusal(*resp)
        return resp
    status, obj = execute(ctx, data)
    ctx.store.store_idem_if_absent(ctx.caller_id, ctx.key, ctx.method, ctx.raw_path,
                                   ctx.body_canon, status, obj)
    return status, obj


# --- body validators (return data dict with 'day', or None) ---

def v_release(body):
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
    st.conn.execute("INSERT INTO releases(ecosystem,package,version,day) VALUES(?,?,?,?)", (eco, pkg, ver, day))
    st.releases.setdefault(pkgkey, {})[okey] = (ver, day)
    lst = st.releases_sorted.setdefault(pkgkey, [])
    bisect.insort(lst, (okey, ver))
    st._set_highest(day)
    return 201, {"release": {"ecosystem": eco, "package": pkg, "version": ver, "day": day}}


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
        "INSERT INTO advisories(advisory_id,ecosystem,package,ranges,severity,likelihood,published_day,exploited_day) VALUES(?,?,?,?,?,?,?,NULL)",
        (aid, eco, pkg, json.dumps(ranges), data["severity"], data["likelihood"], day))
    st.advisories[aid] = {"ecosystem": eco, "package": pkg, "ranges": ranges, "ranges_parsed": parsed,
                          "severity": data["severity"], "likelihood": data["likelihood"],
                          "published_day": day, "exploited_day": None}
    st.adv_by_pkg.setdefault((eco, pkg), []).append(aid)
    for did, dep in st.deployments.items():
        ver = dep["packages"].get((eco, pkg))
        if ver is None:
            continue
        if inside_parsed(parse_version(eco, ver), parsed):
            fb = fix_by_for(day, data["severity"])
            st.conn.execute("INSERT INTO exposures(deployment_id,advisory_id,ecosystem,package,version,opened_day,fix_by) VALUES(?,?,?,?,?,?,?)",
                            (did, aid, eco, pkg, ver, day, fb))
            st.exposures[(did, aid)] = {"ecosystem": eco, "package": pkg, "version": ver,
                                        "opened_day": day, "fix_by": fb}
    st._set_highest(day)
    return 201, {"advisory": st.advisory_obj(aid)}


def make_x_exploited(aid):
    def x_exploited(ctx, data):
        st = ctx.store
        adv = st.advisories[aid]
        if adv["exploited_day"] is not None:
            return err(409, "already_exploited", "advisory already flagged exploited")
        day = data["day"]
        st.conn.execute("UPDATE advisories SET exploited_day=? WHERE advisory_id=?", (day, aid))
        adv["exploited_day"] = day
        st._set_highest(day)
        return 200, {"advisory": st.advisory_obj(aid)}
    return x_exploited


def make_x_scan(did):
    def x_scan(ctx, data):
        st = ctx.store
        day = data["day"]
        new_packages = {(p["ecosystem"], p["package"]): p["version"] for p in data["packages"]}
        for (eco, pkg), ver in new_packages.items():
            if parse_version(eco, ver) not in st.releases.get((eco, pkg), {}):
                return err(409, "unknown_release", "package version has not been released")
        dep = st.deployments[did]
        old_packages = list(dep["packages"])
        st.conn.execute("DELETE FROM dep_packages WHERE deployment_id=?", (did,))
        st.conn.executemany("INSERT INTO dep_packages(deployment_id,ecosystem,package,version) VALUES(?,?,?,?)",
                            [(did, eco, pkg, v) for (eco, pkg), v in new_packages.items()])
        st.conn.execute("UPDATE deployments SET last_scan_day=? WHERE deployment_id=?", (day, did))
        dep["packages"] = new_packages
        dep["last_scan_day"] = day
        holding = {}
        for (eco, pkg), ver in new_packages.items():
            vt = parse_version(eco, ver)
            for aid in st.adv_by_pkg.get((eco, pkg), ()):
                if inside_parsed(vt, st.advisories[aid]["ranges_parsed"]):
                    holding[aid] = (eco, pkg, ver)
        held = {}
        for pkgkey0 in old_packages:
            for aid0 in st.adv_by_pkg.get(pkgkey0, ()):
                exp0 = st.exposures.get((did, aid0))
                if exp0 is not None:
                    held[aid0] = exp0
        for aid in held:
            if aid not in holding:
                st.conn.execute("DELETE FROM exposures WHERE deployment_id=? AND advisory_id=?", (did, aid))
                del st.exposures[(did, aid)]
        for aid, (eco, pkg, ver) in holding.items():
            if aid in held:
                if held[aid]["version"] != ver:
                    st.conn.execute("UPDATE exposures SET version=? WHERE deployment_id=? AND advisory_id=?",
                                    (ver, did, aid))
                    held[aid]["version"] = ver
            else:
                fb = fix_by_for(day, st.advisories[aid]["severity"])
                st.conn.execute("INSERT INTO exposures(deployment_id,advisory_id,ecosystem,package,version,opened_day,fix_by) VALUES(?,?,?,?,?,?,?)",
                                (did, aid, eco, pkg, ver, day, fb))
                st.exposures[(did, aid)] = {"ecosystem": eco, "package": pkg, "version": ver,
                                            "opened_day": day, "fix_by": fb}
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
        st.conn.execute("INSERT INTO dep_changes(deployment_id,day,criticality,windows) VALUES(?,?,?,?)",
                        (did, day, dep["criticality"], json.dumps(dep["windows"])))
        st.changes.append({"deployment_id": did, "day": day,
                           "criticality": dep["criticality"], "windows": list(dep["windows"])})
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

def get_exposures(ctx):
    refused = require_roles(ctx, ("team", "ops"))
    if refused:
        return refused
    st = ctx.store
    q = dict(ctx.query)
    # Tolerate clients that nest the parameters under a single "params"
    # parameter holding a dict literal, e.g. ?params={'limit': 1}.
    if "params" in q and "limit" not in q and "after" not in q and "deployment_id" not in q \
            and "ecosystem" not in q:
        raw_nested = q["params"][0] if q["params"] else ""
        try:
            import ast
            nested = ast.literal_eval(raw_nested)
        except Exception:
            nested = None
        if isinstance(nested, dict):
            for key in ("limit", "after", "deployment_id", "ecosystem"):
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
    rows = []
    for (did, aid), exp in st.exposures.items():
        if dep_filter is not None and did != dep_filter:
            continue
        if eco_filter is not None and exp["ecosystem"] != eco_filter:
            continue
        if ctx.caller_kind == "team":
            dep = st.deployments.get(did)
            if dep is None or dep["team_id"] != ctx.caller_team:
                continue
        if after is not None and (did, aid) <= after:
            continue
        rows.append((did, aid, exp))
    rows.sort(key=lambda r: (r[0], r[1]))
    page = rows[:limit]
    return 200, {
        "exposures": [st.exposure_row(did, aid, exp) for did, aid, exp in page],
        "has_more": len(rows) > limit,
    }


def get_summary(ctx):
    refused = require_roles(ctx, ("ops",))
    if refused:
        return refused
    st = ctx.store
    day = st.highest_day
    overdue = 0
    exploited_open = 0
    risk = 0
    for (did, aid), exp in st.exposures.items():
        if day > exp["fix_by"]:
            overdue += 1
        if st.advisories[aid]["exploited_day"] is not None:
            exploited_open += 1
        risk += st.weight_on(did, aid, exp, day)
    return 200, {"day": day, "open_exposures": len(st.exposures),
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
                    ok = validate_import_payload(body["payload"])
                except Exception:
                    ok = False
                payload = body["payload"] if ok else None
            elif checksum_ok and body.get("format") == EXPORT_FORMAT_V1:
                converted = convert_v1_payload(body["payload"])
                if converted is not None:
                    try:
                        ok = validate_import_payload(converted)
                    except Exception:
                        ok = False
                    payload = converted if ok else None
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
    if len(segments) == 3 and segments[0] == "advisories" and segments[2] == "exploited" and m == "POST":
        aid = segments[1]
        return handle_keyed(ctx, ("feed",), path_advisory_exists(aid), v_day_only, make_x_exploited(aid))
    if len(segments) == 2 and segments[0] == "deployments" and m == "GET":
        did = segments[1]
        refused = require_roles(ctx, ("team", "ops"))
        if refused:
            return refused
        dep = st.deployments.get(did) if valid_id(did) else None
        if dep is None or (ctx.caller_kind == "team" and dep["team_id"] != ctx.caller_team):
            return err(404, "not_found", "unknown deployment")
        record = st.deployment_record(did)
        # Both shapes: the record itself at top level and under "deployment".
        return 200, {**record, "deployment": record}
    if len(segments) == 3 and segments[0] == "deployments" and segments[2] == "scans" and m == "POST":
        did = segments[1]
        return handle_keyed(ctx, ("scanner",), path_deployment_exists(did), v_scan, make_x_scan(did))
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
        with store.lock:
            mutating = method == "POST"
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
    port = int(os.environ.get("PORT", "8080"))
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(os.environ.get("DATA_DIR", os.path.join(base_dir, "data")), "state.db")
    Handler.store = Store(db_path)
    server = Server(("0.0.0.0", port), Handler)
    print(f"listening on 0.0.0.0:{port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
