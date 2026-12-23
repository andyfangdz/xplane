//! Captured pilot NAV1 ILS, Perspective+ Pilot's Guide pages 412, 413,
//! 429 and 431. X-Plane drops *both* axes even with a valid localizer
//! after an isolated GS failure. Give NAV one opportunity to retain it.
//! Observe a confirmed native return to PIT first. No reference writes,
//! F/D or servo engagement, retries, radio tuning or approach selection.
use crate::{
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};

const NAV: &str = "sim/GPS/g1000n1_nav";
const ARM: &str = "sim/autopilot/altitude_arm";

#[derive(Clone, Copy)]
pub(crate) enum Axis {
    Roll,
    Pitch,
    Both,
}

use Axis::{Both, Pitch, Roll};

// Observe the pilot's controls. This logic passes all keys on to the
// LVL handler or the host. Additional buttons
// already observed by disconnect and vertical are handled at their hooks.
pub(crate) const KEYS: &[(&str, Axis)] = &[
    (NAV, Roll),
    ("sim/GPS/g1000n3_nav", Roll),
    ("sim/GPS/g1000n1_hdg", Roll),
    ("sim/GPS/g1000n3_hdg", Roll),
    ("sim/GPS/g1000n1_bc", Roll),
    ("sim/GPS/g1000n3_bc", Roll),
    ("sim/autopilot/heading", Roll),
    ("sim/autopilot/heading_hold", Roll),
    ("sim/autopilot/wing_leveler", Roll),
    ("sim/autopilot/NAV", Roll),
    ("sim/autopilot/hdg_nav", Roll),
    ("sim/autopilot/back_course", Roll),
    ("sim/GPS/g1000n1_alt", Pitch),
    ("sim/GPS/g1000n3_alt", Pitch),
    ("sim/GPS/g1000n1_vs", Pitch),
    ("sim/GPS/g1000n3_vs", Pitch),
    ("sim/GPS/g1000n1_vnv", Pitch),
    ("sim/GPS/g1000n3_vnv", Pitch),
    ("sim/autopilot/vertical_speed", Pitch),
    ("sim/autopilot/altitude_hold", Pitch),
    (ARM, Pitch),
    ("sim/autopilot/alt_vs", Pitch),
    ("sim/autopilot/vnav", Pitch),
    ("sim/autopilot/pitch_sync", Pitch),
    ("sim/GPS/g1000n1_apr", Both),
    ("sim/GPS/g1000n3_apr", Both),
    ("sim/GPS/g1000n1_fd", Both),
    ("sim/GPS/g1000n3_fd", Both),
    ("sim/autopilot/approach", Both),
    ("sim/autopilot/attitude", Both),
    ("sim/autopilot/take_off_go_around", Both),
];

