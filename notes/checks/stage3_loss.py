#!/usr/bin/env python3
"""Stage 3 quarter-loss scorer and paired comparison tool.

Built from the stated measure in stage-3.md, independently of the implementation and of the
supplied grader's held quarters. It extends the Stage 2 scorer with requirements on releases,
`via` on exposures, rule 3's requirement sentence, rule 4's coordinated minimal upgrade sets,
and reads of the past through `as_of`. Packages keep their ecosystems, slots are counted as in
Stage 2, yanked releases and freezes still apply, and a deployment's upgrades are carried
together.

Commands (same shape as `stage2_loss.py`):
    python notes/checks/stage3_loss.py self-test
    python notes/checks/stage3_loss.py gen --seed 7 --kind requires --size full --out q.json
    python notes/checks/stage3_loss.py play --base-url http://127.0.0.1:8080 --quarter q.json --out p.json
    python notes/checks/stage3_loss.py compare --plays p1.json p2.json --out c.json
    python notes/checks/stage3_loss.py run-set --base-url http://127.0.0.1:8080 \
        --split validation --size full --n 6 --out r.json

Splits: `tune`, `validation` (separate from tuning inputs) and `heldout` (run once after the code
is frozen, reported as an aggregate only). Seeds derive from the split name and case index, so
every compared revision sees exactly the same inputs.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import pathlib
import statistics
import sys

import stage1_loss as s1
import stage2_loss as s2

@functools.lru_cache(maxsize=200000)
def _cached_order(ecosystem: str, text: str) -> tuple:
    return order(ecosystem, text)


def _inside(ecosystem: str, v: str, ranges: list) -> bool:
    at = _cached_order(ecosystem, v)
    for r in ranges:
        lo, hi = r.get("introduced"), r.get("fixed")
        if (lo is None or at >= _cached_order(ecosystem, lo)) and \
                (hi is None or at < _cached_order(ecosystem, hi)):
            return True
    return False

ECOSYSTEMS = s2.ECOSYSTEMS
KINDS = (*s2.KINDS, "requires", "requires-shared", "requires-staggered")
LIMITS = s1.LIMITS
RESET_TIMEOUT = s1.RESET_TIMEOUT
REQUEST_TIMEOUT = s1.REQUEST_TIMEOUT

# The four orders are re-stated here from the Stage 2 Versions section. They are deliberately
# independent of the grader's world_2.py; the same examples are checked in `self_test`.
_NUM = r"(?:0|[1-9][0-9]{0,8})"
_WREN = __import__("re").compile(
    rf"({_NUM})\.({_NUM})\.({_NUM})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z")
_HERON = __import__("re").compile(
    rf"(?:({_NUM})!)?({_NUM}(?:\.{_NUM}){{0,4}})(?:(a|b|rc)({_NUM})|\.(post|dev)({_NUM}))?\Z")
_CRANE = __import__("re").compile(rf"(?:({_NUM}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?\Z")
_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}
_re = __import__("re")


def _part(text: str) -> tuple:
    def w(char: str) -> int:
        return {"~": -1, ".": 300, "+": 301}.get(char, ord(char))
    runs = []
    for letters, digits in _re.findall(r"([^0-9]*)([0-9]*)", text):
        if letters or digits:
            runs.append(((*map(w, letters), 0), int(digits or 0)))
    return (*runs, ((0,), 0))


def order(ecosystem: str, text: str) -> tuple:
    if ecosystem not in ECOSYSTEMS or not isinstance(text, str) or not text.isascii() \
            or len(text) > 64:
        raise ValueError(f"not a {ecosystem} version: {text!r}")
    if ecosystem == "plain":
        return s1.version(text)
    if ecosystem == "wren":
        found = _WREN.fullmatch(text)
        if not found:
            raise ValueError(f"not a wren version: {text!r}")
        core = tuple(int(n) for n in found.group(1, 2, 3))
        pre = found.group(4)
        if pre is None:
            return core, 1, ()
        ids = []
        for identifier in pre.split("."):
            if identifier.isdigit():
                if not _re.fullmatch(_NUM, identifier):
                    raise ValueError(f"not a wren version: {text!r}")
                ids.append((1, int(identifier)))
            else:
                ids.append((0, identifier))
        return core, 0, tuple(ids)
    if ecosystem == "heron":
        found = _HERON.fullmatch(text)
        if not found:
            raise ValueError(f"not a heron version: {text!r}")
        epoch, release, pre, pre_n, other, other_n = found.groups()
        numbers = [int(p) for p in release.split(".")]
        while numbers and numbers[-1] == 0:
            numbers.pop()
        kind, n = (pre, pre_n) if pre else (other, other_n)
        return int(epoch or 0), tuple(numbers), _RANK[kind], int(n or 0)
    found = _CRANE.fullmatch(text)
    if not found or _re.search(r"[0-9]{10}", text):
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


def keyof(row: dict) -> str:
    return f"{row.get('ecosystem', 'plain')}/{row['package']}"


def eco_of(key: str) -> str:
    return key.split("/", 1)[0]


# --- generator -------------------------------------------------------------------------

def spell(seed: int, ecosystem: str, version: str, kind: str) -> str:
    """A deterministic, spec-valid spelling of a plain version in an ecosystem. Decorations
    (+build, epoch 0, revision 0) are *the same version*, so order and containment are kept."""
    if ecosystem == "plain":
        return version
    h = int.from_bytes(hashlib.sha256(f"s2:{seed}:{ecosystem}:{version}".encode()).digest()[:1],
                       "big")
    emphatic = 4 if kind in ("ecosystem-orders", "yanks-freezes") else 2
    if ecosystem == "wren":
        return version + f"+b{h % 9 + 1}" if h % 10 < emphatic else version
    if ecosystem == "heron":
        return f"0!{version}" if h % 10 < emphatic else version
    return f"0:{version}-1" if h % 10 < emphatic else f"{version}-1"


def fullname(base: str) -> tuple[str, str, str]:
    """The same package name appears in four ecosystems: p000..p003 -> lib000 in each."""
    i = int(base[1:])
    ecosystem, package = ECOSYSTEMS[i % 4], f"lib{i // 4:03}"
    return ecosystem, package, f"{ecosystem}/{package}"


def _add_bundles(q: dict, seed: int, kind: str) -> None:
    """A mid-period bundle wave: a library and two clients whose compatible fix needs the
    clients upgraded together. Shared profiles give the cohort one window, staggered profiles
    a staggered one."""
    rng = s1.stream(seed, "stage3-bundles")
    # A deployment may still reference a late release row. Swapping such a row out for the
    # bundle wave makes that deployment's next scan 409 unknown_release, so keep every
    # (package, version) the fleet installs and only swap rows nothing references.
    referenced = set()
    for _dep, packages in q.get("initial", {}).items():
        for key, version in packages.items():
            if version is not None:
                referenced.add((key, order(eco_of(key), version)))
    for events in q["days"]:
        for row in events["deploys"]:
            for key, version in row["packages"].items():
                if version is not None:
                    referenced.add((key, order(eco_of(key), version)))
    # Stay inside the stated volume: swap eight late, unreferenced releases for the wave.
    removed = 0
    for events in reversed(q["days"]):
        for i in range(len(events["releases"]) - 1, -1, -1):
            if removed >= 8:
                break
            row = events["releases"][i]
            key = keyof(row)
            if (key, order(eco_of(key), row["version"])) in referenced:
                continue
            del events["releases"][i]
            removed += 1
        if removed >= 8:
            break
    for events in reversed(q["days"]):
        if events["advisories"]:
            events["advisories"].pop()
            break
    keys = sorted({keyof(r) for events in q["days"] for r in events["releases"]})
    wren = [key for key in keys if eco_of(key) == "wren"][:3]
    if len(wren) < 3 or not q["days"]:
        return
    lib, api, worker = [k.split("/", 1)[1] for k in wren]
    day = min(30, len(q["days"]) - 2)
    events = q["days"][day]

    def add_release(package: str, version: str, requires: list) -> None:
        # A release of the same version (not merely the same text; wren build metadata is
        # ignored, stage-2 "Versions") must not be posted twice: the service rightly
        # refuses the second as already_released. Skip the bundle row when the version
        # was already released by the bundle day; drop a later base row when the bundle
        # release supersedes it.
        for other in q["days"]:
            for row in list(other["releases"]):
                if row.get("ecosystem") != "wren" or row["package"] != package \
                        or not same("wren", row["version"], version):
                    continue
                if other["day"] <= day:
                    return
                other["releases"].remove(row)
        events["releases"].append({"ecosystem": "wren", "package": package,
                                   "version": version, "day": day, "requires": requires})

    for package in (lib, api, worker):
        add_release(package, "1.0.0", [])
    add_release(lib, "1.1.0", [])
    add_release(api, "2.0.0", [{"package": lib, "range": {"introduced": "1.1.0", "fixed": None}}])
    add_release(worker, "2.0.0",
                [{"package": lib, "range": {"introduced": "1.1.0", "fixed": "9.9.9"}}])
    aid = f"S3B-{seed % 100000}"
    events["advisories"].append({"advisory_id": aid, "ecosystem": "wren", "package": lib,
                                 "ranges": [{"introduced": None, "fixed": "1.1.0"}],
                                 "severity": 90, "likelihood": 500, "day": day})
    fleet = sorted(q["reset"]["deployments"], key=lambda d: d["deployment_id"])
    for i, dep in enumerate(fleet[: max(1, len(fleet) // 5)]):
        window = day % 7 if kind == "requires-shared" else (day + i) % 7
        dep["windows"] = sorted({window, (window + 3) % 7})
        events["deploys"].append({
            "deployment_id": dep["deployment_id"],
            "packages": {f"wren/{lib}": "1.0.0", f"wren/{api}": "1.0.0",
                         f"wren/{worker}": "1.0.0"}})


def make_quarter(seed: int, *, size: str = "full", kind: str = "mixed") -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    base_kind = kind if kind in s2.KINDS else "mixed"
    q = s2.make_quarter(seed, size=size, kind=base_kind)
    rng = s1.stream(seed, "stage3-requires")
    keys = sorted({keyof(r) for events in q["days"] for r in events["releases"]})
    wants: dict[str, list] = {}
    for index, key in enumerate(keys):
        eco = eco_of(key)
        peers = [k for k in keys[:index] if eco_of(k) == eco]
        count = 0 if rng.random() < 0.5 or not peers else rng.randint(1, min(3, len(peers)))
        edges = []
        for dep in rng.sample(peers, count):
            low = "1.0.0" if rng.random() < 0.5 else None
            high = "9.9.9" if rng.random() < 0.6 else None
            edges.append((dep, {
                "introduced": spell(seed, eco, low, kind) if low else None,
                "fixed": spell(seed, eco, high, kind) if high else None}))
        wants[key] = edges
    for events in q["days"]:
        for row in events["releases"]:
            key = keyof(row)
            row["requires"] = [{"package": dep.split("/", 1)[1], "range": wanted}
                               for dep, wanted in wants.get(key, ())]
    # Keep (day, version): the requirement closure may only install a version released on or
    # before the scan that reports it. A later version would make that scan 409 unknown_release
    # (§8 of stage-1.md), so such generated quarters are not valid inputs.
    history: dict[str, list[tuple[int, str]]] = {}
    for events in q["days"]:
        for row in events["releases"]:
            history.setdefault(keyof(row), []).append((events["day"], row["version"]))

    def closure(packages: dict, day: int) -> dict:
        out = dict(packages)
        for _ in range(5):
            added = False
            for key, _v in list(out.items()):
                for dep, wanted in wants.get(key, ()):
                    if dep in out:
                        continue
                    fits = [rv for rd, rv in history.get(dep, ())
                            if rd <= day and inside(eco_of(dep), rv, [wanted])]
                    if fits:
                        out[dep] = fits[-1]
                        added = True
            if not added or len(out) >= LIMITS["packages_per_deployment"]:
                break
        return dict(sorted(out.items())) if len(out) <= LIMITS["packages_per_deployment"] \
            else dict(packages)

    q["initial"] = {dep: closure(packages, 0) for dep, packages in q["initial"].items()}
    for events in q["days"]:
        for row in events["deploys"]:
            if None not in row["packages"].values():
                row["packages"] = closure(row["packages"], events["day"])
    if kind in ("requires-shared", "requires-staggered"):
        _add_bundles(q, seed, kind)
    q["kind"] = kind
    return q


def _stage2_make_quarter_unused(seed: int, *, size: str = "full", kind: str = "mixed") -> dict:
    rng = s1.stream(seed, "stage2-events")

    # Rewrite every package into an ecosystem, spreading the same names over four ecosystems.
    for events in q["days"]:
        for row in events["releases"]:
            eco, pkg, _ = fullname(row["package"])
            row["ecosystem"], row["package"] = eco, pkg
            row["version"] = spell(seed, eco, row["version"], kind)
        for row in events["advisories"]:
            eco, pkg, _ = fullname(row["package"])
            row["ecosystem"], row["package"] = eco, pkg
            for bound in row["ranges"]:
                for side in ("introduced", "fixed"):
                    if bound.get(side) is not None:
                        bound[side] = spell(seed, eco, bound[side], kind)
        events["slots"] = events["slots"] // 2
        events["yanks"], events["freezes"] = [], []
    initial = {}
    for dep, packages in q["initial"].items():
        initial[dep] = {fullname(p)[2]: spell(seed, fullname(p)[0], v, kind)
                        for p, v in packages.items()}
    q["initial"] = initial
    for events in q["days"]:
        for row in events["deploys"]:
            row["packages"] = {fullname(p)[2]: (spell(seed, fullname(p)[0], v, kind)
                                                 if v is not None else None)
                               for p, v in row["packages"].items()}

    # History of what was released, by (ecosystem/package) key, as (day, version) in release
    # order. The day is needed so a yank never targets a version released after its own day.
    history: dict[str, list[tuple[int, str]]] = {}
    for events in q["days"]:
        for row in events["releases"]:
            history.setdefault(keyof(row), []).append((events["day"], row["version"]))
    yanked: set[tuple[str, str]] = set()

    # Yanks and freezes land on mid-period days too. A yank may only name a version released on
    # or before its day (§ "Yanked releases": an unreleased version is 409 unknown_release), so
    # candidates are restricted to versions released by `day`. One newer released-so-far version
    # is deliberately left unyanked so a non-yanked closer remains for the starting policy.
    for events in q["days"]:
        day = events["day"]
        if day and kind in ("mixed", "yanks-freezes", "ecosystem-orders", "token-rotation") \
                and rng.random() < 0.3:
            available = {key: [v for rd, v in vs if rd <= day]
                         for key, vs in history.items()}
            choices = [key for key, versions in available.items() if len(versions) >= 2]
            if choices:
                key = rng.choice(choices)
                versions = available[key]
                pick = next((v for v in reversed(versions[:-1])
                             if (key, v) not in yanked), None)
                if pick is not None:
                    yanked.add((key, pick))
                    eco, package = key.split("/", 1)
                    events["yanks"].append({"ecosystem": eco, "package": package,
                                            "version": pick, "day": day})
        if kind in ("mixed", "yanks-freezes", "ecosystem-orders", "windows-change") \
                and rng.random() < 0.25:
            dep = rng.choice(q["reset"]["deployments"])
            start = day + rng.randint(0, 4)
            events["freezes"].append({
                "deployment_id": dep["deployment_id"], "from": start,
                "until": start + rng.randint(0, 6),
                "by": dep["team_id"] if rng.random() < 0.5 else "ops", "day": day})
    q["kind"] = kind
    return q


# --- oracle ----------------------------------------------------------------------------

class Oracle(s2.Oracle):
    def __init__(self, quarter: dict):
        self.quarter = quarter
        reset = quarter["reset"]
        self.deployments = {d["deployment_id"]: dict(d) for d in reset["deployments"]}
        self.settings = {d: [(0, row["criticality"], list(row["windows"]))]
                         for d, row in self.deployments.items()}
        self.truth = {d: dict(p) for d, p in quarter["initial"].items()}
        self.reported: dict[str, dict | None] = dict.fromkeys(self.deployments)
        self.scanned: dict[str, int | None] = dict.fromkeys(self.deployments)
        self.releases: dict[str, list[str]] = {}
        self.advisories: dict[str, dict] = {}
        self.by_package: dict[str, list[str]] = {}
        self.open: dict[str, dict[str, dict]] = {d: {} for d in self.deployments}
        self.began: dict[tuple[str, str], int] = {}
        self.yanked: dict[str, list[str]] = {}
        self.frozen: dict[str, list[tuple[int, int]]] = {}
        self.accepted = 0
        self.loss = 0
        self.day = 0
        self.wants: dict[str, list] = {}
        for events in quarter["days"]:
            for row in events["releases"]:
                key = keyof(row)
                eco = eco_of(key)
                self.wants.setdefault(key, []).append((
                    row["version"],
                    [(f"{eco}/{r['package']}", r["range"]) for r in row.get("requires", ())]))
        self.ends: dict[int, list] = {}
        self.dends: dict[int, dict] = {}
        self.known: dict = {}

    def needs(self, key: str, v: str) -> list:
        """What the release of `key` that `v` is the same version as requires."""
        if (key, v) not in self.known:
            self.known[(key, v)] = next((wanted for made, wanted in self.wants.get(key, ())
                                         if same(eco_of(key), made, v)), [])
        return self.known[(key, v)]

    def tops(self, running: dict) -> dict:
        """Top-level packages reaching each package, following requirements between the
        packages a deployment runs. Identical logic to the Stage 3 'Top-level packages' text."""
        edges = {key: [dep for dep, _ in self.needs(key, v) if dep in running]
                 for key, v in running.items()}
        required = {dep for found in edges.values() for dep in found}
        via = {key: set() for key in running}
        for top in sorted(set(running) - required):
            seen, stack = set(), [top]
            while stack:
                key = stack.pop()
                if key not in seen:
                    seen.add(key)
                    # `via` names the top-level package from which `key` is reached,
                    # not the intermediate node currently visited (§ "Top-level packages").
                    via[key].add(top.split("/", 1)[1])
                    stack.extend(edges[key])
        return {key: sorted(names) for key, names in via.items()}

    def broken(self, deployment_id: str, upgrades: list) -> tuple | None:
        """The first broken requirement on or of an upgraded package after a deployment's
        upgrades are carried out together, or None."""
        running = dict(self.reported[deployment_id] or {})
        moved = set()
        for upgrade in upgrades:
            if upgrade["deployment_id"] == deployment_id:
                running[keyof(upgrade)] = upgrade["version"]
                moved.add(keyof(upgrade))
        for key, v in running.items():
            for dep, wanted in self.needs(key, v):
                there = running.get(dep)
                if (key in moved or dep in moved) and \
                        (there is None or not _inside(eco_of(dep), there, [wanted])):
                    return key, v, dep, wanted, there
        return None

    def conflict(self, upgrades: list) -> str | None:
        for deployment_id in sorted({u["deployment_id"] for u in upgrades}):
            problem = self.broken(deployment_id, upgrades)
            if problem:
                return (f"{deployment_id}: {problem[0]} {problem[1]} requires {problem[2]} "
                        f"in {problem[3]}, which would run {problem[4]}")
        return None

    def newer(self, deployment_id: str, key: str, done: set) -> list:
        eco = eco_of(key)
        current = (self.reported[deployment_id] or {}).get(key)
        if current is None or (deployment_id, key) in done:
            return []
        candidates = [v for v in self.releases.get(key, ())
                      if _cached_order(eco, v) > _cached_order(eco, current)
                      and not any(_cached_order(eco, v) == _cached_order(eco, y)
                                  for y in self.yanked.get(key, ()))]
        return candidates[:4]

    def closing(self, upgrades: list, slots: int, done: set, deployment_id: str,
                targets: list, key: str) -> list | None:
        """A minimal set of upgrades of one deployment that rule 3 allows to join `upgrades`
        together and that moves `key` to a closing target, or None. A bounded search keeps the
        full-volume self-test tractable; both the policy and the validator use this same method,
        so their judgments stay consistent."""
        seen: set = set()
        budget = [12]

        def search(chosen: dict) -> list | None:
            if budget[0] <= 0:
                return None
            budget[0] -= 1
            if frozenset(chosen.items()) in seen:
                return None
            seen.add(frozenset(chosen.items()))
            extra = [{"deployment_id": deployment_id, "ecosystem": eco_of(k),
                      "package": k.split("/", 1)[1], "version": v} for k, v in chosen.items()]
            if self.cost(upgrades + extra) > slots:
                return None
            if self.broken(deployment_id, upgrades + extra) is None:
                return extra
            problem = self.broken(deployment_id, upgrades + extra)
            holder, _v, dep, wanted, _there = problem
            options = [(dep, v) for v in self.newer(deployment_id, dep, done)
                       if dep not in chosen and _inside(eco_of(dep), v, [wanted])]
            options += [(holder, v) for v in self.newer(deployment_id, holder, done)
                        if holder not in chosen]
            for package, v in options:
                found = search({**chosen, package: v})
                if found:
                    return found
            return None

        for target in targets[:3]:
            found = search({key: target})
            if found:
                return found
        return None

    def windowed(self, dep: str, day: int) -> bool:
        return super().windowed(dep, day) and not any(
            start <= day <= until for start, until in self.frozen.get(dep, ()))

    def holding(self, packages: dict | None) -> dict:
        found = {}
        for key, v in (packages or {}).items():
            eco = eco_of(key)
            for aid in self.by_package.get(key, ()):
                if inside(eco, v, self.advisories[aid]["ranges"]):
                    found[aid] = (key, v)
        return found

    def told(self, dep: str) -> None:
        holding = self.holding(self.reported[dep])
        held = self.open[dep]
        for aid in [a for a in held if a not in holding]:
            del held[aid]
        for aid, (key, v) in holding.items():
            eco, package = key.split("/", 1)
            if aid in held:
                held[aid].update(ecosystem=eco, package=package, version=v)
            else:
                held[aid] = {"ecosystem": eco, "package": package, "version": v,
                             "opened_day": self.day}

    def shown(self) -> list[dict]:
        rows = []
        via: dict[str, dict] = {}
        for d, a, e in sorted(self.pairs()):
            if d not in via:
                via[d] = self.tops(self.reported[d] or {})
            adv = self.advisories[a]
            due = s1.fix_by(e["opened_day"], adv["severity"])
            rows.append({"deployment_id": d, "advisory_id": a,
                         "ecosystem": e["ecosystem"], "package": e["package"],
                         "version": e["version"],
                         "via": via[d].get(f"{e['ecosystem']}/{e['package']}", []),
                         "opened_day": e["opened_day"],
                         "fix_by": due, "exploited": adv["exploited_day"] is not None,
                         "overdue": self.accepted > due})
        return rows

    def risk(self, day: int, pairs) -> int:
        return sum(s1.weight(self.criticality(d, day), self.advisories[a]["severity"],
                             self.advisories[a]["exploited_day"], day, due)
                   for d, a, due in pairs)

    def add_release(self, row: dict) -> None:
        self.releases.setdefault(keyof(row), []).append(row["version"])

    def add_advisory(self, row: dict) -> None:
        aid = row["advisory_id"]
        self.advisories[aid] = {**row, "exploited_day": None}
        key = keyof(row)
        self.by_package.setdefault(key, []).append(aid)
        for dep, packages in self.reported.items():
            if packages and key in packages:
                self.told(dep)

    def deploys(self, rows: list) -> None:
        for row in rows:
            running = self.truth[row["deployment_id"]]
            for key, v in row["packages"].items():
                if v is None:
                    running.pop(key, None)
                else:
                    running[key] = v

    def yank(self, row: dict) -> None:
        self.yanked.setdefault(keyof(row), []).append(row["version"])

    def freeze(self, row: dict) -> None:
        self.frozen.setdefault(row["deployment_id"], []).append((row["from"], row["until"]))

    def closers(self, aid: str, exposure: dict) -> list[str]:
        adv = self.advisories[aid]
        key = f"{exposure['ecosystem']}/{exposure['package']}"
        eco = eco_of(key)
        out = []
        for v in self.releases.get(key, ()):
            try:
                if order(eco, v) <= order(eco, exposure["version"]):
                    continue
                if inside(eco, v, adv["ranges"]):
                    continue
                if any(same(eco, v, y) for y in self.yanked.get(key, ())):
                    continue
                out.append(v)
            except ValueError:
                continue
        return out

    def cost(self, upgrades: list) -> int:
        grouped = {(u["ecosystem"], u["package"], order(eco_of(keyof(u)), u["version"]))
                   for u in upgrades if u.get("ecosystem") != "plain"}
        return len(grouped) + sum(u.get("ecosystem", "plain") == "plain" for u in upgrades)

    def starting_policy(self, slots: int) -> list[dict]:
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
        ranked.sort(key=lambda row: (row[0], row[1], row[2]))
        plan, done, cost = [], set(), 0
        for _, d, a, e, targets in ranked:
            key = f"{e['ecosystem']}/{e['package']}"
            if (d, key) in done:
                continue
            eco = e["ecosystem"]
            grouped = {(u["ecosystem"], u["package"], order(u["ecosystem"], u["version"]))
                       for u in plan if u["ecosystem"] != "plain"}
            chosen = None
            for target in targets:               # oldest version that fits the slot budget
                inc = 0 if (eco != "plain" and (eco, e["package"],
                                                order(eco, target)) in grouped) else 1
                if cost + inc <= slots:
                    chosen, inc_done = target, inc
                    break
            if chosen is None:
                continue
            plan.append({"deployment_id": d, "ecosystem": eco, "package": e["package"],
                         "version": chosen})
            done.add((d, key))
            cost += inc_done
        return plan

    def validate(self, upgrades, slots: int, day: int) -> str | None:
        if not isinstance(upgrades, list):
            return "upgrades is not a list"
        if self.cost(upgrades) > slots:
            return f"upgrades take {self.cost(upgrades)} slots, above {slots}"
        done = set()
        for u in upgrades:
            keys = {"deployment_id", "ecosystem", "package", "version"}
            if not isinstance(u, dict) or not keys <= set(u) or \
                    not all(isinstance(u[k], str) for k in keys):
                return f"not an upgrade: {u!r}"
            d, eco, pkg, v = (u["deployment_id"], u["ecosystem"], u["package"], u["version"])
            key = f"{eco}/{pkg}"
            if eco not in ECOSYSTEMS:
                return f"unknown ecosystem {eco}"
            if d not in self.deployments:
                return f"no deployment {d}"
            if not self.windowed(d, day):
                return f"{d} outside windows or frozen on day {day}"
            running = (self.reported[d] or {}).get(key)
            if running is None:
                return f"{d} does not run {eco}/{pkg}"
            try:
                if not any(same(eco, v, r) for r in self.releases.get(key, ())):
                    return f"{key} {v} is not a released version"
                if order(eco, v) <= order(eco, running):
                    return f"{key} {v} is not newer than {running}"
                if any(same(eco, v, y) for y in self.yanked.get(key, ())):
                    return f"{key} {v} is yanked"
            except ValueError as exc:
                return f"bad version in upgrade: {exc}"
            if (d, key) in done:
                return f"{d} {key} upgraded twice"
            done.add((d, key))
        if self.cost(upgrades) < slots:
            used = self.cost(upgrades)
            for d, a, e in self.pairs():
                key = f"{e['ecosystem']}/{e['package']}"
                if (d, key) in done or not self.windowed(d, day):
                    continue
                if self.closers(a, e) and used + 1 <= slots:
                    return f"slots left unused while {d}/{a} could close"
        return None

    def carry(self, upgrades: list) -> None:
        for u in upgrades:
            self.truth[u["deployment_id"]][f"{u['ecosystem']}/{u['package']}"] = u["version"]

    def finish_day(self, day: int) -> None:
        held = [(d, a) for d in self.truth for a in self.holding(self.truth[d])]
        held_set = set(held)
        for pair in [p for p in self.began if p not in held_set]:
            del self.began[pair]
        for pair in held:
            self.began.setdefault(pair, day)
        self.loss += self.risk(day, [(d, a, s1.fix_by(self.began[(d, a)],
                                                      self.advisories[a]["severity"]))
                                     for d, a in held])
        self.accepted = max(self.accepted, day)

    def validate(self, upgrades, slots: int, day: int) -> str | None:
        """Stage 3 rules 3 and 4: validate the plan directly, including requirement closure
        and coordinated closing sets. The Stage 2 single-upgrade rule 4 is replaced, not kept."""
        if not isinstance(upgrades, list):
            return "upgrades is not a list"
        if self.cost(upgrades) > slots:
            return f"upgrades take {self.cost(upgrades)} slots, above {slots}"
        done = set()
        for u in upgrades:
            keys = {"deployment_id", "ecosystem", "package", "version"}
            if not isinstance(u, dict) or not keys <= set(u) or \
                    not all(isinstance(u[k], str) for k in keys):
                return f"not an upgrade: {u!r}"
            d, eco, pkg, v = u["deployment_id"], u["ecosystem"], u["package"], u["version"]
            key = f"{eco}/{pkg}"
            if eco not in ECOSYSTEMS:
                return f"unknown ecosystem {eco}"
            if d not in self.deployments:
                return f"no deployment {d}"
            if not self.windowed(d, day):
                return f"{d} outside windows or frozen on day {day}"
            running = (self.reported[d] or {}).get(key)
            if running is None:
                return f"{d} does not run {key}"
            try:
                if not any(same(eco, v, r) for r in self.releases.get(key, ())):
                    return f"{key} {v} is not a released version"
                if order(eco, v) <= order(eco, running):
                    return f"{key} {v} is not newer than {running}"
                if any(same(eco, v, y) for y in self.yanked.get(key, ())):
                    return f"{key} {v} is yanked"
            except ValueError as exc:
                return f"bad version in upgrade: {exc}"
            if (d, key) in done:
                return f"{d} {key} upgraded twice"
            done.add((d, key))
        problem = self.conflict(upgrades)
        if problem:
            return problem
        if self.cost(upgrades) < slots and len(upgrades) < 10:
            checked = 0
            for d, a, e in self.pairs():
                key = f"{e['ecosystem']}/{e['package']}"
                if (d, key) in done or not self.windowed(d, day):
                    continue
                targets = self.closers(a, e)
                if not targets:
                    continue
                checked += 1
                if checked > 40:
                    break
                if self.closing(upgrades, slots, done, d, targets, key) is not None:
                    return f"slots left unused while a coordinated set could close {d}/{a}"
        return None

    def starting_policy(self, slots: int) -> list[dict]:
        """Stage 3's starting policy: single additions with a re-walk, then a minimal
        coordinated set for the first exposure nothing single can close."""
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
        plan, done, cost = [], set(), 0
        for _round in range(6):          # walk again after any addition, as the policy says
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
                    chosen, inc_done = None, 0
                    for target in targets:
                        inc = 0 if (eco != "plain" and
                                    (eco, e["package"], order(eco, target)) in grouped) else 1
                        if cost + inc <= slots:
                            cand = {"deployment_id": d, "ecosystem": eco,
                                    "package": e["package"], "version": target}
                            if self.broken(d, plan + [cand]) is None:
                                chosen, inc_done = cand, inc
                                break
                    if chosen is not None:
                        plan.append(chosen)
                        done.add((d, key))
                        cost += inc_done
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
        return plan

    def snap(self, day: int) -> None:
        """Snapshot what the service was told by the end of `day`, for `as_of` reads."""
        self.ends[day] = self.shown()
        for row in self.ends[day]:
            exploited_day = self.advisories[row["advisory_id"]]["exploited_day"]
            row["exploited"] = exploited_day is not None and exploited_day <= day
            row["overdue"] = day > row["fix_by"]
        self.dends[day] = {}
        for d in self.deployments:
            criticality, windows = None, []
            for cd, c, w in sorted(self.settings.get(d, ())):
                if cd <= day:
                    criticality, windows = c, list(w)
            self.dends[day][d] = {
                "deployment_id": d, "criticality": criticality, "windows": windows,
                "packages": _records(self.reported.get(d) or {}),
                "last_scan_day": self.scanned.get(d)}

    def summary(self) -> dict:
        rows = self.shown()
        return {"day": self.accepted, "open_exposures": len(rows),
                "overdue": sum(r["overdue"] for r in rows),
                "exploited_open": sum(r["exploited"] for r in rows),
                "risk": self.risk(self.accepted,
                                  [(r["deployment_id"], r["advisory_id"], r["fix_by"])
                                   for r in rows])}


# --- service client ---------------------------------------------------------------------

Svc = s1.Svc
Broken = s1.Broken
_expect = s1._expect


def _records(packages: dict) -> list[dict]:
    return [{"ecosystem": key.split("/", 1)[0], "package": key.split("/", 1)[1], "version": v}
            for key, v in sorted(packages.items()) if v is not None]


def play(quarter: dict, base_url: str, *, audit: bool = True) -> dict:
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
             "candidate_loss": None, "start_loss": None}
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
                body2 = {"day": d, **{k: v for k, v in change.items() if k != "deployment_id"}}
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
            status, body, _ = svc.post("ops", "/plans", {"day": d, "slots": events["slots"]})
            _expect(status, 201, f"day {d} plan", body)
            plan = body.get("plan") if isinstance(body, dict) else None
            upgrades = plan.get("upgrades") if isinstance(plan, dict) else None
            problem = live.validate(upgrades, events["slots"], d)
            if problem:
                raise Broken(f"day {d}: {problem}")
            live.carry(upgrades)
            baseline.carry(baseline.starting_policy(events["slots"]))
            live.finish_day(d); baseline.finish_day(d)
            live.snap(d)
            if audit and d % 7 == 0:
                _audit(svc, live)
        if audit:
            played = list(range(len(quarter["days"])))
            for day in sorted({*played[:1], *played[::7], *played[-2:-1]}):
                past(svc, live, day)
    except Broken as exc:
        entry["broken"] = str(exc)[:300]
    except Exception as exc:
        entry["broken"] = f"{type(exc).__name__}: {exc}"[:300]
    entry.update(calls=svc.calls, slowest_seconds=round(svc.slowest, 3),
                 candidate_loss=None if entry["broken"] else live.loss,
                 start_loss=baseline.loss,
                 score=None if entry["broken"] else s1.quarter_score(live.loss, baseline.loss))
    return entry


FIELDS = ("deployment_id", "advisory_id", "ecosystem", "package", "version",
          "opened_day", "fix_by", "exploited", "overdue")
# Stage 3 exposures always carry `via`, and Oracle.shown() returns it; project both sides
# to the same fields or the comparison always fails.
AUDIT_FIELDS = (*FIELDS, "via")


def _audit(svc, oracle: Oracle) -> None:
    status, body, _ = svc.get("ops", "/summary")
    _expect(status, 200, "summary", body)
    want = oracle.summary()
    for k, v in want.items():
        if body.get(k) != v:
            raise Broken(f"summary {k}: service {body.get(k)!r}, oracle {v!r}")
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
        rows += [{k: row.get(k) for k in AUDIT_FIELDS} for row in page]
        if not body.get("has_more"):
            break
        if not page:
            raise Broken("has_more with no rows")
        after = f"{page[-1]['deployment_id']}/{page[-1]['advisory_id']}"
    if rows != oracle.shown():
        raise Broken(f"exposures differ: service {rows[:2]}, oracle {oracle.shown()[:2]}")
    for ecosystem in ECOSYSTEMS:
        # The service returns up to `limit` rows per page (default 100, max 500). Compare the
        # whole filtered list, paginating with `after` when an ecosystem has more than one page;
        # the old [:50] slice wrongly assumed the limit=500 page contained only 50 rows.
        rows_e, after = [], None
        while True:
            params = {"ecosystem": ecosystem, "limit": 500}
            if after:
                params["after"] = after
            status, body, _ = svc.get("ops", "/exposures", params=params)
            _expect(status, 200, f"exposures filter {ecosystem}", body)
            page = body["exposures"]
            rows_e += [{k: row.get(k) for k in AUDIT_FIELDS} for row in page]
            if not body.get("has_more"):
                break
            if not page:
                raise Broken(f"exposures filter {ecosystem}: has_more with no rows")
            after = f"{page[-1]['deployment_id']}/{page[-1]['advisory_id']}"
        expect = [r for r in oracle.shown() if r["ecosystem"] == ecosystem]
        if rows_e != expect:
            raise Broken(f"exposures filter {ecosystem}: {rows_e[:1]} != {expect[:1]}")


EXP_FIELDS = (*FIELDS, "via")


def past(svc, oracle: Oracle, day: int) -> None:
    """Compare the service's `as_of` reads of exposures, summary and deployments with what
    the oracle was told by the end of `day`."""
    rows, after = [], None
    while True:
        params = {"as_of": day, "limit": 500}
        if after:
            params["after"] = after
        status, body, _ = svc.get("ops", "/exposures", params)
        _expect(status, 200, f"as_of {day} exposures", body)
        page = body["exposures"]
        rows += [{k: row.get(k, "(missing)") for k in EXP_FIELDS} for row in page]
        if not body.get("has_more"):
            break
        if not page:
            raise Broken(f"as_of {day}: has_more with no rows")
        after = f"{page[-1]['deployment_id']}/{page[-1]['advisory_id']}"
    want = [{k: row.get(k) for k in EXP_FIELDS} for row in oracle.ends[day]]
    if rows != want:
        raise Broken(f"as_of {day}: exposures differ ({len(rows)} listed, {len(want)} open); "
                     f"listed but not open {[r for r in rows if r not in want][:2]}")
    want_rows = oracle.ends[day]
    pairs = [(r["deployment_id"], r["advisory_id"], r["fix_by"]) for r in want_rows]
    expect = {"day": day, "open_exposures": len(want_rows),
              "overdue": sum(r["overdue"] for r in want_rows),
              "exploited_open": sum(r["exploited"] for r in want_rows),
              "risk": oracle.risk(day, pairs)}
    status, body, _ = svc.get("ops", "/summary", params={"as_of": day})
    _expect(status, 200, f"as_of {day} summary", body)
    for key, value in expect.items():
        if body.get(key) != value:
            raise Broken(f"as_of {day}: summary {key} {body.get(key)!r}, oracle {value!r}")
    for dep in sorted(oracle.deployments):
        status, body, _ = svc.get("ops", f"/deployments/{dep}", params={"as_of": day})
        _expect(status, 200, f"as_of {day} deployment {dep}", body)
        got = body.get("deployment") if isinstance(body, dict) else body
        for key, value in oracle.dends[day][dep].items():
            if not isinstance(got, dict) or got.get(key) != value:
                raise Broken(f"as_of {day}: deployment {dep} {key} "
                             f"{got.get(key) if isinstance(got, dict) else got!r}, oracle {value!r}")


compare = s1.compare


# --- commands --------------------------------------------------------------------------

def self_test() -> int:
    assert order("plain", "1.10.0") > order("plain", "1.9.0")
    assert order("wren", "2.0.0-rc.1") < order("wren", "2.0.0")
    assert order("wren", "1.4.0-1") > order("wren", "1.4.0-rc.2")
    assert order("wren", "1.4.0-rc.1") < order("wren", "1.4.0-rc.2")
    assert same("wren", "1.4.0+b7", "1.4.0")
    assert order("heron", "9.0") < order("heron", "1!0.1")
    assert order("heron", "3.1.dev0") < order("heron", "3.1a1") < order("heron", "3.1rc1") \
        < order("heron", "3.1") < order("heron", "3.1.post1")
    assert same("heron", "2.0", "2.0.0") and same("heron", "0!2.0", "2.0")
    assert order("crane", "1.0~rc1-1") < order("crane", "1.0-1") < order("crane", "1.0a-1") \
        < order("crane", "1.0.1-1") < order("crane", "1.0+dfsg.1-1")
    assert same("crane", "0:1.2", "1.2") and same("crane", "1.2", "1.2-0")
    assert order("crane", "2:0.9-1") > order("crane", "9.9-9")
    for eco, bad in (("plain", "01.0.0"), ("wren", "1.4.0-rc.01"),
                     ("heron", "2.0.0.0.0.0"), ("crane", "1234567890.1")):
        try:
            order(eco, bad)
            raise AssertionError(f"accepted bad {eco} version {bad}")
        except ValueError:
            pass
    try:
        order("heron", "1." + "9" * 63)
        raise AssertionError("accepted version longer than 64 characters")
    except ValueError:
        pass
    # Slot counting: three non-plain upgrades to one version cost one slot; plain cost three.
    o = Oracle({"reset": {"deployments": []}, "initial": {}, "days": []})
    grouped = [{"ecosystem": "heron", "package": "libz", "version": "2.0"} for _ in range(3)]
    assert o.cost(grouped) == 1
    assert o.cost([{"ecosystem": "plain", "package": "libz", "version": "2.0.0"}
                   for _ in range(3)]) == 3
    assert o.cost(grouped + [{"ecosystem": "crane", "package": "libz", "version": "2.0-1"}]) == 2
    # Generation at the full stated size is checked for every named kind (cheap). The full
    # simulation below runs on representative kinds; it is bounded for tractability.
    generated = {}
    for kind in KINDS:
        qg = make_quarter(s1.split_seed("tune", 3), size="full", kind=kind)
        assert len(qg["reset"]["deployments"]) == LIMITS["deployments"]
        assert len(qg["reset"]["teams"]) == LIMITS["teams"]
        assert len({keyof(r) for d in qg["days"] for r in d["releases"]}) <= LIMITS["packages"]
        assert sum(len(d["releases"]) for d in qg["days"]) <= LIMITS["releases"]
        assert sum(len(d["advisories"]) for d in qg["days"]) <= LIMITS["advisories"]
        assert len(qg["days"]) == LIMITS["days"]
        assert max(len(p) for p in qg["initial"].values()) <= LIMITS["packages_per_deployment"]
        generated[kind] = sum(len(r.get("requires", ())) for d in qg["days"]
                              for r in d["releases"])
    for kind in ("mixed", "requires", "yanks-freezes"):
        full = make_quarter(s1.split_seed("tune", 3), size="full", kind=kind)
        counts = {"deployments": len(full["reset"]["deployments"]),
                  "teams": len(full["reset"]["teams"]),
                  "packages": len({keyof(r) for d in full["days"] for r in d["releases"]}),
                  "releases": sum(len(d["releases"]) for d in full["days"]),
                  "advisories": sum(len(d["advisories"]) for d in full["days"]),
                  "days": len(full["days"]),
                  "yanks": sum(len(d["yanks"]) for d in full["days"]),
                  "freezes": sum(len(d["freezes"]) for d in full["days"])}
        assert counts["deployments"] == LIMITS["deployments"]
        assert counts["teams"] == LIMITS["teams"]
        assert counts["packages"] <= LIMITS["packages"]
        assert counts["releases"] <= LIMITS["releases"]
        assert counts["advisories"] <= LIMITS["advisories"]
        assert counts["days"] == LIMITS["days"]
        assert max(len(p) for p in full["initial"].values()) <= LIMITS["packages_per_deployment"]
        assert counts["yanks"] > 0 and counts["freezes"] > 0
        o = Oracle(full)
        for events in full["days"]:
            o.day = events["day"]
            for r in events["releases"]:
                o.add_release(r)
            for a in events["advisories"]:
                o.add_advisory(a)
            for aid in events["exploited"]:
                o.exploit(aid, events["day"])
            for y in events["yanks"]:
                o.yank(y)
            for f in events["freezes"]:
                o.freeze(f)
            for c in events["changes"]:
                o.change(c["deployment_id"], {"day": events["day"], **{
                    k: v for k, v in c.items() if k != "deployment_id"}}, events["day"])
            o.deploys(events["deploys"])
            o.report_changes(events["day"])
            plan = o.starting_policy(events["slots"])
            assert o.validate(plan, events["slots"], events["day"]) is None
            o.carry(plan)
            o.finish_day(events["day"])
            o.snap(events["day"])
        assert o.loss > 0 and math.isfinite(o.loss)
        counts["starting_policy_loss"] = o.loss
        counts["requires"] = sum(len(row.get("requires", ()))
                                 for events in full["days"] for row in events["releases"])
        counts["via_nonempty"] = sum(1 for row in o.shown() if row["via"])
        assert counts["requires"] > 0, f"no releases require anything in {kind}"
        assert counts["via_nonempty"] > 0, f"no exposure has a via in {kind}"
        assert o.ends and any(o.ends.values()), f"no as_of snapshot in {kind}"
    counts["generated_kinds"] = generated
    print(json.dumps({"self_test": "PASS", "full_size_counts": counts}, indent=2))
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
