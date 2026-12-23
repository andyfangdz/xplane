//! The pilot AP uses the first instrument pair. A missing comparator
//! input is different from a disagreement between two aligned AHRSs.
use crate::runtime::Runtime;
use sr20g6_core::{
    cas::Deviation,
    eis::sensors::field::{PIT, ROL},
};

#[derive(Clone, Copy, Debug, Default)]
pub(super) struct Check {
    previous: u8,
    elapsed: f64,
    adc_modes_lost: bool,
}

impl Check {
    // Suppress a single asynchronous refresh during power transitions.
    // Require the same axis across consecutive valid observations.
    fn observe(&mut self, bits: u8, dt: f64) {
        if bits == 0 || !(0.0 < dt && dt <= 1.) {
            self.previous = 0;
            self.elapsed = 0.;
            return;
        }
        if self.previous & bits == 0 {
            self.elapsed = 0.;
        }
        self.previous = bits;
        self.elapsed = (self.elapsed + dt.min(0.05)).min(0.1);
    }
}

pub(super) fn live(rt: &Runtime) -> bool {
    rt.flight.active != 0.
        && rt.flight.enabled != 0.
        && rt.flight.matched != 0.
        && rt.eis.registered != 0.
        && rt.eis.selected != 0.
        && rt.refs.replay.integer(&*rt.sim) == 0
        && rt.cas.display.iter().any(|on| *on)
}

fn axes(rt: &Runtime) -> u8 {
    let s = &rt.eis.sensors;
    if s.attitude == [true; 2] {
        s.comparison.disagree & !s.comparison.missing & (PIT | ROL)
    } else {
        0
    }
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    if !live(rt) {
        rt.instruments.comparison = Check::default();
    } else if rt.refs.paused.integer(&*rt.sim) == 0 {
        let bits = axes(rt);
        rt.instruments.comparison.observe(bits, dt);
        rt.instruments.comparison.adc_modes_lost = no_adc_modes(rt);
    }
}

/// SR20 11934-S57 pp. 7–8. Only an attitude disagreement stops the
/// director. An isolated, missing or aligning source cannot trigger it.
pub(crate) fn miscompare(rt: &Runtime) -> bool {
    let c = &rt.instruments.comparison;
    c.elapsed >= 0.1 && c.previous & axes(rt) != 0 && live(rt)
}

/// S57 p. 9. The native pilot AP depends on ADC 1 even when the
/// display uses ADC 2. Require a valid attitude path and observed PIT
/// guidance. A failed or isolated secondary alone does not qualify.
pub(crate) fn no_adc_modes(rt: &Runtime) -> bool {
    // Pressing a mode key can change the native mode briefly before it
    // reverts to PIT. A key press cannot restore ADC 1 or invalidate
    // the pilot's acknowledgement of an already confirmed outage.
    let confirmed = rt.instruments.comparison.adc_modes_lost;
    let sim = &*rt.sim;
    !rt.eis.sensors.air[0]
        && rt.eis.sensors.attitude[0]
        && rt.study.pitchmode.bound()
        && (confirmed || rt.study.pitchmode.integer(sim) == 3)
        && live(rt)
        && super::minimum::pilot_coupled(rt)
        && rt.instruments.disconnect.interlock.available(sim)
}

/// Garmin 190-02183-03 p. 503. The native pilot AP follows the first
/// pair. The two PFD selections are independent. Only compare functioning
/// sources. Their readings can agree even when their identities differ.
pub(crate) fn different_sources(rt: &Runtime, pfd: bool) -> [bool; 2] {
    let sim = &*rt.sim;
    let sensors = &rt.eis.sensors;
    let pilot = sensors.selected[0];
    if !pfd
        || (pilot.adc == 0 && pilot.ahrs == 0)
        || !live(rt)
        || !super::minimum::pilot_coupled(rt)
        || !rt.instruments.disconnect.interlock.available(sim)
        || sensors.attitude_deg(sim, 0).is_none()
    {
        return [false; 2];
    }
    [
        pilot.adc == 1 && sensors.air == [true; 2],
        pilot.ahrs == 1 && sensors.attitude_deg(sim, 1).is_some(),
    ]
}

