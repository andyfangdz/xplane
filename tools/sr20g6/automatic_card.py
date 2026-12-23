"""Exercise automatic AHRS transfer at idle on a disposable systems build.

Start after the idle card with both popups closed. Verify the native row
as well as the commanded state before using another source softkey.
"""
import time
from contextlib import contextmanager

import adahrs_card as a
import backup_card as b
from reversion_card import exercise
import sensor_labels as pixels
import trial as t


RADIO = "sim/cockpit2/radios/actuators/"
PROTECT = {
    "cdi": RADIO+"HSI_source_select_pilot",
    "squawk": RADIO+"transponder_code",
    "xpdr_mode": RADIO+"transponder_mode",
    "servos": "sim/cockpit2/autopilot/servos_on",
    "baro": "sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot",
}
EXTRA = {
    "gyro_flag": "sim/cockpit/gyros/gyr_flag", "spin": "sim/cockpit/gyros/gyr_spin",
    "oat1": "sim/operation/failures/rel_g_oat",
    "oat2": "sim/operation/failures/rel_tat_2",
    **{k: t.MOD+k for k in (*a.MONITORS, "ahrs_auto")},
}


def run(api, args, log):
    args.messages = False
    c = b.Displays(api, args, log)
    c.refs.update({**a.EXTRA, **EXTRA, **PROTECT})
    api.require_datarefs(c.refs.values())
    for cmd in a.BREAKER:
        b.require(t.MOD+cmd in api.commands, "Missing breaker control")
    first = c.read("initial")
    clean = (*a.PRISTINE, "mode", "eis_fuel_stage", "oat1", "oat2", "servos")
    sources = a.MONITORS[:4]
    b.require(first["paused"] and not any(first[k] for k in clean)
              and all(first[k] == 1 for k in sources) and first["standby_showing"]
              and first["backup"] == [0, 0] and not first["pilot_overlay"],
              "Requires healthy paused idle on primary sources")
    start = first["ahrs_auto"]
    frames = log["inputs"] = {}

    def ready():
        row = c.wait("aligned", lambda s: min(s["spin"][:2]) >= .97
                     and not any(s["gyro_flag"][:2]) and not any(s[k] for k in clean), 65)
        c.wait("settled", lambda s: s["seconds"] - row["seconds"] > 1.5)

    def key(number):
        c.command(b.key(b.PILOT, number))

    def see(label, target, opened=(0, 0), *, transfers=1, menu=False, oat=None):
        time.sleep(.52)
        row = c.shot(label)
        frames[label] = dict(target=target, opened=opened, transfers=transfers, menu=menu, oat=oat)
        if menu:
            native = pixels.highlights(pixels.frame_at(args.out, log, label))
            b.require(native == target, f"{label} native {native} expected {target}")
        b.require(tuple(row[k] for k in sources) == (*target, 1, 1) and
                  row["ahrs_auto"] == start + transfers, f"{label} automatic or selected sources")
        b.require(row["page1"] == "PFD - PFD" and row["pilot_overlay"] == 0
                  and all(row[k] == first[k] for k in PROTECT),
                  f"{label} unexpected PFD, radio, baro or servo change")
        if oat is None:
            b.require(not a.check(row, opened), f"{label} wrong sensor feed")
        else:
            bad = target[0] == oat
            b.require(row[f"oat{oat}"] == 6 and row[f"oat{3-oat}"] == 0
                      and not row["sensor_compare"] and row["eis_failed_inputs"] == (4 if bad else 0)
                      and row["eis_power_pct"] >= 0, label+" isolated temperature fault")

    @contextmanager
    def sensor_row(label, expected, opened=(0, 0)):
        key(3)
        see(label, expected, opened, menu=True)
        try:
            yield
        finally:
            # Only issue source keys after positive identification of SENSOR.
            for n in (3, 6, 11):
                key(n)

    try:
        t.pause(api, False, 10)
        c.normal()
        with c.window(b.PILOT):
            ready()
            see("ready", (1, 1), transfers=0)
            with a.pull(c, 0):
                see("automatic", (1, 2), (1, 0))
                # Inspect only, leave AHRS2 selected through repair.
                key(3)
                see("automatic_native", (1, 2), (1, 0), menu=True)
                key(11)
                with a.pull(c, 1):
                    see("total_loss", (1, 2), (1, 1))
                see("survivor_back", (1, 2), (1, 0))
            ready()
            see("after_repair", (1, 2))
            with sensor_row("repair_native", (1, 2)):
                key(6)
                see("primary_again", (1, 1), menu=True)
            ready()
            # Block a transfer while the pilot is on the sensor row.
            with sensor_row("manual", (1, 1)):
                with a.pull(c, 0):
                    see("in_menu", (1, 1), (1, 0), menu=True)
                    key(7)
                    see("manual_secondary", (1, 2), (1, 0), menu=True)
                    key(6)
                    see("pilot_overrode", (1, 1), (1, 0), menu=True)
            ready()
            with a.pull(c, 1):
                see("secondary_lost", (1, 1), (0, 1))
                with a.pull(c, 0):
                    see("no_alternate", (1, 1), (1, 1))
                see("primary_repaired_first", (1, 1), (0, 1))
            ready()
            with sensor_row("temperatures", (1, 1)):
                for side in (1, 2):
                    with c.failure(f"oat{side}"):
                        see(f"oat{side}_on_one", (1, 1), menu=True, oat=side)
                        key(4)
                        see(f"oat{side}_on_two", (2, 1), menu=True, oat=side)
                        key(3)
            see("normal_restored", (1, 1))
    finally:
        t.pause(api, True, 10)
        after = c.read("restored")
        b.require(all(after[k] == first[k] for k in (*clean, *PROTECT, *sources,
                  "avionics", "paused", "eis_selected", "pilot_overlay", "backup", "initial")),
                  "Restoration incomplete")
    log["status"] = "passed"


if __name__ == "__main__":
    exercise(run, "automatic.json", __file__, __doc__)
