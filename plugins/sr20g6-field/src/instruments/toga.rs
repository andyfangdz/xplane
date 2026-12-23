//! Configure a fresh native TO/GA director selection for this aircraft.
//!
//! Garmin 190-02183-03 Rev A Table 7-5 and pp. 411–413. A valid selection
//! must be observed from the inactive state. Never join a saved flight
//! already in mode. SR20 11934-S57 p. 29 retains an already engaged AP
//! for go-around. Never write the director bars, servos or modes.
use crate::sim::{Handle, Ref, Sim};

const PITCH: f32 = 7.;
const ARM: &str = "sim/autopilot/altitude_arm";

/// The native installation already arms altitude capture in the air.
/// On the ground use the pilot's preselection and native ARM command.
#[derive(Clone, Debug)]
struct Capture {
    selected: Ref,
    indicated: Ref,
    failure: Ref,
    armed: Ref,
    altitude: Ref,
    approach: Ref,
    glideslope: Ref,
    command: Handle,
}

impl Default for Capture {
    fn default() -> Self {
        Self {
            selected: Ref::new("sim/cockpit2/autopilot/altitude_dial_ft"),
            indicated: Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_pilot"),
            failure: Ref::new("sim/operation/failures/rel_ss_alt"),
            armed: Ref::new("sim/cockpit2/autopilot/altitude_hold_armed"),
            altitude: Ref::new("sim/cockpit2/autopilot/altitude_hold_status"),
            approach: Ref::new("sim/cockpit2/autopilot/approach_status"),
            glideslope: Ref::new("sim/cockpit2/autopilot/glideslope_status"),
            command: Handle::NULL,
        }
    }
}

impl Capture {
    fn bind(&mut self, sim: &dyn Sim) {
        self.command = Handle::NULL;
        if [
            &mut self.selected,
            &mut self.indicated,
            &mut self.failure,
            &mut self.armed,
            &mut self.altitude,
            &mut self.approach,
            &mut self.glideslope,
        ]
        .into_iter()
        .all(|r| r.bind(sim))
        {
            self.command = sim.find_command(ARM);
        }
    }

    fn arm(&self, sim: &dyn Sim) {
        if self.command.is_null() {
            return;
        }
        let selected = self.selected.scalar(sim);
        let indicated = self.indicated.scalar(sim);
        if (-1500. ..=55000.).contains(&indicated)
            && (-1500. ..=99000.).contains(&selected)
            && selected - indicated >= 400.
            && self.failure.integer(sim) != 6
            && self.armed.integer(sim) == 0
            && self.altitude.integer(sim) == 0
            && self.approach.integer(sim) == 0
            && self.glideslope.integer(sim) == 0
        {
            sim.command_once(self.command);
        }
    }
}

#[derive(Clone, Debug)]
pub(super) struct Director {
    capture: Capture,
    vertical: Ref,
    lateral: Ref,
    target: Ref,
    director: Ref,
    servos: Ref,
    powered: Ref,
    adc: Ref,
    attitude: Ref,
    side: Ref,
    guards: [Ref; super::OVERRIDES.len()],
    override_path: Ref,
    available: bool,
    ready: bool,
    saved: Option<f32>,
    conflict: bool,
    // Latched at selection, then cleared independently when each mode ends.
    pub(super) takeoff: [bool; 2],
}

impl Default for Director {
    fn default() -> Self {
        Self {
            capture: Capture::default(),
            vertical: Ref::new("sim/cockpit2/autopilot/TOGA_status"),
            lateral: Ref::new("sim/cockpit2/autopilot/TOGA_lateral_status"),
            target: Ref::new("sim/cockpit2/autopilot/TOGA_pitch_deg"),
            director: Ref::new("sim/cockpit2/autopilot/flight_director_mode"),
            servos: Ref::new("sim/cockpit2/autopilot/servos_on"),
            powered: Ref::new("sim/cockpit2/autopilot/autopilot_has_power"),
            adc: Ref::new("sim/operation/failures/rel_adc_comp"),
            attitude: Ref::new("sim/operation/failures/rel_g_arthorz"),
            side: Ref::new("sim/cockpit2/autopilot/autopilot_source"),
            guards: super::OVERRIDES.map(Ref::new),
            override_path: Ref::new("sim/operation/override/override_planepath"),
            available: false,
            ready: false,
            saved: None,
            conflict: false,
            takeoff: [false; 2],
        }
    }
}

