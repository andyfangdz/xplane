"""Fit the SR20 simulator's guarded CAPS controls to a staged donor cockpit."""
from math import cos, sin, hypot, tau
from pathlib import Path
import re


COCKPIT = "SR22_cockpit.obj"
PANEL = "objects/SR22_int2.obj"
LUA = "plugins/xlua/scripts/SR22.systems/SR22.systems.lua"
BASE = "sr20g6/caps/"
COMMANDS = [BASE+k for k in ("toggle_pin", "toggle_cover", "pull_handle")]
REFS = [BASE+k for k in ("pin_installed", "cover_removed", "handle_ratio", "deployed")]
NATIVE = "sim/flight_controls/deploy_parachute"
SWITCH = "sim/cockpit2/switches/parachute_deploy"

# Unlit samples from the staged int2 atlas. No new textures or draw objects.
RED, BLACK, METAL, WHITE = (1394,356), (112,532), (1782,2862), (1942,2472)


def cross(a, b):
    return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))


def unit(a):
    scale = hypot(*a)
    return tuple(x/scale for x in a)


class Mesh:
    """Append independent ranges, leaving all existing VT and IDX offsets intact."""
    def __init__(self, obj):
        self.obj = obj
        self.counts = re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", obj)
        if not self.counts:
            raise ValueError("Expected donor OBJ8 triangle counts")
        self.nv, self.ni = map(int, self.counts.groups())
        self.vertices, self.indices = [], []
        self.begin = self.ni

    def face(self, points, n, color):
        # X-Plane faces wind clockwise as viewed along the inward normal.
        u, v = color
        start = self.nv + len(self.vertices)
        for i, point in enumerate(points):
            uv = (u+(i in (1, 2)))/4096, 1-(v+(i >= 2))/4096
            self.vertices.append("VT\t"+"\t".join(f"{x:.8f}" for x in (*point,*n,*uv)))
        self.indices.extend((start,start+1,start+2))
        if len(points) == 4:
            self.indices.extend((start,start+2,start+3))

    def box(self, center, size, color):
        for axis in range(3):
            for side in (-1,1):
                n = [0,0,0]
                n[axis] = side
                points = []
                for a,b in ((-1,-1),(-1,1),(1,1),(1,-1)):
                    signs = n.copy()
                    signs[(axis+1)%3], signs[(axis+2)%3] = a, b*side
                    points.append(tuple(x+d*s/2 for x,d,s in zip(center,size,signs)))
                self.face(points,n,color)

    def tube(self, a, b, radius, color, sides=16):
        axis = unit(tuple(y-x for x,y in zip(a,b)))
        u = unit(cross(axis,(1,0,0) if abs(axis[0])<.9 else (0,1,0)))
        v = cross(axis,u)
        def radial(i):
            angle = tau*i/sides
            return tuple(x*cos(angle)+y*sin(angle) for x,y in zip(u,v))
        def rim(pt, i):
            return tuple(x+radius*d for x,d in zip(pt,radial(i)))
        for i in range(sides):
            self.face((rim(a,i),rim(b,i),rim(b,i+1),rim(a,i+1)),radial(i+.5),color)
            self.face((a,rim(a,i),rim(a,i+1)),tuple(-x for x in axis),color)
            self.face((b,rim(b,i+1),rim(b,i)),axis,color)

    def tris(self):
        end = self.ni + len(self.indices)
        command = f"TRIS\t{self.begin} {end-self.begin}"
        self.begin = end
        return command

    def finish(self):
        header = f"POINT_COUNTS\t{self.nv+len(self.vertices)}\t0\t0\t{self.ni+len(self.indices)}"
        obj = self.obj[:self.counts.start()]+header+self.obj[self.counts.end():]
        first = obj.index("\nIDX")
        tail = obj.index("\n",obj.rindex("\nIDX")+1)
        return (obj[:first]+"\n"+"\n".join(self.vertices)+obj[first:tail]
                +"".join(f"\nIDX\t{k}" for k in self.indices)+obj[tail:])


def group(text, hide=None, drop=0):
    rows = ["ANIM_begin"]
    if hide:
        value, ref = hide
        span = "0.5 1" if value else "0 0.5"
        rows.append(f"ANIM_hide\t{span} {ref}")
    if drop:
        rows.append(f"ANIM_trans\t0 0 0 0 {-drop:.6f} 0 0 1 {REFS[2]}")
    return "\n".join([*rows,text,"ANIM_end"])