/// S57 p. 9. Require an actual pilot VS command in the wrong direction.
/// Ignore small deviations near capture and transient reverse motion.
/// This alert has no authority over the selected altitude or rate.
pub(crate) fn deviation(rt: &Runtime) -> Option<Deviation> {
    let sim = &*rt.sim;
    if !super::minimum::coupled(rt)
        || !live(rt)
        || rt.eis.bad_adc
        || !rt.eis.sensors.attitude[0]
        || !rt.study.pitchmode.bound()
        || rt.study.pitchmode.integer(sim) != 4
        || rt.instruments.protection.state() != 0
        || rt.instruments.level.pitch_active()
        || !rt.instruments.disconnect.interlock.available(sim)
    {
        return None;
    }
    let delta = rt.instruments.director.selected_delta(sim)?;
    let vs = rt.instruments.level.selected_rate(sim)?;
    let fpm = rt.flight.fpm;
    if !fpm.is_finite() {
        return None;
    }
    if delta < -100. && vs >= 100. && fpm >= 50. {
        Some(Deviation::Climb)
    } else if delta > 100. && vs <= -100. && fpm <= -50. {
        Some(Deviation::Descent)
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        instruments::{disconnect, minimum::tests::tracking},
        sim::fake::FakeSim,
    };
    use sr20g6_core::{
        afcs::cause,
        eis::sensors::field::{ALT, HDG, IAS},
    };
    use std::rc::Rc;

    const OFF: &str = "sim/autopilot/servos_fdir_off";
    fn paired() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.eis.sensors.attitude = [true; 2];
        rt.eis.sensors.air = [true; 2];
        rt.instruments.disconnect.acknowledgements_bound = true;
        rt.instruments.director.bind(&*sim);
        rt.instruments.level.bind(&*sim);
        rt.study.pitchmode.bind(&*sim);
        for _ in 0..10 {
            tick(&mut rt);
        }
        (rt, sim)
    }

    fn tick(rt: &mut Runtime) {
        step(rt, 0.05);
        disconnect::step(rt, 0.05);
    }

    #[test]
    fn two_valid_sources_required_for_disagreement() {
        for flag in [0, IAS, ALT, HDG, IAS | ALT | HDG, PIT, ROL, PIT | ROL] {
            let (mut rt, sim) = paired();
            rt.eis.sensors.comparison.disagree = flag;
            tick(&mut rt);
            assert!(!miscompare(&rt));
            assert!(sim.pressed.borrow().is_empty());
            tick(&mut rt);
            let trip = flag & (PIT | ROL) != 0;
            assert_eq!(miscompare(&rt), trip);
            assert_eq!(sim.pressed.borrow().len(), usize::from(trip));
            if !trip {
                continue;
            }
            assert_eq!(&*sim.pressed.borrow(), &[OFF]);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
            assert_eq!(disconnect::releases(&rt), 0);
            // The host can drop servos before clearing the director.
            sim.set_int(rt.study.director.name, 0, 0);
            sim.set_int(rt.study.servos.name, 0, 0);
            tick(&mut rt);
            assert_eq!(rt.instruments.disconnect.monitor.cause, cause::ATTITUDE);
            assert_eq!(disconnect::releases(&rt), 1);
            let i = disconnect::SWITCHES
                .iter()
                .position(|(k, _)| *k == "sim/GPS/g1000n1_ap")
                .unwrap();
            assert!(disconnect::consume(&mut rt, i, true, false));
            assert!(disconnect::consume(&mut rt, i, false, true));
            assert!(miscompare(&rt));
            rt.eis.sensors.attitude[1] = false;
            rt.eis.sensors.comparison.missing = PIT | ROL | HDG;
            tick(&mut rt);
            assert!(!miscompare(&rt));
            assert!(!disconnect::consume(&mut rt, i, true, false));
            assert_eq!(&*sim.pressed.borrow(), &[OFF]);
            assert_eq!(sim.value(rt.study.director.name).writes, 0);
            assert_eq!(sim.value(rt.study.servos.name).writes, 0);
        }
    }

    #[test]
    fn transient_or_unavailable_attitude_is_not_an_ap_miscompare() {
        for gate in 0..10 {
            let (mut rt, sim) = paired();
            rt.eis.sensors.comparison.disagree = PIT;
            tick(&mut rt);
            match gate {
                0 => rt.eis.sensors.comparison.disagree = 0,
                1 => rt.eis.sensors.attitude[0] = false,
                2 => rt.eis.sensors.attitude[1] = false,
                3 => rt.eis.sensors.comparison.missing = PIT,
                4 => sim.set_int(rt.refs.paused.name, 0, 1),
                5 => sim.set_int(rt.refs.replay.name, 0, 1),
                6 => rt.eis.selected = 0.,
                7 => rt.flight.enabled = 0.,
                8 => rt.cas.display = [false; 2],
                _ => rt.flight.matched = 0.,
            }
            for _ in 0..12 {
                tick(&mut rt);
            }
            assert!(!miscompare(&rt), "{gate}");
            assert!(sim.pressed.borrow().is_empty(), "{gate}");
        }
    }

    #[test]
    fn unconfirmed_or_external_release_never_retries_or_blames_pilot() {
        for external in [true, false] {
            let (mut rt, sim) = paired();
            rt.eis.sensors.comparison.disagree = ROL;
            if external {
                sim.set_int(super::super::OVERRIDES[0], 0, 1);
            }
            for _ in 0..12 {
                tick(&mut rt);
            }
            sim.set_int(super::super::OVERRIDES[0], 0, 0);
            for _ in 0..12 {
                tick(&mut rt);
            }
            assert!(miscompare(&rt));
            assert_eq!(sim.pressed.borrow().len(), usize::from(!external));
            assert_eq!(disconnect::blocked(&rt), 1);
            assert_eq!(disconnect::releases(&rt), 0);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
        }
    }

    #[test]
    fn director_only_releases_once_without_a_servo_alarm() {
        let (mut rt, sim) = paired();
        sim.set_int(rt.study.servos.name, 0, 0);
        sim.set_int(rt.study.director.name, 0, 1);
        for _ in 0..15 {
            tick(&mut rt);
        }
        rt.eis.sensors.comparison.disagree = ROL;
        for _ in 0..3 {
            tick(&mut rt);
        }
        assert_eq!(&*sim.pressed.borrow(), &[OFF]);
        assert_eq!(disconnect::releases(&rt), 0);
        sim.set_int(rt.study.director.name, 0, 0);
        for _ in 0..20 {
            tick(&mut rt);
        }
        assert_eq!(&*sim.pressed.borrow(), &[OFF]);
        assert_eq!(disconnect::releases(&rt), 1);
        assert_eq!(rt.instruments.disconnect.monitor.events, 0);
        sim.set_int(rt.study.director.name, 0, 1);
        tick(&mut rt);
        assert_eq!(&*sim.pressed.borrow(), &[OFF, OFF]);
    }

    #[test]
    fn source_cautions_require_a_live_pilot_pair_and_track_each_sensor_separately() {
        let (mut rt, sim) = paired();
        let e = &mut rt.eis;
        e.sensors.bind(&*sim);
        for r in [&mut e.adc, &mut e.adc2, &mut e.oat1, &mut e.oat2] {
            r.bind(&*sim);
        }
        let spin = "sim/cockpit/gyros/gyr_spin";
        sim.set_float(spin, 0, 1.);
        sim.set_float(spin, 1, 1.);
        e.sensors
            .sample(&*sim, [true; 2], [e.adc, e.adc2], [e.oat1, e.oat2], 29.92);
        for adc in 0..=1 {
            for ahrs in 0..=1 {
                rt.eis.sensors.selected[0].adc = adc;
                rt.eis.sensors.selected[0].ahrs = ahrs;
                rt.eis.sensors.selected[1].adc = 1 - adc;
                rt.eis.sensors.selected[1].ahrs = 1 - ahrs;
                assert_eq!(different_sources(&rt, true), [adc == 1, ahrs == 1]);
                assert_eq!(different_sources(&rt, false), [false; 2]);
            }
        }
        for source in 0..2 {
            rt.eis.sensors.air[source] = false;
            assert_eq!(different_sources(&rt, true), [false, true]);
            rt.eis.sensors.air[source] = true;
        }
        sim.set_float(spin, 1, 0.91);
        assert_eq!(different_sources(&rt, true), [true, false]);
        sim.set_float(spin, 0, 0.91);
        assert_eq!(different_sources(&rt, true), [false; 2]);
        sim.set_float(spin, 0, 1.);
        sim.set_float(spin, 1, 1.);
        for (key, value, reset) in [
            (rt.study.servos.name, 0, 1),
            (rt.study.director.name, 1, 2),
            (rt.instruments.disconnect.side.name, 1, 0),
            (rt.refs.replay.name, 1, 0),
            (super::super::OVERRIDES[0], 1, 0),
        ] {
            sim.set_int(key, 0, value);
            assert_eq!(different_sources(&rt, true), [false; 2]);
            sim.set_int(key, 0, reset);
            assert_eq!(different_sources(&rt, true), [true; 2]);
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn confirmed_loss_survives_a_key_request_and_clears_with_the_actual_outage() {
        let (mut rt, sim) = paired();
        let mode = rt.study.pitchmode.name;
        for finish in 0..5 {
            rt.eis.sensors.air[0] = false;
            sim.set_int(mode, 0, 6);
            step(&mut rt, 0.05);
            assert!(!no_adc_modes(&rt));
            for requested in [3, 6, 3, 4, 3, 5, 3] {
                sim.set_int(mode, 0, requested);
                step(&mut rt, 0.05);
                assert!(no_adc_modes(&rt));
                assert_eq!(sim.value(mode).writes, 0);
            }
            match finish {
                0 => rt.eis.sensors.air[0] = true,
                1 => rt.eis.sensors.attitude[0] = false,
                2 => sim.set_int(rt.study.servos.name, 0, 0),
                3 => rt.cas.display = [false; 2],
                _ => sim.set_int(super::super::OVERRIDES[0], 0, 1),
            }
            step(&mut rt, 0.05);
            assert!(!no_adc_modes(&rt));
            assert!(!rt.instruments.comparison.adc_modes_lost);
            rt.eis.sensors.attitude[0] = true;
            rt.cas.display = [true, false];
            sim.set_int(rt.study.servos.name, 0, 1);
            sim.set_int(super::super::OVERRIDES[0], 0, 0);
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn no_adc_modes_tracks_the_coupled_pilot_input_in_pitch_hold() {
        let (mut rt, sim) = paired();
        sim.set_int(rt.study.pitchmode.name, 0, 3);
        for source in 0..=1 {
            rt.eis.sensors.selected[0].adc = source;
            for (air, expected) in [
                ([true, true], false),
                ([true, false], false),
                ([false, false], true),
                ([false, true], true),
            ] {
                rt.eis.sensors.air = air;
                assert_eq!(no_adc_modes(&rt), expected);
                assert!(!super::super::minimum::coupled(&rt) || !expected);
            }
        }
        rt.eis.sensors.attitude[0] = false;
        assert!(!no_adc_modes(&rt));
        rt.eis.sensors.attitude[0] = true;
        for (key, value, reset) in [
            (rt.study.servos.name, 0, 1),
            (rt.study.director.name, 1, 2),
            (rt.study.pitchmode.name, 6, 3),
            (rt.instruments.disconnect.side.name, 1, 0),
            ("sim/cockpit2/autopilot/autopilot_has_power", 0, 1),
            (rt.refs.replay.name, 1, 0),
            (super::super::OVERRIDES[0], 1, 0),
        ] {
            sim.set_int(key, 0, value);
            assert!(!no_adc_modes(&rt), "{key}");
            sim.set_int(key, 0, reset);
            assert!(no_adc_modes(&rt), "{key}");
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn altitude_sel_requires_a_valid_conflicting_vs_and_an_armed_target() {
        let (mut rt, sim) = paired();
        let selected = "sim/cockpit2/autopilot/altitude_dial_ft";
        let indicated = "sim/cockpit2/gauges/indicators/altitude_ft_pilot";
        let rate = "sim/cockpit2/autopilot/vvi_dial_fpm";
        let armed = "sim/cockpit2/autopilot/altitude_hold_armed";
        let status = "sim/cockpit2/autopilot/altitude_hold_status";
        let vs = "sim/cockpit2/autopilot/vvi_status";
        sim.set_float(indicated, 0, 6000.);
        sim.set_int(armed, 0, 1);
        sim.set_int(status, 0, 1);
        sim.set_int(vs, 0, 2);
        sim.set_int(rt.study.pitchmode.name, 0, 4);
        for (target, chosen, fpm, expect) in [
            (5500., 500., 450., Some(Deviation::Climb)),
            (6500., -200., -190., Some(Deviation::Descent)),
            (6500., -500., 200., None),
            (6500., 0., -215., None),
            (6500., -500., -10., None),
            (6100., -200., -200., None),
            (5500., -500., -550., None),
            (6500., 500., 520., None),
            (f32::NAN, 200., 280., None),
            (5500., f32::INFINITY, 500., None),
            (5500., 500., f64::NAN, None),
        ] {
            sim.set_float(selected, 0, target);
            sim.set_float(rate, 0, chosen);
            rt.flight.fpm = fpm;
            assert_eq!(deviation(&rt), expect, "{target} {chosen} {fpm}");
        }
        rt.flight.fpm = 600.;
        assert_eq!(deviation(&rt), Some(Deviation::Climb));
        for (key, value, reset) in [
            (rt.study.director.name, 1, 2),
            (rt.study.servos.name, 0, 1),
            (rt.study.pitchmode.name, 6, 4),
            (vs, 0, 2),
            (armed, 0, 1),
            (status, 2, 1),
            ("sim/operation/failures/rel_ss_alt", 6, 0),
            ("sim/cockpit2/autopilot/glideslope_status", 2, 0),
            (super::super::OVERRIDES[0], 1, 0),
        ] {
            sim.set_int(key, 0, value);
            assert_eq!(deviation(&rt), None, "{key}");
            sim.set_int(key, 0, reset);
        }
        assert!(sim.pressed.borrow().is_empty());
        for key in [selected, rate, status, armed, indicated, vs] {
            assert_eq!(sim.value(key).writes, 0);
        }
    }
}
