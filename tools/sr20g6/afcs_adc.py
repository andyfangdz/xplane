"""Probe native G1000 air-data modes with and without a failed ADC 1.

For an isolated offshore systems trial only. Issue exactly one pilot
mode selection on each run, after taking a record of the PIT reversion.
Keep power unchanged and preselect 7000 before taking measurements
to exclude an unrelated recapture. Keep all screenshots.
"""
import argparse
import hashlib
import json
from pathlib import Path

from afcs_esp import hidden
import air_sensors as sensors
from backup_card import require
import cas_card as cas
import capture
import trial as t

TIMING = {"primary": "loss", "secondary": "reselected", "repaired": "healthy_again"}
KEYS = {name: "sim/GPS/g1000n1_"+name for name in ("alt", "vs", "flc")}
DATA = ("cas_window", "cas_warnings", "cas_cautions", "cas_chimes", "cas_softkey", "cas_practice",
        "cas_unacked", *(f"line_{i}" for i in range(cas.LINES)))


class Selection(sensors.Flight):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update({k: cas.REFS[k] for k in DATA})
        self.refs.update({k: t.MOD+k for k in sensors.WARN})
        api.require_datarefs(set(self.refs.values()))
        require(KEYS[args.key] in api.commands, "Missing G1000 command")

    def wait(self, label, seconds, condition=None):
        if label == "ready":
            seconds = 25
        return super().wait(label, seconds, condition)

    def alerts(self, expected):
        require(not self.menu, "Use the top-level pilot alert key")
        flags = self.read("caution")
        require(cas.lines(flags) == [("NO ADC MODES", cas.CAUTION, False)]
                and flags["cas_softkey"] == cas.CAUTION and not flags["cas_window"],
                "Expected only NO ADC MODES on the pilot display")
        # A new caution opens Alerts on the acknowledgement press.
        # The second press closes it. Keep the sensor and mode checks
        # on both sides, including the frame while the list is open.
        try:
            self.command(cas.SOFTKEY, .5)
            s = self.read("expanded", alerts=True)
            require(not s["cas_unacked"] and not s["cas_softkey"], "Acknowledgement failed")
            capture.screenshot(self.api, self.args.xplane/"Output"/"screenshots", self.args.out,
                               "alerts", self.log, paused=False)
            after = self.read("expanded_after", alerts=True)
            frame = sensors.pixels.frame_at(self.args.out, self.log, "alerts")
            self.log["captures"]["alerts"].update(
                before=s, after=after, selected=expected, opened=self.opened.copy(),
                external=self.external, menu=False,
                errors=sensors.shot_checks(frame, expected, self.opened, self.external, False))
        finally:
            if self.api.get_scalar(self.refs["cas_window"]) == self.api.get_scalar(self.refs["pfd_overlay"]) == 1:
                self.command(cas.SOFTKEY, .4)
        self.read("closed")
        super().shot("acknowledged", expected)

    def shot(self, name, expected, timed=None):
        super().shot(name, expected, timed=timed)
        if name != TIMING[self.args.source]:
            return
        s = self.log["captures"][name]["after"]
        fault = self.args.source != "repaired"
        require(s["adc1"] == (6 if fault else 0) and s["adc2"] == 0
                and s["vertical_mode"] == 3 and s["servos"] and s["heading_mode"] == 1
                and not s["cas_practice"] and not s["cas_warnings"] and not s["ap_disc_cause"],
                "Need HDG/PIT after ADC 1 loss")
        if self.args.ack_first:
            self.alerts(expected)
        self.command(KEYS[self.args.key], 0.)
        # A rejected key can change the host mode for less than one full
        # instrument poll. Take a short burst of small, read-only samples.
        watch = ("time", "servos", "adc1", "vertical_mode", "pitch_status", "altitude_hold_armed",
                 "line_0", "cas_chimes", "cas_unacked", "cas_softkey")
        edge = self.log["key_edge"] = []
        for _ in range(8):
            state = self.api.get_batch(self.refs[k] for k in watch)
            edge.append({k: state[self.refs[k]] for k in watch})
        self.wait("response", 1.25)
        super().shot("result", expected)
        if (not self.args.ack_first and self.args.check
                and self.args.source == "primary" and self.args.key == "alt"):
            self.alerts(expected)


def summarize(log):
    source = log["source"]
    entry = log["captures"][TIMING[source]]["after"]
    result = log["captures"]["result"]["before"]
    trace = [x for x in log["trace"] if x["phase"] == "response"]+[result]
    require(len(trace) >= 4 and all(x["adc1"] == entry["adc1"] and x["adc2"] == 0
            and x["adc_source"] == entry["adc_source"] and x["servos"] and x["heading_mode"] == 1
            and x["flight_director_mode"] == 2 and not x["ap_disc_cause"] for x in trace),
            "Insufficient observations or unstable heading, servo, disconnect or sensor state")
    return dict(vert=sorted({x["vertical_mode"] for x in trace}), mode=result["vertical_mode"],
                armed=result["altitude_hold_armed"], alerts=cas.lines(result),
                samples=len(trace), duration=result["time"]-entry["time"])