def visible(obj):
    # This is the entire closed cover component, including its perimeter.
    marker = "TRIS\t66834 327762"
    if obj.count(marker) != 1:
        raise ValueError("Unexpected SR22 ceiling draw range")
    m = Mesh(obj)
    rows = ["TRIS\t66834 295425", group("TRIS\t362259 1002",(1,REFS[1])),
            "TRIS\t363261 31335"]
    # Black pull tab. It hangs from the forward edge of the cover, clear of
    # the WARNING label, and inside the click box in manipulators().
    m.box((0,2.0048,-.3035),(.024,.0116,.0014),BLACK)
    # Fixed retainer in front of a dark liner. Without the liner the open
    # recess shows the underside of the roof skin around the retainer.
    m.face([(x,2.0425,z) for x,z in ((-.075,-.055),(.075,-.055),(.075,-.285),(-.075,-.285))],
           (0,-1,0),BLACK)
    m.box((0,2.044,-.169),(.076,.006,.15),BLACK)
    m.tube((0,2.035,-.169),(0,2.047,-.169),.015,METAL)
    m.tube((-.049,2.038,-.169),(-.014,2.038,-.169),.004,BLACK)
    rows.append(m.tris())
    # Safety pin, loop and cloth streamer down the left edge.
    m.tube((-.085,2.038,-.169),(.018,2.038,-.169),.0018,METAL)
    for i in range(16):
        def ring(k):
            return (-.085,2.02+.018*cos(tau*k/16),-.169+.013*sin(tau*k/16))
        m.tube(ring(i),ring(i+1),.0015,METAL,6)
    m.box((-.085,1.948,-.169),(.002,.116,.026),RED)
    for y in (1.897,1.901,1.992):
        m.box((-.085,y,-.169),(.0024,.0015,.025),WHITE)
    rows.append(group(m.tris(),(0,REFS[0])))
    # The grip at rest is 24 mm thick and reaches down to 2.014 m, below the
    # skin of the curved cover (2.010 to 2.018 m). The pilot cannot see it
    # with the cover on, so draw it only with the cover off.
    closed = (0,REFS[1])
    # Telescoping cable sections stay inside the roof at rest.
    for i in range(1,7):
        m.tube((0,2.024,-.169),(0,2.041,-.169),.0034-i*.00025,METAL,10)
        rows.append(group(m.tris(),closed,drop=.012*i))
    m.tube((0,2.026,-.169),(0,2.039,-.169),.007,METAL)
    m.tube((0,2.026,-.237),(0,2.026,-.101),.011,RED,24)
    for z in (-.237,-.102):
        m.tube((0,2.026,z),(0,2.026,z+.003),.012,RED,24)
    for i in range(1,10):
        z = -.234+i*.013
        m.tube((0,2.026,z),(0,2.026,z+.0012),.0113,RED)
    rows.append(group(m.tris(),closed,drop=.072))
    return m.finish().replace(marker,"\n".join(rows))


def manipulators(obj):
    pattern = r"ATTR_manip_command\s+hand\s+"+NATIVE+r"\s+Deploy Parachute\s+TRIS\s+7752 330"
    if len(re.findall(pattern,obj)) != 1:
        raise ValueError("Expected one stock CAPS control")
    m = Mesh(obj)
    def button(i, label, tris):
        return f"ATTR_manip_command\thand\t{COMMANDS[i]}\tCAPS - {label}\n{tris}"
    rows = [group(button(1,"remove cover","TRIS\t7752 330"),(1,REFS[1]))]
    m.box((0,2.005,-.286),(.049,.013,.038),BLACK)
    rows.append(button(1,"toggle cover",m.tris()))
    m.box((-.085,1.955,-.169),(.014,.136,.031),RED)
    rows.append(group(button(0,"remove safety pin",m.tris()),(0,REFS[0])))
    m.box((-.038,2.032,-.169),(.022,.022,.041),BLACK)
    rows.append(group(group(button(0,"install safety pin on ground",m.tris()),
                            (1,REFS[0])),(0,REFS[1])))
    m.box((0,2.026,-.169),(.040,.027,.144),RED)
    rows.append(group(button(2,"hold to pull handle",m.tris()),(0,REFS[1]),.072))
    return re.sub(pattern,lambda _: "\n".join(rows),m.finish())


