//! The SR20 blue button commands level wings and zero vertical speed.
//! Observe X-Plane's own return-to-level selection. Only a confirmed
//! pilot selection with an engaged AP can replace the stock 1° PIT
//! response. Never engage the AP, write an axis or hold a VS dial.
use crate::{
    electrics,
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};
use sr20g6_core::elec::Breaker;

pub(super) const KEY: &str = "sim/autopilot/return_to_level";
const VS: &str = "sim/autopilot/vertical_speed";
const ARM: &str = "sim/autopilot/altitude_arm";

#[derive(Default, Clone, Copy, Debug, PartialEq, Eq)]
enum Phase {
    #[default]
    Off,
    Requested,
    Rate,
    Check,
    Confirm,
    Active,
    RollOnly,
    PitchOnly,
}

#[derive(Clone, Debug)]
pub(crate) struct Level {
    pitch: Ref,
    bank: Ref,
    roll: Ref,
    vs: Ref,
    rate: Ref,
    armed: Ref,
    altitude: Ref,
    hnav: Ref,
    approach: Ref,
    glideslope: Ref,
    select: Handle,
    arm_toggle: Handle,
    ready: bool,
    state: Phase,
    elapsed: f64,
    consumed: bool,
    vs_held: Option<&'static str>,
    pub transfers: u32,
    pub activations: u32,
    pub blocked: u32,
}

impl Default for Level {
    fn default() -> Self {
        Self {
            pitch: Ref::new("sim/cockpit2/autopilot/sync_hold_pitch_deg"),
            bank: Ref::new("sim/cockpit2/autopilot/sync_hold_roll_deg"),
            roll: Ref::new("sim/cockpit2/autopilot/roll_status"),
            vs: Ref::new("sim/cockpit2/autopilot/vvi_status"),
            rate: Ref::new("sim/cockpit2/autopilot/vvi_dial_fpm"),
            armed: Ref::new("sim/cockpit2/autopilot/altitude_hold_armed"),
            altitude: Ref::new("sim/cockpit2/autopilot/altitude_hold_status"),
            hnav: Ref::new("sim/cockpit2/autopilot/hnav_armed"),
            approach: Ref::new("sim/cockpit2/autopilot/approach_status"),
            glideslope: Ref::new("sim/cockpit2/autopilot/glideslope_status"),
            select: Handle::NULL,
            arm_toggle: Handle::NULL,
            ready: false,
            state: Phase::Off,
            elapsed: 0.,
            consumed: false,
            vs_held: None,
            transfers: 0,
            activations: 0,
            blocked: 0,
        }
    }
}

