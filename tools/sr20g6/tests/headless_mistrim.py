"""Status and arrow checks using the compiled plugin on synthetic readbacks."""
from headless_minimum import AP, BACKUP, BASE, DIRECTOR, IAS, SERVO, START, check_badge

REQUEST = AP+"pitch_mistrim"
TRIM = "sim/cockpit2/controls/elevator_trim"
DATA = {**BASE, REQUEST[4:]: ("int", 0), TRIM[4:]: ("float", .321)}


def arrow(r, name, device, direction):
    box = [169, 687, 236, 707]
    ink = 0xff000000
    text = []
    fills = 0
    strokes = []
    for surface in r.surfaces(name+".json"):
        if str(surface["device"]) != device:
            continue
        for c in surface["commands"]:
            args = c["args"]
            if c["clip"] != box:
                continue
            if c["op"] == "text" and args["text"] == "ELE":
                x, y = args["anchor"]
                r.need(args["color"] == ink and 189 <= x < x+args["advance"] <= 236 and 687 < y < 707,
                       name+" misplaced ELE")
                text.append(args["text"])
            if c["op"] == "polygon" and args["color"] == 0xff00ffff:
                fills += int(args["points"] == [[169, 707], [169, 687], [236, 687], [236, 707]])
            if c["op"] == "lines" and args["color"] == ink and len(args["points"]) == 6:
                strokes.append(args["points"])
    tip, end, barb = (697+d*direction for d in (6, -6, 1))
    points = [[182, tip], [182, end], [182, tip], [177, barb], [182, tip], [187, barb]]
    r.need(text == (["ELE"] if direction else []) and fills == int(bool(direction))
           and strokes == ([points] if direction else []), f"{name} {device}: {text}, {fills}, {strokes}")


def scenarios(host):
    host.run("monitor", START+f"""
set {REQUEST} 1
wait .12
expect @afcs_mistrim 1 1
expect @afcs_faults 0 0
expect @ap_disc_cause 0 0
set {REQUEST} 9
wait .12
expect @afcs_mistrim 0 0
set {REQUEST} -1
wait .12
expect @afcs_mistrim -1 -1
expect {TRIM} .320 .322
expect {DIRECTOR} 2 2
expect {SERVO} 1 1
set {DIRECTOR} 1
set {SERVO} 0
wait .15
expect @afcs_mistrim 0 0
expect {TRIM} .320 .322
""", seeds=DATA)
    r = host.run("on_displays", START+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait .5
draw warm.json
set {REQUEST} 1
set {IAS} 79
wait .45
draw up.json
set {REQUEST} -1
set {IAS} 95
wait .45
draw down.json
set {REQUEST} 0
wait .3
draw clear.json
expect {TRIM} .320 .322
expect @afcs_mistrim 0 0
expect @afcs_faults 0 0
expect @ap_disc_cause 0 0
""", seeds=DATA, clock="real")
    if not r.errors:
        for device in ("6", "7"):
            for name, direction in (("up", 1), ("down", -1), ("clear", 0)):
                arrow(r, name, device, direction)
                check_badge(r, name, device, name == "up")
