//! SR20 AFCS power-up test. See 11934-S57 section 4, AMM 22-10
//! (16 Jan 2020) pp. 7, 8 and 28, and Garmin 190-02183-03 table 7-6.
//! This is an indication and input check. It never exercises a servo.

/// Stable numeric values for the simulator's read-only indication.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(u8)]
pub enum Phase {
    #[default]
    Off = 0,
    Align = 1,
    Checking = 2,
    Lamps = 3,
    Ready = 4,
    Failed = 5,
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Inputs {
    pub ground: bool,
    pub running: bool,
    /// Circuit power, distinct from an individual servo fault.
    pub servo_power: bool,
    pub controller: bool,
    /// At least one complete ADAHRS solution and a GIA path.
    pub solution: bool,
    pub axis_fault: bool,
    /// Grip interrupt, including a momentary press between samples.
    pub interrupted: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Preflight {
    pub phase: Phase,
    pub age: f64,
    pub passes: u32,
    pub failures: u32,
    observed: bool,
    stable: f64,
}

// 12 seconds is a representative point within the AMM's 10–15 s.
// Use a short simulation debounce for already-aligned warm resets.
const ALIGN: f64 = 0.75;
const CHECK: f64 = 12.0;
const LIMIT: f64 = 120.0;
const LAMPS: f64 = 2.0;

impl Preflight {
    fn transition(&mut self, phase: Phase) {
        self.phase = phase;
        self.stable = 0.0;
        self.age = 0.0;
    }

    pub fn testing(&self) -> bool {
        matches!(self.phase, Phase::Align | Phase::Checking)
    }

    /// Preflight never starts on an airborne load or in-flight repair.
    /// A powered, running aircraft on first observation starts checked.
    /// Once interrupted, a successful power cycle of the *servos* is
    /// needed. A screen restart or the release of AP DISC is insufficient.
    /// Return true only at the instant of success or failure.
    pub fn advance(&mut self, input: Inputs, dt: f64) -> bool {
        use Phase::*;
        if !(dt > 0.0 && dt <= 1.0) {
            return false;
        }
        let first = !std::mem::replace(&mut self.observed, true);
        if !input.servo_power {
            self.transition(Off);
            return false;
        }
        if self.phase == Failed {
            return false;
        }
        if !input.controller {
            self.transition(Off);
            return false;
        }
        if self.phase == Off {
            if !input.ground || first && input.running {
                self.transition(Ready);
                return false;
            }
            self.transition(Align);
        }
        if self.phase == Ready {
            return false;
        }
        self.age += dt;
        if self.phase == Lamps {
            if self.age + 1e-9 >= LAMPS || input.axis_fault {
                self.transition(Ready);
            }
            return false;
        }
        if input.interrupted || (self.phase == Checking && input.axis_fault) {
            return self.fail();
        }
        self.stable = if input.solution && !input.axis_fault {
            self.stable + dt
        } else {
            0.0
        };
        match self.phase {
            Align if self.stable + 1e-9 >= ALIGN => self.transition(Checking),
            Checking if self.age >= LIMIT => return self.fail(),
            Checking if self.stable + 1e-9 >= CHECK => {
                self.passes += 1;
                self.transition(Lamps);
                return true;
            }
            _ => {}
        }
        false
    }

    fn fail(&mut self) -> bool {
        self.failures += 1;
        self.transition(Phase::Failed);
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ready() -> Inputs {
        Inputs {
            ground: true,
            controller: true,
            servo_power: true,
            solution: true,
            ..Inputs::default()
        }
    }

    fn tick(t: &mut Preflight, s: Inputs, n: usize) -> usize {
        (0..n).filter(|_| t.advance(s, 0.05)).count()
    }

    #[test]
    fn waits_for_valid_solution_then_tests_and_lights_all_lamps_once() {
        let mut p = Preflight::default();
        let mut s = ready();
        s.solution = false;
        assert_eq!(tick(&mut p, s, 850), 0);
        assert_eq!(p.phase, Phase::Align);
        s.solution = true;
        tick(&mut p, s, 15);
        assert_eq!(p.phase, Phase::Checking);
        assert_eq!(tick(&mut p, s, 239), 0);
        assert_eq!(p.phase, Phase::Checking);
        assert!(p.advance(s, 0.05));
        assert_eq!(p.passes, 1);
        tick(&mut p, s, 39);
        assert_eq!(p.phase, Phase::Lamps);
        tick(&mut p, s, 1);
        assert_eq!(p.phase, Phase::Ready);
        s.interrupted = true;
        assert_eq!(tick(&mut p, s, 200), 0);
        assert_eq!((p.passes, p.failures), (1, 0));
    }

    #[test]
    fn hot_load_and_in_flight_repair_skip_the_ground_test() {
        let mut p = Preflight::default();
        let mut s = ready();
        s.running = true;
        tick(&mut p, s, 10);
        assert_eq!(p.phase, Phase::Ready);
        s.servo_power = false;
        tick(&mut p, s, 2);
        assert_eq!(p.phase, Phase::Off);
        s.servo_power = true;
        tick(&mut p, s, 20);
        assert_eq!(p.phase, Phase::Checking);
        s.ground = false;
        s.servo_power = false;
        tick(&mut p, s, 1);
        s.servo_power = true;
        assert_eq!(tick(&mut p, s, 400), 0);
        assert_eq!(p.phase, Phase::Ready);
    }

    #[test]
    fn interrupt_from_power_up_or_during_check_requires_a_servo_power_cycle() {
        for when in [0, 1, 80, 251] {
            let mut p = Preflight::default();
            let mut s = ready();
            tick(&mut p, s, when);
            s.interrupted = true;
            assert_eq!(tick(&mut p, s, 35), 1);
            s.interrupted = false;
            s.controller = false;
            tick(&mut p, s, 10);
            s.controller = true;
            assert_eq!(tick(&mut p, s, 400), 0);
            assert_eq!(p.phase, Phase::Failed);
            s.servo_power = false;
            tick(&mut p, s, 3);
            assert_eq!(tick(&mut p, ready(), 400), 1);
            assert_eq!(p.phase, Phase::Ready);
            assert_eq!((p.passes, p.failures), (1, 1));
        }
    }

    #[test]
    fn pause_gap_and_intermittent_data_cannot_pass_the_test() {
        let mut p = Preflight::default();
        let mut s = ready();
        tick(&mut p, s, 215);
        let held = p.age;
        for dt in [0., -0.1, f64::NAN, f64::INFINITY, 2.] {
            assert!(!p.advance(s, dt));
        }
        assert_eq!(held, p.age);
        s.solution = false;
        tick(&mut p, s, 1);
        s.solution = true;
        assert_eq!(tick(&mut p, s, 81), 0);
        s.solution = false;
        assert_eq!(tick(&mut p, s, 2200), 1);
        assert_eq!((p.passes, p.failures, p.phase), (0, 1, Phase::Failed));
    }

    #[test]
    fn loss_during_test_differs_from_a_later_component_failure() {
        for (start, phase) in [
            (90, Phase::Failed),
            (260, Phase::Ready),
            (340, Phase::Ready),
        ] {
            let mut p = Preflight::default();
            let mut s = ready();
            tick(&mut p, s, start);
            s.axis_fault = true;
            tick(&mut p, s, 8);
            assert_eq!(p.phase, phase);
        }
    }
}