impl Level {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.select = sim.find_command(VS);
        self.arm_toggle = sim.find_command(ARM);
        self.ready = !self.select.is_null()
            && !self.arm_toggle.is_null()
            && [
                &mut self.pitch,
                &mut self.bank,
                &mut self.roll,
                &mut self.vs,
                &mut self.rate,
                &mut self.armed,
                &mut self.altitude,
                &mut self.hnav,
                &mut self.approach,
                &mut self.glideslope,
            ]
            .into_iter()
            .all(|r| r.bind(sim))
            && self.rate.writable(sim);
    }

    pub(super) fn selected_rate(&self, sim: &dyn Sim) -> Option<f32> {
        if !(self.vs.bound() && self.rate.bound() && self.vs.integer(sim) == 2) {
            return None;
        }
        let rate = self.rate.scalar(sim);
        (-3000. ..=1500.).contains(&rate).then_some(rate)
    }

    pub(crate) fn active(&self) -> bool {
        self.state == Phase::Active
    }

    pub(crate) fn roll_active(&self) -> bool {
        matches!(self.state, Phase::Active | Phase::RollOnly)
    }

    pub(crate) fn pitch_active(&self) -> bool {
        matches!(self.state, Phase::Active | Phase::PitchOnly)
    }

    fn tracking(&self) -> bool {
        self.roll_active() || self.pitch_active()
    }

    pub(super) fn cancel(&mut self) {
        self.state = Phase::Off;
        self.elapsed = 0.;
    }

    pub(super) fn pilot_input(&mut self) {
        if !self.tracking() {
            self.cancel();
        }
    }

    pub(super) fn reset(&mut self) {
        self.cancel();
        self.consumed = false;
        self.vs_held = None;
        self.transfers = 0;
        self.activations = 0;
        self.blocked = 0;
    }

    fn roll_reference(&self, sim: &dyn Sim) -> bool {
        self.roll.integer(sim) == 2 && self.bank.scalar(sim).abs() <= 0.05
    }

    fn lateral(&self, sim: &dyn Sim) -> bool {
        self.roll_reference(sim)
            && self.hnav.integer(sim) == 0
            && self.approach.integer(sim) == 0
            && self.glideslope.integer(sim) == 0
    }

    // A single-axis selection leaves the other LVL reference engaged.
    // Follow active modes, not the arming of a later capture. These flags
    // only fall. A new button press is required to acquire either again.
    fn follow(&mut self, sim: &dyn Sim, roll_mode: i32, pitch_mode: i32) {
        let roll = self.roll_active() && roll_mode == 0 && self.roll_reference(sim);
        let pitch = self.pitch_active()
            && pitch_mode == 4
            && self.vs.integer(sim) == 2
            && self.rate.scalar(sim).abs() < 0.1
            && matches!(self.altitude.integer(sim), 0 | 1)
            && matches!(self.glideslope.integer(sim), 0 | 1);
        self.state = match (roll, pitch) {
            (true, true) => Phase::Active,
            (true, false) => Phase::RollOnly,
            (false, true) => Phase::PitchOnly,
            (false, false) => Phase::Off,
        };
    }

    fn update(&mut self, sim: &dyn Sim, pitch_mode: i32, fpm: f64, dt: f64) {
        self.elapsed += dt;
        if self.elapsed > 0.6 {
            self.cancel();
            return;
        }
        let zero =
            pitch_mode == 4 && self.vs.integer(sim) == 2 && self.rate.scalar(sim).abs() < 0.1;
        let disarmed = self.armed.integer(sim) == 0 && self.altitude.integer(sim) == 0;
        match self.state {
            // Both entry paths observed in X-Plane use ROL 0° and
            // PIT +1°. Never interpret an ordinary ROL/PIT as LVL.
            Phase::Requested if pitch_mode == 3 && (self.pitch.scalar(sim) - 1.).abs() < 0.05 => {
                self.state = Phase::Rate;
                sim.command_once(self.select);
            }
            // Commands can finish on the following frame. A refused
            // command is never retried. Do not overwrite a new mode.
            Phase::Rate
                if pitch_mode == 3
                    && self.elapsed < 0.2
                    && (self.pitch.scalar(sim) - 1.).abs() < 0.05 => {}
            Phase::Rate if pitch_mode == 4 && self.vs.integer(sim) == 2 => {
                // A nonzero pilot change after sync belongs to the pilot.
                if !zero && (f64::from(self.rate.scalar(sim)) - fpm).abs() <= 145. {
                    sim.set_f(self.rate.handle, 0.);
                }
                self.state = Phase::Check;
            }
            Phase::Check if zero => {
                self.state = Phase::Confirm;
                // One press only. A second press would re-arm capture.
                if self.armed.integer(sim) == 1 && self.altitude.integer(sim) == 1 {
                    sim.command_once(self.arm_toggle);
                }
            }
            Phase::Confirm if zero && disarmed => {
                self.state = Phase::Active;
                self.activations += 1;
            }
            Phase::Confirm
                if zero
                    && self.elapsed < 0.35
                    && self.armed.integer(sim) == 1
                    && self.altitude.integer(sim) == 1 => {}
            _ => self.cancel(),
        }
    }
}

fn stall(rt: &Runtime) -> bool {
    rt.cas.stall.bound() && electrics::stall_detector(rt) && rt.cas.stall.integer(&*rt.sim) == 1
}

fn applies(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let w = &rt.instruments.disconnect;
    rt.flight.active != 0.
        && rt.flight.matched != 0.
        && rt.flight.enabled != 0.
        && rt.eis.registered != 0.
        && rt.eis.selected != 0.
        && rt.refs.replay.integer(sim) == 0
        && rt.eis.in_air
        && rt.refs.on_ground.bound()
        && rt.refs.on_ground.integer(sim) == 0
        && rt.study.lateral.bound()
        && rt.study.pitchmode.bound()
        && rt.eis.sensors.air[0]
        && rt.eis.sensors.attitude[0]
        && electrics::fed(rt, Breaker::Keypads)
        && electrics::fed(rt, Breaker::ApServos)
        && w.acknowledgements_bound
        && w.side.bound()
        && w.side.integer(sim) == 0
        && w.equipment(sim) == 0
        && rt.instruments.level.ready
}