#[derive(Clone, Copy, Debug, PartialEq)]
struct Beam {
    freq: i32,
    crs: f32,
    id: [u8; 8],
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Cause {
    Slope,
    Station,
    Receiver,
    Source,
}

#[derive(Clone, Copy, Debug, Default)]
enum Status {
    #[default]
    Idle,
    On(Beam, f64),
    // Briefly allow the failure selector, flags and mode state to arrive
    // on adjacent frames. Never carry a selection across a repair.
    Loss(Beam, Cause, f64),
    Requested(Beam, Cause, f64),
}

#[derive(Clone, Debug)]
pub(crate) struct Approach {
    nav: Handle,
    arm: Handle,
    ident: Ref,
    freq: Ref,
    crs: Ref,
    obs: Ref,
    flags: [Ref; 2],
    needles: [Ref; 2],
    gs_flags: [Ref; 2],
    slope: Ref,
    locator: Ref,
    receiver: Ref,
    hnav: Ref,
    roll: Ref,
    pitch: Ref,
    bank: Ref,
    armed: Ref,
    altitude: Ref,
    selected: Ref,
    indicated: Ref,
    guards: [Ref; 5],
    bound: bool,
    pub(crate) watched: bool,
    status: Status,
    pub loc_flash: f64,
    pub gs_flash: f64,
    pub retained: u32,
    pub arms: u32,
    pub blocked: u32,
}

impl Default for Approach {
    fn default() -> Self {
        Self {
            nav: Handle::NULL,
            arm: Handle::NULL,
            ident: Ref::new("sim/cockpit2/radios/indicators/nav1_nav_id"),
            freq: Ref::new("sim/cockpit2/radios/actuators/nav1_frequency_hz"),
            crs: Ref::new("sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot"),
            obs: Ref::new("sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot"),
            flags: [
                "sim/cockpit2/radios/indicators/nav1_flag_from_to_pilot",
                "sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot",
            ]
            .map(Ref::new),
            needles: [
                "sim/cockpit2/radios/indicators/nav1_hdef_dots_pilot",
                "sim/cockpit2/radios/indicators/hsi_hdef_dots_pilot",
            ]
            .map(Ref::new),
            gs_flags: [
                "sim/cockpit2/radios/indicators/nav1_flag_glideslope_mech",
                "sim/cockpit2/radios/indicators/hsi_flag_glideslope_pilot_mech",
            ]
            .map(Ref::new),
            slope: Ref::new("sim/operation/failures/rel_gls"),
            locator: Ref::new("sim/operation/failures/rel_loc"),
            receiver: Ref::new("sim/operation/failures/rel_nav1"),
            hnav: Ref::new("sim/cockpit2/autopilot/hnav_armed"),
            roll: Ref::new("sim/cockpit2/autopilot/roll_status"),
            pitch: Ref::new("sim/cockpit2/autopilot/pitch_status"),
            bank: Ref::new("sim/flightmodel/position/phi"),
            armed: Ref::new("sim/cockpit2/autopilot/altitude_hold_armed"),
            altitude: Ref::new("sim/cockpit2/autopilot/altitude_hold_status"),
            selected: Ref::new("sim/cockpit2/autopilot/altitude_dial_ft"),
            indicated: Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_pilot"),
            guards: [
                "sim/operation/override/override_navneedles",
                "sim/operation/override/override_nav1_needles",
                "sim/operation/override/override_pitch_trim",
                "sim/operation/override/override_roll_trim",
                "sim/operation/failures/rel_ss_alt",
            ]
            .map(Ref::new),
            bound: false,
            watched: false,
            status: Status::Idle,
            loc_flash: 0.,
            gs_flash: 0.,
            retained: 0,
            arms: 0,
            blocked: 0,
        }
    }
}

impl Approach {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.nav = sim.find_command(NAV);
        self.arm = sim.find_command(ARM);
        self.bound = !self.nav.is_null()
            && !self.arm.is_null()
            && [
                &mut self.ident,
                &mut self.freq,
                &mut self.crs,
                &mut self.obs,
                &mut self.hnav,
                &mut self.slope,
                &mut self.locator,
                &mut self.receiver,
                &mut self.roll,
                &mut self.pitch,
                &mut self.bank,
                &mut self.armed,
                &mut self.altitude,
                &mut self.selected,
                &mut self.indicated,
            ]
            .into_iter()
            .chain(&mut self.flags)
            .chain(&mut self.needles)
            .chain(&mut self.gs_flags)
            .chain(&mut self.guards)
            .all(|r| r.bind(sim));
    }

    pub(super) fn reset(&mut self) {
        self.input(Both);
        self.retained = 0;
        self.arms = 0;
        self.blocked = 0;
    }

    pub(crate) fn input(&mut self, axis: Axis) {
        self.status = Status::Idle;
        if matches!(axis, Roll | Both) {
            self.loc_flash = 0.;
        }
        if matches!(axis, Pitch | Both) {
            self.gs_flash = 0.;
        }
    }

    fn beam(&self, sim: &dyn Sim) -> Option<Beam> {
        let freq = self.freq.integer(sim);
        let crs = self.crs.scalar(sim);
        let mut id = [0; 8];
        // Localizer channels have an odd tenths digit. Accept only
        // a complete identifier and a stable near-centered front course.
        let [loc, hsi] = self.needles.map(|r| r.scalar(sim));
        if !(10810..=11195).contains(&freq)
            || freq % 5 != 0
            || (freq / 10) % 2 != 1
            || !(0. ..=360.).contains(&crs)
            || !(-0.1..=0.1).contains(&(crs - self.obs.scalar(sim)))
            || !self.flags.iter().all(|r| r.integer(sim) == 1)
            || !(loc.abs() < 0.6 && hsi.abs() < 0.6 && (loc - hsi).abs() < 0.1)
            || sim.get_b(self.ident.handle, 0, &mut id) < 3
        {
            return None;
        }
        let end = id.iter().position(|&c| c == 0)?;
        if end < 3
            || !id[..end]
                .iter()
                .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
        {
            return None;
        }
        id[end..].fill(0);
        Some(Beam { freq, crs, id })
    }

