// Optional, aircraft-local observer for disposable AFCS trials. Never
// package it with the Field plugin. Record only simulator values, on the
// simulator thread. No command, actuator, aircraft, file or override writes.
// Defer Log.txt output while the simulation is moving.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <cmath>
#include <cstdio>

namespace {
XPLMFlightLoopID before, after;
struct Ref {
    const char* name;
    XPLMDataRef ref = nullptr;
    bool bind() {
        if (!ref) ref = XPLMFindDataRef(name);
        return ref != nullptr;
    }
    int i() const { return XPLMGetDatai(ref); }
    float f() const { return XPLMGetDataf(ref); }
};

Ref paused{"sim/time/paused"}, replay{"sim/time/is_in_replay"}, timeRef{"sim/time/total_flight_time_sec"};
Ref servo{"sim/joystick/servo_pitch_ratio"}, trim{"sim/cockpit2/controls/elevator_trim"};
Ref attitude{"sim/flightmodel/position/theta"}, aps{"sim/cockpit2/autopilot/servos_on"};
Ref vmode{"sim/cockpit2/autopilot/altitude_mode"}, mode{"sim/cockpit2/autopilot/flight_director_mode"};
Ref speed{"sim/cockpit2/gauges/indicators/airspeed_kts_pilot"};
Ref version{"sr20g6/field/version"}, active{"sr20g6/field/active"}, matched{"sr20g6/field/aircraft_match"};

Ref analog[] = {
    {"sim/cockpit2/gauges/indicators/pitch_AHARS_deg_pilot"},
    {"sim/flightmodel/position/Q"},
    {"sim/flightmodel/forces/g_nrml"},
    {"sim/flightmodel/position/alpha"},
    {"sim/flightmodel/position/vh_ind_fpm"},
    {"sim/cockpit2/autopilot/flight_director_pitch_deg"},
    {"sim/flightmodel/controls/elv_trim"},
    {"sim/flightmodel2/controls/elevator_trim"},
    {"sim/cockpit2/controls/total_pitch_ratio"},
    {"sim/flightmodel2/controls/pitch_ratio"},
    {"sim/flightmodel/controls/hstab1_elv1def"},
    {"sim/joystick/yoke_pitch_ratio"},
    {"sr20g6/field/afcs_usp"},
    {"sr20g6/field/cb_pitch_trim_amps"},
    {"sr20g6/field/disconnect_held"},
    {"sr20g6/field/afcs_mistrim"},
};
Ref flags[] = {
    {"sim/cockpit2/autopilot/electric_trim_on"},
    {"sim/cockpit2/autopilot/autopilot_trim_fail"},
    {"sim/cockpit2/annunciators/autopilot_trim_up"},
    {"sim/cockpit2/annunciators/autopilot_trim_down"},
    {"sim/cockpit2/annunciators/autopilot_trim_fail"},
    {"sim/cockpit2/annunciators/electric_trim_off"},
    {"sim/operation/override/override_flightdir_ptch"},
    {"sim/operation/override/override_pitch_trim"},
    {"sim/operation/override/override_joystick"},
    {"sim/operation/override/override_esp"},
    {"sim/cockpit2/annunciators/stall_warning"},
    {"sim/operation/failures/rel_trim_elv"},
    {"sim/operation/failures/rel_servo_elev"},
    {"sim/operation/failures/rel_elv_trim_run"},
};
Ref mistrim{"sim/cockpit2/autopilot/pitch_mistrim"};

bool ready;
bool eligible() {
    if (!ready) {
        if (!version.bind() || !matched.bind() || !active.bind()) return false;
        for (auto& r: analog) if (!r.bind()) return false;
        for (auto& r: flags) if (!r.bind()) return false;
        ready = true;
    }
    return version.f() == 139.f && matched.f() == 1.f && active.f() == 1.f;
}

struct Pre {
    int index;
    float time, pitch, servo, trim;
};
struct Frame {
    Pre pre;
    int cycle, kind, vertical, demand;
    unsigned bits;
    float time, kias, pitch, servo, trim, values[sizeof analog / sizeof(Ref)];
};

// This also establishes a hard memory bound if an observation never ends.
constexpr int capacity = 42000;
Frame frames[capacity];
Pre pre;
int calls, count, dropped;

void finish() {
    if (!count) return;
    char out[768];
    std::snprintf(out, sizeof out, "[SR20 guidance] count=%d dropped=%d\n", count, dropped);
    XPLMDebugString(out);
    for (int k = 0; k < count; ++k) {
        const auto& s = frames[k];
        int n = std::snprintf(out, sizeof out,
            "[SR20 G] %d %d %d %d %d %d %u %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g",
            k, s.pre.index, s.cycle, s.kind, s.vertical, s.demand, s.bits,
            s.pre.time, s.pre.pitch, s.pre.servo, s.pre.trim,
            s.time, s.kias, s.pitch, s.servo, s.trim);
        for (float value: s.values) {
            if (n <= 0 || n > 740) break;
            n += std::snprintf(out+n, sizeof out-static_cast<size_t>(n), " %.9g", value);
        }
        if (n > 0 && n < 766) {
            out[n++] = '\n';
            out[n] = '\0';
            XPLMDebugString(out);
        } else {
            XPLMDebugString("[SR20 guidance] formatting error\n");
        }
    }
    count = dropped = 0;
}

float observe(float, float, int, void* phase) {
    if (phase == &before) {
        pre = {XPLMGetCycleNumber(), timeRef.f(), attitude.f(), servo.f(), trim.f()};
        ++calls;
        return -1.f;
    }
    if (calls != 1) pre.index = -1;
    calls = 0;
    if (paused.i() || replay.i()) {
        finish();
        return -1.f;
    }
    // Identify each window by its observed states. Retain measurements
    // through auto-trim changes, ESP release and the normal return to VS.
    const int vertical = vmode.i();
    const bool vs = aps.i() == 1 && mode.i() == 2 && vertical == 4 && speed.f() <= 118.f;
    const bool pitch = aps.i() == 0 && mode.i() == 0 && std::abs(attitude.f()) > 6.f;
    if (!(vs || pitch) || speed.f() < 60.f || speed.f() > 168.f || !eligible()) return -1.f;
    if (count == capacity) {
        ++dropped;
        return -1.f;
    }
    auto& s = frames[count++];
    s.pre = pre;
    s.cycle = XPLMGetCycleNumber();
    s.kind = vs ? 1 : 2;
    s.vertical = vertical;
    s.demand = mistrim.i();
    s.bits = 0;
    unsigned mask = 1;
    for (auto& r: flags) {
        if (r.i() != 0) s.bits |= mask;
        mask <<= 1;
    }
    s.time = timeRef.f();
    s.kias = speed.f();
    s.pitch = attitude.f();
    s.servo = servo.f();
    s.trim = trim.f();
    int k = 0;
    for (auto& r: analog) s.values[k++] = r.f();
    return -1.f;
}

void clear() {
    if (before) XPLMDestroyFlightLoop(before);
    if (after) XPLMDestroyFlightLoop(after);
    before = after = nullptr;
    calls = 0;
    finish();
    ready = false;
    version.ref = active.ref = matched.ref = nullptr;
    for (auto& r: analog) r.ref = nullptr;
}
} // namespace

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 guidance test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.guidance");
    std::snprintf(description, 256, "%s", "Frame comparison for a separate simulator trial");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (after) return 1;
    if (!paused.bind() || !replay.bind() || !timeRef.bind() || !servo.bind() || !trim.bind()
        || !attitude.bind() || !aps.bind() || !vmode.bind() || !mode.bind() || !mistrim.bind()
        || !speed.bind()) return 0;
    XPLMCreateFlightLoop_t cfg{};
    cfg.structSize = sizeof cfg;
    cfg.callbackFunc = observe;
    cfg.phase = xplm_FlightLoop_Phase_BeforeFlightModel;
    cfg.refcon = &before;
    before = XPLMCreateFlightLoop(&cfg);
    if (!before) return 0;
    cfg.phase = xplm_FlightLoop_Phase_AfterFlightModel;
    cfg.refcon = &after;
    after = XPLMCreateFlightLoop(&cfg);
    if (!after) {
        clear();
        return 0;
    }
    XPLMScheduleFlightLoop(before, -1, 1);
    XPLMScheduleFlightLoop(after, -1, 1);
    return 1;
}

PLUGIN_API void XPluginDisable() { clear(); }
PLUGIN_API void XPluginStop() { clear(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int message, void*) {
    if (message == XPLM_MSG_AIRPORT_LOADED) finish();
}
