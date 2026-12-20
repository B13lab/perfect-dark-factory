#!/usr/bin/env python3
"""Black-box checks for the Exposure service at Stage 4.

The 43 checks registered from `stage3_checks.CHECKS` carry the Stage 1/2/3 requirements that
continue to apply. The S4C* checks are derived from the words of `stage-4.md`. Nothing here
reads implementation source: checks send HTTP requests, inspect responses, inspect the rendered
browser page through `data-testid` selectors, and check file presence.

Usage:
    python notes/checks/stage4_checks.py --list
    python notes/checks/stage4_checks.py --base-url http://127.0.0.1:8080 \
        --out /mnt/c/df/work/own/s4-own-01.json
    python notes/checks/stage4_checks.py --base-url http://svc:8080 \
        --previous-base-url http://stage3:8080 --skip-s2-import --skip-overshoot \
        --control-dir /out/control --heavy --ui --ui-out /mnt/c/df/work/s4-ui \
        --repo /mnt/c/df/dark-factory --out /mnt/c/df/work/own/s4-own-final.json
    python notes/checks/stage4_checks.py --only S4C001 S4C011 --base-url http://svc:8080

`--previous-base-url` points at a LOCKED STAGE-3 service for the S4C015/S4C016 import checks.
The continued S3C011 check needs a locked STAGE-2 service: it asserts a `stage2` export shape and
an `as_of` day floor that a stage-3 export does not have, so it cannot work with a stage-3
previous service. Pass `--skip-s2-import` to exclude S3C011 in that case; S4C015/S4C016 replace
it with the stage-3-export import checks the Stage 4 spec asks for.

`--heavy` enables the full-volume timing probe (S4C018); `--control-dir` the SIGKILL watcher
(continued S2C020/S3C012); `--ui` browser rendering (continued S2C030-S2C036, S4C017);
`--report` the grader-report check (continued S2C021). SKIP is reported explicitly and never
counted as a pass. Raw output belongs under C:\\df\\work, never inside the repository.

NOTE: continued S3C015 is the Stage 3 overshoot probe. It expects Stage 4 surfaces to be ABSENT,
so on a correct Stage 4 build it necessarily FAILs and the requirement registry records it as
N/A (S4-055). It is registered here unchanged as required; its result is not a Stage 4 defect.
Pass `--skip-overshoot` to exclude S3C015 in a Stage 4 run.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import time
import json
import urllib.parse

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import stage3_checks as s3

# --- reuse the Stage 3 framework verbatim (Client, Resp, Ctx, helpers) -----------------------
Client = s3.Client
Resp = s3.Resp
Ctx = s3.Ctx
FEED, SCANNER, OPS = s3.FEED, s3.SCANNER, s3.OPS
ECOSYSTEMS = s3.ECOSYSTEMS
release = s3.release
advise = s3.advise
scan = s3.scan
exposures = s3.exposures
summary = s3.summary
fleet = s3.fleet
newkey = s3.newkey
ref = s3.ref
keyof = s3.keyof
order = s3.order
inside = s3.inside
fix_by = s3.fix_by
named = s3.named
_plan3 = s3._plan3
_rel3 = s3._rel3
_req = s3._req
_row = s3._row

CHECKS: list[tuple[str, list[str], object]] = []


def check(name: str, reqs: list[str]):
    """Same decorator semantics as `s3.check`, appending to this module's CHECKS."""
    def deco(fn):
        CHECKS.append((name, reqs, fn))
        return fn
    return deco


# Continued S2C021 checks the grader report. The Stage 3 version asserts that the report
# claims stage 3 and that no Stage 4 overshoot passes; on a Stage 4 report that assertion is
# necessarily false. Restate it for the final stage: completed schema-2 report for stage 4,
# no Stage 5 probe, claimed stage 4. (Tool defect found in this seat's own artifact, repaired
# 2026-12-20 before the baseline verdict.)
def _s2c021_stage4(ctx):
    if not ctx.report:
        return {"status": "SKIP", "reason": "no grader report path given (--report)"}
    report = json.loads(pathlib.Path(ctx.report).read_text(encoding="utf-8"))
    assert report.get("state") == "completed", "grader report is not completed: NOT RUN"
    assert report.get("schema_version") == 2, "grader report is not schema 2"
    assert "4" in (str(report.get("stage")), str(report.get("implementation_stage"))), \
        "grader report is not for stage 4"
    assert not report.get("overshoot"), \
        f"stage-4/ passes a Stage 5 probe ({report.get('overshoot')}): implement no Stage 5 features"
    assert report.get("claimed_stage") == "4", "grader did not claim stage 4"
    return {"state": "completed", "overshoot": None, "claimed_stage": "4"}


# Register every continued check by reference, not by copying its code.
for _name, _reqs, _fn in s3.CHECKS:
    CHECKS.append((_name, _reqs, _s2c021_stage4 if _name == "S2C021" else _fn))


# --- small helpers built on the Stage 4 surfaces ---------------------------------------------

def amend(ctx, advisory_id, body, key=None):
    return ctx.post(FEED, f"/advisories/{advisory_id}/amendments", body, key=key)


def withdraw(ctx, advisory_id, body, key=None):
    return ctx.post(FEED, f"/advisories/{advisory_id}/withdrawal", body, key=key)


def exploit(ctx, advisory_id, body, key=None):
    return ctx.post(FEED, f"/advisories/{advisory_id}/exploited", body, key=key)


def accept(ctx, caller, body, key=None):
    return ctx.post(caller, "/acceptances", body, key=key)


