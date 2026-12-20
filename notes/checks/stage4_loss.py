#!/usr/bin/env python3
"""Stage 4 quarter-loss scorer and paired comparison tool.

Built from the stated measure in stage-4.md (plus stage-1.md, stage-2.md and stage-3.md),
independently of any implementation and of the grader's held quarters. It reuses the Stage 1-3
scorers (``stage1_loss as s1``, ``stage2_loss as s2``, ``stage3_loss as s3``): version orders,
``inside``/``same``/``keyof``/``eco_of``/``spell``, ``Svc``, ``Broken``, ``_expect``, ``compare``,
``LIMITS`` and the timeouts are all taken from those modules, not redefined. Only the Stage 4
semantics are added here: amendments and withdrawals, exploits found late (``since``), late
scans, by-moment exposures, reading what was known (``known``), accepted risk, failed upgrades
and a Stage-3-export import marker.

Commands (same shape as `stage3_loss.py`):
    python notes/checks/stage4_loss.py self-test
    python notes/checks/stage4_loss.py gen --seed 7 --kind acceptances --size full --out q.json
    python notes/checks/stage4_loss.py play --base-url http://127.0.0.1:8080 --quarter q.json --out p.json
    python notes/checks/stage4_loss.py compare --plays p1.json p2.json --out c.json
    python notes/checks/stage4_loss.py run-set --base-url http://127.0.0.1:8080 \
        --split validation --size full --n 6 --out r.json

Splits: `tune`, `validation` (separate from tuning inputs) and `heldout` (run once after the
code is frozen, reported as an aggregate only, never per case). Seeds derive from
``s1.split_seed(f"stage2-{split}", i)`` exactly as in stage3_loss.py, so every compared revision
sees the same inputs.

Quarter shape (``q['days']`` is the event list; each day also keeps every Stage 1-3 key):
    amendments      [{advisory_id, day, ranges?, severity?}]  POST /advisories/{id}/amendments
                    (at least one of ranges/severity; `ranges` replaces the advisory's ranges,
                    `severity` its severity, from this day on).
    withdrawals     [{advisory_id, day}]                      POST /advisories/{id}/withdrawal
    late_exploited  [{advisory_id, day, since}]               POST /advisories/{id}/exploited
                    with body {day, since}; 0 <= since <= day and since >= published_day.
    late_scans      [{deployment_id, day, later_day, packages}]
                    A scan dated `day` (up to 14 below the highest accepted day) posted after a
                    later scan dated `later_day`; `packages` is a {key: version} dict. The lower
                    scan changes what the deployment runs only until the later scan.
    acceptances     [{deployment_id, advisory_id, from, until, day, who}]
                    POST /acceptances with {deployment_id, advisory_id, until, day}; `who` is a
                    team key or "ops". Covering days [from, until]; accepted exposures have
                    weight 0 and are not overdue.
    failures        [{deployment_id, day}]                    a team fails to carry out that
                    deployment's upgrade of the plan (the deployment runs what it ran before).
    imports         [{source: "stage3", day, highest_day}]    marker for /_test/import of a
                    stage-3 export (see interpretative NOTE below).

Each advisory is amended/withdrawn/flagged at most once per generated quarter and the three
families use distinct advisories, so no 409 withdrawn/already_exploited sequence is generated.
No new deployments, teams, packages, releases or advisories are added: the injection stays
within the stated volume (300 deployments, 20 teams, 100 packages, 3,000 releases, 600
advisories, 30 packages/deployment, 180 days).

Oracle model (by moment = (day, acceptance order)):
  * The service view keeps scan history per deployment; at a moment a deployment runs the scan
    with the greatest (scan_day, acceptance seq) whose scan_day <= the day read. Advisory
    ranges/severity are those of the last amendment up to the moment, else the published values;
    an advisory covers nothing before publication or after withdrawal. An exposure runs from the
    first moment rule 2 holds until it stops; opened_day is the day of that first moment.
  * The quarter's loss is computed forward, per day, from the state after that day's plan has
    been carried out (as in stages 1-3). fix_by uses the advisory's severity *on the day read*
    (Stage 4 rule 5), and an exposure accepted on that day has weight 0 / is not overdue. Rule 4
    ignores exposures accepted on the plan's day, both in the starting policy and in validation.

Tractability bounds (recorded, and used identically by the policy and the validator):
  * opened_day for a *read* is replayed exactly over moments 0..day (a 20-day window
    under-reported long-lived exposures and their fix_by). Replay results are memoised per
    (day, seq_limit) for one accepted day, and the per-day holding sets they walk are cached
    with invalidation from the day of every late event. For a loss, opened_day is tracked
    incrementally (no replay). There is no cap on holding pairs: full volume can exceed 400.
  * There is no cap on holding pairs per replay step: a full-volume quarter can hold more
    than 400 open exposures at once, and truncating the read model under-counted them
    (service 528 vs oracle 400 on the first validation case).
  * MAX_CLOSING_BUDGET = 12 and at most 3 targets / 40 candidate pairs: the coordinated-set
    search is inherited from s3.Oracle and bounded there.
Full volume (180 days, 300 deployments) therefore stays tractable: each day's work is bounded
by one pass over the fleet, not by the product of all days and all scans.

Timing: the play client wraps ``s1.Svc.call`` in ``Svc`` and records elapsed seconds per
endpoint (including calls that raise, i.e. timeouts) in ``endpoint_seconds``, ``endpoint_max``
and ``endpoint_calls``. The caller uses these to check the half-limit rule: <= 0.5 s for a normal
endpoint (1 s limit) and <= 5 s for ``/_test/reset`` and ``/_test/import`` (10 s limit).

Interpretative NOTES (deliberate simplifications, not dropped families):
  1. The stage3-import family is a marker. play records it but does not perform a real
     /_test/export -> /_test/import round trip: a valid stage-3 export document can only be
     produced by a running service, which prep must not contact.
  2. Late scans are posted after the day's plan is carried out. They therefore change the
     by-moment read view (as_of/known) of earlier days but do not retroactively change loss that
     was already accumulated on those days (the plan was already carried out then).
  3. The ``known`` read is modelled as truncation at the first accepted request whose day is
     greater than `known`; service-view reads filter events by day <= as_of and acceptance seq
     < that truncation point.
  4. Self-test (prep) only uses small tune/synthetic seeds: ``size="sample"`` for all kinds and
     ``size="medium"`` for one representative Stage 4 kind. No validation/heldout case is
     generated or played and no service is contacted.

   5. The Stage 3 starting policy inherited from s3.Oracle has a stale slot tally: it never
      charges a coordinated set added by its final walk, so on some quarters it emits a plan
      over `slots`. The Stage 4 Oracle restates that policy with the tally recomputed each walk
      (a defensive trim keeps it within `slots`); the validator is unchanged from s3 apart from
      the accepted-risk rule-4 filter, so policy and validator still use the same bounded search.
   6. Acceptance events are chosen against an exposure approximated from initial packages and
      deploys (preferring an exposure with no released closer). Because earlier plans are not
      known at generation time, a service may correctly answer 409 not_exposed when a plan
      already closed that exposure. `play` records such a rejection in `skipped_acceptances`
      and applies it to neither oracle, so the paired comparison stays identical on both
      sides. The 201/409 semantics are checked directly by stage4_checks.py, not by this loss
      generator.

Self-test record: generation checked for all 24 kinds at sample size; a single medium-size
Oracle simulation (amend-withdraw, 60 deployments / 60 days, with all Stage 4 families injected)
checks that the starting policy validates, loss is finite and the accepted-risk path is hit.
Measured wall time on the prep machine: about 9 seconds. as_of/known snapshots are taken only
on audit days (d % 7 == 0), which is what keeps the bounded read replay tractable. Exact counts
and measured wall time are printed by `self-test`.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
import math
import os
import pathlib
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import stage1_loss as s1
import stage2_loss as s2
import stage3_loss as s3

# Version comparison is pure and is evaluated millions of times in a full-volume replay;
# caching it changes no result and keeps the validation set tractable.
s1.version = lru_cache(maxsize=200000)(s1.version)
s3.order = lru_cache(maxsize=200000)(s3.order)

# --- derived quantities (reused, not redefined) ------------------------------------------
ECOSYSTEMS = s3.ECOSYSTEMS
order = s3.order
same = s3.same
inside = s3.inside
keyof = s3.keyof
eco_of = s3.eco_of
spell = s3.spell
LIMITS = s1.LIMITS
REQUEST_TIMEOUT = s1.REQUEST_TIMEOUT
RESET_TIMEOUT = s1.RESET_TIMEOUT
Broken = s1.Broken
_expect = s1._expect
compare = s1.compare

# The 17 Stage 3 kinds, extended with one descriptive kind per new Stage 4 event family.
KINDS = (*s3.KINDS,
         "amend-withdraw",   # advisory amendments and withdrawals
         "late-exploit",     # exploits found late (`since`)
         "late-scans",       # a lower-day scan superseded by a later scan
         "known",            # reading what was known at an earlier day
         "acceptances",      # accepted risk with from/until
         "failed-upgrades",  # a team fails to carry out a plan's upgrade
         "stage3-import")    # import of a stage-3 export (marker)

_INF = float("inf")


# --- generator ---------------------------------------------------------------------------

_NEW_KEYS = ("amendments", "withdrawals", "late_exploited", "late_scans",
             "acceptances", "failures", "imports")


def _advisory_index(q: dict) -> dict:
    out = {}
    for events in q["days"]:
        for row in events["advisories"]:
            out[row["advisory_id"]] = {
                "row": row, "published_day": events["day"], "key": keyof(row)}
    return out


def _release_index(q: dict) -> dict:
    out = {}
    for events in q["days"]:
        for row in events["releases"]:
            out.setdefault(keyof(row), []).append((events["day"], row["version"]))
    return out


def _inject_stage4(q: dict, seed: int, kind: str) -> None:
    """Inject Stage 4 events at a few mid-period days, deterministically and within volume."""
    n = len(q["days"])
    if n < 3:
        return
    rng = s1.stream(seed, "stage4-events")
    adv = _advisory_index(q)
    rel = _release_index(q)
    already_exploited = {aid for ev in q["days"] for aid in ev["exploited"]}
    # An acceptance must target an advisory with an open exposure: exclude advisories mutated
    # elsewhere so their ranges/withdrawal cannot invalidate the acceptance at that moment.
    mutated = set()                   # advisories amended/withdrawn by the injection
    used = set()                      # advisories already given a Stage 4 mutation
    fleet = sorted(q["reset"]["deployments"], key=lambda d: d["deployment_id"])
    team_of = {d["deployment_id"]: d["team_id"] for d in fleet}

    # A handful of mid-period day *indices* (never the first or last day).
    mids = sorted({n // 4, n // 2, (3 * n) // 4})
    mids = [i for i in mids if 0 < i < n - 1] or [n // 2]

    def running_at(idx: int) -> dict:
        """Approximate what each deployment runs by replaying deploys up to day index idx."""
        cur = {dep: dict(pkgs) for dep, pkgs in q["initial"].items()}
        for j in range(idx + 1):
            for row in q["days"][j]["deploys"]:
                dep = row["deployment_id"]
                for key, v in row["packages"].items():
                    if v is None:
                        cur[dep].pop(key, None)
                    else:
                        cur[dep][key] = v
        return cur

    # Every kind gets some Stage 4 coverage; the named kind's family is injected first so that
    # small quarters (few advisories) still contain it. Advisory-mutating families are injected
    # at most once each, keeping distinct advisories and within volume.
    emphatic = kind in KINDS[len(s3.KINDS):]
    priority = {"amend-withdraw": ("amendments", "withdrawals"),
                "late-exploit": ("late_exploited",),
                "late-scans": ("late_scans",),
                "known": ("late_scans", "imports"),
                "acceptances": ("acceptances",),
                "failed-upgrades": ("failures",),
                "stage3-import": ("imports",)}.get(kind, ())
    once_only = {"amendments", "withdrawals", "late_exploited", "acceptances"}
    injected_once = set()

    def pick_adv(predicate):
        choices = [aid for aid, info in sorted(adv.items())
                   if aid not in used and predicate(aid, info)]
        if not choices:
            return None
        aid = rng.choice(choices)
        used.add(aid)
        return aid

    def wants(name: str) -> bool:
        if name in once_only and name in injected_once:
            return False
        if kind == "mixed":
            return rng.random() < 0.6
        if name in priority:
            return True
        # Stage 3 base kinds get a light Stage 4 mix; named Stage 4 kinds get 50% extra.
        return rng.random() < (0.5 if emphatic else 0.35)

    for idx in mids:
        events = q["days"][idx]
        day = events["day"]

        # -- amendments: change severity band, and sometimes the ranges ---------------------
        if adv and wants("amendments"):
            aid = pick_adv(lambda a, i: i["published_day"] < day)
            if aid:
                injected_once.add("amendments")
                mutated.add(aid)
                body = {"day": day}
                cur = adv[aid]
                if rng.random() < 0.4:
                    versions = [v for rd, v in rel.get(cur["key"], ()) if rd <= day]
                    if versions:
                        body["ranges"] = [{"introduced": None, "fixed": versions[-1]}]
                if "ranges" not in body or rng.random() < 0.5:
                    body["severity"] = 95 if cur["row"]["severity"] < 90 else 75
                events["amendments"].append({"advisory_id": aid, **body})

        # -- withdrawals: on a distinct advisory, after its publication ----------------------
        if adv and wants("withdrawals"):
            aid = pick_adv(lambda a, i: i["published_day"] < day)
            if aid:
                injected_once.add("withdrawals")
                mutated.add(aid)
                events["withdrawals"].append({"advisory_id": aid, "day": day})

        # -- exploits found late: since in [published_day, day] ------------------------------
        if adv and wants("late_exploited"):
            aid = pick_adv(lambda a, i: i["published_day"] < day
                           and a not in already_exploited)
            if aid:
                injected_once.add("late_exploited")
                pub = adv[aid]["published_day"]
                since = max(pub, day - rng.randint(1, min(10, max(1, day))))
                since = min(since, day)
                events["late_exploited"].append(
                    {"advisory_id": aid, "day": day, "since": since})

        # -- late scans: a lower-day scan, with a later scan on the same deployment ----------
        if fleet and day >= 1 and wants("late_scans"):
            dep = rng.choice(fleet)["deployment_id"]
            lower = max(0, day - rng.randint(1, min(14, day)))
            events["late_scans"].append({
                "deployment_id": dep, "day": lower, "later_day": day,
                "packages": dict(q["initial"][dep])})

        # -- acceptances: a deployment that actually runs a version in the advisory's range --
        if fleet and adv and wants("acceptances"):
            running = running_at(idx)
            safe, exposed = [], []
            for aid, info in sorted(adv.items()):
                if aid in mutated or info["published_day"] > day:
                    continue
                key, ranges = info["key"], info["row"]["ranges"]
                eco = eco_of(key)
                for dep_row in fleet:
                    dep = dep_row["deployment_id"]
                    v = running[dep].get(key)
                    if v is None or not inside(eco, v, ranges):
                        continue
                    exposed.append((dep, aid))
                    # Prefer an exposure the plan cannot close: no released version newer than
                    # the running one lies outside the advisory's ranges.
                    closers = [rv for rd, rv in rel.get(key, ())
                               if rd <= day and order(eco, rv) > order(eco, v)
                               and not inside(eco, rv, ranges)]
                    if not closers:
                        safe.append((dep, aid))
            choices = safe or exposed
            if choices:
                injected_once.add("acceptances")
                dep, aid = rng.choice(choices)
                team = team_of[dep]
                events["acceptances"].append({
                    "deployment_id": dep, "advisory_id": aid, "from": day,
                    "until": day + rng.randint(0, 10), "day": day,
                    "who": "ops" if rng.random() < 0.3 else f"team:{team}"})

        # -- failed upgrades on a plan day ---------------------------------------------------
        if fleet and wants("failures"):
            dep = rng.choice(fleet)["deployment_id"]
            events["failures"].append({"deployment_id": dep, "day": day})

        # -- stage-3 export import marker ----------------------------------------------------
        if wants("imports"):
            events["imports"].append({"source": "stage3", "day": day, "highest_day": day})


def make_quarter(seed: int, *, size: str = "full", kind: str = "mixed") -> dict:
    """A deterministic Stage 4 quarter: Stage 3 base events plus injected Stage 4 events."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    base_kind = kind if kind in s3.KINDS else "mixed"
    q = s3.make_quarter(seed, size=size, kind=base_kind)
    for events in q["days"]:
        for key in _NEW_KEYS:
            events.setdefault(key, [])
    _inject_stage4(q, seed, kind)
    # A withdrawn advisory refuses later flags with 409 withdrawn (and the harness world
    # filters them before sending). Do the same here: the base Stage 3 generator can
    # schedule an exploit for an advisory this Stage 4 quarter later withdraws.
    withdrawn_day: dict[str, int] = {}
    for day, ev in enumerate(q["days"]):
        for row in ev.get("withdrawals", ()):
            aid = row["advisory_id"]
            withdrawn_day[aid] = min(day, withdrawn_day.get(aid, day))
    for day, ev in enumerate(q["days"]):
        ev["exploited"] = [aid for aid in ev.get("exploited", ())
                           if withdrawn_day.get(aid, day + 1) > day]
        ev["late_exploited"] = [row for row in ev.get("late_exploited", ())
                                if withdrawn_day.get(row["advisory_id"], day + 1) > day]
    q["kind"] = kind
    q["base_kind"] = base_kind
    return q


