// Extra read-only observer for the separate post-contact pilot experiment.
// Buffer the data in memory until the test pilot pauses or releases control.
// The existing independent touchdown plugin still owns all impact checks.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <cmath>
#include <cstdio>
#include <iterator>

namespace {
XPLMFlightLoopID loop;
XPLMDataRef paused, replay, locked, ground;
constexpr const char* scalars[] = {
    "sim/time/total_flight_time_sec", "sim/flightmodel/position/theta",
    "sim/flightmodel/position/Q", "sim/flightmodel/position/Q_dot",
    "sim/cockpit2/gauges/indicators/airspeed_kts_pilot", "sim/joystick/yoke_pitch_ratio",
    "sim/cockpit2/controls/flap_system_deploy_ratio", "sim/flightmodel/position/local_vy",
    "sim/flightmodel/forces/g_nrml", "sim/flightmodel/forces/fnrml_gear",
    "sim/flightmodel/forces/faxil_gear", "sim/flightmodel/forces/M_gear",
    "sim/flightmodel/forces/M_aero", "sim/flightmodel/forces/M_prop",
    "sim/flightmodel/forces/M_mass", "sim/flightmodel/forces/M_plug_acf",
    "sim/flightmodel/forces/M_total"
};
constexpr const char* pairs[] = {
    "sim/flightmodel2/wing/elevator1_deg", "sim/flightmodel2/gear/tire_part_brake",
    "sim/flightmodel2/gear/tire_skid_ratio", "sim/flightmodel2/gear/tire_rotation_speed_rad_sec",
    "sim/flightmodel2/gear/tire_vertical_force_n_mtr"
};
constexpr int ns = int(std::size(scalars)), np = int(std::size(pairs));
XPLMDataRef scalar[ns], pairRef[np];

struct Frame {
    int cycle, wheels;
    float data[ns+2*np];
    float t() const { return data[0]; }
};
constexpr int capacity = 60000;
Frame frames[capacity];
int count, contact = -1;
bool invalid;

void finish() {
    if (contact >= 0) {
        const float t = frames[contact].t();
        int first = contact;
        while (first > 0 && frames[first].t() > t - 3.f) --first;
        char line[768];
        std::snprintf(line, sizeof line, "[SR20 moment run] 1 %d %d %d\n",
                      count-first, contact-first, int(invalid));
        XPLMDebugString(line);
        for (int i = first; i < count; ++i) {
            const auto& f = frames[i];
            int n = std::snprintf(line, sizeof line, "[SR20 moment] %d %d %d", i-first, f.cycle, f.wheels);
            for (const float value : f.data) {
                if (n < 0 || n+24 >= int(sizeof line)) break;
                n += std::snprintf(line+n, sizeof line-n, " %.9g", value);
            }
            // Truncated lines or missing frames are rejected in the reader.
            if (n < 0 || n+2 > int(sizeof line)) break;
            line[n++] = '\n';
            line[n] = 0;
            XPLMDebugString(line);
        }
    }
    contact = -1;
    count = 0;
    invalid = false;
}

float record(float, float, int, void*) {
    if (!XPLMGetDatai(locked) || XPLMGetDatai(paused) || XPLMGetDatai(replay)) {
        finish();
        return -1.f;
    }
    if (contact >= 0 && frames[count-1].t() >= frames[contact].t()+2.5f) return -1.f;
    if (count == capacity) {
        invalid = true;
        return -1.f;
    }
    Frame& f = frames[count];
    f.cycle = XPLMGetCycleNumber();
    int w[3]{};
    if (XPLMGetDatavi(ground, w, 0, 3) != 3) invalid = true;
    f.wheels = (w[0] ? 4 : 0) | (w[1] ? 1 : 0) | (w[2] ? 2 : 0);
    for (int i = 0; i < ns; ++i) f.data[i] = XPLMGetDataf(scalar[i]);
    for (int i = 0; i < np; ++i) {
        if (XPLMGetDatavf(pairRef[i], f.data+ns+2*i, i == 0 ? 8 : 1, 2) != 2) invalid = true;
    }
    for (float value : f.data) if (!std::isfinite(value)) invalid = true;
    if (contact < 0 && (f.wheels & 3) && f.t() > frames[0].t()+3.f) contact = count;
    ++count;
    return -1.f;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 landing moment test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.moment");
    std::snprintf(description, 256, "%s", "Pitch moments across touchdown for isolated test aircraft");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (loop) return 1;
    paused = XPLMFindDataRef("sim/time/paused");
    replay = XPLMFindDataRef("sim/time/is_in_replay");
    locked = XPLMFindDataRef("sim/operation/override/override_joystick");
    ground = XPLMFindDataRef("sim/flightmodel2/gear/on_ground");
    if (!paused || !replay || !locked || !ground) return 0;
    for (int i = 0; i < ns; ++i) {
        scalar[i] = XPLMFindDataRef(scalars[i]);
        if (!scalar[i]) return 0;
    }
    for (int i = 0; i < np; ++i) {
        pairRef[i] = XPLMFindDataRef(pairs[i]);
        if (!pairRef[i]) return 0;
    }
    XPLMCreateFlightLoop_t cfg{};
    cfg.structSize = sizeof cfg;
    cfg.callbackFunc = record;
    cfg.phase = xplm_FlightLoop_Phase_AfterFlightModel;
    loop = XPLMCreateFlightLoop(&cfg);
    if (!loop) return 0;
    XPLMScheduleFlightLoop(loop, -1, 1);
    return 1;
}

PLUGIN_API void XPluginDisable() {
    if (loop) XPLMDestroyFlightLoop(loop);
    loop = nullptr;
    finish();
}

PLUGIN_API void XPluginStop() { XPluginDisable(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int message, void*) {
    if (message == XPLM_MSG_AIRPORT_LOADED) finish();
}
