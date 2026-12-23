//! Observe the pilot flight director. An armed course, the heading
//! card, and the aircraft's actual bank do not identify the active mode.
use crate::{
    electrics,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::{
    afcs::lateral::{Course, Intercept, Mode, Watch},
    elec::Breaker,
};

#[derive(Clone, Debug)]
pub(crate) struct Monitor {
    roll: Ref,
    heading: Ref,
    bug: Ref,
    gpss: Ref,
    dots: Ref,
    flag: Ref,
    course: Ref,
    track: Ref,
    override_nav: Ref,
    pub watch: Watch,
    pub intercept: Intercept,
}

impl Default for Monitor {
    fn default() -> Self {
        Self {
            roll: Ref::new("sim/cockpit2/autopilot/roll_status"),
            heading: Ref::new("sim/cockpit2/autopilot/heading_status"),
            bug: Ref::new("sim/cockpit2/autopilot/heading_dial_deg_mag_pilot"),
            gpss: Ref::new("sim/cockpit2/autopilot/gpss_status"),
            dots: Ref::new("sim/cockpit2/radios/indicators/hsi_hdef_dots_pilot"),
            flag: Ref::new("sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot"),
            course: Ref::new("sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot"),
            track: Ref::new("sim/cockpit2/gauges/indicators/ground_track_mag_pilot"),
            override_nav: Ref::new("sim/operation/override/override_navneedles"),
            watch: Watch::default(),
            intercept: Intercept::default(),
        }
    }
}

impl Monitor {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.roll.bind(sim);
        self.heading.bind(sim);
        self.bug.bind(sim);
        self.gpss.bind(sim);
        self.dots.bind(sim);
        self.flag.bind(sim);
        self.course.bind(sim);
        self.track.bind(sim);
        self.override_nav.bind(sim);
    }

    pub(super) fn reset(&mut self) {
        self.watch = Watch::default();
        self.intercept = Intercept::default();
    }
}

fn active(rt: &Runtime) -> Option<Mode> {
    let sim = &*rt.sim;
    let i = &rt.instruments;
    let s = &rt.study;
    let l = &i.lateral;
    if !super::comparison::live(rt)
        || !rt.eis.sensors.attitude[0]
        || super::comparison::miscompare(rt)
        || i.level.roll_active()
        || !i.disconnect.interlock.available(sim)
        || !electrics::fed(rt, Breaker::Keypads)
        || ![
            &i.disconnect.side,
            &s.director,
            &s.servos,
            &s.lateral,
            &l.heading,
            &l.roll,
        ]
        .iter()
        .all(|r| r.bound())
        || i.disconnect.side.integer(sim) != 0
        || !matches!(
            (s.director.integer(sim), s.servos.integer(sim)),
            (1, 0) | (2, 1)
        )
    {
        return None;
    }
    match (
        s.lateral.integer(sim),
        l.roll.integer(sim),
        l.heading.integer(sim),
    ) {
        (0, 2, 0) => Some(Mode::Roll),
        (1, 0, 2) if l.bug.bound() => Some(Mode::Heading),
        _ => None,
    }
}

pub(super) fn heading_selected(rt: &Runtime) -> bool {
    let l = &rt.instruments.lateral;
    active(rt) == Some(Mode::Heading)
        && l.override_nav.bound()
        && l.override_nav.integer(&*rt.sim) == 0
}

