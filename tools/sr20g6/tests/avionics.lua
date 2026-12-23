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
do
    local rx = "sim/cockpit2/radios/actuators/"
    local light = "laminar/sr22/annunciators/audio/"
    local master = "sim/cockpit2/switches/avionics_power_on"
    local bus = "sim/cockpit2/electrical/bus_volts[1]"
    local model = "sr20g6/field/electrics_ready"
    local panel = "sr20g6/field/audio_powered"
    values[rx.."audio_com_selection"] = 7
    values[rx.."audio_selection_com2"] = 1
    values[rx.."audio_selection_nav2"] = 1
    values[master], values[bus] = 1, 24
    for _,case in ipairs({{0,0,1},{1,1,1},{1,0,0},{1,1,1},{0,0,1}}) do
        values[model], values[panel] = case[1], case[2]
        step()
        for _,name in ipairs({"com2","mic2","nav2","mkr_mute"}) do
            assert(values[light..name] == case[3])
        end
        assert(values[light.."mic1"] == 0)
        assert(values[rx.."audio_com_selection"] == 7)
    end
    values[master], values[bus] = 0, 0
    step()
    assert(values[light.."com2"] == 0)
end
do
    local halo = "sr20g6/field/halo_level"
    local ready = "sr20g6/field/electrics_ready"
    local edge = "sim/cockpit2/switches/generic_lights_switch[10]"
    local bus = "sim/cockpit2/electrical/bus_volts[0]"
    local height = "sim/cockpit2/gauges/indicators/radio_altimeter_height_ft_pilot"
    for _,c in ipairs({{0,0,28,15,1},{0,1,28,400,0},{1,0,28,15,0},
                        {1,.65,0,15,.65},{1,1,28,15,1},{0,1,0,15,0}}) do
        values[ready],values[halo],values[bus],values[height] = c[1],c[2],c[3],c[4]
        step()
        assert(values[edge] == c[5])
    end
