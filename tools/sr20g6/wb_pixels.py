"""Check rendered W&B against masses, moments and the labelled graph axes.

Offline only. Pass the output folders of wb_check, wb_entry, wb_destination.
These are the English, 1296 x 759 popup fixtures. Do not infer sub-pixel
accuracy or read text from a nearby marker. Check the numbers separately.
"""
import argparse
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path

from PIL import Image

# Read off the reference popup axes at the 136 in tick and upper/lower
# weight ticks. Overload expands to 152 in. Zoom doubles the vertical scale.
LEFT, RIGHT, TOP = 388.5, 810., 148.5
POLYGON = ((137.8, 2100.), (139.1, 2700.), (141.1, 3150.), (148.1, 3150.), (148.1, 2100.))
CASES = ("wb", "zoom", "edit", "overload", "destination", "low_reserve")
FIELD = "sr20g6/field/wb_"
FUEL = "sim/cockpit2/fuel/fuel_totalizer_"
KG = .45359237


def project(case, arm, weight, *, wide=False):
    bottom = 518.5 if case == "zoom" else 333.5
    width = (18 if wide else 16) if case == "overload" else 14
    return (LEFT+(RIGHT-LEFT)*(arm-136.)/width, TOP+(bottom-TOP)*(3200.-weight)/1200.)


def calculate(case, raw):
    """Reconstruct the fixture independently of the proposed sheet."""
    pilot = raw[FIELD+"pilot_lb"]
    heavy = case == "overload"
    modern = raw.get("sr20g6/field/version", 0) >= 139
    if modern:
        front, rear, cargo = [n/KG for n in raw["sim/flightmodel/weight/m_stations"][:3]]
        if not (199.9 <= front <= 211 and 0 <= rear <= 211 and 0 <= cargo <= 63):
            raise ValueError("Unrecognized simulator load")
        expected = 185 if heavy else math.floor(front+.5)+1 if case == "edit" else front
        taxi = 12. if heavy else 9.
    else:
        expected = 185 if heavy else 202 if case == "edit" else 200
        rear, cargo, taxi = 0., 0., 9.
    tolerance = 1. if not modern and case in ("wb", "zoom") else .01
    if case not in CASES or not abs(pilot-expected) < tolerance:
        raise ValueError("Wrong pilot or unknown fixture")
    bag = 350 if heavy else cargo
    initial = raw[FUEL+"init_kg"]/KG
    used = raw[FUEL+"sum_kg"]/KG
    zero = 2184.+pilot+rear+bag
    moment = 2184.*141.68+pilot*143.5+rear*180.+bag*208.
    if not (abs(initial-168.) < .1 and 0 < used < 9):
        raise ValueError("Expected the 28 gal initial test")
    fuel = dict(zero=0., takeoff=initial-taxi, current=initial-used)
    destination = case in ("destination", "low_reserve")
    if destination:
        metres = raw["sim/cockpit2/radios/indicators/gps_dme_distance_nm"]*1852.
        seconds = metres/raw["sim/flightmodel/position/groundspeed"]
        fuel["landing"] = fuel["current"]-seconds*raw["sim/flightmodel/engine/ENGN_FF_"][0]/KG
        if not 0 < fuel["landing"] < fuel["takeoff"]:
            raise ValueError("Invalid route or forecast")

    def point(lb):
        return (moment+154.9*lb)/(zero+lb), zero+lb

    plan = {k: point(mass) for k, mass in fuel.items()}
    reading = {"station_in": plan["current"][0], "current_lb": plan["current"][1],
               "takeoff_lb": plan["takeoff"][1], "zfw_lb": zero, "ramp_lb": zero+initial,
               "estimated": float(destination), "zoom": float(case == "zoom")}
    if modern:
        reading.update(taxi_lb=taxi, mac_pct=(reading["station_in"]-133.1)/.477,
                       reserve_lb=336. if case == "low_reserve" else 63. if heavy else 0.)
    if destination:
        reserve = (336. if modern else 120.) if case == "low_reserve" else 0.
        reading.update(landing_lb=plan["landing"][1], landing_fuel_lb=fuel["landing"],
                       reserve_gal=reserve/6., excess_lb=fuel["landing"]-reserve)
    for key, value in reading.items():
        tolerance = .3 if key in ("landing_lb", "landing_fuel_lb", "excess_lb") else .002 if key == "station_in" else .05
        if not abs(raw[FIELD+key]-value) <= tolerance:
            raise ValueError(f"{case} readback disagrees at {key}")
    return plan, [point(initial*i/10) for i in range(1, 10)]


