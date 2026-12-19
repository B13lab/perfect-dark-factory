#!/usr/bin/env python3
"""Stage 1 quarter-loss scorer and comparison tool (spec §11 and §14).

Built from the stated measure, independently of the implementation and of the supplied
grader's held quarters. It generates quarters at the full stated volume, plays every named
event kind (including mid-period events) against a running service, computes the quarter
loss both for the service's plans and for the §14 starting policy on the *same* quarter,
and reports paired comparison statistics.

Commands:
    python notes/checks/stage1_loss.py --self-test
    python notes/checks/stage1_loss.py --gen --seed 7 --kind mixed --size full --out q.json
    python notes/checks/stage1_loss.py --play --base-url http://127.0.0.1:8080 --quarter q.json --out p.json
    python notes/checks/stage1_loss.py --compare --plays p1.json p2.json --out c.json
    python notes/checks/stage1_loss.py --run-set --base-url http://127.0.0.1:8080 \
        --split validation --size full --n 6 --out r.json

Splits: `tune` (development), `validation` (separate from tuning inputs), `heldout`
(run once after the code is frozen; reported as an aggregate only, never per candidate).
Seeds are derived from the split name and index, so every compared revision sees exactly
the same inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\Z")
PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))
EXPLOITED_FACTOR = 10
OVERDUE_FACTOR = 5
LIMITS = {"teams": 20, "deployments": 300, "packages": 100, "releases": 3000,
          "advisories": 600, "packages_per_deployment": 30, "days": 180, "slots": 1000}
RESET_TIMEOUT = 10.0
REQUEST_TIMEOUT = 1.0
KINDS = ("mixed", "publication-open", "scan-open", "close-reopen", "severity-bands",
         "exploited-mid", "windows-change", "token-rotation", "null-ranges",
         "max-volume", "zero-slots", "max-slots")


# --- the measure (§3, §9, §11) ---------------------------------------------------------

def version(text: str) -> tuple[int, int, int]:
    found = VERSION_RE.fullmatch(text) if isinstance(text, str) else None
    if not found:
        raise ValueError(f"not a version: {text!r}")
    return tuple(int(p) for p in found.groups())


def inside(v: str, ranges: list[dict]) -> bool:
    at = version(v)
    for r in ranges:
        lo, hi = r.get("introduced"), r.get("fixed")
        if (lo is None or at >= version(lo)) and (hi is None or at < version(hi)):
            return True
    return False


def fix_by(opened_day: int, severity: int) -> int:
    return opened_day + next(days for floor, days in BANDS if severity >= floor)


def weight(criticality: int, severity: int, exploited_day: int | None,
           day: int, due: int) -> int:
    return (criticality * severity
            * (EXPLOITED_FACTOR if exploited_day is not None and exploited_day <= day else 1)
            * (OVERDUE_FACTOR if day > due else 1))


def quarter_score(loss: int, start_loss: int) -> float:
    if not start_loss:
        return 0.0
    return round(100 * min(1.0, max(0.0, (start_loss - loss) / start_loss)), 1)


# --- quarter generator -----------------------------------------------------------------

def stream(seed, name):
    return random.Random(hashlib.sha256(f"{seed}:{name}".encode()).digest())


def sizes(size: str) -> dict:
    if size == "full":
        return dict(LIMITS)
    if size == "sample":
        return {"teams": 2, "deployments": 3, "packages": 4, "releases": 40,
                "advisories": 6, "packages_per_deployment": 4, "days": 14, "slots": 3}
    if size == "medium":
        return {"teams": 8, "deployments": 60, "packages": 30, "releases": 600,
                "advisories": 120, "packages_per_deployment": 15, "days": 60, "slots": 36}
    raise ValueError(f"unknown size {size!r}")


def split_seed(split: str, index: int) -> int:
    """Independent, stable seed per split and case index; never derived from a revision."""
    digest = hashlib.sha256(f"stage1:{split}:{index}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _windows(rng) -> list[int]:
    n = rng.randint(1, 3)
    return sorted(rng.sample(range(7), n))


def _severity(rng, kind: str, i: int) -> int:
    if kind == "severity-bands":
        floor = (90, 70, 40, 0)[i % 4]
        high = {90: 100, 70: 89, 40: 69, 0: 39}[floor]
        return rng.randint(floor, high)
    lo, hi = rng.choices(((90, 100), (70, 89), (40, 69), (5, 39)),
                         weights=(15, 35, 35, 15))[0]
    return rng.randint(lo, hi)


def make_quarter(seed: int, *, size: str = "full", kind: str = "mixed") -> dict:
    """A deterministic quarter. `kind` selects which named case family it emphasises."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    s = sizes(size)
    days, n_dep, n_pkg, n_adv = (s[k] for k in ("days", "deployments", "packages", "advisories"))
    rf, rt, rr, ra, rd, rc = (stream(seed, n) for n in
                              ("fleet", "tokens", "releases", "advisories", "deploys", "changes"))
    teams = [f"t{i:02}" for i in range(s["teams"])]
    tokens = {who: f"{rt.getrandbits(128):032x}" for who in
              ("feed", "scanner", "ops", *(f"team:{t}" for t in teams))}
    reset = {
        "teams": [{"team_id": t, "token": tokens[f"team:{t}"]} for t in teams],
        "deployments": [{"deployment_id": f"d{i:03}", "team_id": rf.choice(teams),
                         "criticality": rf.randint(1, 5), "windows": _windows(rf)}
                        for i in range(n_dep)],
        "feed_token": tokens["feed"], "scanner_token": tokens["scanner"],
        "ops_token": tokens["ops"],
    }
    packages = [f"p{i:03}" for i in range(n_pkg)]
    # Releases: at most the stated 3,000, with most at day 0 and the rest mid-period.
    history: dict[str, list[str]] = {}
    for name in packages:
        history[name] = [f"1.0.{k}" for k in range(min(8, s["releases"] // max(1, n_pkg)))]
    per_pkg = s["releases"] // n_pkg
    release_rows = [[] for _ in range(days)]
    release_day: dict[tuple[str, str], int] = {}
    for name in packages:
        for k in range(len(history[name])):
            release_rows[0].append({"package": name, "version": history[name][k], "day": 0})
        for k in range(len(history[name]), per_pkg):
            v = f"1.{k // 10}.{k % 10}"
            history[name].append(v)
            d = 0 if kind in ("publication-open", "scan-open") else rr.randrange(1, days)
            release_rows[d].append({"package": name, "version": v, "day": d})
    for rows in release_rows:
        for row in rows:
            release_day[(row["package"], row["version"])] = row["day"]

    def available(name: str, day: int) -> list[str]:
        """Versions of `name` released by `day`; a scan may only report these."""
        return [v for v in history[name] if release_day.get((name, v), days + 1) <= day]

    day0 = {name: available(name, 0) for name in packages}

    # Advisories: ranges with both bounds, null lower/upper, and mid-period publication.
    adv_rows = [[] for _ in range(days)]
    exploit_rows = [[] for _ in range(days)]
    for i in range(n_adv):
        name = ra.choice(packages)
        hist = history[name]
        if len(hist) < 2:
            continue
        lo_idx = ra.randrange(len(hist) - 1)
        hi_idx = ra.randrange(lo_idx + 1, len(hist))
        null_lo = kind == "null-ranges" and ra.random() < 0.5
        null_hi = kind == "null-ranges" and ra.random() < 0.5
        ranges = [{"introduced": None if null_lo else hist[lo_idx],
                   "fixed": None if null_hi else hist[hi_idx]}]
        pub = (i * days // max(1, n_adv) + ra.randrange(3)) % days if kind == "publication-open" \
            else ra.randrange(days)
        likelihood = ra.choice((0, 50, 120, 300, 700, 900, 1000))
        adv = {"advisory_id": f"ADV-{i:04}", "package": name, "ranges": ranges,
               "severity": _severity(ra, kind, i), "likelihood": likelihood, "day": pub}
        adv_rows[pub].append(adv)
        if likelihood and pub + 1 < days:
            flag = min(days - 1, pub + 1 + ra.randrange(0, 21))
            if ra.random() < likelihood / 1000:
                exploit_rows[flag].append(adv["advisory_id"])

    # What each deployment runs on day 0: only versions released by day 0.
    max_pkg = s["packages_per_deployment"]
    n_initial = max_pkg if kind == "max-volume" else min(max_pkg, 6 + rd.randrange(10))
    initial: dict[str, dict[str, str]] = {}
    for dep in reset["deployments"]:
        chosen = rd.sample(packages, min(n_initial, n_pkg))
        initial[dep["deployment_id"]] = {
            p: day0[p][max(0, len(day0[p]) - 1 - rd.randrange(4))] for p in chosen}

    rows = []
    for d in range(days):
        deploy_rows = []
        change_rows = []
        token_rows = []
        if d and kind not in ("publication-open", "scan-open"):
            for dep in reset["deployments"]:
                dep_id = dep["deployment_id"]
                roll = rd.random()
                if roll < rc_share(kind) and rc.random() < 0.5:
                    change = {"deployment_id": dep_id}
                    if rc.random() < 0.7:
                        change["criticality"] = rc.randint(1, 5)
                    # §8: a change carries at least one of criticality and windows.
                    if rc.random() >= 0.4 or "criticality" not in change:
                        change["windows"] = _windows(rc)
                    change_rows.append(change)
                elif roll < 0.04:
                    running = initial[dep_id]
                    name = rd.choice(sorted(running))
                    newer = [v for v in available(name, d)
                             if version(v) > version(running[name])]
                    if newer and rd.random() < 0.8:
                        deploy_rows.append({"deployment_id": dep_id,
                                            "packages": {name: newer[-1]}})
                    elif len(running) > 1:
                        gone = rd.choice(sorted(running))
                        deploy_rows.append({"deployment_id": dep_id, "packages": {gone: None}})
                elif roll < 0.045 and len(initial[dep_id]) < max_pkg:
                    name = rd.choice([p for p in packages if p not in initial[dep_id]]) \
                        if len(initial[dep_id]) < n_pkg else None
                    avail = available(name, d) if name else []
                    if avail:
                        deploy_rows.append({"deployment_id": dep_id,
                                            "packages": {name: avail[-1]}})
            if kind in ("token-rotation", "mixed") and rt.random() < 0.08:
                who = rt.choice(["feed", "scanner", *teams])
                body = ({"role": who} if who in ("feed", "scanner") else {"team_id": who})
                body["token"] = f"{rt.getrandbits(128):032x}"
                token_rows.append(body)
        slots = s["slots"] if d % 7 < 5 else max(1, s["slots"] // 3)
        if kind == "zero-slots" and d % 7 in (5, 6):
            slots = 0
        elif kind == "max-slots":
            slots = LIMITS["slots"]
        rows.append({"day": d, "releases": release_rows[d], "advisories": adv_rows[d],
                     "exploited": exploit_rows[d], "changes": change_rows,
                     "tokens": token_rows, "deploys": deploy_rows, "slots": slots})
    return {"id": f"{kind}-{seed}", "kind": kind, "size": size, "seed": seed,
            "reset": reset, "initial": initial, "days": rows}


def rc_share(kind: str) -> float:
    return 0.1 if kind == "windows-change" else 0.005


# --- oracle ---------------------------------------------------------------------------

class Oracle:
    """The rules as arithmetic: what the service has been told and the quarter's loss."""

    def __init__(self, quarter: dict):
        self.quarter = quarter
        reset = quarter["reset"]
        self.deployments = {d["deployment_id"]: dict(d) for d in reset["deployments"]}
        self.settings = {d: [(0, row["criticality"], list(row["windows"]))]
                         for d, row in self.deployments.items()}
        self.truth = {d: dict(p) for d, p in quarter["initial"].items()}
        self.reported: dict[str, dict | None] = dict.fromkeys(self.deployments)
        self.scanned: dict[str, int | None] = dict.fromkeys(self.deployments)
        self.releases: dict[str, set[str]] = {}
        self.advisories: dict[str, dict] = {}
        self.by_package: dict[str, list[str]] = {}
        self.open: dict[str, dict[str, dict]] = {d: {} for d in self.deployments}
        self.began: dict[tuple[str, str], int] = {}
        self.accepted = 0
        self.loss = 0
        self.day = 0

    def criticality(self, dep: str, day: int) -> int:
        return [c for d, c, _ in self.settings[dep] if d <= day][-1]

    def windowed(self, dep: str, day: int) -> bool:
        windows = [w for d, _, w in self.settings[dep] if d <= day][-1]
        return day % 7 in windows

    def holding(self, packages: dict | None) -> dict:
        found = {}
        for pkg, v in (packages or {}).items():
            for aid in self.by_package.get(pkg, ()):
                if inside(v, self.advisories[aid]["ranges"]):
                    found[aid] = (pkg, v)
        return found

    def told(self, dep: str) -> None:
        holding = self.holding(self.reported[dep])
        held = self.open[dep]
        for aid in [a for a in held if a not in holding]:
            del held[aid]
        for aid, (pkg, v) in holding.items():
            if aid in held:
                held[aid]["version"] = v
            else:
                held[aid] = {"package": pkg, "version": v, "opened_day": self.day}

    def pairs(self):
        return [(d, a, e) for d, held in self.open.items() for a, e in held.items()]

    def shown(self) -> list[dict]:
        rows = []
        for d, a, e in sorted(self.pairs()):
            adv = self.advisories[a]
            due = fix_by(e["opened_day"], adv["severity"])
            rows.append({"deployment_id": d, "advisory_id": a, "package": e["package"],
                         "version": e["version"], "opened_day": e["opened_day"],
                         "fix_by": due, "exploited": adv["exploited_day"] is not None,
                         "overdue": self.accepted > due})
        return rows

    def risk(self, day: int, pairs) -> int:
        return sum(weight(self.criticality(d, day), self.advisories[a]["severity"],
                          self.advisories[a]["exploited_day"], day, due)
                   for d, a, due in pairs)

    def summary(self) -> dict:
        rows = self.shown()
        return {"day": self.accepted, "open_exposures": len(rows),
                "overdue": sum(r["overdue"] for r in rows),
                "exploited_open": sum(r["exploited"] for r in rows),
                "risk": self.risk(self.accepted,
                                  [(r["deployment_id"], r["advisory_id"], r["fix_by"])
                                   for r in rows])}

    def add_release(self, row: dict) -> None:
        self.releases.setdefault(row["package"], set()).add(row["version"])

    def add_advisory(self, row: dict) -> None:
        aid = row["advisory_id"]
        self.advisories[aid] = {**row, "exploited_day": None}
        self.by_package.setdefault(row["package"], []).append(aid)
        for dep, packages in self.reported.items():
            if packages and row["package"] in packages:
                self.told(dep)

    def exploit(self, aid: str, day: int) -> None:
        self.advisories[aid]["exploited_day"] = day

    def change(self, dep: str, body: dict, day: int) -> None:
        row = self.deployments[dep]
        row.update({k: v for k, v in body.items() if k != "day" and k != "deployment_id"})
        self.settings[dep].append((day, row["criticality"], list(row["windows"])))

    def rotate(self, body: dict) -> None:
        pass  # tokens affect requests, not the arithmetic of the oracle

    def deploys(self, rows: list) -> None:
        for row in rows:
            running = self.truth[row["deployment_id"]]
            for pkg, v in row["packages"].items():
                if v is None:
                    running.pop(pkg, None)
                else:
                    running[pkg] = v

    def scan(self, dep: str, day: int) -> None:
        self.reported[dep] = dict(self.truth[dep])
        self.scanned[dep] = day
        self.told(dep)

    def report_changes(self, day: int) -> list[str]:
        changed = [d for d in sorted(self.deployments)
                   if self.truth[d] != self.reported[d]]
        for dep in changed:
            self.scan(dep, day)
        return changed

    def closers(self, aid: str, exposure: dict) -> list[str]:
        adv = self.advisories[aid]
        pkg = exposure["package"]
        return [v for v in self.releases.get(pkg, ())
                if version(v) > version(exposure["version"]) and not inside(v, adv["ranges"])]

    def starting_policy(self, slots: int) -> list[dict]:
        ranked = []
        for d, a, e in self.pairs():
            if not self.windowed(d, self.day) or not self.closers(a, e):
                continue
            due = fix_by(e["opened_day"], self.advisories[a]["severity"])
            w = weight(self.criticality(d, self.day), self.advisories[a]["severity"],
                       self.advisories[a]["exploited_day"], self.day, due)
            ranked.append((-w, d, a, e))
        ranked.sort(key=lambda row: (row[0], row[1], row[2]))
        plan, done = [], set()
        for _, d, a, e in ranked:
            if len(plan) >= slots:
                break
            if (d, e["package"]) in done:
                continue
            targets = sorted(self.closers(a, e), key=version)
            if not targets:
                continue
            plan.append({"deployment_id": d, "package": e["package"], "version": targets[0]})
            done.add((d, e["package"]))
        return plan

    def validate(self, upgrades, slots: int, day: int) -> str | None:
        if not isinstance(upgrades, list):
            return "upgrades is not a list"
        if len(upgrades) > slots:
            return f"{len(upgrades)} upgrades exceed slots {slots}"
        done = set()
        for u in upgrades:
            keys = {"deployment_id", "package", "version"}
            if not isinstance(u, dict) or not keys <= set(u) or \
                    not all(isinstance(u[k], str) for k in keys):
                return f"not an upgrade: {u!r}"
            d, pkg, v = u["deployment_id"], u["package"], u["version"]
            if d not in self.deployments:
                return f"no deployment {d}"
            if not self.windowed(d, day):
                return f"{d} outside windows on day {day}"
            running = (self.reported[d] or {}).get(pkg)
            if running is None:
                return f"{d} does not run {pkg}"
            if v not in self.releases.get(pkg, ()) or version(v) <= version(running):
                return f"{pkg} {v} is not a released version newer than {running}"
            if (d, pkg) in done:
                return f"{d} {pkg} upgraded twice"
            done.add((d, pkg))
        if len(upgrades) < slots:
            for d, a, e in self.pairs():
                if (d, e["package"]) in done or not self.windowed(d, day):
                    continue
                if self.closers(a, e):
                    return f"slots left unused while {d}/{a} could close"
        return None

    def carry(self, upgrades: list) -> None:
        for u in upgrades:
            self.truth[u["deployment_id"]][u["package"]] = u["version"]

    def finish_day(self, day: int) -> None:
        held = [(d, a) for d in self.truth for a in self.holding(self.truth[d])]
        held_set = set(held)
        # §9: an exposure that closes and later holds again is a *new* exposure,
        # with a fresh opened_day and therefore a fresh fix_by (§1 rule 5). Drop
        # the opening day of any pair that no longer holds, so a re-hold restarts
        # the clock instead of keeping the first hold's (earlier) fix_by. Without
        # this, a re-opened exposure crosses overdue (§11 5x) too early.
        for pair in [p for p in self.began if p not in held_set]:
            del self.began[pair]
        for pair in held:
            self.began.setdefault(pair, day)
        self.loss += self.risk(day, [(d, a, fix_by(self.began[(d, a)],
                                                  self.advisories[a]["severity"]))
                                     for d, a in held])
        self.accepted = max(self.accepted, day)


# --- service client --------------------------------------------------------------------

class Svc:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")
        self.tokens: dict[str, str] = {}
        self.slowest = 0.0
        self.calls = 0

    def call(self, method: str, path: str, *, who: str | None = None, body=None,
             params: dict | None = None, timeout: float = REQUEST_TIMEOUT) -> tuple[int, object, str]:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        hdrs = {}
        if who is not None and who in self.tokens:
            hdrs["Authorization"] = f"Bearer {self.tokens[who]}"
        if method == "POST":
            hdrs["Idempotency-Key"] = uuid.uuid4().hex
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode()
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw, status = resp.read(), resp.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(), exc.code
        elapsed = time.monotonic() - t0
        self.calls += 1
        self.slowest = max(self.slowest, elapsed)
        try:
            parsed = json.loads(raw) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = None
        return status, parsed, raw.decode("utf-8", "replace")[:200]

    def post(self, who: str, path: str, body: dict, *, timeout=REQUEST_TIMEOUT):
        return self.call("POST", path, who=who, body=body, timeout=timeout)

    def get(self, who: str, path: str, params=None):
        return self.call("GET", path, who=who, params=params)


class Broken(Exception):
    pass


def _expect(status, want, what, body):
    if status != want:
        raise Broken(f"{what}: expected {want}, got {status} {str(body)[:160]}")


def play(quarter: dict, base_url: str, *, audit: bool = True) -> dict:
    """Play a quarter against a service and compute its loss and the starting policy's loss."""
    svc = Svc(base_url)
    reset = quarter["reset"]
    status, _, body = svc.call("POST", "/_test/reset", body=reset, timeout=RESET_TIMEOUT)
    _expect(status, 204, "reset", body)
    svc.tokens = {"feed": reset["feed_token"], "scanner": reset["scanner_token"],
                  "ops": reset["ops_token"]}
    for t in reset["teams"]:
        svc.tokens[f"team:{t['team_id']}"] = t["token"]

    live = Oracle(quarter)
    baseline = Oracle(quarter)
    entry = {"id": quarter["id"], "kind": quarter["kind"], "size": quarter["size"],
             "calls": 0, "slowest_seconds": 0.0, "broken": None,
             "candidate_loss": None, "start_loss": None}
    try:
        for events in quarter["days"]:
            d = events["day"]
            live.day = baseline.day = d
            for row in events["releases"]:
                status, _, body = svc.post("feed", "/releases", row)
                _expect(status, 201, f"day {d} release", body)
                live.add_release(row)
                baseline.add_release(row)
            for row in events["advisories"]:
                status, _, body = svc.post("feed", "/advisories", row)
                _expect(status, 201, f"day {d} advisory", body)
                live.add_advisory(row)
                baseline.add_advisory(row)
            for aid in events["exploited"]:
                status, _, body = svc.post("feed", f"/advisories/{aid}/exploited", {"day": d})
                _expect(status, 200, f"day {d} exploit {aid}", body)
                live.exploit(aid, d)
                baseline.exploit(aid, d)
            for change in events["changes"]:
                dep = change["deployment_id"]
                body2 = {"day": d, **{k: v for k, v in change.items() if k != "deployment_id"}}
                status, _, body = svc.post("ops", f"/deployments/{dep}/changes", body2)
                _expect(status, 200, f"day {d} change {dep}", body)
                live.change(dep, body2, d)
                baseline.change(dep, body2, d)
            for tok in events["tokens"]:
                status, _, body = svc.post("ops", "/tokens", {**tok, "day": d})
                _expect(status, 200, f"day {d} token", body)
                who = "feed" if tok.get("role") == "feed" else \
                    "scanner" if tok.get("role") == "scanner" else f"team:{tok['team_id']}"
                svc.tokens[who] = tok["token"]
            live.deploys(events["deploys"])
            baseline.deploys(events["deploys"])
            changed = live.report_changes(d)
            baseline.report_changes(d)
            for dep in changed:
                running = live.truth[dep]
                packages = [{"package": p, "version": v} for p, v in sorted(running.items())]
                status, _, body = svc.post("scanner", f"/deployments/{dep}/scans",
                                           {"day": d, "packages": packages})
                _expect(status, 200, f"day {d} scan {dep}", body)
            status, body, _ = svc.post("ops", "/plans", {"day": d, "slots": events["slots"]})
            _expect(status, 201, f"day {d} plan", body)
            plan = body.get("plan") if isinstance(body, dict) else None
            upgrades = plan.get("upgrades") if isinstance(plan, dict) else None
            problem = live.validate(upgrades, events["slots"], d)
            if problem:
                raise Broken(f"day {d}: {problem}")
            live.carry(upgrades)
            baseline.carry(baseline.starting_policy(events["slots"]))
            live.finish_day(d)
            baseline.finish_day(d)
            if audit and d % 7 == 0:
                _audit(svc, live)
    except Broken as exc:
        entry["broken"] = str(exc)[:300]
    except Exception as exc:  # a timeout or a bad reply breaks the quarter
        entry["broken"] = f"{type(exc).__name__}: {exc}"[:300]
    entry.update(calls=svc.calls, slowest_seconds=round(svc.slowest, 3),
                 candidate_loss=None if entry["broken"] else live.loss,
                 start_loss=baseline.loss,
                 score=None if entry["broken"] else quarter_score(live.loss, baseline.loss))
    return entry


def _audit(svc: Svc, oracle: Oracle) -> None:
    status, body, _ = svc.get("ops", "/summary")
    _expect(status, 200, "summary", body)
    want = oracle.summary()
    for k, v in want.items():
        if body.get(k) != v:
            raise Broken(f"summary {k}: service {body.get(k)!r}, oracle {v!r}")
    # A full-volume quarter can hold more than one page of open exposures: follow `after`.
    rows, after = [], None
    while True:
        params = {"limit": 500}
        if after:
            params["after"] = after
        status, body, _ = svc.get("ops", "/exposures", params)
        _expect(status, 200, "exposures", body)
        if not isinstance(body, dict) or not isinstance(body.get("exposures"), list):
            raise Broken("exposures is not a page")
        page = body["exposures"]
        rows += [{k: row.get(k) for k in ("deployment_id", "advisory_id", "package", "version",
                                          "opened_day", "fix_by", "exploited", "overdue")}
                 for row in page]
        if not body.get("has_more"):
            break
        if not page:
            raise Broken("has_more with no rows")
        after = f"{page[-1]['deployment_id']}/{page[-1]['advisory_id']}"
    if rows != oracle.shown():
        raise Broken(f"exposures differ: service {rows[:2]}, oracle {oracle.shown()[:2]}")


# --- comparison ------------------------------------------------------------------------

def compare(entries: list[dict]) -> dict:
    valid = [e for e in entries if not e.get("broken")]
    broken = [e for e in entries if e.get("broken")]
    out = {"n": len(entries), "valid": len(valid), "broken": len(broken),
           "broken_cases": [{"id": e["id"], "reason": e["broken"]} for e in broken],
           "slowest_seconds": max((e.get("slowest_seconds") or 0) for e in entries) if entries else 0}
    if not valid:
        out["verdict"] = "NOT RUN"
        return out
    diffs = [e["start_loss"] - e["candidate_loss"] for e in valid]
    mean = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else float("inf")
    best = max(range(len(diffs)), key=diffs.__getitem__)
    without = [d for i, d in enumerate(diffs) if i != best]
    out.update(mean_difference=round(mean, 3), standard_error=round(se, 3),
               largest_single_loss=max(e["candidate_loss"] for e in valid),
               mean_without_best_case=round(statistics.fmean(without), 3) if without else None,
               best_case=valid[best]["id"],
               regressions=[{"id": e["id"], "kind": e["kind"],
                             "candidate_loss": e["candidate_loss"],
                             "start_loss": e["start_loss"]}
                            for e in valid if e["candidate_loss"] > e["start_loss"]])
    by_kind = {}
    for e in valid:
        by_kind.setdefault(e["kind"], []).append(e["start_loss"] - e["candidate_loss"])
    out["by_kind"] = {k: {"n": len(v), "mean_difference": round(statistics.fmean(v), 3)}
                      for k, v in sorted(by_kind.items())}
    out["better"] = bool(mean > 2 * se and (not without or statistics.fmean(without) > 0))
    out["verdict"] = "BETTER" if out["better"] else "NOT BETTER"
    return out


# --- commands --------------------------------------------------------------------------

def self_test() -> int:
    assert version("1.10.0") > version("1.9.0")
    assert version("0.0.0") < version("999999999.999999999.999999999")
    for bad in ("01.0.0", "1.0", "1.0.0.0", "-1.0.0", "1.0.0x"):
        try:
            version(bad)
            raise AssertionError(f"accepted bad version {bad}")
        except ValueError:
            pass
    assert inside("1.1.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert not inside("1.2.0", [{"introduced": "1.0.0", "fixed": "1.2.0"}])
    assert inside("0.1.0", [{"introduced": None, "fixed": "1.0.0"}])
    assert inside("9.0.0", [{"introduced": "2.0.0", "fixed": None}])
    assert [fix_by(0, s) for s in (95, 75, 45, 20)] == [7, 30, 90, 180]
    assert weight(3, 75, None, 5, 30) == 225
    assert weight(3, 75, 5, 5, 30) == 2250
    assert weight(3, 75, None, 31, 30) == 1125
    assert weight(3, 75, 5, 31, 30) == 11250
    # §9 close-reopen: a re-hold is a new exposure with a fresh opened_day/fix_by.
    # The oracle must drop began[pair] on the day the exposure closes.
    qclose = {
        "reset": {"teams": [{"team_id": "t", "token": "x"}],
                  "deployments": [{"deployment_id": "d", "team_id": "t",
                                   "criticality": 3, "windows": list(range(7))}],
                  "feed_token": "f", "scanner_token": "s", "ops_token": "o"},
        "initial": {"d": {"p": "1.0.0"}}, "days": [],
    }
    oc = Oracle(qclose)
    oc.add_release({"package": "p", "version": "1.0.0", "day": 0})
    oc.add_release({"package": "p", "version": "1.2.0", "day": 0})
    oc.add_advisory({"advisory_id": "A", "package": "p",
                     "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                     "severity": 75, "day": 0})
    oc.truth["d"]["p"] = "1.0.0"
    oc.finish_day(0)
    assert oc.began[("d", "A")] == 0
    oc.truth["d"]["p"] = "1.2.0"
    oc.finish_day(1)                       # exposure closes
    assert ("d", "A") not in oc.began
    oc.truth["d"]["p"] = "1.0.0"
    oc.finish_day(2)                       # re-holds: a new exposure
    assert oc.began[("d", "A")] == 2 and fix_by(2, 75) == 32
    assert weight(3, 75, None, 31, 32) == 225      # not overdue at day 31
    q = make_quarter(split_seed("tune", 1), size="medium", kind="mixed")
    kinds = {k for day in q["days"] for k in day if day[k]}
    assert {"releases", "advisories", "exploited", "deploys", "changes", "tokens"} <= kinds, kinds
    # A no-service simulation: the starting policy must finish a full-size case exactly.
    full = make_quarter(split_seed("tune", 2), size="full", kind="mixed")
    counts = {"deployments": len(full["reset"]["deployments"]),
              "teams": len(full["reset"]["teams"]),
              "packages": len({r["package"] for d in full["days"] for r in d["releases"]}),
              "releases": sum(len(d["releases"]) for d in full["days"]),
              "advisories": sum(len(d["advisories"]) for d in full["days"]),
              "days": len(full["days"])}
    assert counts["deployments"] == LIMITS["deployments"]
    assert counts["teams"] == LIMITS["teams"]
    assert counts["releases"] <= LIMITS["releases"]
    assert counts["advisories"] <= LIMITS["advisories"]
    assert counts["days"] == LIMITS["days"]
    assert max(len(p) for p in full["initial"].values()) <= LIMITS["packages_per_deployment"]
    o = Oracle(full)
    for events in full["days"]:
        o.day = events["day"]
        for r in events["releases"]:
            o.add_release(r)
        for a in events["advisories"]:
            o.add_advisory(a)
        for aid in events["exploited"]:
            o.exploit(aid, events["day"])
        for c in events["changes"]:
            assert "criticality" in c or "windows" in c, c
            o.change(c["deployment_id"], {"day": events["day"], **{
                k: v for k, v in c.items() if k != "deployment_id"}}, events["day"])
        o.deploys(events["deploys"])
        o.report_changes(events["day"])
        plan = o.starting_policy(events["slots"])
        assert o.validate(plan, events["slots"], events["day"]) is None
        o.carry(plan)
        o.finish_day(events["day"])
    assert o.loss > 0 and math.isfinite(o.loss)
    print(json.dumps({"self_test": "PASS", "full_size_counts": counts,
                      "starting_policy_loss": o.loss}, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_subparsers(dest="mode", required=True)
    ap.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    modes.add_parser("self-test")
    g = modes.add_parser("gen")
    g.add_argument("--seed", type=int, required=True)
    g.add_argument("--kind", default="mixed", choices=KINDS)
    g.add_argument("--size", default="full", choices=("sample", "medium", "full"))
    g.add_argument("--out", required=True)
    p = modes.add_parser("play")
    p.add_argument("--base-url", required=True)
    p.add_argument("--quarter", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--no-audit", action="store_true")
    c = modes.add_parser("compare")
    c.add_argument("--plays", nargs="+", required=True)
    c.add_argument("--out", required=True)
    r = modes.add_parser("run-set")
    r.add_argument("--base-url", required=True)
    r.add_argument("--split", choices=("tune", "validation", "heldout"), default="validation")
    r.add_argument("--size", default="full", choices=("sample", "medium", "full"))
    r.add_argument("--n", type=int, default=6)
    r.add_argument("--kinds", nargs="*", default=list(KINDS))
    r.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if args.mode == "self-test":
        return self_test()
    if args.mode == "gen":
        q = make_quarter(args.seed, size=args.size, kind=args.kind)
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(q) + "\n", encoding="utf-8")
        print(f"quarter {q['id']} ({args.size}) -> {path}")
        return 0
    if args.mode == "play":
        q = json.loads(pathlib.Path(args.quarter).read_text(encoding="utf-8"))
        entry = play(q, args.base_url, audit=not args.no_audit)
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(entry, indent=2))
        return 0
    if args.mode == "compare":
        entries = [json.loads(pathlib.Path(f).read_text(encoding="utf-8")) for f in args.plays]
        result = compare(entries)
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return 0
    if args.mode == "run-set":
        entries = []
        for i in range(args.n):
            kind = args.kinds[i % len(args.kinds)]
            q = make_quarter(split_seed(args.split, i), size=args.size, kind=kind)
            entry = play(q, args.base_url)
            entries.append(entry)
            print(f"{q['id']}: " + ("BROKEN " + str(entry["broken"]) if entry["broken"]
                  else f"loss {entry['candidate_loss']} vs start {entry['start_loss']}"))
        result = compare(entries)
        report = {"split": args.split, "size": args.size, "n": args.n,
                  "comparison": result}
        # The held-out set is reported as an aggregate only; per-case rows stay internal.
        if args.split != "heldout":
            report["cases"] = entries
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
