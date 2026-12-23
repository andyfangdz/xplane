"""Check SR20 ESP roll-limit marks against the independently sampled AHRS.

The image tests use the 1296 by 759 English PFD popup. Follow only the
inner section of each double stroke to exclude the existing arc, long
graduations, aircraft symbol and other overlay text.
"""
import math

from backup_card import require
from sensor_labels import frame_at
from trial import MOD

LIMITS = ("esp_roll_left_deg", "esp_roll_right_deg")
READS = {k: MOD+k for k in LIMITS}
READY = (45, 45)
HIDDEN = (0, 0)
ACTIVE = {"left": (30, 45), "right": (45, 30), "above": (45, 30)}
ROLL = (*ACTIVE, "neutral", "shallow", "below")


def limits(row):
    return tuple(row[k] for k in LIMITS)


def strokes(frame, bank, angle):
    """Each radial row crosses two high-contrast parallel strokes."""
    a = math.radians(angle-bank)
    u, v = math.sin(a), math.cos(a)
    if abs(v) < .085:
        # At large bank the opposite mark passes behind a yellow wing.
        return None
    def light(r, tangent):
        x = int(162+(463+r*u+tangent*v)*940/1024)
        y = int(69+(283-r*v+tangent*u)*612/768)
        return min(frame.getpixel((x, y)))
    count = 0
    for radius in range(175, 187):
        middle = light(radius, 0)
        legs = [max(light(radius, side*d) for d in (1.7, 2.15, 2.6)) for side in (-1, 1)]
        count += min(legs) > max(135, middle+42)
    return count


def check_image(frame, s, expected):
    bank = s["roll1"]
    require(math.isfinite(bank) and abs(bank) < 63, "Missing horizon")
    results = {}
    for i, side in enumerate((-1, 1)):
        for angle in (30, 45):
            n = strokes(frame, bank, angle*side)
            results[str(angle*side)] = n
            if n is None:
                require(abs(bank) > 37 and side*bank < 0, "Only opposite mark may be clipped")
                continue
            required = angle == expected[i]
            require(n >= 6 if required else n <= 3,
                    f"Bank {bank:.2f}, radial {side*angle}, expected {expected}, paired rows {n}")
    return results


def check_motion(log):
    case = log["case"]
    require(case in ROLL, "Use an attitude observation for pitch")
    neutral = log["captures"]["neutral"]["before"]
    obs = [s for s in log["trace"] if s["phase"] == "observe"]
    require(len(obs) >= 9 and obs[-1]["time"]-neutral["time"] >= 3.15
            and all(not (x["servos"] or x["flight_director_mode"] or x["override_esp"])
                    and x["afcs_faults"] == 0 for x in obs), "Short or coupled ESP test")
    held = log["interrupt"]
    side = -1 if case == "left" else 1
    motion = [side*s["roll1"] for s in obs]
    demand = [side*(s["roll_servo"]-neutral["roll_servo"]) for s in obs]
    require(all(bool(x["disc_held"]) == held for x in obs), "AP DISC state changed")
    if held:
        require(case in ACTIVE and min(motion) > 44 and max(abs(x["roll_servo"]) for x in obs) < .005
                and all(limits(x) == HIDDEN for x in obs), "Protection during grip interrupt")
        return HIDDEN
    if case in ACTIVE:
        require(max(motion) > 45 and min(demand) < -.12 and motion[-1] < 32
                and min(motion) < 30.5, "Expected correction to the 30 degree region")
        states = [limits(s) for s in obs]
        first = next((i for i, state in enumerate(states) if state == ACTIVE[case]), None)
        require(first is not None and first < len(obs)//3, "No engagement indication")
        release = next((i for i in range(first+1, len(obs)) if states[i] == READY), None)
        require(release is not None and min(motion[:release+1]) <= 30.8
                and all(x == ACTIVE[case] for x in states[first:release])
                and all(x == READY for x in states[release:]), "Incorrect release indication")
    else:
        require(max(abs(s["roll1"]) for s in obs) < 45 and max(map(abs, demand)) < .025
                and all(limits(x) == READY for x in obs), "Unexpected protection below threshold")
    return READY


def verify(log, out):
    end = check_motion(log)
    targets = {"neutral": READY, "end": end}
    if not log["interrupt"]:
        targets["response"] = ACTIVE.get(log["case"], READY)
    require(log["captures"].keys() == targets.keys(), "Missing or extra capture")
    for key, target in targets.items():
        item = log["captures"][key]
        require(all(limits(item[k]) == target for k in ("before", "after")),
                f"{key} limit readback, expected {target}")
        item["strokes"] = check_image(frame_at(out, log, key), item["before"], target)
