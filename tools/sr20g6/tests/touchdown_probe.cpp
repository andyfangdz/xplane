// Optional read-only observer for instrumented test copies only.
// Measure each post-flight-model frame. No I/O during the impact itself.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace {
XPLMFlightLoopID loop;
XPLMDataRef clockRef, paused, replay, wheels, normal, reaction, vy, speed;

struct Impact {
    float start, arrival, peak, atPeak, force, maxGap;
    int frames;
};
Impact impact;

// Buffer the first second in the test plugin. Write only after the peak
// measurement has ended. Reject overflow instead of losing any frames.
struct Frame {
    float elapsed, g, gearN, vy;
    int mains;
};
constexpr int capacity = 1024;
Frame frames[capacity];

void dumpFrames(int count) {
    char line[768];
    int used = 0;
    for (int i = 0; i < count; ++i) {
        const Frame& f = frames[i];
        if (!used) used = std::snprintf(line, sizeof line, "[SR20 touchdown] %d", i);
        int n = std::snprintf(line + used, sizeof line - used, " %.6f,%.5f,%.2f,%.5f,%d",
                              f.elapsed, f.g, f.gearN, f.vy, f.mains);
        if (n < 0 || used + n + 2 > int(sizeof line)) return;
        used += n;
        if ((i+1) % 10 == 0 || i+1 == count) {
            line[used++] = '\n';
            line[used] = 0;
            XPLMDebugString(line);
            used = 0;
        }
    }
}

float previous, previousVy, airborne;

void reset() {
    impact = {};
    previous = -1;
    previousVy = airborne = 0;
}

float sample(float, float, int, void*) {
    const float t = XPLMGetDataf(clockRef);
    const float v = XPLMGetDataf(vy);
    const float g = XPLMGetDataf(normal);
    const float n = XPLMGetDataf(reaction);
    const float gs = XPLMGetDataf(speed);
    int gear[3]{};
    if (XPLMGetDatai(paused) || XPLMGetDatai(replay) ||
        XPLMGetDatavi(wheels, gear, 0, 3) != 3 ||
        !std::isfinite(t) || !std::isfinite(v) || !std::isfinite(g) ||
        !std::isfinite(n) || !std::isfinite(gs) || gs < 15) {
        reset();
        return -1;
    }
    const float dt = t - previous;
    if (previous < 0 || dt < 0 || dt > .1f) {
        reset();
    } else if (dt > 0) {
        if (!impact.frames) {
            if (gear[1] || gear[2]) {
                if (airborne >= 1) {
                    impact.start = t;
                    impact.arrival = previousVy;
                    impact.frames = 1;
                    impact.peak = g;
                }
                airborne = 0;
            } else {
                airborne += dt;
            }
        } else {
            ++impact.frames;
        }
        if (impact.frames) {
            if (impact.frames <= capacity) {
                frames[impact.frames-1] = {t - impact.start, g, n, v,
                                           (gear[1] ? 1 : 0) | (gear[2] ? 2 : 0)};
            }
            impact.maxGap = std::max(impact.maxGap, dt);
            impact.force = std::max(impact.force, n);
            if (g > impact.peak) {
                impact.peak = g;
                impact.atPeak = t - impact.start;
            }
            if (t - impact.start >= 1) {
                char line[256];
                std::snprintf(line, sizeof line,
                    "[SR20 impact] t=%.6f vy=%.5f peak_g=%.5f offset=%.6f peak_gear_N=%.2f frames=%d max_gap=%.6f detail=1\n",
                    impact.start, impact.arrival, impact.peak, impact.atPeak, impact.force,
                    impact.frames, impact.maxGap);
                XPLMDebugString(line);
                if (impact.frames <= capacity) dumpFrames(impact.frames);
                impact = {};
            }
        }
    }
    previous = t;
    previousVy = v;
    return -1;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 touchdown test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.touchdown");
    std::snprintf(description, 256, "%s", "Logs the first second of main-wheel impact on test aircraft");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (loop) return 1;
    clockRef = XPLMFindDataRef("sim/time/total_flight_time_sec");
    paused = XPLMFindDataRef("sim/time/paused");
    replay = XPLMFindDataRef("sim/time/is_in_replay");
    wheels = XPLMFindDataRef("sim/flightmodel2/gear/on_ground");
    normal = XPLMFindDataRef("sim/flightmodel/forces/g_nrml");
    reaction = XPLMFindDataRef("sim/flightmodel/forces/fnrml_gear");
    vy = XPLMFindDataRef("sim/flightmodel/position/local_vy");
    speed = XPLMFindDataRef("sim/flightmodel/position/groundspeed");
    if (!clockRef || !paused || !replay || !wheels || !normal || !reaction || !vy || !speed)
        return 0;
    reset();
    XPLMCreateFlightLoop_t cfg{};
    cfg.structSize = sizeof cfg;
    cfg.phase = xplm_FlightLoop_Phase_AfterFlightModel;
    cfg.callbackFunc = sample;
    loop = XPLMCreateFlightLoop(&cfg);
    if (!loop) return 0;
    XPLMScheduleFlightLoop(loop, -1, 1);
    return 1;
}

PLUGIN_API void XPluginDisable() {
    if (loop) XPLMDestroyFlightLoop(loop);
    loop = nullptr;
    reset();
}

PLUGIN_API void XPluginStop() { XPluginDisable(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int message, void*) {
    if (message == XPLM_MSG_AIRPORT_LOADED) reset();
}
