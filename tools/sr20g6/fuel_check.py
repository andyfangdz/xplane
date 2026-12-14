"""Exercise ENT confirmation after the stationary engine check in a dedicated hidden session."""
import argparse
import json
from pathlib import Path
import time

import engine_check as e
import trial as t


def run(api, log):
    api.refresh_catalogs()
    e.verify_aircraft(api)
    init, used, engine = [e.FUEL + n for n in ("init_kg", "sum_kg", "sum_engine_kg")]
    tanks = t.REFS["fuel"]
    refs = [*e.GUARD, e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON, init, used, engine, tanks]
    api.require_datarefs(refs)
    before = log["before"] = api.get_batch(refs)
    if (e.check(before, True) != "parked" or not before[e.SELECTED] or before[e.EIS]
            or any(before[r] for r in (e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON))):
        raise RuntimeError("Parked on the map with custom gauges required")

    def snapshot(stage):
        raw = api.get_batch(refs)
        if (e.check(raw, False) != "parked" or raw[e.STAGE] != stage or raw[e.EIS] != 3
                or not raw[e.SELECTED]):
            raise RuntimeError("Flight or fuel editor state changed")
        return raw

    def key(cmd):
        api.command(cmd, .18)
        time.sleep(.45)

    try:
        t.pause(api, False, 8)
        time.sleep(1)
        key(e.KEY)
        snapshot(0)
        key(e.FUEL_WB)
        snapshot(1)
        key(e.TABS)
        snapshot(1)
        key(e.MFD_CMD+"ent")
        log["review"] = snapshot(2)
        key(e.MFD_CMD+"ent")
        result = log["confirmed"] = snapshot(0)
        burn = sum(before[tanks])-sum(result[tanks])
        if (abs(result[init]-26*6*t.KG) > .001 or not 0 <= result[used] < .01
                or abs(result[engine][0]-result[used]) > .001 or not -.001 < burn < .05):
            raise RuntimeError("Unexpected initialization, used fuel or tank mass")
    finally:
        try:
            if api.get_scalar(e.STAGE) != 0:
                key(e.CLEAR)
            if api.get_scalar(e.EIS) == 3 and api.get_scalar(e.STAGE) == 0:
                key(e.KEY)
        finally:
            t.pause(api, True, 8)
            now = api.get_batch(refs)
            burn = sum(before[tanks])-sum(now[tanks])
            if not -.001 < burn < .1:
                raise RuntimeError("Unexpected physical fuel change")
            if abs(now[init]-before[init]) > .0001:
                # Reconcile only the three totalizer registers. Preserve the
                # fuel burned while the engine ran, including after reset.
                api.set_dataref(engine, [before[engine][0]+burn, *before[engine][1:]])
                api.set_dataref(used, before[used]+burn)
                api.set_dataref(init, before[init])
            after = log["restored"] = api.get_batch(refs)
            if (any(after[r] != before[r] for r in (*e.RESTORE, e.STAGE))
                    or abs(after[init]-before[init]) > .0001
                    or abs(after[used]-before[used]-burn) > .002
                    or abs(after[engine][0]-before[engine][0]-burn) > .002):
                raise RuntimeError("Totalizer or display not restored")
    log["status"] = "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    log = {"status": "incomplete"}
    with (args.out/"fuel.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16) as api:
                run(api, log)
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
