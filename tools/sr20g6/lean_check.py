"""Capture a mixture sweep on a dedicated, stabilized SR20 G6 simulator test flight."""
import argparse
import json
from pathlib import Path
import time

import engine_check as e
import trial as t


def run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api)
    egt = "sim/flightmodel2/engines/EGT_CYL_cel"
    override = t.REFS["mixture_override"]
    refs = [*e.GUARD, e.ASSIST_ON, e.DECLUTTER_ON, e.STAGE, t.MIXTURE, override,
            t.REFS["pa_ft"], t.REFS["map_inhg"], t.REFS["fuel_kg_s"], egt]
    api.require_datarefs(refs)
    initial = log["initial"] = api.get_batch(refs)
    if (e.check(initial, True) != "cruise" or not initial[e.SELECTED]
            or any(initial[k] for k in (e.EIS, e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON, override))
            or abs(initial[t.REFS["pa_ft"]]-6000) > 100
            or abs(initial[t.REFS["map_inhg"]][0]-22.3) > .15 or not .47 < initial[t.MIXTURE] < .55):
        raise RuntimeError("Use the paused 6000 ft, 22.3 inHg cruise card on the map")

    def key(cmd):
        api.command(cmd, .2)
        time.sleep(.6)

    def sample():
        s = api.get_batch(refs)
        if (e.check(s, False) != "cruise" or s[override] or not s[e.SELECTED]
                or s[e.EIS] != 3 or s[e.STAGE]):
            raise RuntimeError("Lost stable cruise or ENGINE selection")
        row = dict(time=s[t.REFS["time"]], mixture=s[t.MIXTURE], assist=s[e.ASSIST_ON],
                   egt_f=[v*1.8+32 for v in s[egt][:4]],
                   gph=s[t.REFS["fuel_kg_s"]][0]*600/t.KG)
        log["trace"].append(row)
        return row

    popup = False
    try:
        t.pause(api, False, 8)
        time.sleep(.8)
        key(e.KEY)
        sample()
        key(e.MFD)
        popup = True
        api.set_dataref(t.MIXTURE, .62)
        for _ in range(15):
            time.sleep(.4)
            sample()
        key(e.ASSIST)
        if not sample()["assist"]:
            raise RuntimeError("ASSIST did not engage")
        for step in range(1, 41):
            api.set_dataref(t.MIXTURE, .62-.005*step)
            time.sleep(.4)
            row = sample()
            if not row["assist"] or row["gph"] < 8:
                break
            if step >= 20:
                peaks = [max(r["egt_f"][i] for r in log["trace"] if r["assist"]) for i in range(4)]
                if min(a-b for a, b in zip(peaks, row["egt_f"])) > 15:
                    break
        e.screenshot(api, args.xplane/"Output/screenshots", args.out, "peaks", log, paused=False)
    finally:
        api.set_dataref(t.MIXTURE, initial[t.MIXTURE])
        try:
            if api.get_scalar(e.ASSIST_ON):
                key(e.ASSIST)
            if popup:
                key(e.MFD)
            if api.get_scalar(e.EIS) == 3:
                key(e.KEY)
        finally:
            t.pause(api, True, 8)
            after = log["restored"] = api.get_batch(refs)
            for r in (*e.RESTORE, e.ASSIST_ON, e.STAGE, t.MIXTURE):
                if abs(after[r]-initial[r]) > .001:
                    raise RuntimeError(f"Unexpected final state {r}")
    log["status"] = "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--xplane", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", trace=[], captures={})
    with (args.out/"lean.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16) as api:
                run(api, args, log)
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