def advisory_record(ctx, advisory_id):
    r = ctx.get(OPS, f"/advisories/{advisory_id}").require(200)
    return r.body["advisory"]


def _setup_libz(ctx, severity=80, fixed="1.1.0", day=0, package="libz"):
    release(ctx, "plain", package, "1.0.0", day=day).require(201)
    release(ctx, "plain", package, "1.1.0", day=day).require(201)
    advise(ctx, "A1", "plain", package, [{"introduced": None, "fixed": fixed}],
           day=day, severity=severity).require(201)


def _visible_text(html: str) -> str:
    text = re.sub(r"<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>", " ",
                  html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return text.replace("&nbsp;", " ").replace("&amp;", "&")


# ======================================================= 1. Amendments and withdrawals

@check("S4C001", ["S4-001", "S4-002", "S4-003", "S4-006", "S4-008"])
def s4c001(ctx):
    """Amendment endpoint: shape, §7 validation, Idempotency-Key, record fields, auth."""
    ctx.reset()
    _setup_libz(ctx, severity=75)
    rec = advisory_record(ctx, "A1")
    assert rec["amended_day"] is None and rec["withdrawn_day"] is None, rec

    body = {"day": 1, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85}
    got = amend(ctx, "A1", body).require(200)
    got.fields({"advisory": {}})
    rec = got.body["advisory"]
    assert rec["amended_day"] == 1 and rec["withdrawn_day"] is None, rec
    assert rec["ranges"] == body["ranges"] and rec["severity"] == 85, rec
    assert advisory_record(ctx, "A1")["amended_day"] == 1

    # at least one of ranges and severity; each as in §7
    got = amend(ctx, "A1", {"day": 2, "severity": 90}).require(200)
    assert got.body["advisory"]["amended_day"] == 2, got.body
    got = amend(ctx, "A1", {"day": 3, "ranges": [{"introduced": None, "fixed": "1.2.0"}]})
    got.require(200)
    assert got.body["advisory"]["amended_day"] == 3, got.body
    for bad in ({"day": 4}, {"day": 4, "extra": 1}, {"day": 4, "ranges": []},
                {"day": 4, "ranges": [{"introduced": "1.2.0", "fixed": "1.0.0"}]},
                {"day": 4, "ranges": [{"introduced": "01.0.0", "fixed": None}]},
                {"day": 4, "severity": -1}, {"day": 4, "severity": 101},
                {"day": -1, "severity": 50}):
        amend(ctx, "A1", bad).require(422, "validation_failed")
    amend(ctx, "NOPE", {"day": 4, "severity": 50}).require(404, "not_found")

    # feed only
    ctx.call("POST", "/advisories/A1/amendments", body={"day": 4, "severity": 50}
             ).require(401, "unauthenticated")
    for caller in (OPS, SCANNER, "team-token-t1"):
        ctx.post(caller, "/advisories/A1/amendments", {"day": 4, "severity": 50}
                 ).require(403, "forbidden")

    # §12 Idempotency-Key
    ctx.call("POST", "/advisories/A1/amendments", token=FEED,
             body={"day": 4, "severity": 60}, key=None).require(422, "validation_failed")
    key = newkey()
    body = {"day": 4, "severity": 60}
    first = amend(ctx, "A1", body, key=key).require(200)
    again = amend(ctx, "A1", body, key=key).require(200)
    assert first.body == again.body and first.status == again.status
    amend(ctx, "A1", {"day": 4, "severity": 61}, key=key).require(409,
                                                                  "idempotency_key_reuse")
    return {"amended_day": 4, "withdrawn_day": None, "validation": 422,
            "feed_only": True, "idempotent": True}


@check("S4C002", ["S4-004", "S4-007", "S4-015"])
def s4c002(ctx):
    """A value holds from its amendment day onward; `fix_by` uses severity on the day read."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    release(ctx, "plain", "libz", "1.2.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)            # fix_by 30
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    assert _row(exposures(ctx, as_of=0), "d1", "A1")["fix_by"] == 30

    amend(ctx, "A1", {"day": 8, "ranges": [{"introduced": None, "fixed": "1.2.0"}],
                      "severity": 95}).require(200)   # still covers 1.0.0, severity 95 -> +7
    assert _row(exposures(ctx, as_of=7), "d1", "A1")["fix_by"] == 30
    row = _row(exposures(ctx, as_of=8), "d1", "A1")
    assert row["fix_by"] == 7 and row["opened_day"] == 0 and row["version"] == "1.0.0", row
    assert _row(exposures(ctx), "d1", "A1")["fix_by"] == 7

    # an amendment that removes coverage closes the exposure from its day onward
    amend(ctx, "A1", {"day": 10, "ranges": [{"introduced": None, "fixed": "1.0.0"}]}
          ).require(200)
    assert _row(exposures(ctx, as_of=9), "d1", "A1") is not None
    assert _row(exposures(ctx, as_of=10), "d1", "A1") is None
    assert _row(exposures(ctx), "d1", "A1") is None

    # amending a withdrawn advisory is 409 withdrawn
    withdraw(ctx, "A1", {"day": 12}).require(200)
    amend(ctx, "A1", {"day": 12, "severity": 50}).require(409, "withdrawn")
    return {"ranges_effective": True, "severity_fix_by": True, "closed_by_amendment": True,
            "withdrawn_amend": "409"}


@check("S4C003", ["S4-005", "S4-006", "S4-007", "S4-008"])
def s4c003(ctx):
    """Withdrawal: record, covers nothing from its day, idempotent, 409 withdrawn, feed only."""
    ctx.reset()
    _setup_libz(ctx)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    assert _row(exposures(ctx), "d1", "A1") is not None

    key = newkey()
    first = withdraw(ctx, "A1", {"day": 5}, key=key).require(200)
    first.fields({"advisory": {}})
    rec = first.body["advisory"]
    assert rec["withdrawn_day"] == 5 and rec["amended_day"] is None, rec
    assert advisory_record(ctx, "A1")["withdrawn_day"] == 5
    again = withdraw(ctx, "A1", {"day": 5}, key=key).require(200)
    assert again.body == first.body

    assert _row(exposures(ctx, as_of=4), "d1", "A1") is not None
    assert _row(exposures(ctx, as_of=5), "d1", "A1") is None
    assert _row(exposures(ctx), "d1", "A1") is None
    withdraw(ctx, "A1", {"day": 5}).require(409, "withdrawn")
    exploit(ctx, "A1", {"day": 6}).require(409, "withdrawn")
    amend(ctx, "A1", {"day": 6, "severity": 50}).require(409, "withdrawn")

    ctx.call("POST", "/advisories/A1/withdrawal", body={"day": 6}
             ).require(401, "unauthenticated")
    for caller in (OPS, SCANNER, "team-token-t1"):
        ctx.post(caller, "/advisories/A1/withdrawal", {"day": 6}).require(403, "forbidden")
    ctx.call("POST", "/advisories/A1/withdrawal", token=FEED,
             body={"day": 6}, key=None).require(422, "validation_failed")
    ctx.post(FEED, "/advisories/A1/withdrawal", {"day": 6, "severity": 1}
             ).require(422, "validation_failed")
    withdraw(ctx, "NOPE", {"day": 6}).require(404, "not_found")
    return {"withdrawn_day": 5, "exposes_nothing": True, "idempotent": True,
            "withdrawn": "409", "feed_only": True}


@check("S4C004", ["S4-007", "S4-009", "S4-010", "S4-011", "S4-012"])
def s4c004(ctx):
    """Late exploit: `since` bounds, before_publication, exploited_day, already, §12, withdrawn."""
    ctx.reset()
    # A1 must be published at day 5 so `since: 4` is before publication. Creating it first
    # would raise the highest accepted day to 5 and make the day-0 advisories below stale
    # (§3, every request other than a scan keeps the strict rule). Create those first, then A1.
    for aid in ("A2", "A3", "A4"):
        advise(ctx, aid, "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
               day=0).require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           day=5).require(201)

    for bad in (-1, 6, "2", 2.5, None, True):
        exploit(ctx, "A1", {"day": 5, "since": bad}).require(422, "validation_failed")
    exploit(ctx, "A1", {"day": 5, "since": 4}).require(409, "before_publication")
    got = exploit(ctx, "A1", {"day": 6, "since": 5}).require(200)
    assert got.body["advisory"]["exploited_day"] == 5, got.body
    exploit(ctx, "A1", {"day": 7, "since": 5}).require(409, "already_exploited")

    key = newkey()
    body = {"day": 6, "since": 1}
    first = exploit(ctx, "A2", body, key=key).require(200)
    assert first.body["advisory"]["exploited_day"] == 1, first.body
    again = exploit(ctx, "A2", body, key=key).require(200)
    assert again.body == first.body
    exploit(ctx, "A2", {"day": 6, "since": 2}, key=key).require(409,
                                                                "idempotency_key_reuse")
    got = exploit(ctx, "A3", {"day": 7}).require(200)
    assert got.body["advisory"]["exploited_day"] == 7, got.body
    assert advisory_record(ctx, "A2")["exploited_day"] == 1

    ctx.call("POST", "/advisories/A3/exploited", body={"day": 7}
             ).require(401, "unauthenticated")
    for caller in (OPS, SCANNER, "team-token-t1"):
        ctx.post(caller, "/advisories/A3/exploited", {"day": 7}).require(403, "forbidden")
    ctx.call("POST", "/advisories/A3/exploited", token=FEED,
             body={"day": 7}, key=None).require(422, "validation_failed")

    withdraw(ctx, "A4", {"day": 8}).require(200)
    exploit(ctx, "A4", {"day": 9}).require(409, "withdrawn")
    return {"since_validated": True, "before_publication": True, "since_day": 5,
            "already_exploited": True, "idempotent": True, "withdrawn": "409"}


# ======================================================= 3-4. Exposures over time, late scans

@check("S4C005", ["S4-013", "S4-014", "S4-016", "S4-018", "S4-020"])
def s4c005(ctx):
    """Moment exposure: publication, opened_day, fix_by, same-day acceptance order, open now."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=3).require(200)   # runs it before publication
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80, day=5).require(201)
    assert _row(exposures(ctx, as_of=3), "d1", "A1") is None, "no coverage before publication"
    row = _row(exposures(ctx, as_of=5), "d1", "A1")
    assert row["opened_day"] == 5 and row["fix_by"] == 35 and row["version"] == "1.0.0", row
    assert row["exploited"] is False and row["overdue"] is False, row
    assert row["accepted_until"] is None, row
    assert _row(exposures(ctx), "d1", "A1") is not None, "open exposure holds now"

    # two scans with the same day: the later-accepted one wins at that moment
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=6).require(200)
    assert _row(exposures(ctx, as_of=6), "d1", "A1") is None
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=6).require(200)
    row = _row(exposures(ctx, as_of=6), "d1", "A1")
    assert row is not None and row["opened_day"] == 6 and row["fix_by"] == 36, row
    # continued pagination and filters still apply at a moment
    page = exposures(ctx, as_of=6, ecosystem="plain", limit=1)
    assert len(page["exposures"]) == 1 and "via" in page["exposures"][0], page
    return {"opened_day": 6, "fix_by": 36, "same_day_order": True, "open_now": True}


