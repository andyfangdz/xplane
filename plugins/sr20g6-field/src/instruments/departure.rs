//! SR20 AFMS 11934-S57 p. 22 (2647.N1 or later), Perspective+
//! 190-02183-03 pp. 431–433. On a new ground TO selection defer a
//! pilot HDG, NAV or FLC press until the upward crossing of 400 ft AGL. The native
//! command then samples live IAS. Never write flight modes or bar angles.
mod course;
use super::{approach::Axis, vertical};
use crate::{
    electrics,
    runtime::Runtime,
    sim::{Handle, Sim},
};
use sr20g6_core::{afcs::preflight::Phase, elec::Breaker};

const HDG: &str = "sim/GPS/g1000n1_hdg";
const FLC: &str = "sim/GPS/g1000n1_flc";
const FT: f32 = 0.3048;
const GATE: f32 = 400. * FT;

#[derive(Clone, Copy, Debug)]
struct Climb {
    last_m: f32,
    airborne: bool,
}

#[derive(Clone, Copy, Debug)]
enum Lateral {
    Heading,
    Course(course::Course),
}

#[derive(Clone, Debug)]
pub(crate) struct Departure {
    command: Handle,
    pending: Option<Climb>,
    flc: bool,
    receiver: course::Receiver,
    lateral_arm: Option<Lateral>,
    heading_command: Handle,
    pub(crate) heading_requests: u32,
    pub(crate) heading_aborted: u32,
    pub(crate) heading_agl_ft: f32,
    pub(crate) nav_requests: u32,
    pub(crate) nav_aborted: u32,
    pub(crate) invalid: u32,
    pub(crate) empty_nav: u32,
    pub(crate) nav_agl_ft: f32,
    // The controller may deliver a held button through ground release.
    // A blocked begin owns only the corresponding continue/end events.
    held: u16,
    pub(crate) watched: bool,
    pub(crate) requests: u32,
    pub(crate) aborted: u32,
    pub(crate) agl_ft: f32,
    pub(crate) kias: f32,
}

impl Default for Departure {
    fn default() -> Self {
        Self {
            command: Handle::NULL,
            pending: None,
            flc: false,
            receiver: Default::default(),
            lateral_arm: None,
            heading_command: Handle::NULL,
            heading_requests: 0,
            heading_aborted: 0,
            heading_agl_ft: 0.,
            nav_requests: 0,
            nav_aborted: 0,
            invalid: 0,
            empty_nav: 0,
            nav_agl_ft: 0.,
            held: 0,
            watched: false,
            requests: 0,
            aborted: 0,
            agl_ft: 0.,
            kias: 0.,
        }
    }
}

impl Departure {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.command = sim.find_command(FLC);
        self.heading_command = sim.find_command(HDG);
        self.receiver.bind(sim);
    }

    pub(super) fn reset(&mut self) {
        *self = Self {
            command: self.command,
            heading_command: self.heading_command,
            receiver: std::mem::take(&mut self.receiver),
            watched: self.watched,
            ..Self::default()
        };
    }

    pub(crate) fn armed(&self) -> bool {
        self.flc
    }

    pub(crate) fn lateral(&self) -> u8 {
        match self.lateral_arm {
            Some(Lateral::Course(c)) => c.kind as u8,
            _ => 0,
        }
    }

    pub(crate) fn heading(&self) -> bool {
        matches!(self.lateral_arm, Some(Lateral::Heading))
    }

    pub(crate) fn label(&self) -> Option<&'static str> {
        self.lateral_arm.map(|mode| match mode {
            Lateral::Heading => "HDG",
            Lateral::Course(c) => c.kind.label(),
        })
    }

    fn phase(&mut self, mask: u16, begin: bool, end: bool) -> Option<bool> {
        let held = self.held & mask != 0;
        if begin || end {
            self.held &= !mask;
        }
        (!begin).then_some(held)
    }

    fn selection(&mut self, h: f32) {
        self.pending = (self.flc || self.lateral_arm.is_some()).then_some(Climb {
            last_m: h,
            airborne: false,
        });
    }

    pub(crate) fn cancel(&mut self) {
        self.input(Axis::Both);
    }

    pub(crate) fn input(&mut self, axis: Axis) {
        if !matches!(axis, Axis::Pitch) {
            match self.lateral_arm.take() {
                Some(Lateral::Heading) => self.heading_aborted += 1,
                Some(Lateral::Course(_)) => self.nav_aborted += 1,
                None => (),
            }
        }
        if !matches!(axis, Axis::Roll) && std::mem::take(&mut self.flc) {
            self.aborted += 1;
        }
        if !self.flc && self.lateral_arm.is_none() {
            self.pending = None;
        }
    }
}

