//! AFCS power-up on the ground. The native director, servo state, trim and
//! flight controls are read only. The lamp test travels to XLua separately.
use crate::{cas::sound, electrics, runtime::Runtime, sim::Sim};
use sr20g6_core::{
    afcs::{
        fault,
        preflight::{Inputs, Phase, Preflight},
    },
    elec::Breaker,
};
use std::sync::Arc;

const DISC: &str = "sim/autopilot/ap_disc_trim_interrupt";

#[derive(Clone, Debug)]
pub(crate) struct Checks {
    pub test: Preflight,
    pub alerts: u32,
    pub played: u32,
    pub inhibits: u32,
    pub(super) held: bool,
    edge: bool,
    blocked: u32,
    tone: Arc<[u8]>,
}

impl Default for Checks {
    fn default() -> Self {
        Self {
            test: Preflight::default(),
            alerts: 0,
            played: 0,
            inhibits: 0,
            held: false,
            edge: false,
            blocked: 0,
            tone: sound::preflight_alert().into(),
        }
    }
}

impl Checks {
    pub fn reset(&mut self) {
        self.test = Preflight::default();
        self.alerts = 0;
        self.played = 0;
        self.inhibits = 0;
        self.suspend();
    }
    pub fn suspend(&mut self) {
        self.edge = false;
        self.held = false;
        self.blocked = 0;
    }
}

fn pilot_panel(rt: &Runtime, sim: &dyn Sim, inhibit_airborne: bool) -> bool {
    let w = &rt.instruments.disconnect;
    rt.flight.active != 0.0
        && rt.flight.matched != 0.0
        && rt.flight.enabled != 0.0
        && rt.eis.selected != 0.0
        && rt.eis.registered != 0.0
        && rt.cas.display.iter().any(|on| *on)
        && rt.refs.replay.integer(sim) == 0
        && rt.refs.paused.integer(sim) == 0
        && (inhibit_airborne || (!rt.eis.in_air && rt.refs.on_ground.integer(sim) == 1))
        && w.side.bound()
        && w.side.integer(sim) == 0
        && rt.study.director.bound()
        && matches!(rt.study.director.integer(sim), 0 | 1)
        && rt.study.servos.bound()
        && rt.study.servos.integer(sim) == 0
        && w.interlock.available(sim)
}

/// Called before the native command. Never consumes AP DISC, trim, or
/// an input with an engaged autopilot. Inhibit only a fresh request to
/// engage during the ground test, on a confirmed dual AHRS disagreement
/// or outside the SR20 engagement envelope (11934-S57 p. 2).
/// Pass through on uncertain ownership.
pub(super) fn consume(rt: &mut Runtime, index: usize, name: &str, begin: bool, end: bool) -> bool {
    let c = &mut rt.instruments.preflight;
    if name == DISC {
        if end {
            c.held = false;
        } else if begin {
            c.held = true;
            c.edge = true;
        }
        return false;
    }
    let Some(bit) = 1u32.checked_shl(index as u32) else {
        return false;
    };
    if !begin {
        let consumed = (c.blocked & bit) != 0;
        if end {
            c.blocked &= !bit;
        }
        return consumed;
    }
    c.blocked &= !bit;
    let pft = c.test.testing() || c.test.phase == Phase::Failed;
    let inhibit_airborne = super::comparison::miscompare(rt) || super::esp::outside(rt);
    if !matches!(
        name,
        "sim/GPS/g1000n1_ap"
            | "sim/GPS/g1000n3_ap"
            | "sim/autopilot/servos_toggle"
            | "sim/autopilot/servos_on"
            | super::level::KEY
    ) || !(pft || inhibit_airborne)
        || !pilot_panel(rt, &*rt.sim, inhibit_airborne)
    {
        return false;
    }
    rt.instruments.preflight.blocked |= bit;
    rt.instruments.preflight.inhibits += 1;
    true
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let e = &rt.eis;
    if rt.flight.active == 0.0
        || rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.replay.integer(sim) != 0
        || e.registered == 0.0
        || rt.electrics.ready == 0.0
    {
        rt.instruments.preflight.suspend();
        return;
    }
    if rt.refs.paused.integer(sim) != 0 {
        return;
    }
    let controller =
        electrics::fed(rt, Breaker::Keypads) && rt.instruments.disconnect.interlock.powered(sim);
    let servo_power = electrics::fed(rt, Breaker::ApServos);
    let w = &rt.instruments.disconnect;
    let phase = rt.instruments.preflight.test.phase;
    let checking = matches!(phase, Phase::Off | Phase::Align | Phase::Checking);
    let solution = checking
        && controller
        && servo_power
        && [(Breaker::Gia1, e.gia1), (Breaker::Gia2, e.gia2)]
            .iter()
            .any(|&(cb, r)| electrics::fed(rt, cb) && r.bound() && r.integer(sim) != 6)
        && e.sensors.aligned_pair(sim);
    let axis_fault = phase != Phase::Ready
        && w.equipment(sim) & (fault::PITCH | fault::ROLL | fault::TRIM | fault::SYSTEM) != 0;
    let c = &mut rt.instruments.preflight;
    let interrupted = std::mem::take(&mut c.edge) || c.held;
    let inputs = Inputs {
        ground: rt.refs.on_ground.integer(sim) == 1,
        running: rt.flight.running == 1.0,
        servo_power,
        controller,
        solution,
        axis_fault,
        interrupted,
    };
    if c.test.advance(inputs, dt) && electrics::fed(rt, Breaker::Audio) {
        let c = &mut rt.instruments.preflight;
        c.alerts += 1;
        if sim.play_chime(&c.tone, sound::HZ) {
            c.played += 1;
        }
    }
}
