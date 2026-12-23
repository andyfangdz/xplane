"""Review the native amber DR indications and Field fuel dependencies.

Use a finished afcs_card.py --gps-only --capture --receiver-pairs run on
the offshore KLAX leg. Native CDI and route datarefs can stay valid during
dead reckoning. Read the display itself at both loss and recovery. The
thresholds apply only to these English 1296 x 759 popups and this view.
"""
from argparse import ArgumentParser
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

PHASES = {
    "both_working": 3, "gps2_failure": 1, "gps1_failure": 2,
    "dual_gps_failure": 0, "after_repair": 3,
}
# Sample amber in the DR marking and the corresponding data bar.
# Enforce separate minima on the D and R to reject a stray line.
AREAS = {
    "pfd": {"D": (601, 500, 612, 516), "R": (612, 500, 625, 516),
            "leg": (661, 66, 851, 93)},
    "mfd": {"D": (704, 394, 716, 410), "R": (716, 394, 729, 410),
            "leg": (436, 69, 882, 90)},
}


def pixels(frame, box):
    colors = frame.crop(box).getcolors(50000)
    return sum(n for n, (r, g, b) in colors if r > 155 and g > 141 and b < 95)


def classify(side, frame):
    if frame.size != (1296, 759):
        raise ValueError("Unexpected popup dimensions")
    counts = {name: pixels(frame, box) for name, box in AREAS[side].items()}
    # A missing or black display is not a successful recovery.
    x = 220 if side == "pfd" else 192
    header = frame.crop((x, 69, x+125, 111))
    bright = sum(n for n, c in header.getcolors(10000) if max(c) >= 165)
    if bright < 80:
        raise ValueError(f"Dark or misplaced {side} display")
    if min(counts["D"], counts["R"]) >= 16 and counts["leg"] >= 250:
        return True, counts
    if max(counts["D"], counts["R"]) < 9 and counts["leg"] < 24:
        return False, counts
    raise ValueError(f"Ambiguous {side} annunciation {counts}")


def expected_solution(mask, field, legacy):
    # On a G-or-later trial, exercise the X1000 all-position failure as
    # a separate negative control. Early trials assumed GPS 2 navigated.
    return mask if field or legacy or mask & 1 else 0


def check_edge(name, s, mask, field=False, legacy=None):
    """Mode selection, receiver condition and flight estimates are separate."""
    errors = []
    if legacy is None:
        legacy = not field and "gps_solution" not in s
    solution = expected_solution(mask, field, legacy)
    outages = 3 ^ mask
    selectors = (0 if mask & 1 else 6, 0 if mask & 2 else 6)
    if field:
        selectors = (6 if not mask else 0, 0)
    if not legacy:
        if s.get("gps_solution") != solution:
            errors.append(name+" usable solution mismatch")
        commanded = (outages & 1, outages >> 1) if field else (0, 0)
        if (s.get("fault_gps1"), s.get("fault_gps2")) != commanded:
            errors.append(name+" incorrect receiver commands")
        # In J and later, a native common signal failure must also
        # announce GPS NAV LOST even if the hardware mask still says 2.
        lost = not solution if "gps_reversions" in s else not mask
        if int(s.get("cas_message_active", -1)) & 15 != outages + 8*int(lost):
            errors.append(name+" wrong GPS messages")
        if s["source"] != 2 or s["gps_id"] != "KLAX":
            errors.append(name+" unintended route or CDI change")
        if solution and name.startswith(("gps1_failure_", "gps2_failure_", "both_working_")) and (not s["servos"] or 2 not in (s["nav_status"], s["gpss_status"])):
            errors.append(name+" lost single-receiver GPS tracking")
    if (s["gps1_failed"], s["gps2_failed"]) != selectors:
        errors.append(name+" unexpected receiver failure state")
    if s["gps_sources"] != mask:
        errors.append(name+" path mismatch")
    for k in ("fuel_economy", "fuel_range_nm"):
        if not (s[k] > 0 if solution else s[k] == -1):
            errors.append(f"{name} {k}={s[k]}")
    if not s["fuel_endurance_hr"] > 0:
        errors.append(name+" lost independent endurance")
    return errors


