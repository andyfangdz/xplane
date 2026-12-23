-- Exercise the actual XLua namespace and the staged SR22 systems script.
local raw, commands, writes = {}, {}, 0
local chute = "sim/cockpit2/switches/parachute_deploy"
local native = "sim/flight_controls/deploy_parachute"
local base = "sr20g6/caps/"
function XLuaFindDataRef(name) return name end
function XLuaCreateDataRef(name) return name end
function XLuaGetDataRefType(name) return "number" end
function XLuaGetNumber(name) return raw[name] or 0 end
function XLuaSetNumber(name, value)
    assert(not name:match("^sim/flightmodel/position/"))
    assert(not name:match("^sim/flightmodel/forces/"))
    assert(not name:match("^sim/operation/override/"))
    if name == chute then assert(value == 1) writes = writes + 1 end
    raw[name] = value
end
function XLuaCreateCommand(name) return name end
function XLuaFindCommand(name) return name end
function XLuaReplaceCommand(name, handler) commands[name] = handler end
function XLuaWrapCommand() end
dofile("plugins/xlua/init.lua")
run_module_in_namespace(assert(loadfile("plugins/xlua/scripts/SR22.systems/SR22.systems.lua")))
setup_callback_var("SIM_PERIOD", 1/60)
setup_callback_var("IN_REPLAY", 0)
local function get(key) return raw[base .. key] end
local function press(key, seconds)
    local handler = commands[key == native and key or base .. key]
    handler(0,0)
    handler(1,seconds)
    handler(2,seconds)
end
-- On a parked reload X-Plane can report a running-start preference
-- while restoring a stopped engine and unpowered electrical system.
do
    local function step() do_callout("after_physics") end
    local pref = "sim/operation/prefs/startup_running"
    local ground = "sim/flightmodel/failures/onground_any"
    local handle = "laminar/sr22/fuel_selector_pos"
    local tanks = "sim/cockpit2/fuel/fuel_tank_selector"
    local master = "sim/cockpit2/switches/avionics_power_on"
    local pin = "sr20g6/caps/pin_installed"
    local key = "sim/cockpit2/engine/actuators/"
    local bus = "sim/cockpit2/electrical/"
    local function load_parked()
        raw[pref], raw[ground], raw[master] = 1, 1, 1
        do_callout("flight_start")
    end
    local function running_start()
        assert(raw[handle] == 1 and raw[tanks] == 1 and raw[master] == 1 and raw[pin] == 0)
    end
    load_parked()
    step()
    assert(raw[handle] == 0 and raw[tanks] == 0 and raw[master] == 0 and raw[pin] == 1,
           "Cold parked reload inherited running switches")
    -- The same pattern of controls must never reset a second time.
    raw[handle], raw[master], raw[pin] = 1, 1, 0
    step()
    running_start()
    for _,ref in ipairs({
        "sim/flightmodel/engine/ENGN_running[0]", "sim/flightmodel2/misc/auto_start_in_progress",
        key.."starter_hit[0]", key.."ignition_key[0]", key.."mixture_ratio_all", key.."throttle_ratio_all",
        bus.."battery_on[0]", bus.."battery_on[1]", bus.."generator_on[0]", bus.."generator_on[1]",
        "sim/flightmodel/position/groundspeed", "sim/time/is_in_replay", "sim/time/paused", key.."fuel_pump_on[0]"
    }) do
        load_parked()
        raw[ref] = 1
        step()
        running_start()
        raw[ref] = 0
        step()
        running_start()
    end
    load_parked()
    raw[ground] = 0
    step()
    running_start()
    load_parked()
    raw[handle] = 2
    step()
    assert(raw[handle] == 2 and raw[tanks] == 3 and raw[master] == 1 and raw[pin] == 0)
    load_parked()
    raw[master] = 0
    step()
    assert(raw[handle] == 1 and raw[master] == 0 and raw[pin] == 0)
    load_parked()
    raw["sim/flightmodel/position/y_agl"] = 30
    step()
    running_start()
    raw["sim/flightmodel/position/y_agl"] = 0
    load_parked()
    setup_callback_var("IN_REPLAY", 1)
    do_callout("after_replay")
    setup_callback_var("IN_REPLAY", 0)
    step()
    running_start()
    load_parked()
    commands["sr20g6/caps/toggle_cover"](0,0)
    step()
    running_start()
    assert(raw["sr20g6/caps/cover_removed"] == 1)
    raw[pref] = 0
    do_callout("flight_start")
    step()
    assert(raw[handle] == 0 and raw[tanks] == 0 and raw[master] == 0 and raw[pin] == 1)
end

raw["sim/flightmodel/failures/onground_any"]=1
do_callout("flight_start")
assert(get("pin_installed")==1 and get("cover_removed")==0)
press("toggle_cover",0.2)
press("pull_handle",2)
assert(writes==0 and get("handle_ratio")==0)
press("toggle_pin",0.2)
press("toggle_cover",0.2)
press(native,2)
assert(writes==0)
press("toggle_cover",0.2)
for _,key in ipairs({"sim/time/paused","sim/time/is_in_replay"}) do
    raw[key]=1
    press(native,2)
    assert(writes==0)
    raw[key]=0
