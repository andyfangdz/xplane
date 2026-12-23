//! Read-only ESP roll limit cues. Use the same attitude as the displayed
//! roll scale. Keep the AP's primary source separate from a pilot-selected
//! alternate. X-Plane supplies the actual protection response.
use crate::{electrics, runtime::Runtime};
use sr20g6_core::{
    afcs::{
        esp::{self, BankScale},
        preflight::Phase,
    },
    elec::Breaker,
};

/// A missing reference is not proof of an engagement-limit exceedance.
pub(super) fn outside(rt: &Runtime) -> bool {
    rt.eis.in_air
        && rt.refs.on_ground.bound()
        && rt.refs.on_ground.integer(&*rt.sim) == 0
        && rt
            .eis
            .sensors
            .attitude_deg(&*rt.sim, 0)
            .is_some_and(|(pitch, bank)| !esp::within_engagement(pitch, bank))
}

fn available(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let w = &rt.instruments.disconnect;
    let c = &rt.instruments.preflight;
    super::comparison::live(rt)
        && rt.eis.in_air
        && rt.refs.on_ground.bound()
        && rt.refs.on_ground.integer(sim) == 0
        && c.test.phase == Phase::Ready
        && !c.held
        && w.acknowledgements_bound
        && w.faults == 0
        && w.side.bound()
        && w.side.integer(sim) == 0
        && rt.study.director.bound()
        && matches!(rt.study.director.integer(sim), 0 | 1)
        && rt.study.servos.bound()
        && rt.study.servos.integer(sim) == 0
        && w.interlock.available(sim)
        && rt.instruments.protection.available(sim)
        && electrics::fed(rt, Breaker::Keypads)
        && electrics::fed(rt, Breaker::ApServos)
        && !super::comparison::miscompare(rt)
}

fn attitude(rt: &Runtime) -> Option<(f32, f32)> {
    if !available(rt) {
        return None;
    }
    let sim = &*rt.sim;
    let height = rt.electrics.height_agl;
    let gps = match rt.eis.gps_solution {
        0. => None,
        1. | 2. | 3. if height.bound() && rt.refs.groundspeed.bound() => Some((
            f64::from(rt.refs.groundspeed.scalar(sim)) * 1.94384449,
            f64::from(height.scalar(sim)) / 0.3048,
        )),
        _ => return None,
    };
    if !esp::airborne(rt.flight.tas, gps) {
        return None;
    }
    rt.eis.sensors.attitude_deg(sim, 0)
}

pub(super) fn step(rt: &mut Runtime) {
    if rt.refs.paused.integer(&*rt.sim) == 0 {
        let data = attitude(rt);
        rt.instruments.bank_scale.sample(data);
    }
}