    fn cause(&self, sim: &dyn Sim, source: i32) -> Option<Cause> {
        match (
            source,
            self.slope.integer(sim),
            self.locator.integer(sim),
            self.receiver.integer(sim),
        ) {
            (0, 6, 0, 0) => Some(Cause::Slope),
            (0, 0, 6, 0) => Some(Cause::Station),
            (0, 0, 0, 6) => Some(Cause::Receiver),
            (2, 0, 0, 0) => Some(Cause::Source),
            _ => None,
        }
    }

    fn affected(&self, sim: &dyn Sim, beam: Beam, why: Cause) -> bool {
        if self.freq.integer(sim) != beam.freq || self.crs.scalar(sim) != beam.crs {
            return false;
        }
        match why {
            Cause::Slope => {
                self.gs_flags.iter().all(|r| r.integer(sim) == 1) && self.beam(sim) == Some(beam)
            }
            Cause::Station | Cause::Receiver => self.flags.iter().all(|r| r.integer(sim) == 0),
            Cause::Source => self.flags[0].integer(sim) == 1,
        }
    }

    fn arm_possible(&self, sim: &dyn Sim) -> bool {
        let selected = self.selected.scalar(sim);
        let indicated = self.indicated.scalar(sim);
        self.armed.integer(sim) == 0
            && self.altitude.integer(sim) == 0
            && (-1000. ..=17500.).contains(&selected)
            && (-1500. ..=17500.).contains(&indicated)
            && (selected - indicated).abs() >= 400.
    }

    pub(crate) fn paused(&mut self) {
        self.status = Status::Idle;
    }

    pub(crate) fn tracking(&self) -> bool {
        matches!(self.status, Status::On(_, t) if t >= 2.)
    }
}