@check("S4C006", ["S4-004", "S4-013", "S4-015", "S4-020"])
def s4c006(ctx):
    """Advisory value and severity at a moment; §11 weight uses that severity; via preserved."""
    ctx.reset()
    release(ctx, "wren", "libz", "1.0.0").require(201)
    release(ctx, "wren", "libz", "1.1.0").require(201)
    _rel3(ctx, "wren", "api", "1.0.0", requires=[
        _req("libz", None, "1.1.0")]).require(201)
    advise(ctx, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("wren", "api", "1.0.0"), ref("wren", "libz", "1.0.0"),
         day=0).require(200)
    assert _row(exposures(ctx, as_of=0), "d1", "A1")["via"] == ["api"]

    # criticality of d1 is 3; one exposure; no exploit -> weight = 3 * severity
    assert ctx.get(OPS, "/summary", params={"as_of": 0}).require(200).body["risk"] == 3 * 80
    amend(ctx, "A1", {"day": 5, "severity": 20}).require(200)
    assert ctx.get(OPS, "/summary", params={"as_of": 5}).require(200).body["risk"] == 3 * 20
    # two amendments with the same day: the later-accepted one wins
    amend(ctx, "A1", {"day": 6, "severity": 30}).require(200)
    amend(ctx, "A1", {"day": 6, "severity": 40}).require(200)
    got = ctx.get(OPS, "/summary", params={"as_of": 6}).require(200).body
    assert got["risk"] == 3 * 40, got
    assert advisory_record(ctx, "A1")["severity"] == 40
    assert _row(exposures(ctx, as_of=6), "d1", "A1")["via"] == ["api"]
    return {"severity_on_day_read": True, "same_day_amendments": True, "via_at_moment": True}


