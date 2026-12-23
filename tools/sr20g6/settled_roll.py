"""Diagnostic full-flap bank reversal with a longer hold before roll input.

Use with reversal_timing.py and the read-only simulator frame probe.
The original maneuver and its score stay in separate flights.
"""
import argparse
import hashlib
import json
from pathlib import Path

import maneuvers as m


def settled(s, side, lever, tol=.04):
    """In addition to the historical turn gate, require a precise starting angle and rate."""
    return (m.steady_turn(s,m.ROLL_CONFIG["approach"],side,lever)
            and abs(side*s["bank"]-30.) <= tol and abs(m.attitude_rates(s)[0]) <= .15)


def entry(api, log, loop, pilot, side, lever):
    cfg = m.ROLL_CONFIG["approach"]
    # Retain the original stabilization and input laws. The only change
    # is the additional hold before commanding the reversal.
    m.fixed_roll_entry(api,log,loop,pilot,cfg,side,lever)
    start = log["entries"][-1]["time"]
    precise = steady = None
    while True:
        s,dt = loop.next("entry")
        bank_rate,pitch_rate = m.attitude_rates(s)
        m.send(api,pitch=pilot.climb_speed(s,cfg["kias"],dt,pitch_rate=pitch_rate),
               roll=pilot.bank(s,30.*side,dt,bank_rate=bank_rate),yaw=m.clamp(-.04*s["beta"],-.4,.4))
        if (s["time"]-start > 45 or abs(s["bank"]) > 50 or abs(s["fpm"]) > 2400
                or s["warning"] or s["stalled"] >= .03):
            raise RuntimeError("Lost extended roll entry")
        steady = (steady or s["time"]) if m.steady_turn(s,cfg,side,lever) else None
        precise = (precise or s["time"]) if settled(s,side,lever) else None
        if steady and precise and s["time"]-steady >= 3. and s["time"]-precise >= 1.:
            log.setdefault("additional_hold_s",[]).append(s["time"]-start)
            log["entries"][-1] = s
            return


def fly(api, log, args):
    loop = m.Loop(api,log,210)
    pilot = m.Pilot(0.)
    kias = m.ROLL_CONFIG[args.config]["kias"]
    log["entry_feedback"] = "attitude_rates"
    for side in (-1,1):
        entry(api,log,loop,pilot,side,args.roll_lever)
        start = None
        while True:
            s,dt = loop.next(f"roll{-side:+d}")
            if start is None:
                if not settled(s,side,args.roll_lever,.05):
                    raise RuntimeError("Starting bank out of tolerance")
                start = s["time"]
            if (s["warning"] or s["stalled"] >= .12 or abs(s["kias"]-kias) > 6
                    or abs(s["throttle"]-args.roll_lever) >= .002 or s["time"]-start > 10):
                raise RuntimeError("Reversal left test envelope")
            rudder = m.clamp(-.05*s["beta"],-1.,1.) if args.coordinate else 0.
            pitch = pilot.climb_speed(s,kias,dt,pitch_rate=m.attitude_rates(s)[1])
            m.send(api,roll=-side*1.,yaw=rudder,pitch=pitch)
            if -side*s["bank"] >= 30:
                break
        m.send(api,roll=0.,yaw=0.)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--acf",required=True)
    p.add_argument("--version",type=int,required=True)
    p.add_argument("--coordinate",action="store_true")
    p.add_argument("--roll-lever",type=float,choices=(.30,.63),required=True)
    a = p.parse_args()
    if a.version < 137:
        p.error("Requires the 1.37 or later coupling checks")
    a.mode,a.config,a.weight,a.cg,a.trim,a.sample_delay = "roll","approach",3150,"aft",.16,.005
    a.alt,a.offset,a.climbing,a.baseline,a.lead,a.set = 6000,790.,False,False,0.,None
    a.center_entry,a.settled_bank = False,True
    request = m.t.request(a,dict(ktas=m.ROLL_CONFIG[a.config]["kias"]*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    refs = dict(m.REFS) | {k:m.GO_REFS[k] for k in ("coupled","conflict","governor_rpm","shaft_w")}
    log = dict(mode=a.mode,version=a.version,args=vars(a) | {"out":str(a.out)},sample_refs=refs,
               request=request,status="incomplete",trace=[],
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/"maneuver.json").open("x",encoding="utf8") as stream:
        try:
            with m.t.XPlaneApi(a.port,timeout=15,workers=8) as api:
                m.run(api,a,log,exercise=fly)
        except Exception as exc:
            log.update(status="rejected",error=repr(exc))
            raise
        finally:
            json.dump(log,stream,indent=1)
            print(log["status"],log.get("additional_hold_s"),a.out)


if __name__ == "__main__":
    main()