fn permitted(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let a = &rt.instruments.approach;
    let d = &rt.instruments.disconnect;
    let s = &rt.study;
    a.bound
        && a.watched
        && rt.flight.enabled != 0.
        && rt.flight.matched != 0.
        && rt.eis.registered != 0.
        && rt.eis.selected != 0.
        && rt.cas.display.iter().any(|&live| live)
        && rt.eis.sensors.attitude[0]
        && [
            s.source,
            s.lateral,
            s.nav,
            s.pitchmode,
            s.approach,
            s.gs,
            s.path,
            rt.refs.on_ground,
            rt.refs.replay,
            rt.refs.paused,
            rt.cas.stall,
        ]
        .iter()
        .all(Ref::bound)
        && [
            s.path,
            rt.refs.on_ground,
            rt.refs.replay,
            rt.refs.paused,
            rt.cas.stall,
        ]
        .iter()
        .all(|r| r.integer(sim) == 0)
        && super::minimum::coupled(rt)
        && rt.instruments.navigation.free(sim)
        && d.equipment(sim) == 0
        && d.interlock.available(sim)
        && !d.interlock.roll_trim
        && !d.interlock.level_stall
        && d.monitor.cause == 0
        && rt.instruments.protection.state() == 0
        && a.guards.iter().all(|r| r.integer(sim) == 0)
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let s = &rt.study;
    if !s.approach.bound() || !s.gs.bound() || !s.pitchmode.bound() {
        rt.instruments.approach.input(Both);
        return;
    }
    let apr = s.approach.integer(sim);
    let gs = s.gs.integer(sim);
    let active = apr == 2 && gs == 2 && s.pitchmode.integer(sim) == 8;
    let a = &rt.instruments.approach;
    if !active && matches!(a.status, Status::Idle) && a.loc_flash == 0. && a.gs_flash == 0. {
        return;
    }
    if !(dt > 0. && dt <= 0.25 && permitted(rt)) {
        rt.instruments.approach.input(Both);
        return;
    }

    let a = &mut rt.instruments.approach;
    let source = s.source.integer(sim);
    let loc = s.lateral.integer(sim) == 2 && s.nav.integer(sim) == 2;
    let roll = s.lateral.integer(sim) == 0
        && s.nav.integer(sim) == 0
        && a.roll.integer(sim) == 2
        && a.hnav.integer(sim) == 0;
    let pit = s.pitchmode.integer(sim) == 3 && a.pitch.integer(sim) == 2 && gs == 0;
    a.loc_flash = if roll { (a.loc_flash - dt).max(0.) } else { 0. };
    a.gs_flash = if pit { (a.gs_flash - dt).max(0.) } else { 0. };
    let previous = std::mem::take(&mut a.status);
    if active
        && loc
        && source == 0
        && [a.slope, a.locator, a.receiver]
            .iter()
            .all(|r| r.integer(sim) == 0)
        && a.gs_flags.iter().all(|r| r.integer(sim) == 0)
    {
        if let Some(beam) = a.beam(sim) {
            let t = match previous {
                Status::On(same, t) if same == beam => t,
                _ => 0.,
            };
            a.status = Status::On(beam, (t + dt).min(2.));
        }
        return;
    }
    let Some(why) = a.cause(sim, source) else {
        return;
    };
    let (beam, elapsed) = match previous {
        Status::On(beam, t) if t >= 2. => (beam, 0.),
        Status::Loss(beam, prior, time) if prior == why => (beam, time + dt),
        Status::Requested(beam, prior, time) if prior == why => {
            if pit && apr == 0 && a.affected(sim, beam, why) {
                if why == Cause::Slope && loc {
                    a.retained += 1;
                    return;
                }
                if why != Cause::Slope
                    && roll
                    && a.armed.integer(sim) == 1
                    && a.altitude.integer(sim) == 1
                {
                    a.arms += 1;
                    return;
                }
                if time + dt < 0.65 {
                    a.status = Status::Requested(beam, why, time + dt);
                    return;
                }
            }
            a.blocked += 1;
            return;
        }
        _ => return,
    };

    if elapsed > 0.36
        || !(-7. ..=7.).contains(&a.bank.scalar(sim))
        || !(roll || loc && (why == Cause::Slope || active))
        || !(pit || active)
    {
        a.blocked += 1;
        return;
    }
    // Wait at least one frame and check both guidance channels.
    if elapsed < 0.045 || !pit || apr != 0 || !a.affected(sim, beam, why) {
        a.status = Status::Loss(beam, why, elapsed);
        return;
    }
    if why != Cause::Source {
        a.gs_flash = 10.;
        if why != Cause::Slope {
            a.loc_flash = 10.;
        }
    }
    if why == Cause::Slope {
        if roll && a.armed.integer(sim) == 1 && a.altitude.integer(sim) == 1 {
            a.status = Status::Requested(beam, why, 0.);
            sim.command_once(a.nav);
        }
    } else if roll && a.arm_possible(sim) {
        a.status = Status::Requested(beam, why, 0.);
        sim.command_once(a.arm);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sim::fake::FakeSim;
    use std::rc::Rc;

    fn approach() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = super::super::minimum::tests::tracking();
        rt.eis.sensors.attitude = [true; 2];
        rt.instruments.navigation.bind(&*sim);
        let s = &mut rt.study;
        for r in [
            &mut s.lateral,
            &mut s.pitchmode,
            &mut s.nav,
            &mut s.approach,
            &mut s.gs,
            &mut s.path,
            &mut s.source,
            &mut rt.refs.on_ground,
            &mut rt.refs.replay,
            &mut rt.refs.paused,
            &mut rt.cas.stall,
        ] {
            assert!(r.bind(&*sim));
        }
        let a = &mut rt.instruments.approach;
        a.bind(&*sim);
        a.watched = true;
        for r in [s.lateral, s.nav, s.approach, s.gs, a.flags[0], a.flags[1]] {
            sim.set_int(r.name, 0, if r.name.contains("flag") { 1 } else { 2 });
        }
        sim.set_int(s.pitchmode.name, 0, 8);
        sim.set_int(a.freq.name, 0, 11170);
        for r in [a.obs, a.crs] {
            sim.set_float(r.name, 0, 71.);
        }
        sim.set_float(a.indicated.name, 0, 1850.);
        sim.set_float(a.selected.name, 0, 3000.);
        sim.with(a.ident.name, |v| v.b = b"ITST\0".to_vec());
        assert!(permitted(&rt));
        for _ in 0..45 {
            step(&mut rt, 0.05);
        }
        assert!(rt.instruments.approach.tracking());
        assert!(sim.pressed.borrow().is_empty());
        (rt, sim)
    }

    fn loss(rt: &Runtime, sim: &FakeSim, why: Cause) {
        let s = &rt.study;
        let a = &rt.instruments.approach;
        for r in [s.lateral, s.nav, s.approach, s.gs] {
            sim.set_int(r.name, 0, 0);
        }
        sim.set_int(s.pitchmode.name, 0, 3);
        sim.set_int(a.roll.name, 0, 2);
        sim.set_int(a.pitch.name, 0, 2);
        match why {
            Cause::Slope => {
                sim.set_int(a.slope.name, 0, 6);
                for r in [a.gs_flags[0], a.gs_flags[1], a.armed, a.altitude] {
                    sim.set_int(r.name, 0, 1);
                }
            }
            Cause::Station | Cause::Receiver => {
                let r = if why == Cause::Station {
                    a.locator
                } else {
                    a.receiver
                };
                sim.set_int(r.name, 0, 6);
                for r in a.flags {
                    sim.set_int(r.name, 0, 0);
                }
                sim.with(a.ident.name, |v| v.b.clear());
            }
            Cause::Source => {
                sim.set_int(s.source.name, 0, 2);
            }
        }
    }

    fn advance(rt: &mut Runtime, n: usize) {
        for _ in 0..n {
            step(rt, 0.05);
        }
    }

    #[test]
    fn only_an_identical_live_beam_is_retained_and_only_once() {
        let (mut rt, sim) = approach();
        loss(&rt, &sim, Cause::Slope);
        advance(&mut rt, 1);
        assert!(sim.pressed.borrow().is_empty());
        advance(&mut rt, 2);
        assert_eq!(sim.pressed.borrow().as_slice(), [NAV]);
        assert_eq!(rt.instruments.approach.loc_flash, 0.);
        assert!(rt.instruments.approach.gs_flash > 9.);
        assert_eq!(rt.instruments.approach.retained, 0);
        for r in [rt.study.lateral, rt.study.nav] {
            sim.set_int(r.name, 0, 2);
        }
        sim.set_int(rt.instruments.approach.roll.name, 0, 0);
        advance(&mut rt, 10);
        assert_eq!(rt.instruments.approach.retained, 1);
        assert_eq!(rt.instruments.approach.blocked, 0);
        sim.set_int(rt.instruments.approach.slope.name, 0, 0);
        for r in rt.instruments.approach.gs_flags {
            sim.set_int(r.name, 0, 0);
        }
        advance(&mut rt, 198);
        assert_eq!(sim.pressed.borrow().as_slice(), [NAV]);
        assert_eq!(rt.instruments.approach.gs_flash, 0.);
        assert_eq!(sim.value(rt.instruments.approach.selected.name).writes, 0);
    }

    #[test]
    fn no_recapture_on_source_change_localizer_or_receiver_loss() {
        for why in [Cause::Station, Cause::Receiver, Cause::Source] {
            let (mut rt, sim) = approach();
            loss(&rt, &sim, why);
            advance(&mut rt, 3);
            assert_eq!(sim.pressed.borrow().as_slice(), [ARM]);
            let a = &rt.instruments.approach;
            assert_eq!(a.loc_flash > 9., why != Cause::Source);
            assert_eq!(a.gs_flash > 9., why != Cause::Source);
            for r in [a.armed, a.altitude] {
                sim.set_int(r.name, 0, 1);
            }
            advance(&mut rt, 3);
            assert_eq!(rt.instruments.approach.arms, 1);
            rt.instruments.approach.input(Roll);
            assert_eq!(rt.instruments.approach.loc_flash, 0.);
            assert_eq!(rt.instruments.approach.gs_flash > 9., why != Cause::Source);
            rt.instruments.approach.input(Pitch);
            assert_eq!(rt.instruments.approach.gs_flash, 0.);
            advance(&mut rt, 222);
            assert_eq!(sim.pressed.borrow().as_slice(), [ARM]);
        }
    }

    #[test]
    fn no_toggle_with_a_preexisting_arm_or_close_dial() {
        for case in 0..4 {
            let (mut rt, sim) = approach();
            loss(&rt, &sim, Cause::Station);
            let a = &rt.instruments.approach;
            match case {
                0 => sim.set_int(a.armed.name, 0, 1),
                1 => sim.set_int(a.altitude.name, 0, 1),
                2 => sim.set_float(a.selected.name, 0, 1900.),
                _ => sim.set_float(a.indicated.name, 0, f32::NAN),
            }
            advance(&mut rt, 40);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn prevent_delayed_commands_after_a_pilot_action_or_guard_change() {
        for case in 0..26 {
            let (mut rt, sim) = approach();
            loss(&rt, &sim, Cause::Slope);
            advance(&mut rt, 1);
            let a = &mut rt.instruments.approach;
            match case {
                0 => a.input(Roll),
                1 => a.input(Pitch),
                2 => a.input(Both),
                3 => a.paused(),
                4 => sim.set_int(a.freq.name, 0, 11150),
                5 => sim.with(a.ident.name, |v| v.b = b"TEST\0".to_vec()),
                6 => sim.set_float(a.crs.name, 0, 73.),
                7 => sim.set_float(a.obs.name, 0, f32::NAN),
                8 => sim.set_int(a.flags[1].name, 0, 0),
                9 => sim.set_int(a.gs_flags[0].name, 0, 0),
                10 => sim.set_float(a.needles[0].name, 0, 0.22),
                11 => sim.set_int(a.receiver.name, 0, 6),
                12 => sim.set_int(a.hnav.name, 0, 1),
                13 => sim.set_int(a.slope.name, 0, 0),
                14 => sim.set_int(rt.study.servos.name, 0, 0),
                15 => sim.set_int(rt.study.director.name, 0, 1),
                16 => sim.set_int(rt.refs.replay.name, 0, 1),
                17 => sim.set_int(rt.refs.on_ground.name, 0, 1),
                18 => rt.eis.sensors.attitude[0] = false,
                19 => rt.eis.sensors.air[0] = false,
                20 => sim.set_float(a.bank.name, 0, 12.),
                21 => sim.set_int("sim/operation/override/override_autopilot", 0, 1),
                22 => sim.set_int("sim/operation/failures/rel_servo_elev", 0, 6),
                23 => sim.set_int("sim/operation/override/override_planepath", 0, 1),
                24 => a.watched = false,
                _ => sim.set_int(rt.cas.stall.name, 0, 1),
            }
            advance(&mut rt, 30);
            assert!(sim.pressed.borrow().is_empty(), "case {case}");
        }
    }

    #[test]
    fn overrides_and_missing_references_cancel_an_event() {
        let (fixture, _) = approach();
        let a = &fixture.instruments.approach;
        for r in a.guards {
            let (mut rt, sim) = approach();
            loss(&rt, &sim, Cause::Slope);
            sim.set_int(r.name, 0, 1);
            advance(&mut rt, 1);
            sim.set_int(r.name, 0, 0);
            advance(&mut rt, 30);
            assert!(sim.pressed.borrow().is_empty());
        }
        for k in [
            NAV,
            ARM,
            a.gs_flags[0].name,
            a.obs.name,
            a.ident.name,
            a.flags[1].name,
        ] {
            let (mut rt, sim) = approach();
            sim.missing.borrow_mut().push(k.to_owned());
            rt.instruments.approach.bind(&*sim);
            loss(&rt, &sim, Cause::Slope);
            advance(&mut rt, 30);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn a_short_capture_a_surviving_loc_and_an_ignored_request() {
        for case in 0..4 {
            let (mut rt, sim) = approach();
            if case == 0 {
                rt.instruments.approach.input(Both);
                advance(&mut rt, 30);
            }
            loss(&rt, &sim, Cause::Slope);
            if case == 1 {
                for r in [rt.study.lateral, rt.study.nav] {
                    sim.set_int(r.name, 0, 2);
                }
                sim.set_int(rt.instruments.approach.roll.name, 0, 0);
            }
            if case == 2 {
                step(&mut rt, 0.5);
            }
            advance(&mut rt, 240);
            let n = usize::from(case == 3);
            assert_eq!(sim.pressed.borrow().len(), n);
            assert_eq!(rt.instruments.approach.blocked as usize, n);
            assert_eq!(rt.instruments.approach.retained, 0);
        }
    }
}