# --- oracle ------------------------------------------------------------------------------

class Oracle(s3.Oracle):
    """Stage 4 arithmetic: by-moment reads, amendments/withdrawals/since, acceptance and loss.

    s3.Oracle is reused for the fleet, settings, versions, requirements, scan/plan lifecycle,
    slot counting, starting policy and plan validation. Stage 4 adds event histories and
    moment-aware reads; loss is computed forward from carried truth (stages 1-3 semantics).
    """

    MAX_REPLAY_DAYS = None     # None: replay opened_day of a read over all days 0..day, exactly
    MAX_HOLDING_SCAN = None    # None: no truncation of the holding set (full volume can exceed 400)

    def __init__(self, quarter: dict):
        super().__init__(quarter)
        self.seq = 0
        self.published: dict[str, dict] = {}
        self.amendments: dict[str, list] = {}     # aid -> [(day, seq, ranges, severity)]
        self.withdrawals: dict[str, tuple] = {}   # aid -> (day, seq)
        self.exploits: dict[str, list] = {}       # aid -> [(day, seq, since)]
        self.acceptances: list[dict] = []
        self.scan_history: dict[str, list] = {d: [] for d in self.deployments}
        self.truth_history: dict[str, list] = {
            d: [(0, dict(p))] for d, p in self.truth.items()}
        self.failed: set[str] = set()
        self._skip_accepted = False
        self._holding_cache: dict[tuple, dict] = {}    # holding sets per (day, seq_limit, source)

    def _next(self) -> int:
        v = self.seq
        self.seq += 1
        return v

    def _invalidate_from(self, day: int) -> None:
        """A late event can rewrite holdings from `day` onward; drop those cached reads."""
        for key in [k for k in self._holding_cache if k[0] >= day]:
            del self._holding_cache[key]

    # -- recording Stage 4 events ----------------------------------------------------------

    def add_advisory(self, row: dict) -> None:
        super().add_advisory(row)
        aid = row["advisory_id"]
        self.published[aid] = {"ranges": row["ranges"], "severity": row["severity"],
                               "published_day": row["day"]}
        self._invalidate_from(row["day"])

    def exploit(self, aid: str, day: int) -> None:
        super().exploit(aid, day)
        self.exploits.setdefault(aid, []).append((day, self._next(), day))

    def exploit_since(self, aid: str, day: int, since: int) -> None:
        self.advisories[aid]["exploited_day"] = since
        self.exploits.setdefault(aid, []).append((day, self._next(), since))

    def amend(self, aid: str, day: int, body: dict) -> None:
        seq = self._next()
        cur = self.advisories[aid]
        ranges, severity = body.get("ranges"), body.get("severity")
        if ranges is not None:
            cur["ranges"] = ranges
        if severity is not None:
            cur["severity"] = severity
        cur["amended_day"] = day
        self.amendments.setdefault(aid, []).append((day, seq, ranges, severity))
        self._invalidate_from(day)
        self._retell(cur)

    def withdraw(self, aid: str, day: int) -> None:
        seq = self._next()
        cur = self.advisories[aid]
        cur["withdrawn_day"] = day
        self.withdrawals[aid] = (day, seq)
        self._invalidate_from(day)
        for dep in self.deployments:
            self.told(dep)

    def accept(self, row: dict, day: int) -> None:
        seq = self._next()
        self.acceptances.append({**row, "from": row.get("from", day), "day": day, "seq": seq})

    def scan(self, dep: str, day: int, packages=None, *, told: bool = True) -> None:
        pkgs = dict(packages) if packages is not None else dict(self.truth[dep])
        self.reported[dep] = pkgs
        self.scanned[dep] = day
        self.scan_history[dep].append((day, self._next(), pkgs))
        self._invalidate_from(day)
        if told:
            self.told(dep)

    def restore_reported(self, dep: str) -> None:
        """After an injected late scan, restore the present view to the max-(day, seq) scan."""
        best = None
        for sd, sq, pkgs in self.scan_history[dep]:
            if best is None or (sd, sq) > (best[0], best[1]):
                best = (sd, sq, pkgs)
        if best:
            self.reported[dep], self.scanned[dep] = best[2], best[0]

    def _retell(self, cur: dict) -> None:
        key = f"{cur.get('ecosystem', 'plain')}/{cur['package']}"
        for dep, packages in self.reported.items():
            if packages and key in packages:
                self.told(dep)

    # -- moment helpers --------------------------------------------------------------------

    def scan_at(self, dep: str, day: int, seq_limit=_INF):
        best = None
        for sd, sq, pkgs in self.scan_history[dep]:
            if sd <= day and sq < seq_limit and (best is None or (sd, sq) > best[:2]):
                best = (sd, sq, pkgs)
        return best[2] if best else None

    def truth_at(self, dep: str, day: int):
        best = None
        for day0, pkgs in self.truth_history.get(dep, ()):
            if day0 <= day:
                best = pkgs
        return best

    def advisory_at(self, aid: str, day: int, seq_limit=_INF) -> dict:
        pub = self.published[aid]
        ranges, severity, exploited = pub["ranges"], pub["severity"], None
        for ad, seq, r, sev in sorted(self.amendments.get(aid, ()), key=lambda x: (x[0], x[1])):
            if ad <= day and seq < seq_limit:
                if r is not None:
                    ranges = r
                if sev is not None:
                    severity = sev
        wd = self.withdrawals.get(aid)
        withdrawn = wd is not None and wd[0] <= day and wd[1] < seq_limit
        active = pub["published_day"] <= day and not withdrawn
        for ed, seq, since in sorted(self.exploits.get(aid, ()), key=lambda x: (x[0], x[1])):
            if ed <= day and seq < seq_limit and since <= day:
                exploited = since
        return {"ranges": ranges, "severity": severity, "exploited_day": exploited,
                "active": active}

    def holding(self, packages: dict | None) -> dict:
        """Present holding set (stage 1-3 use), with withdrawn advisories covering nothing."""
        found = {}
        for key, v in (packages or {}).items():
            eco = eco_of(key)
            for aid in self.by_package.get(key, ()):
                wd = self.withdrawals.get(aid)
                if wd is not None and wd[0] <= self.day:
                    continue
                if inside(eco, v, self.advisories[aid]["ranges"]):
                    found[aid] = (key, v)
        return found

    def holding_at(self, day: int, seq_limit=_INF, source: str = "reported") -> dict:
        ck = (day, seq_limit, source)
        if ck in self._holding_cache:
            return self._holding_cache[ck]
        found = {}
        for dep in self.deployments:
            running = (self.scan_at(dep, day, seq_limit) if source == "reported"
                       else self.truth_at(dep, day))
            for pkg_key, v in (running or {}).items():
                eco = eco_of(pkg_key)
                for aid in self.by_package.get(pkg_key, ()):
                    if (self.MAX_HOLDING_SCAN is not None
                            and len(found) >= self.MAX_HOLDING_SCAN):
                        self._holding_cache[ck] = found
                        return found
                    st = self.advisory_at(aid, day, seq_limit)
                    if st["active"] and inside(eco, v, st["ranges"]):
                        found[(dep, aid)] = (pkg_key, v)
        self._holding_cache[ck] = found
        return found

    def accepted_until(self, dep: str, aid: str, day: int, seq_limit=_INF):
        vals = [a["until"] for a in self.acceptances
                if a["deployment_id"] == dep and a["advisory_id"] == aid
                and a["from"] <= day <= a["until"] and a["seq"] < seq_limit]
        return max(vals) if vals else None

    def begun_at(self, day: int, seq_limit=_INF) -> dict:
        """opened_day of each holding pair by exact replay of moments 0..day.

        A 20-day window under-reported long-lived exposures and their fix_by. An incremental
        tracker is also wrong: a late scan received after day d rewrites days before d, so it
        can open a gap that the tracker never saw. Replay is exact; holding sets are cached per
        (day, seq_limit, source) with targeted invalidation from the day of each late event,
        and replay results are memoised per (day, seq_limit) for one accepted day.
        """
        if getattr(self, "_begun_cache_day", None) != self.accepted:
            self._begun_cache = {}
            self._begun_cache_day = self.accepted
        key = (day, seq_limit)
        if key in self._begun_cache:
            return dict(self._begun_cache[key])
        began = {}
        for t in range(0, day + 1):
            held = set(self.holding_at(t, seq_limit))
            for pair in [p for p in began if p not in held]:
                del began[pair]
            for pair in held:
                began.setdefault(pair, t)
        self._begun_cache[key] = dict(began)
        return began

    # -- policy and validation: ignored accepted exposures on the plan day -----------------

    def pairs(self):
        pairs = super().pairs()
        if self._skip_accepted:
            return [(d, a, e) for d, a, e in pairs
                    if self.accepted_until(d, a, self.day) is None]
        return pairs

    def starting_policy(self, slots: int) -> list[dict]:
        """Stage 3 policy, with open exposures accepted on the plan day left off the list.

        This is s3.Oracle.starting_policy with one correction: it recomputes the slot tally at
        the end of each walk. s3's tally goes stale after a coordinated set is added (it never
        charges that set), which can produce a plan over `slots` on some quarters. Both the
        policy and the validator use the same bounded closing search, so the fix keeps them
        consistent.
        """
        self._skip_accepted = True
        try:
            ranked = []
            for d, a, e in self.pairs():
                if not self.windowed(d, self.day):
                    continue
                eco = e["ecosystem"]
                targets = sorted(self.closers(a, e), key=lambda v: order(eco, v))
                if not targets:
                    continue
                due = s1.fix_by(e["opened_day"], self.advisories[a]["severity"])
                w = s1.weight(self.criticality(d, self.day), self.advisories[a]["severity"],
                              self.advisories[a]["exploited_day"], self.day, due)
                ranked.append((-w, d, a, e, targets))
                if len(ranked) >= 300:
                    break
            ranked.sort(key=lambda row: (row[0], row[1], row[2]))
            plan, done = [], set()
            for _round in range(6):
                added, additions = True, 0
                while added and additions < 2:
                    added = False
                    for _w, d, _a, e, targets in ranked[:40]:
                        key = f"{e['ecosystem']}/{e['package']}"
                        if (d, key) in done:
                            continue
                        eco = e["ecosystem"]
                        grouped = {(u["ecosystem"], u["package"],
                                    order(u["ecosystem"], u["version"]))
                                   for u in plan if u["ecosystem"] != "plain"}
                        chosen = None
                        for target in targets:
                            inc = 0 if (eco != "plain" and
                                        (eco, e["package"], order(eco, target)) in grouped) else 1
                            if self.cost(plan) + inc <= slots:
                                cand = {"deployment_id": d, "ecosystem": eco,
                                        "package": e["package"], "version": target}
                                if self.broken(d, plan + [cand]) is None:
                                    chosen = cand
                                    break
                        if chosen is not None:
                            plan.append(chosen)
                            done.add((d, key))
                            added, additions = True, additions + 1
                            break
                best = None
                by_pair = sorted(ranked, key=lambda row: (row[1], row[2]))[:40]
                for _w, d, a, e, targets in by_pair:
                    key = f"{e['ecosystem']}/{e['package']}"
                    if (d, key) in done:
                        continue
                    found = self.closing(plan, slots, done, d, targets, key)
                    if found is not None and (best is None or len(found) < len(best[0])):
                        best = (found, d, key)
                if not best:
                    break
                for upgrade in best[0]:
                    plan.append(upgrade)
                    done.add((upgrade["deployment_id"], keyof(upgrade)))
                cost = self.cost(plan)          # correction: recharge after coordinated sets
                if cost > slots:                # defensive trim, never emit an over-full plan
                    while plan and self.cost(plan) > slots:
                        plan.pop()
                    break
            return plan
        finally:
            self._skip_accepted = False

    def validate(self, upgrades, slots: int, day: int) -> str | None:
        """Stage 3 validation, with rule 4 ignoring exposures accepted on the plan day."""
        self._skip_accepted = True
        try:
            return super().validate(upgrades, slots, day)
        finally:
            self._skip_accepted = False

    # -- loss and reads --------------------------------------------------------------------

    def finish_day(self, day: int) -> None:
        """Forward loss from carried truth; rule 5 uses severity on the day read."""
        held = [(d, a) for d in self.truth for a in self.holding(self.truth[d])]
        held_set = set(held)
        for pair in [p for p in self.began if p not in held_set]:
            del self.began[pair]
        for pair in held:
            self.began.setdefault(pair, day)
        total = 0
        for d, a in held:
            if self.accepted_until(d, a, day) is not None:
                continue          # accepted on the plan day: weight 0, not overdue
            sev = self.advisories[a]["severity"]
            due = s1.fix_by(self.began[(d, a)], sev)
            total += s1.weight(self.criticality(d, day), sev,
                               self.advisories[a]["exploited_day"], day, due)
        self.loss += total
        self.accepted = max(self.accepted, day)
        for d in self.truth:
            self.truth_history.setdefault(d, []).append((day, dict(self.truth[d])))

    def shown(self, day: int | None = None, seq_limit=_INF) -> list[dict]:
        """Service view at a moment: scan-reported exposures with via and accepted_until."""
        day = self.accepted if day is None else day
        held = self.holding_at(day, seq_limit)
        began = self.begun_at(day, seq_limit)
        via_cache = {}
        rows = []
        for (d, a), (key, v) in sorted(held.items()):
            st = self.advisory_at(a, day, seq_limit)
            eco, package = key.split("/", 1)
            if d not in via_cache:
                via_cache[d] = self.tops(self.scan_at(d, day, seq_limit) or {})
            due = s1.fix_by(began.get((d, a), day), st["severity"])
            au = self.accepted_until(d, a, day, seq_limit)
            rows.append({
                "deployment_id": d, "advisory_id": a, "ecosystem": eco, "package": package,
                "version": v, "via": via_cache[d].get(key, []),
                "opened_day": began.get((d, a), day), "fix_by": due,
                "exploited": st["exploited_day"] is not None,
                "overdue": day > due and au is None, "accepted_until": au})
        return rows

    def risk_at(self, day: int, seq_limit=_INF) -> int:
        total = 0
        for row in self.shown(day, seq_limit):
            if row["accepted_until"] is not None:
                continue
            a = row["advisory_id"]
            st = self.advisory_at(a, day, seq_limit)
            total += s1.weight(self.criticality(row["deployment_id"], day),
                               st["severity"], st["exploited_day"], day, row["fix_by"])
        return total

    def summary(self, day: int | None = None, seq_limit=_INF) -> dict:
        day = self.accepted if day is None else day
        rows = self.shown(day, seq_limit)
        return {"day": day, "open_exposures": len(rows),
                "overdue": sum(r["overdue"] for r in rows),
                "exploited_open": sum(r["exploited"] for r in rows),
                "risk": self.risk_at(day, seq_limit)}

    def _dends(self, day: int, seq_limit=_INF) -> dict:
        out = {}
        for d in sorted(self.deployments):
            criticality, windows = None, []
            for cd, c, w in sorted(self.settings.get(d, ())):
                if cd <= day:
                    criticality, windows = c, list(w)
            running = self.scan_at(d, day, seq_limit) or {}
            last = None
            best = None
            for sd, sq, _pkgs in self.scan_history.get(d, ()):
                if sd <= day and sq < seq_limit and (best is None or (sd, sq) > best):
                    best, last = (sd, sq), sd
            out[d] = {"deployment_id": d, "criticality": criticality, "windows": windows,
                      "packages": s3._records(running), "last_scan_day": last}
        return out

    def snap(self, day: int) -> None:
        """as_of snapshot: everything with day <= day, including late scans received since."""
        self.ends[day] = self.shown(day)
        self.dends[day] = self._dends(day)

    def known_snap(self, day: int, known: int) -> tuple[list[dict], dict]:
        """known read: requests accepted before the first one with a day greater than `known`."""
        seq_limit = _INF
        for sd, sq, _pkgs in ((sd, sq, None)
                              for dep in self.deployments
                              for sd, sq, _ in self.scan_history[dep]):
            if sd > known:
                seq_limit = min(seq_limit, sq)
        for events in self.events_with_day():
            pass
        return self.shown(day, seq_limit), self._dends(day, seq_limit)

    def events_with_day(self):
        """Other event streams (advisories/acceptances) are capped by the same seq limit;
        kept as a hook so the bound is identical across policy, validator and reads."""
        return ()