// A valid TO selection already checked the pilot side, native reference
// and both TO channels. Recheck flight ownership and each axis
// live, including between successive flight-loop samples.
fn available(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let w = &rt.instruments;
    let s = &rt.study;
    let fd = &w.disconnect;
    w.departure.watched
        && !w.departure.command.is_null()
        && w.preflight.test.phase == Phase::Ready
        && w.protection.state() == 0
        && rt.cas.display.iter().any(|&on| on)
        && electrics::fed(rt, Breaker::Keypads)
        && electrics::fed(rt, Breaker::ApServos)
        && vertical::can_sync(rt)
        && fd.monitor.cause == 0
        && [
            s.gs,
            s.lateral,
            s.approach,
            s.path,
            rt.refs.replay,
            rt.refs.paused,
            rt.refs.on_ground,
            rt.refs.vertical,
            rt.electrics.height_agl,
            rt.cas.stall,
        ]
        .iter()
        .all(|r| r.bound())
        && s.director.integer(sim) == 1
        && s.servos.integer(sim) == 0
        && [s.gs, s.approach, s.path, rt.cas.stall]
            .iter()
            .all(|r| r.integer(sim) == 0)
}

fn pitch(rt: &Runtime) -> bool {
    rt.instruments.takeoff_modes()[1] && rt.study.pitchmode.integer(&*rt.sim) == 10
}

fn roll(rt: &Runtime) -> bool {
    rt.instruments.takeoff_modes()[0] && rt.study.lateral.integer(&*rt.sim) == 10
}

fn ground(rt: &Runtime) -> Option<f32> {
    if !available(rt) || rt.refs.on_ground.integer(&*rt.sim) != 1 || rt.eis.in_air {
        return None;
    }
    let h = rt.electrics.height_agl.scalar(&*rt.sim);
    (-2. ..=8.).contains(&h).then_some(h)
}

pub(crate) fn select(rt: &mut Runtime, index: usize, begin: bool, end: bool) -> bool {
    let mask = match vertical::KEYS.get(index).copied() {
        Some(FLC) => 1,
        Some("sim/GPS/g1000n3_flc") => 2,
        Some("sim/autopilot/level_change") => 4,
        _ => return false,
    };
    if let Some(held) = rt.instruments.departure.phase(mask, begin, end) {
        return held;
    }
    let Some(h) = ground(rt).filter(|_| pitch(rt)) else {
        // A new airborne press is an immediate native mode change.
        rt.instruments.departure.input(Axis::Pitch);
        return false;
    };
    let dep = &mut rt.instruments.departure;
    dep.held |= mask;
    dep.flc = !dep.flc;
    dep.selection(h);
    true
}

// With HDG active, native NAV on an empty GPS can drop the director
// to yellow ROL. The trainer retains HDG. Guard only a confirmed blank
// course, outside approach or TO/GA, with no lateral capture or arm.
// This never commands a return to HDG or displaces a real NAV leg.
fn retain_heading(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let i = &rt.instruments;
    let s = &rt.study;
    i.departure.watched
        && i.departure.lateral_arm.is_none()
        && i.preflight.test.phase == Phase::Ready
        && i.protection.state() == 0
        && i.disconnect.monitor.cause == 0
        && i.takeoff_modes() == [false; 2]
        && electrics::fed(rt, Breaker::ApServos)
        && vertical::can_sync(rt)
        && super::lateral::heading_selected(rt)
        && i.navigation.free(sim)
        && [s.gs, s.approach, s.path, rt.cas.stall]
            .iter()
            .all(|r| r.bound() && r.integer(sim) == 0)
        && i.departure.receiver.empty_gps(rt)
}

