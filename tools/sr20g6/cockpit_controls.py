"""Control changes for the checked Laminar OBJ8 and XLua revisions."""
import math
import re

if __package__:
    from . import climate, convenience_lights, grips
else:
    import climate
    import convenience_lights
    import grips


def _once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected cockpit hook {old!r}")
    return text.replace(old, new)


def preflight_lamps(lua):
    """Drive controller and keypad lamp checks without changing modes."""
    keys = ("ap", "fd", "lvl", "ap_apr", "ap_nav", "ap_hdg", "ap_flc", "ap_vnv", "ap_vs", "ap_alt")
    anchor = "\tsr22_annun_air_con = "
    for key in keys:
        if lua.count("\tsr22_annun_"+key+" = ") != 1:
            raise ValueError("Unexpected mode controller lamp "+key)
    # Use the existing dimmer for the two-second 11934-S57 lamp test.
    # The values above this hook already describe the normal modes.
    test = """    if sr20_elec_ready == 1 and IN_REPLAY ~= 1 then
        -- The blue button indicates coupled LVL. A retained pitch LVL
        -- still uses the zero-rate VS channel after a lateral selection.
        sr22_annun_lvl = 0
        if sr20_level == 1 and simDR_autopilot == 1 then
            sr22_annun_lvl = simDR_indicator_light_level
        end
        if sr20_level_pitch == 1 and simDR_autopilot == 1 then
            sr22_annun_ap_vs = 0
        end
    end
    if sr20_elec_ready == 1 and IN_REPLAY ~= 1 and
       (sr20_keypads == 0 or sr20_pft == 3 or sr20_ann_test == 1) then
        local level = sr20_keypads == 1 and simDR_indicator_light_level or 0
""" + "".join(f"        sr22_annun_{key} = level\n" for key in keys) + """    end
    -- ANN TEST additionally lights the GCU. The AFCS power-on
    -- check alone never changes the four keypad selections.
    if sr20_elec_ready == 1 and IN_REPLAY ~= 1 and
       (sr20_keypads == 0 or sr20_ann_test == 1) then
        local level = sr20_keypads == 1 and simDR_indicator_light_level or 0
        sr22_annun_xpdr = level
        sr22_annun_com = level
        sr22_annun_nav = level
        sr22_annun_crs = level
    end
"""
    return """sr20_keypads = find_dataref("sr20g6/field/keypads_powered")
sr20_pft = find_dataref("sr20g6/field/afcs_pft_state")
sr20_level = find_dataref("sr20g6/field/afcs_level")
sr20_level_pitch = find_dataref("sr20g6/field/afcs_level_pitch")
sr20_ann_test = find_dataref("sr20g6/field/ann_test")
""" + _once(lua, anchor, test+anchor)


def systems(lua):
    lua = preflight_lamps(lua)
    lua = _once(lua, 'autopilot/fms_vnav"', 'autopilot/vnav_status"')
    lua = _once(lua, 'simDR_ap_vnv * simDR_indicator_light_level',
                '(simDR_ap_vnv > 0 and 1 or 0) * simDR_indicator_light_level')
    start = lua.index("function sr22_fuel_sel_left_CMDhandler")
    end = lua.index("function sr22_climate_fan_speed_right_CMDhandler", start)
    lua = lua[:start] + """
-- One click lifts the release long enough to rotate with the same mouse.
sr20_guard = create_dataref("sr20g6/field/fuel_guard_open", "number")
local release_time = 0
local function lock_selector()
    release_time = 0
    sr20_guard = 0
end
create_command("sr20g6/field/fuel_release", "Lift fuel selector OFF release",
    function(phase, duration)
        if phase == 0 and IN_REPLAY ~= 1 then
            sr20_guard = 1
            release_time = 5
        end
    end)
local function select_tank(phase, pos)
    if phase ~= 0 or IN_REPLAY == 1 or pos < 0 or pos > 3 then return end
    if (pos == 0 or pos == 3) and sr20_guard ~= 1 then return end
    if pos ~= sr22_fuel_selector then
        sr22_fuel_selector = pos
        lock_selector()
    end
end
function sr22_fuel_sel_left_CMDhandler(phase, duration)
    select_tank(phase, sr22_fuel_selector - 1)
end
function sr22_fuel_sel_right_CMDhandler(phase, duration)
    select_tank(phase, sr22_fuel_selector + 1)
end

-- Mirror native hardware commands. The drag handle uses these same
-- commands once per detent transition and never writes engine outputs.
local alt_active = false
local function sync_air(phase, on)
    if phase == 0 and IN_REPLAY ~= 1 then
        alt_active = on
        sr22_alt_air = on and 1 or 0
    end
end
local function noop_air() end
local air_on = wrap_command("sim/altair/alternate_air_on_1", noop_air,
    function(phase) sync_air(phase, true) end)
local air_off = wrap_command("sim/altair/alternate_air_off_1", noop_air,
    function(phase) sync_air(phase, false) end)
local function update_controls()
    if IN_REPLAY == 1 then return end
    if release_time > 0 then
        release_time = release_time - SIM_PERIOD
        if release_time <= 0 then lock_selector() end
    end
    local pulled = sr22_alt_air >= 0.5
    if pulled ~= alt_active then
        alt_active = pulled
        if pulled then air_on:once() else air_off:once() end
    end
end

""" + lua[end:]
    start = lua.index("function handleFuelSelLeftOff")
    end = lua.index('create_command("laminar/sr22/fuel_sel_left_off"', start)
    lua = lua[:start] + ''.join(
        f"function handleFuelSel{name}(phase, duration) select_tank(phase, {i}) end\n"
        for i, name in enumerate(("LeftOff", "LeftSel", "RightSel", "RightOff"))) + lua[end:]
    lua = _once(lua, "function flight_start()", grips.WATCH_SWITCHES
                + "\nfunction flight_start()\n    clear_switches()\n    lock_selector()")
    lua = _once(lua, "function after_physics()", "function after_physics()\n    update_controls()")
    return _once(lua, "function after_replay()\n",
                 "function after_replay()\n    clear_switches()\n    lock_selector()\n")