// S57 p. 18. Do not start LVL during stall warning. All ordinary LVL
// presses go to the simulator, including those that engage the pilot AP.
pub(super) fn consume(rt: &mut Runtime, begin: bool, end: bool) -> bool {
    if !begin {
        let held = rt.instruments.level.consumed;
        if end {
            rt.instruments.level.consumed = false;
        }
        return held;
    }
    rt.instruments.level.consumed = false;
    rt.instruments.level.cancel();
    let sim = &*rt.sim;
    let owns = rt.instruments.protection.state() != 0 && rt.instruments.protection.available(sim);
    if !applies(rt)
        || rt.refs.paused.integer(sim) != 0
        || !(owns || rt.instruments.disconnect.interlock.available(sim))
    {
        return false;
    }
    if stall(rt) || super::comparison::miscompare(rt) {
        rt.instruments.level.blocked += 1;
        rt.instruments.level.consumed = true;
        return true;
    }
    rt.instruments.level.state = Phase::Requested;
    false
}

/// LVL holds zero rate with X-Plane's VS mode. A pilot VS selection
/// must acquire the present rate (Guide p. 416). Passing that one
/// press through would toggle the already-active native VS back to PIT.
/// Never request VS or engage a servo. Only replace a confirmed LVL
/// pitch reference, and let all further selections go to the host.
pub(crate) fn select_vs(rt: &mut Runtime, key: &'static str, begin: bool, end: bool) -> bool {
    if !matches!(key, "sim/GPS/g1000n1_vs" | "sim/GPS/g1000n3_vs" | VS) {
        return false;
    }
    if !begin {
        let held = rt.instruments.level.vs_held == Some(key);
        if held && end {
            rt.instruments.level.vs_held = None;
        }
        return held;
    }
    let l = &mut rt.instruments.level;
    l.pilot_input();
    if !l.pitch_active() {
        return false;
    }
    let sim = &*rt.sim;
    if !applies(rt)
        || !super::minimum::coupled(rt)
        || !rt.refs.paused.bound()
        || rt.refs.paused.integer(sim) != 0
        || !rt.refs.replay.bound()
        || !rt.refs.vertical.bound()
        || rt.instruments.protection.state() != 0
        || !rt.instruments.disconnect.interlock.available(sim)
        || rt.instruments.disconnect.monitor.cause != 0
        || !rt.cas.stall.bound()
        || stall(rt)
        || super::comparison::miscompare(rt)
        || rt.study.pitchmode.integer(sim) != 4
    {
        return false;
    }
    let l = &mut rt.instruments.level;
    let armed = (l.armed.integer(sim), l.altitude.integer(sim));
    if !matches!(armed, (0, 0) | (1, 1))
        || l.vs.integer(sim) != 2
        || l.glideslope.integer(sim) != 0
        || l.approach.integer(sim) != 0
        || !l.rate.writable(sim)
        || !(-0.1..0.1).contains(&l.rate.scalar(sim))
    {
        return false;
    }
    let current = rt.refs.vertical.scalar(sim);
    if !(-6000. ..=6000.).contains(&current) {
        return false;
    }
    let rate = (current / 100.).round().clamp(-30., 15.) * 100.;
    if rate != 0. {
        sim.set_f(l.rate.handle, rate);
    }
    // Never resubmit if the dial or the arming request is refused.
    l.state = if l.roll_active() && rt.study.lateral.integer(sim) == 0 && l.roll_reference(sim) {
        Phase::RollOnly
    } else {
        Phase::Off
    };
    l.vs_held = Some(key);
    if (l.rate.scalar(sim) - rate).abs() < 0.1 {
        l.transfers += 1;
        if armed == (0, 0) && l.armed.integer(sim) == 0 && l.altitude.integer(sim) == 0 {
            sim.command_once(l.arm_toggle);
        }
    } else {
        l.blocked += 1;
    }
    true
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let level = &rt.instruments.level;
    if level.state == Phase::Off {
        return;
    }
    // In LVL the underspeed system can temporarily control pitch.
    // A borrowed channel must still be owned by this plugin.
    let usp = &rt.instruments.protection;
    let tracking = level.tracking();
    let owned = tracking && usp.state() != 0 && usp.available(sim);
    if !applies(rt)
        || !super::minimum::coupled(rt)
        || (!tracking && (rt.study.lateral.integer(sim) != 0 || !level.lateral(sim)))
        || (!owned && !rt.instruments.disconnect.interlock.available(sim))
    {
        rt.instruments.level.cancel();
        return;
    }
    let pitch = rt.study.pitchmode.integer(sim);
    if tracking {
        rt.instruments
            .level
            .follow(sim, rt.study.lateral.integer(sim), pitch);
    }
    if rt.refs.paused.integer(sim) != 0 {
        return;
    }
    if !(dt > 0. && dt <= 0.2) {
        rt.instruments.level.cancel();
        return;
    }
    // Once a pilot selects ALT, the normal altitude-critical protection
    // applies. The remaining roll reference is not a pitch LVL request.
    if (!tracking || rt.instruments.level.pitch_active()) && stall(rt) {
        rt.instruments.disconnect.interlock.level_stall = true;
        rt.instruments.level.cancel();
        return;
    }
    if !tracking {
        rt.instruments.level.update(sim, pitch, rt.flight.fpm, dt);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        instruments::{disconnect, minimum::tests::tracking},
        sim::fake::FakeSim,
    };
    use std::rc::Rc;

    fn fixture() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.eis.sensors.attitude[0] = true;
        rt.electrics.model.fed[Breaker::Stall.index()] = true;
        rt.cas.stall.bind(&*sim);
        rt.study.lateral.bind(&*sim);
        rt.study.pitchmode.bind(&*sim);
        rt.instruments.disconnect.acknowledgements_bound = true;
        rt.instruments.level.bind(&*sim);
        rt.refs.vertical.bind(&*sim);
        rt.refs.paused.bind(&*sim);
        rt.refs.replay.bind(&*sim);
        rt.flight.fpm = -482.;
        let l = &rt.instruments.level;
        sim.set_int(rt.study.pitchmode.name, 0, 3);
        sim.set_int(l.roll.name, 0, 2);
        sim.set_float(l.pitch.name, 0, 1.);
        sim.set_int(l.armed.name, 0, 1);
        sim.set_int(l.altitude.name, 0, 1);
        sim.set_float(l.rate.name, 0, -500.);
        assert!(applies(&rt));
        (rt, sim)
    }

    fn key(rt: &mut Runtime) -> bool {
        let index = disconnect::SWITCHES
            .iter()
            .position(|(k, _)| *k == KEY)
            .unwrap();
        let consumed = disconnect::consume(rt, index, true, false);
        assert_eq!(disconnect::consume(rt, index, false, false), consumed);
        assert_eq!(disconnect::consume(rt, index, false, true), consumed);
        consumed
    }

    fn select(rt: &mut Runtime, sim: &FakeSim) {
        assert!(!key(rt));
        step(rt, 0.02);
        assert_eq!(&*sim.pressed.borrow(), &[VS]);
        sim.set_int(rt.study.pitchmode.name, 0, 4);
        sim.set_int(rt.instruments.level.vs.name, 0, 2);
        step(rt, 0.02);
        assert_eq!(rt.instruments.level.rate.scalar(sim), 0.);
        assert!(!rt.instruments.level.active());
        step(rt, 0.02);
        assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
        let l = &rt.instruments.level;
        sim.set_int(l.armed.name, 0, 0);
        sim.set_int(l.altitude.name, 0, 0);
        step(rt, 0.02);
        assert!(rt.instruments.level.active());
    }

    #[test]
    fn pilot_vs_from_level_keeps_the_reference_on_the_other_axis() {
        for (cmd, fpm, rate) in [
            ("sim/GPS/g1000n1_vs", -4., 0.),
            ("sim/GPS/g1000n3_vs", -462., -500.),
            (VS, 261., 300.),
            (VS, -3430., -3000.),
            (VS, 1520., 1500.),
        ] {
            for heading in [false, true] {
                let (mut rt, sim) = fixture();
                select(&mut rt, &sim);
                if heading {
                    sim.set_int(rt.study.lateral.name, 0, 1);
                    step(&mut rt, 0.02);
                }
                sim.set_float(rt.refs.vertical.name, 0, fpm);
                sim.pressed.borrow_mut().clear();
                let prior = sim.value(rt.instruments.level.rate.name).writes;
                assert!(select_vs(&mut rt, cmd, true, false));
                for _ in 0..5 {
                    assert!(select_vs(&mut rt, cmd, false, false));
                    step(&mut rt, 0.02);
                }
                assert!(select_vs(&mut rt, cmd, false, true));
                assert!(!select_vs(&mut rt, cmd, true, false));
                assert!(!select_vs(&mut rt, cmd, false, true));
                let l = &rt.instruments.level;
                assert_eq!(l.transfers, 1);
                assert_eq!(l.roll_active(), !heading);
                assert!(!l.pitch_active());
                assert_eq!(l.rate.scalar(&*sim), rate);
                assert_eq!(sim.value(l.rate.name).writes, prior + u32::from(rate != 0.));
                assert_eq!(sim.pressed.borrow().as_slice(), [ARM]);
                for r in [
                    rt.study.servos,
                    rt.study.director,
                    rt.study.pitchmode,
                    l.bank,
                    l.armed,
                ] {
                    assert_eq!(sim.value(r.name).writes, 0);
                }
            }
        }
    }

    #[test]
    fn pass_through_an_ordinary_vs_press_a_conflict_or_a_changed_dial() {
        for case in 0..15 {
            let (mut rt, sim) = fixture();
            if case != 0 {
                select(&mut rt, &sim);
            }
            sim.pressed.borrow_mut().clear();
            let l = &rt.instruments.level;
            match case {
                0 => (),
                1 => sim.set_int(rt.study.servos.name, 0, 0),
                2 => sim.set_int(rt.study.pitchmode.name, 0, 6),
                3 => sim.set_int(rt.refs.replay.name, 0, 1),
                4 => sim.set_int(rt.refs.paused.name, 0, 1),
                5 => sim.set_int(rt.cas.stall.name, 0, 1),
                6 => sim.set_int("sim/operation/override/override_autopilot", 0, 1),
                7 => sim.set_float(l.rate.name, 0, 200.),
                8 => sim.set_int(l.approach.name, 0, 1),
                9 => sim.set_int(l.armed.name, 0, 1),
                10 => sim.set_int(l.vs.name, 0, 0),
                11 => sim.with(l.rate.name, |v| v.writable = false),
                12 => sim.set_float(rt.refs.vertical.name, 0, f32::NAN),
                13 => rt.eis.sensors.air[0] = false,
                _ => rt.eis.sensors.attitude[0] = false,
            }
            let prior = sim.value(l.rate.name).writes;
            assert!(!select_vs(&mut rt, VS, true, false), "{case}");
            assert!(!select_vs(&mut rt, VS, false, true));
            assert!(sim.pressed.borrow().is_empty());
            assert_eq!(sim.value(rt.instruments.level.rate.name).writes, prior);
            assert_eq!(rt.instruments.level.transfers, 0);
        }
    }

    #[test]
    fn an_armed_lateral_mode_is_not_a_capture_during_vs_transfer() {
        let (mut rt, sim) = fixture();
        select(&mut rt, &sim);
        sim.set_int(rt.instruments.level.hnav.name, 0, 1);
        assert!(select_vs(&mut rt, VS, true, false));
        assert!(select_vs(&mut rt, VS, false, true));
        step(&mut rt, 0.02);
        assert!(rt.instruments.level.roll_active());
        assert!(!rt.instruments.level.pitch_active());
        sim.set_int(rt.study.lateral.name, 0, 2);
        step(&mut rt, 0.02);
        assert!(!rt.instruments.level.tracking());
    }

    #[test]
    fn do_not_disarm_a_preexisting_altitude_arm_or_recapture_pitch() {
        let (mut rt, sim) = fixture();
        select(&mut rt, &sim);
        let l = &rt.instruments.level;
        sim.set_int(l.armed.name, 0, 1);
        sim.set_int(l.altitude.name, 0, 1);
        sim.pressed.borrow_mut().clear();
        assert!(!select_vs(&mut rt, "sim/autopilot/heading", true, false));
        assert!(select_vs(&mut rt, VS, true, false));
        step(&mut rt, 0.05);
        assert!(!rt.instruments.level.pitch_active());
        assert!(rt.instruments.level.roll_active());
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn only_a_confirmed_pilot_selection_can_show_level() {
        let (mut rt, sim) = fixture();
        for _ in 0..12 {
            step(&mut rt, 0.05);
        }
        assert!(sim.pressed.borrow().is_empty());
        select(&mut rt, &sim);
        for _ in 0..120 {
            step(&mut rt, 0.05);
        }
        assert_eq!(rt.instruments.level.activations, 1);
        assert_eq!(sim.value(rt.instruments.level.rate.name).writes, 1);
        assert!(rt.instruments.level.active());
        sim.set_float(rt.instruments.level.rate.name, 0, 100.);
        step(&mut rt, 0.05);
        assert!(!rt.instruments.level.active());
        assert_eq!(rt.instruments.level.rate.scalar(&*sim), 100.);
        assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
        for r in [
            rt.study.servos,
            rt.study.director,
            rt.study.lateral,
            rt.study.pitchmode,
        ] {
            assert_eq!(sim.value(r.name).writes, 0);
        }
    }

    #[test]
    fn a_new_lateral_mode_keeps_zero_rate_until_a_vertical_selection() {
        let (mut rt, sim) = fixture();
        select(&mut rt, &sim);
        sim.set_int(rt.study.lateral.name, 0, 1);
        sim.set_int(rt.instruments.level.roll.name, 0, 0);
        for _ in 0..120 {
            step(&mut rt, 0.05);
        }
        let l = &mut rt.instruments.level;
        assert_eq!(l.state, Phase::PitchOnly);
        assert!(!l.active() && !l.roll_active() && l.pitch_active());
        l.pilot_input();
        sim.set_int(rt.study.lateral.name, 0, 0);
        sim.set_int(l.roll.name, 0, 2);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.level.state, Phase::PitchOnly);
        sim.set_float(rt.instruments.level.rate.name, 0, -200.);
        step(&mut rt, 0.05);
        sim.set_float(rt.instruments.level.rate.name, 0, 0.);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.level.state, Phase::Off);
        assert_eq!(rt.instruments.level.activations, 1);
        assert_eq!(sim.value(rt.instruments.level.rate.name).writes, 1);
        assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
    }

    #[test]
    fn a_new_vertical_mode_keeps_wings_level_without_hiding_the_new_pitch_mode() {
        for mode in [3, 4, 5, 6] {
            let (mut rt, sim) = fixture();
            select(&mut rt, &sim);
            rt.instruments.level.pilot_input();
            sim.set_int(rt.study.pitchmode.name, 0, mode);
            sim.set_float(rt.instruments.level.rate.name, 0, 100.);
            for _ in 0..120 {
                step(&mut rt, 0.05);
            }
            let l = &rt.instruments.level;
            assert_eq!(l.state, Phase::RollOnly);
            assert!(!l.active() && l.roll_active() && !l.pitch_active());
            sim.set_int(rt.study.pitchmode.name, 0, 4);
            sim.set_float(l.rate.name, 0, 0.);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.level.state, Phase::RollOnly);
            sim.set_float(rt.instruments.level.bank.name, 0, 5.);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.level.state, Phase::Off);
            assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
        }
    }

    #[test]
    fn arming_does_not_replace_active_level_guidance_but_capture_does() {
        let (mut rt, sim) = fixture();
        select(&mut rt, &sim);
        let l = &rt.instruments.level;
        for r in [l.hnav, l.approach, l.glideslope, l.armed, l.altitude] {
            sim.set_int(r.name, 0, 1);
        }
        step(&mut rt, 0.05);
        assert!(rt.instruments.level.active());
        sim.set_int(rt.study.lateral.name, 0, 2);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.level.state, Phase::PitchOnly);
        sim.set_int(rt.instruments.level.glideslope.name, 0, 2);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.level.state, Phase::Off);
        assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
    }

    #[test]
    fn stall_follows_the_active_pitch_mode_and_disconnect_clears_either_axis() {
        for heading in [false, true] {
            for loss in 0..4 {
                let (mut rt, sim) = fixture();
                select(&mut rt, &sim);
                if heading {
                    sim.set_int(rt.study.lateral.name, 0, 1);
                } else {
                    sim.set_int(rt.study.pitchmode.name, 0, 6);
                }
                step(&mut rt, 0.05);
                assert!(rt.instruments.level.tracking());
                match loss {
                    0 => sim.set_int(rt.cas.stall.name, 0, 1),
                    1 => sim.set_int(rt.study.servos.name, 0, 0),
                    2 => sim.set_int(rt.refs.replay.name, 0, 1),
                    _ => rt.eis.sensors.attitude[0] = false,
                }
                step(&mut rt, 0.05);
                assert_eq!(
                    rt.instruments.disconnect.interlock.level_stall,
                    loss == 0 && heading
                );
                assert_eq!(rt.instruments.level.tracking(), loss == 0 && !heading);
                assert_eq!(&*sim.pressed.borrow(), &[VS, ARM]);
            }
        }
    }

    #[test]
    fn cancel_a_conflicting_request_without_any_late_action() {
        for case in 0..11 {
            let (mut rt, sim) = fixture();
            assert!(!key(&mut rt));
            let l = &rt.instruments.level;
            match case {
                0 => sim.set_int(rt.study.lateral.name, 0, 1),
                1 => sim.set_int(rt.study.servos.name, 0, 0),
                2 => sim.set_int(rt.study.director.name, 0, 1),
                3 => sim.set_int(rt.refs.replay.name, 0, 1),
                4 => sim.set_int("sim/operation/override/override_autopilot", 0, 1),
                5 => sim.set_int(l.hnav.name, 0, 1),
                6 => sim.set_float(l.pitch.name, 0, 1.5),
                7 => sim.set_int(l.approach.name, 0, 1),
                8 => sim.set_float(l.bank.name, 0, 7.),
                9 => sim.set_int(rt.refs.on_ground.name, 0, 1),
                _ => rt.eis.sensors.attitude[0] = false,
            }
            step(&mut rt, 0.02);
            assert!(sim.pressed.borrow().is_empty(), "case {case}");
            assert_eq!(rt.instruments.level.state, Phase::Off);
        }
        let (mut rt, sim) = fixture();
        assert!(!key(&mut rt));
        step(&mut rt, 0.02);
        sim.set_int(rt.study.pitchmode.name, 0, 4);
        sim.set_int(rt.instruments.level.vs.name, 0, 2);
        sim.set_float(rt.instruments.level.rate.name, 0, 300.);
        for _ in 0..20 {
            step(&mut rt, 0.05);
        }
        assert_eq!(sim.value(rt.instruments.level.rate.name).writes, 0);
        assert!(!rt.instruments.level.active());
        assert_eq!(&*sim.pressed.borrow(), &[VS]);
    }

    #[test]
    fn one_vertical_request_even_if_ignored_or_interrupted() {
        for user in [false, true] {
            let (mut rt, sim) = fixture();
            assert!(!key(&mut rt));
            for _ in 0..3 {
                step(&mut rt, 0.025);
            }
            if user {
                rt.instruments.level.pilot_input();
                sim.set_int(rt.study.pitchmode.name, 0, 4);
                sim.set_int(rt.instruments.level.vs.name, 0, 2);
            }
            for _ in 0..14 {
                step(&mut rt, 0.025);
            }
            assert_eq!(&*sim.pressed.borrow(), &[VS]);
            assert_eq!(sim.value(rt.instruments.level.rate.name).writes, 0);
            assert_eq!(rt.instruments.level.state, Phase::Off);
        }
    }

    #[test]
    fn stall_inhibits_a_fresh_request_and_releases_an_engaged_level_mode() {
        let (mut rt, sim) = fixture();
        sim.set_int(rt.cas.stall.name, 0, 1);
        assert!(key(&mut rt));
        assert_eq!(rt.instruments.level.blocked, 1);
        assert!(sim.pressed.borrow().is_empty());
        sim.set_int(rt.cas.stall.name, 0, 0);
        select(&mut rt, &sim);
        sim.set_int(rt.cas.stall.name, 0, 1);
        step(&mut rt, 0.02);
        assert!(!rt.instruments.level.active());
        assert!(rt.instruments.disconnect.interlock.level_stall);
        for _ in 0..4 {
            disconnect::step(&mut rt, 0.02);
        }
        assert_eq!(
            &*sim.pressed.borrow(),
            &[VS, ARM, "sim/autopilot/fdir_servos_down_one"]
        );
    }
}