@check("S4C007", ["S4-021", "S4-022"])
def s4c007(ctx):
    """A scan may be 14 days late; lower is 409 stale_time; every other request keeps §3."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=10).require(200)
    release(ctx, "plain", "marker", "1.0.0", day=20).require(201)  # highest accepted day = 20

    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=6).require(200)   # 20 - 14 = 6
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=5).require(409, "stale_time")
    # other request kinds do not get the 14-day allowance
    release(ctx, "plain", "libz", "1.2.0", day=6).require(409, "stale_time")
    advise(ctx, "A2", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           day=6).require(409, "stale_time")
    amend(ctx, "A1", {"day": 6, "severity": 50}).require(409, "stale_time")
    accept(ctx, OPS, {"deployment_id": "d1", "advisory_id": "A1",
                      "until": 30, "day": 6}).require(409, "stale_time")
    ctx.post(OPS, "/plans", {"day": 6, "slots": 1}).require(409, "stale_time")
    got = ctx.get(OPS, "/deployments/d1").require(200).body["deployment"]
    assert got["last_scan_day"] == 10, got
    assert got["packages"][0]["version"] == "1.0.0", got   # the later scan still wins now
    return {"late_scan_floor": 6, "stale_below": True, "other_requests_strict": True,
            "last_scan_day": 10}


@check("S4C008", ["S4-014", "S4-019", "S4-023", "S4-024"])
def s4c008(ctx):
    """A late scan changes runs only until the later scan; last_scan_day is the highest day."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=5).require(200)
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=10).require(200)
    release(ctx, "plain", "marker", "1.0.0", day=20).require(201)  # highest accepted day = 20

    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=7).require(200)  # 20 - 14 <= 7

    now = ctx.get(OPS, "/deployments/d1").require(200).body["deployment"]
    assert now["last_scan_day"] == 10 and now["packages"][0]["version"] == "1.1.0", now
    at6 = ctx.get(OPS, "/deployments/d1", params={"as_of": 6}).require(200).body["deployment"]
    assert at6["last_scan_day"] == 5 and at6["packages"][0]["version"] == "1.0.0", at6
    at7 = ctx.get(OPS, "/deployments/d1", params={"as_of": 7}).require(200).body["deployment"]
    assert at7["last_scan_day"] == 7 and at7["packages"][0]["version"] == "1.0.0", at7

    assert _row(exposures(ctx, as_of=6), "d1", "A1")["opened_day"] == 5
    row = _row(exposures(ctx, as_of=7), "d1", "A1")
    # The day-7 late scan re-reports the version already running since day 5. Nothing in
    # (5, 7) stopped rule 2 from holding, so this is the same exposure, opened on day 5 —
    # not a new one opened on day 7.
    assert row is not None and row["opened_day"] == 5 and row["version"] == "1.0.0", row
    assert _row(exposures(ctx, as_of=9), "d1", "A1") is not None     # until the later scan
    assert _row(exposures(ctx, as_of=10), "d1", "A1") is None        # day 10 scan wins
    assert _row(exposures(ctx), "d1", "A1") is None
    return {"last_scan_day": 10, "late_scan_in_past": True, "until_later_scan": True}


# ======================================================= 5. Reading what was known