SYSTEM = """
-- SR20 Field Edition. A held command represents a deliberate pull.
caps_switch = find_dataref("sim/cockpit2/switches/parachute_deploy")
caps_ground = find_dataref("sim/flightmodel/failures/onground_any")
caps_height = find_dataref("sim/flightmodel/position/y_agl")
caps_paused = find_dataref("sim/time/paused")
caps_replay = find_dataref("sim/time/is_in_replay")
caps_pin = create_dataref("sr20g6/caps/pin_installed","number")
caps_open = create_dataref("sr20g6/caps/cover_removed","number")
caps_handle = create_dataref("sr20g6/caps/handle_ratio","number")
caps_deployed = create_dataref("sr20g6/caps/deployed","number")
local pulling = false
-- Model the resultant of the three harness loads at X-Plane's single
-- attachment point. X-Plane supplies all forces and rigid-body motion.
caps_area = find_dataref("sim/aircraft/specialcontrols/acf_chute_area")
caps_y = find_dataref("sim/aircraft/specialcontrols/acf_chute_Y")
caps_z = find_dataref("sim/aircraft/specialcontrols/acf_chute_Z")
caps_tas = find_dataref("sim/flightmodel/position/true_airspeed")
caps_q = find_dataref("sim/flightmodel/position/Q")
caps_elapsed = create_dataref("sr20g6/caps/opening_seconds","number")
local original_area, original_y, original_z, last_area, last_y, last_z
local function smooth(x)
    x=math.min(1,math.max(0,x))
    return x*x*(3-2*x)
end
local function ours()
    return last_area and math.abs(caps_area-last_area) < 0.001
        and math.abs(caps_y-last_y) < 0.0001
end
local function release_opening()
    if last_area and math.abs(caps_area-last_area) < 0.001 then caps_area=original_area end
    if last_y and math.abs(caps_y-last_y) < 0.0001 then caps_y=original_y end
    if last_z and math.abs(caps_z-last_z) < 0.0001 then caps_z=original_z end
    last_area,last_y,last_z=nil,nil,nil
end
local function opening()
    if not ours() or caps_elapsed >= 16 then release_opening() return end
    local t=caps_elapsed
    local v=math.abs(caps_tas)
    if v~=v or caps_q~=caps_q then release_opening() return end
    local fabric=math.min(1, math.max(0,(t-2)/4))
    local limit=21600/math.max(1,v*v)
    local exposed=math.min(original_area,0.08+original_area*fabric*fabric,limit)
    -- Restore full drag authority as airspeed falls, with any residual
    -- difference blended out after the eight-second transition.
    local settle=math.min(1,math.max(0,(t-8)/4))
    last_area=original_area+(exposed-original_area)*(1-settle)
    -- Keep the opening moment arm short until the snub releases. The
    -- eight-second handoff must not accelerate as true airspeed collapses.
    local snub=original_y*0.025+0.09*smooth((55-v)/34)*smooth((t-2)/2)
    last_y=original_y+(snub-original_y)*(1-smooth((t-8)/5))
    caps_area=last_area
    caps_y=last_y
    -- In near-vertical descent the descending end of the fuselage takes
    -- more riser tension. Positive pitch rate loads the aft (+Z) riser.
    -- Fade the transient displacement out before surrendering geometry.
    if last_z and math.abs(caps_z-last_z) < 0.0001 then
        local shift=math.max(-0.16,math.min(0.16,0.40*math.rad(caps_q)))
        local weight=smooth((30-v)/18)*smooth((t-2)/3)*(1-smooth((t-12)/4))
        last_z=original_z+shift*weight
        caps_z=last_z
    else last_z=nil end
end
local function begin_opening()
    if caps_ground == 1 or math.abs(caps_area-308.12222) > 0.01
        or math.abs(caps_y-0.82296) > 0.001 then return end
    original_area,original_y=caps_area,caps_y
    last_area,last_y=original_area,original_y
    -- X-Plane exposes the arm relative to the ACF reference CG.
    -- (chute_z 0 ft - cgZ 0.181666667 ft) * 0.3048 = -0.055372 m.
    -- Only take the stock Field arm. Leave external changes alone.
    if math.abs(caps_z+0.055372)<0.0001 then original_z,last_z=caps_z,caps_z end
    caps_elapsed=0
    opening()
end


local function available()
    return caps_paused == 0 and caps_replay == 0 and IN_REPLAY ~= 1
        and caps_deployed == 0 and caps_switch == 0
end
local function pin(phase)
    if phase ~= 0 or not available() or pulling then return end
    if caps_pin == 1 then caps_pin = 0
    elseif caps_ground == 1 and caps_open == 1 then caps_pin = 1 end
end
local function cover(phase)
    if phase == 0 and available() and not pulling then caps_open = 1 - caps_open end
end
local function pull(phase, elapsed)
    local clear = available() and caps_pin == 0 and caps_open == 1
    if phase == 0 then
        pulling = clear
    elseif pulling and clear then
        -- First 50 mm take up slack, then a slower second stage.
        caps_handle = math.min(1, (math.min(elapsed/0.35,1)*50 +
                      math.max(0,(elapsed-0.35)/0.65)*22)/72)
        if elapsed >= 1 then
            pulling = false
            begin_opening()
            caps_switch = 1
            caps_deployed = 1
        end
    end
    if phase == 2 or not clear then
        pulling = false
        if caps_deployed == 0 then caps_handle = 0 end
    end
end
-- Reconcile once, before publishing the selector on the first
-- physics frame. A same-aircraft reload can report an engines-on
-- preference while restoring the cold airframe. Never write the
-- preference or apply this correction during normal pilot operation.
sr20_running = find_dataref("sim/flightmodel/engine/ENGN_running[0]")
sr20_gs = find_dataref("sim/flightmodel/position/groundspeed")
sr20_bat1 = find_dataref("sim/cockpit2/electrical/battery_on[0]")
sr20_bat2 = find_dataref("sim/cockpit2/electrical/battery_on[1]")
sr20_gen1 = find_dataref("sim/cockpit2/electrical/generator_on[0]")
sr20_gen2 = find_dataref("sim/cockpit2/electrical/generator_on[1]")
sr20_key = find_dataref("sim/cockpit2/engine/actuators/ignition_key[0]")
sr20_starter = find_dataref("sim/cockpit2/engine/actuators/starter_hit[0]")
sr20_throttle = find_dataref("sim/cockpit2/engine/actuators/throttle_ratio_all")
sr20_mixture = find_dataref("sim/cockpit2/engine/actuators/mixture_ratio_all")
local check_start = false
local function reconcile_start()
    if not check_start then return end
    check_start = false
    if available() and caps_ground == 1 and caps_height < 3 and math.abs(sr20_gs) < 0.1
        and sr20_running == 0 and simDR_auto_start == 0 and sr20_starter == 0
        and sr20_key == 0 and simDR_fuel_pump == 0
        and sr20_bat1 == 0 and sr20_bat2 == 0 and sr20_gen1 == 0 and sr20_gen2 == 0
        and math.abs(sr20_throttle) < 0.01 and math.abs(sr20_mixture) < 0.01
        and sr22_fuel_selector == 1 and simD_avionics == 1
        and caps_pin == 0 and caps_open == 0 and not pulling then
        sr22_set_systems_CD()
        caps_pin = 1
    end
end
local function caps_start()
    check_start = simDR_startup_running == 1
    release_opening()
    caps_elapsed=0
    pulling = false
    caps_pin = (simDR_startup_running == 0 and caps_height < 3) and 1 or 0
    caps_open, caps_handle, caps_deployed = 0, 0, 0
end
function aircraft_unload()
    release_opening()
end
local function caps_sync()
    reconcile_start()
    if last_area and caps_paused==0 and caps_replay==0 and IN_REPLAY~=1 then
        if caps_switch==1 then
            caps_elapsed=caps_elapsed+math.max(0,math.min(SIM_PERIOD,0.25))
            opening()
        else release_opening() end
    end
    if caps_switch == 1 then
        pulling = false
        caps_pin, caps_open, caps_handle, caps_deployed = 0, 1, 1, 1
    end
end
create_command("sr20g6/caps/toggle_pin","CAPS safety pin",pin)
create_command("sr20g6/caps/toggle_cover","CAPS handle cover",cover)
create_command("sr20g6/caps/pull_handle","CAPS handle - hold to deploy",pull)
replace_command("sim/flight_controls/deploy_parachute",pull)
"""


def systems(lua):
    if BASE in lua or "boost_pump_prime" in lua:
        raise ValueError("Apply CAPS once after avionics conversion")
    start, update, replay = "function flight_start()", "function after_physics()", "function after_replay()"
    if any(lua.count(hook) != 1 for hook in (start, update, replay)):
        raise ValueError("Expected stock XLua flight hooks")
    return lua.replace(start,SYSTEM+"\n"+start+"\n    caps_start()").replace(
        update,update+"\n    caps_sync()").replace(replay, replay+"\n    check_start = false")


def convert(package: Path):
    if (package/"Cirrus SR22.acf").exists() or not (package/"SR20_G6.acf").is_file():
        raise ValueError("Expected staged Field Edition")
    updates = {}
    for rel, transform in ((COCKPIT,manipulators), (PANEL,visible), (LUA,systems)):
        path = package/rel
        if path.resolve() != package.resolve()/rel or path.stat().st_nlink > 1:
            raise ValueError("Refusing a linked aircraft file")
        updates[rel] = transform(path.read_text(encoding="latin1"))
    for rel, text in updates.items():
        (package/rel).write_text(text,encoding="latin1",newline="\n")
    return dict(files=list(updates), commands=COMMANDS, datarefs=REFS)