impl Director {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.capture.bind(sim);
        self.available = [
            &mut self.vertical,
            &mut self.lateral,
            &mut self.target,
            &mut self.director,
            &mut self.servos,
            &mut self.powered,
            &mut self.adc,
            &mut self.attitude,
            &mut self.side,
            &mut self.override_path,
        ]
        .into_iter()
        .chain(self.guards.iter_mut())
        .all(|r| r.bind(sim))
            && self.target.writable(sim);
    }

    pub(super) fn selected_delta(&self, sim: &dyn Sim) -> Option<f32> {
        let c = &self.capture;
        if ![
            c.selected,
            c.indicated,
            c.failure,
            c.armed,
            c.altitude,
            c.glideslope,
        ]
        .iter()
        .all(|r| r.bound())
            || c.armed.integer(sim) != 1
            || c.altitude.integer(sim) != 1
            || c.glideslope.integer(sim) == 2
            || c.failure.integer(sim) == 6
        {
            return None;
        }
        let indicated = c.indicated.scalar(sim);
        let selected = c.selected.scalar(sim);
        ((-1500. ..=55000.).contains(&indicated) && (-1500. ..=99000.).contains(&selected))
            .then_some(selected - indicated)
    }

    pub(super) fn rearm(&mut self) {
        self.ready = false;
        self.conflict = false;
        self.takeoff = [false; 2];
    }

    fn pilot_available(&self, sim: &dyn Sim) -> bool {
        let mut path = [1];
        self.powered.integer(sim) == 1
            && self.side.integer(sim) == 0
            && self.adc.integer(sim) != 6
            && self.attitude.integer(sim) != 6
            && self.guards.iter().all(|r| r.integer(sim) == 0)
            && sim.get_vi(self.override_path.handle, 0, &mut path) == 1
            && path[0] == 0
    }

    pub(super) fn update(&mut self, sim: &dyn Sim, live: bool, ground: bool) {
        if !self.available || self.conflict {
            self.takeoff = [false; 2];
            return;
        }
        let status = self.vertical.integer(sim);
        if self.takeoff != [false; 2] {
            let valid =
                live && matches!(self.director.integer(sim), 1 | 2) && self.pilot_available(sim);
            self.takeoff[0] &= valid && self.lateral.integer(sim) == 2;
            self.takeoff[1] &= valid && status == 2;
        }
        if let Some(saved) = self.saved {
            if self.target.scalar(sim) != PITCH {
                self.saved = None;
                self.conflict = true;
                self.takeoff = [false; 2];
                return;
            }
            if !live || status != 2 {
                sim.set_f(self.target.handle, saved);
                self.saved = None;
            }
        }
        if !live || status != 2 {
            self.ready = live && status == 0;
            return;
        }
        // Consume the edge even if one guard fails. Do not retry while
        // the director is still active, including on a change of pilot input.
        if !std::mem::take(&mut self.ready) {
            return;
        }
        let selection = (self.director.integer(sim), self.servos.integer(sim));
        let pilot_mode = selection == (1, 0) || (!ground && selection == (2, 1));
        if !pilot_mode || self.lateral.integer(sim) != 2 || !self.pilot_available(sim) {
            return;
        }
        // X-Plane supplies these defaults at selection. Respect other
        // installations and any independent owner of the setting.
        let current = self.target.scalar(sim);
        let native = if ground { 13. } else { 10. };
        if current != native {
            return;
        }
        self.saved = Some(current);
        sim.set_f(self.target.handle, PITCH);
        self.takeoff = [ground && self.target.scalar(sim) == PITCH; 2];
        if self.takeoff[1] {
            self.capture.arm(sim);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sim::fake::FakeSim;

    fn idle() -> (Director, FakeSim) {
        let mut fd = Director::default();
        let sim = FakeSim::new();
        fd.bind(&sim);
        sim.set_int(fd.powered.name, 0, 1);
        fd.update(&sim, true, true);
        (fd, sim)
    }

    fn select(fd: &Director, sim: &FakeSim, target: f32) {
        sim.set_int(fd.vertical.name, 0, 2);
        sim.set_int(fd.lateral.name, 0, 2);
        sim.set_int(fd.director.name, 0, 1);
        sim.set_float(fd.target.name, 0, target);
    }

    #[test]
    fn takeoff_labels_track_each_active_axis_through_liftoff() {
        for lateral_first in [false, true] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, 13.);
            fd.update(&sim, true, true);
            assert_eq!(fd.takeoff, [true, true]);
            fd.update(&sim, true, false);
            assert_eq!(fd.takeoff, [true, true]);
            let (first, last) = if lateral_first {
                (fd.lateral, fd.vertical)
            } else {
                (fd.vertical, fd.lateral)
            };
            sim.set_int(first.name, 0, 0);
            fd.update(&sim, true, false);
            assert_eq!(fd.takeoff, [!lateral_first, lateral_first]);
            sim.set_int(last.name, 0, 0);
            fd.update(&sim, true, false);
            assert_eq!(fd.takeoff, [false; 2]);
            select(&fd, &sim, 10.);
            fd.update(&sim, true, false);
            assert_eq!(fd.takeoff, [false; 2]);
        }
    }

    #[test]
    fn takeoff_labels_must_not_return_after_a_lost_input_or_owner() {
        let (d, _) = idle();
        for r in [
            d.powered,
            d.director,
            d.side,
            d.adc,
            d.attitude,
            d.guards[1],
            d.override_path,
        ] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, 13.);
            fd.update(&sim, true, true);
            assert_eq!(fd.takeoff, [true; 2]);
            let before = r.integer(&sim);
            sim.set_int(r.name, 0, if before == 1 { 0 } else { 6 });
            fd.update(&sim, true, true);
            assert_eq!(fd.takeoff, [false; 2], "{}", r.name);
            sim.set_int(r.name, 0, before);
            fd.update(&sim, true, true);
            assert_eq!(fd.takeoff, [false; 2]);
        }
    }

    #[test]
    fn both_director_modes_get_one_reference_until_pitch_hold() {
        for (ground, original) in [(true, 13.), (false, 10.)] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, original);
            for _ in 0..10 {
                fd.update(&sim, true, ground);
            }
            assert_eq!(sim.value(fd.target.name).writes, 1);
            assert_eq!(fd.target.scalar(&sim), 7.);
            // Arming NAV, lift-off and later servo engagement must not
            // change the existing pitch reference or command the servos.
            sim.set_int(fd.lateral.name, 0, 0);
            sim.set_int(fd.servos.name, 0, 1);
            fd.update(&sim, true, false);
            assert_eq!(fd.target.scalar(&sim), 7.);
            sim.set_int(fd.vertical.name, 0, 0);
            fd.update(&sim, true, false);
            assert_eq!(fd.target.scalar(&sim), original);
            assert_eq!(sim.value(fd.target.name).writes, 2);
            assert_eq!(sim.value(fd.servos.name).writes, 0);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn coupled_go_around_sets_only_the_fresh_airborne_reference() {
        for (ground, mode, engaged, expected) in [
            (true, 2, 1, 13.),
            (false, 1, 1, 10.),
            (false, 2, 0, 10.),
            (false, 2, 1, 7.),
            (false, 1, 0, 7.),
        ] {
            let (mut fd, sim) = idle();
            let original = if ground { 13. } else { 10. };
            select(&fd, &sim, original);
            sim.set_int(fd.director.name, 0, mode);
            sim.set_int(fd.servos.name, 0, engaged);
            fd.update(&sim, true, ground);
            assert_eq!(fd.target.scalar(&sim), expected);
            assert_eq!(sim.value(fd.target.name).writes, u32::from(expected == 7.));
            assert_eq!(sim.value(fd.servos.name).writes, 0);
            assert_eq!(sim.value(fd.director.name).writes, 0);
            assert!(sim.pressed.borrow().is_empty());
            sim.set_int(fd.vertical.name, 0, 0);
            fd.update(&sim, true, ground);
            assert_eq!(fd.target.scalar(&sim), original);
        }
    }

    #[test]
    fn no_coupled_correction_through_an_override_or_following_its_release() {
        let d = Director::default();
        for r in d.guards.into_iter().chain([d.side, d.override_path]) {
            let (mut fd, sim) = idle();
            select(&fd, &sim, 10.);
            sim.set_int(fd.director.name, 0, 2);
            sim.set_int(fd.servos.name, 0, 1);
            sim.set_int(r.name, 0, 1);
            fd.update(&sim, true, false);
            sim.set_int(r.name, 0, 0);
            fd.update(&sim, true, false);
            assert_eq!(sim.value(fd.target.name).writes, 0, "{}", r.name);
        }
    }

    #[test]
    fn no_takeover_of_an_active_selection_or_foreign_setting() {
        for current in [0., 7., 10., 12.999, 14., f32::NAN] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, current);
            fd.update(&sim, true, true);
            sim.set_float(fd.target.name, 0, 13.);
            fd.update(&sim, true, true);
            assert_eq!(sim.value(fd.target.name).writes, 0);
        }
        let (mut fd, sim) = idle();
        select(&fd, &sim, 13.);
        fd.update(&sim, true, true);
        fd.update(&sim, false, true);
        assert_eq!(fd.target.scalar(&sim), 13.);
        fd.update(&sim, true, true);
        assert_eq!(fd.target.scalar(&sim), 13.);
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn a_second_writer_keeps_the_reference_until_rearmed() {
        let (mut fd, sim) = idle();
        select(&fd, &sim, 13.);
        fd.update(&sim, true, true);
        sim.set_float(fd.target.name, 0, 8.);
        fd.update(&sim, false, true);
        assert_eq!(fd.target.scalar(&sim), 8.);
        assert!(fd.conflict);
        for expected in [13., 7.] {
            sim.set_int(fd.vertical.name, 0, 0);
            fd.update(&sim, true, true);
            select(&fd, &sim, 13.);
            fd.update(&sim, true, true);
            assert_eq!(fd.target.scalar(&sim), expected);
            fd.rearm();
        }
    }

    #[test]
    fn invalid_selection_is_never_retried_in_the_same_mode() {
        let d = Director::default();
        for (r, value) in [
            (d.director, 0),
            (d.director, 2),
            (d.servos, 1),
            (d.powered, 0),
            (d.adc, 6),
            (d.attitude, 6),
            (d.lateral, 0),
            (d.guards[0], 1),
            (d.side, 1),
            (d.override_path, 1),
        ] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, 13.);
            let original = sim.value(r.name).i[0];
            sim.set_int(r.name, 0, value);
            fd.update(&sim, true, true);
            sim.set_int(r.name, 0, original);
            fd.update(&sim, true, true);
            assert_eq!(sim.value(fd.target.name).writes, 0, "{}", r.name);
        }
    }

    #[test]
    fn altitude_capture_is_a_single_ground_command_at_four_hundred_feet() {
        for (ground, indicated, selected, presses) in [
            (true, 100., 500., 1),
            (true, 100.25, 500., 0),
            (true, 3000., 2000., 0),
            (true, -120., 300., 1),
            (true, f32::NAN, 3000., 0),
            (true, 200., f32::INFINITY, 0),
            (false, 6000., 7000., 0),
        ] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, if ground { 13. } else { 10. });
            sim.set_float(fd.capture.indicated.name, 0, indicated);
            sim.set_float(fd.capture.selected.name, 0, selected);
            fd.update(&sim, true, ground);
            sim.set_float(fd.capture.selected.name, 0, 10000.);
            for _ in 0..6 {
                fd.update(&sim, true, ground);
            }
            assert_eq!(sim.pressed.borrow().as_slice(), vec![ARM; presses]);
            assert_eq!(sim.value(fd.capture.selected.name).writes, 0);
            assert_eq!(sim.value(fd.capture.indicated.name).writes, 0);
            assert_eq!(sim.value(fd.capture.armed.name).writes, 0);
        }
    }

    #[test]
    fn altitude_arm_does_not_toggle_other_modes_or_require_the_command() {
        let c = Capture::default();
        for (r, value) in [
            (c.failure, 6),
            (c.armed, 1),
            (c.altitude, 1),
            (c.altitude, 2),
            (c.approach, 1),
            (c.glideslope, 2),
        ] {
            let (mut fd, sim) = idle();
            select(&fd, &sim, 13.);
            sim.set_float(fd.capture.selected.name, 0, 3000.);
            sim.set_int(r.name, 0, value);
            fd.update(&sim, true, true);
            assert_eq!(fd.target.scalar(&sim), 7.);
            assert!(sim.pressed.borrow().is_empty(), "{}", r.name);
        }
        for missing in [ARM, c.indicated.name] {
            let sim = FakeSim::new();
            sim.missing.borrow_mut().push(missing.into());
            let mut fd = Director::default();
            fd.bind(&sim);
            sim.set_int(fd.powered.name, 0, 1);
            fd.update(&sim, true, true);
            select(&fd, &sim, 13.);
            sim.set_float(fd.capture.selected.name, 0, 3000.);
            fd.update(&sim, true, true);
            assert_eq!(fd.target.scalar(&sim), 7.);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn missing_or_read_only_director_is_optional() {
        for read_only in [false, true] {
            let mut fd = Director::default();
            let sim = FakeSim::new();
            if read_only {
                sim.with(fd.target.name, |r| r.writable = false);
            } else {
                sim.missing.borrow_mut().push(fd.vertical.name.into());
            }
            fd.bind(&sim);
            assert!(!fd.available);
            fd.update(&sim, true, true);
            assert_eq!(sim.value(fd.target.name).writes, 0);
        }
    }
}
