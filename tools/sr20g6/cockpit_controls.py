"""Control changes for the checked Laminar OBJ8 and XLua revisions."""
import math
import re


def _once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected cockpit hook {old!r}")
    return text.replace(old, new)


def systems(lua):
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
    lua = _once(lua, "function flight_start()", "function flight_start()\n    lock_selector()")
    lua = _once(lua, "function after_physics()", "function after_physics()\n    update_controls()")
    return _once(lua, "function after_replay()\n", "function after_replay()\n    lock_selector()\n")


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
        for i in range(2, len(pts)):
            self.indices.extend((base, base+i-1, base+i))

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


def clicks(obj, panel=None):
    m = _Mesh(obj)
    m.add("TRIS\t1290 96\n", m.target("sr20g6/field/fuel_release", "Lift OFF release",
          [(-27,10,-15), (-14,10,-28), (-1,10,-15), (-14,10,-2)]))
    m.add("TRIS\t870 300\n", m.target("sim/autopilot/take_off_go_around", "TO/GA",
          [(-43,11,-13), (-43,38,-13), (-43,38,10), (-43,11,10)]))
    # The pitch and roll transforms are inherited from each side yoke.
    # Keep the original axis drag manipulator on both grips.
    drag = next(s for s in obj.splitlines() if "sim/cockpit2/controls/yoke_roll_ratio" in s)
    for tris, x, z, red in ((4788, 2, 244, -2), (4914, 9, 240, 7)):
        # The donor's invisible drag hull stands above the red cap. Extend
        # its AP target aft along the grip so the default pilot sightline
        # reaches the button before the hull, even at full roll.
        block = m.target("sim/autopilot/ap_disc_trim_interrupt", "AP DISC / trim interrupt",
                         [(red-18,157,z-43), (red+18,157,z-43),
                          (red+18,149,z-2), (red-18,149,z-2)])
        # Correct the larger parallax across the cabin at the right grip.
        tx, ty, tz = (-4, 143, 256.5) if tris == 4788 else (x, 136, z+16)
        for name, desc, dx, dy in (
                ("pitch_trim_down_elec", "Trim nose down", 0, 1),
                ("pitch_trim_up_elec", "Trim nose up", 0, -1),
                ("aileron_trim_left", "Trim left", -1, 0),
                ("aileron_trim_right", "Trim right", 1, 0)):
            wedge = [(0, 0), (dx-dy, dy+dx), (dx+dy, dy-dx)]
            block += m.target("sim/flight_controls/"+name, desc,
                              [(tx+15*u, ty+14*v, tz-7*v) for u, v in wedge])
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
    if panel is not None:
        # One invisible target per breaker cap (breaker_panel.py).
        m.obj = m.obj.rstrip("\n") + "\n" + panel.targets(m)
    return m.finish()


def console(obj):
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
          "sim/cockpit2/switches/alternate_static_air_ratio\n" + m.draw(0) + "\tANIM_end\n")
    return m.finish()
