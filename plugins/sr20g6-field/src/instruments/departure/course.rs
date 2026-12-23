//! Snapshot the selected course before deferring NAV. A new tuning,
//! waypoint, OBS mode or loss of validity must not select a different
//! course on departure. See Garmin 190-02183-03 pp. 420–421, 431–433.
use crate::{
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};

pub(super) const NAV: &str = "sim/GPS/g1000n1_nav";
const BC: &str = "sim/GPS/g1000n1_bc";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Kind {
    Gps = 1,
    Vor = 2,
    Loc = 3,
    Back = 4,
}

impl Kind {
    pub(super) fn label(self) -> &'static str {
        match self {
            Self::Gps => "GPS",
            Self::Vor => "VOR",
            Self::Loc => "LOC",
            Self::Back => "BC",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Course {
    pub kind: Kind,
    source: i32,
    id: [u8; 16],
    station: i32,
    radial: f32,
}

#[derive(Clone, Debug)]
pub(super) struct Receiver {
    nav: Handle,
    back: Handle,
    ident: [Ref; 3],
    waypoint: Ref,
    freq: [Ref; 2],
    radial: [Ref; 2],
    signal: [Ref; 2],
    failures: [Ref; 2],
    heading: Ref,
    obs: Ref,
    flag: Ref,
    armed: Ref,
    ready: bool,
}

impl Default for Receiver {
    fn default() -> Self {
        Self {
            nav: Handle::NULL,
            back: Handle::NULL,
            ident: [
                "sim/cockpit2/radios/indicators/nav1_nav_id",
                "sim/cockpit2/radios/indicators/nav2_nav_id",
                "sim/cockpit2/radios/indicators/gps_nav_id",
            ]
            .map(Ref::new),
            waypoint: Ref::new("sim/cockpit/gps/destination_index"),
            freq: [
                "sim/cockpit2/radios/actuators/nav1_frequency_hz",
                "sim/cockpit2/radios/actuators/nav2_frequency_hz",
            ]
            .map(Ref::new),
            radial: [
                "sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot",
                "sim/cockpit2/radios/actuators/nav2_obs_deg_mag_pilot",
            ]
            .map(Ref::new),
            signal: [
                "sim/cockpit2/radios/indicators/nav1_flag_from_to_pilot",
                "sim/cockpit2/radios/indicators/nav2_flag_from_to_pilot",
            ]
            .map(Ref::new),
            failures: [
                "sim/operation/failures/rel_nav1",
                "sim/operation/failures/rel_nav2",
            ]
            .map(Ref::new),
            heading: Ref::new("sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_pilot"),
            obs: Ref::new("sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot"),
            flag: Ref::new("sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot"),
            armed: Ref::new("sim/cockpit2/autopilot/hnav_armed"),
            ready: false,
        }
    }
}

impl Receiver {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.nav = sim.find_command(NAV);
        self.back = sim.find_command(BC);
        self.ready = [
            &mut self.waypoint,
            &mut self.heading,
            &mut self.obs,
            &mut self.flag,
            &mut self.armed,
        ]
        .into_iter()
        .chain(self.ident.iter_mut())
        .chain(self.freq.iter_mut())
        .chain(self.radial.iter_mut())
        .chain(self.signal.iter_mut())
        .chain(self.failures.iter_mut())
        .all(|r| r.bind(sim))
            && !self.nav.is_null();
    }

    pub(super) fn command(&self, leg: Course) -> Handle {
        if leg.kind == Kind::Back {
            self.back
        } else {
            self.nav
        }
    }

    pub(super) fn available(&self, rt: &Runtime) -> bool {
        self.ready
            && rt.study.source.bound()
            && rt.study.nav.bound()
            && rt.study.nav.integer(&*rt.sim) == 0
            && self.armed.integer(&*rt.sim) == 0
    }

    /// A good GPS receiver can report DME present with no active leg.
    /// Require affirmative, independent indications of an empty course.
    /// A transient flag on a real leg must never mask a mode key.
    pub(super) fn empty_gps(&self, rt: &Runtime) -> bool {
        let sim = &*rt.sim;
        let e = &rt.eis;
        let mut id = [0xff; 16];
        self.available(rt)
            && rt.study.source.integer(sim) == 2
            && self.waypoint.integer(sim) == -1
            && self.flag.integer(sim) == 0
            && matches!(e.gps_solution, 1. | 2. | 3.)
            && [e.gps_fromto, e.sequencing]
                .iter()
                .all(|r| r.bound() && r.integer(sim) == 0)
            && sim.get_b(self.ident[2].handle, 0, &mut id) > 0
            && id[0] == 0
    }

    pub(super) fn selected(&self, rt: &Runtime) -> Option<Course> {
        let sim = &*rt.sim;
        if !self.available(rt) {
            return None;
        }
        let source = rt.study.source.integer(sim);
        let flag = self.flag.integer(sim);
        if !matches!(source, 0..=2) || !matches!(flag, 1 | 2) {
            return None;
        }
        let i = source as usize;
        let mut id = [0; 16];
        if sim.get_b(self.ident[i].handle, 0, &mut id) < 2 {
            return None;
        }
        let end = id.iter().position(|&c| c == 0)?;
        if end < 2
            || !id[..end]
                .iter()
                .all(|&c| c.is_ascii_uppercase() || c.is_ascii_digit())
        {
            return None;
        }
        id[end..].fill(0);
        if source == 2 {
            let e = &rt.eis;
            let station = self.waypoint.integer(sim);
            return (station >= 0
                && matches!(e.gps_solution, 1. | 2. | 3.)
                && [e.gps_fromto, e.gps_has_distance, e.sequencing]
                    .iter()
                    .all(|r| r.bound())
                && e.gps_fromto.integer(sim) == 1
                && flag == 1
                && e.gps_has_distance.integer(sim) == 1
                && e.sequencing.integer(sim) == 0)
                .then_some(Course {
                    kind: Kind::Gps,
                    source,
                    id,
                    station,
                    radial: 0.,
                });
        }
        let station = self.freq[i].integer(sim);
        let radial = self.radial[i].scalar(sim);
        if !(10800..=11795).contains(&station)
            || station % 5 != 0
            || self.failures[i].integer(sim) == 6
            || self.signal[i].integer(sim) != flag
            || !(0. ..=360.).contains(&radial)
            || !(-0.1..=0.1).contains(&(self.obs.scalar(sim) - radial))
        {
            return None;
        }
        let kind = if station <= 11195 && station / 10 % 2 == 1 {
            let heading = self.heading.scalar(sim);
            if !(0. ..=360.).contains(&heading) || end < 3 {
                return None;
            }
            if ((heading - radial + 540.) % 360. - 180.).abs() > 105. {
                if self.back.is_null() {
                    return None;
                }
                Kind::Back
            } else {
                Kind::Loc
            }
        } else {
            Kind::Vor
        };
        Some(Course {
            kind,
            source,
            id,
            station,
            radial,
        })
    }
}