class _Mesh:
    """Extend tables at the end so donor TRIS ranges and animations survive."""
    def __init__(self, obj):
        self.obj = obj
        self.header = re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", obj)
        self.nv, self.ni = map(int, self.header.groups())
        self.points, self.indices = [], []

    def face(self, pts, uv=(.5, .5)):
        a, b, c = pts[:3]
        u, v = ([k-j for j, k in zip(a, q)] for q in (b, c))
        norm = [u[i-2]*v[i-1] - u[i-1]*v[i-2] for i in range(3)]
        n = [k/math.hypot(*norm) for k in norm]
        base = self.nv + len(self.points)
        for point in pts:
            self.points.append("VT\t" + "\t".join(f"{f:.8f}" for f in (*point, *n, *uv)))
        # The visible face in OBJ8 has clockwise indices when seen from
        # outside. Keep the vertex normals pointing towards the observer.
        for i in range(2, len(pts)):
            self.indices.extend((base, base+i, base+i-1))

    def draw(self, start):
        return f"\tTRIS\t{self.ni+start} {len(self.indices)-start}\n"

    def add(self, marker, text):
        self.obj = _once(self.obj, marker, marker + text)

    def finish(self):
        obj = _once(self.obj, self.header.group(),
                    f"POINT_COUNTS\t{self.nv+len(self.points)}\t0\t0\t{self.ni+len(self.indices)}")
        first = obj.index("\nIDX")
        end = obj.index("\n", obj.rindex("\nIDX")+1)
        return (obj[:first] + "\n" + "\n".join(self.points) + obj[first:end] +
                "".join(f"\nIDX\t{k}" for k in self.indices) + obj[end:])

    def target(self, cmd, title, corners):
        # Both sides are pickable from oblique VR and cockpit viewpoints.
        start = len(self.indices)
        pts = [tuple(k/1000 for k in q) for q in corners]
        self.face(pts)
        self.face(pts[::-1])
        return f"\tATTR_manip_command\thand\t{cmd}\t{title}\n" + self.draw(start)


# Millimetres in the two MD302 screens' plane. The space between the
# screens is 11.2 mm wide. The shaft sits just below the glass, centred
# on the moulding in the checked interior. +z points towards the pilot.
_SIN = .256
_COS = math.sqrt(1 - _SIN**2)
_PIVOT = (-.28961, 1.38144 - .004 * _COS, -.77222 + .004 * _SIN)
_DETENT = "sr20g6/field/standby_detent"


def _standby_point(x, y, z, *, local=False):
    p = (x, y * _COS + z * _SIN, z * _COS - y * _SIN)
    return tuple(v / 1000 + (0 if local else off) for v, off in zip(p, _PIVOT))


def _standby_ring(radius, depth, count, *, teeth=0., local=False):
    def point(i):
        angle = math.tau * i / count
        r = radius - teeth * (i % 2)
        return _standby_point(r * math.cos(angle), r * math.sin(angle), depth, local=local)
    return [point(i) for i in range(count)]