/// Resolve the selected attitude again at draw time so the marks rotate
/// with the native scale. Hide them when that display loses its horizon.
pub(crate) fn marks(rt: &Runtime, unit: usize) -> Option<(f32, [u8; 2])> {
    let scale = rt.instruments.bank_scale;
    if scale == BankScale::Hidden {
        return None;
    }
    let sensors = &rt.eis.sensors;
    let (pitch, bank) = sensors.attitude_deg(&*rt.sim, sensors.selected[unit].ahrs)?;
    esp::within_engagement(pitch, bank).then_some((bank, scale.limits()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        instruments::{disconnect, minimum::tests::tracking},
        sim::fake::FakeSim,
    };
    use std::rc::Rc;

    const BANK: &str = "sim/cockpit2/gauges/indicators/roll_AHARS_deg_pilot";
    const ALT_BANK: &str = "sim/cockpit2/gauges/indicators/roll_AHARS_deg_copilot";
    const PITCH: &str = "sim/cockpit2/gauges/indicators/pitch_AHARS_deg_pilot";
    const GYRO: &str = "sim/cockpit/gyros/gyr_spin";
    const OVERRIDE: &str = "sim/operation/override/override_esp";
    const DISC: &str = "sim/autopilot/ap_disc_trim_interrupt";

    fn sample(rt: &mut Runtime) {
        let e = &mut rt.eis;
        e.sensors.sample(
            &*rt.sim,
            [true; 2],
            [e.adc, e.adc2],
            [e.oat1, e.oat2],
            29.92,
        );
        step(rt);
    }

    fn flying() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.flight.tas = 122.;
        rt.eis.gps_solution = 3.;
        rt.instruments.preflight.test.phase = Phase::Ready;
        rt.instruments.disconnect.acknowledgements_bound = true;
        rt.instruments.protection.bind(&*sim);
        rt.eis.sensors.bind(&*sim);
        for r in [
            &mut rt.refs.on_ground,
            &mut rt.refs.groundspeed,
            &mut rt.electrics.height_agl,
            &mut rt.eis.adc,
            &mut rt.eis.adc2,
            &mut rt.eis.oat1,
            &mut rt.eis.oat2,
        ] {
            r.bind(&*sim);
        }
        for i in 0..2 {
            sim.set_float(GYRO, i, 1.);
        }
        sim.set_int(rt.study.servos.name, 0, 0);
        sim.set_int(rt.study.director.name, 0, 0);
        sim.set_float(rt.electrics.height_agl.name, 0, 500.);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), Some((0., [45, 45])));
        (rt, sim)
    }

    fn key(rt: &mut Runtime, name: &str, begin: bool) -> bool {
        let i = disconnect::SWITCHES
            .iter()
            .position(|(k, _)| *k == name)
            .unwrap();
        disconnect::consume(rt, i, begin, !begin)
    }

    #[test]
    fn scale_follows_the_selected_horizon_but_not_a_failed_attitude() {
        let (mut rt, sim) = flying();
        sim.set_float(BANK, 0, -48.);
        sim.set_float(ALT_BANK, 0, -46.);
        rt.eis.sensors.selected[1].ahrs = 1;
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), Some((-48., [30, 45])));
        assert_eq!(marks(&rt, 1), Some((-46., [30, 45])));
        sim.set_int("sim/cockpit/gyros/gyr_flag", 1, 1);
        sample(&mut rt);
        assert_eq!(marks(&rt, 1), None);
        assert!(marks(&rt, 0).is_some());
        sim.set_float(GYRO, 0, 0.7);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), None);
        sim.set_float(BANK, 0, -37.);
        sim.set_float(GYRO, 0, 1.);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), Some((-37., [45, 45])));
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn grip_and_coupling_remove_marks_without_issuing_a_command_or_writing_an_override() {
        let (mut rt, sim) = flying();
        sim.set_float(BANK, 0, 49.);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), Some((49., [45, 30])));
        assert!(!key(&mut rt, DISC, true));
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), None);
        assert!(!key(&mut rt, DISC, false));
        sim.set_float(BANK, 0, 40.);
        sim.set_int(rt.study.director.name, 0, 1);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), Some((40., [45, 45])));
        for (name, value, reset) in [
            (rt.study.servos.name, 1, 0),
            (rt.study.director.name, 2, 1),
            (rt.instruments.disconnect.side.name, 1, 0),
            (rt.refs.replay.name, 1, 0),
            (rt.refs.on_ground.name, 1, 0),
            (OVERRIDE, 1, 0),
            (super::super::OVERRIDES[0], 1, 0),
        ] {
            sim.set_int(name, 0, value);
            sample(&mut rt);
            assert_eq!(marks(&rt, 0), None, "{name}");
            sim.set_int(name, 0, reset);
            sample(&mut rt);
            assert!(marks(&rt, 0).is_some(), "{name}");
        }
        rt.instruments.disconnect.faults = 2;
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), None);
        rt.instruments.disconnect.faults = 0;
        sim.set_float(rt.electrics.height_agl.name, 0, 60.);
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), None);
        rt.eis.gps_solution = 0.;
        sample(&mut rt);
        assert!(marks(&rt, 0).is_some());
        rt.electrics.model.fed[Breaker::ApServos.index()] = false;
        sample(&mut rt);
        assert_eq!(marks(&rt, 0), None);
        for name in [
            BANK,
            PITCH,
            rt.study.servos.name,
            rt.study.director.name,
            OVERRIDE,
        ] {
            assert_eq!(sim.value(name).writes, 0);
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn only_fresh_engagement_requests_outside_the_angle_limits_are_inhibited() {
        for name in [
            "sim/GPS/g1000n1_ap",
            "sim/autopilot/servos_toggle",
            "sim/autopilot/servos_on",
            super::super::level::KEY,
        ] {
            let (mut rt, sim) = flying();
            for (axis, limit) in [(BANK, 75.), (PITCH, 30.)] {
                sim.set_float(axis, 0, limit);
                assert!(!key(&mut rt, name, true));
                assert!(!key(&mut rt, name, false));
                sim.set_float(axis, 0, -limit - 0.1);
                assert!(key(&mut rt, name, true));
                sim.set_float(axis, 0, 0.);
                assert!(key(&mut rt, name, false));
            }
            sim.set_float(BANK, 0, 81.);
            sim.set_int(rt.study.servos.name, 0, 1);
            sim.set_int(rt.study.director.name, 0, 2);
            assert!(!key(&mut rt, name, true));
            assert!(!key(&mut rt, name, false));
            assert!(!key(&mut rt, DISC, true));
            assert!(!key(&mut rt, DISC, false));
            assert!(sim.pressed.borrow().is_empty());
            assert_eq!(rt.instruments.preflight.inhibits, 2);
        }
    }
}
