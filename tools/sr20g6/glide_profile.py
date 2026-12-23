"""Separate engine-off and flight-idle descents over the offshore test area.

Measure the entire path from 8,000 to 2,000 ft. The short-window, two-weight
acceptance series stays in glide.py and glide_polar.py.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import sys
import time

import glide as g


START_FT = 9500
LEVELS = tuple(range(8000, 1999, -1000))
END_FT = 1900
FIELDS = ("time", "elevation_m", "latitude", "longitude", "tas_mps", "local_vx", "local_vy",
          "local_vz", "vertical_mps", "kias", "rpm", "blade_deg", "drag_ratio", "thrust_n")
FT = .3048


def crossing(a, b, level):
    """Interpolate a geometric crossing, without inventing control or power samples."""
    height = level * FT
    if not a["elevation_m"] >= height > b["elevation_m"]:
        raise ValueError("Height not bracketed")
    t = (a["elevation_m"] - height) / (a["elevation_m"] - b["elevation_m"])
    return {k: a[k] + t * (b[k]-a[k]) for k in FIELDS}


def distance(rows):
    def speed(r):
        v2 = sum(r[k]**2 for k in ("local_vx", "local_vy", "local_vz")) - r["vertical_mps"]**2
        if v2 <= 0:
            raise ValueError("Invalid local velocity")
        return math.sqrt(v2)

    a, b = rows[0], rows[-1]
    length = sum(.5*(speed(x)+speed(y))*(y["time"]-x["time"]) for x,y in zip(rows,rows[1:]))
    lat = math.radians(.5*(a["latitude"]+b["latitude"]))
    chord = 6371000 * math.radians(math.hypot(
        b["latitude"]-a["latitude"], math.cos(lat)*(b["longitude"]-a["longitude"])))
    if length <= 0 or abs(chord/length-1) > .02:
        raise ValueError("Integrated distance disagrees with position")
    return length


def segment(rows, top, bottom):
    a, b = rows[0], rows[-1]
    loss = a["elevation_m"]-b["elevation_m"]
    duration = b["time"]-a["time"]
    length = distance(rows)
    speed_height = (a["tas_mps"]**2 - b["tas_mps"]**2) / (2*9.80665)
    if duration <= 0 or not math.isclose(loss, (top-bottom)*FT) or loss+speed_height <= 0:
        raise ValueError("Invalid energy or time")
    # Weight by time because the API samples are not evenly spaced.
    means = {k:sum(.5*(x[k]+y[k])*(y["time"]-x["time"]) for x,y in zip(rows,rows[1:])) / duration
             for k in ("kias", "rpm", "blade_deg", "drag_ratio", "thrust_n")}
    return dict(top_ft=top, bottom_ft=bottom, seconds=duration, horizontal_m=length,
                geometric=length/loss, energy=length/(loss+speed_height), mean=means,
                sink_fpm=(top-bottom)*60/duration, speed_height_m=speed_height,
                low_rpm=min(s["rpm"] for s in rows), high_rpm=max(s["rpm"] for s in rows))


def measure(trace, target, version, windmill, *, coordinate=False):
    """Require a continuous descent at the requested speed through every interval."""
    if not isinstance(coordinate,bool):
        raise ValueError("Invalid rudder mode")
    edges, pieces, current, complete = list(LEVELS), [], [], []
    if any(x["time"] >= y["time"] for x,y in zip(trace,trace[1:])):
        raise ValueError("Observation clock reversed")
    for a,b in zip(trace,trace[1:]):
        if not edges:
            break
        if not current and b["elevation_m"] >= LEVELS[0]*FT:
            continue
        if not 0 < b["time"]-a["time"] <= .35 or b["elevation_m"] >= a["elevation_m"]:
            raise ValueError("Gap or non-descending flight")
        for s in (a,b):
            if not abs(s.get("yaw_in",math.nan)) <= (.401 if coordinate else .002):
                raise ValueError("Unexpected rudder input")
            if (not all(math.isfinite(v) for v in s.values())
                    or not g.stable(s,target) or not g.configured(s,version,windmill,target)
                    or s["warning"] or s["servos"] or s["path_override"] or s["paused"] or s["lock"] != 1
                    or s["starter"] or s["fuel_flow_override"] or s["mixture_override"]
                    or abs(s["pitch"]) > 15 or abs(s["fpm"]) > 3000
                    or abs(s["pa_ft"]-s["elevation_m"]/FT) > 30
                    or any(v for k,v in s.items() if k.startswith("foreign_"))
                    or (not windmill and (s["fuel_kg_s"] <= 0 or min(s["mixture"],s["mixture_engine"]) <= 0))):
                raise ValueError(f"Unstable or invalid flight at {s['pa_ft']:.1f} ft")
        if b["elevation_m"] < edges[0]*FT:
            level = edges.pop(0)
            at = crossing(a,b,level)
            if current:
                pieces.append(segment([*current,at],level+1000,level))
            current = [at]
            complete.append(at)
        if edges:
            current.append(b)
            complete.append(b)
    if edges or len(pieces) != len(LEVELS)-1:
        raise ValueError("Incomplete profile")
    total = segment(complete,LEVELS[0],LEVELS[-1])
    if not math.isclose(sum(p["horizontal_m"] for p in pieces),total["horizontal_m"]):
        raise ValueError("Inconsistent distances")
    return dict(bands=pieces,total=total)


def pedal(beta, dt, integral):
    """Center sideslip with rudder alone. Neither heading nor distance enters the loop."""
    integral = g.limit(integral - .008*beta*dt,-.2,.2)
    return integral,g.limit(integral-.035*beta,-.4,.4)


def fly(api, log):
    pilot = g.Pilot()
    integral = 0.
    previous = report = 0.
    deadline = time.monotonic()+640
    while time.monotonic() < deadline:
        time.sleep(.035)
        s = g.sample(api, log, profile=True)
        now = s["time"]
        if now > 560:
            break
        if now < .6 or now <= previous:
            continue
        dt = min(.18, now-previous)
        previous = now
        if now >= report:
            print(*(f"{k}={s[k]:.3f}" for k in ("time","pa_ft","kias","fpm","rpm","blade_deg","drag_ratio")),
                  flush=True)
            report = now + 5
        ready = g.power_ready(api,log,s)
        if s["pa_ft"] < LEVELS[0]+100 and not ready:
            raise RuntimeError("Power mode not established")
        if s["pa_ft"] <= END_FT:
            return
        commands = pilot.step(s,dt)
        if log["coordinate"]:
            integral,commands["yaw"] = pedal(s["beta"],dt,integral)
        for axis,command in commands.items():
            api.set_dataref(g.c.YOKE[axis],command)
    raise TimeoutError("Incomplete continuous glide")


def score(j):
    weight = j["weight_lb"]
    windmill = j["windmill"]
    speed = g.BEST_KIAS[weight]
    target = dict(weight=weight,kias=speed,flaps=0.,window=10.)
    if (j["status"] != "profile_pending_log_review" or not isinstance(windmill,bool)
            or j["target_kias"] != speed or j["acf"] != j["request"]["data"]["aircraft"]["path"]
            or j.get("friction") is not None or not j["before"] or j["restore_errors"]
            or not j["after"][g.t.PAUSED]
            or any(not abs(j["after"][r]-v) <= .01 for r,v in j["before"].items())):
        raise ValueError("Invalid profile identity, controls or restoration")
    for key,weights in g.LOADINGS[weight][0].items():
        actual = j[key+"_kg"]
        if len(actual) < len(weights) or any(
                not abs(v - (weights[i]*g.t.KG if i < len(weights) else 0.)) <= .12 for i,v in enumerate(actual)):
            raise ValueError("Wrong load")
    trace = j["trace"]
    if windmill:
        if (not 0 < j["cutoff_s"] < j["windmill_s"]
                or not any(s["running"] and s["fuel_kg_s"] > 0 and s["time"] <= j["cutoff_s"] for s in trace)
                or not any(s["time"] >= j["windmill_s"] and s["pa_ft"] >= LEVELS[0] for s in trace)):
            raise ValueError("Unverified cutoff")
    elif "windmill_s" in j or "cutoff_s" in j:
        raise ValueError("Unexpected cutoff")
    return measure(trace,target,j["version"],windmill,coordinate=j.get("coordinate",False))


def compare(cards):
    """Compare all four flights at matching altitudes without pooling different builds."""
    flights, seen, identity = {}, set(), None
    for name, j in cards:
        this = (j["acf"], j["version"], j["script_sha256"], j["pilot_sha256"],j.get("coordinate",False))
        identity = identity or this
        key = j["weight_lb"],j["windmill"]
        if identity != this:
            raise ValueError("Mixed aircraft or pilots")
        digest = hashlib.sha256(json.dumps(j["trace"],sort_keys=True,allow_nan=False).encode()).digest()
        if key in flights or name in seen or digest in seen:
            raise ValueError("Duplicate profile")
        seen.update((name,digest))
        m = score(j)
        if j["measurement"] != m:
            raise ValueError("Recorded and replayed profile differ")
        flights[key] = (name,m)
    if set(flights) != {(w,off) for w in g.BEST_KIAS for off in (True,False)}:
        raise ValueError("Need one flight at idle and one windmilling for each weight")
    rows = []
    for w,kias in g.BEST_KIAS.items():
        idle_name,idle = flights[w,False]
        off_name,off = flights[w,True]
        for left,right in zip([idle["total"],*idle["bands"]],[off["total"],*off["bands"]],strict=True):
            margin = left["geometric"]-right["geometric"]
            rows.append(dict(weight=w,target_kias=kias,top_ft=left["top_ft"],bottom_ft=left["bottom_ft"],
                             idle_file=idle_name,windmill_file=off_name,idle=left,windmill=right,
                             idle_margin=margin,energy_margin=left["energy"]-right["energy"]))
    return dict(identity=identity,comparisons=rows,minimum_idle_margin=min(r["idle_margin"] for r in rows))


def main():
    if sys.argv[1:2] == ["review"]:
        report = compare((str(p),json.loads(p.read_bytes())) for p in map(Path,sys.argv[2:]))
        print(json.dumps(report,indent=2,allow_nan=False))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--version",type=int,default=g.VERSION)
    parser.add_argument("--acf",default=g.t.PATH)
    parser.add_argument("--weight",type=int,choices=sorted(g.BEST_KIAS),required=True)
    parser.add_argument("--windmill",action="store_true")
    parser.add_argument("--coordinate",action="store_true",help="Separate comparison using sideslip feedback")
    args = parser.parse_args()
    kias = g.BEST_KIAS[args.weight]
    g.TARGET.update(kias=kias, weight=args.weight, flaps=0., window=10.)
    args.baseline, args.climbing, args.alt, args.offset, args.lead = False, False, START_FT, 790., 0.
    ktas = kias / (1-6.87535e-6*START_FT)**2.128
    request = g.t.request(args,{"ktas":ktas})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(status="incomplete",version=args.version,windmill=args.windmill,coordinate=args.coordinate,request=request,
               sample_refs=g.REFS,trace=[],target_kias=kias,weight_lb=args.weight,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(g.__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.out/"glide_profile.json").open("x",encoding="utf8") as stream:
        try:
            with g.t.XPlaneApi(args.port,timeout=15,workers=12) as api:
                g.run(api,args,log,profile_flight=fly)
            log["measurement"] = score(log)
        except Exception as exc:
            log.update(status="rejected",error=repr(exc))
            raise
        finally:
            json.dump(log,stream,indent=1)
            print(log["status"],log.get("measurement"),args.out)


if __name__ == "__main__":
    main()
