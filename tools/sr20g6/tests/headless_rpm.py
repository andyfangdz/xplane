"""Verify delayed RPM warnings on both reversionary strips and CAS."""
from headless_afcs import BACKUP
from headless_cas import GROUND, QUIET_CHECK, RAD_PER_RPM, TACH, W, run, shows

# Use one continuous clock. A brief excursion and a lower-band interval
# must not count toward an unrelated, later, high-band annunciation.
STAGES = [
    ("brief", 2800, .85, False),
    ("normal", 2700, .4, False),
    ("upper", 2740, 4.72, False),
    ("warn_hi", 2740, .52, True),
    ("lower", 2720, 9.76, False),
    ("warn_lo", 2720, .51, True),
    ("restored", 2500, .5, False),
]


def digits(result, name, device, value, warning):
    readings, fills = [], 0
    for surface in result.surfaces(name+".json"):
        if str(surface["device"]) != device:
            continue
        for command in surface["commands"]:
            l, b, r, t = command["clip"]
            if not (l <= 100 < r and b <= 598 < t):
                continue
            a = command["args"]
            if command["op"] == "text" and a["anchor"] == [100, 598]:
                readings.append((a["text"], a["color"]))
            if command["op"] == "polygon" and a["color"] == 0xff0000ff:
                xs, ys = zip(*a["points"])
                covers = min(xs) <= 99 and max(xs) >= 143 and min(ys) <= 598 and max(ys) >= 610
                fills += int(covers)
    result.need(len(readings) == 1, f"{device} {name} RPM missing or drawn twice")
    if len(readings) == 1:
        number, color = readings[0]
        # The warning flashes between red-on-black and white-on-red.
        result.need(number == str(value) and (color, fills) in (
            ((0xffffffff, 1), (0xff0000ff, 0)) if warning else ((0xffffffff, 0),)
        ), f"{device} {name} RPM {number} {color:#x} fills {fills}")


def scenarios(host):
    script = QUIET_CHECK+f"""
set {GROUND} 0
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.55
draw warm.json
"""
    for name, rpm, duration, warning in STAGES:
        script += f"""
set {TACH} {rpm * RAD_PER_RPM}
wait {duration}
{shows(('RPM', W)) if warning else shows()}
draw {name}.json
"""
    result = run(host, "rpm_crew_and_strips", script, paced=True)
    if not result.errors:
        for name, value, _, warning in STAGES:
            for device in ("6", "7"):
                digits(result, name, device, value, warning)