end
local handle=commands[base.."pull_handle"]
handle(0,0)
handle(1,0.35)
assert(math.abs(get("handle_ratio")-50/72)<0.0001)
handle(2,0.6)
assert(writes==0 and get("handle_ratio")==0)
press("pull_handle",1.1)
assert(writes==1 and raw[chute]==1 and get("deployed")==1)
press(native,2)
press("toggle_cover",0.2)
assert(writes==1 and get("cover_removed")==1)
raw[chute]=0
raw["sim/flightmodel/failures/onground_any"]=0
raw["sim/flightmodel/position/y_agl"]=1500
do_callout("flight_start")
assert(get("deployed")==0 and get("pin_installed")==0)
press("toggle_cover",0.2)
press("toggle_pin",0.2)
assert(get("pin_installed")==0)
local area = "sim/aircraft/specialcontrols/acf_chute_area"
local y = "sim/aircraft/specialcontrols/acf_chute_Y"
local z = "sim/aircraft/specialcontrols/acf_chute_Z"
local speed = "sim/flightmodel/position/true_airspeed"
local rate = "sim/flightmodel/position/Q"
local z0 = -.055372003
raw[area],raw[y],raw[z],raw[speed],raw[rate]=308.12222,.82296,z0,65,0
local function advance(frames, tas, pitch_rate)
    raw[speed],raw[rate]=tas,pitch_rate
    for i=1,frames do do_callout("test_caps_sync") end
end
press(native,1.1)
assert(writes==2 and raw[chute]==1)
assert(raw[area]<.1 and raw[y]<.03)
for i=1,120 do do_callout("test_caps_sync") end
assert(raw[area]<.1)
for i=1,120 do do_callout("test_caps_sync") end
assert(raw[area]>4.9 and raw[area]<5.2)
-- Replay sampled 117d motion as inputs. Check the attachment schedule
-- independently of the flight dynamics, which only X-Plane can evaluate.
advance(120,27.9,-8)
assert(raw[y]>.06 and raw[y]<.111 and raw[z]<z0)
advance(120,17.6,-5)
assert(raw[y]>.10 and raw[y]<.12 and raw[z]<z0)
assert(raw[area]>69 and raw[area]<71)
local t=get("opening_seconds")
local prev=raw[y]
for _,flag in ipairs({"sim/time/paused","sim/time/is_in_replay"}) do
    raw[flag]=1
    advance(12,9.3,63)
    assert(get("opening_seconds")==t and raw[y]==prev)
    raw[flag]=0
end
for i=1,90 do
    advance(1,17.6-8.3*i/90,-5+68*i/90)
    assert(raw[y]>=prev and raw[y]-prev<.004)
    assert(math.abs(raw[z]-z0)<=.160001)
    prev=raw[y]
end
-- At 9.5 s the prior geometry was already 0.69 m high.
assert(raw[y]>.25 and raw[y]<.28 and raw[z]==z0+.16)
assert(raw[area]>269 and raw[area]<278)
advance(1,7.5,-12)
assert(raw[z]<z0 and math.abs(raw[z]-z0+.40*math.rad(12))<.00001)
advance(1,7.5,0)
assert(raw[z]==z0)
advance(270,7.5,12)
assert(raw[y]==.82296 and raw[area]==308.12222 and raw[z]>z0 and raw[z]<z0+.05)
advance(130,7.5,12)
assert(raw[area]==308.12222 and raw[y]==.82296 and raw[z]==z0)
raw[chute]=0
do_callout("flight_start")
press("toggle_cover",0.2)
press(native,1.1)
assert(raw[area]<.1)
raw[chute]=0
do_callout("flight_start")
assert(raw[area]==308.12222 and raw[y]==.82296)

local function restart()
    raw[chute]=0
    do_callout("flight_start")
    press("toggle_cover",0.2)
    press(native,1.1)
end
for _,hz in ipairs({30,120}) do
    setup_callback_var("SIM_PERIOD",1/hz)
    restart()
    advance(hz*10,9,-10)
    assert(math.abs(raw[y]-(.110574+(.82296-.110574)*.352))<.0001)
    assert(raw[z]<z0)
    do_callout("aircraft_unload")
    assert(raw[area]==308.12222 and raw[y]==.82296 and raw[z]==z0)
end
restart()
advance(120*9,13,20)
raw[z]=.09
advance(20,11,35)
assert(raw[z]==.09)
raw[chute]=0
advance(1,10,4)
assert(raw[area]==308.12222 and raw[y]==.82296 and raw[z]==.09)
print("Passed parked reload, CAPS interlocks, area and bridle schedule, external ownership and reset")
