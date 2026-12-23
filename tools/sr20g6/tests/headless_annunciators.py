"""AUX System Status key routing, cancellation and repeated chime requests."""
from headless_cas import PAUSED, QUIET, REPLAY

PAGE = "cockpit/g1000/g1000_n2_page"
OVERLAY = "sim/cockpit/g1000/g1000_n2_overlay"
KEY = "sim/GPS/g1000n3_softkey9"
STATUS = {**QUIET, PAGE: ("bytes", "AUX - SYSTEM STATUS")}
PREP = """
wait 1.2
expect @active 1 1
expect @eis_registered 1 1
expect @ann_test 0 0
expect @ann_test_chimes 0 0
expect @cas_chimes 0 0
"""


def scenarios(host):
    for title, name in [("NAV - DEFAULT NAV", "map"), ("AUX - GPS STATUS", "gps"),
                        ("AUX - SYSTEM SETUP", "setup")]:
        host.run("other_"+name, PREP+f"""
cmd {KEY}
wait .2
expect @ann_test 0 0
expect @ann_test_chimes 0 0
""", seeds={**QUIET, PAGE: ("bytes", title)})
    for off, cmd in (("overlay", f"set {OVERLAY} 2"), ("replay", f"set {REPLAY} 1"),
                     ("display", "set sim/operation/failures/rel_g_mfd 6"),
                     ("backup", "set sim/cockpit2/EFIS/G1000_reversionary_mode[1] 1")):
        host.run("cancel_"+off, PREP+f"""
cmd {KEY}
wait .2
expect @ann_test 1 1
expect @ann_test_chimes 1 1
{cmd}
wait 1.5
expect @ann_test 0 0
expect @ann_test_chimes 1 1
""", seeds=STATUS)
    host.run("repeat", PREP+f"""
cmd sim/GPS/g1000n1_softkey9
wait .2
expect @ann_test 0 0
cmd {KEY}
wait .2
expect @ann_test 1 1
expect @ann_test_chimes 1 1
set {PAUSED} 1
wait 2.5
expect @ann_test_chimes 1 1
set {PAUSED} 0
wait 2.1
expect @ann_test_chimes 3 3
expect @cas_chimes 0 0
cmd {KEY}
wait 3
expect @ann_test 0 0
expect @ann_test_chimes 3 3
expect @cas_chimes 0 0
""", seeds=STATUS)
    r = host.run("key", PREP+f"""
draw warm.json
wait .3
draw off.json
cmd {KEY}
wait .3
draw test.json
cmd {KEY}
wait .3
draw restored.json
""", seeds=STATUS, clock="real")
    if not r.errors:
        for frame in ("off.json", "test.json", "restored.json"):
            for name in ("ANN TEST", "AIRFRAME", "Cirrus SR20 G6"):
                r.need(name not in r.texts(frame, 6), "PFD has "+name)
                colors = []
                for surface in r.surfaces(frame):
                    if str(surface["device"]) != "7":
                        continue
                    for c in surface["commands"]:
                        if c["op"] != "text" or c["args"]["text"] != name:
                            continue
                        args = c["args"]
                        x, y = args["anchor"]
                        l, b, right, top = c["clip"]
                        if l <= x and x+args["advance"] <= right and b <= y < top:
                            colors.append(args["color"])
                color = 0xffffff00 if name == "Cirrus SR20 G6" else 0xffffffff
                if name == "ANN TEST" and frame == "test.json":
                    color = 0xff000000
                r.need(colors == [color], f"{frame} {name} expected one visible strike, got {colors}")