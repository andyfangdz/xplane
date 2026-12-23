//! SR20 GFC 700 protection guidance. Request only the two documented
//! independent FD channels. X-Plane still flies its own servos and trim.
//! AP modes, engagement and ESP are strictly read-only in this module.
use crate::{
    electrics,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::{
    afcs::underspeed::{Guidance, Input, Kind, Protection},
    elec::Breaker,
};

#[derive(Clone, Debug)]
struct Channel {
    flag: Ref,
    bar: Ref,
    last: Option<f32>,
}

impl Channel {
    fn new(flag: &'static str, bar: &'static str) -> Self {
        Self {
            flag: Ref::new(flag),
            bar: Ref::new(bar),
            last: None,
        }
    }

    fn bind(&mut self, sim: &dyn Sim) -> bool {
        self.flag.bind(sim)
            && self.bar.bind(sim)
            && self.flag.writable(sim)
            && self.bar.writable(sim)
    }

    fn available(&self, sim: &dyn Sim) -> bool {
        match self.last {
            None => self.flag.integer(sim) == 0,
            Some(last) => {
                self.flag.integer(sim) == 1 && (self.bar.scalar(sim) - last).abs() <= 0.01
            }
        }
    }

    fn set(&mut self, sim: &dyn Sim, degrees: f32) -> bool {
        if !self.available(sim) || !degrees.is_finite() {
            return false;
        }
        if self.last.is_none() {
            sim.set_i(self.flag.handle, 1);
            if self.flag.integer(sim) != 1 {
                return false;
            }
        }
        sim.set_f(self.bar.handle, degrees);
        self.last = Some(degrees);
        self.available(sim)
    }

    fn release(&mut self, sim: &dyn Sim) {
        // Return only the flag we actually acquired. The simulator computes
        // a fresh command, so never restore a stale pre-event angle.
        if self.last.take().is_some() && self.flag.integer(sim) == 1 {
            sim.set_i(self.flag.handle, 0);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{instruments::minimum::tests::tracking, sim::fake::FakeSim};
    use std::rc::Rc;

    fn decelerating(mode: i32) -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.eis.sensors.attitude[0] = true;
        rt.electrics.model.fed[Breaker::Stall.index()] = true;
        rt.cas.stall.bind(&*sim);
        rt.study.lateral.bind(&*sim);
        rt.study.pitchmode.bind(&*sim);
        rt.instruments.protection.bind(&*sim);
        sim.set_int(rt.study.lateral.name, 0, 1);
        sim.set_int(rt.study.pitchmode.name, 0, mode);
        sim.set_float(rt.instruments.protection.attitude.name, 0, 6.);
        for i in 0..22 {
            sim.set_float(rt.instruments.gauges[0].name, 0, 86. - 0.25 * i as f32);
            step(&mut rt, 0.05);
        }
        assert_eq!(rt.instruments.protection.state(), 0);
        (rt, sim)
    }

    fn trigger(rt: &mut Runtime, sim: &FakeSim) {
        sim.set_float(rt.instruments.gauges[0].name, 0, 79.95);
        sim.set_int(rt.cas.stall.name, 0, 1);
        step(rt, 0.05);
    }

    #[test]
    fn own_only_required_axes_and_release_after_disengagement() {
        for (mode, want) in [(6, 1), (4, 2)] {
            let (mut rt, sim) = decelerating(mode);
            trigger(&mut rt, &sim);
            let c = &rt.instruments.protection;
            assert_eq!(c.state(), want);
            assert_eq!(c.pitch.flag.integer(&*sim), 1);
            assert!(c.pitch.bar.scalar(&*sim) < 6.);
            assert_eq!(c.roll.flag.integer(&*sim), i32::from(mode == 6));
            assert_eq!(sim.value(c.roll.bar.name).writes, u32::from(mode == 6));
            assert_eq!(sim.value(c.esp_override.name).writes, 0);
            assert_eq!(sim.value(rt.study.servos.name).writes, 0);
            assert_eq!(sim.value(rt.study.director.name).writes, 0);
            sim.set_int(rt.study.servos.name, 0, 0);
            step(&mut rt, 0.01);
            let c = &rt.instruments.protection;
            assert_eq!(c.state(), 0);
            assert_eq!(c.pitch.flag.integer(&*sim), 0);
            assert_eq!(c.roll.flag.integer(&*sim), 0);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn no_conflicting_writer_or_surviving_mode_after_failure() {
        for case in 0..16 {
            let (mut rt, sim) = decelerating(6);
            trigger(&mut rt, &sim);
            assert_eq!(rt.instruments.protection.state(), 1);
            let c = &rt.instruments.protection;
            match case {
                0 => sim.set_int(rt.study.pitchmode.name, 0, 4),
                1 => sim.set_int(rt.refs.replay.name, 0, 1),
                2 => sim.set_int(rt.refs.on_ground.name, 0, 1),
                3 => sim.set_int(c.esp_override.name, 0, 1),
                4 => sim.set_int(c.guards[1].name, 0, 1),
                5 => sim.set_int(c.path.name, 0, 1),
                6 => sim.set_int(rt.instruments.disconnect.side.name, 0, 1),
                7 => rt.electrics.model.fed[Breaker::Stall.index()] = false,
                8 => rt.eis.sensors.air[0] = false,
                9 => rt.eis.sensors.attitude[0] = false,
                10 => rt.instruments.disconnect.interlock.roll_trim = true,
                11 => sim.set_float(c.pitch.bar.name, 0, 9.),
                12 => sim.set_int("sim/operation/failures/rel_servo_elev", 0, 6),
                13 => rt.flight.enabled = 0.,
                14 => rt.eis.registered = 0.,
                _ => sim.set_int(c.roll.flag.name, 0, 0),
            }
            step(&mut rt, 0.02);
            let c = &rt.instruments.protection;
            assert_eq!(c.state(), 0, "case {case}");
            assert_eq!(c.pitch.flag.integer(&*sim), 0);
            assert_eq!(c.roll.flag.integer(&*sim), 0);
            if case == 11 {
                assert_eq!(c.pitch.bar.scalar(&*sim), 9.);
            }
            assert_eq!(sim.value(c.esp_override.name).writes, 0);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn pause_holds_then_releases_without_advancing() {
        let (mut rt, sim) = decelerating(6);
        trigger(&mut rt, &sim);
        let g = rt.instruments.protection.guidance;
        assert!(g.is_some());
        for _ in 0..200 {
            paused(&mut rt);
        }
        assert_eq!(rt.instruments.protection.guidance, g);
        assert_eq!(rt.instruments.protection.repeats, 0);
        sim.set_int(rt.study.director.name, 0, 0);
        paused(&mut rt);
        let c = &rt.instruments.protection;
        assert_eq!(c.state(), 0);
        assert_eq!(c.pitch.flag.integer(&*sim), 0);
        assert_eq!(c.roll.flag.integer(&*sim), 0);
    }

    #[test]
    fn stall_breaker_only_inhibits_critical_modes() {
        for (mode, want) in [(6, 0), (4, 2)] {
            let (mut rt, sim) = decelerating(mode);
            rt.electrics.model.fed[Breaker::Stall.index()] = false;
            trigger(&mut rt, &sim);
            assert_eq!(rt.instruments.protection.state(), want);
        }
    }

    #[test]
    fn leave_a_preexisting_flag_alone_and_do_not_join_late() {
        for axis in [0, 1, 2] {
            let (mut rt, sim) = decelerating(6);
            let c = &rt.instruments.protection;
            let flag = [c.pitch.flag, c.roll.flag, c.esp_override][axis];
            sim.set_int(flag.name, 0, 1);
            trigger(&mut rt, &sim);
            assert_eq!(flag.integer(&*sim), 1);
            sim.set_int(flag.name, 0, 0);
            trigger(&mut rt, &sim);
            assert_eq!(rt.instruments.protection.events, 0);
            assert_eq!(sim.value(flag.name).writes, 0);
        }
    }
}

#[derive(Clone, Debug)]
pub(crate) struct Controller {
    pitch: Channel,
    roll: Channel,
    attitude: Ref,
    bank: Ref,
    height: Ref,
    hold: Ref,
    vs: Ref,
    reference: Ref,
    speed: Ref,
    esp_override: Ref,
    guards: [Ref; 7],
    path: Ref,
    bound: bool,
    model: Protection,
    pub guidance: Option<Guidance>,
    pub events: u32,
    pub conflicts: u32,
    pub repeats: u32,
    pub setting: f32,
    pub vertical: i32,
    pub lateral: i32,
}

impl Default for Controller {
    fn default() -> Self {
        Self {
            pitch: Channel::new(
                "sim/operation/override/override_flightdir_ptch",
                "sim/cockpit/autopilot/flight_director_pitch",
            ),
            roll: Channel::new(
                "sim/operation/override/override_flightdir_roll",
                "sim/cockpit/autopilot/flight_director_roll",
            ),
            attitude: Ref::new("sim/cockpit2/gauges/indicators/pitch_AHARS_deg_pilot"),
            bank: Ref::new("sim/cockpit2/gauges/indicators/roll_AHARS_deg_pilot"),
            height: Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_pilot"),
            hold: Ref::new("sim/cockpit2/autopilot/altitude_hold_ft"),
            vs: Ref::new("sim/cockpit2/autopilot/vvi_dial_fpm"),
            reference: Ref::new("sim/cockpit2/autopilot/sync_hold_pitch_deg"),
            speed: Ref::new("sim/cockpit2/autopilot/airspeed_dial_kts"),
            esp_override: Ref::new("sim/operation/override/override_esp"),
            guards: [0, 1, 4, 5, 6, 7, 8].map(|i| Ref::new(super::OVERRIDES[i])),
            path: Ref::new("sim/operation/override/override_planepath"),
            bound: false,
            model: Protection::default(),
            guidance: None,
            events: 0,
            conflicts: 0,
            repeats: 0,
            setting: 0.,
            vertical: 0,
            lateral: 0,
        }
    }
}

impl Controller {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.bound = self.pitch.bind(sim)
            && self.roll.bind(sim)
            && [
                &mut self.attitude,
                &mut self.bank,
                &mut self.height,
                &mut self.hold,
                &mut self.vs,
                &mut self.reference,
                &mut self.speed,
                &mut self.esp_override,
                &mut self.path,
            ]
            .into_iter()
            .chain(self.guards.iter_mut())
            .all(|r| r.bind(sim));
    }

    pub(super) fn release(&mut self, sim: &dyn Sim) {
        self.pitch.release(sim);
        self.roll.release(sim);
        self.guidance = None;
        self.model.reset();
    }

    pub(super) fn reset(&mut self, sim: &dyn Sim) {
        self.release(sim);
        self.events = 0;
        self.conflicts = 0;
        self.repeats = 0;
    }

    pub(super) fn available(&self, sim: &dyn Sim) -> bool {
        let mut path = [1];
        self.bound
            && self.esp_override.integer(sim) == 0
            && self.guards.iter().all(|r| r.integer(sim) == 0)
            && sim.get_vi(self.path.handle, 0, &mut path) == 1
            && path[0] == 0
            && self.pitch.available(sim)
            && self.roll.available(sim)
    }

    pub(crate) fn state(&self) -> i32 {
        match self.guidance.map(|g| (g.kind, g.capturing)) {
            None => 0,
            Some((Kind::Critical, false)) => 1,
            Some((Kind::Speed, false)) => 2,
            Some((Kind::Critical, true)) => 3,
            Some((Kind::Speed, true)) => 4,
        }
    }
}

fn sample(rt: &Runtime) -> Option<Input> {
    let sim = &*rt.sim;
    let d = &rt.instruments.disconnect;
    let c = &rt.instruments.protection;
    if !rt.study.pitchmode.bound() {
        return None;
    }
    let vertical = rt.study.pitchmode.integer(sim);
    let detector = rt.cas.stall.bound()
        && electrics::stall_detector(rt)
        && matches!(rt.cas.stall.integer(sim), 0 | 1);
    if !c.bound
        || !super::minimum::coupled(rt)
        || !rt.eis.sensors.attitude[0]
        || !rt.cas.display.iter().any(|on| *on)
        || !rt.refs.on_ground.bound()
        || rt.refs.on_ground.integer(sim) != 0
        || rt.refs.replay.integer(sim) != 0
        || rt.flight.enabled == 0.
        || rt.flight.matched == 0.
        || rt.eis.selected == 0.
        || rt.eis.registered == 0.
        || !rt.study.lateral.bound()
        || d.equipment(sim) != 0
        || d.interlock.roll_trim
        || d.interlock.level_stall
        || !d.native.bound()
        || d.native.integer(sim) != 0
        || d.monitor.cause != 0
        // S57 p.28. Only altitude-critical protection requires a switch.
        || (Kind::mode(vertical) == Some(Kind::Critical) && !detector)
        || !(-60.0..=60.).contains(&c.bank.scalar(sim))
    {
        return None;
    }
    Some(Input {
        kias: f64::from(rt.instruments.gauges[0].scalar(sim)),
        flaps: f64::from(rt.refs.flap.scalar(sim)),
        warning: detector && rt.cas.stall.integer(sim) == 1,
        pitch: f64::from(c.attitude.scalar(sim)),
        vertical,
        lateral: rt.study.lateral.integer(sim),
        fpm: rt.flight.fpm,
        altitude_error: f64::from(c.hold.scalar(sim) - c.height.scalar(sim)),
        selected_fpm: f64::from(c.vs.scalar(sim)),
        selected_pitch: f64::from(c.reference.scalar(sim)),
        bar: f64::from(c.pitch.bar.scalar(sim)),
    })
}

/// Hold a valid frozen command for a screenshot. A pause must never
/// pin the director after a pilot disconnect, a mode change or loss of
/// authority. Do not advance the speed filter or acquire a lock here.
pub(crate) fn paused(rt: &mut Runtime) {
    let c = &rt.instruments.protection;
    if c.guidance.is_some()
        && (!c.available(&*rt.sim)
            || !sample(rt).is_some_and(|s| {
                s.vertical == c.vertical && (c.state() != 1 || s.lateral == c.lateral)
            }))
    {
        rt.instruments.protection.release(&*rt.sim);
        rt.instruments.minimum.cue = Default::default();
    }
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    if rt.refs.paused.integer(sim) != 0 {
        paused(rt);
        return;
    }
    let Some(input) = sample(rt) else {
        rt.instruments.protection.release(sim);
        return;
    };
    let audio = electrics::fed(rt, Breaker::Audio);
    let c = &mut rt.instruments.protection;
    if !c.available(sim) {
        if c.guidance.is_some() {
            c.conflicts += 1;
        }
        c.release(sim);
        return;
    }
    let Some(g) = c.model.advance(input, dt) else {
        c.pitch.release(sim);
        c.roll.release(sim);
        c.guidance = None;
        return;
    };
    let level = g.kind == Kind::Critical && !g.capturing;
    if !level {
        c.roll.release(sim);
    }
    if !c.pitch.set(sim, g.pitch as f32) || (level && !c.roll.set(sim, 0.)) {
        c.conflicts += 1;
        c.release(sim);
        return;
    }
    if c.guidance
        .is_none_or(|previous| previous.capturing && !g.capturing)
    {
        c.events += 1;
    }
    c.guidance = Some(g);
    c.setting = match input.vertical {
        4 => c.vs.scalar(sim),
        5 => c.speed.scalar(sim),
        6 => c.hold.scalar(sim),
        _ => 0.,
    };
    c.vertical = input.vertical;
    c.lateral = input.lateral;
    if g.repeat && audio {
        c.repeats += 1;
        rt.instruments.minimum.calls += 1;
        if sim.say("Airspeed") {
            rt.instruments.minimum.submitted += 1;
        }
    }
}
