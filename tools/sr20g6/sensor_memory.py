"""Compare native PFD source retention with the Field display after interruptions.

Use only after the idle card on a separate hidden systems trial. All
selections are made on the native SENSOR row. The exercise records
disagreements without treating an unverified highlight as a valid source.
"""
import time

import adahrs_card as a
import backup_card as b
from lifecycle import verify_aircraft
from reversion_card import exercise
import sensor_labels as pixels
import trial as t


def run(api, args, log):
    args.messages = False
    c = b.Displays(api, args, log)
    c.refs.update(a.EXTRA)
    c.refs.update({k: t.MOD+k for k in (*a.MONITORS, "ahrs_auto")})
    api.require_datarefs(c.refs.values())
    first = c.read("initial")
    b.require(first["paused"] and not any(first[k] for k in a.PRISTINE)
              and not first["mode"] and not first["eis_fuel_stage"]
              and first["backup"] == [0, 0] and not first["pilot_overlay"]
              and b.d.TOGGLE in api.commands, "Requires stationary healthy Field trial")

    mismatches = log["differences"] = {}
    selected = log["sources"] = {}

    def key(*codes):
        for n in codes:
            c.command(b.key(b.PILOT, n), .38)

    def see(label):
        row = c.shot(label)
        b.require(row["page1"] == "PFD - PFD" and row["pilot_overlay"] == 0
                  and not row["mode"] and row["backup"] == [0, 0], "Not a normal PFD")
        observed = pixels.highlights(pixels.frame_at(args.out, log, label))
        recorded = tuple(row[k] for k in a.MONITORS[:2])
        selected[label] = dict(native=observed, tracked=recorded)
        if observed != recorded:
            mismatches[label] = selected[label]
        return observed

    def cycle(change=False):
        verify_aircraft(api, args.acf)
        enabled = t.MOD+"enabled"
        b.require(api.get_scalar(enabled) == 1, "Field already off")
        try:
            api.set_dataref(enabled, 0.)
            time.sleep(.65)
            b.require(api.get_scalar(enabled) == 0, "Did not release Field")
            if change:
                # The caller has already verified the two highlights.
                key(3, 6)
        finally:
            verify_aircraft(api, args.acf)
            api.set_dataref(enabled, 1.)
            time.sleep(1.25)
            b.require(api.get_scalar(enabled) == 1, "Field did not recover")

    try:
        t.pause(api, False, 10)
        c.normal()
        with c.window(b.PILOT):
            key(3)
            b.require(see("before") == (1, 1), "Start on primary sources")
            try:
                key(4, 7)
                b.require(see("secondaries") == (2, 2), "Missing secondary selections")
                try:
                    c.command(b.d.TOGGLE)
                    b.require(api.get_scalar(t.MOD+"eis_selected") == 0, "Comparison unavailable")
                    key(3)
                finally:
                    if api.get_scalar(t.MOD+"eis_selected") == 0:
                        c.command(b.d.TOGGLE)
                see("custom_restored")
                key(4, 7)
                see("pre_suspend")
                cycle()
                see("suspended")
                key(4, 7)
                see("pre_disabled_edit")
                cycle(change=True)
                see("disabled_edit")
                key(4, 7)
                see("pre_failure")
            finally:
                key(11)
            with c.failure("pfd"):
                time.sleep(1.5)
            c.normal()
            time.sleep(1.)
            key(3)
            see("display_restored")
            key(3, 6)
            b.require(see("primary") == (1, 1), "Primary sources not restored")
            key(11)
    finally:
        t.pause(api, True, 10)
        after = c.read("restored")
        b.require(all(after[k] == first[k] for k in (*a.PRISTINE, *a.MONITORS[:4], "mode",
                  "avionics", "paused", "eis_fuel_stage", "eis_selected", "pilot_overlay",
                  "backup", "initial")), "Restoration incomplete")
    log["status"] = "diagnostic_only" if mismatches else "passed"


if __name__ == "__main__":
    exercise(run, "memory.json", __file__, __doc__)