# --- service client (timing wrapper around s1.Svc) ---------------------------------------

class Svc(s1.Svc):
    """s1.Svc with per-endpoint timing that also records calls which raise (timeouts)."""

    def __init__(self, base_url: str):
        super().__init__(base_url)
        self.endpoint_seconds: dict[str, float] = {}
        self.endpoint_max: dict[str, float] = {}
        self.endpoint_calls: dict[str, int] = {}

    def call(self, method: str, path: str, *, who: str | None = None, body=None,
             params: dict | None = None, timeout: float = REQUEST_TIMEOUT):
        t0 = time.monotonic()
        try:
            return super().call(method, path, who=who, body=body, params=params,
                                timeout=timeout)
        finally:
            elapsed = time.monotonic() - t0
            key = f"{method} {path.split('?', 1)[0]}"
            self.endpoint_seconds[key] = self.endpoint_seconds.get(key, 0.0) + elapsed
            self.endpoint_max[key] = max(self.endpoint_max.get(key, 0.0), elapsed)
            self.endpoint_calls[key] = self.endpoint_calls.get(key, 0) + 1


def _records(packages: dict) -> list[dict]:
    return s3._records(packages)


# --- play --------------------------------------------------------------------------------

FIELDS = (*s3.AUDIT_FIELDS, "accepted_until")
EXP_FIELDS = FIELDS