def _standby_target(m):
    # Allow a small margin for reaching the rim. The disk is just proud
    # of the front cap, with no contact with the neighbouring manipulators.
    start = len(m.indices)
    face = _standby_ring(9., 15., 24)
    cap = _standby_ring(3.6, 15., 24)
    for i in range(len(face)):
        panel = [cap[i-1], face[i-1], face[i], cap[i]]
        m.face(panel)
        m.face(panel[::-1])
    grip = m.draw(start)
    start = len(m.indices)
    centre = _standby_point(0., 0., 15.)
    for i in range(len(cap)):
        m.face([centre, cap[i-1], cap[i]])
        m.face([centre, cap[i], cap[i-1]])
    return ("\tATTR_draw_disable\n"
            "\tATTR_manip_command_knob\trotate_medium\tsr20g6/field/standby_right\t"
            "sr20g6/field/standby_left\tStandby BARO / select\n"
            + grip + "\tATTR_manip_command\thand\tsr20g6/field/standby_push\tMD302 (hold for options)\n"
            + m.draw(start) + "\tATTR_manip_none\n\tATTR_draw_enable\n")


SCREEN_BASE = "cockpit_3d/-PANELS-/PANEL.png"


def _standby_glass(m):
    """Bind the two existing panes to one independently powered SDK device.

    Preserve the original texture mapping as the fallback when no custom
    device is available. Clone only the checked panes' positions and normals.
    """
    # ATTR_cockpit_device replaces only the emissive texture. The donor
    # click mesh draws just these panes and has no base texture. Without a
    # black diffuse layer the unpowered glass reflects daylight as grey.
    m.obj = _once(m.obj, "\nGLOBAL_cockpit_lit\n",
                  f"\nTEXTURE\t{SCREEN_BASE}\nGLOBAL_cockpit_lit\n")
    old = "\tATTR_cockpit\t1000\n\tTRIS\t5412 6\n\tTRIS\t5418 6\n"
    ref = "sr20g6/field/standby_device"
    start = len(m.indices)
    rows = [line.split() for line in m.obj.splitlines() if line.startswith("VT")]
    for side, uv in enumerate((0., .5)):
        base = m.nv + len(m.points)
        for i, (u, v) in enumerate(((.5, 0), (0, 0), (0, 1), (.5, 1))):
            vertex = rows[3527 + 4 * side + i]
            if len(vertex) != 9 or not (-.347 < float(vertex[1]) < -.232
                                        and 1.381 < float(vertex[2]) < 1.421):
                raise ValueError("Unexpected standby screen mesh")
            m.points.append("\t".join(vertex[:7]) + f"\t{uv+u:.6f}\t{v:.6f}")
        m.indices.extend(base + i for i in (0, 1, 2, 3, 0, 2))
    # No native bus index. Real feeds and the internal battery are handled
    # by the module. An unavailable plugin leaves the native panel intact.
    m.obj = _once(m.obj, old,
                  f"\tANIM_begin\n\tANIM_hide\t0.5 1.5 {ref}\n" + old
                  + "\tATTR_no_cockpit\n\tANIM_end\n"
                  + f"\tANIM_begin\n\tANIM_show\t0.5 1.5 {ref}\n"
                  + "\tATTR_cockpit_device\tSR20_MD302 0 -1 1\n"
                  + m.draw(start) + "\tATTR_no_cockpit\n\tANIM_end\n")


def _standby_knob(m):
    """A recessed cap, fluted grip, chamfer and shaft. Depth and finish estimated."""
    start = len(m.indices)
    shaft, black, grip, edge = ((x / 4096, 1 - y / 4096) for x, y in
                                ((1100, 2600), (1120, 2610), (1130, 2620), (1150, 2630)))
    # Local geometry lets OBJ8 rotate just the grip about its own shaft.
    prev = _standby_ring(3.7, -.5, 48, local=True)
    for radius, depth, teeth, uv in ((3.7, 2., 0., shaft), (5.95, 2.4, 0., black),
                                    (6.35, 3., .35, edge), (6.35, 13.2, .35, grip),
                                    (5.7, 14., 0., edge), (4.7, 14., 0., black),
                                    (4.35, 13.8, 0., shaft)):
        ring = _standby_ring(radius, depth, 48, teeth=teeth, local=True)
        for i in range(len(ring)):
            m.face([prev[i-1], prev[i], ring[i], ring[i-1]], uv)
        prev = ring
    m.face(prev, grip)
    # Off-centre dimple makes rotation visible without a fixed-setting scale.
    m.face([_standby_point(.6 * math.cos(a), 3. + .6 * math.sin(a), 13.85, local=True)
            for a in (math.tau * i / 12 for i in range(12))], shaft)
    centre = " ".join(f"{x:.8f}" for x in _PIVOT)
    # MD302 pilot's guide, p.1: 16 detents/rev. A positive setting change
    # is clockwise when viewed from the cockpit. BARO sync must not rotate
    # the grip, while selecting an option must.
    return ("\tANIM_begin\n"
            f"\tANIM_trans\t{centre} {centre} 0 1 none\n"
            f"\tANIM_rotate_begin\t0 {_SIN:.8f} {_COS:.8f} {_DETENT}\n"
            + "".join(f"\tANIM_rotate_key\t{i * 4} {-90 * i}\n" for i in range(5))
            + "\tANIM_keyframe_loop\t16\n\tANIM_rotate_end\n"
            + m.draw(start) + "\tANIM_end\n")


