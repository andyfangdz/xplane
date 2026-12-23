"""Lean Assist on the compiled MFD, including a new high after confirmation."""

from headless_engine import FLOW, MIXTURE

ASSIST = "sim/GPS/g1000n3_softkey6"
ENGINE = {"cockpit/g1000/g1000_n2_page": ("bytes", "EIS - ENGINE"),
          "cockpit/g1000/g1000_n2_eis": ("int", 3),
          "cockpit2/EFIS/G1000_reversionary_mode": ("int_array", [0, 0])}


def engine(mix, flow, *temperatures):
    assert len(temperatures) == 4
    lines = [f"set {MIXTURE} {mix}", f"set {FLOW} {flow*6.*.45359237/3600}"]
    lines += [f"set sim/flightmodel2/engines/EGT_CYL_cel[{i}] {(f-32.)/1.8}"
              for i, f in enumerate(temperatures)]
    return "\n".join(lines)


def peaks(count, first, last):
    return "\n".join(f"expect @eis_{k} {v} {v}" for k, v in
                     (("peak_count", count), ("first_peak", first), ("last_peak", last)))


def cruise_display(host):
    """A stationary native EGT vector lets only the indication model respond."""
    seed = {**ENGINE, "flightmodel/position/true_airspeed": ("float", 73.8),
            "flightmodel/position/indicated_airspeed": ("float", 125.),
            "weather/aircraft/temperature_ambient_deg_c": ("float", 15.),
            "flightmodel/engine/ENGN_MPR": ("float_array", [22.5])}
    raw = (1384., 1412., 1396., 1408.)
    r = host.run("indicated", f"""
set sim/flightmodel/failures/onground_any 0
{engine(.56, 11., *raw)}
wait 1
expect @egt_cruise_weight .17 .22
wait 4.5
expect @active 1 1
expect @power_loss 0 .0001
expect @egt_cruise_weight .999 1
expect @egt1_f 1420 1420.3
expect @egt2_f 1438 1438.3
expect @egt3_f 1428 1428.3
expect @egt4_f 1458 1458.3
expect @cht1_f 355.9 356.1
expect @cht4_f 373.9 374.1
draw init.json
wait .2
draw first.json
wait .2
cmd {ASSIST}
wait .2
expect @eis_assist 1 1
{engine(.48, 9.8, *raw)}
wait 1
expect @egt1_f 1430 1433
expect @egt4_f 1464 1467
wait 10
expect @egt1_f 1476 1479
expect @egt4_f 1496 1499
{peaks(0, 0, 0)}
{engine(.43, 8.7, *raw)}
wait 1
{peaks(0, 0, 0)}
wait 7
{peaks(4, 0, 0)}
expect @egt1_f 1449 1453
expect @egt4_f 1449 1452
expect @cht1_f 355.9 356.1
expect @gph 8.699 8.701
expect sim/flightmodel2/engines/EGT_CYL_cel[0] 751.0 751.2
draw tied.json
cmd {ASSIST}
wait .2
{peaks(0, 0, 0)}
set sim/cockpit2/engine/actuators/ignition_key[0] 1
wait .3
expect @egt_cruise_weight .999 1
expect @egt1_f 1452 1455
expect @egt4_f 1451 1455
set sim/cockpit2/engine/actuators/ignition_key[0] 3
wait .1
expect @egt1_f 1452 1455
set sim/flightmodel/engine/ENGN_running[0] 0
wait .1
expect @egt_cruise_weight 0 0
""", condition="1 0 0 7 0 0\n", seeds=seed, dt=.05, clock="fast")
    if not r.errors:
        for frame, texts in (("first", {"1420", "1438", "1428", "1458"}), ("tied", set())):
            page = [c for surface in r.surfaces(frame+".json") if str(surface["device"]) == "7"
                    for c in surface["commands"]]
            visible = {c["args"]["text"] for c in page if c["op"] == "text"}
            r.need(texts <= visible, f"Missing {texts-visible} in engine page")
            if frame == "tied":
                r.need("1st" not in visible and "Last" not in visible, "Tied channels were labeled")


