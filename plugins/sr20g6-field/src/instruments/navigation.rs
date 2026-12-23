//! Loss of captured en route GPS guidance. Perspective+ Guide, figure
//! 7-3 and Roll Hold. X-Plane can leave NAV coupled in DR. Request the
//! native lateral mode once. Never engage a director, set a vertical
//! mode, change the CDI, edit a route or drive a servo or an axis.
use crate::{
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};

const ROLL: &str = "sim/autopilot/wing_leveler";

#[derive(Clone, Debug)]
pub struct Reversion {
    roll: Handle,
    status: Ref,
    reference: Ref,
    bank: Ref,
    powered: Ref,
    side: Ref,
    guards: [Ref; super::OVERRIDES.len()],
    modes: [Ref; 3],
    plane: Ref,
    bound: bool,
    tracking: f64,
    pending: Option<f32>,
    /// Confirmed lateral reversions since loading the flight.
    pub count: u32,
    /// Requests that could not be applied or confirmed.
    pub blocked: u32,
    /// Simulated seconds left on the lost GPS mode indication.
    pub flash: f64,
}

impl Default for Reversion {
    fn default() -> Self {
        Self {
            roll: Handle::NULL,
            status: Ref::new("sim/cockpit2/autopilot/roll_status"),
            reference: Ref::new("sim/cockpit2/autopilot/sync_hold_roll_deg"),
            bank: Ref::new("sim/flightmodel/position/phi"),
            powered: Ref::new("sim/cockpit2/autopilot/autopilot_has_power"),
            side: Ref::new("sim/cockpit2/autopilot/autopilot_source"),
            guards: super::OVERRIDES.map(Ref::new),
            modes: [
                "sim/cockpit2/autopilot/autopilot_disconnect",
                "sim/cockpit2/autopilot/TOGA_status",
                "sim/cockpit2/autopilot/gpss_status",
            ]
            .map(Ref::new),
            plane: Ref::new("sim/operation/override/override_planepath"),
            bound: false,
            tracking: 0.0,
            pending: None,
            count: 0,
            blocked: 0,
            flash: 0.0,
        }
    }
}