def colors(rgb):
    r, g, b = rgb
    if min(rgb) >= 115 and max(rgb)-min(rgb) < 28:
        return "white"
    if r > 110 and r*.51 < g <= r and b < 62:
        return "amber"
    if g > 95 and max(r, b) < 65:
        return "green"
    return None


def measure(case, raw, image):
    if image.size != (1296, 759) or image.mode != "RGB":
        raise ValueError("Use the unscaled reference popup")
    plan, burn = calculate(case, raw)
    error = {}

    def xy_for(*point):
        # The 350 lb overload with a rear passenger expands to 154 inches.
        return project(case, *point, wide=case == "overload" and plan["current"][0] > 151.5)

    def expect(label, xy, kind, radius=2.5):
        x, y = xy
        pts = [math.hypot(col-x, row-y) for col in range(round(x)-4, round(x)+5)
               for row in range(round(y)-4, round(y)+5) if colors(image.getpixel((col, row))) == kind]
        if not pts or min(pts) > radius:
            raise ValueError(f"{case} expected {kind} at {label} ({x:.2f}, {y:.2f})")
        error[label] = min(pts)

    for i, (a, b) in enumerate(zip(POLYGON, POLYGON[1:]+POLYGON[:1])):
        for j in range(10):
            xy = xy_for(*(u+(v-u)*j/10 for u, v in zip(a, b)))
            expect(f"edge{i}.{j}", xy, "white", 2.)
    ink = "amber" if case == "overload" else "green"
    for key, point in plan.items():
        if key != "takeoff":
            expect(key, xy_for(*point), ink)
    # The takeoff triangle encloses a small current diamond in these
    # fixtures. Look for the three vertices independently of the centre.
    cx, cy = xy_for(*plan["takeoff"])
    for i, (dx, dy) in enumerate(((-9, -8), (-9, 8), (9, 0))):
        expect(f"triangle{i}", (cx+dx, cy+dy), ink)
    for i, point in enumerate(burn):
        expect(f"burn{i}", xy_for(*point), ink, 3.)
    if "landing" in plan:
        # Only the outer corners unobstructed by the fuel line are useful.
        cx, cy = xy_for(*plan["landing"])
        for i, sign in enumerate((-1, 1)):
            expect(f"landing_corner{i}", (cx+4*sign, cy+3*sign), ink)
    return dict(points=plan, color=ink, probes=len(error), max_distance_px=max(error.values()))


def review(folder, cases):
    log = json.loads((folder/"evidence.json").read_bytes())
    if log["status"] not in ("captured", "pass") or log.get("restore_errors") or log.get("error"):
        raise ValueError("Incomplete source")
    for name in cases:
        data = (folder/(name+".png")).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != log["captures"][name]["sha256"]:
            raise ValueError(f"Capture hash mismatch at {name}")
        with Image.open(BytesIO(data)) as im:
            result = measure(name, log["snapshots"][name]["raw"], im.convert("RGB"))
        yield name, dict(result, sha256=digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("balance", "keypad", "destination"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    data = dict(review(args.balance, CASES[:3]))
    data.update(review(args.keypad, CASES[3:4]))
    data.update(review(args.destination, CASES[4:]))
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