def approach_display(host):
    """The EIS and public temperatures agree through an airborne reduction."""
    seed = {**ENGINE, "flightmodel/position/true_airspeed": ("float", 41.),
            "flightmodel/position/indicated_airspeed": ("float", 78.),
            "flightmodel2/position/pressure_altitude": ("double", 393.),
            "weather/aircraft/temperature_ambient_deg_c": ("float", 19.5),
            "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [173.]),
            "flightmodel/engine/ENGN_thro": ("float_array", [.42]),
            "flightmodel/engine/ENGN_tacrad": ("float_array", [2370./9.549296586]),
            "cockpit2/engine/indicators/power_watts": ("float_array", [40100.]),
            "flightmodel/engine/ENGN_MPR": ("float_array", [14.31])}
    r = host.run("arrival", f"""
set sim/flightmodel/failures/onground_any 0
set sim/cockpit2/engine/actuators/ignition_key[0] 3
{engine(1., 6.97, 1020, 1041, 1029, 1038)}
wait 2
expect @egt_arrival_weight .999 1
expect @egt1_f 1090 1140
wait 55
expect @egt_ground_weight 0 0
expect @egt_cruise_weight 0 0
expect @egt1_f 1331 1332
expect @egt2_f 1306 1308
expect @egt3_f 1335 1337
expect @egt4_f 1361 1363
expect @cht1_f 355.9 356.1
expect @gph 6.969 6.971
expect sim/flightmodel2/engines/EGT_CYL_cel[0] 548.8 549.0
draw initial.json
wait .3
draw approach.json
set sim/cockpit2/engine/indicators/power_watts[0] 0
wait .1
expect @egt_arrival_weight 0 0
expect @egt1_f 1019.9 1020.1
expect @egt2_f 1040.9 1041.1
""", condition="1 0 0 7 0 0\n", seeds=seed, dt=.05, clock="fast")
    if not r.errors:
        visible = {c["args"]["text"] for surface in r.surfaces("approach.json")
                   if str(surface["device"]) == "7" for c in surface["commands"] if c["op"] == "text"}
        for label in ({"1331", "1332"}, {"1307"}, {"1336"}, {"1362"}):
            r.need(bool(label & visible), f"Missing indicated approach EGT from {label}")


def scenarios(host):
    cruise_display(host)
    approach_display(host)
    r = host.run("reopen", f"""
{engine(.8, 12, 1300, 1300, 1300, 1300)}
wait 1.2
expect @active 1 1
expect @eis_registered 1 1
draw warm.json
wait .3
cmd {ASSIST}
wait .2
expect @eis_assist 1 1
{engine(.78, 11.8, 1290, 1320, 1310, 1310)}
wait .25
{engine(.76, 11.6, 1290, 1310, 1340, 1320)}
wait .25
{engine(.74, 11.4, 1290, 1310, 1330, 1360)}
wait .25
{engine(.72, 11.2, 1290, 1310, 1330, 1350)}
wait 2.3
{peaks(4, 1, 4)}
draw first.json
{engine(.71, 11.1, 1410, 1300, 1320, 1340)}
wait 2.3
{peaks(3, 2, 0)}
draw rising.json
{engine(.70, 11, 1380, 1290, 1310, 1330)}
wait 2.3
{peaks(4, 2, 1)}
draw new.json
cmd {ASSIST}
wait .2
expect @eis_assist 0 0
{peaks(0, 0, 0)}
draw off.json
""", seeds=ENGINE, clock="real")
    if not r.errors:
        for frame, first, last, delta, columns in (
            ("first", 1, 4, "-10", [1, 2, 3, 4]),
            ("rising", 2, 0, "-20", [2, 3, 4]),
            ("new", 2, 1, "-30", [1, 2, 3, 4]),
            ("off", 0, 0, None, []),
        ):
            spots = []
            labels = []
            for surface in r.surfaces(frame+".json"):
                if str(surface["device"]) != "7":
                    continue
                for c in surface["commands"]:
                    a = c["args"]
                    if c["op"] == "polygon" and a["color"] == 0xffffff00 and len(a["points"]) == 4:
                        (x, y), (x2, y2), (x3, y3), (x4, y4) = a["points"]
                        if x == x2 and x3 == x4 == x+22 and y == y4 and y2 == y3 == y-3:
                            spots.append((x, y))
                    if c["op"] == "text" and a["text"] in ("1st", "Last", "Δ PEAK", "-10", "-20", "-30"):
                        labels.append((a["text"], *a["anchor"], a["color"]))
            cyan = 0xffffff00
            white = 0xffffffff
            expected = []
            if first:
                expected.append(("1st", 449+38*(first-1), 226, cyan))
            if last:
                expected.append(("Last", 445+38*(last-1), 226, cyan))
            if delta:
                expected += [("Δ PEAK", 607, 337, white), (delta, 615, 310, white)]
            r.need(sorted(labels) == sorted(expected), f"{frame} labels {labels} vs {expected}")
            r.need(sorted(x for x, _ in spots) == [449+38*(i-1) for i in columns],
                   f"{frame} peak columns {spots}")
            if frame == "new":
                r.need((449, 372) in spots, f"Replacement high not at 1410 °F {spots}")