def _collect(svc, who, path, params):
    rows, after = [], None
    while True:
        p = dict(params)
        p["limit"] = 500
        if after:
            p["after"] = after
        status, body, _ = svc.get(who, path, params=p)
        _expect(status, 200, f"{path} {params}", body)
        if not isinstance(body, dict) or not isinstance(body.get("exposures"), list):
            raise Broken(f"{path} is not a page")
        page = body["exposures"]
        rows += [{k: row.get(k) for k in FIELDS} for row in page]
        if not body.get("has_more"):
            return rows
        if not page:
            raise Broken(f"{path}: has_more with no rows")
        after = f"{page[-1]['deployment_id']}/{page[-1]['advisory_id']}"


def _audit(svc, oracle: Oracle) -> None:
    """Present reads plus as_of/known reads at a few selected days."""
    status, body, _ = svc.get("ops", "/summary")
    _expect(status, 200, "summary", body)
    want = oracle.summary()
    for k, v in want.items():
        if body.get(k) != v:
            raise Broken(f"summary {k}: service {body.get(k)!r}, oracle {v!r}")
    rows = _collect(svc, "ops", "/exposures", {})
    if rows != oracle.shown():
        raise Broken(f"exposures differ: service {rows[:2]}, oracle {oracle.shown()[:2]}")
    for ecosystem in ECOSYSTEMS:
        rows_e = _collect(svc, "ops", "/exposures", {"ecosystem": ecosystem})
        expect = [r for r in oracle.shown() if r["ecosystem"] == ecosystem]
        if rows_e != expect:
            raise Broken(f"exposures filter {ecosystem}: {rows_e[:1]} != {expect[:1]}")
    days = sorted(oracle.ends)[::7]
    for day in days[:3]:
        _past(svc, oracle, day, None)
        _past(svc, oracle, day, day)


