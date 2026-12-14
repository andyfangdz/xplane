-- Run with Lua 5.1 from the generated package. Exercise the installed XLua
-- namespace implementation against a numeric mock, without X-Plane.
local values, commands = {}, {}
local wrapped, counts = {}, {}
function XLuaFindCommand(name) return name end
function XLuaWrapCommand(name, before, after) wrapped[name] = {before, after} end
function XLuaCommandOnce(name)
    counts[name] = (counts[name] or 0) + 1
    for phase=0,2 do
        wrapped[name][1](phase,0)
        wrapped[name][2](phase,0)
    end
end

function XLuaFindDataRef(name) return name end
function XLuaCreateDataRef(name) return name end
function XLuaGetDataRefType(name) return "number" end
function XLuaGetNumber(name) return values[name] or 0 end
function XLuaSetNumber(name, value) values[name] = value end
function XLuaCreateCommand(name) return name end
function XLuaReplaceCommand(name, handler) commands[name] = handler end

dofile("plugins/xlua/init.lua")
run_module_in_namespace(assert(loadfile("plugins/xlua/scripts/SR22.systems/SR22.systems.lua")))
setup_callback_var("SIM_PERIOD", 1/60)
setup_callback_var("IN_REPLAY", 0)
do_callout("flight_start")
local function step() do_callout("after_physics") end
local switch = "laminar/sr22/switch/boost_pump"
local pump = "sim/cockpit2/engine/actuators/fuel_pump_on[0]"
assert(not commands[switch .. "_prime"])
assert(not commands["laminar/sr22/switch/ice_protect_on"])

for _, press in ipairs({"up", "up", "dn", "dn", "boost", "off"}) do
    local handler = commands[switch .. "_" .. press]
    local expected = (press == "up" or press == "boost") and 1 or 0
    for phase = 0, 2 do
        handler(phase, 0.2)
        step()
        assert(values[pump] == expected and values[switch] == expected)
    end
end
values[pump] = 1
step()
assert(values[switch] == 1)

local dimmer = "sim/cockpit2/switches/instrument_brightness_ratio[0]"
local screen = "sim/cockpit2/switches/instrument_brightness_ratio[1]"
local annunciators = "sim/cockpit2/switches/instrument_brightness_ratio[4]"
values["sim/graphics/scenery/sun_pitch_degrees"] = 20
step()
assert(values[dimmer] == 0 and values[screen] == 1 and values[annunciators] == 1)
values[dimmer] = 1
step()
local bright = values[screen]
assert(bright > 0 and bright < 1 and values[annunciators] == 1)
values[dimmer] = 0.25
step()
assert(values[screen] < bright and values[annunciators] < 1)

values["sim/cockpit2/electrical/instrument_brightness_ratio_auto[4]"] = 1
local selector = "laminar/sr22/fuel_selector_pos"
local release, guard = "sr20g6/field/fuel_release", "sr20g6/field/fuel_guard_open"
local function press(name)
    for phase=0,2 do commands[name](phase,0.1) end
    step()
end
for _,pair in ipairs({{"left",1,0},{"right",2,3}}) do
    local side = "laminar/sr22/fuel_sel_" .. pair[1]
    press(side.."_select")
    press(side)
    press(side.."_off")
    assert(values[selector] == pair[2] and values[guard] == 0)
    press(release)
    assert(values[guard] == 1)
    press(side)
    assert(values[selector] == pair[3] and values[guard] == 0)
    press(side.."_select")
    press(release)
    for i=1,305 do step() end
    press(side.."_off")
    assert(values[selector] == pair[2] and values[guard] == 0)
    press(release)
    press(side.."_off")
    assert(values[selector] == pair[3] and values[guard] == 0)
end
for status=0,2 do
    values["sim/cockpit2/autopilot/vnav_status"] = status
    step()
    assert(values["laminar/sr22/annunciators/ap/vnv"] == (status>0 and 1 or 0))
end
local air = "laminar/sr22/alt_air_pull"
local on,off = "sim/altair/alternate_air_on_1","sim/altair/alternate_air_off_1"
values[air] = .72
step()
step()
assert(counts[on] == 1)
values[air] = .3
step()
assert(counts[off] == 1)
XLuaCommandOnce(on)
step()
assert(values[air] == 1 and counts[on] == 2)
for _, pair in ipairs({{0, "up"}, {0.015, ""}, {0.49999, "50"}, {0.75, ""}, {1, "100"}}) do
    values["sim/flightmodel2/controls/flap1_deploy_ratio"] = pair[1]
    step()
    for _, light in ipairs({"up", "50", "100"}) do
        assert(values["laminar/sr22/annunciators/flaps_" .. light] == (light == pair[2] and 1 or 0))
    end
end
setup_callback_var("IN_REPLAY", 1)
values[screen] = 0.75
do_callout("after_replay")
assert(values[screen] == 0.75)
print("Passed simulated XLua pump, dimmer, flap indication and replay checks")
