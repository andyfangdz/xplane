//! GMA 350/350c passive COM 1 connection. POH 3A-23 and Garmin
//! 190-01134-12, fail-safe operation. Pilot selector positions only.
//! No PTT, tuning, volume, radio power or copilot writes.
use crate::sim::{Ref, Sim};

const COM1: [i32; 6] = [6, 0, 1, 0, 0, 0];

#[derive(Clone, Debug)]
pub(super) struct Panel {
    choices: [Ref; 6],
    busy: [Ref; 4],
    bound: bool,
    saved: Option<[i32; 6]>,
    pub(super) direct: bool,
    pub(super) blocked: bool,
}

impl Default for Panel {
    fn default() -> Self {
        Self {
            choices: [
                Ref::new("sim/cockpit2/radios/actuators/audio_com_selection"),
                Ref::new("sim/cockpit2/radios/actuators/audio_selection_com_auto"),
                Ref::new("sim/cockpit2/radios/actuators/audio_selection_com1"),
                Ref::new("sim/cockpit2/radios/actuators/audio_selection_com2"),
                Ref::new("sim/cockpit2/radios/actuators/audio_selection_nav1"),
                Ref::new("sim/cockpit2/radios/actuators/audio_selection_nav2"),
            ],
            busy: [
                Ref::new("sim/cockpit/switches/PTT_ATC_or_intercom"),
                Ref::new("sim/atc/user_aircraft_transmitting"),
                Ref::new("sim/atc/com1_tx"),
                Ref::new("sim/atc/com2_tx"),
            ],
            bound: false,
            saved: None,
            direct: false,
            blocked: false,
        }
    }
}

impl Panel {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.bound = self
            .choices
            .iter_mut()
            .chain(&mut self.busy)
            .all(|r| r.bind(sim));
    }

    fn read(&self, sim: &dyn Sim) -> [i32; 6] {
        self.choices.map(|r| r.integer(sim))
    }

    fn can_change(&self, sim: &dyn Sim) -> bool {
        self.bound
            && self.busy.iter().all(|r| r.integer(sim) == 0)
            && self.choices.iter().all(|r| r.writable(sim))
    }

    fn select(&self, sim: &dyn Sim, values: [i32; 6]) {
        // Selecting the mic can also change listening. Set that first,
        // then compare the monitor positions to the requested ones.
        for (r, v) in self.choices.iter().zip(values) {
            if r.integer(sim) != v {
                sim.set_i(r.handle, v);
            }
        }
    }

    pub(super) fn clear(&mut self, sim: &dyn Sim, same: bool) {
        if let Some(old) = self.saved.take()
            && same
            && self.can_change(sim)
            && self.read(sim) == COM1
        {
            self.select(sim, old);
        }
        self.direct = false;
        self.blocked = false;
    }

    pub(super) fn follow(&mut self, sim: &dyn Sim, bypass: bool) {
        // The selectors form one route. Respect a subsequent instructor
        // or hardware selection and don't fight it every frame.
        if self.saved.is_some() && self.read(sim) != COM1 {
            self.direct = false;
            self.blocked = true;
            self.saved = None;
        }
        if !bypass {
            if self.saved.is_none() || self.can_change(sim) {
                self.clear(sim, true);
            }
            return;
        }
        if self.blocked || self.saved.is_some() || !self.can_change(sim) {
            return;
        }
        let old = self.read(sim);
        if !matches!(old[0], 6 | 7) || old[1..].iter().any(|v| !matches!(*v, 0 | 1)) {
            return;
        }
        self.select(sim, COM1);
        if self.read(sim) == COM1 {
            self.saved = Some(old);
            self.direct = true;
        } else {
            // Failed immediate readback. Roll back that transaction once.
            self.select(sim, old);
            self.blocked = true;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sim::fake::FakeSim;

    const DUAL: [i32; 6] = [7, 1, 0, 1, 0, 1];

    fn rig() -> (FakeSim, Panel) {
        let sim = FakeSim::new();
        let mut panel = Panel::default();
        panel.bind(&sim);
        panel.select(&sim, DUAL);
        (sim, panel)
    }

    #[test]
    fn direct_connection_and_full_restoration() {
        let (sim, mut panel) = rig();
        panel.follow(&sim, false);
        assert_eq!(panel.read(&sim), DUAL);
        panel.follow(&sim, true);
        panel.follow(&sim, true);
        assert!(panel.direct && !panel.blocked);
        assert_eq!(panel.read(&sim), COM1);
        assert!(sim.pressed.borrow().is_empty());
        panel.follow(&sim, false);
        assert!(!panel.direct && !panel.blocked);
        assert_eq!(panel.read(&sim), DUAL);
        panel.follow(&sim, true);
        panel.clear(&sim, true);
        assert_eq!(panel.read(&sim), DUAL);
        panel.follow(&sim, true);
        panel.clear(&sim, false);
        assert_eq!(panel.read(&sim), COM1);
        assert!(!panel.direct && panel.saved.is_none());
    }

    #[test]
    fn never_operate_selectors_while_keyed() {
        for (i, state) in [(0, -1), (0, 1), (1, 1), (2, 1), (3, 1)] {
            let (sim, mut panel) = rig();
            let active = panel.busy[i].name;
            sim.set_int(active, 0, state);
            panel.follow(&sim, true);
            assert_eq!(panel.read(&sim), DUAL);
            assert_eq!(sim.value(active).i[0], state);
            sim.set_int(active, 0, 0);
            panel.follow(&sim, true);
            assert_eq!(panel.read(&sim), COM1);
            sim.set_int(active, 0, state);
            panel.follow(&sim, false);
            assert_eq!(panel.read(&sim), COM1);
            assert_eq!(sim.value(active).i[0], state);
            sim.set_int(active, 0, 0);
            panel.follow(&sim, false);
            assert_eq!(panel.read(&sim), DUAL);
        }
    }

    #[test]
    fn subsequent_instructor_selection_wins() {
        let (sim, mut panel) = rig();
        panel.follow(&sim, true);
        let changed = [7, 1, 1, 1, 0, 0];
        panel.select(&sim, changed);
        panel.follow(&sim, true);
        assert!(!panel.direct && panel.blocked);
        panel.follow(&sim, true);
        panel.follow(&sim, false);
        assert_eq!(panel.read(&sim), changed);
        assert!(!panel.blocked);
        panel.follow(&sim, true);
        assert_eq!(panel.read(&sim), COM1);
        panel.follow(&sim, false);
        assert_eq!(panel.read(&sim), changed);
    }

    #[test]
    fn no_partial_route_without_all_refs_and_valid_initial_selector() {
        let (sim, mut panel) = rig();
        let nav = panel.choices[5].name;
        sim.with(nav, |ref_| ref_.writable = false);
        panel.follow(&sim, true);
        assert_eq!(panel.read(&sim), DUAL);
        sim.with(nav, |ref_| ref_.writable = true);
        sim.set_int(panel.choices[0].name, 0, 0);
        panel.follow(&sim, true);
        assert!(!panel.direct);
        sim.set_int(panel.choices[0].name, 0, 7);
        sim.missing.borrow_mut().push(panel.busy[0].name.into());
        panel.bind(&sim);
        panel.follow(&sim, true);
        assert_eq!(panel.read(&sim), DUAL);
    }
}