pub(crate) fn control(rt: &mut Runtime, key: &str, axis: Axis, begin: bool, end: bool) -> bool {
    let (mask, heading) = match key {
        course::NAV => (8, false),
        "sim/GPS/g1000n3_nav" => (16, false),
        "sim/autopilot/NAV" => (32, false),
        HDG => (64, true),
        "sim/GPS/g1000n3_hdg" => (128, true),
        "sim/autopilot/heading" => (256, true),
        _ => {
            if begin {
                rt.instruments.departure.input(axis);
            }
            return false;
        }
    };
    if let Some(held) = rt.instruments.departure.phase(mask, begin, end) {
        return held;
    }
    if !heading && retain_heading(rt) {
        let dep = &mut rt.instruments.departure;
        dep.empty_nav += 1;
        dep.held |= mask;
        return true;
    }
    let dep = &rt.instruments.departure;
    let Some(h) = ground(rt)
        .filter(|_| roll(rt) && !dep.heading_command.is_null() && dep.receiver.available(rt))
    else {
        rt.instruments.departure.input(Axis::Roll);
        return false;
    };
    // A native HDG arm survives behind an overlaid GPS arm. At the gate
    // it can consume TO before the next sample. Keep exactly one selection
    // here and pass one command back to the native GDU on the crossing.
    let requested = if heading {
        Some(Lateral::Heading)
    } else {
        dep.receiver.selected(rt).map(Lateral::Course)
    };
    let dep = &mut rt.instruments.departure;
    dep.held |= mask;
    match (dep.lateral_arm, requested) {
        (Some(Lateral::Heading), Some(Lateral::Heading))
        | (Some(Lateral::Course(_)), Some(Lateral::Course(_)) | None) => {
            dep.lateral_arm = None;
        }
        (_, Some(mode)) => {
            dep.input(Axis::Roll);
            dep.lateral_arm = Some(mode);
        }
        (_, None) => {
            // An invalid NAV press cannot displace a valid HDG selection.
            dep.invalid += 1;
            return true;
        }
    }
    dep.selection(h);
    true
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let Some(mut climb) = rt.instruments.departure.pending else {
        return;
    };
    if !(dt > 0. && dt <= 0.25 && available(rt)) {
        rt.instruments.departure.cancel();
        return;
    }
    let sim = &*rt.sim;
    let h = rt.electrics.height_agl.scalar(sim);
    let ground = rt.refs.on_ground.integer(sim);
    // No catch-up after a change of flight, terrain discontinuity,
    // return to the ground or landing. A stopped aircraft on the runway
    // can wait indefinitely with the modes selected.
    if !(-2. ..=GATE + 20.).contains(&h)
        || (h - climb.last_m).abs() > 5. + 40. * dt as f32
        || !matches!(ground, 0 | 1)
        || (ground == 1 && (climb.airborne || h > 8.))
    {
        rt.instruments.departure.cancel();
        return;
    }
    if rt.instruments.departure.flc && !pitch(rt) {
        rt.instruments.departure.input(Axis::Pitch);
    }
    if let Some(mode) = rt.instruments.departure.lateral_arm {
        let receiver = &rt.instruments.departure.receiver;
        let valid = roll(rt)
            && match mode {
                Lateral::Heading => receiver.available(rt),
                Lateral::Course(c) => receiver.selected(rt) == Some(c),
            };
        if !valid {
            rt.instruments.departure.input(Axis::Roll);
        }
    }
    if rt.instruments.departure.pending.is_none() {
        return;
    }
    climb.airborne |= ground == 0 && h > 8.;
    if h < GATE {
        climb.last_m = h;
        rt.instruments.departure.pending = Some(climb);
        return;
    }
    let ias = rt.instruments.gauges[0].scalar(sim);
    let rate = rt.refs.vertical.scalar(sim);
    if !(ground == 0
        && climb.airborne
        && rt.eis.in_air
        && climb.last_m < GATE
        && (62. ..=201.).contains(&ias)
        && rate > 0.
        && rate <= 4000.)
    {
        rt.instruments.departure.cancel();
        return;
    }
    let dep = &mut rt.instruments.departure;
    dep.pending = None;
    if let Some(mode) = dep.lateral_arm.take() {
        let command = match mode {
            Lateral::Heading => {
                dep.heading_requests += 1;
                dep.heading_agl_ft = h / FT;
                dep.heading_command
            }
            Lateral::Course(leg) => {
                dep.nav_requests += 1;
                dep.nav_agl_ft = h / FT;
                dep.receiver.command(leg)
            }
        };
        sim.command_once(command);
    }
    if !rt.instruments.departure.flc {
        return;
    }
    // The first command must not have changed the second axis.
    if !available(rt) || !pitch(rt) {
        rt.instruments.departure.cancel();
        return;
    }
    let dep = &mut rt.instruments.departure;
    let command = dep.command;
    dep.flc = false;
    dep.agl_ft = h / FT;
    dep.kias = ias;
    dep.requests += 1;
    // The plugin is already inside its own callback. A nested command
    // will not re-enter the pre-key hook, so take the speed sample here.
    vertical::observe_flc(rt);
    rt.sim.command_once(command);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{instruments::minimum::tests::tracking, sim::fake::FakeSim};
    use std::rc::Rc;

    const BUG: &str = "sim/cockpit2/autopilot/airspeed_dial_kts";

    fn runway() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.eis.in_air = false;
        rt.eis.sensors.attitude[0] = true;
        for r in [
            &mut rt.refs.replay,
            &mut rt.refs.paused,
            &mut rt.refs.on_ground,
            &mut rt.electrics.height_agl,
            &mut rt.refs.vertical,
            &mut rt.cas.stall,
            &mut rt.study.gs,
            &mut rt.study.approach,
            &mut rt.study.path,
            &mut rt.study.lateral,
            &mut rt.study.pitchmode,
        ] {
            r.bind(&*sim);
        }
        rt.instruments.references.bind(&*sim);
        rt.instruments.preflight.test.phase = Phase::Ready;
        rt.instruments.departure.bind(&*sim);
        rt.instruments.departure.watched = true;
        rt.instruments.director.takeoff = [true; 2];
        for (r, value) in [
            (rt.refs.on_ground, 1),
            (rt.study.director, 1),
            (rt.study.servos, 0),
            (rt.study.pitchmode, 10),
            (rt.study.lateral, 10),
        ] {
            sim.set_int(r.name, 0, value);
        }
        sim.set_float(rt.electrics.height_agl.name, 0, 1.2);
        sim.set_float(rt.instruments.gauges[0].name, 0, 0.);
        sim.set_float(BUG, 0, 120.);
        sim.pressed.borrow_mut().clear();
        assert!(available(&rt));
        (rt, sim)
    }

    const HSI: &str = "sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot";
    const DEST: &str = "sim/cockpit/gps/destination_index";
    const GPS: &str = "sim/cockpit2/radios/indicators/gps_nav_id";

    fn to_gps() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = runway();
        for r in [
            &mut rt.study.source,
            &mut rt.study.nav,
            &mut rt.eis.gps_fromto,
            &mut rt.eis.gps_has_distance,
            &mut rt.eis.sequencing,
        ] {
            r.bind(&*sim);
        }
        rt.eis.gps_solution = 3.;
        sim.set_int(rt.study.source.name, 0, 2);
        sim.set_int(rt.eis.gps_fromto.name, 0, 1);
        sim.set_int(rt.eis.gps_has_distance.name, 0, 1);
        sim.set_int(rt.eis.sequencing.name, 0, 0);
        sim.set_int(HSI, 0, 1);
        sim.set_int(DEST, 0, 1234);
        sim.with(GPS, |v| v.b = b"TEST\0".to_vec());
        (rt, sim)
    }

    fn navigation(rt: &mut Runtime) {
        assert!(control(rt, course::NAV, Axis::Roll, true, false));
        assert!(control(rt, course::NAV, Axis::Roll, false, false));
        assert!(control(rt, course::NAV, Axis::Roll, false, true));
        assert!(!control(rt, course::NAV, Axis::Roll, false, true));
    }

    const HEADING: &str = "sim/cockpit2/autopilot/heading_status";
    const GPSS: &str = "sim/cockpit2/autopilot/gpss_status";

    fn blank_heading(coupled: bool) -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = to_gps();
        rt.instruments.director.takeoff = [false; 2];
        rt.instruments.lateral.bind(&*sim);
        rt.instruments.navigation.bind(&*sim);
        rt.eis.in_air = coupled;
        for (name, value) in [
            (rt.refs.on_ground.name, i32::from(!coupled)),
            (rt.study.director.name, if coupled { 2 } else { 1 }),
            (rt.study.servos.name, i32::from(coupled)),
            (rt.study.pitchmode.name, if coupled { 6 } else { 3 }),
            (rt.study.lateral.name, 1),
            (rt.eis.gps_fromto.name, 0),
            (HEADING, 2),
            (HSI, 0),
            (DEST, -1),
            ("sim/cockpit2/autopilot/autopilot_has_power", 1),
            ("sim/operation/override/override_planepath", 0),
        ] {
            sim.set_int(name, 0, value);
        }
        sim.with(GPS, |v| v.b = vec![0; 16]);
        assert!(retain_heading(&rt));
        (rt, sim)
    }

    #[test]
    fn empty_nav_leaves_an_existing_heading_alone_until_another_selection() {
        for coupled in [false, true] {
            for key in [course::NAV, "sim/GPS/g1000n3_nav", "sim/autopilot/NAV"] {
                let (mut rt, sim) = blank_heading(coupled);
                assert!(control(&mut rt, key, Axis::Roll, true, false));
                sim.set_int(DEST, 0, 1);
                assert!(control(&mut rt, key, Axis::Roll, false, false));
                assert!(control(&mut rt, key, Axis::Roll, false, true));
                assert!(!control(&mut rt, key, Axis::Roll, false, true));
                assert!(!control(&mut rt, key, Axis::Roll, true, false));
                assert!(!control(&mut rt, HDG, Axis::Roll, true, false));
                let d = &rt.instruments.departure;
                assert_eq!(d.empty_nav, 1);
                assert_eq!((d.invalid, d.nav_requests), (0, 0));
                assert!(d.pending.is_none());
                assert!(sim.pressed.borrow().is_empty());
                for r in [rt.study.lateral, rt.study.servos, rt.study.source] {
                    assert_eq!(sim.value(r.name).writes, 0);
                }
            }
        }
    }

    #[test]
    fn do_not_mask_a_leg_a_different_mode_or_an_ambiguous_source() {
        for i in 0..21 {
            let (mut rt, sim) = blank_heading(true);
            match i {
                0 => sim.set_int(rt.study.source.name, 0, 0),
                1 => sim.set_int(rt.eis.gps_fromto.name, 0, 1),
                2 => sim.set_int(rt.eis.sequencing.name, 0, 1),
                3 => sim.set_int(DEST, 0, 0),
                4 => sim.set_int(HSI, 0, 2),
                5 => sim.with(GPS, |v| v.b = b"WP\0".to_vec()),
                6 => sim.with(GPS, |v| v.b.clear()),
                7 => rt.eis.gps_solution = 0.,
                8 => sim.set_int(HEADING, 0, 1),
                9 => sim.set_int(rt.study.nav.name, 0, 1),
                10 => sim.set_int(GPSS, 0, 2),
                11 => sim.set_int(rt.study.approach.name, 0, 1),
                12 => sim.set_int(rt.study.director.name, 0, 0),
                13 => sim.set_int(rt.refs.paused.name, 0, 1),
                14 => sim.set_int(rt.refs.replay.name, 0, 1),
                15 => rt.instruments.director.takeoff[1] = true,
                16 => sim.set_int("sim/operation/override/override_gps", 0, 1),
                17 => sim.set_int("sim/operation/override/override_navneedles", 0, 1),
                18 => sim.set_int(rt.study.lateral.name, 0, 2),
                19 => sim.set_int("sim/cockpit2/autopilot/hnav_armed", 0, 1),
                _ => rt.eis.sensors.air[0] = false,
            }
            assert!(
                !control(&mut rt, course::NAV, Axis::Roll, true, false),
                "{i}"
            );
            assert!(!control(&mut rt, course::NAV, Axis::Roll, false, true));
            assert_eq!(rt.instruments.departure.empty_nav, 0);
        }
    }

    #[test]
    fn last_lateral_selection_owns_the_gate_without_leaving_a_native_arm() {
        for key in [HDG, "sim/GPS/g1000n3_hdg", "sim/autopilot/heading"] {
            for i in 0..8 {
                let (mut rt, sim) = to_gps();
                assert!(control(&mut rt, key, Axis::Roll, true, false));
                assert!(control(&mut rt, key, Axis::Roll, false, false));
                assert_eq!(rt.instruments.departure.label(), Some("HDG"));
                match i {
                    0 => navigation(&mut rt),
                    1 => {
                        navigation(&mut rt);
                        navigation(&mut rt);
                    }
                    2 => {
                        assert!(control(&mut rt, key, Axis::Roll, true, false));
                    }
                    3 => {
                        sim.set_int(DEST, 0, -1);
                        navigation(&mut rt);
                        assert_eq!(rt.instruments.departure.invalid, 1);
                        assert!(rt.instruments.departure.heading());
                    }
                    4 => rt.instruments.departure.input(Axis::Pitch),
                    5 => rt.instruments.departure.input(Axis::Roll),
                    6 => {
                        navigation(&mut rt);
                        sim.set_int(DEST, 0, 4321);
                    }
                    _ => (),
                }
                assert!(sim.pressed.borrow().is_empty());
                climb(&mut rt, &sim);
                assert!(sim.pressed.borrow().is_empty());
                if i == 7 {
                    // An independent mode change at the gate wins.
                    sim.set_int(rt.study.lateral.name, 0, 1);
                }
                for _ in 0..4 {
                    cross(&mut rt, &sim);
                }
                let expected = match i {
                    0 => vec![course::NAV],
                    3 | 4 => vec![HDG],
                    _ => vec![],
                };
                assert_eq!(&*sim.pressed.borrow(), &expected, "{key} {i}");
                let dep = &rt.instruments.departure;
                assert_eq!(dep.heading_requests, u32::from(matches!(i, 3 | 4)));
                assert_eq!(dep.nav_requests, u32::from(i == 0));
                assert_eq!(dep.label(), None);
                assert!(control(&mut rt, key, Axis::Roll, false, true));
                assert!(!control(&mut rt, key, Axis::Roll, false, true));
                assert!(!control(&mut rt, key, Axis::Roll, true, false));
            }
        }
    }

    #[test]
    fn paired_gps_and_flc_are_independent_and_only_fire_once() {
        for i in 0..7 {
            let (mut rt, sim) = to_gps();
            assert!(select(&mut rt, 0, true, false));
            navigation(&mut rt);
            assert_eq!(rt.instruments.departure.label(), Some("GPS"));
            match i {
                0 => navigation(&mut rt),
                1 => assert!(control(&mut rt, HDG, Axis::Roll, true, false)),
                2 => assert!(select(&mut rt, 0, true, false)),
                3 => {
                    assert!(!control(
                        &mut rt,
                        "sim/GPS/g1000n3_vs",
                        Axis::Pitch,
                        true,
                        false
                    ));
                    rt.instruments.director.takeoff[1] = false;
                    sim.set_int(rt.study.pitchmode.name, 0, 4);
                }
                4 => rt.instruments.departure.cancel(),
                _ => (),
            }
            climb(&mut rt, &sim);
            if i == 5 {
                rt.instruments.director.takeoff[0] = false;
                sim.set_int(rt.study.lateral.name, 0, 1);
            }
            for _ in 0..7 {
                cross(&mut rt, &sim);
            }
            let expected = match i {
                0 | 5 => vec![FLC],
                1 => vec![HDG, FLC],
                2 | 3 => vec![course::NAV],
                4 => vec![],
                _ => vec![course::NAV, FLC],
            };
            assert_eq!(&*sim.pressed.borrow(), &expected, "{i}");
            assert_eq!(rt.instruments.departure.label(), None);
            assert!(!rt.instruments.departure.armed());
            assert_eq!(sim.value(rt.study.source.name).writes, 0);
        }
    }

    #[test]
    fn missing_or_changed_leg_cannot_activate_a_new_course() {
        for i in 0..12 {
            let (mut rt, sim) = to_gps();
            navigation(&mut rt);
            climb(&mut rt, &sim);
            match i {
                0 => sim.set_int(rt.study.source.name, 0, 0),
                1 => sim.set_int(rt.eis.gps_fromto.name, 0, 2),
                2 => sim.set_int(DEST, 0, 5432),
                3 => sim.with(GPS, |v| v.b = b"OTHER\0".to_vec()),
                4 => sim.set_int(rt.eis.sequencing.name, 0, 2),
                5 => sim.set_int(rt.eis.gps_has_distance.name, 0, 0),
                6 => sim.set_int(HSI, 0, 0),
                7 => rt.eis.gps_solution = 0.,
                8 => sim.set_int(rt.study.nav.name, 0, 1),
                9 => sim.set_int(rt.study.lateral.name, 0, 2),
                10 => sim.set_int(rt.eis.sequencing.name, 0, 1),
                _ => sim.set_int("sim/cockpit2/autopilot/hnav_armed", 0, 1),
            }
            cross(&mut rt, &sim);
            assert_eq!(rt.instruments.departure.nav_aborted, 1, "{i}");
            assert!(sim.pressed.borrow().is_empty());
        }
        let (mut rt, sim) = to_gps();
        sim.set_int(DEST, 0, -1);
        navigation(&mut rt);
        assert_eq!(rt.instruments.departure.invalid, 1);
        assert_eq!(rt.instruments.departure.lateral(), 0);
        sim.set_int(DEST, 0, 1234);
        climb(&mut rt, &sim);
        cross(&mut rt, &sim);
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn valid_vor_or_localizer_requires_the_same_radio_and_course() {
        for source in [0, 1] {
            for (freq, hdg, label) in [
                (11360, 180., "VOR"),
                (11030, 175., "LOC"),
                (11030, 355., "BC"),
            ] {
                for change in 0..5 {
                    let (mut rt, sim) = to_gps();
                    sim.set_int(rt.study.source.name, 0, source);
                    let which = |a: &'static str, b: &'static str| if source == 0 { a } else { b };
                    let channel = which(
                        "sim/cockpit2/radios/actuators/nav1_frequency_hz",
                        "sim/cockpit2/radios/actuators/nav2_frequency_hz",
                    );
                    let obs = which(
                        "sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot",
                        "sim/cockpit2/radios/actuators/nav2_obs_deg_mag_pilot",
                    );
                    let flag = which(
                        "sim/cockpit2/radios/indicators/nav1_flag_from_to_pilot",
                        "sim/cockpit2/radios/indicators/nav2_flag_from_to_pilot",
                    );
                    let id = which(
                        "sim/cockpit2/radios/indicators/nav1_nav_id",
                        "sim/cockpit2/radios/indicators/nav2_nav_id",
                    );
                    let selected = "sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot";
                    sim.set_int(channel, 0, freq);
                    sim.set_int(flag, 0, 1);
                    sim.set_float(obs, 0, 180.);
                    sim.set_float(selected, 0, 180.);
                    sim.set_float(
                        "sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_pilot",
                        0,
                        hdg,
                    );
                    sim.with(id, |v| v.b = b"TST\0".to_vec());
                    navigation(&mut rt);
                    assert_eq!(rt.instruments.departure.label(), Some(label));
                    climb(&mut rt, &sim);
                    match change {
                        1 => sim.set_int(channel, 0, 11400),
                        2 => {
                            sim.set_float(obs, 0, 182.);
                            sim.set_float(selected, 0, 182.);
                        }
                        3 => sim.set_int(flag, 0, 0),
                        4 => sim.with(id, |v| v.b.clear()),
                        _ => (),
                    }
                    cross(&mut rt, &sim);
                    if change == 0 {
                        let cmd = if label == "BC" {
                            "sim/GPS/g1000n1_bc"
                        } else {
                            course::NAV
                        };
                        assert_eq!(&*sim.pressed.borrow(), &[cmd]);
                    } else {
                        assert!(sim.pressed.borrow().is_empty());
                    }
                }
            }
        }
    }

    fn climb(rt: &mut Runtime, sim: &FakeSim) {
        sim.set_int(rt.refs.on_ground.name, 0, 0);
        rt.eis.in_air = true;
        sim.set_float(rt.refs.vertical.name, 0, 870.);
        sim.set_float(rt.instruments.gauges[0].name, 0, 86.8);
        for ft in 4..400 {
            sim.set_float(rt.electrics.height_agl.name, 0, ft as f32 * FT);
            step(rt, 0.07);
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    fn cross(rt: &mut Runtime, sim: &FakeSim) {
        sim.set_float(rt.electrics.height_agl.name, 0, GATE);
        step(rt, 0.07);
    }

    #[test]
    fn deferred_press_samples_current_speed_once_and_never_owns_the_servos() {
        for (index, kias, expected) in [(0, 86.8, 86.8), (1, 78., 80.), (2, 187., 185.)] {
            let (mut rt, sim) = runway();
            assert!(select(&mut rt, index, true, false));
            for _ in 0..100 {
                assert!(select(&mut rt, index, false, false));
                step(&mut rt, 0.06);
            }
            assert!(select(&mut rt, index, false, true));
            assert!(!select(&mut rt, index, false, true));
            assert!(rt.instruments.departure.armed());
            assert_eq!(rt.instruments.references.inputs, 0);
            rt.instruments.departure.input(Axis::Roll);
            climb(&mut rt, &sim);
            assert!(rt.instruments.departure.armed());
            sim.set_float(rt.instruments.gauges[0].name, 0, kias);
            cross(&mut rt, &sim);
            assert!(!rt.instruments.departure.armed());
            assert_eq!(rt.instruments.departure.agl_ft, 400.);
            assert_eq!(rt.instruments.departure.kias, kias);
            assert_eq!(rt.instruments.references.inputs, 1);
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            sim.set_float(BUG, 0, kias);
            vertical::step(&mut rt, 0.04);
            assert_eq!(sim.value(BUG).f[0], expected);
            for _ in 0..100 {
                step(&mut rt, 0.04);
            }
            assert_eq!(&*sim.pressed.borrow(), &[FLC]);
            for r in [
                rt.study.servos,
                rt.study.director,
                rt.study.pitchmode,
                rt.study.lateral,
            ] {
                assert_eq!(sim.value(r.name).writes, 0);
            }
        }
    }

    #[test]
    fn cancel_on_second_press_and_pass_unrelated_and_airborne_keys() {
        let (mut rt, sim) = runway();
        assert!(!select(&mut rt, 3, true, false));
        assert!(select(&mut rt, 0, true, false));
        assert!(select(&mut rt, 2, true, false));
        assert!(select(&mut rt, 0, false, true));
        assert!(select(&mut rt, 2, false, true));
        assert!(!select(&mut rt, 1, false, true));
        assert!(!rt.instruments.departure.armed());
        climb(&mut rt, &sim);
        assert!(!select(&mut rt, 2, true, false));
        cross(&mut rt, &sim);
        assert!(sim.pressed.borrow().is_empty());
        for axis in [Axis::Both, Axis::Pitch] {
            let (mut rt, sim) = runway();
            assert!(select(&mut rt, 0, true, false));
            rt.instruments.departure.input(axis);
            assert!(select(&mut rt, 0, false, true));
            climb(&mut rt, &sim);
            cross(&mut rt, &sim);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn never_defer_unconfirmed_or_conflicting_selections() {
        for n in 0..17 {
            let (mut rt, sim) = runway();
            match n {
                0 => rt.instruments.director.takeoff[1] = false,
                1 => rt.instruments.departure.watched = false,
                2 => rt.instruments.preflight.test.phase = Phase::Failed,
                3 => rt.instruments.departure.command = Handle::NULL,
                4 => rt.eis.sensors.air[0] = false,
                5 => rt.eis.sensors.attitude[0] = false,
                6 => rt.electrics.model.fed[Breaker::Keypads.index()] = false,
                7 => sim.set_int(rt.refs.replay.name, 0, 1),
                8 => sim.set_int(rt.study.servos.name, 0, 1),
                9 => sim.set_int(rt.study.director.name, 0, 0),
                10 => sim.set_int(rt.study.pitchmode.name, 0, 5),
                11 => sim.set_int(rt.study.approach.name, 0, 1),
                12 => sim.set_int("sim/operation/override/override_joystick", 0, 1),
                13 => sim.set_int(rt.refs.paused.name, 0, 1),
                14 => sim.set_float(rt.electrics.height_agl.name, 0, 50.),
                15 => rt.flight.enabled = 0.,
                _ => sim.set_int(rt.study.path.name, 0, 1),
            }
            assert!(!select(&mut rt, 0, true, false), "{n}");
            assert!(!rt.instruments.departure.armed());
        }
    }

    #[test]
    fn no_retry_after_interruption_discontinuity_or_unchanged_native_mode() {
        for n in 0..14 {
            let (mut rt, sim) = runway();
            assert!(select(&mut rt, 0, true, false));
            if n != 0 {
                climb(&mut rt, &sim);
            }
            match n {
                0 => (),
                1 => sim.set_int(rt.refs.on_ground.name, 0, 1),
                2 => sim.set_int(rt.cas.stall.name, 0, 1),
                3 => sim.set_int(rt.study.servos.name, 0, 1),
                4 => sim.set_float(rt.refs.vertical.name, 0, -70.),
                5 => sim.set_float(rt.instruments.gauges[0].name, 0, f32::NAN),
                6 => sim.set_int("sim/operation/override/override_planepath", 0, 1),
                7 => rt.instruments.preflight.test.phase = Phase::Off,
                8 => rt.electrics.model.fed[Breaker::ApServos.index()] = false,
                9 => rt.instruments.director.takeoff = [false; 2],
                10 => step(&mut rt, 0.31),
                11 => {
                    assert!(!select(&mut rt, 0, true, false));
                }
                12 => rt.instruments.departure.reset(),
                _ => (),
            }
            cross(&mut rt, &sim);
            assert!(!rt.instruments.departure.armed());
            sim.set_int(rt.refs.on_ground.name, 0, 0);
            sim.set_int(rt.cas.stall.name, 0, 0);
            sim.set_int(rt.study.servos.name, 0, 0);
            sim.set_int("sim/operation/override/override_planepath", 0, 0);
            sim.set_float(rt.refs.vertical.name, 0, 840.);
            sim.set_float(rt.instruments.gauges[0].name, 0, 92.);
            rt.instruments.preflight.test.phase = Phase::Ready;
            rt.electrics.model.fed[Breaker::ApServos.index()] = true;
            rt.instruments.director.takeoff = [true; 2];
            for _ in 0..50 {
                vertical::step(&mut rt, 0.05);
                step(&mut rt, 0.05);
            }
            assert_eq!(sim.pressed.borrow().len(), usize::from(n == 13), "{n}");
            assert_eq!(sim.value(BUG).writes, 0);
        }
    }
}