def clicks(obj, panel=None):
    m = _Mesh(grips.low_hulls(obj))
    m.add("TRIS\t1290 96\n", m.target("sr20g6/field/fuel_release", "Lift OFF release",
          [(-27,10,-15), (-14,10,-28), (-1,10,-15), (-14,10,-2)]))
    m.add("TRIS\t870 300\n", m.target("sim/autopilot/take_off_go_around", "TO/GA",
          [(-43,11,-13), (-43,38,-13), (-43,38,10), (-43,11,10)]))
    # The pitch and roll transforms are inherited from each side yoke.
    # Keep the original axis drag manipulator on both grips.
    drag = next(s for s in obj.splitlines() if "sim/cockpit2/controls/yoke_roll_ratio" in s)
    for tris in (4788, 4914):
        block = grips.switches(m, pilot=tris == 4914)
        m.add(f"TRIS\t{tris} 126\n", block + drag + "\n")
    m.add("TRIS\t3780 138\n\tANIM_end\n",
          m.target("sim/ice/alternate_static_port", "Alternate static source",
                   [(-126,994,-920), (-85,994,-920), (-85,1033,-934), (-126,1033,-934)]))
    # The exterior lock cylinder sits 554 mm aft of the hinge, inside
    # the door's original transform. Keep the camera hull unchanged.
    m.add("TRIS\t7671 69\n", "\tATTR_no_solid_camera\n" +
          m.target("sim/flight_controls/door_toggle_3", "Baggage door",
                   [(93,-22,520), (93,40,520), (105,40,585), (105,-22,585)]) +
          "\tATTR_manip_none\n")
    climate.targets(m)
    _standby_glass(m)
    m.obj = m.obj.rstrip("\n") + "\n" + _standby_target(m)
    m.obj += convenience_lights.targets(m)
    if panel is not None:
        # One invisible target per breaker cap (breaker_panel.py).
        m.obj = m.obj.rstrip("\n") + "\n" + panel.targets(m)
    return m.finish()


def console(obj):
    obj = grips.animate_switches(obj)
    # Only the release cap moves, under the existing selector transform.
    return _once(obj, "TRIS\t303123 3840\n",
                 "TRIS\t303123 1206\n\tANIM_begin\n"
                 "\tANIM_trans\t0 0 0 0 0.006 0 0 1 sr20g6/field/fuel_guard_open\n"
                 "\tTRIS\t304329 1866\n\tANIM_end\n\tTRIS\t306195 768\n")


def static_knob(obj):
    # A knurled pull knob under the ELT panel. Translate along the normal
    # of the sloping console, independent of the upper induction control.
    m = _Mesh(obj)
    def ring(r, d):
        result = []
        for i in range(24):
            a = math.tau*i/24
            x, y = r*math.cos(a), r*math.sin(a)
            result.append((-.105+x, 1.013+.94*y+.34*d, -.942-.34*y+.94*d))
        return result
    dark, light = (3523/4096, 1-2585/4096), (233/4096, 1-2242/4096)
    prev = ring(.005, -.019)
    for r, d in ((.005,.005), (.012,.006), (.012,.013), (.010,.015)):
        new = ring(r, d)
        for i in range(24):
            m.face([prev[i-1], prev[i], new[i], new[i-1]], dark)
        prev = new
    m.face(prev, light)
    m.add("TRIS\t415986 3930\n\tANIM_end\n",
          "\tANIM_begin\n\tANIM_trans\t0 0 0 0 0.00408 0.01128 0 1 "
          "sim/cockpit2/switches/alternate_static_air_ratio\n" + m.draw(0) + "\tANIM_end\n"
          + _standby_knob(m))
    convenience_lights.install(m)
    grips.index_marks(m)
    return m.finish()
