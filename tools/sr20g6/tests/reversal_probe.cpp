// Optional read-only test plugin. Bracket input onset and the first
// opposite 30-degree bank on flight-loop frames. Write only after
// the full roll input has been released or the test has ended.
#include "XPLMDataAccess.h"
#include "XPLMPlugin.h"
#include "XPLMProcessing.h"
#include "XPLMUtilities.h"
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace {
XPLMFlightLoopID loop;
XPLMDataRef clockRef, paused, replay, bank, roll, lock;

struct Frame {
    float t, angle, input;
};

struct Reversal {
    Frame ready, full, approaching, crossed;
    int sign, frames;
    float worst;
    bool complete;
};
Reversal test;
Frame previous;
bool valid;

void finish() {
    if (test.complete) {
        char line[512];
        const auto& a = test.ready;
        const auto& b = test.full;
        const auto& c = test.approaching;
        const auto& d = test.crossed;
        std::snprintf(line, sizeof line,
            "[SR20 reversal] side=%d frames=%d max_gap=%.7f"
            " ready=%.7f,%.5f,%.5f full=%.7f,%.5f,%.5f"
            " approaching=%.7f,%.5f,%.5f crossed=%.7f,%.5f,%.5f\n",
            test.sign, test.frames, test.worst, a.t, a.angle, a.input,
            b.t, b.angle, b.input, c.t, c.angle, c.input, d.t, d.angle, d.input);
        XPLMDebugString(line);
    }
    test = {};
    valid = false;
}

float observe(float, float, int, void*) {
    if (XPLMGetDatai(paused) || XPLMGetDatai(replay) || XPLMGetDatai(lock) != 1) {
        finish();
        return -1;
    }
    const Frame f{XPLMGetDataf(clockRef), XPLMGetDataf(bank), XPLMGetDataf(roll)};
    if (!std::isfinite(f.t) || !std::isfinite(f.angle) || !std::isfinite(f.input) ||
        std::fabs(f.input) > 1.002f || std::fabs(f.angle) > 60.f) {
        finish();
        return -1;
    }
    const float dt = f.t - previous.t;
    if (valid && (dt <= 0.f || dt > .07f)) finish();
    const int side = f.input >= .998f ? 1 : f.input <= -.998f ? -1 : 0;
    if (test.sign && side != test.sign) finish();
    if (valid && !test.sign && side && std::fabs(previous.input) < .5f &&
        std::fabs(previous.angle + 30.f * side) <= 2.5f) {
        test.ready = previous;
        test.full = f;
        test.sign = side;
    }
    if (test.sign && !test.complete) {
        ++test.frames;
        test.worst = std::max(test.worst, dt);
        if (f.angle * test.sign >= 30.f) {
            test.approaching = previous;
            test.crossed = f;
            test.complete = true;
        }
    }
    previous = f;
    valid = true;
    return -1;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 roll test observer");
    std::snprintf(sig, 256, "%s", "sr20g6.test.reversal");
    std::snprintf(description, 256, "%s", "Read-only full roll reversal timing on a test aircraft");
    return 1;
}

PLUGIN_API int XPluginEnable() {
    if (loop) return 1;
    clockRef = XPLMFindDataRef("sim/time/total_flight_time_sec");
    paused = XPLMFindDataRef("sim/time/paused");
    replay = XPLMFindDataRef("sim/time/is_in_replay");
    lock = XPLMFindDataRef("sim/operation/override/override_joystick");
    bank = XPLMFindDataRef("sim/flightmodel/position/phi");
    roll = XPLMFindDataRef("sim/joystick/yoke_roll_ratio");
    if (!clockRef || !paused || !replay || !bank || !roll || !lock) return 0;
    XPLMCreateFlightLoop_t cfg{};
    cfg.structSize = sizeof cfg;
    cfg.phase = xplm_FlightLoop_Phase_AfterFlightModel;
    cfg.callbackFunc = observe;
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