def reversion(meta, initial, phase, field):
    """A single loss of coupled GPS reverts the lateral axis only."""
    expected = phase in ("dual_gps_failure", "integrity", "after_repair") or (
        phase == "gps1_failure" and not field)
    errors = []
    for edge in ("before", "after"):
        s = meta[edge]
        if (s["gps_reversions"] - initial["gps_reversions"] != int(expected)
                or s["gps_revert_blocked"] != initial["gps_revert_blocked"]):
            errors.append(f"{phase} {edge} wrong reversion count")
        if s["servos"] != 1 or (s["vertical_mode"], s["alt_status"]) != (6, 2):
            errors.append(f"{phase} {edge} lost ALT or servos")
        if expected:
            if (s["heading_mode"] != 0 or s["roll_status"] != 2
                    or s["nav_status"] or s["gpss_status"] or abs(s["roll_reference"]) > .1):
                errors.append(f"{phase} {edge} lateral axis did not stay in level ROL")
        elif s["heading_mode"] != 2 or s["nav_status"] != 2:
            errors.append(f"{phase} {edge} lost GPS tracking too early")
    return errors


def integrity(frame, expected):
    """Read the lower-left HSI badge, away from DR and the course arrow."""
    from sensor_labels import counts
    got = counts(frame, 233, 640, 98 if expected == "recovered" else 86)
    if expected == "lost":
        return got["amber"] > .46 and got["dark"] > .045
    if expected == "recovered":
        return got["white"] > .035 and got["dark"] > .48 and got["amber"] < .02
    return got["amber"] < .22 and got["white"] < .03


def review(folder, baseline=False):
    log = json.loads((folder/"afcs.json").read_text(encoding="utf8"))
    if (log["status"] != "observations_only" or log.get("pending") or log.get("cleanup_errors")
            or not log["capture"] or not log["gps_failure"] or not log["after"]["paused"]
            or not log["observations"]["failure_nav_capture"]
            or not log["observations"]["failure_recovery"]):
        raise ValueError("Requires a completed GPS exercise with restored HDG/ALT")
    phases = {"dual_gps_failure": 0, "after_repair": 3} if baseline else PHASES
    names = {phase+"_"+side for phase in phases for side in AREAS}
    check_integrity = "gps_integrity_s" in log.get("refs", {})
    if check_integrity:
        names.add("integrity_pfd")
        phases = {**phases, "integrity": 3}
    if set(log["captures"]) != names | {"dual_gps_failure_engine", "dual_gps_failure_guidance"}:
        raise ValueError("Incomplete or unexpected set of captures")
    field = log.get("field_receivers", False)
    legacy = not field and "gps_solution" not in log.get("refs", {})
    issues = []
    rows = {}
    for name, meta in log["captures"].items():
        phase, side = name.rsplit("_", 1)
        raw = (folder/(name+".png")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
            raise ValueError(f"Changed capture {name}")
        for k in ("before", "after"):
            issues.extend(check_edge(name+" "+k, meta[k], phases[phase], field, legacy))
        if "gps_reversions" in log.get("refs", {}):
            issues.extend(reversion(meta, log["initial"], phase, field))
        if side in AREAS:
            with Image.open(BytesIO(raw)) as frame:
                frame = frame.convert("RGB")
                shown, counts = classify(side, frame)
                if check_integrity and side == "pfd":
                    lost = expected_solution(phases[phase], field, legacy) == 0
                    want = "lost" if lost else "recovered" if phase == "integrity" else "none"
                    if not integrity(frame, want):
                        issues.append(f"{name} unexpected integrity badge, expected {want}")
                    t1, t2 = (meta[k]["gps_integrity_s"] for k in ("before", "after"))
                    if phase == "integrity":
                        if not 0 < t2 < t1 <= 5:
                            issues.append("Missing integrity restoration interval")
                    elif t1 != 0 or t2 != 0:
                        issues.append(f"{name} spurious integrity restoration")
                    counts["integrity"] = want
            rows[name] = {"dr": shown, **counts}
            if shown != (expected_solution(phases[phase], field, legacy) == 0):
                issues.append(f"{name} unexpected DR state {shown}")
        elif side == "engine" and not meta["custom_draws_advanced"]:
            issues.append("No ENGINE draw")
    return rows, issues


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--baseline", action="store_true", help="Read a dual-failure and recovery card")
    args = parser.parse_args()
    records, errors = review(args.folder, args.baseline)
    for label, counts in records.items():
        print(label, counts)
    for error in errors:
        print(error)
    print(f"{len(records)} display checks, {len(errors)} discrepancies")
    raise SystemExit(int(bool(errors)))