def _past(svc, oracle: Oracle, day: int, known: int | None) -> None:
    params = {"as_of": day}
    if known is not None:
        params["known"] = known
    rows = _collect(svc, "ops", "/exposures", params)
    if known is None:
        want, dends = oracle.ends[day], oracle.dends[day]
    else:
        want, dends = oracle.known_snap(day, known)
    want_rows = [{k: r.get(k) for k in EXP_FIELDS} for r in want]
    if rows != want_rows:
        raise Broken(f"known={known} as_of {day}: exposures differ ({len(rows)} vs {len(want)})")
    pairs = [(r["deployment_id"], r["advisory_id"], r["fix_by"]) for r in want]
    expect = {"day": day, "open_exposures": len(want),
              "overdue": sum(r["overdue"] for r in want),
              "exploited_open": sum(r["exploited"] for r in want),
              "risk": oracle.risk_at(day, _INF if known is None else _known_limit(oracle, known))}
    status, body, _ = svc.get("ops", "/summary", params=params)
    _expect(status, 200, f"summary {params}", body)
    for k, v in expect.items():
        if body.get(k) != v:
            raise Broken(f"known={known} as_of {day}: summary {k} {body.get(k)!r}, want {v!r}")
    for dep in sorted(oracle.deployments):
        status, body, _ = svc.get("ops", f"/deployments/{dep}", params=params)
        _expect(status, 200, f"deployment {dep} {params}", body)
        got = body.get("deployment") if isinstance(body, dict) else body
        for k, v in dends[dep].items():
            if not isinstance(got, dict) or got.get(k) != v:
                raise Broken(f"known={known} as_of {day}: deployment {dep} {k} "
                             f"{got.get(k) if isinstance(got, dict) else got!r}, want {v!r}")


