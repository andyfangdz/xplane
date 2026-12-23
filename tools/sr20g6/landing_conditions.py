"""Simulator-only landing sensitivity cases, separate from POH distance trials."""
import math

import trial as t
from airframe import EMPTY_FS, EMPTY_LB
from flight_test.geometry import KCDW_RUNWAY_22, RunwayGeometry, limit


# Global Airports runway endpoints, with the existing Caldwell displaced threshold.
# Elevation seeds the glide path. Survey the loaded surface separately.
RUNWAYS = {
    "KCDW": KCDW_RUNWAY_22,
    "KHPN": RunwayGeometry("KHPN", "16", 41.0755649, -73.7133117, 41.0600135, -73.7014039, 437.),
    "KEWR": RunwayGeometry("KEWR", "11", 40.7028153, -74.1807359, 40.7012029, -74.1564931, 6.4),
}
# These are three *relative* loading points per weight. Keep a front occupant even
# on the light aft case, and move payload with equal fuel within each weight group.
PAYLOAD = {
    3150: {"fwd": [400, 230, 0], "mid": [335, 295, 0], "aft": [230, 400, 0]},
    2600: {"fwd": [270, 0, 0], "mid": [170, 100, 0], "aft": [150, 0, 120]},
}
REFS = dict(wind_from=t.WX+"wind_now_direction_degt", wind_x=t.WX+"wind_now_x_msc",
            wind_z=t.WX+"wind_now_z_msc", tas_mps=t.POS+"true_airspeed",
            side_n="sim/flightmodel/forces/fside_gear", sim_rate="sim/time/sim_speed",
            ground_rate="sim/time/ground_speed")


def loading(weight, cg):
    seats = PAYLOAD[weight][cg]
    fuel = weight - EMPTY_LB - sum(seats)
    moment = EMPTY_LB*EMPTY_FS + sum(w*a for w, a in zip(seats, (143.5, 180., 208.), strict=True))
    return dict(stations=seats, fuel=[fuel/2, fuel/2], fs_in=(moment + 154.9*fuel)/weight)


def add_arguments(parser):
    parser.add_argument("--envelope", action="store_true",
                        help="Record full-flap handling only, ineligible for POH distance results")
    parser.add_argument("--field", choices=sorted(RUNWAYS), default="KCDW")
    parser.add_argument("--weight", type=int, choices=sorted(PAYLOAD), default=3150)
    parser.add_argument("--cg", choices=("fwd", "mid", "aft"), default="fwd")
    parser.add_argument("--crosswind-kt", type=float, default=0.,
                        help="Requested steady wind from the right (+) or left (-), knots")


def configure(parser, args):
    if not args.envelope:
        if (args.field, args.weight, args.cg, args.crosswind_kt) != ("KCDW", 3150, "fwd", 0.):
            parser.error("Use --envelope for a different runway, load or crosswind")
        return
    if (args.version < 135 or args.pilot != "later" or not args.maximum or args.flaps != 100
            or args.brake_profile != "gradual" or args.offset or args.set or args.qnh is not None
            or args.rolling_co is not None or args.fine_stop is not None):
        parser.error("Envelope requires 1.35+, --pilot later --maximum --brake-profile gradual, "
                     "100% flaps and no diagnostic settings or pressure offsets")
    if not (args.crosswind_kt == 0 or 4 <= abs(args.crosswind_kt) <= 20):
        parser.error("Choose calm or 4 to 20 knots from either side")
    if args.runway_ft == 173.7 and args.field != "KCDW":
        args.runway_ft = RUNWAYS[args.field].elevation_ft


def wind_layers(rw, crosswind):
    direction = (rw.heading_true_deg + math.copysign(90, crosswind)) % 360 if crosswind else 0.
    return [dict(altitude_in_feet_msl=h, speed_in_knots=abs(crosswind),
                 direction_in_degrees_true=direction, turbulence_ratio=0) for h in (0, 18000)]


def crab_deg(wind_kt, tas_mps):
    return math.degrees(math.asin(limit(wind_kt*t.MPS/max(20., tas_mps), -.4, .4)))


def measure(rw, s):
    """Resolve a wind *from* the right as positive. Check both simulator sources."""
    angle = math.radians(s["wind_from"]-rw.heading_true_deg)
    s["crosswind_kt"] = s["wind_mps"]*math.sin(angle)/t.MPS
    s["headwind_kt"] = s["wind_mps"]*math.cos(angle)/t.MPS
    # Local x is east, z is south. Small grid convergence is allowed for.
    s["vector_crosswind_kt"] = -(rw.unit_north*s["wind_x"] + rw.unit_east*s["wind_z"])/t.MPS
    s["drift_fps"] = (rw.unit_north*s["local_vx"] + rw.unit_east*s["local_vz"])/.3048


