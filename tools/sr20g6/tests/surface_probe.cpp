// Optional sensor for a separate, paused test copy only. The touchdown
// observer and the installed aircraft have no dependency on this plugin.
// Generate runway_points.inc outside the repository with runway_survey.py.
#include "XPLMDataAccess.h"
#include "XPLMGraphics.h"
#include "XPLMPlugin.h"
#include "XPLMScenery.h"
#include "XPLMUtilities.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iterator>

namespace {
struct Point { double lat, lon, msl; };
#include "runway_points.inc"
constexpr int count = static_cast<int>(std::size(points));
float samples[count + 2]{};
XPLMCommandRef scan;
XPLMDataRef result, speed, pauseRef, latitude, longitude;
bool listening;

float elevation(XPLMProbeRef probe, const Point& p) {
    // Near a tile edge local Y doesn't coincide exactly with true vertical.
    // Re-project at the measured elevation to refine the hit location.
    double msl = p.msl, north = 0, east = 0;
    for (int pass = 0; pass < 2; ++pass) {
        double x, y, z;
        XPLMWorldToLocal(p.lat, p.lon, msl, &x, &y, &z);
        XPLMProbeInfo_t hit{};
        hit.structSize = sizeof hit;
        if (XPLMProbeTerrainXYZ(probe, static_cast<float>(x), static_cast<float>(y + 60),
                               static_cast<float>(z), &hit) != xplm_ProbeHitTerrain ||
            hit.is_wet || !(hit.normalY > .98f)) return -9999;
        XPLMLocalToWorld(hit.locationX, hit.locationY, hit.locationZ, &north, &east, &msl);
        if (!(std::abs(msl-p.msl) < 40)) return -9999;
    }
    if (!(std::abs(north-p.lat) < 0.000002 && std::abs(east-p.lon) < 0.000002)) return -9999;
    return static_cast<float>(msl);
}

int measure(XPLMCommandRef, XPLMCommandPhase phase, void*) {
    if (phase != xplm_CommandBegin || !XPLMGetDatai(pauseRef) ||
        !(std::abs(XPLMGetDataf(speed)) < .5f) ||
        !(std::abs(XPLMGetDatad(latitude)-points[0].lat) < .02) ||
        !(std::abs(XPLMGetDatad(longitude)-points[0].lon) < .02)) return 0;
    auto probe = XPLMCreateProbe(xplm_ProbeY);
    if (!probe) return 0;
    for (int i = 0; i < count; ++i) {
        int k = static_cast<int>(samples[0]) % 2 == 0 ? i : count-1-i;
        samples[k+2] = elevation(probe, points[k]);
    }
    XPLMDestroyProbe(probe);
    samples[1] = static_cast<float>(grid);
    samples[0] += 1;
    return 0;
}

int read(void*, float* out, int from, int size) {
    if (!out) return count + 2;
    if (from < 0 || from >= count + 2 || size <= 0) return 0;
    const int n = std::min(size, count+2-from);
    std::copy_n(&samples[from], n, out);
    return n;
}
}

PLUGIN_API int XPluginStart(char* name, char* sig, char* description) {
    std::snprintf(name, 256, "%s", "SR20 test runway survey");
    std::snprintf(sig, 256, "%s", "sr20g6.test.surface");
    std::snprintf(description, 256, "%s", "Samples loaded pavement elevations on a paused test aircraft");
    scan = XPLMCreateCommand("sr20g6/test/survey", "Sample loaded runway surfaces near Caldwell");
    return scan != nullptr;
}

PLUGIN_API int XPluginEnable() {
    if (listening) return 1;
    speed = XPLMFindDataRef("sim/flightmodel/position/groundspeed");
    pauseRef = XPLMFindDataRef("sim/time/paused");
    latitude = XPLMFindDataRef("sim/flightmodel/position/latitude");
    longitude = XPLMFindDataRef("sim/flightmodel/position/longitude");
    if (!scan || !speed || !pauseRef || !latitude || !longitude) return 0;
    samples[0] = 0;
    result = XPLMRegisterDataAccessor("sr20g6/test/survey_msl_m", xplmType_FloatArray, 0,
        nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, read, nullptr,
        nullptr, nullptr, nullptr, nullptr);
    if (!result) return 0;
    XPLMRegisterCommandHandler(scan, measure, 1, nullptr);
    listening = true;
    return 1;
}

PLUGIN_API void XPluginDisable() {
    if (listening) XPLMUnregisterCommandHandler(scan, measure, 1, nullptr);
    if (result) XPLMUnregisterDataAccessor(result);
    result = nullptr;
    listening = false;
}

PLUGIN_API void XPluginStop() { XPluginDisable(); }
PLUGIN_API void XPluginReceiveMessage(XPLMPluginID, int, void*) {}
