//! Pilot references, Garmin 190-02183-03 table 7-2 and SR20 AMM
//! 22-10 p. 29. Observe an actual panel selection or NOSE key. Pass the
//! command through first. Adjust only a matching native reference change.
//! No periodic clamp, engagement, mode, director bar or control writes.
use crate::{
    runtime::Runtime,
    sim::{Ref, Sim},
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Pitch,
    Vs,
    Flc,
}

impl Mode {
    fn active(code: i32) -> Option<Self> {
        match code {
            3 => Some(Self::Pitch),
            4 => Some(Self::Vs),
            5 => Some(Self::Flc),
            _ => None,
        }
    }

    // Minimum, maximum, change for NOSE UP.
    fn range(self) -> (f32, f32, f32) {
        match self {
            Self::Pitch => (-15., 20., 0.5),
            Self::Vs => (-3000., 1500., 100.),
            Self::Flc => (80., 185., -1.),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{runtime::testing::runtime, sim::fake::FakeSim};
    use std::rc::Rc;

    #[test]
    fn flc_sync_accepts_only_a_matching_native_reference() {
        for (indicated, synced, expected) in [
            (0., 62., Some(80.)),
            (70.2, 70., Some(80.)),
            (79., 79., Some(80.)),
            (80., 80., None),
            (120., 120., None),
            (185., 185., None),
            (191., 191., Some(185.)),
            (120., 78., None),
            (68., 75., None),
            (0., 0., None),
            (90., f32::NAN, None),
            (f32::NAN, 62., None),
        ] {
            let event = Input::Flc { indicated };
            assert_eq!(event.correction(Mode::Flc, synced), expected);
            assert_eq!(event.correction(Mode::Vs, synced), None);
        }
    }

    #[test]
    fn respect_the_stops_and_ignore_unrelated_changes() {
        for mode in [Mode::Pitch, Mode::Vs, Mode::Flc] {
            let (lo, hi, step) = mode.range();
            for (before, up) in [(lo, step < 0.), (hi, step > 0.)] {
                let change = Input::Step { mode, before, up };
                let delta = if up { step } else { -step };
                assert_eq!(change.correction(mode, before + delta), Some(before));
                for target in [before, before - delta, before + 2. * delta, f32::NAN] {
                    assert_eq!(change.correction(mode, target), None);
                }
            }
        }
    }

    fn selecting() -> (Runtime, Rc<FakeSim>) {
        let (mut rt, sim) = runtime();
        rt.flight.enabled = 1.;
        rt.flight.active = 1.;
        rt.flight.matched = 1.;
        rt.eis.registered = 1.;
        rt.eis.selected = 1.;
        rt.eis.sensors.air[0] = true;
        rt.eis.sensors.attitude[0] = true;
        rt.instruments.references.bind(&*sim);
        rt.instruments.disconnect.bind(&*sim);
        rt.instruments.gauges[0].bind(&*sim);
        rt.study.pitchmode.bind(&*sim);
        rt.study.director.bind(&*sim);
        rt.study.servos.bind(&*sim);
        sim.set_int(rt.study.director.name, 0, 1);
        sim.set_int(rt.study.pitchmode.name, 0, 4);
        sim.set_int("sim/cockpit2/autopilot/autopilot_has_power", 0, 1);
        (rt, sim)
    }

    #[test]
    fn parked_flc_sync_then_both_directions_use_native_reference_only() {
        let (mut rt, sim) = selecting();
        let speed = rt.instruments.references.ias;
        observe(&mut rt, 0, true);
        sim.set_int(rt.study.pitchmode.name, 0, 5);
        sim.set_float(speed.name, 0, 62.);
        step(&mut rt, 0.02);
        assert_eq!(speed.scalar(&*sim), 80.);
        observe(&mut rt, 3, true);
        sim.set_float(speed.name, 0, 79.);
        step(&mut rt, 0.02);
        assert_eq!(speed.scalar(&*sim), 80.);
        observe(&mut rt, 6, true);
        sim.set_float(speed.name, 0, 81.);
        step(&mut rt, 0.02);
        assert_eq!(speed.scalar(&*sim), 81.);
        assert_eq!(rt.instruments.references.corrected, 2);
        sim.set_float(speed.name, 0, 77.);
        step(&mut rt, 0.02);
        assert_eq!(speed.scalar(&*sim), 77.);
        assert!(sim.pressed.borrow().is_empty());
    }

    #[test]
    fn flc_mode_and_speed_may_arrive_in_separate_frames() {
        for parked_zero in [false, true] {
            let (mut rt, sim) = selecting();
            let speed = rt.instruments.references.ias;
            sim.set_int(rt.refs.on_ground.name, 0, 1);
            sim.set_float(speed.name, 0, 119.);
            observe(&mut rt, 0, true);
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            step(&mut rt, 0.03);
            assert_eq!(speed.scalar(&*sim), 119.);
            if parked_zero {
                sim.set_float(speed.name, 0, 0.);
                step(&mut rt, 0.03);
                assert_eq!(speed.scalar(&*sim), 0.);
            }
            sim.set_float(speed.name, 0, 62.);
            step(&mut rt, 0.04);
            assert_eq!(speed.scalar(&*sim), 80.);
        }
    }

    #[test]
    fn an_unrelated_dial_or_mode_change_must_cancel_a_delayed_sync() {
        for event in 0..4 {
            let (mut rt, sim) = selecting();
            let speed = rt.instruments.references.ias;
            sim.set_float(speed.name, 0, 119.);
            observe(&mut rt, 0, true);
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            step(&mut rt, 0.02);
            match event {
                0 => sim.set_float(speed.name, 0, 75.),
                1 => sim.set_int(rt.study.pitchmode.name, 0, 4),
                2 => sim.set_float(speed.name, 0, 0.),
                _ => sim.set_float(speed.name, 0, 83.),
            }
            step(&mut rt, 0.02);
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            sim.set_float(speed.name, 0, 62.);
            step(&mut rt, 0.02);
            assert_eq!(speed.scalar(&*sim), 62., "case {event}");
        }
    }

    #[test]
    fn a_delayed_command_can_land_only_once_on_the_unchanged_dial() {
        let (mut rt, sim) = selecting();
        let speed = rt.instruments.references.ias;
        observe(&mut rt, 1, true);
        step(&mut rt, 0.05);
        sim.set_int(rt.study.pitchmode.name, 0, 5);
        sim.set_float(speed.name, 0, 62.);
        step(&mut rt, 0.05);
        assert_eq!(speed.scalar(&*sim), 80.);
        observe(&mut rt, 5, true);
        for _ in 0..3 {
            step(&mut rt, 0.04);
            observe(&mut rt, 5, false);
        }
        sim.set_float(speed.name, 0, 79.);
        observe(&mut rt, 5, false);
        step(&mut rt, 0.04);
        assert_eq!(speed.scalar(&*sim), 80.);
        sim.set_float(speed.name, 0, 79.);
        step(&mut rt, 0.04);
        assert_eq!(speed.scalar(&*sim), 79.);
        assert_eq!(rt.instruments.references.inputs, 2);
        assert_eq!(rt.instruments.references.corrected, 2);
    }

    #[test]
    fn do_not_use_a_stale_button_or_apply_it_to_another_mode_or_owner() {
        for i in 0..6 {
            let (mut rt, sim) = selecting();
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            let speed = rt.instruments.references.ias;
            sim.set_float(speed.name, 0, 185.);
            observe(&mut rt, 7, true);
            match i {
                0 => step(&mut rt, 0.21),
                1 => sim.set_int(rt.study.pitchmode.name, 0, 4),
                2 => {
                    sim.set_int(rt.study.director.name, 0, 2);
                    sim.set_int(rt.study.servos.name, 0, 1);
                }
                3 => sim.set_float(speed.name, 0, 181.),
                4 => rt.eis.registered = 0.,
                _ => observe(&mut rt, 4, true),
            }
            step(&mut rt, 0.01);
            assert!(rt.instruments.references.pending.is_none());
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            sim.set_int(rt.study.director.name, 0, 1);
            sim.set_int(rt.study.servos.name, 0, 0);
            rt.eis.registered = 1.;
            sim.set_float(speed.name, 0, 186.);
            step(&mut rt, 0.05);
            assert_eq!(speed.scalar(&*sim), 186.);
            assert_eq!(rt.instruments.references.corrected, 0);
        }
    }

    #[test]
    fn loss_of_authority_on_either_side_of_a_key_never_queues_a_later_write() {
        for case in 0..11 {
            let (mut rt, sim) = selecting();
            let speed = rt.instruments.references.ias;
            if case > 0 {
                observe(&mut rt, 0, true);
            }
            sim.set_int(rt.study.pitchmode.name, 0, 5);
            sim.set_float(speed.name, 0, 62.);
            match case {
                0 => (),
                1 => rt.flight.matched = 0.,
                2 => sim.set_int(rt.refs.paused.name, 0, 1),
                3 => rt.eis.sensors.air[0] = false,
                4 => rt.eis.sensors.attitude[0] = false,
                5 => sim.set_int(rt.instruments.references.mach.name, 0, 1),
                6 => sim.set_int("sim/operation/override/override_flightdir_ptch", 0, 1),
                7 => sim.set_int(rt.study.director.name, 0, 0),
                8 => sim.set_int(rt.study.servos.name, 0, 1),
                9 => sim.set_int("sim/operation/failures/rel_servo_elev", 0, 6),
                _ => sim.set_int(rt.instruments.disconnect.side.name, 0, 1),
            }
            step(&mut rt, 0.02);
            assert_eq!(speed.scalar(&*sim), 62., "case {case}");
            assert!(rt.instruments.references.pending.is_none());
        }
    }
}

pub(crate) const KEYS: &[&str] = &[
    "sim/GPS/g1000n1_flc",
    "sim/GPS/g1000n3_flc",
    "sim/autopilot/level_change",
    "sim/GPS/g1000n1_nose_up",
    "sim/GPS/g1000n3_nose_up",
    "sim/autopilot/nose_up",
    "sim/GPS/g1000n1_nose_down",
    "sim/GPS/g1000n3_nose_down",
    "sim/autopilot/nose_down",
];

#[derive(Clone, Copy, Debug)]
enum Input {
    Flc { indicated: f32 },
    Step { mode: Mode, before: f32, up: bool },
}

impl Input {
    fn correction(self, active: Mode, current: f32) -> Option<f32> {
        let (min, max, increment) = active.range();
        if !current.is_finite() {
            return None;
        }
        match self {
            Self::Flc { indicated } => {
                // At rest, X-Plane synchronizes to Vso (62 kt).
                if active != Mode::Flc
                    || !(-0.5..=230.).contains(&indicated)
                    || (current - indicated.max(62.)).abs() > 1.5
                {
                    return None;
                }
            }
            Self::Step { mode, before, up } => {
                let delta = if up { increment } else { -increment };
                if active != mode
                    || !(min..=max).contains(&before)
                    || (current - (before + delta)).abs() > 0.06
                {
                    return None;
                }
            }
        }
        let limited = current.clamp(min, max);
        (limited != current).then_some(limited)
    }
}

#[derive(Clone, Debug)]
pub(crate) struct References {
    pitch: Ref,
    vs: Ref,
    ias: Ref,
    mach: Ref,
    bound: bool,
    pending: Option<Input>,
    start: i32,
    original_kias: f32,
    pub initial: f32,
    pub readback: f32,
    owner: (i32, i32),
    remaining: f64,
    pub inputs: u32,
    pub last: u8,
    pub corrected: u32,
}

impl Default for References {
    fn default() -> Self {
        Self {
            pitch: Ref::new("sim/cockpit2/autopilot/sync_hold_pitch_deg"),
            vs: Ref::new("sim/cockpit2/autopilot/vvi_dial_fpm"),
            ias: Ref::new("sim/cockpit2/autopilot/airspeed_dial_kts"),
            mach: Ref::new("sim/cockpit2/autopilot/airspeed_is_mach"),
            bound: false,
            pending: None,
            start: 0,
            original_kias: 0.,
            initial: 0.,
            readback: 0.,
            owner: (0, 0),
            remaining: 0.,
            inputs: 0,
            last: 0,
            corrected: 0,
        }
    }
}

impl References {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        self.bound = self.mach.bind(sim)
            && [&mut self.pitch, &mut self.vs, &mut self.ias]
                .into_iter()
                .all(|r| r.bind(sim) && r.writable(sim));
    }

    fn dial(&self, mode: Mode) -> Ref {
        match mode {
            Mode::Pitch => self.pitch,
            Mode::Vs => self.vs,
            Mode::Flc => self.ias,
        }
    }

    pub(super) fn clear(&mut self) {
        self.pending = None;
    }
}

fn guard(rt: &Runtime) -> u8 {
    let sim = &*rt.sim;
    let w = &rt.instruments.disconnect;
    if !rt.instruments.references.bound
        || !rt.study.pitchmode.bound()
        || !rt.study.director.bound()
        || !rt.study.servos.bound()
        || !rt.instruments.gauges[0].bound()
    {
        1
    } else if rt.flight.enabled == 0.
        || rt.flight.active == 0.
        || rt.flight.matched == 0.
        || rt.eis.selected == 0.
        || rt.eis.registered == 0.
        || rt.refs.replay.integer(sim) != 0
        || rt.refs.paused.integer(sim) != 0
    {
        2
    } else if !w.side.bound()
        || w.side.integer(sim) != 0
        || !w.interlock.available(sim)
        || w.equipment(sim) != 0
    {
        3
    } else if !rt.eis.sensors.air[0]
        || !rt.eis.sensors.attitude[0]
        || super::comparison::miscompare(rt)
        || rt.instruments.references.mach.integer(sim) != 0
    {
        4
    } else {
        0
    }
}

pub(super) fn can_sync(rt: &Runtime) -> bool {
    guard(rt) == 0
}

pub(super) fn observe_flc(rt: &mut Runtime) {
    observe_key(rt, "sim/GPS/g1000n1_flc", true);
}

fn mode(rt: &Runtime) -> Option<Mode> {
    let sim = &*rt.sim;
    if !matches!(
        (rt.study.director.integer(sim), rt.study.servos.integer(sim)),
        (1, 0) | (2, 1)
    ) {
        return None;
    }
    Mode::active(rt.study.pitchmode.integer(sim))
}

/// Only the simulator changes modes. Some controls are dispatched after
/// the normal flight loop. Keep a request through unchanged samples only,
/// for at most 0.2 s, and discard it at the first real change.
pub(crate) fn observe(rt: &mut Runtime, index: usize, begin: bool) {
    let Some(&name) = KEYS.get(index) else {
        return;
    };
    observe_key(rt, name, begin);
}

fn observe_key(rt: &mut Runtime, name: &str, begin: bool) {
    if begin {
        rt.instruments.level.pilot_input();
        rt.instruments.references.inputs += 1;
    }
    let reason = guard(rt);
    if reason != 0 {
        rt.instruments.references.clear();
        rt.instruments.references.last = reason;
        return;
    }
    let sim = &*rt.sim;
    let active = mode(rt);
    let up = name.ends_with("nose_up");
    let selection = rt.study.pitchmode.integer(sim);
    let state = &mut rt.instruments.references;
    if !begin && state.pending.is_some() {
        // Some input paths dispatch Continue before publishing the
        // original step. Do not replace the reference being measured.
        return;
    }
    if up || name.ends_with("nose_down") {
        let Some(mode) = active else {
            state.clear();
            if begin {
                state.last = 5;
            }
            return;
        };
        let before = state.dial(mode).scalar(sim);
        let (lo, hi, step) = mode.range();
        let expected = before + if up { step } else { -step };
        if !(lo..=hi).contains(&before) || (lo..=hi).contains(&expected) {
            state.clear();
            if begin {
                state.last = 6;
            }
            return;
        }
        state.pending = Some(Input::Step { mode, before, up });
    } else if begin && active != Some(Mode::Flc) {
        state.original_kias = state.ias.scalar(sim);
        state.initial = rt.instruments.gauges[0].scalar(sim);
        state.readback = state.original_kias;
        state.pending = Some(Input::Flc {
            indicated: state.initial,
        });
    } else {
        if begin {
            state.clear();
            state.last = 5;
        }
        return;
    }
    state.owner = (rt.study.director.integer(sim), rt.study.servos.integer(sim));
    state.start = selection;
    state.remaining = 0.2;
    state.last = 7;
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    let Some(change) = rt.instruments.references.pending.take() else {
        return;
    };
    let reason = guard(rt);
    if reason != 0 {
        rt.instruments.references.last = reason;
        return;
    }
    let active = mode(rt);
    let sim = &*rt.sim;
    let selection = rt.study.pitchmode.integer(sim);
    let state = &mut rt.instruments.references;
    let owner = (rt.study.director.integer(sim), rt.study.servos.integer(sim));
    let new_fd = matches!(change, Input::Flc { .. }) && state.owner == (0, 0) && owner == (1, 0);
    if owner != state.owner && !new_fd {
        state.last = 9;
        return;
    }
    if !(dt > 0. && dt <= state.remaining + f64::EPSILON) {
        state.last = 8;
        return;
    }
    let unchanged = match change {
        Input::Step { mode, before, .. } => {
            active == Some(mode) && (state.dial(mode).scalar(sim) - before).abs() < 0.001
        }
        Input::Flc { indicated } => {
            // The X1000 can publish the new mode before the IAS dial.
            // Wait only through the previous value or a parked zero.
            // A diversion to any other mode or reference ends ownership.
            let speed = state.ias.scalar(sim);
            state.readback = speed;
            let prior = (speed - state.original_kias).abs() < 0.01;
            if active == Some(Mode::Flc) {
                state.start = selection;
                state.owner = owner;
                let parked_zero =
                    rt.refs.on_ground.integer(sim) == 1 && indicated.abs() < 1. && speed.abs() < 1.;
                (prior || parked_zero) && change.correction(Mode::Flc, speed).is_none()
            } else {
                selection == state.start && state.start != 5 && prior
            }
        }
    };
    if unchanged {
        state.remaining -= dt;
        if state.remaining > 0. {
            state.pending = Some(change);
        } else {
            state.last = 8;
        }
        return;
    }
    let Some(active) = active else {
        state.last = 9;
        return;
    };
    let dial = state.dial(active);
    let current = dial.scalar(sim);
    if let Some(target) = change.correction(active, current) {
        sim.set_f(dial.handle, target);
        if (dial.scalar(sim) - target).abs() < 0.01 {
            state.corrected += 1;
            state.last = 10;
        } else {
            state.last = 11;
        }
    } else {
        state.last = 12;
    }
}
