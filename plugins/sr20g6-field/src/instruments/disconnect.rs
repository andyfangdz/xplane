//! Track the native AP and warn on a confirmed automatic disconnect.
//! Only the servo release interlock can request a native disengagement.
//! No axis, failure, engagement or acknowledgement is generated here.
use crate::{
    cas::sound,
    electrics,
    engine::models,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::{
    afcs::{Control, Monitor, Sample, cause, fault},
    elec::Breaker,
};
use std::sync::Arc;

/// Observe native switch edges, including a complete press between frames.
/// Preflight and LVL safety checks can inhibit a fresh selection.
pub(crate) const SWITCHES: &[(&str, Control)] = &[
    ("sim/autopilot/ap_disc_trim_interrupt", Control::Acknowledge),
    (
        "sim/flight_controls/pitch_trim_up_elec",
        Control::Acknowledge,
    ),
    (
        "sim/flight_controls/pitch_trim_down_elec",
        Control::Acknowledge,
    ),
    ("sim/GPS/g1000n1_ap", Control::Manual),
    ("sim/GPS/g1000n3_ap", Control::Manual),
    ("sim/autopilot/servos_toggle", Control::Manual),
    ("sim/autopilot/servos_off_any", Control::Manual),
    ("sim/autopilot/servos_fdir_off", Control::Manual),
    ("sim/autopilot/servos_yawd_off_any", Control::Manual),
    ("sim/autopilot/servos_yawd_trim_off_any", Control::Manual),
    ("sim/autopilot/servos_fdir_yawd_off", Control::Manual),
    ("sim/autopilot/servos_fdir_yawd_trim_off", Control::Manual),
    ("sim/autopilot/fdir_servos_down_one", Control::Manual),
    ("sim/flight_controls/aileron_trim_left", Control::RollTrim),
    ("sim/flight_controls/aileron_trim_right", Control::RollTrim),
    ("sim/autopilot/servos_on", Control::Manual),
    (super::level::KEY, Control::Manual),
];

#[derive(Clone, Debug)]
pub(crate) struct Warning {
    pub monitor: Monitor,
    pub(super) interlock: super::interlock::Release,
    pub acknowledgements_bound: bool,
    pub pulses: u32,
    pub played: u32,
    pub(super) native: Ref,
    pub(super) side: Ref,
    /// Includes lower-priority faults hidden by another status message.
    pub faults: u8,
    /// Signed elevator trim request reported by the coupled pilot AP.
    /// This is a status indication. It never drives a trim actuator.
    pub mistrim: i8,
    trim_request: Ref,
    /// No live AFCS status source during the three-breaker check.
    pub status_lost: bool,
    failures: [(Ref, u8); 5],
    tone: Arc<[u8]>,
}

impl Default for Warning {
    fn default() -> Self {
        Self {
            monitor: Monitor::default(),
            interlock: super::interlock::Release::default(),
            acknowledgements_bound: false,
            pulses: 0,
            played: 0,
            native: Ref::new("sim/cockpit2/autopilot/autopilot_disconnect"),
            side: Ref::new("sim/cockpit2/autopilot/autopilot_source"),
            faults: 0,
            mistrim: 0,
            trim_request: Ref::new("sim/cockpit2/autopilot/pitch_mistrim"),
            status_lost: false,
            failures: [
                ("sim/operation/failures/rel_otto", fault::SYSTEM),
                ("sim/operation/failures/rel_auto_servos", fault::SYSTEM),
                ("sim/operation/failures/rel_servo_ailn", fault::ROLL),
                ("sim/operation/failures/rel_servo_elev", fault::PITCH),
                ("sim/operation/failures/rel_trim_elv", fault::TRIM),
            ]
            .map(|(name, bit)| (Ref::new(name), bit)),
            tone: sound::disconnect_pulse().into(),
        }
    }
}

impl Warning {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.interlock.bind(sim);
        self.native.bind(sim);
        self.side.bind(sim);
        self.trim_request.bind(sim);
        for (r, _) in &mut self.failures {
            r.bind(sim);
        }
    }

    pub(super) fn equipment(&self, sim: &dyn Sim) -> u8 {
        // Count only failed (6), never armed, timed or deferred faults.
        self.failures.iter().fold(0, |mask, (r, bit)| {
            if r.bound() && r.integer(sim) == 6 {
                mask | bit
            } else {
                mask
            }
        })
    }

    pub(super) fn release(&mut self) {
        self.faults = 0;
        self.mistrim = 0;
        self.status_lost = false;
        self.interlock.clear();
        self.monitor.release();
    }

    pub(super) fn reset(&mut self) {
        self.faults = 0;
        self.mistrim = 0;
        self.status_lost = false;
        self.interlock.reset();
        self.monitor = Monitor::default();
        self.pulses = 0;
        self.played = 0;
    }
}

