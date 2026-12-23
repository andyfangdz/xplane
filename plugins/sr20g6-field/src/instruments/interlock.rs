//! A failed AP axis is inoperative even if the host keeps the engagement
//! request set. Request native servo release once per failed demand. The
//! host handles engagement and axes. Only dual attitude disagreement
//! calls for releasing the pilot flight director as well.
use crate::sim::{Handle, Ref, Sim};
use sr20g6_core::afcs::fault;

// servos_off_any ignores an unpowered servo still selected at 2. Step
// down the pilot unit once, strictly from 2, to leave the FD operating.
const OFF: &str = "sim/autopilot/fdir_servos_down_one";
const DIRECTOR_OFF: &str = "sim/autopilot/servos_fdir_off";

#[derive(Clone, Debug)]
pub(super) struct Release {
    command: Handle,
    director_off: Handle,
    both: bool,
    guards: [Ref; super::OVERRIDES.len()],
    plane: Ref,
    power: Ref,
    ready: bool,
    sent: bool,
    /// A fresh pilot trim command, consumed at the next sample only.
    pub roll_trim: bool,
    /// A confirmed stall warning while LVL was active.
    pub level_stall: bool,
    pending: f64,
    pub confirmed: u32,
    pub blocked: u32,
}

impl Default for Release {
    fn default() -> Self {
        Self {
            command: Handle::NULL,
            director_off: Handle::NULL,
            both: false,
            guards: super::OVERRIDES.map(Ref::new),
            plane: Ref::new("sim/operation/override/override_planepath"),
            power: Ref::new("sim/cockpit2/autopilot/autopilot_has_power"),
            ready: false,
            sent: false,
            roll_trim: false,
            level_stall: false,
            pending: 0.0,
            confirmed: 0,
            blocked: 0,
        }
    }
}

impl Release {
    pub fn bind(&mut self, sim: &dyn Sim) {
        self.command = sim.find_command(OFF);
        self.director_off = sim.find_command(DIRECTOR_OFF);
        self.ready = !self.command.is_null()
            && self.plane.bind(sim)
            && self.power.bind(sim)
            && self.guards.iter_mut().all(|r| r.bind(sim));
    }

    pub fn clear(&mut self) {
        self.roll_trim = false;
        self.level_stall = false;
        self.pending = 0.0;
        self.sent = false;
        self.both = false;
    }

    pub fn reset(&mut self) {
        self.clear();
        self.confirmed = 0;
        self.blocked = 0;
    }

    pub(super) fn powered(&self, sim: &dyn Sim) -> bool {
        self.power.bound() && self.power.integer(sim) == 1
    }

    pub(super) fn available(&self, sim: &dyn Sim) -> bool {
        let mut path = [1];
        self.ready
            && self.power.integer(sim) == 1
            && sim.get_vi(self.plane.handle, 0, &mut path) == 1
            && path[0] == 0
            && self.guards.iter().all(|r| r.integer(sim) == 0)
    }