@check("S4C009", ["S4-019", "S4-026", "S4-027", "S4-028"])
def s4c009(ctx):
    """`known` validation and a late scan received after `known` is kept out of the view."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    release(ctx, "plain", "marker", "1.0.0", day=6).require(201)  # first request with day > 5
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=2).require(200)  # received after known

    for params in ({"known": 2}, {"as_of": 3, "known": 2},
                   {"as_of": 3, "known": 7}, {"as_of": 0, "known": 2, "limit": 0}):
        ctx.get(OPS, "/exposures", params=params).require(422, "validation_failed")
    ctx.get(OPS, "/summary", params={"known": 2}).require(422, "validation_failed")
    ctx.get(OPS, "/summary", params={"as_of": 3, "known": 2}).require(422, "validation_failed")

    assert _row(exposures(ctx, as_of=4), "d1", "A1") is None, "late scan is known now"
    row = _row(exposures(ctx, as_of=4, known=5), "d1", "A1")
    assert row is not None and row["version"] == "1.0.0", row
    s_known = ctx.get(OPS, "/summary", params={"as_of": 4, "known": 5}).require(200).body
    s_now = ctx.get(OPS, "/summary", params={"as_of": 4}).require(200).body
    assert s_known["open_exposures"] >= 1 and s_now["open_exposures"] == 0, (s_known, s_now)
    return {"known_bounds": True, "late_scan_excluded": True, "summary_known": True}


@check("S4C010", ["S4-017", "S4-019", "S4-026", "S4-027", "S4-028"])
def s4c010(ctx):
    """A late amendment and a late withdrawal are excluded by `known`; fix_by on day read."""
    # Amendment received after known.
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    release(ctx, "plain", "marker", "1.0.0", day=6).require(201)
    amend(ctx, "A1", {"day": 2, "severity": 95}).require(200)
    assert _row(exposures(ctx, as_of=3), "d1", "A1")["fix_by"] == 7
    assert _row(exposures(ctx, as_of=3, known=5), "d1", "A1")["fix_by"] == 30
    assert ctx.get(OPS, "/summary", params={"as_of": 3}).require(200).body["risk"] == 3 * 95
    assert ctx.get(OPS, "/summary", params={"as_of": 3, "known": 5}).require(200).body["risk"] \
        == 3 * 80

    # Withdrawal received after known.
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    release(ctx, "plain", "marker", "1.0.0", day=6).require(201)
    withdraw(ctx, "A1", {"day": 2}).require(200)
    assert _row(exposures(ctx, as_of=3), "d1", "A1") is None
    assert _row(exposures(ctx, as_of=3, known=5), "d1", "A1") is not None
    return {"late_amendment_excluded": True, "late_withdrawal_excluded": True,
            "fix_by_on_day_read": True}


# ======================================================= 6. Accepted risk

@check("S4C011", ["S4-030", "S4-031", "S4-034"])
def s4c011(ctx):
    """Acceptance endpoint: 201 record, `until >= day`, §12 idempotency, auth."""
    ctx.reset()
    _setup_libz(ctx)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    body = {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 0}
    got = accept(ctx, OPS, body).require(201)
    got.fields({"acceptance": {"deployment_id": "d1", "advisory_id": "A1",
                               "from": 0, "until": 40}})
    accept(ctx, "team-token-t1", body).require(201)   # team may accept its own deployment

    for bad in ({**body, "day": 5, "until": 4}, {**body, "extra": 1},
                {**body, "until": "40"}, {**body, "day": -1}):
        accept(ctx, OPS, bad).require(422, "validation_failed")
    ctx.call("POST", "/acceptances", token=OPS, body=body, key=None
             ).require(422, "validation_failed")
    key = newkey()
    first = accept(ctx, OPS, body, key=key).require(201)
    again = accept(ctx, OPS, body, key=key).require(201)
    assert first.body == again.body and first.status == again.status
    accept(ctx, OPS, {**body, "until": 41}, key=key).require(409, "idempotency_key_reuse")

    ctx.call("POST", "/acceptances", body=body).require(401, "unauthenticated")
    for caller in (FEED, SCANNER):
        ctx.post(caller, "/acceptances", body).require(403, "forbidden")
    return {"record": {"from": 0, "until": 40}, "until_below_day": "422",
            "team_own": True, "idempotent": True}


@check("S4C012", ["S4-032", "S4-033"])
def s4c012(ctx):
    """Unknown / other team's deployment is 404; no open exposure (or unknown advisory) is 409."""
    ctx.reset()
    _setup_libz(ctx)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    release(ctx, "plain", "libq", "1.0.0").require(201)
    advise(ctx, "A2", "plain", "libq", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)

    body = {"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 0}
    accept(ctx, "team-token-t2", body).require(404, "not_found")
    accept(ctx, "team-token-t1", {**body, "deployment_id": "NOPE"}).require(404, "not_found")
    accept(ctx, OPS, {**body, "deployment_id": "NOPE"}).require(404, "not_found")
    accept(ctx, OPS, {**body, "advisory_id": "NOPE"}).require(409, "not_exposed")
    accept(ctx, OPS, {**body, "advisory_id": "A2"}).require(409, "not_exposed")
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=1).require(200)
    accept(ctx, OPS, {**body, "day": 1}).require(409, "not_exposed")
    return {"other_team": "404", "unknown_deployment": "404", "not_exposed": "409"}