def verify(log, folder):
    key, source = log["key"], log["source"]
    active = source != "repaired"
    mode = {"alt": 6, "vs": 4, "flc": 5}[key]
    captures = log["captures"]
    first = log.get("ack_first", False)
    seen = first or (source == "primary" and key == "alt")
    required = {"healthy", "loss", "native", "reselected", "verify", "restored", "healthy_again", "result"}
    if seen:
        require(log["commands"].count(cas.SOFTKEY) == 2, "Unexpected Alerts key sequence")
        required.update({"acknowledged", "alerts"})
    require(captures.keys() == required and log["restored_dial"] == 6000.
            and log["commands"].count(KEYS[key]) == 1, "Incomplete check or preselection restoration")
    before = [s for s in log["trace"] if s["phase"] == "ready"][-1]
    base = before["cas_chimes"]
    expected = 3 if active else mode
    require(log["observation"]["vert"] == [expected], "Mode key response")
    edge = log["key_edge"]
    require(len(edge) == 8 and all(s["servos"] == 1 and s["adc1"] == 6*active for s in edge),
            "Missing key observations or uncommanded disconnect")
    if active:
        require(all(s["line_0"] == (1232 if first else 232) and s["cas_chimes"] == base+1
                    and s["cas_unacked"] == (0 if first else 1) for s in edge),
                "Continuous NO ADC MODES lost or announced twice during a key press")
    for name, item in captures.items():
        ap = sensors.ap_pixels(sensors.pixels.frame_at(folder, log, name))
        require(ap["ap"] and not ap["fd"] and ap["green"] > 54 and ap["red"] < 12, name+" AP label")
        failed = name in ("loss", "native", "reselected", "acknowledged", "alerts") or (active and name == "result")
        ack = seen and (name in ("native", "reselected", "acknowledged", "alerts") or first and name == "result")
        expected_mode = 6 if name == "healthy" else (expected if name == "result" else 3)
        for s in (item["before"], item["after"]):
            require(s["adc1"] == 6*failed and not s["adc2"] and s["ap_disc_cause"] == 0
                    and s["servos"] and s["flight_director_mode"] == 2 and s["heading_mode"] == 1
                    and s["vertical_mode"] == expected_mode and s["altitude_dial_ft"] == 7000.
                    and s["cas_window"] == s["pfd_overlay"] == int(name == "alerts"),
                    name+" mode, dial, alert window or sensor change")
            line = [row for row in cas.lines(s) if row[0] == "NO ADC MODES"]
            require(line == ([("NO ADC MODES", cas.CAUTION, ack)] if failed else []),
                    name+" NO ADC MODES")
            if failed:
                require(s["altitude_hold_armed"] and s["pitch_status"] == 2
                        and s["cas_chimes"] == base+1 and s["cas_softkey"] == (0 if ack else cas.CAUTION),
                        name+" repeated tone request, incorrect annunciation or loss of PIT/ALTS")
    require(all(s["servos"] and s["heading_mode"] == 1 and s["flight_director_mode"] == 2
                and not s["ap_disc_cause"] and s["ap_disc_events"] == before["ap_disc_events"]
                and (s["adc1"] != 6 or s["vertical_mode"] == 3) for s in log["trace"]),
            "Transient loss of HDG or uncommanded mode during failure")
    require(not log["after"]["pfd_overlay"] and not log["after"]["cas_window"], "Left Alerts open")
    log["status"] = "passed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--source", choices=tuple(TIMING), required=True)
    p.add_argument("--key", choices=tuple(KEYS), required=True)
    p.add_argument("--verify", action="store_true", dest="check", help="Check ADC modes and CAS on 1.39V+")
    p.add_argument("--ack-first", action="store_true", help="Acknowledge NO ADC MODES before trying a pilot key")
    args = p.parse_args()
    if args.ack_first and args.source != "primary":
        p.error("--ack-first requires --source primary")
    if not t.field_trial(args.acf, 139, first="u"):
        p.error("Use a separate 1.39U or later systems trial")
    hidden(args)
    # The sensor verifier requires an unchanged mode after repair. This
    # separate exercise explicitly presses a mode key and checks its effect.
    args.case, args.verify = "adc1", False
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, verify=args.check, source=args.source,
               key=args.key, ack_first=args.ack_first, trace=[], commands=[], captures={}, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"adc.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                flight = Selection(api, args, log)
                with sensors.separated_target(flight):
                    flight.run()
            log["observation"] = summarize(log)
            if args.check:
                verify(log, args.out)
            else:
                log["status"] = "observed"
            print(log["observation"], flush=True)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