    /// The caller has already checked the pilot side, display power, the
    /// selected aircraft, pause, playback, and the validity of both inputs.
    pub fn observe(
        &mut self,
        sim: &dyn Sim,
        dt: f64,
        faults: u8,
        mode: i32,
        servos: bool,
        disagreement: bool,
    ) {
        let trim = std::mem::take(&mut self.roll_trim) && servos;
        let level_stall = std::mem::take(&mut self.level_stall) && servos;
        if self.pending > 0.0 {
            if !servos && (mode == 0 || (!self.both && mode == 1)) {
                self.confirmed += 1;
                self.clear();
            } else {
                self.pending -= dt;
                if self.pending <= 0.0 {
                    self.blocked += 1;
                }
            }
        }
        if self.pending > 0.0 {
            return;
        }
        // Table 7-6 treats PTRM differently. Trim loss alone does not
        // require a servo release. A powered director can stay on at 1.
        let failed = faults & (fault::PITCH | fault::ROLL | fault::SYSTEM) != 0;
        let both = disagreement && matches!(mode, 1 | 2);
        if !both && !((failed || trim || level_stall) && mode == 2) {
            self.sent = false;
            return;
        }
        // A new disagreement between valid sources can supersede a
        // servo-only request. Never retry the same refused selection.
        if self.sent && self.both == both {
            return;
        }
        self.sent = true;
        self.both = both;
        let command = if both {
            self.director_off
        } else {
            self.command
        };
        if command.is_null() || !self.available(sim) {
            self.blocked += 1;
            return;
        }
        self.pending = 0.35;
        sim.command_once(command);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sim::fake::FakeSim;

    fn fixture() -> (Release, FakeSim) {
        let sim = FakeSim::default();
        let mut release = Release::default();
        release.bind(&sim);
        assert!(release.ready);
        sim.set_int(release.power.name, 0, 1);
        (release, sim)
    }

    #[test]
    fn hard_failures_get_one_release_even_when_servos_are_already_unpowered() {
        for faults in [fault::SYSTEM, fault::PITCH, fault::ROLL, 15] {
            for powered in [true, false] {
                let (mut r, sim) = fixture();
                r.observe(&sim, 0.02, 0, 2, true, false);
                r.observe(&sim, 0.02, faults, 2, powered, false);
                r.observe(&sim, 0.02, faults, 2, powered, false);
                assert_eq!(&*sim.pressed.borrow(), &[OFF]);
                assert_eq!(r.confirmed, 0);
                r.observe(&sim, 0.02, faults, 1, false, false);
                for _ in 0..8 {
                    r.observe(&sim, 0.1, faults, 1, false, false);
                    r.observe(&sim, 0.1, 0, 1, false, false);
                }
                assert_eq!((r.confirmed, r.blocked), (1, 0));
                assert_eq!(&*sim.pressed.borrow(), &[OFF]);
                r.reset();
                assert_eq!((r.confirmed, r.blocked), (0, 0));
            }
        }
    }

    #[test]
    fn normal_flight_director_trim_alone_and_missing_inputs_are_left_to_the_host() {
        for (mask, mode) in [(15, 0), (3, 1), (8, 3), (fault::TRIM, 2), (0, 2)] {
            let (mut r, sim) = fixture();
            r.observe(&sim, 0.1, mask, mode, mode == 2, false);
            assert!(sim.pressed.borrow().is_empty());
            assert_eq!((r.confirmed, r.blocked), (0, 0));
        }
    }

    #[test]
    fn every_control_override_vetoes_the_disconnect_even_if_it_then_clears() {
        let guards = Release::default().guards;
        for name in guards
            .iter()
            .map(|r| r.name)
            .chain(["sim/operation/override/override_planepath"])
        {
            let (mut r, sim) = fixture();
            sim.set_int(name, 0, 1);
            r.observe(&sim, 0.1, fault::PITCH, 2, true, false);
            sim.set_int(name, 0, 0);
            r.observe(&sim, 0.1, fault::PITCH, 2, true, false);
            assert!(sim.pressed.borrow().is_empty(), "{name}");
            assert_eq!((r.confirmed, r.blocked), (0, 1));
            r.observe(&sim, 0.1, 0, 2, true, false);
            r.observe(&sim, 0.1, fault::ROLL, 2, true, false);
            assert_eq!(&*sim.pressed.borrow(), &[OFF]);
        }
        for missing in [false, true] {
            let (mut r, sim) = fixture();
            if missing {
                r.ready = false;
            } else {
                sim.set_int(r.power.name, 0, 0);
            }
            r.observe(&sim, 0.1, fault::SYSTEM, 2, true, false);
            assert!(sim.pressed.borrow().is_empty());
            assert_eq!(r.blocked, 1);
        }
    }

    #[test]
    fn refused_command_never_repeats_and_never_counts_as_confirmed() {
        for servos in [true, false] {
            let (mut r, sim) = fixture();
            for _ in 0..200 {
                r.observe(&sim, 0.05, fault::SYSTEM, 2, servos, false);
            }
            assert_eq!(&*sim.pressed.borrow(), &[OFF]);
            assert_eq!((r.confirmed, r.blocked), (0, 1));
            r.observe(&sim, 0.05, fault::SYSTEM, 1, false, false);
            r.observe(&sim, 0.05, fault::SYSTEM, 2, true, false);
            assert_eq!(&*sim.pressed.borrow(), &[OFF, OFF]);
            r.observe(&sim, 0.05, fault::SYSTEM, 1, true, false);
            assert_eq!(r.confirmed, 0);
            r.observe(&sim, 0.05, fault::SYSTEM, 1, false, false);
            assert_eq!(r.confirmed, 1);
        }
    }
}