def _known_limit(oracle: Oracle, known: int):
    limit = _INF
    for dep in oracle.deployments:
        for sd, sq, _ in oracle.scan_history[dep]:
            if sd > known:
                limit = min(limit, sq)
    return limit


def play(quarter: dict, base_url: str, *, audit: bool = True) -> dict:
    """Play a Stage 4 quarter, validate the service's plans and audit reads; return an entry."""
    svc = Svc(base_url)
    reset = quarter["reset"]
    status, _, body = svc.call("POST", "/_test/reset", body=reset, timeout=RESET_TIMEOUT)
    _expect(status, 204, "reset", body)
    svc.tokens = {"feed": reset["feed_token"], "scanner": reset["scanner_token"],
                  "ops": reset["ops_token"]}
    for t in reset["teams"]:
        svc.tokens[f"team:{t['team_id']}"] = t["token"]
    live, baseline = Oracle(quarter), Oracle(quarter)
    entry = {"id": quarter["id"], "kind": quarter["kind"], "size": quarter["size"],
             "calls": 0, "slowest_seconds": 0.0, "broken": None,
             "candidate_loss": None, "start_loss": None, "imports": []}
    try:
        for events in quarter["days"]:
            d = events["day"]
            live.day = baseline.day = d
            for row in events["releases"]:
                status, _, body = svc.post("feed", "/releases", row)
                _expect(status, 201, f"day {d} release", body)
                live.add_release(row); baseline.add_release(row)
            for row in events["advisories"]:
                status, _, body = svc.post("feed", "/advisories", row)
                _expect(status, 201, f"day {d} advisory", body)
                live.add_advisory(row); baseline.add_advisory(row)
            for aid in events["exploited"]:
                status, _, body = svc.post("feed", f"/advisories/{aid}/exploited", {"day": d})
                _expect(status, 200, f"day {d} exploit {aid}", body)
                live.exploit(aid, d); baseline.exploit(aid, d)
            for row in events.get("amendments", ()):
                aid = row["advisory_id"]
                body2 = {k: v for k, v in row.items() if k != "advisory_id"}
                status, _, body = svc.post("feed", f"/advisories/{aid}/amendments", body2)
                _expect(status, 200, f"day {d} amendment {aid}", body)
                live.amend(aid, d, body2); baseline.amend(aid, d, body2)
            for row in events.get("withdrawals", ()):
                aid = row["advisory_id"]
                status, _, body = svc.post("feed", f"/advisories/{aid}/withdrawal", {"day": d})
                _expect(status, 200, f"day {d} withdrawal {aid}", body)
                live.withdraw(aid, d); baseline.withdraw(aid, d)
            for row in events.get("late_exploited", ()):
                aid = row["advisory_id"]
                status, _, body = svc.post("feed", f"/advisories/{aid}/exploited",
                                           {"day": d, "since": row["since"]})
                _expect(status, 200, f"day {d} late exploit {aid}", body)
                live.exploit_since(aid, d, row["since"])
                baseline.exploit_since(aid, d, row["since"])
            for row in events.get("yanks", ()):
                status, _, body = svc.post("feed", "/yanks", row)
                _expect(status, 200, f"day {d} yank", body)
                live.yank(row); baseline.yank(row)
            for row in events.get("freezes", ()):
                who = "ops" if row["by"] == "ops" else f"team:{row['by']}"
                body2 = {k: v for k, v in row.items() if k != "by"}
                status, _, body = svc.post(who, "/freezes", body2)
                _expect(status, 201, f"day {d} freeze", body)
                live.freeze(row); baseline.freeze(row)
            for change in events["changes"]:
                dep = change["deployment_id"]
                body2 = {"day": d, **{k: v for k, v in change.items()
                                      if k != "deployment_id"}}
                status, _, body = svc.post("ops", f"/deployments/{dep}/changes", body2)
                _expect(status, 200, f"day {d} change {dep}", body)
                live.change(dep, body2, d); baseline.change(dep, body2, d)
            for tok in events["tokens"]:
                status, _, body = svc.post("ops", "/tokens", {**tok, "day": d})
                _expect(status, 200, f"day {d} token", body)
                who = "feed" if tok.get("role") == "feed" else \
                    "scanner" if tok.get("role") == "scanner" else f"team:{tok['team_id']}"
                svc.tokens[who] = tok["token"]
            live.deploys(events["deploys"]); baseline.deploys(events["deploys"])
            changed = live.report_changes(d); baseline.report_changes(d)
            for dep in changed:
                status, _, body = svc.post("scanner", f"/deployments/{dep}/scans",
                                           {"day": d, "packages": _records(live.truth[dep])})
                _expect(status, 200, f"day {d} scan {dep}", body)
            # Acceptances come after the scan so the service sees the deployment's current run.
            for row in events.get("acceptances", ()):
                who = row["who"]
                body2 = {k: row[k] for k in ("deployment_id", "advisory_id", "until", "day")}
                status, _, body = svc.post(who, "/acceptances", body2)
                if (status == 409 and isinstance(body, dict)
                        and body.get("error", {}).get("code") == "not_exposed"):
                    # Note 6: the generated candidate can target an exposure that an earlier
                    # plan already closed. A correct service refuses it with 409; skip it on
                    # both sides so the paired loss comparison stays identical.
                    entry["skipped_acceptances"] = entry.get("skipped_acceptances", 0) + 1
                    continue
                _expect(status, 201, f"day {d} acceptance", body)
                live.accept(row, d); baseline.accept(row, d)
            status, body, _ = svc.post("ops", "/plans", {"day": d, "slots": events["slots"]})
            _expect(status, 201, f"day {d} plan", body)
            plan = body.get("plan") if isinstance(body, dict) else None
            upgrades = plan.get("upgrades") if isinstance(plan, dict) else None
            problem = live.validate(upgrades, events["slots"], d)
            if problem:
                raise Broken(f"day {d}: {problem}")
            failed = {row["deployment_id"] for row in events.get("failures", ())}
            live.failed |= failed
            baseline.failed |= failed
            kept = [u for u in (upgrades or []) if u["deployment_id"] not in failed]
            live.carry(kept)
            base_plan = baseline.starting_policy(events["slots"])
            baseline.carry([u for u in base_plan if u["deployment_id"] not in failed])
            live.finish_day(d); baseline.finish_day(d)
            # Late scans are received after the day's plan; they alter reads of earlier days.
            for row in events.get("late_scans", ()):
                dep = row["deployment_id"]
                svc.post("scanner", f"/deployments/{dep}/scans",
                         {"day": row["later_day"], "packages": _records(live.truth[dep])})
                live.scan(dep, row["later_day"], dict(live.truth[dep]), told=False)
                baseline.scan(dep, row["later_day"], dict(baseline.truth[dep]), told=False)
                svc.post("scanner", f"/deployments/{dep}/scans",
                         {"day": row["day"], "packages": _records(row["packages"])})
                live.scan(dep, row["day"], row["packages"], told=False)
                baseline.scan(dep, row["day"], row["packages"], told=False)
                live.restore_reported(dep); baseline.restore_reported(dep)
            entry["imports"] += [dict(i) for i in events.get("imports", ())]
            if audit and d % 7 == 0:
                live.snap(d); baseline.snap(d)
                _audit(svc, live)
        if audit:
            _audit(svc, live)
    except Broken as exc:
        entry["broken"] = str(exc)[:300]
    except Exception as exc:
        entry["broken"] = f"{type(exc).__name__}: {exc}"[:300]
    entry.update(calls=svc.calls, slowest_seconds=round(svc.slowest, 3),
                 candidate_loss=None if entry["broken"] else live.loss,
                 start_loss=baseline.loss,
                 score=None if entry["broken"] else s1.quarter_score(live.loss, baseline.loss),
                 endpoint_seconds={k: round(v, 3) for k, v in svc.endpoint_seconds.items()},
                 endpoint_max={k: round(v, 3) for k, v in svc.endpoint_max.items()},
                 endpoint_calls=dict(svc.endpoint_calls))
    return entry


