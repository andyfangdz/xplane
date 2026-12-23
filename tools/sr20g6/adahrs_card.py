"""Check each simulated ADAHRS power path on a dedicated paused idle trial.

Exercise the two ADAHRS circuit breaker commands, four individual native
failures and the PFD sensor menu. Do not write breaker flags or reset unrelated equipment.
"""
from argparse import ArgumentParser
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time

import backup_card as b
import trial as t


BREAKER = ("cb_adahrs1", "cb_adahrs2")
OPEN = tuple(name+"_open" for name in BREAKER)
UNITS = (("adc1", "ahrs1"), ("adc2", "ahrs2"))
EXTRA = {
    "ahrs1": "sim/operation/failures/rel_g_arthorz",
    "ahrs2": "sim/operation/failures/rel_g_arthorz_2",
    **{k: t.MOD+k for k in (*OPEN, "cb_adahrs1_amps", "cb_adahrs2_amps",
                             "standby_showing", "standby_failed", "eis_failed_inputs",
                             "cas_message_active", "cas_message_pending", "breakers_open")},
    **{k: "sim/operation/failures/rel_"+k for k in ("ss_asi", "ss_alt", "ss_ahz")},
}
MONITORS = ("adc_source", "ahrs_source", "adc_source_mfd", "ahrs_source_mfd", "sensor_compare")
PRISTINE = (*b.FAULTS, "ahrs1", "ahrs2", "ss_asi", "ss_alt", "ss_ahz", "standby_failed",
            *OPEN, "breakers_open", "eis_failed_inputs")


@contextmanager
def pull(c, i):
    api = c.api
    cmd = t.MOD+BREAKER[i]
    ref = EXTRA[OPEN[i]]
    b.require(api.get_scalar(ref) == 0, "Pre-existing breaker condition")
    try:
        c.command(cmd, 1.25)
        b.require(api.get_scalar(ref) == 1, "Breaker did not open")
        yield
    finally:
        if api.get_scalar(ref) == 1:
            c.command(cmd, 1.25)
        b.require(api.get_scalar(ref) == 0, "Breaker did not reset")


def check(s, opened, external=()):
    """Check independent channels and compare failures to breaker state."""
    b.require(tuple(s[k] for k in OPEN) == opened and s["breakers_open"] == sum(opened),
              "Unexpected breaker change")
    b.require(s["standby_showing"] and not any(s[k] for k in
              ("standby_failed", "ss_asi", "ss_alt", "ss_ahz")), "Standby affected")
    air = [bool(opened[i]) or adc in external for i, (adc, _) in enumerate(UNITS)]
    lost = all(air)
    if "adc_source" in s:
        b.require(s["adc_source"] in (1, 2) and s["ahrs_source"] in (1, 2), "No source selected")
        lost = air[int(s["adc_source"])-1]
        attitude = any(opened[i] or ahrs in external for i, (_, ahrs) in enumerate(UNITS))
        expected = (3 if any(air) else 0) | (28 if attitude else 0)
        b.require(s["sensor_compare"] == expected,
                  f"Unexpected sensor comparator {s['sensor_compare']}, expected {expected}")
    b.require(s["eis_failed_inputs"] == (6 if lost else 0)
              and (s["eis_power_pct"] < 0) == lost and s["eis_map_inhg"] > 0,
              "Air data propagation to EIS")
    b.require(not s["mode"] and not s["overlay"] and not s["pilot_overlay"]
              and not s["eis_fuel_stage"] and s["backup"] == [0, 0], "Wrong display state")
    differences = {}
    for i, pair in enumerate(UNITS):
        reading = s[BREAKER[i]+"_amps"]
        b.require(abs(reading) < .001 if opened[i] else reading > .01, "Unexpected sensor load")
        for k in pair:
            expected = 6 if opened[i] or k in external else 0
            if s[k] != expected:
                differences[k] = dict(expected=expected, actual=s[k])
    return differences