impl Reversion {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.roll = sim.find_command(ROLL);
        self.bound = !self.roll.is_null()
            && [
                &mut self.status,
                &mut self.reference,
                &mut self.bank,
                &mut self.powered,
                &mut self.side,
                &mut self.plane,
            ]
            .into_iter()
            .chain(self.guards.iter_mut())
            .chain(self.modes.iter_mut())
            .all(|r| r.bind(sim))
            && self.reference.writable(sim);
    }

    pub(super) fn release(&mut self) {
        self.tracking = 0.0;
        self.pending = None;
        self.flash = 0.0;
    }

    pub(super) fn reset(&mut self) {
        self.release();
        self.count = 0;
        self.blocked = 0;
    }

    pub(super) fn free(&self, sim: &dyn Sim) -> bool {
        let mut path = [1];
        self.bound
            && self.powered.integer(sim) == 1
            && self.side.integer(sim) == 0
            && sim.get_vi(self.plane.handle, 0, &mut path) == 1
            && path[0] == 0
            && self
                .guards
                .iter()
                .chain(&self.modes)
                .all(|r| r.integer(sim) == 0)
            && self.reference.writable(sim)
    }

    /// The command can capture current bank. Reversion instead commands
    /// level even above 6 degrees. Change the reference only in confirmed
    /// ROL, only on the first frame, and only if it matches the entry bank.
    fn level(&mut self, sim: &dyn Sim, bank: f32) -> bool {
        let target = self.reference.scalar(sim);
        if target.abs() < 0.05 {
            return true;
        }
        if !target.is_finite() || (target - bank).abs() > 2.0 {
            return false;
        }
        sim.set_f(self.reference.handle, 0.0);
        self.reference.scalar(sim).abs() < 0.05
    }

    /// First half of each second, for at most ten seconds.
    pub fn show_loss(&self) -> bool {
        self.flash > 0.0 && (10.0 - self.flash).fract() < 0.5
    }
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let s = &rt.study;
    let e = &rt.eis;
    let disagreement = super::comparison::miscompare(rt);
    let n = &mut rt.instruments.navigation;
    if !n.bound
        || disagreement
        || rt.flight.active == 0.0
        || rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || !e.in_air
        || e.registered == 0.0
        || e.selected == 0.0
        || rt.refs.replay.integer(sim) != 0
        || rt.refs.paused.integer(sim) != 0
    {
        n.release();
        return;
    }
    let nav = s.nav.integer(sim);
    let mode = s.lateral.integer(sim);
    let coupled = mode == 2 && nav == 2;
    if !coupled && n.pending.is_none() && n.flash <= 0.0 {
        n.tracking = 0.0;
        return;
    }
    let usable = [
        &s.nav,
        &s.lateral,
        &s.gps_scale,
        &s.director,
        &s.servos,
        &s.source,
        &s.approach,
        &s.gs,
        &s.path,
        &s.sequencing,
    ]
    .iter()
    .all(|r| r.bound())
        && matches!(s.gps_scale.integer(sim), 0 | 1)
        && (s.director.integer(sim), s.servos.integer(sim)) == (2, 1)
        && s.source.integer(sim) == 2
        && s.approach.integer(sim) == 0
        && s.gs.integer(sim) == 0
        && s.path.integer(sim) == 0
        && s.sequencing.integer(sim) == 0
        && e.sensors.attitude[0]
        && e.sensors.air[0]
        && n.free(sim);
    let roll = usable && mode == 0 && nav == 0 && n.status.integer(sim) == 2;
    n.flash = if roll { (n.flash - dt).max(0.0) } else { 0.0 };
    if let Some(bank) = n.pending.take() {
        if roll && n.level(sim, bank) {
            n.count += 1;
            n.flash = 10.0;
        } else {
            n.blocked += 1;
        }
        return;
    }
    // Not a retry loop. Re-arm only after stable, real navigation resumes.
    if coupled && usable && e.gps_solution > 0.0 {
        n.tracking = (n.tracking + dt).min(0.5);
        return;
    }
    let armed = std::mem::take(&mut n.tracking) >= 0.5;
    if armed && coupled && e.gps_solution == 0.0 {
        let bank = n.bank.scalar(sim);
        if usable && e.gps1.integer(sim) == 6 && bank.abs() <= 25.0 {
            n.pending = Some(bank);
            sim.command_once(n.roll);
        } else {
            n.blocked += 1;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        board::Board, commands::Commands, runtime::testing::runtime, sim::fake::FakeSim, study,
    };
    use std::rc::Rc;

    fn coupled() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = runtime();
        study::start(&mut rt, &mut Board::default(), &mut Commands::default());
        rt.flight.matched = 1.0;
        rt.flight.enabled = 1.0;
        rt.flight.active = 1.0;
        rt.eis.in_air = true;
        rt.eis.registered = 1.0;
        rt.eis.gps1.bind(&*sim);
        rt.eis.gps_solution = 3.0;
        rt.eis.sensors.attitude = [true; 2];
        rt.eis.sensors.air = [true; 2];
        let n = &mut rt.instruments.navigation;
        n.bind(&*sim);
        assert!(n.bound);
        sim.set_float(n.bank.name, 0, -11.0);
        sim.set_int(n.powered.name, 0, 1);
        let s = &rt.study;
        for r in [s.nav, s.director, s.source, s.lateral] {
            sim.set_int(r.name, 0, 2);
        }
        for r in [s.gps_scale, s.servos] {
            sim.set_int(r.name, 0, 1);
        }
        for _ in 0..6 {
            step(&mut rt, 0.1);
        }
        assert!(rt.instruments.navigation.tracking >= 0.5);
        (rt, sim)
    }

    fn lose(rt: &mut Runtime, sim: &FakeSim) {
        rt.eis.gps_solution = 0.0;
        sim.set_int(rt.eis.gps1.name, 0, 6);
        step(rt, 0.025);
    }

    fn roll(rt: &mut Runtime, sim: &FakeSim, bank: f32) {
        sim.set_int(rt.study.nav.name, 0, 0);
        sim.set_int(rt.study.lateral.name, 0, 0);
        let n = &rt.instruments.navigation;
        sim.set_int(n.status.name, 0, 2);
        sim.set_float(n.reference.name, 0, bank);
        step(rt, 0.025);
    }

    #[test]
    fn captured_navigation_reverts_once_to_level_and_never_recaptures_by_itself() {
        let (mut rt, sim) = coupled();
        rt.eis.gps_solution = 2.0;
        step(&mut rt, 0.025);
        assert!(sim.pressed.borrow().is_empty());
        lose(&mut rt, &sim);
        assert_eq!(*sim.pressed.borrow(), [ROLL]);
        let reference = rt.instruments.navigation.reference.name;
        assert_eq!(sim.value(reference).writes, 0);
        roll(&mut rt, &sim, -11.3);
        assert_eq!(sim.value(reference).writes, 1);
        assert_eq!(sim.value(reference).f[0], 0.0);
        assert_eq!(rt.instruments.navigation.count, 1);
        assert!(rt.instruments.navigation.show_loss());
        sim.set_float(reference, 0, -5.0);
        rt.eis.gps_solution = 3.0;
        sim.set_int(rt.eis.gps1.name, 0, 0);
        for i in 1..=20 {
            step(&mut rt, 0.5);
            assert_eq!(rt.instruments.navigation.show_loss(), i % 2 == 0 && i < 20);
        }
        assert_eq!(rt.instruments.navigation.flash, 0.0);
        assert_eq!(*sim.pressed.borrow(), [ROLL]);
        assert_eq!(sim.value(reference).f[0], -5.0);
        assert_eq!(sim.value(reference).writes, 1);
        assert_eq!(sim.value(rt.study.servos.name).writes, 0);
        assert_eq!(sim.value(rt.study.pitchmode.name).writes, 0);
        assert_eq!(sim.value(rt.study.source.name).writes, 0);
    }

    #[test]
    fn no_mode_request_when_armed_only_or_in_another_mode_or_under_external_control() {
        for guard in 0..32 {
            let (mut rt, sim) = coupled();
            let s = &rt.study;
            let n = &mut rt.instruments.navigation;
            match guard {
                0..=8 => sim.set_int(n.guards[guard].name, 0, 1),
                9 => rt.eis.sensors.air[0] = false,
                10 => sim.set_int(n.plane.name, 0, 1),
                11 => sim.set_int(n.side.name, 0, 1),
                12 => sim.set_int(n.powered.name, 0, 0),
                13 => sim.set_int(s.gps_scale.name, 0, 2),
                14 => sim.set_int(s.servos.name, 0, 0),
                15 => sim.set_int(s.source.name, 0, 1),
                16 => sim.set_int(s.approach.name, 0, 1),
                17 => sim.set_int(s.gs.name, 0, 2),
                18 => sim.set_int(s.lateral.name, 0, 1),
                19 => sim.set_int(s.nav.name, 0, 1),
                20 => rt.eis.in_air = false,
                21 => rt.eis.sensors.attitude[0] = false,
                22 => n.tracking = 0.0,
                23 => n.bound = false,
                24 => rt.flight.enabled = 0.0,
                25 => sim.set_float(n.bank.name, 0, 26.0),
                26 => sim.with(n.reference.name, |r| r.writable = false),
                27 => sim.set_int(s.path.name, 0, 1),
                28 => sim.set_int(s.sequencing.name, 0, 1),
                _ => sim.set_int(n.modes[guard - 29].name, 0, 1),
            }
            lose(&mut rt, &sim);
            step(&mut rt, 0.1);
            assert!(sim.pressed.borrow().is_empty(), "guard {guard}");
            assert_eq!(rt.instruments.navigation.flash, 0.0);
        }
    }

    #[test]
    fn no_reference_write_after_failed_command_mode_change_or_another_writer() {
        for guard in 0..4 {
            let (mut rt, sim) = coupled();
            lose(&mut rt, &sim);
            let reference = rt.instruments.navigation.reference.name;
            match guard {
                0 => step(&mut rt, 0.025),
                1 => roll(&mut rt, &sim, 5.0),
                2 => {
                    sim.set_int(rt.study.source.name, 0, 0);
                    roll(&mut rt, &sim, -11.);
                }
                _ => {
                    sim.set_int(rt.study.director.name, 0, 0);
                    roll(&mut rt, &sim, -11.);
                }
            }
            for _ in 0..50 {
                step(&mut rt, 0.1);
            }
            assert_eq!(rt.instruments.navigation.blocked, 1);
            assert_eq!(rt.instruments.navigation.flash, 0.0);
            assert_eq!(sim.value(reference).writes, 0);
            assert_eq!(*sim.pressed.borrow(), [ROLL]);
        }
    }

    #[test]
    fn pilot_change_stops_the_lost_mode_annunciation() {
        let (mut rt, sim) = coupled();
        lose(&mut rt, &sim);
        roll(&mut rt, &sim, 0.);
        assert!(rt.instruments.navigation.show_loss());
        sim.set_int(rt.study.lateral.name, 0, 1);
        step(&mut rt, 0.025);
        assert_eq!(rt.instruments.navigation.flash, 0.0);
    }
}