# --- commands ----------------------------------------------------------------------------

def self_test() -> int:
    t0 = time.monotonic()
    assert len(KINDS) == len(s3.KINDS) + 7
    assert KINDS[:len(s3.KINDS)] == s3.KINDS
    # Derived quantities really come from the earlier scorers.
    assert order is s3.order and inside is s3.inside and compare is s1.compare
    assert LIMITS is s1.LIMITS and REQUEST_TIMEOUT is s1.REQUEST_TIMEOUT
    assert issubclass(Svc, s1.Svc) and issubclass(Oracle, s3.Oracle)

    # Generation: all kinds at sample size, every family bounded by the stated volume.
    gen = {}
    for kind in KINDS:
        q = make_quarter(s1.split_seed("tune", 3), size="sample", kind=kind)
        assert all(key in q["days"][0] for key in _NEW_KEYS), kind
        assert len(q["reset"]["deployments"]) <= LIMITS["deployments"]
        assert len(q["reset"]["teams"]) <= LIMITS["teams"]
        assert len({keyof(r) for ev in q["days"] for r in ev["releases"]}) <= LIMITS["packages"]
        assert sum(len(ev["releases"]) for ev in q["days"]) <= LIMITS["releases"]
        assert sum(len(ev["advisories"]) for ev in q["days"]) <= LIMITS["advisories"]
        assert len(q["days"]) <= LIMITS["days"]
        assert max(len(p) for p in q["initial"].values()) <= LIMITS["packages_per_deployment"]
        # No volume-bearing family was added by Stage 4 injection.
        gen[kind] = {k: sum(len(ev[k]) for ev in q["days"]) for k in _NEW_KEYS}

    # The named family must actually be present for each Stage 4 kind (medium gives more room).
    family_of = {"amend-withdraw": ("amendments", "withdrawals"),
                 "late-exploit": ("late_exploited",),
                 "late-scans": ("late_scans",),
                 "known": ("imports", "late_scans"),
                 "acceptances": ("acceptances",),
                 "failed-upgrades": ("failures",),
                 "stage3-import": ("imports",)}
    for kind, keys in family_of.items():
        q = make_quarter(s1.split_seed("tune", 5), size="sample", kind=kind)
        assert any(sum(len(ev[k]) for ev in q["days"]) > 0 for k in keys), \
            f"no events for family of {kind}"

    # One medium-size no-service simulation: every event family, policy validates, loss finite.
    q = make_quarter(s1.split_seed("tune", 7), size="medium", kind="amend-withdraw")
    o = Oracle(q)
    counts = {"deployments": len(o.deployments), "days": len(q["days"])}
    for k in _NEW_KEYS:
        counts[k] = sum(len(ev[k]) for ev in q["days"])
    for events in q["days"]:
        d = events["day"]
        o.day = d
        for r in events["releases"]:
            o.add_release(r)
        for a in events["advisories"]:
            o.add_advisory(a)
        for aid in events["exploited"]:
            o.exploit(aid, d)
        for row in events["amendments"]:
            aid = row["advisory_id"]
            o.amend(aid, d, {k: v for k, v in row.items() if k != "advisory_id"})
        for row in events["withdrawals"]:
            o.withdraw(row["advisory_id"], d)
        for row in events["late_exploited"]:
            o.exploit_since(row["advisory_id"], d, row["since"])
        for y in events["yanks"]:
            o.yank(y)
        for f in events["freezes"]:
            o.freeze(f)
        for c in events["changes"]:
            o.change(c["deployment_id"], {"day": d, **{
                k: v for k, v in c.items() if k != "deployment_id"}}, d)
        o.deploys(events["deploys"])
        o.report_changes(d)
        for row in events["acceptances"]:
            o.accept(row, d)
        counts["accepted_exposure_days"] = counts.get("accepted_exposure_days", 0) + sum(
            1 for d0 in o.deployments for a in o.holding(o.truth[d0])
            if o.accepted_until(d0, a, d) is not None)
        plan = o.starting_policy(events["slots"])
        assert o.validate(plan, events["slots"], d) is None, f"invalid plan day {d}"
        o.carry(plan)
        o.finish_day(d)
        for row in events["late_scans"]:
            dep = row["deployment_id"]
            o.scan(dep, row["later_day"], dict(o.truth[dep]), told=False)
            o.scan(dep, row["day"], row["packages"], told=False)
            o.restore_reported(dep)
        if d % 7 == 0:
            o.snap(d)
    assert o.loss > 0 and math.isfinite(o.loss)
    assert o.ends and any(o.ends.values()), "no as_of snapshot"
    day = sorted(o.ends)[len(o.ends) // 2]
    rows, dends = o.known_snap(day, day)
    assert isinstance(rows, list) and isinstance(dends, dict) \
        and all(d in dends for d in o.deployments)
    assert o.summary()["day"] == o.accepted

    # compare / verdict logic is inherited unchanged.
    base = [{"id": f"c{i}", "kind": "acceptances", "broken": None,
             "candidate_loss": 100 - i, "start_loss": 100, "slowest_seconds": 0.1}
            for i in range(6)]
    result = compare(base)
    assert result["verdict"] in ("BETTER", "NOT BETTER")

    counts["starting_policy_loss"] = o.loss
    counts["via_nonempty"] = sum(1 for r in o.shown() if r["via"])
    counts["accepted_rows"] = sum(1 for r in o.shown() if r["accepted_until"] is not None)
    counts["sample_event_counts"] = gen
    elapsed = round(time.monotonic() - t0, 3)
    print(json.dumps({"self_test": "PASS", "runtime_seconds": elapsed,
                      "bounds": {"max_replay_days": Oracle.MAX_REPLAY_DAYS,
                                 "max_holding_scan": Oracle.MAX_HOLDING_SCAN,
                                 "max_closing_budget": s3.Oracle.closing.__doc__ and 12},
                      "medium_counts": counts}, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_subparsers(dest="mode", required=True)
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
        print(f"quarter {q['id']} ({args.size}, {args.kind}) -> {path}")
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
            q = make_quarter(s1.split_seed(f"stage2-{args.split}", i), size=args.size, kind=kind)
            q["id"] = f"{kind}-{args.split}-{i}"
            entry = play(q, args.base_url)
            entries.append(entry)
            print(f"{q['id']}: " + ("BROKEN " + str(entry["broken"]) if entry["broken"]
                   else f"loss {entry['candidate_loss']} vs start {entry['start_loss']}"))
        result = compare(entries)
        report = {"split": args.split, "size": args.size, "n": args.n,
                  "comparison": result}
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
