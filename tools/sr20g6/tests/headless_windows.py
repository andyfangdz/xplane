"""Plugin window scenarios. See headless.py.

Opens each plugin window by its command, draws a frame, and checks that a
window surface appears and draws without an error, then that the same
command closes it. egui text is not readable in a capture, so this proves
open, close and a clean draw only; the look is the simulator's windows card.
The test pointer (sr20g6/field/test_pointer_*) does nothing until it is
written and then finds a drawn tab; windows_card.py --pointer clicks, scrolls
and resizes with it in the simulator.
"""
from headless_breakers import COLD, SETTLE

VIEWS = ("walkaround", "electrical", "guidance", "start_log", "braking", "alerts", "monitor", "breakers")
P = "@test_pointer_"


def windows(result, capture):
    return [s for s in result.surfaces(capture) if "window" in s]


def scenarios(host):
    script = SETTLE + "draw closed.json\n"
    for view in VIEWS:
        script += f"cmd @{view}\nwait 0.3\ndraw open_{view}.json\ncmd @{view}\nwait 0.3\ndraw shut_{view}.json\n"
    r = host.run("open_draw_close", script, seeds=COLD)
    if r.code == 0:
        base = len(windows(r, "closed.json"))
        for view in VIEWS:
            opened, shut = len(windows(r, f"open_{view}.json")), len(windows(r, f"shut_{view}.json"))
            r.need(opened == base + 1, f"{view}: {opened} windows open, {base} before")
            r.need(shut == base, f"{view}: {shut} windows after closing")
    # The pointer hook: inert until written, then the same path as the mouse.
    host.run("test_pointer", SETTLE + f"""expect {P}done 0 0
cmd @walkaround
wait 0.3
draw a.json
set {P}window 2
wait 0.2
set {P}value 3
set {P}event 8
wait 0.2
expect {P}done 1 1
expect {P}found_x 1 5000
set {P}value 3
set {P}x 0
set {P}y 0
get {P}found_x
""", seeds=COLD)
