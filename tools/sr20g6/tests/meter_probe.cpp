// Optional read-only flight observer for a separate SR20 trial. Read
// Field's published pressure and fuel-map scale in the same callback.
// Write a summary and the crossing frames only when the pilot has stopped.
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
XPLMDataRef flight, paused, replay, lock, active, mp, rpm, scale, gph, demand, sfc;

struct Frame {
    int pre, cycle;
    float t, pressure, speed, ratio, flow, target, coeff;
};

constexpr int capacity = 120000;
Frame frames[capacity];
int count;
bool overflow;

void finish() {
    if (!count) return;
    int first = -1, bad = 0, late = 0, normal = 0, extra = 0, gaps = 0, start = -1, low = 0;
    float largest = 0.f;
    // The offline host numbers both phases alike. In X-Plane 12.4.5 the
    // before and after callbacks have consecutive numbers. Observe both
    // phases and require one complete pair per update throughout the flight.
    const int separation = frames[0].cycle - frames[0].pre;
    for (int i = 0; i < count; ++i) {
        const auto& f = frames[i];
        if (!(std::isfinite(f.t) && std::isfinite(f.pressure) && std::isfinite(f.speed)
                && std::isfinite(f.ratio) && std::isfinite(f.flow) && std::isfinite(f.target)
                && std::isfinite(f.coeff)) || f.pressure <= 0.f || f.ratio < 0.6f
                || f.ratio > 3.f || f.coeff <= 0.f || f.coeff >= 1.e-6f) ++bad;
        if (f.pre < 0 || separation < 0 || separation > 1 || f.cycle - f.pre != separation)
            ++gaps;
        if (i > 0) {
            const float gap = f.t - frames[i-1].t;
            largest = std::max(largest, gap);
            if (gap > .07f || gap <= 0.f || f.pre != frames[i-1].cycle + 1) ++gaps;
        }
        if (f.pressure >= 12.f) {
            ++normal;
            if (f.ratio > 2.f) ++late;
            if (start >= 0 && f.t - frames[start].t > 15.f && first < 0) first = i;
            start = -1;
        } else {
            ++low;
            if (start < 0) start = i;
            if (f.ratio > 2.f) ++extra;
        }
    }
    char line[320];
    if (first >= 0 || overflow || late > 0 || frames[count-1].t - frames[0].t > 30.f) {
        std::snprintf(line, sizeof line,
            "[SR20 meter] count=%d crossing=%d low=%d high=%d extra=%d late=%d bad=%d gap=%d max=%.7f overflow=%d sep=%d\n",
            count, first, low, normal, extra, late, bad, gaps, largest, overflow ? 1 : 0, separation);
        XPLMDebugString(line);
        if (first >= 0) {
            for (int i = 0; i < count; ++i) {
                const auto& f = frames[i];
                const float dt = f.t - frames[first].t;
                if (dt < -1.5f || dt > 8.f) continue;
                std::snprintf(line, sizeof line,
                    "[SR20 fuel frame] %d %d %d %.7f %.7f %.6f %.8f %.7f %.6f %.9e\n",
                    i, f.pre, f.cycle, f.t, f.pressure, f.speed, f.ratio, f.flow, f.target, f.coeff);
                XPLMDebugString(line);
            }
        }
    }
    count = 0;
    overflow = false;
}

bool field() {
    if (!active) active = XPLMFindDataRef("sr20g6/field/active");
    if (!mp) mp = XPLMFindDataRef("sr20g6/field/map_inhg");
    if (!rpm) rpm = XPLMFindDataRef("sr20g6/field/rpm");
    if (!scale) scale = XPLMFindDataRef("sr20g6/field/bsfc_ratio");
    if (!gph) gph = XPLMFindDataRef("sr20g6/field/gph");
    if (!demand) demand = XPLMFindDataRef("sr20g6/field/governor_rpm");
    return active && mp && rpm && scale && gph && demand;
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
    if (count == capacity) {
        overflow = true;
        return -1.f;
    }
    if (!field() || XPLMGetDataf(active) != 1.f) return -1.f;
    frames[count++] = {pre, XPLMGetCycleNumber(), XPLMGetDataf(flight), XPLMGetDataf(mp),
        XPLMGetDataf(rpm), XPLMGetDataf(scale), XPLMGetDataf(gph), XPLMGetDataf(demand),
        XPLMGetDataf(sfc)};
    return -1.f;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 fuel test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.meter");
    std::snprintf(description, 256, "%s", "Read-only metering samples for a test aircraft");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (after) return 1;
    flight = XPLMFindDataRef("sim/time/total_flight_time_sec");
    paused = XPLMFindDataRef("sim/time/paused");
    replay = XPLMFindDataRef("sim/time/is_in_replay");
    lock = XPLMFindDataRef("sim/operation/override/override_joystick");
    sfc = XPLMFindDataRef("sim/aircraft/overflow/SFC_best_pwr_lo_recip");
    if (!flight || !paused || !replay || !lock || !sfc) return 0;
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
    active = mp = rpm = scale = gph = demand = nullptr;
}

PLUGIN_API void XPluginStop() { XPluginDisable(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int message, void*) {
    if (message == XPLM_MSG_AIRPORT_LOADED) finish();
}