end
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
do
    local controller = "laminar/sr22/annunciators/ap/"
    local scale = "sim/cockpit2/electrical/instrument_brightness_ratio_auto[4]"
    local pft, powered, model = "sr20g6/field/afcs_pft_state", "sr20g6/field/keypads_powered", "sr20g6/field/electrics_ready"
    for _,case in ipairs({{1,1,2},{1,1,3},{1,1,4},{1,1,5},{1,0,3},{1,0,4},{0,0,3}}) do
        values[model], values[powered], values[pft] = case[1],case[2],case[3]
        for _,brightness in ipairs({1,0.25,0}) do
            values[scale] = brightness
            step()
            for _,key in ipairs({"ap","fd","lvl","apr","nav","hdg","flc","vnv","vs","alt"}) do
                local normal = key == "vnv" and brightness or 0
                local expected = normal
                if case[1] == 1 then
                    if case[2] == 0 then expected = 0
                    elseif case[3] == 3 then expected = brightness end
                end
                assert(values[controller..key] == expected, "controller "..key)
            end
            assert(values["sim/cockpit2/autopilot/vnav_status"] == 2)
            assert((values["sim/cockpit2/autopilot/servos_on"] or 0) == 0)
        end
    end
    local test = "sr20g6/field/ann_test"
    local gcu = "sim/cockpit/g1000/gcu478_input_sel"
    values[model], values[pft], values[scale] = 1,4,.65
    for _, input in ipairs({0,1,2,3,4}) do
        for _, case in ipairs({{1,0},{1,1},{0,1},{0,0},{1,0}}) do
            values[gcu], values[powered], values[test] = input,case[1],case[2]
            step()
            for i,key in ipairs({"xpdr","com","nav","crs"}) do
                local lit = case[1] == 1 and (case[2] == 1 or i == input)
                assert(values["laminar/sr22/annunciators/"..key] == (lit and .65 or 0), key)
            end
            for _,key in ipairs({"ap","fd","lvl","apr","nav","hdg","flc","vnv","vs","alt"}) do
                local lit = case[1] == 1 and (case[2] == 1 or key == "vnv")
                assert(values[controller..key] == (lit and .65 or 0), "ANN TEST "..key)
            end
            assert(values[gcu] == input and (values["sim/cockpit2/autopilot/servos_on"] or 0) == 0)
        end
    end
    values[gcu], values[test] = 0,0
    local lvl = "sr20g6/field/afcs_level"
    local pitch = lvl.."_pitch"
    local hdg = "sim/cockpit2/autopilot/heading_status"
    local servo = "sim/cockpit2/autopilot/servos_on"
    local hold = "sim/cockpit2/autopilot/heading_hold_status"
    local vs = "sim/cockpit2/autopilot/vvi_status"
    values[model],values[powered],values[pft] = 1,1,4
    values[servo],values[hold],values[vs] = 1,2,2
    for _,brightness in ipairs({1,0.25,0}) do
        values[scale],values[lvl],values[pitch] = brightness,0,0
        step()
        assert(values[controller.."lvl"] == 0 and values[controller.."vs"] == brightness)
        values[pitch],values[hdg] = 1,2
        step()
        assert(values[controller.."lvl"] == 0 and values[controller.."vs"] == 0)
        assert(values[controller.."hdg"] == brightness and values[servo] == 1)
        values[lvl],values[hdg] = 1,0
        step()
        assert(values[controller.."lvl"] == brightness and values[controller.."vs"] == 0)
        assert(values[controller.."ap"] == brightness and values[servo] == 1 and values[vs] == 2)
        values[pft] = 3
        step()
        assert(values[controller.."lvl"] == brightness and values[controller.."vs"] == brightness)
        values[powered] = 0
        step()
        assert(values[controller.."lvl"] == 0 and values[controller.."vs"] == 0)
        values[powered],values[pft] = 1,4
    end
    values[servo],values[hold],values[vs],values[lvl],values[pitch] = 0,0,0,0,0
    values[model],values[scale],values[pft] = 0,1,0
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
-- The indication needs MAIN 2 and a healthy flap circuit, even at a detent.
local main2 = "sim/cockpit2/electrical/bus_volts[1]"
local failed = "sim/operation/failures/rel_flap_act"
for _, supply in ipairs({{0, 0, false}, {24, 0, true}, {28, 6, false}, {28, 0, true}}) do
    values[main2], values[failed] = supply[1], supply[2]
    for _, pair in ipairs({{0, "up"}, {0.015, ""}, {0.49999, "50"}, {0.75, ""}, {1, "100"}}) do
        values["sim/flightmodel2/controls/flap1_deploy_ratio"] = pair[1]
        step()
        for _, light in ipairs({"up", "50", "100"}) do
            local expected = supply[3] and light == pair[2] and 1 or 0
            assert(values["laminar/sr22/annunciators/flaps_" .. light] == expected,
                string.format("flaps %s, ratio %g, bus %g V, failure %d", light, pair[1], supply[1], supply[2]))
        end
    end
end
local pitch = "sr20g6/field/pitch_rocker"
local roll = "sr20g6/field/roll_rocker"
local disc = "sr20g6/field/disconnect_held"
local function hold(command, phase)
    local name = command == "disc" and "sim/autopilot/ap_disc_trim_interrupt"
        or "sim/flight_controls/" .. command
    assert(wrapped[name] and not commands[name])
    wrapped[name][1](phase, .1)
    wrapped[name][2](phase, .1)
    assert(not counts[name])
end
for _, p in ipairs({0,1}) do
    hold("pitch_trim_up_elec", p)
    hold("aileron_trim_left", p)
    hold("disc", p)
    assert(values[pitch] == 1 and values[roll] == -1 and values[disc] == 1)
end
hold("pitch_trim_down_elec", 0)
hold("aileron_trim_right", 0)
assert(values[pitch] == 0 and values[roll] == 0)
hold("pitch_trim_up_elec", 2)
hold("aileron_trim_left", 2)
hold("disc", 2)
assert(values[pitch] == -1 and values[roll] == 1 and values[disc] == 0)
setup_callback_var("IN_REPLAY", 1)
values[screen] = 0.75
do_callout("after_replay")
assert(values[screen] == 0.75)
hold("disc", 0)
assert(values[pitch] == 0 and values[roll] == 0 and values[disc] == 0)
print("Passed simulated XLua pump, dimmer, flap indication, audio panel, yoke switch and replay checks")
