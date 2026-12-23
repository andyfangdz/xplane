"""Measure a second manual sequence after the blue button in a 1.39 trial.

An offshore diagnostic only. Select VS, set zero on the new VS dial,
then press ALT ARM once if armed to see whether this installation permits
cancellation. No servo, axis, attitude or AP-state writes.
"""
import afcs_card as a
from afcs_level import REFS, Level, main
from backup_card import require


RATE = "sim/autopilot/vertical_speed"
ARM = "sim/autopilot/altitude_arm"


class Diagnostic(Level):
    def watch(self, name, duration):
        if name != "roll":
            return super().watch(name, duration)
        s = self.read("native")
        require(s["servos"] and s["vertical_mode"] == 3 and s["heading_mode"] == 0
                and abs(s["pitch_ref"]-1.) < .1 and abs(s["roll_ref"]) < .1,
                "Unexpected native LVL")
        a.key(self.api, self.log, RATE, duration=.12, wait=.08)
        s = self.read("synchronized")
        require(s["servos"] and s["vertical_mode"] == 4 and s["heading_mode"] == 0
                and -1050 < s["vvi_dial_fpm"] < -100, "Unexpected VS")
        self.api.set_dataref(REFS["vvi_dial_fpm"], 0.)
        s = super().watch("zero", .2)
        require(s["servos"] and s["vertical_mode"] == 4 and s["heading_mode"] == 0
                and abs(s["vvi_dial_fpm"]) < .01, "Zero not selected")
        if s["altitude_hold_armed"] == 1 and s["alt_status"] == 1:
            a.key(self.api, self.log, ARM, duration=.12, wait=.08)
        s = super().watch(name, duration)
        print("VS ALT status", s["altitude_hold_armed"], s["alt_status"], flush=True)
        return s


if __name__ == "__main__":
    main(Diagnostic, (RATE, ARM))