def run(api, args, log):
    args.messages = False
    c = b.Displays(api, args, log)
    c.refs.update(EXTRA)
    if t.MOD+"adc_source" in api.datarefs:
        c.refs.update({k: t.MOD+k for k in MONITORS})
    api.require_datarefs(c.refs.values())
    for cmd in BREAKER:
        b.require(t.MOD+cmd in api.commands, "Missing ADAHRS command")
    first = c.read("initial")
    b.require(first["paused"] and not any(first[k] for k in PRISTINE)
              and not first["mode"] and not first["eis_fuel_stage"]
              and first["standby_showing"], "Requires healthy paused idle")
    mismatch = log["differences"] = {}

    def observe(name, opened, external=()):
        time.sleep(.6)
        s = c.shot(name)
        log["inputs"][name] = dict(opened=list(map(int, opened)), external=list(external))
        if "adc_source" in s:
            from adahrs_pixels import CASES
            adc, ahrs = CASES[name][:2]
            b.require((s["adc_source"], s["ahrs_source"]) == (adc or 1, ahrs or 1)
                      and s["adc_source_mfd"] == s["ahrs_source_mfd"] == 1,
                      "Tracked selection differed at "+name)
        errors = check(s, opened, external)
        if errors:
            mismatch[name] = errors
        print(name, {k: s[k] for k in ("adc1", "ahrs1", "adc2", "ahrs2", "eis_failed_inputs")},
              flush=True)

    try:
        t.pause(api, False, 10)
        c.normal()
        with c.window(b.PILOT):
            observe("normal", (0, 0))
            c.command(b.key(b.PILOT, 3))
            try:
                observe("sensors", (0, 0))
                with pull(c, 0):
                    observe("first_out", (1, 0))
                    with pull(c, 1):
                        observe("both_out", (1, 1))
                    observe("second_restored", (1, 0))
                observe("recovered", (0, 0))
                with pull(c, 1):
                    observe("second_out", (0, 1))
                    with pull(c, 0):
                        observe("both_reverse", (1, 1))
                    observe("first_restored", (0, 1))
                observe("healthy", (0, 0))
                # First prove the actual native selection and isolation, including
                # selecting the dead source while the other one is usable.
                c.command(b.key(b.PILOT, 4))
                c.command(b.key(b.PILOT, 7))
                try:
                    observe("using_two", (0, 0))
                    with pull(c, 1):
                        observe("lost_selected_two", (0, 1))
                        with pull(c, 0):
                            observe("lost_both_on_two", (1, 1))
                        observe("one_only_on_two", (0, 1))
                finally:
                    c.command(b.key(b.PILOT, 3))
                    c.command(b.key(b.PILOT, 6))
                observe("normal_again", (0, 0))
                for i, (adc, ahrs) in enumerate(UNITS):
                    j = 1-i
                    with c.failure(adc):
                        observe("external_"+adc, (0, 0), (adc,))
                        if i == 1:
                            c.command(b.key(b.PILOT, 4))
                            try:
                                observe("two_air_one_att", (0, 0), (adc,))
                            finally:
                                c.command(b.key(b.PILOT, 3))
                        with c.failure(ahrs):
                            observe("external_pair_"+adc, (0, 0), (adc, ahrs))
                            c.command(b.key(b.PILOT, 4))
                            c.command(b.key(b.PILOT, 7))
                            try:
                                observe("external_on_two_"+adc, (0, 0), (adc, ahrs))
                                with pull(c, j):
                                    observe("mixed_"+adc, (j == 0, j == 1), (adc, ahrs))
                            finally:
                                c.command(b.key(b.PILOT, 3))
                                c.command(b.key(b.PILOT, 6))
                            with pull(c, i):
                                observe("overlap_"+adc, (i == 0, i == 1), (adc, ahrs))
                            observe("external_remains_"+adc, (0, 0), (adc, ahrs))
                    with c.failure(ahrs):
                        observe("external_"+ahrs, (0, 0), (ahrs,))
                        if i == 1:
                            c.command(b.key(b.PILOT, 7))
                            try:
                                observe("one_air_two_att", (0, 0), (ahrs,))
                            finally:
                                c.command(b.key(b.PILOT, 6))
                    observe("repaired_"+adc, (0, 0))
                # Restore the stock idle selection on the sensor row.
                c.command(b.key(b.PILOT, 3))
                c.command(b.key(b.PILOT, 6))
                observe("primary", (0, 0))
            finally:
                c.command(b.key(b.PILOT, 11))
            observe("returned", (0, 0))
    finally:
        t.pause(api, True, 10)
        after = c.read("restored")
        b.require(all(after[k] == first[k] for k in (*PRISTINE, "mode", "avionics", "paused",
                  "eis_fuel_stage", "eis_selected", "overlay", "pilot_overlay", "backup")),
                  "Restoration incomplete")
        b.require(all(s["initial"] == first["initial"] for s in log["observations"]),
                  "Initial fuel changed")
        burn = sum(first["tanks"])-sum(after["tanks"])
        b.require(abs(burn-(after["used"]-first["used"])) < .01, "Fuel counters disagree")
    if args.diagnostic:
        log["status"] = "diagnostic_only"
    else:
        b.require(not mismatch, f"Incorrect sensor paths {mismatch}")
        log["status"] = "passed"


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--version", required=True, type=int, choices=(139,))
    p.add_argument("--acf", required=True)
    p.add_argument("--diagnostic", action="store_true", help="Record the older shared-flag behavior")
    args = p.parse_args()
    if not t.field_trial(args.acf, args.version):
        p.error("Use a separate matching Field trial")
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[],
               commands=[], captures={}, inputs={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"adahrs.json").open("x", encoding="utf8") as f:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, f, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
