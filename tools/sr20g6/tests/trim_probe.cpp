// Optional read-only observer for an isolated trim_flight.py trial.
// Buffer callback pairs while the test pilot owns the controls. Emit
// only after it pauses or releases. No hardware, command or axis writes.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace {
XPLMFlightLoopID before, after;
int preCycle, preCalls;
XPLMDataRef flight, paused, replay, lock, trim, mass, flaps, active, amps, matched;

struct Frame {
    int pre, cycle;
    float t, position, current, kg, deploy;
};
constexpr int capacity = 120000;
Frame frames[capacity];
int count;
bool invalid;

bool moving(int i) {
    return i > 0 && frames[i].position != frames[i-1].position;
}

void finish() {
    if (!count) {
        invalid = false;
        return;
    }
    int changes = 0, gaps = 0, bad = 0, loaded = 0;
    float largest = 0.f;
    // The offline host uses a shared cycle number. In 12.4.5 the two
    // callbacks have consecutive cycle numbers.
    const int sep = frames[0].cycle - frames[0].pre;
    for (int i = 0; i < count; ++i) {
        const Frame& f = frames[i];
        if (f.pre < 0 || sep < 0 || sep > 1 || f.cycle - f.pre != sep) ++gaps;
        if (!(std::isfinite(f.t) && f.kg > 1100.f && f.kg < 1450.f
                && std::abs(f.position) < .95f && f.current >= 0.f && f.current < 6.f
                && f.deploy >= -.01f && f.deploy <= 1.01f)) ++bad;
        if (i) {
            const float dt = f.t - frames[i-1].t;
            largest = std::max(largest, dt);
            if (dt <= 0.f || dt > .07f || f.pre != frames[i-1].cycle + 1) ++gaps;
        }
        if (moving(i)) ++changes;
        if (f.current > .1f) ++loaded;
    }
    char line[384];
    std::snprintf(line, sizeof line,
        "[SR20 trim run] count=%d first=%.9g end=%.9g start=%.9g last=%.9g changes=%d loaded=%d gap=%d bad=%d max=%.9g invalid=%d sep=%d\n",
        count, frames[0].t, frames[count-1].t, frames[0].position, frames[count-1].position,
        changes, loaded, gaps, bad, largest, invalid ? 1 : 0, sep);
    XPLMDebugString(line);
    for (int i = 0; i < count; ++i) {
        // Include two still frames on each side and all motor-load samples.
        bool keep = i == 0 || i == count-1;
        for (int j = std::max(0, i-2); j <= std::min(count-1, i+2); ++j) {
            if (moving(j) || frames[j].current > .1f) keep = true;
        }
        if (!keep) continue;
        const Frame& f = frames[i];
        std::snprintf(line, sizeof line, "[SR20 trim frame] %d %d %d %.9g %.9g %.9g %.9g %.9g\n",
            i, f.pre, f.cycle, f.t, f.position, f.current, f.kg, f.deploy);
        XPLMDebugString(line);
    }
    count = 0;
    invalid = false;
}

bool field() {
    if (!active) active = XPLMFindDataRef("sr20g6/field/active");
    if (!amps) amps = XPLMFindDataRef("sr20g6/field/cb_pitch_trim_amps");
    if (!matched) matched = XPLMFindDataRef("sr20g6/field/aircraft_match");
    return active && matched && amps && XPLMGetDataf(active) == 1.f && XPLMGetDataf(matched) == 1.f;
}

float observe(float, float, int, void* phase) {
    if (phase == &before) {
        preCycle = XPLMGetCycleNumber();
        ++preCalls;
        return -1.f;
    }
    const int pre = preCalls == 1 ? preCycle : -1;
    preCalls = 0;
    if (!XPLMGetDatai(lock) || XPLMGetDatai(paused) || XPLMGetDatai(replay)) {
        finish();
        return -1.f;
    }
    if (count == capacity || !field()) {
        if (count) invalid = true;
        return -1.f;
    }
    frames[count++] = {pre, XPLMGetCycleNumber(), XPLMGetDataf(flight), XPLMGetDataf(trim),
                       XPLMGetDataf(amps), XPLMGetDataf(mass), XPLMGetDataf(flaps)};
    return -1.f;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 trim test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.trim");
    std::snprintf(description, 256, "%s", "Read-only trim movement for a test aircraft");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (after) return 1;
    flight = XPLMFindDataRef("sim/time/total_flight_time_sec");
    paused = XPLMFindDataRef("sim/time/paused");
    replay = XPLMFindDataRef("sim/time/is_in_replay");
    lock = XPLMFindDataRef("sim/operation/override/override_joystick");
    trim = XPLMFindDataRef("sim/cockpit2/controls/elevator_trim");
    mass = XPLMFindDataRef("sim/flightmodel/weight/m_total");
    flaps = XPLMFindDataRef("sim/cockpit2/controls/flap_system_deploy_ratio");
    if (!flight || !paused || !replay || !lock || !trim || !mass || !flaps) return 0;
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
        XPLMDestroyFlightLoop(before);
        before = nullptr;
        return 0;
    }
    XPLMScheduleFlightLoop(before, -1, 1);
    XPLMScheduleFlightLoop(after, -1, 1);
    return 1;
}

PLUGIN_API void XPluginDisable() {
    if (before) XPLMDestroyFlightLoop(before);
    if (after) XPLMDestroyFlightLoop(after);
    before = after = nullptr;
    preCalls = 0;
    finish();
    active = amps = matched = nullptr;
}

PLUGIN_API void XPluginStop() { XPluginDisable(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int message, void*) {
    if (message == XPLM_MSG_AIRPORT_LOADED) finish();
}
