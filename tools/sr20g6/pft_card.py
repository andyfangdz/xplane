"""Check the SR20 AFCS power cycle in a parked, isolated trial.

Start after idle.py. The ten physical panel light outputs are sampled
individually. Only the simulated breaker, AP DISC, backup key and display
windows are exercised. No engage command is sent in this experiment.
"""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_ground as g
import backup_card as b
from backup_card import require
from sensor_labels import frame_at
import trial as t

EXTRA = {k: t.MOD+"afcs_pft_"+k for k in
         ("state", "age", "passes", "failures", "alerts", "played", "inhibits")}
CLOSE = (0, 1, 2, 3, 4)
CASE = ("cycle", "interrupted")


def classify(image, multi):
    """Read the fixed status area in a standard English GDU popup."""
    d = 16 if multi else 0
    patch = image.crop((319+d, 119, 377+d, 132))
    def total(region, ok):
        return sum(n for n, rgb in region.getcolors(800) if ok(*rgb))
    def strong(r, g, b):
        return min(r, g, b) > 151
    def dark(r, g, b):
        # Fine black strokes are filtered to grey in the reduced popup.
        # Use the same intensity split for both polarities.
        return max(r, g, b) <= 151
    red = total(patch, lambda r, g, b: r > 166 and max(g, b) < 90)
    white = total(patch, strong)
    black = total(patch, dark)
    ink = strong if red > 400 else dark
    letters = [total(patch.crop((x, 0, x+10, 13)), ink) for x in (14, 24, 34)]
    edge = total(patch.crop((8, 0, 14, 13)), ink)+total(patch.crop((44, 0, 50, 13)), ink)
    result = "unknown"
    if red > 440 and min(letters) >= 5:
        result = "AFCS" if edge > 12 else "failed"
    elif white > 520 and min(letters) >= 12 and edge <= 8:
        result = "checking"
    elif red < 26 and white < 300:
        result = "clear"
    return dict(red=red, white=white, black=black, letters=letters, edge=edge, result=result)


def timeline(rows):
    # Collapse repeats. Allow asynchronous reads of simulation time and
    # outputs at the exact transition to differ by a single sample.
    states = []
    for r in rows:
        if not states or r["state"] != states[-1]:
            states.append(r["state"])
    require(tuple(states) == CLOSE, "Unexpected test sequence "+str(states))
    testing = [s for s in rows if s["state"] == 2]
    require(len(testing) >= 12 and 10 <= max(s["age"] for s in testing) <= 15,
            "Did not observe full white PFT interval")
    lit = [s for s in rows if g.lamps_on(s)]
    require(len(lit) >= 6, "Missing ten-lamp test")
    start, end = lit[0]["seconds"], lit[-1]["seconds"]
    require(1.65 <= end-start <= 2.16, f"Lamp interval {end-start:.3f} s")
    require(not any(s["state"] in (0, 1, 5) or s["state"] == 2 and s["age"] < 11.7
                    for s in lit), "Early lamp test")
    for s in rows:
        if s["state"] == 3 and .26 < s["age"] < 1.74:
            require(g.lamps_on(s), "Missing or dim lamp during test")
        if s["state"] == 4 or (s["state"] == 2 and s["age"] < 11.7):
            if s["seconds"] < start-.25 or s["seconds"] > end+.25:
                require(all(s["lamp_"+k] < .02 for k in g.LIGHTS), "Spurious lamp outside test")
    return dict(check_s=max(s["age"] for s in testing), on_s=end-start, count=len(lit))