class Crosswind:
    """Crab on final, transition to a brief wing-low correction in the flare."""
    def __init__(self):
        self.rudder = 0.

    def approach(self, s, dt, height, heading):
        crab = crab_deg(s["crosswind_kt"], s["tas_mps"])
        slip = limit((35.-height)/29., 0., 1.)
        crab_bank = 1.65*(heading+crab)
        slip_bank = .38*crab - .20*s["cross"] - .95*s["drift_fps"]
        bank = limit((1-slip)*crab_bank + slip*slip_bank, -12., 12.)
        coordinated = -.026*s["beta"] - .012*s["R"] + .009*(heading+crab)
        self.rudder = limit(self.rudder + .021*slip*s["heading_error"]*dt, -.28, .28)
        aligned = self.rudder - .023*crab + .048*s["heading_error"] - .022*s["R"]
        s.update(crab_deg=crab, align=slip, target_bank=bank)
        return bank, limit((1-slip)*coordinated + slip*aligned, -.65, .65)

    @staticmethod
    def rollout(s):
        # Keep aileron into wind as the nose lowers and dynamic pressure decreases.
        return limit(.022*s["crosswind_kt"]*limit(38/max(s["groundspeed"], 1.), 1., 3.), -.60, .60)


def review(log, gate, first, faults):
    """Keep actual signed wind, ground profile and arrival conditions in the result."""
    trace, td = log["trace"], log["trace"][first]
    final = [s for s in trace[:gate+1] if trace[gate]["time"] - s["time"] <= 8]
    flare = trace[gate:first+1]
    roll = trace[first:]
    command = log["crosswind_kt"]
    if any(s["sim_rate"] != 1 or s["ground_rate"] != 1 for s in trace):
        faults.append("Time or distance acceleration")
    if command:
        # Allow attenuation from the simulator's boundary layer. Do not label
        # this as achieving the requested wind at touchdown. Measure it.
        if (any(not .55 <= s["crosswind_kt"]/command <= 1.25 for s in final)
                or any(not .25 <= s["crosswind_kt"]/command <= 1.25 for s in flare)
                or any(abs(s["crosswind_kt"]-s["vector_crosswind_kt"]) > .6
                       or abs(s["headwind_kt"]) > max(1., .2*abs(command)) for s in final+flare)):
            faults.append("Crosswind not established")
    elif any(s["wind_mps"] > .3 for s in trace):
        faults.append("Expected calm")
    if abs(td["heading_error"]) > 4. or abs(td["drift_fps"]) > 4. or abs(td["bank"]) > 8.:
        faults.append("Touchdown heading, drift or bank")
    if max(max(s["skid"][1:]) for s in roll) > .18:
        faults.append("Main tire skid")
    # This is only a trend along the aircraft path. Pitch and strut travel
    # affect it even on flat ground. Use runway_survey for pavement grade.
    trend = [(s["along"], (s["elevation_m"]-s["y_agl"])/.3048)
                for s in roll if all(s["gear"]) and s["time"] > td["time"]+1]
    if len(trend) < 10 or trend[-1][0] - trend[0][0] < 150:
        faults.append("Short surface profile")
    z = [v for _, v in trend] or [0.]
    return dict(requested_crosswind_kt=command, crossing_kt=log["gate"]["crosswind_kt"],
                touchdown_kt=td["crosswind_kt"], headwind_kt=td["headwind_kt"],
                final_wind_kt=sum(s["crosswind_kt"] for s in final)/len(final),
                threshold_cross_ft=log["threshold"]["cross"], touchdown_cross_ft=td["cross"],
                worst_cross_ft=max(abs(s["cross"]) for s in flare+roll),
                heading_error_deg=td["heading_error"], bank_deg=td["bank"],
                drift_fps=td["drift_fps"], beta_deg=td["beta"], pitch_deg=td["pitch"],
                side_force_n=max(abs(s["side_n"]) for s in roll), sampled_sink_fpm=-trace[first-1]["fpm"],
                max_skid=max(max(s["skid"][1:]) for s in roll), surface_range_ft=max(z)-min(z),
                kg=td["kg"], fs_in=EMPTY_FS+td["cg"]/.0254)
