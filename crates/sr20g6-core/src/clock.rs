//! Simulated time for the plugin's step, and a quiet-period watch for
//! handing a value back once another writer has let go.

/// Seconds of simulated time in one frame: the frame period times the
/// simulator's actual time ratio. At 2x or 4x acceleration the flight model
/// covers two or four times the frame period, and so must every model the
/// plugin integrates. A ratio that is missing, zero or absurd counts as 1.
pub fn sim_step(frame_s: f64, ratio: f64) -> f64 {
    let ratio = if ratio.is_finite() && ratio > 0.0 && ratio <= 64.0 {
        ratio
    } else {
        1.0
    };
    frame_s * ratio
}

/// Simulated seconds between readings of the simulator's running clock.
///
/// The frame period is wall time. The simulator runs slower than real time
/// when the frame rate is low and may call a flight loop more than once per
/// frame while accelerated, so the 1.24 session measured the period-based
/// step 1.2 times too fast at 1x and 3.9 times too fast at 4x. The clock's
/// own differences add up to exactly the simulated time that passed.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct SimClock {
    last: Option<f64>,
    /// The clock has been seen to run since the last restart.
    running: bool,
    /// Readings in a row that showed no time passing.
    still: u32,
}

/// Readings in a row without the clock moving after which it no longer
/// counts as running (a host whose clock is frozen falls back to the frame
/// period).
pub const CLOCK_STILL_CALLS: u32 = 8;

impl SimClock {
    /// The simulated seconds since the previous reading. `None` (use the
    /// frame period instead) until the clock has been seen to run, when it is
    /// invalid, when it ran backwards (a new flight) and when it has stood
    /// still for [`CLOCK_STILL_CALLS`] readings. `Some(0.0)` when no
    /// simulated time passed on a running clock (a second call in the same
    /// frame, or a reading finer than the clock's resolution).
    pub fn step(&mut self, now: f64) -> Option<f64> {
        if !now.is_finite() {
            *self = Self::default();
            return None;
        }
        let d = self.last.map(|last| now - last);
        self.last = Some(now);
        match d {
            Some(d) if d > 0.0 => {
                self.running = true;
                self.still = 0;
                Some(d)
            }
            Some(d) if d == 0.0 && self.running => {
                self.still += 1;
                if self.still >= CLOCK_STILL_CALLS {
                    self.running = false;
                    None
                } else {
                    Some(0.0)
                }
            }
            _ => {
                self.running = false;
                None
            }
        }
    }

    /// Forget the previous reading.
    pub fn reset(&mut self) {
        *self = Self::default();
    }
}

/// Seconds a condition must hold before [`Quiet::settled`] reports it.
pub const QUIET_S: f64 = 2.0;

/// Times how long a condition has held without a break.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Quiet {
    /// Seconds the condition has held.
    pub held_s: f64,
}

impl Quiet {
    /// Add `dt` seconds while `holding`, restart otherwise. True once the
    /// condition has held for [`QUIET_S`].
    pub fn settled(&mut self, holding: bool, dt: f64) -> bool {
        if holding && dt.is_finite() && dt > 0.0 {
            self.held_s += dt;
        } else if !holding {
            self.held_s = 0.0;
        }
        self.held_s >= QUIET_S
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_step_follows_simulated_time() {
        assert_eq!(sim_step(0.05, 1.0), 0.05);
        assert_eq!(sim_step(0.05, 4.0), 0.2);
        assert_eq!(sim_step(0.05, 0.5), 0.025);
        for bad in [0.0, -1.0, f64::NAN, 100.0] {
            assert_eq!(sim_step(0.05, bad), 0.05);
        }
    }

    #[test]
    fn the_running_clock_gives_simulated_seconds() {
        let mut c = SimClock::default();
        assert_eq!(c.step(100.0), None);
        // Accelerated: 0.2 simulated seconds in one frame, whatever the period.
        assert!((c.step(100.2).unwrap() - 0.2).abs() < 1e-9);
        // A second call in the same frame: no time passed.
        assert_eq!(c.step(100.2), Some(0.0));
        // A new flight restarts the clock: no step, then normal again.
        assert_eq!(c.step(3.0), None);
        assert!((c.step(3.05).unwrap() - 0.05).abs() < 1e-9);
        assert_eq!(c.step(f64::NAN), None);
        assert_eq!(c.step(4.0), None);
        c.reset();
        assert_eq!(c.step(5.0), None);
        // A clock that never moves is never trusted, and one that stops is
        // given up after a few readings.
        let mut frozen = SimClock::default();
        for _ in 0..20 {
            assert_eq!(frozen.step(0.0), None);
        }
        let mut stops = SimClock::default();
        stops.step(1.0);
        stops.step(1.1);
        for _ in 1..CLOCK_STILL_CALLS {
            assert_eq!(stops.step(1.1), Some(0.0));
        }
        assert_eq!(stops.step(1.1), None);
        assert_eq!(stops.step(1.1), None);
        // The steps add up to the time that passed.
        let mut sum = 0.0;
        for i in 1..=400 {
            sum += c.step(5.0 + f64::from(i) * 0.0125).unwrap();
        }
        assert!((sum - 5.0).abs() < 1e-9);
    }

    #[test]
    fn a_quiet_period_restarts_on_any_break() {
        let mut q = Quiet::default();
        assert!(!q.settled(true, 1.5));
        assert!(!q.settled(false, 1.0));
        assert!(!q.settled(true, 1.5));
        assert!(q.settled(true, 0.5));
        assert!(q.settled(true, f64::NAN));
    }
}
