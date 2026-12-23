"""Interrupt only AHRS 1 after preselecting both alternate display sources.

Compare this trace to the dual ADAHRS 1 breaker loss and the ADC-only
flight. No command to engage or recapture any mode is issued here.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
from afcs_esp import hidden
import air_sensors as air
from backup_card import require
import cas_card as cas
import trial as t


class Preselected(air.Flight):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update({k: t.MOD+k for k in air.WARN})
        self.refs["disc_held"] = t.MOD+"disconnect_held"
        self.refs.update({k: v for k, v in cas.REFS.items() if k.startswith("line_") or k == "cas_chimes"})
        api.require_datarefs(set(self.refs.values()))
        require(a.YOKE_DISCONNECT in api.commands, "No acknowledgement command")

    def fault(self, case):
        require(case == "alternate", "Use both secondaries")
        return super().fault("ahrs1")

    def shot(self, name, expected, timed=None):
        if name == "verify" and self.api.get_scalar(self.refs["ap_disc_cause"]):
            self.warning(expected)
        super().shot(name, expected, timed=timed)
        item = self.log["captures"][name]
        item["ap_pixels"] = air.ap_pixels(air.pixels.frame_at(self.args.out, self.log, name))
        row = item["before"]
        require(row["adc1"] == row["adc2"] == row["ahrs2"] == 0 and not row["breakers_open"],
                "Unrelated instrument loss")
        print(name, "AHRS1, AP, FD, cause", *(row[k] for k in
              ("ahrs1", "servos", "flight_director_mode", "ap_disc_cause")), cas.lines(row), flush=True)

    def run(self):
        s = self.read("before", paused=True)
        require(not s["disc_held"] and not s["ap_disc_cause"], "Existing AP alert or grip press")
        super().run()
        if self.args.check:
            air.validate_flight(self.log)
            for name, item in self.log["captures"].items():
                expected = {"AP/PFD DIF ADC", "AP/PFD DIF AHRS"} if name == "preselected" else set()
                for s in (item["before"], item["after"]):
                    labels = {k for k, _, _ in cas.lines(s) if k.startswith("AP/PFD") or k == "NO ADC MODES"}
                    require(labels == expected, name+" unexpected or retained AP source caution")
            self.log["status"] = "passed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true", dest="check", help="Require AP drop, warning and source cues")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, first="u"):
        p.error("Use a separate 1.39U or later systems trial")
    hidden(args)
    args.case, args.verify = "alternate", False
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case="ahrs1", verify=args.check, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"alternate.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                Preselected(api, args, log).run()
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