def verify(log, folder):
    multi = log["case"] == "interrupted"
    expected = dict(normal="clear", open="AFCS", restart="AFCS", test="checking", ready="clear")
    if multi:
        expected.update(failed="failed", held="failed", retry="checking")
    require(set(expected) == set(log["captures"]), "Incomplete capture sequence")
    for name, word in expected.items():
        item = log["captures"][name]
        got = classify(frame_at(folder, log, name), multi)
        require(item["multi"] == multi and item["mark"] == got and got["result"] == word,
                f"{name} expected {word}, observed {got}")
    rows = log["observations"]
    before, after = rows[0], rows[-1]
    require(after["state"] == 4 and after["paused"] and not after["breakers_open"]
            and not after["disc_held"] and not after["afcs_faults"] and after["backup"] == [0, 0],
            "Incomplete restoration")
    require(all(not row["servos"] and not row["flight_director_mode"] and not row["ap_disc_cause"]
                and row["ap_disc_events"] == before["ap_disc_events"] and row["inhibits"] == before["inhibits"]
                for row in rows), "Unexpected guidance or disconnect activity")
    if multi:
        failed = [s for s in rows if s["state"] == 5]
        require(failed and failed[-1]["seconds"]-failed[0]["seconds"] > 13
                and not any(g.lamps_on(s) for s in failed)
                and sum(s["disc_held"] for s in failed) >= 1, "No evidence of latched failure")
        require(all(s["state"] == 5 for s in rows[rows.index(failed[0]):rows.index(failed[-1])+1]),
                "Failure cleared while power remained")
    for k, delta in (("passes", 1), ("failures", int(multi)), ("alerts", 1+int(multi))):
        require(after[k]-before[k] == delta, f"{k} change {after[k]-before[k]} expected {delta}")
    start = next(i for i, row in enumerate(rows) if row["label"] == "retest_off")
    return timeline(rows[start:])


class Card(g.Ground):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        require(not self.refs.keys() & EXTRA.keys(), "Preflight channel collision")
        self.refs.update(EXTRA)
        self.api.require_datarefs(EXTRA.values())
        self.multi = args.case == "interrupted"

    def picture(self, key):
        item = self.snapshot(key, self.multi)
        item["mark"] = classify(frame_at(self.args.out, self.log, key), self.multi)
        print(key, item["before"]["state"], item["after"]["state"], item["mark"], flush=True)
        return item

    def run_cycle(self):
        # The combined MFD shares the same status slot and acknowledgement.
        with (self.backup() if self.multi else nullcontext()), self.window(b.MULTI if self.multi else b.PILOT):
            self.picture("normal")
            with self.power_off():
                self.picture("open")
                if not self.multi:
                    self.read("retest_off")
            self.picture("restart")
            self.wait("observe_test", lambda s: s["state"] == 2, 4)
            self.picture("test")
            if self.multi:
                a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=.85, wait=.1)
                self.watch("press", 1.1)
                self.picture("failed")
                self.watch("released", 13)
                self.picture("held")
                with self.power_off():
                    self.read("retest_off")
                self.wait("retry_check", lambda s: s["state"] == 2, 5)
                self.picture("retry")
            end = time.monotonic() + 35
            while time.monotonic() < end:
                s = self.read("observe")
                if s["state"] == 4:
                    break
                require(s["state"] in (2, 3), "Unexpected state "+str(s["state"]))
                time.sleep(.025)
            else:
                raise TimeoutError("PFT did not finish")
            self.watch("after_lamps", 1.25)
            self.picture("ready")


def run(api, args, log):
    c = Card(api, args, log)
    first = c.read("start")
    require(first["paused"] and first["avionics"] and first["autopilot_has_power"]
            and first["backup"] == [0, 0] and not first["mode"] and not first["flight_director_mode"]
            and not any(first[k] for k in g.CLEAN), "Requires the parked and paused trial")
    try:
        t.pause(api, False, 10)
        c.normal()
        c.wait("initial", lambda s: min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2])
               and s["state"] == 4 and s["brightness"] > .05, 45)
        c.run_cycle()
    finally:
        t.pause(api, True, 10)
        c.read("restored")
    log["timing"] = verify(log, args.out)
    log["status"] = "passed"
    print(log["timing"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", choices=CASE, required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a dedicated 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"pft.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