/// A false return passes the command through to X-Plane.
pub(crate) fn consume(rt: &mut Runtime, index: usize, begin: bool, end: bool) -> bool {
    let Some(&(name, _)) = SWITCHES.get(index) else {
        return false;
    };
    if super::preflight::consume(rt, index, name, begin, end) {
        return true;
    }
    if name == super::level::KEY {
        return super::level::consume(rt, begin, end);
    }
    if begin && name != "sim/autopilot/servos_on" {
        press(rt, index);
    }
    false
}

fn press(rt: &mut Runtime, index: usize) {
    if let Some((_, control)) = SWITCHES.get(index)
        && rt.flight.active != 0.0
        && rt.flight.matched != 0.0
        && rt.flight.enabled != 0.0
        && rt.refs.replay.integer(&*rt.sim) == 0
    {
        if *control == Control::RollTrim {
            let sim = &*rt.sim;
            if rt.refs.paused.integer(sim) != 0 || !rt.eis.in_air {
                return;
            }
            rt.instruments.disconnect.interlock.roll_trim = rt.study.servos.bound()
                && rt.study.servos.integer(sim) == 1
                && electrics::fed(rt, Breaker::RollTrim);
        }
        rt.instruments.disconnect.monitor.press(*control);
        if *control == Control::Acknowledge {
            rt.cas.outside.acknowledge();
        }
    }
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let w = &rt.instruments.disconnect;
    let servos = rt.study.servos;
    let e = &rt.eis;
    if rt.flight.active == 0.0
        || rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.replay.integer(sim) != 0
        || e.registered == 0.0
        || e.selected == 0.0
        || !rt.cas.display.iter().any(|on| *on)
    {
        rt.instruments.disconnect.release();
        return;
    }
    if rt.refs.paused.integer(sim) != 0 {
        rt.instruments.disconnect.interlock.roll_trim = false;
        return;
    }
    let faults = w.equipment(sim);
    rt.instruments.disconnect.faults = faults;
    rt.instruments.disconnect.mistrim = 0;
    // AMM 22-10 p. 29. No equipment-status label survives removal
    // of both GIA feeds together with the servo supply. The display
    // still has the disconnect alert and the underlying faults remain.
    rt.instruments.disconnect.status_lost = rt.electrics.ready != 0.0
        && [Breaker::Gia1, Breaker::Gia2, Breaker::ApServos]
            .into_iter()
            .all(|cb| !electrics::fed(rt, cb))
        && e.gia1.bound()
        && e.gia2.bound()
        && e.gia1.integer(sim) == 6
        && e.gia2.integer(sim) == 6;
    let w = &rt.instruments.disconnect;
    if !w.acknowledgements_bound
        || !w.native.bound()
        || !w.side.bound()
        || w.side.integer(sim) != 0
        || !servos.bound()
    {
        rt.instruments.disconnect.interlock.clear();
        rt.instruments.disconnect.monitor.release();
        return;
    }

    // The X1000 pilot AP can still drop on loss of the primary reference
    // when the display has already transferred to the second instrument.
    let mut failures = 0;
    let disagreement = super::comparison::miscompare(rt);
    if !e.sensors.attitude[0] || disagreement {
        failures |= cause::ATTITUDE;
    }
    if !e.sensors.air[0] {
        failures |= cause::AIR;
    }
    if faults != 0 {
        failures |= cause::SYSTEM;
    }
    if rt.cas.stall.bound() && rt.cas.stall.integer(sim) == 1 && electrics::stall_detector(rt) {
        failures |= cause::STALL;
    }
    // Read the physical servo state before issuing any request. The
    // interlock confirms release only from a subsequent observation.
    let engaged = servos.integer(sim) == 1;
    let disconnect = w.native.integer(sim) == 1;
    // On KEYPADS / AP CTRL loss the simulator can report selector 2
    // for one more frame while the controller is already shutting down.
    // An unpowered controller does not constitute a refused command.
    // Keep observing the actual servo drop for the automatic warning.
    let controller_down = faults & fault::SYSTEM != 0
        && (!electrics::fed(rt, Breaker::Keypads) || !w.interlock.powered(sim));
    // X-Plane has already evaluated sustained pitch servo effort.
    // Only accept the published down/up states, never a raw demand,
    // a stale indication after disconnect or an unpowered director.
    if engaged
        && !controller_down
        && !w.status_lost
        && w.interlock.powered(sim)
        && rt.study.director.bound()
        && rt.study.director.integer(sim) == 2
        && w.trim_request.bound()
    {
        rt.instruments.disconnect.mistrim = match w.trim_request.integer(sim) {
            -1 => -1,
            1 => 1,
            _ => 0,
        };
    }
    let interlock = &mut rt.instruments.disconnect.interlock;
    let previous = interlock.confirmed;
    // A parked pilot AP can also retain selection 2 through a power
    // interruption. Clear the demand before a ground PFT can restart.
    let ground = rt.refs.on_ground.bound() && rt.refs.on_ground.integer(sim) == 1;
    if (e.in_air || ground)
        && !controller_down
        && rt.study.director.bound()
        && dt > 0.0
        && dt <= 1.0
    {
        interlock.observe(
            sim,
            dt,
            faults,
            rt.study.director.integer(sim),
            engaged,
            disagreement,
        );
    } else {
        interlock.clear();
    }
    let s = Sample {
        airborne: e.in_air,
        servos: engaged,
        disconnect,
        released: interlock.confirmed != previous,
        failures,
    };
    let real_dt = dt / models::time_ratio(rt).max(1.0);
    if rt.instruments.disconnect.monitor.advance(s, dt, real_dt)
        && electrics::fed(rt, Breaker::Audio)
    {
        let w = &mut rt.instruments.disconnect;
        w.pulses += 1;
        if sim.play_chime(&w.tone, sound::HZ) {
            w.played += 1;
        }
    }
}

