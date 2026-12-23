"""Repeat the parked NAV test with a temporary KMMU GPS Direct-To.

Disposable sessions only. No route files. Require an empty GPS indication
at KCDW, use the native GCU, discard the scene after the capture.
"""
import argparse
import json
from pathlib import Path
import time

import director_nav as nav
from director_nav import g, t

DEST = "KMMU"
WB = g.a.wb
GCU = WB.GCU
DIRECT, ENT = (WB.e.MFD_CMD+k for k in ("direct", "ent"))
FMS = GCU+"fms"
EXTRA = {k: g.a.REFS[k] for k in ("gps_id", "gps_seq", "gcu", "overlay", "menu")}
KEYS = [DIRECT, FMS, ENT, *(GCU+c for c in DEST)]


def check_start(r):
    nav.guard(r)
    if (r["source"] != 2 or r["gps_id"] or r["gps_seq"] or r["gps_nm"] > .01 or r["gps_flag"]
            or r["overlay"] or r["menu"] or r["flight_director_mode"] or r["gps1_failed"]
            or r["gps2_failed"] or abs(r["latitude"]-40.8783) > .003
            or abs(r["longitude"]+74.2784) > .003):
        raise ValueError("Require the KCDW 22 parked scene with an empty GPS source")


def active(r):
    return r["gps_id"] == DEST and nav.guidance(r) and r["gps_flag"] == 1 and 6. < r["gps_nm"] < 12.


def sequence(commands):
    """Only allow Direct-To, the fixture identifier and up to three confirmations."""
    keys = list(commands)
    if keys[:1] == [FMS]:
        keys.pop(0)
    if keys[:1] != [DIRECT]:
        return False
    keys.pop(0)
    if keys[:1] == [FMS]:
        keys.pop(0)
    return (keys[:4] == [GCU+c for c in DEST]
            and 5 <= len(keys) <= 7 and all(k == ENT for k in keys[4:]))


def review(log, folder):
    if (log.get("script_sha256") != g.sha(__file__) or log["parked_sha256"] != g.sha(nav.__file__) or log["route_refs"] != EXTRA
            or log["selected_ft"] != 600 or not sequence(log["route_commands"])):
        raise ValueError("Unexpected Direct-To inputs or reader")
    check_start(log["route_start"])
    end = log["route_end"]
    nav.guard(end)
    if (not active(end) or end["overlay"] or end["menu"] or end["flight_director_mode"]
            or not all(active(s) for s in [*log["trace"], *log["bracket"]])):
        raise ValueError("Temporary GPS leg unavailable or changed")
    r = nav.review(log | {"script_sha256": log["parked_sha256"]}, folder)
    if not r["gps_available"]:
        raise ValueError("Invalid GPS source")
    return dict(r, destination=DEST, distance_nm=end["gps_nm"])


class Direct(nav.Parked):
    def read(self, paused=False):
        api = self.api
        api.require_datarefs(EXTRA.values())
        raw = api.get_batch([*nav.REFS.values(), *EXTRA.values()])
        row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v]
               for k, v in (nav.REFS | EXTRA).items() if k != "gps_id"}
        row["gps_id"] = WB.nav_id(raw)
        nav.guard(row, paused)
        return row

    def observe(self, key):
        if key == "prepared":
            self.route()
        return super().observe(key)

    def route(self):
        api, log = self.api, self.log
        if any(c not in api.commands for c in KEYS):
            raise ValueError("Native GCU unavailable")
        first = log["route_start"] = self.read()
        check_start(first)
        keys = log["route_commands"] = []

        def press(c):
            self.card.verify()
            s = self.read()
            if s["flight_director_mode"] or s["menu"] or s["source"] != 2:
                raise ValueError("Unexpected mode or source during entry")
            if c not in (FMS, DIRECT) and s["overlay"] != 2:
                raise ValueError("Direct-To window not active")
            if c == DIRECT and s["overlay"]:
                raise ValueError("Unexpected MFD page")
            letter = c.startswith(GCU) and c != FMS
            api.command(c, .06 if letter else .14)
            keys.append(c)
            time.sleep(.15 if letter else .38)

        if first["gcu"]:
            press(FMS)
        if api.get_scalar(WB.MODE) != 0:
            raise ValueError("Keypad not in FMS mode")
        press(DIRECT)
        if api.get_scalar(WB.MODE) != 0:
            press(FMS)
        for char in DEST:
            press(GCU+char)
        for _ in range(3):
            if api.get_scalar(WB.e.OVERLAY) != 2:
                break
            press(ENT)
        if not sequence(keys):
            raise ValueError("Incomplete Direct-To")
        for _ in range(20):
            s = log["route_end"] = self.read()
            if not s["overlay"] and active(s):
                return
            time.sleep(.15)
        raise RuntimeError("No valid KMMU leg")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", type=int, choices=(138,), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--acf", choices=sorted(nav.TRIALS), required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shots", type=Path, required=True)
    args = p.parse_args()
    if not args.shots.is_dir():
        p.error("Require the session screenshot folder")
    args.mode, args.baseline = "ground", False
    args.out.mkdir(parents=True)
    log = dict(selected_ft=600, version=138, acf=args.acf, status="incomplete", captures={},
               request=g.e.scene(args.acf, True), sources=g.hashes(), route_refs=EXTRA,
               script_sha256=g.sha(__file__), parked_sha256=g.sha(nav.__file__), commands=[], trace=[])
    with (args.out/"director-direct.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=35, workers=18) as api:
                Direct(api, args, log).run()
            log["result"] = review(log, args.out)
            log["status"] = "observations_only"
            print(log["result"])
        except Exception as exc:
            log.update(error=repr(exc), status="rejected")
            raise
        finally:
            json.dump(log, stream, allow_nan=False)


if __name__ == "__main__":
    main()