@check("S4C013", ["S4-035", "S4-036", "S4-037", "S4-038", "S4-039", "S4-047"])
def s4c013(ctx):
    """accepted_until, not overdue, zero weight and rule 4 leaving accepted exposures off plans."""
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=90).require(201)     # fix_by 7
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    release(ctx, "plain", "m10", "1.0.0", day=10).require(201)
    before = summary(ctx)
    assert before["day"] == 10 and before["overdue"] == 1 and before["risk"] == 3 * 90 * 5, before
    accept(ctx, OPS, {"deployment_id": "d1", "advisory_id": "A1",
                      "until": 20, "day": 10}).require(201)
    row = _row(exposures(ctx), "d1", "A1")
    assert row["accepted_until"] == 20 and row["overdue"] is False, row
    got = summary(ctx)
    assert got["risk"] == 0 and got["overdue"] == 0, got
    accept(ctx, OPS, {"deployment_id": "d1", "advisory_id": "A1",
                      "until": 30, "day": 10}).require(201)
    assert _row(exposures(ctx), "d1", "A1")["accepted_until"] == 30
    release(ctx, "plain", "m25", "1.0.0", day=25).require(201)
    row = _row(exposures(ctx), "d1", "A1")
    assert row["accepted_until"] == 30 and row["overdue"] is False and summary(ctx)["risk"] == 0
    release(ctx, "plain", "m31", "1.0.0", day=31).require(201)
    row = _row(exposures(ctx), "d1", "A1")
    assert row["accepted_until"] is None and row["overdue"] is True, row
    assert summary(ctx)["risk"] == 3 * 90 * 5, summary(ctx)

    # rule 4: a plan omits an exposure accepted on the plan day.
    def setup():
        ctx.reset()
        release(ctx, "plain", "libz", "1.0.0").require(201)
        release(ctx, "plain", "libz", "1.1.0").require(201)
        advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
               severity=80).require(201)
        scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    setup()
    ups = _plan3(ctx, 0, 5)
    assert any(u["deployment_id"] == "d1" and u["package"] == "libz" for u in ups), ups
    setup()
    accept(ctx, OPS, {"deployment_id": "d1", "advisory_id": "A1",
                      "until": 10, "day": 0}).require(201)
    ups = _plan3(ctx, 0, 5)
    assert not any(u["deployment_id"] == "d1" and u["package"] == "libz" for u in ups), ups
    return {"accepted_until": 30, "zero_weight": True, "not_overdue": True,
            "rule4_excludes_accepted": True}


# ======================================================= 7. Upgrades that fail

@check("S4C014", ["S4-025", "S4-040", "S4-041"])
def s4c014(ctx):
    """A failed upgrade leaves runs unchanged; the scanner reports a change only when there is one.

    NOTE: the spec names no HTTP endpoint for carrying out/failing a plan upgrade. The only
    black-box surface for "what a deployment runs" is the scanner's scan (stage-1 §1 rule 1 and
    §8), so a failed upgrade is modelled by reporting no change in what runs.
    """
    ctx.reset()
    release(ctx, "plain", "libz", "1.0.0").require(201)
    release(ctx, "plain", "libz", "1.1.0").require(201)
    advise(ctx, "A1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}],
           severity=80).require(201)
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=0).require(200)
    ups = _plan3(ctx, 0, 5)
    assert any(u["deployment_id"] == "d1" and u["package"] == "libz" for u in ups), ups

    def runs(day):
        got = ctx.get("team-token-t1", "/deployments/d1",
                      params={"as_of": day}).require(200).body["deployment"]
        return got["packages"], got["last_scan_day"]

    # The team fails to carry out the upgrade: no change in what runs.
    packages, _ = runs(0)
    assert packages == [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], packages
    assert _row(exposures(ctx), "d1", "A1") is not None
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=1).require(200)
    packages, last = runs(1)
    assert packages[0]["version"] == "1.0.0" and last == 1, (packages, last)
    assert _row(exposures(ctx), "d1", "A1") is not None, "no change -> exposure stays open"
    # A real change is reported and closes the exposure.
    scan(ctx, "d1", ref("plain", "libz", "1.1.0"), day=2).require(200)
    packages, last = runs(2)
    assert packages[0]["version"] == "1.1.0" and last == 2, (packages, last)
    assert _row(exposures(ctx), "d1", "A1") is None
    return {"failed_keeps_old_version": True, "no_spurious_change": True,
            "change_reported": True}


# ======================================================= 8. Importing a stage-3 export