/// Use the pilot's displayed needle and ground track. These are a
/// matched magnetic pair for either source. In particular, do not infer
/// a VOR deviation from the GPS or a track from the heading bug.
fn armed_course(rt: &Runtime, mode: Option<Mode>) -> Option<Course> {
    let s = &rt.study;
    let l = &rt.instruments.lateral;
    let sim = &*rt.sim;
    if mode != Some(Mode::Roll)
        || ![
            &s.source,
            &s.nav,
            &s.approach,
            &s.gs,
            &l.gpss,
            &l.dots,
            &l.track,
            &l.course,
            &l.flag,
            &l.override_nav,
        ]
        .iter()
        .all(|r| r.bound())
        || s.approach.integer(sim) != 0
        || s.gs.integer(sim) != 0
        || l.override_nav.integer(sim) != 0
        || !matches!(l.flag.integer(sim), 1 | 2)
    {
        return None;
    }
    let source = s.source.integer(sim);
    let modes = (s.nav.integer(sim), l.gpss.integer(sim));
    let armed = match source {
        0 | 1 => modes == (1, 0),
        2 => {
            matches!(modes, (1, 0 | 1) | (0, 1))
                && rt.eis.gps_solution > 0.
                && [
                    &s.sequencing,
                    &s.gps_scale,
                    &s.gps_flag,
                    &rt.eis.gps_has_distance,
                ]
                .iter()
                .all(|r| r.bound())
                && s.sequencing.integer(sim) == 0
                && matches!(s.gps_scale.integer(sim), 0 | 1)
                && matches!(s.gps_flag.integer(sim), 1 | 2)
                && rt.eis.gps_has_distance.integer(sim) == 1
        }
        _ => false,
    };
    armed.then(|| Course {
        source,
        track: l.track.scalar(sim),
        obs: l.course.scalar(sim),
        dots: l.dots.scalar(sim),
    })
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    if rt.refs.paused.integer(&*rt.sim) != 0 {
        return;
    }
    let mode = active(rt);
    let course = armed_course(rt, mode);
    let l = &mut rt.instruments.lateral;
    let bug = if mode == Some(Mode::Heading) {
        l.bug.scalar(&*rt.sim)
    } else {
        0.
    };
    l.watch.observe(mode, bug, dt);
    l.intercept.observe(course, dt);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{instruments::minimum::tests::tracking, sim::fake::FakeSim};
    use std::rc::Rc;

    fn fixture() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = tracking();
        rt.eis.sensors.attitude = [true; 2];
        rt.study.lateral.bind(&*sim);
        rt.instruments.lateral.bind(&*sim);
        sim.set_int(rt.instruments.lateral.roll.name, 0, 2);
        (rt, sim)
    }

    #[test]
    fn course_selection_requires_roll_hold_and_a_valid_armed_navigation_source() {
        let (mut rt, sim) = fixture();
        let s = &mut rt.study;
        for r in [
            &mut s.nav,
            &mut s.source,
            &mut s.approach,
            &mut s.gs,
            &mut s.sequencing,
            &mut s.gps_scale,
            &mut s.gps_flag,
            &mut rt.eis.gps_has_distance,
        ] {
            r.bind(&*sim);
        }
        let l = rt.instruments.lateral.clone();
        let nav = s.nav.name;
        let source = s.source.name;
        let approach = s.approach.name;
        let seq = s.sequencing.name;
        sim.set_int(nav, 0, 1);
        sim.set_int(l.flag.name, 0, 1);
        sim.set_float(l.dots.name, 0, -2.5);
        sim.set_float(l.track.name, 0, 49.);
        sim.set_float(l.course.name, 0, 30.);
        let due = |rt: &mut Runtime| {
            for _ in 0..7 {
                step(rt, 0.1);
            }
            rt.instruments.lateral.intercept.due()
        };
        for radio in 0..=1 {
            sim.set_int(source, 0, radio);
            assert!(due(&mut rt));
            for (name, bad, good) in [
                (nav, 0, 1),
                (nav, 2, 1),
                (l.flag.name, 0, 1),
                (approach, 1, 0),
                (l.roll.name, 0, 2),
                (l.override_nav.name, 1, 0),
                (l.gpss.name, 2, 0),
            ] {
                sim.set_int(name, 0, bad);
                assert!(!due(&mut rt), "{name}");
                sim.set_int(name, 0, good);
                assert!(due(&mut rt));
            }
        }
        sim.set_int(source, 0, 2);
        sim.set_int(rt.study.gps_flag.name, 0, 1);
        sim.set_int(rt.eis.gps_has_distance.name, 0, 1);
        rt.eis.gps_solution = 0.;
        assert!(!due(&mut rt));
        rt.eis.gps_solution = 3.;
        assert!(due(&mut rt));
        sim.set_int(nav, 0, 0);
        sim.set_int(l.gpss.name, 0, 1);
        assert!(due(&mut rt));
        sim.set_int(seq, 0, 1);
        assert!(!due(&mut rt));
        sim.set_int(seq, 0, 0);
        sim.set_float(l.dots.name, 0, 2.5);
        assert!(!due(&mut rt));
    }

    #[test]
    fn a_lateral_advisory_does_not_require_servos_or_command_guidance() {
        let (mut rt, sim) = fixture();
        sim.set_int(rt.study.servos.name, 0, 0);
        sim.set_int(rt.study.director.name, 0, 1);
        for _ in 0..31 {
            step(&mut rt, 1.);
        }
        assert_eq!(rt.instruments.lateral.watch.due(), Some(Mode::Roll));
        let l = rt.instruments.lateral.clone();
        sim.set_int(l.roll.name, 0, 0);
        sim.set_int(l.heading.name, 0, 2);
        sim.set_int(rt.study.lateral.name, 0, 1);
        sim.set_float(l.bug.name, 0, 48.69);
        for _ in 0..601 {
            step(&mut rt, 1.);
        }
        assert_eq!(rt.instruments.lateral.watch.due(), Some(Mode::Heading));
        sim.set_float(l.bug.name, 0, 49.69);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.lateral.watch.due(), None);
        for name in [
            l.roll.name,
            l.heading.name,
            l.bug.name,
            rt.study.director.name,
            rt.study.servos.name,
            rt.study.lateral.name,
        ] {
            assert_eq!(sim.value(name).writes, 0);
        }
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn paused_time_is_excluded_and_invalid_guidance_discards_prior_time() {
        let (mut rt, sim) = fixture();
        step(&mut rt, 0.1);
        step(&mut rt, 0.5);
        sim.set_int(rt.refs.paused.name, 0, 1);
        step(&mut rt, 0.5);
        assert_eq!(rt.instruments.lateral.watch.seconds(), 0.5);
        sim.set_int(rt.refs.paused.name, 0, 0);
        for (name, off, on) in [
            (rt.study.director.name, 0, 2),
            (rt.study.servos.name, 0, 1),
            (rt.study.lateral.name, 10, 0),
            (rt.instruments.lateral.heading.name, 2, 0),
            (rt.instruments.lateral.roll.name, 0, 2),
            (rt.instruments.disconnect.side.name, 1, 0),
            (rt.refs.replay.name, 1, 0),
            ("sim/cockpit2/autopilot/autopilot_has_power", 0, 1),
            (super::super::OVERRIDES[0], 1, 0),
        ] {
            for _ in 0..31 {
                step(&mut rt, 1.);
            }
            assert_eq!(
                rt.instruments.lateral.watch.due(),
                Some(Mode::Roll),
                "{name}"
            );
            sim.set_int(name, 0, off);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.lateral.watch.seconds(), 0., "{name}");
            sim.set_int(name, 0, on);
        }
        rt.eis.sensors.attitude[0] = false;
        assert_eq!(active(&rt), None);
        assert!(sim.pressed.borrow().is_empty());
    }
}
