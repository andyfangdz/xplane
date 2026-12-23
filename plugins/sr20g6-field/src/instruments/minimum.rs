//! AP speed annunciation independent of the pressure switch. Observe the
//! pilot instrumentation that feeds the coupled X1000. Do not infer that a
//! speed warning guarantees any pitch correction.
use crate::{electrics, runtime::Runtime};
use sr20g6_core::{afcs::minimum::SpeedCue, elec::Breaker};

#[derive(Clone, Debug, Default)]
pub(crate) struct Alert {
    pub cue: SpeedCue,
    pub calls: u32,
    pub submitted: u32,
}

pub(super) fn coupled(rt: &Runtime) -> bool {
    pilot_coupled(rt)
        && rt.eis.sensors.air[0]
        && rt.instruments.gauges[0].bound()
        && rt.refs.flap.bound()
}

/// Power and servo ownership only. The pilot AP can remain engaged in
/// PIT after losing the air data required by the minimum speed cue.
pub(super) fn pilot_coupled(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let w = &rt.instruments.disconnect;
    rt.flight.active != 0.0
        && rt.eis.in_air
        && !super::comparison::miscompare(rt)
        && rt.study.servos.bound()
        && rt.study.servos.integer(sim) == 1
        && rt.study.director.bound()
        && rt.study.director.integer(sim) == 2
        && w.side.bound()
        && w.side.integer(sim) == 0
        && w.interlock.powered(sim)
        && electrics::fed(rt, Breaker::Keypads)
        && electrics::fed(rt, Breaker::ApServos)
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    if rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.replay.integer(sim) != 0
        || rt.eis.registered == 0.0
        || rt.eis.selected == 0.0
        || !rt.cas.display.iter().any(|on| *on)
    {
        rt.instruments.minimum.cue = SpeedCue::default();
        return;
    }
    if rt.refs.paused.integer(sim) != 0 {
        return;
    }
    if !coupled(rt) {
        rt.instruments.minimum.cue = SpeedCue::default();
        return;
    }
    let kias = f64::from(rt.instruments.gauges[0].scalar(sim));
    let flaps = f64::from(rt.refs.flap.scalar(sim));
    if rt.instruments.minimum.cue.advance(kias, flaps, dt) && electrics::fed(rt, Breaker::Audio) {
        let a = &mut rt.instruments.minimum;
        a.calls += 1;
        if sim.say("Airspeed") {
            a.submitted += 1;
        }
    }
}

#[cfg(test)]
pub(super) mod tests {
    use super::*;
    use crate::{runtime::testing::runtime, sim::fake::FakeSim};
    use std::rc::Rc;

    pub(in crate::instruments) fn tracking() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = runtime();
        rt.flight.enabled = 1.0;
        rt.flight.active = 1.0;
        rt.flight.matched = 1.0;
        rt.eis.in_air = true;
        rt.eis.registered = 1.0;
        rt.eis.selected = 1.0;
        rt.cas.display = [true, false];
        rt.electrics.ready = 1.0;
        for cb in [Breaker::Audio, Breaker::Keypads, Breaker::ApServos] {
            rt.electrics.model.fed[cb.index()] = true;
        }
        rt.eis.sensors.air[0] = true;
        rt.study.servos.bind(&*sim);
        rt.study.director.bind(&*sim);
        rt.instruments.gauges[0].bind(&*sim);
        rt.instruments.disconnect.bind(&*sim);
        sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
        sim.set_int(rt.study.director.name, 0, 2);
        sim.set_int(rt.study.servos.name, 0, 1);
        sim.set_float(rt.instruments.gauges[0].name, 0, 92.0);
        step(&mut rt, 0.05);
        assert!(rt.instruments.minimum.cue.limits.is_some());
        (rt, sim)
    }

    #[test]
    fn one_call_with_audio_and_no_stale_call_after_power_returns() {
        for audio in [true, false] {
            let (mut rt, sim) = tracking();
            rt.electrics.model.fed[Breaker::Audio.index()] = audio;
            sim.set_float(rt.instruments.gauges[0].name, 0, 85.);
            step(&mut rt, 0.05);
            assert!(!rt.instruments.minimum.cue.visible);
            rt.electrics.model.fed[Breaker::Audio.index()] = true;
            sim.set_float(rt.instruments.gauges[0].name, 0, 79.);
            for _ in 0..100 {
                step(&mut rt, 0.05);
            }
            assert!(rt.instruments.minimum.cue.visible);
            assert_eq!(rt.instruments.minimum.calls, u32::from(audio));
            assert_eq!(rt.instruments.minimum.submitted, u32::from(audio));
            assert_eq!(sim.spoken.borrow().len(), usize::from(audio));
            if audio {
                assert_eq!(sim.spoken.borrow()[0], "Airspeed");
            }
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn pause_freezes_and_air_data_or_servo_loss_drops_the_indication() {
        for case in 0..10 {
            let (mut rt, sim) = tracking();
            sim.set_float(rt.instruments.gauges[0].name, 0, 74.);
            step(&mut rt, 0.05);
            sim.set_int(rt.refs.paused.name, 0, 1);
            sim.set_float(rt.instruments.gauges[0].name, 0, 105.);
            step(&mut rt, 0.05);
            assert!(rt.instruments.minimum.cue.visible);
            sim.set_float(rt.instruments.gauges[0].name, 0, 74.);
            sim.set_int(rt.refs.paused.name, 0, 0);
            match case {
                0 => rt.eis.sensors.air[0] = false,
                1 => sim.set_int(rt.study.servos.name, 0, 0),
                2 => sim.set_int(rt.study.director.name, 0, 1),
                3 => sim.set_int(rt.refs.replay.name, 0, 1),
                4 => sim.set_int(rt.instruments.disconnect.side.name, 0, 1),
                5 => rt.cas.display = [false; 2],
                6 => rt.eis.in_air = false,
                7 => rt.electrics.model.fed[Breaker::ApServos.index()] = false,
                8 => rt.flight.enabled = 0.0,
                _ => rt.eis.selected = 0.0,
            }
            step(&mut rt, 0.05);
            assert!(!rt.instruments.minimum.cue.visible);
            assert!(rt.instruments.minimum.cue.limits.is_none());
            assert_eq!(rt.instruments.minimum.calls, 1);
        }
    }
}