pub(crate) fn releases(rt: &Runtime) -> u32 {
    rt.instruments.disconnect.interlock.confirmed
}

pub(crate) fn blocked(rt: &Runtime) -> u32 {
    rt.instruments.disconnect.interlock.blocked
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{runtime::testing::runtime, sim::fake::FakeSim};
    use std::rc::Rc;

    fn tracking() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = runtime();
        rt.flight.enabled = 1.0;
        rt.flight.active = 1.0;
        rt.flight.matched = 1.0;
        rt.eis.in_air = true;
        rt.eis.registered = 1.0;
        rt.eis.selected = 1.0;
        rt.cas.display = [true, false];
        rt.electrics.ready = 1.0;
        rt.electrics.model.fed[Breaker::Audio.index()] = true;
        rt.eis.sensors.attitude = [true; 2];
        rt.eis.sensors.air = [true; 2];
        rt.study.servos.bind(&*sim);
        rt.instruments.disconnect.bind(&*sim);
        rt.instruments.disconnect.acknowledgements_bound = true;
        sim.set_int(rt.study.servos.name, 0, 1);
        for _ in 0..10 {
            step(&mut rt, 0.05);
        }
        (rt, sim)
    }

    fn trip(rt: &mut Runtime, sim: &FakeSim) {
        sim.set_int(rt.study.servos.name, 0, 0);
        sim.set_int(rt.instruments.disconnect.native.name, 0, 1);
        rt.eis.sensors.attitude[0] = false;
        rt.eis.sensors.air[0] = false;
        step(rt, 0.05);
    }

    #[test]
    fn mistrim_tracks_the_pilot_servo_and_cannot_latch_after_release() {
        let (mut rt, sim) = tracking();
        rt.study.director.bind(&*sim);
        sim.set_int(rt.study.director.name, 0, 2);
        let power = "sim/cockpit2/autopilot/autopilot_has_power";
        sim.set_int(power, 0, 1);
        let demand = rt.instruments.disconnect.trim_request.name;
        for (input, seen) in [(1, 1), (0, 0), (-1, -1), (-2, 0), (3, 0), (1, 1)] {
            sim.set_int(demand, 0, input);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.mistrim, seen);
            assert_eq!(rt.instruments.disconnect.faults, 0);
        }
        for (name, good, lost) in [
            (rt.instruments.disconnect.side.name, 0, 1),
            (power, 1, 0),
            (rt.study.director.name, 2, 1),
            (rt.study.servos.name, 1, 0),
        ] {
            sim.set_int(name, 0, lost);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.mistrim, 0, "{name}");
            sim.set_int(name, 0, good);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.mistrim, 1, "{name}");
        }
        rt.flight.active = 0.;
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.disconnect.mistrim, 0);
    }

    #[test]
    fn real_drop_warns_until_an_observed_acknowledgement() {
        for key in 0..3 {
            let (mut rt, sim) = tracking();
            trip(&mut rt, &sim);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 3);
            rt.eis.sensors.air[0] = true;
            rt.eis.sensors.attitude[0] = true;
            for _ in 0..100 {
                step(&mut rt, 0.1);
            }
            assert!(sim.chimes.borrow().is_empty());
            sim.set_int(rt.instruments.disconnect.native.name, 0, 0);
            rt.electrics.model.fed[Breaker::Audio.index()] = false;
            for _ in 0..40 {
                step(&mut rt, 0.1);
            }
            assert!(sim.chimes.borrow().is_empty());
            rt.electrics.model.fed[Breaker::Audio.index()] = true;
            for _ in 0..40 {
                step(&mut rt, 0.1);
            }
            let n = sim.chimes.borrow().len();
            assert!((7..=10).contains(&n));
            assert_eq!(rt.instruments.disconnect.played as usize, n);
            assert_eq!(rt.instruments.disconnect.pulses as usize, n);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 3);
            press(&mut rt, key);
            for _ in 0..40 {
                step(&mut rt, 0.1);
            }
            assert_eq!(sim.chimes.borrow().len(), n);
            assert!(sim.pressed.borrow().is_empty());
            let m = &rt.instruments.disconnect.monitor;
            assert_eq!((m.events, m.acknowledged, m.cause), (1, 1, 0));
            assert_eq!(rt.cas.played, 0.0);
        }
    }

    #[test]
    fn a_tone_for_another_program_is_acknowledged_with_the_same_switches() {
        let (mut rt, sim) = tracking();
        let heard = |rt: &mut Runtime| {
            sim.chimes.borrow_mut().clear();
            for _ in 0..40 {
                crate::cas::step(rt, 0.1);
            }
            sim.chimes.borrow().len()
        };
        rt.cas.outside.set_tone(2.0);
        assert!(heard(&mut rt) > 6);
        press(&mut rt, 0);
        assert_eq!(heard(&mut rt), 0);
        // Nothing sounds without power for the audio panel.
        rt.cas.outside.set_tone(2.0);
        rt.electrics.model.fed[Breaker::Audio.index()] = false;
        assert_eq!(heard(&mut rt), 0);
    }

    #[test]
    fn no_stale_alert_when_suspended_or_both_displays_lose_power() {
        for variant in 0..7 {
            let (mut rt, sim) = tracking();
            trip(&mut rt, &sim);
            assert_eq!(rt.instruments.disconnect.monitor.events, 1);
            match variant {
                0 => rt.cas.display = [false; 2],
                1 => rt.flight.enabled = 0.0,
                2 => rt.eis.selected = 0.0,
                3 => rt.instruments.disconnect.acknowledgements_bound = false,
                4 => sim.set_int(rt.refs.replay.name, 0, 1),
                5 => sim.set_int(rt.instruments.disconnect.side.name, 0, 1),
                _ => rt.flight.active = 0.0,
            }
            step(&mut rt, 0.1);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
            rt.instruments.disconnect.reset();
            assert_eq!(rt.instruments.disconnect.monitor.events, 0);
        }
    }

    #[test]
    fn status_tracks_each_failed_item_even_with_no_disconnect_receiver() {
        let (mut rt, sim) = tracking();
        rt.instruments.disconnect.acknowledgements_bound = false;
        let entries = rt.instruments.disconnect.failures;
        let mut held = 0;
        for ((r, _), expected) in entries.iter().zip([
            fault::SYSTEM,
            fault::SYSTEM,
            fault::ROLL,
            fault::PITCH,
            fault::TRIM,
        ]) {
            for state in [1, 2, 3, 4, 5, 7, -1, 0] {
                sim.set_int(r.name, 0, state);
                step(&mut rt, 0.05);
                assert_eq!(rt.instruments.disconnect.faults, held);
            }
            sim.set_int(r.name, 0, 6);
            held |= expected;
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.faults, held);
            assert_eq!(rt.instruments.disconnect.monitor.events, 0);
        }
        for ((r, _), mask) in entries.iter().zip([15, 7, 5, 4, 0]) {
            sim.set_int(r.name, 0, 0);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.faults, mask);
        }
        assert!(sim.pressed.borrow().is_empty());
        assert!(sim.chimes.borrow().is_empty());
    }

    #[test]
    fn repairing_and_acknowledging_are_separate_events() {
        for ack_first in [false, true] {
            let (mut rt, sim) = tracking();
            let name = rt.instruments.disconnect.failures[0].0.name;
            sim.set_int(name, 0, 6);
            sim.set_int(rt.study.servos.name, 0, 0);
            sim.set_int(rt.instruments.disconnect.native.name, 0, 1);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.faults, fault::SYSTEM);
            assert_eq!(rt.instruments.disconnect.monitor.cause, cause::SYSTEM);
            for acknowledge in [ack_first, !ack_first] {
                if acknowledge {
                    press(&mut rt, 0);
                } else {
                    sim.set_int(name, 0, 0);
                }
                step(&mut rt, 0.05);
                let w = &rt.instruments.disconnect;
                assert_eq!(w.faults != 0, acknowledge && ack_first);
                assert_eq!(w.monitor.cause != 0, !acknowledge && !ack_first);
            }
            assert_eq!(rt.instruments.disconnect.monitor.events, 1);
            assert_eq!(rt.instruments.disconnect.monitor.acknowledged, 1);
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn parked_power_loss_clears_selection_and_keeps_warning_without_gia_status() {
        let (mut rt, sim) = tracking();
        sim.set_int(rt.refs.on_ground.name, 0, 1);
        rt.eis.in_air = false;
        rt.study.director.bind(&*sim);
        sim.set_int(rt.study.director.name, 0, 2);
        sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
        rt.electrics.model.fed[Breaker::Keypads.index()] = true;
        rt.eis.gia1.bind(&*sim);
        rt.eis.gia2.bind(&*sim);
        for _ in 0..10 {
            step(&mut rt, 0.05);
        }
        sim.set_int("sim/operation/failures/rel_auto_servos", 0, 6);
        sim.set_int(rt.study.servos.name, 0, 0);
        step(&mut rt, 0.05);
        assert_eq!(
            &*sim.pressed.borrow(),
            &["sim/autopilot/fdir_servos_down_one"]
        );
        assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
        sim.set_int(rt.study.director.name, 0, 1);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.disconnect.monitor.cause, cause::SYSTEM);
        assert_eq!((releases(&rt), blocked(&rt)), (1, 0));
        sim.set_int(rt.eis.gia1.name, 0, 6);
        step(&mut rt, 0.05);
        assert!(!rt.instruments.disconnect.status_lost);
        sim.set_int(rt.eis.gia2.name, 0, 6);
        for _ in 0..140 {
            step(&mut rt, 0.05);
        }
        assert!(rt.instruments.disconnect.status_lost);
        assert_eq!(rt.instruments.disconnect.faults, fault::SYSTEM);
        assert_eq!(rt.instruments.disconnect.monitor.cause, cause::SYSTEM);
        press(&mut rt, 0);
        sim.set_int(rt.eis.gia1.name, 0, 0);
        sim.set_int(rt.eis.gia2.name, 0, 0);
        sim.set_int("sim/operation/failures/rel_auto_servos", 0, 0);
        step(&mut rt, 0.05);
        assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
        assert_eq!(rt.instruments.disconnect.monitor.acknowledged, 1);
        assert!(!rt.instruments.disconnect.status_lost);
        assert_eq!(sim.pressed.borrow().len(), 1);
    }

    #[test]
    fn transient_ap_demand_on_controller_loss_is_neither_a_request_nor_a_refusal() {
        for has_power in [0, 1] {
            let (mut rt, sim) = tracking();
            rt.study.director.bind(&*sim);
            sim.set_int(rt.study.director.name, 0, 2);
            sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, has_power);
            sim.set_int("sim/operation/failures/rel_otto", 0, 6);
            step(&mut rt, 0.025);
            sim.set_int(rt.study.director.name, 0, 0);
            sim.set_int(rt.study.servos.name, 0, 0);
            sim.set_int(rt.instruments.disconnect.native.name, 0, 1);
            step(&mut rt, 0.025);
            sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
            sim.set_int("sim/operation/failures/rel_otto", 0, 0);
            rt.electrics.model.fed[Breaker::Keypads.index()] = true;
            step(&mut rt, 0.025);
            assert_eq!(rt.instruments.disconnect.monitor.cause, cause::SYSTEM);
            assert_eq!((releases(&rt), blocked(&rt)), (0, 0));
            assert!(sim.pressed.borrow().is_empty());
        }
    }

    #[test]
    fn roll_command_disconnects_a_live_pilot_ap_once_with_no_spurious_axis_failure() {
        for (key, (_, _)) in SWITCHES
            .iter()
            .enumerate()
            .filter(|(_, (_, c))| *c == Control::RollTrim)
        {
            let (mut rt, sim) = tracking();
            rt.study.director.bind(&*sim);
            sim.set_int(rt.study.director.name, 0, 2);
            sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
            rt.electrics.model.fed[Breaker::RollTrim.index()] = true;
            press(&mut rt, key);
            step(&mut rt, 0.025);
            assert_eq!(
                &*sim.pressed.borrow(),
                &["sim/autopilot/fdir_servos_down_one"]
            );
            assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
            sim.set_int(rt.study.servos.name, 0, 0);
            sim.set_int(rt.study.director.name, 0, 1);
            step(&mut rt, 0.025);
            for _ in 0..10 {
                step(&mut rt, 0.05);
            }
            let w = &rt.instruments.disconnect;
            assert_eq!(
                (w.monitor.cause, w.monitor.events, w.faults),
                (cause::ROLL_TRIM, 1, 0)
            );
            assert_eq!((releases(&rt), blocked(&rt)), (1, 0));
            press(&mut rt, 0);
            step(&mut rt, 0.05);
            assert_eq!(rt.instruments.disconnect.monitor.cause, 0);
            assert_eq!(sim.pressed.borrow().len(), 1);
        }
    }

    #[test]
    fn trim_commands_cannot_queue_a_later_release() {
        let key = SWITCHES
            .iter()
            .position(|(_, c)| *c == Control::RollTrim)
            .unwrap();
        for variant in 0..7 {
            let (mut rt, sim) = tracking();
            rt.study.director.bind(&*sim);
            sim.set_int(rt.study.director.name, 0, 2);
            sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
            rt.electrics.model.fed[Breaker::RollTrim.index()] = true;
            match variant {
                0 => rt.eis.in_air = false,
                1 => sim.set_int(rt.refs.paused.name, 0, 1),
                2 => sim.set_int(rt.study.servos.name, 0, 0),
                3 => sim.set_int(rt.instruments.disconnect.side.name, 0, 1),
                4 => rt.electrics.model.fed[Breaker::RollTrim.index()] = false,
                5 => rt.flight.enabled = 0.0,
                _ => sim.set_int(rt.study.director.name, 0, 1),
            }
            press(&mut rt, key);
            step(&mut rt, 0.025);
            rt.eis.in_air = true;
            rt.flight.enabled = 1.0;
            rt.electrics.model.fed[Breaker::RollTrim.index()] = true;
            sim.set_int(rt.refs.paused.name, 0, 0);
            sim.set_int(rt.study.servos.name, 0, 1);
            sim.set_int(rt.study.director.name, 0, 2);
            sim.set_int(rt.instruments.disconnect.side.name, 0, 0);
            for _ in 0..10 {
                step(&mut rt, 0.05);
            }
            assert!(sim.pressed.borrow().is_empty(), "{variant}");
            assert_eq!(rt.instruments.disconnect.monitor.events, 0);
        }
    }

    #[test]
    fn manual_and_uncorroborated_disconnects_remain_native() {
        for (key, (_, control)) in SWITCHES.iter().enumerate() {
            let (mut rt, sim) = tracking();
            press(&mut rt, key);
            sim.set_int(rt.study.servos.name, 0, 0);
            sim.set_int(rt.instruments.disconnect.native.name, 0, 1);
            if *control != Control::RollTrim {
                rt.eis.sensors.attitude[0] = false;
            }
            step(&mut rt, 0.05);
            assert_eq!(
                rt.instruments.disconnect.monitor.cause,
                if *control == Control::RollTrim {
                    cause::ROLL_TRIM
                } else {
                    0
                }
            );
            assert!(sim.pressed.borrow().is_empty());
        }
    }
}