@check("S4C015", ["S4-042", "S4-043", "S4-044", "S4-045", "S4-048"])
def s4c015(ctx):
    """A locked stage-3 export imports, continues the quarter and repeats a completed response."""
    if not ctx.previous_base_url:
        return {"status": "SKIP", "reason": "no --previous-base-url (locked stage-3 service)"}
    src = Ctx(Client(ctx.previous_base_url), ctx.previous_base_url)
    src.reset()
    s3._rel3(src, "wren", "libz", "1.0.0").require(201)
    s3._rel3(src, "wren", "api", "1.0.0", requires=[
        {"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}]).require(201)
    advise(src, "A1", "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}], day=0).require(201)
    scan(src, "d1", ref("wren", "api", "1.0.0"), ref("wren", "libz", "1.0.0"),
         day=0).require(200)
    key = newkey()
    body = {"day": 3, "slots": 1}
    first = src.post(OPS, "/plans", body, key=key).require(201)
    doc = src.get(OPS, "/_test/export", timeout=10).require(200).body
    assert isinstance(doc, dict) and isinstance(doc.get("payload"), dict), "bad stage-3 export"
    floor = doc["payload"]["highest_day"]

    ctx.reset()
    ctx.call("POST", "/_test/import", body=doc, timeout=10).require(204)
    release(ctx, "plain", "marker", "1.0.0", day=floor + 1).require(201)
    repeated = ctx.post(OPS, "/plans", body, key=key).require(201)
    assert repeated.body == first.body, "completed response not repeated after import"

    rec = advisory_record(ctx, "A1")
    assert rec["amended_day"] is None and rec["withdrawn_day"] is None, rec
    row = _row(exposures(ctx), "d1", "A1")
    assert row["accepted_until"] is None and row["via"] == ["api"], row
    exposures(ctx, as_of=floor)
    return {"import": 204, "floor": floor, "quarter_continues": True,
            "response_repeated": True, "no_stage4_state": True}


@check("S4C016", ["S4-029", "S4-045", "S4-046"])
def s4c016(ctx):
    """After a stage-3 import: scan before the document's highest day and known < floor fail."""
    if not ctx.previous_base_url:
        return {"status": "SKIP", "reason": "no --previous-base-url (locked stage-3 service)"}
    src = Ctx(Client(ctx.previous_base_url), ctx.previous_base_url)
    src.reset()
    s3._rel3(src, "plain", "libz", "1.0.0").require(201)
    s3._rel3(src, "plain", "libz", "1.1.0").require(201)
    s3._rel3(src, "plain", "marker", "1.0.0", day=2).require(201)  # highest accepted day >= 2
    doc = src.get(OPS, "/_test/export", timeout=10).require(200).body
    assert isinstance(doc, dict) and isinstance(doc.get("payload"), dict), "bad stage-3 export"
    floor = doc["payload"]["highest_day"]
    assert floor >= 2, floor

    ctx.reset()
    ctx.call("POST", "/_test/import", body=doc, timeout=10).require(204)
    # Stage 4's 14-day late-scan allowance does not apply across an import floor.
    scan(ctx, "d1", ref("plain", "libz", "1.0.0"), day=floor - 1).require(409, "stale_time")
    for path in ("/exposures", "/summary"):
        ctx.get(OPS, path, params={"as_of": 0, "known": floor - 1}
                ).require(422, "validation_failed")
        ctx.get(OPS, path, params={"as_of": 0, "known": floor}).require(200)
    return {"floor": floor, "scan_before_floor": "409", "known_below_floor": "422",
            "known_at_floor": 200}


# ======================================================= 9-10. Dashboard and English

@check("S4C017", ["S4-050", "S4-055"])
def s4c017(ctx):
    """Stage 4 does not extend the dashboard: reuse the Stage 3 contract; text must be English."""
    # Reuse the continued Stage 3 dashboard check rather than copying its assertions.
    ref_fn = next((fn for name, _, fn in s3.CHECKS if name == "S3C014"), None)
    assert ref_fn is not None
    evidence = ref_fn(ctx)
    assert isinstance(evidence, dict) and evidence.get("dashboard_html") is True, evidence

    html = ctx.get(None, "/dashboard", timeout=5).require(200).text
    text = _visible_text(html)
    assert any(ch.isascii() and ch.isalpha() for ch in text), "no English text on /dashboard"
    bad = sorted({ch for ch in text if ch.isalpha() and not ch.isascii()})
    assert not bad, f"non-English user-facing text: {bad[:12]}"
    out = {"dashboard_contract": "unchanged", "english_text": True}
    if ctx.ui:
        out["screenshots"] = evidence.get("screenshots", [])
    else:
        out["browser"] = "SKIP (no --ui)"
    return out


# ======================================================= 11. Timing and volume (behind --heavy)

@check("S4C018", ["S4-051", "S4-052"])
def s4c018(ctx):
    """Deterministic full-volume probe; per-endpoint maxima against 1 s / 10 s half-limits."""
    if not ctx.heavy:
        return {"status": "SKIP", "reason": "no --heavy"}
    maxima: dict[str, float] = {}

    def t(label, resp):
        maxima[label] = max(maxima.get(label, 0.0), resp.elapsed)
        return resp

    teams = [f"t{i + 1}" for i in range(20)]
    deployments = [{"deployment_id": f"d{i:03}", "team_id": teams[i % 20],
                    "criticality": i % 5 + 1, "windows": list(range(7))}
                   for i in range(300)]
    reset = {"teams": [{"team_id": x, "token": f"team-token-{x}"} for x in teams],
             "deployments": deployments, "feed_token": FEED, "scanner_token": SCANNER,
             "ops_token": OPS}
    t("POST /_test/reset", ctx.reset(reset))

    packages = [f"lib{i:03}" for i in range(100)]
    releases = []  # (day, package, version) -- 3000 releases, 1.0.0 of every package at day 0
    for i, pkg in enumerate(packages):
        releases.append((0, pkg, "1.0.0"))
        for j in range(1, 30):
            releases.append((1 + ((i * 29 + j - 1) * 178) // (100 * 29), pkg, f"1.{j}.0"))
    assert len(releases) == 3000
    advisories = []  # (day, id, package, severity) -- 600 advisories
    for i, pkg in enumerate(packages):
        for k in range(6):
            advisories.append(((i * 6 + k) * 180 // 600, f"A{i:03}_{k}", pkg,
                               (80, 95, 50, 30, 90, 10)[k]))
    assert len(advisories) == 600
    scans = [((i * 180) // 300, f"d{i:03}", packages[i % 100]) for i in range(300)]

    by_release, by_adv, by_scan = {}, {}, {}
    for day, pkg, ver in releases:
        by_release.setdefault(day, []).append((pkg, ver))
    for day, aid, pkg, sev in advisories:
        by_adv.setdefault(day, []).append((aid, pkg, sev))
    for day, dep, pkg in scans:
        by_scan.setdefault(day, []).append((dep, pkg))

    for day in range(180):
        for pkg, ver in by_release.get(day, ()):
            t("POST /releases", release(ctx, "plain", pkg, ver, day=day).require(201))
        for aid, pkg, sev in by_adv.get(day, ()):
            t("POST /advisories", advise(ctx, aid, "plain", pkg,
                                         [{"introduced": None, "fixed": "1.1.0"}],
                                         day=day, severity=sev).require(201))
        for dep, pkg in by_scan.get(day, ()):
            t("POST /deployments/{id}/scans",
              scan(ctx, dep, ref("plain", pkg, "1.0.0"), day=day).require(200))
        t("POST /plans", ctx.post(OPS, "/plans", {"day": day, "slots": 5}).require(201))

    # The main loop above has already accepted day 179, so every day below 179 is stale
    # (§3: only scans get the 14-day allowance). Exercise each Stage 4 endpoint at day 179,
    # which equals the highest accepted day and is therefore accepted. Earlier drafts used
    # days 30..150 and only timed the 409 stale_time path.
    day = 179
    for n in range(5):
        t("POST /advisories/{id}/amendments",
          amend(ctx, "A000_0", {"day": day, "severity": 50}).require(200))
        t("POST /advisories/{id}/exploited",
          exploit(ctx, f"A000_{n + 1}", {"day": day, "since": 1}).require(200))
        t("POST /advisories/{id}/withdrawal",
          withdraw(ctx, f"A001_{n + 1}", {"day": day}).require(200))
        # An acceptance against an exposure an earlier plan already closed is correctly
        # refused 409 not_exposed and would time only the error path. Pick a currently open
        # row instead, refreshing it each pass because withdrawals close rows as we go.
        open_rows = t("GET /exposures",
                      ctx.get(OPS, "/exposures", params={"limit": 500}).require(200)
                      ).body["exposures"]
        if open_rows:
            target = open_rows[0]
            t("POST /acceptances",
              accept(ctx, OPS, {"deployment_id": target["deployment_id"],
                                "advisory_id": target["advisory_id"],
                                "until": day + 30, "day": day}).require(201))
        t("POST /deployments/{id}/scans (late)",
          scan(ctx, "d002", ref("plain", packages[2], "1.0.0"), day=day - 14).require(200))

    t("GET /summary", ctx.get(OPS, "/summary").require(200))
    t("GET /exposures", ctx.get(OPS, "/exposures", params={"limit": 500}).require(200))
    t("GET /deployments/{id}?as_of",
      ctx.get(OPS, "/deployments/d001", params={"as_of": 179}).require(200))
    t("GET /exposures?known",
      ctx.get(OPS, "/exposures", params={"as_of": 100, "known": 179}).require(200))
    t("GET /summary?known", ctx.get(OPS, "/summary",
                                    params={"as_of": 100, "known": 179}).require(200))
    doc = t("GET /_test/export",
            ctx.call("GET", "/_test/export", token=OPS, timeout=10).require(200))
    t("POST /_test/import",
      ctx.call("POST", "/_test/import", body=doc.body, timeout=10).require(204))

    normal = {k: v for k, v in maxima.items()
              if k not in ("POST /_test/reset", "POST /_test/import", "GET /_test/export")}
    slowest = max(normal.values())
    assert slowest < 0.5, f"normal endpoint over half the 1 s limit: {slowest:.3f} s"
    assert maxima["POST /_test/reset"] < 5.0, "reset over half the 10 s limit"
    assert maxima["POST /_test/import"] < 5.0, "import over half the 10 s limit"
    return {"deployments": 300, "releases": 3000, "advisories": 600, "days": 180,
            "slowest_normal": round(slowest, 3),
            "reset_seconds": round(maxima["POST /_test/reset"], 3),
            "import_seconds": round(maxima["POST /_test/import"], 3),
            "per_endpoint_max": {k: round(v, 3) for k, v in sorted(maxima.items())}}


# ======================================================= runner

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--previous-base-url", default=None,
                    help="locked stage-3 service for the S4C015/S4C016 import checks")
    ap.add_argument("--skip-s2-import", action="store_true",
                    help="exclude continued S3C011 when --previous-base-url is a stage-3 service")
    ap.add_argument("--skip-overshoot", action="store_true",
                    help="exclude continued S3C015, the Stage 3 overshoot probe, which is N/A on a Stage 4 build")
    ap.add_argument("--control-dir", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--report", default=None, help="grader report.json for the overshoot check")
    ap.add_argument("--heavy", action="store_true")
    ap.add_argument("--ui", action="store_true")
    ap.add_argument("--ui-out", default=None, help="folder for screenshots, under C:\\df\\work")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--out", default=None, help="write JSON results outside the repository")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.list:
        for name, reqs, _ in CHECKS:
            print(f"{name}\t{','.join(reqs)}")
        return 0
    selected = [(n, r, f) for n, r, f in CHECKS if not args.only or n in args.only]
    if args.skip_s2_import:
        selected = [c for c in selected if c[0] != "S3C011"]
    if args.skip_overshoot:
        selected = [c for c in selected if c[0] != "S3C015"]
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
    report = {"base_url": args.base_url, "previous_base_url": args.previous_base_url,
              "slowest_seconds_all": round(ctx.slowest, 3), "checks": results,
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
