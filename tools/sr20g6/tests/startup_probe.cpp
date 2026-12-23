// Optional read-only observer for a disposable aircraft. Keep both sides
// of the physics update in memory until disable to avoid startup log I/O.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <cstdio>

namespace {
XPLMFlightLoopID pre, post;
XPLMDataRef running, flight, paused, ground, speed, throttle, pitch, lever, engine;
struct Sample {
    int cycle, phase, pause, contact, power, prop, firing;
    float elapsed, run, time, gs, input;
};
constexpr int capacity = 2400;
Sample frames[capacity];
int count;

void capture(int phase) {
    if (!pre || count >= capacity) return;
    Sample& s = frames[count++];
    s.phase = phase;
    s.cycle = XPLMGetCycleNumber();
    s.elapsed = XPLMGetElapsedTime();
    s.run = XPLMGetDataf(running);
    s.time = XPLMGetDataf(flight);
    s.pause = XPLMGetDatai(paused);
    s.contact = XPLMGetDatai(ground);
    s.gs = XPLMGetDataf(speed);
    s.power = XPLMGetDatai(throttle);
    s.prop = XPLMGetDatai(pitch);
    if (XPLMGetDatavf(lever, &s.input, 0, 1) != 1) s.input = -1.f;
    if (XPLMGetDatavi(engine, &s.firing, 0, 1) != 1) s.firing = -1;
}

float observe(float, float, int, void* phase) {
    capture(phase == &pre ? -1 : 1);
    return count >= capacity ? 0.f : -1.f;
}

void finish() {
    if (pre) XPLMDestroyFlightLoop(pre);
    if (post) XPLMDestroyFlightLoop(post);
    pre = post = nullptr;
    char line[256];
    for (int k = 0; k < count; ++k) {
        const Sample& s = frames[k];
        std::snprintf(line, sizeof line,
            "[SR20 startup] %d %d %.6f %.6f %.6f %d %d %.4f %d %d %.5f %d\n",
            s.cycle, s.phase, s.elapsed, s.run, s.time, s.pause, s.contact,
            s.gs, s.power, s.prop, s.input, s.firing);
        XPLMDebugString(line);
    }
    count = 0;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 startup test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.startup");
    std::snprintf(description, 256, "%s", "Read-only control ownership at aircraft load");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (pre) return 1;
    running = XPLMFindDataRef("sim/time/total_running_time_sec");
    flight = XPLMFindDataRef("sim/time/total_flight_time_sec");
    paused = XPLMFindDataRef("sim/time/paused");
    ground = XPLMFindDataRef("sim/flightmodel/failures/onground_any");
    speed = XPLMFindDataRef("sim/flightmodel/position/groundspeed");
    throttle = XPLMFindDataRef("sim/operation/override/override_throttles");
    pitch = XPLMFindDataRef("sim/operation/override/override_prop_pitch");
    lever = XPLMFindDataRef("sim/flightmodel/engine/ENGN_thro");
    engine = XPLMFindDataRef("sim/flightmodel/engine/ENGN_running");
    if (!running || !flight || !paused || !ground || !speed
        || !throttle || !pitch || !lever || !engine) return 0;
    XPLMCreateFlightLoop_t cfg{};
    cfg.structSize = sizeof cfg;
    cfg.phase = xplm_FlightLoop_Phase_BeforeFlightModel;
    cfg.callbackFunc = observe;
    cfg.refcon = &pre;
    pre = XPLMCreateFlightLoop(&cfg);
    cfg.phase = xplm_FlightLoop_Phase_AfterFlightModel;
    cfg.refcon = &post;
    post = XPLMCreateFlightLoop(&cfg);
    if (!pre || !post) {
        finish();
        return 0;
    }
    XPLMScheduleFlightLoop(pre, -1, 1);
    XPLMScheduleFlightLoop(post, -1, 1);
    return 1;
}

PLUGIN_API void XPluginDisable() { finish(); }
PLUGIN_API void XPluginStop() { finish(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID sender, int message, void* arg) {
    if (sender != XPLM_PLUGIN_XPLANE) return;
    if ((message == XPLM_MSG_PLANE_LOADED && !arg) || message == XPLM_MSG_AIRPORT_LOADED
        || message == XPLM_MSG_SCENERY_LOADED) capture(message);
}
