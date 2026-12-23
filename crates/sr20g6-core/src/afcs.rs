//! Automatic AP disconnect, Perspective+ pilot guide 190-02183-03, p. 415.
//! This observer never changes a flight director mode or servo state.
//! A short coincidence window allows sensor and servo flags to arrive on
//! adjacent frames. An ordinary pilot disconnect stays with the host.

pub mod esp;
pub mod lateral;
pub mod minimum;
pub mod preflight;
pub mod underspeed;

/// Currently failed equipment, independently of any pending disconnect.
/// The PFD has one status slot. Higher rows in this lookup have priority
/// over lower ones (Garmin 190-02183-03, table 7-6, in reverse order).
pub mod fault {
    pub const PITCH: u8 = 1;
    pub const ROLL: u8 = 2;
    pub const TRIM: u8 = 4;
    pub const SYSTEM: u8 = 8;

    pub fn label(mask: u8) -> Option<&'static str> {
        [
            (SYSTEM, "AFCS"),
            (TRIM, "PTRM"),
            (ROLL, "ROLL"),
            (PITCH, "PTCH"),
        ]
        .into_iter()
        .find_map(|(bit, word)| (mask & bit != 0).then_some(word))
    }

    #[cfg(test)]
    #[test]
    fn faults_share_one_slot_and_clear_independently() {
        for mask in 0..=15 {
            let expected = match mask {
                0 => None,
                1 => Some("PTCH"),
                2..=3 => Some("ROLL"),
                4..=7 => Some("PTRM"),
                _ => Some("AFCS"),
            };
            assert_eq!(label(mask), expected);
            assert_eq!(label(mask | 0x80), expected);
        }
    }
}

/// Evidence observed at the time of the disconnect. May be combined.
pub mod cause {
    pub const AIR: u8 = 1;
    pub const ATTITUDE: u8 = 2;
    pub const SYSTEM: u8 = 4;
    pub const STALL: u8 = 8;
    pub const ROLL_TRIM: u8 = 16;
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Sample {
    pub airborne: bool,
    pub servos: bool,
    /// Native disconnect sound request. Does not include an annunciator test.
    pub disconnect: bool,
    /// Confirmed servo release following a failed AP demand, never just
    /// the issue of a command. The host can cancel its own tone at release.
    pub released: bool,
    pub failures: u8,
}

/// Acknowledge with the disconnect switch or the electric pitch trim switch.
/// Pressing the AP key is a manual disengagement but is not an acknowledgement.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Control {
    Acknowledge,
    Manual,
    RollTrim,
}

#[derive(Clone, Debug, Default)]
pub struct Monitor {
    previous: Option<Sample>,
    armed: f64,
    manual: f64,
    roll_trim: f64,
    candidate: f64,
    recent: f64,
    evidence: u8,
    /// Nonzero until acknowledged or the AP is engaged again.
    pub cause: u8,
    pub age: f64,
    pub events: u32,
    pub acknowledged: u32,
    gap: f64,
    pulse: u8,
}

const WINDOW: f64 = 0.35;

impl Monitor {
    fn clear(&mut self) {
        self.cause = 0;
        self.age = 0.0;
        self.candidate = 0.0;
        self.evidence = 0;
        self.recent = 0.0;
        self.gap = 0.0;
        self.pulse = 0;
    }

    /// Suspend without erasing this flight's counters.
    pub fn release(&mut self) {
        *self = Self {
            events: self.events,
            acknowledged: self.acknowledged,
            ..Self::default()
        };
    }

    /// Observe only the leading edge. Holding a button cannot acknowledge a
    /// new event later in the flight.
    pub fn press(&mut self, control: Control) {
        if control == Control::RollTrim {
            self.roll_trim = WINDOW;
            return;
        }
        self.manual = WINDOW;
        self.candidate = 0.0;
        if control == Control::Acknowledge && self.cause != 0 {
            self.acknowledged += 1;
            self.clear();
        }
    }

    /// Alternate white on red with red on white twice per second.
    pub fn red_background(&self) -> bool {
        self.age.fract() < 0.5
    }

    /// Return true for a short continuation pulse, only after the native
    /// sound request ends. The label uses sim time. Audio spacing uses real
    /// time so time compression cannot pile several tones on each other.
    pub fn advance(&mut self, s: Sample, dt: f64, real_dt: f64) -> bool {
        if !(0.0..=1.0).contains(&dt) || !real_dt.is_finite() || real_dt < 0.0 {
            self.release();
            return false;
        }
        if dt == 0.0 {
            return false;
        }
        let old = self.previous.replace(s).unwrap_or(s);
        if s.servos && self.cause != 0 {
            self.clear();
        }
        if self.cause != 0 {
            self.age += dt;
        }
        // SR20 AMM 22-10 p. 29 also checks a real AP power loss on
        // the ground. Never carry a pending event or its evidence through
        // touchdown, lift-off, or a change of the ground indication.
        if old.airborne != s.airborne {
            self.armed = 0.0;
            self.candidate = 0.0;
            self.recent = 0.0;
            self.evidence = 0;
            self.roll_trim = 0.0;
        }
        if s.servos {
            self.candidate = 0.0;
        } else if old.servos && self.armed >= 0.25 && self.manual <= 0.0 {
            self.candidate = WINDOW;
        }
        if s.servos {
            self.armed = (self.armed + dt).min(0.25);
        } else {
            self.armed = 0.0;
        }

        let new = s.failures & !old.failures;
        if new != 0 && (s.servos || self.candidate > 0.0) {
            self.evidence = if self.recent > 0.0 {
                self.evidence | new
            } else {
                new
            };
            self.recent = WINDOW;
        }
        let mut evidence = if self.recent > 0.0 { self.evidence } else { 0 };
        if self.roll_trim > 0.0 {
            evidence |= cause::ROLL_TRIM;
        }
        // A real servo failure can coexist with an older trim fault. In
        // that case the aggregate failure bit was already present.
        let system_release = (s.failures | old.failures) & cause::SYSTEM != 0;
        // The observed attitude disagreement or LVL stall warning must
        // precede the confirmed release. A fresh coincident sensor flag
        // alone is insufficient evidence that the AP dropped itself.
        let prior = old.failures & evidence & (cause::ATTITUDE | cause::STALL) != 0;
        let confirmed =
            s.released && !s.servos && (system_release || prior || self.roll_trim > 0.0);
        if confirmed && system_release {
            evidence |= cause::SYSTEM;
        }
        if !s.airborne {
            evidence &= cause::SYSTEM;
        }
        if self.candidate > 0.0 && (s.disconnect || confirmed) && evidence != 0 {
            self.cause = evidence;
            self.events += 1;
            self.candidate = 0.0;
        }
        for timer in [
            &mut self.manual,
            &mut self.roll_trim,
            &mut self.candidate,
            &mut self.recent,
        ] {
            *timer = (*timer - dt).max(0.0);
        }

        if self.cause == 0 || s.disconnect {
            return false;
        }
        self.gap -= real_dt;
        if self.gap > 0.0 {
            return false;
        }
        // The manual specifies repetition until acknowledgement. The
        // cadence of the synthesized three-note group is approximate.
        self.pulse = (self.pulse + 1) % 3;
        self.gap = if self.pulse == 0 { 0.82 } else { 0.26 };
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const FLIGHT: Sample = Sample {
        airborne: true,
        servos: true,
        disconnect: false,
        released: false,
        failures: 0,
    };
    const LOSS: Sample = Sample {
        airborne: true,
        servos: false,
        disconnect: true,
        released: false,
        failures: cause::ATTITUDE,
    };

    fn tracking() -> Monitor {
        let mut m = Monitor::default();
        for _ in 0..10 {
            assert!(!m.advance(FLIGHT, 0.05, 0.05));
        }
        m
    }

    #[test]
    fn persistent_on_repair_until_acknowledged_without_double_tone() {
        let mut m = tracking();
        for i in 0..10 {
            assert!(!m.advance(LOSS, 0.5, 0.5));
            assert_eq!(m.cause, cause::ATTITUDE);
            assert_eq!(m.red_background(), i % 2 == 0);
        }
        let recovered = Sample {
            disconnect: false,
            failures: 0,
            ..LOSS
        };
        let mut pulses = 0;
        for _ in 0..1000 {
            pulses += i32::from(m.advance(recovered, 0.02, 0.02));
        }
        assert!((42..=47).contains(&pulses), "{pulses}");
        assert_eq!(m.events, 1);
        assert!(m.age > 24.0);
        m.press(Control::Manual);
        assert_eq!(m.cause, cause::ATTITUDE);
        m.press(Control::Acknowledge);
        m.press(Control::Acknowledge);
        assert_eq!((m.cause, m.age, m.acknowledged), (0, 0.0, 1));
        for _ in 0..10 {
            assert!(!m.advance(LOSS, 0.1, 0.1));
        }
        assert_eq!(m.events, 1);
        m.release();
        assert_eq!(m.acknowledged, 1);
    }

    #[test]
    fn confirmed_servo_release_can_outlast_a_missing_or_cancelled_native_tone() {
        let fault = Sample {
            failures: cause::SYSTEM,
            ..FLIGHT
        };
        let released = Sample {
            servos: false,
            released: true,
            ..fault
        };
        let mut m = tracking();
        m.advance(fault, 0.04, 0.04);
        assert_eq!(m.events, 0);
        assert!(m.advance(released, 0.04, 0.04));
        assert_eq!((m.cause, m.events), (cause::SYSTEM, 1));
        m.advance(LOSS, 0.04, 0.04);
        assert_eq!(m.events, 1);
        m.press(Control::Acknowledge);
        assert_eq!(m.cause, 0);
        for invalid in [
            Sample {
                failures: 0,
                ..released
            },
            Sample {
                failures: cause::ATTITUDE,
                ..released
            },
            Sample {
                released: false,
                ..released
            },
            Sample {
                airborne: false,
                ..released
            },
            Sample {
                servos: true,
                ..released
            },
        ] {
            let mut m = tracking();
            m.advance(invalid, 0.025, 0.025);
            assert_eq!(m.events, 0);
        }
        // The host can report the physical loss first and confirm FD-only
        // demand on the following frame after the breaker is reset.
        let mut m = tracking();
        m.advance(
            Sample {
                released: false,
                ..released
            },
            0.03,
            0.03,
        );
        m.advance(
            Sample {
                failures: 0,
                ..released
            },
            0.03,
            0.03,
        );
        assert_eq!(m.cause, cause::SYSTEM);
    }

    #[test]
    fn confirmed_attitude_or_level_stall_release_requires_prior_evidence() {
        for cause in [cause::ATTITUDE, cause::STALL] {
            let on = Sample {
                failures: cause,
                ..FLIGHT
            };
            let off = Sample {
                servos: false,
                released: true,
                ..on
            };
            for manual in [true, false] {
                let mut m = tracking();
                if manual {
                    m.press(Control::Acknowledge);
                }
                m.advance(on, 0.04, 0.04);
                m.advance(off, 0.04, 0.04);
                assert_eq!(m.cause, if manual { 0 } else { cause });
            }
            let mut m = tracking();
            m.advance(off, 0.04, 0.04);
            assert_eq!(m.cause, 0);
            // Native servo readback can precede confirmation of FD OFF.
            let mut m = tracking();
            m.advance(on, 0.04, 0.04);
            m.advance(
                Sample {
                    released: false,
                    ..off
                },
                0.04,
                0.04,
            );
            assert_eq!(m.cause, 0);
            m.advance(off, 0.04, 0.04);
            assert_eq!(m.cause, cause);
        }
    }

    #[test]
    fn parked_power_loss_needs_a_real_engagement_and_cannot_cross_touchdown() {
        let on = Sample {
            airborne: false,
            ..FLIGHT
        };
        for (failures, expected) in [
            (cause::SYSTEM, cause::SYSTEM),
            (cause::AIR | cause::SYSTEM, cause::SYSTEM),
            (cause::STALL | cause::ATTITUDE, 0),
            (0, 0),
        ] {
            let off = Sample {
                airborne: false,
                failures,
                ..LOSS
            };
            let mut m = Monitor::default();
            for _ in 0..10 {
                m.advance(on, 0.05, 0.05);
            }
            m.advance(off, 0.05, 0.05);
            assert_eq!(m.cause, expected);
            let mut m = tracking();
            m.advance(off, 0.05, 0.05);
            assert_eq!(m.events, 0);
            m.advance(on, 0.04, 0.04);
            m.advance(off, 0.04, 0.04);
            assert_eq!(m.events, 0);
        }
        let mut m = Monitor::default();
        for _ in 0..10 {
            m.advance(on, 0.05, 0.05);
        }
        m.press(Control::Acknowledge);
        m.advance(
            Sample {
                airborne: false,
                failures: cause::SYSTEM,
                ..LOSS
            },
            0.04,
            0.04,
        );
        assert_eq!(m.events, 0);
    }

    #[test]
    fn otherwise_a_failure_and_a_servo_edge_and_a_native_warning_are_all_required() {
        for s in [
            Sample {
                failures: 0,
                ..LOSS
            },
            Sample {
                servos: true,
                ..LOSS
            },
            Sample {
                disconnect: false,
                ..LOSS
            },
            Sample {
                airborne: false,
                ..LOSS
            },
            Sample {
                failures: cause::AIR,
                ..FLIGHT
            },
        ] {
            let mut m = tracking();
            for _ in 0..20 {
                assert!(!m.advance(s, 0.1, 0.1));
            }
            assert_eq!((m.events, m.cause), (0, 0));
        }
        let mut m = Monitor::default();
        m.advance(LOSS, 0.1, 0.1);
        m.advance(FLIGHT, 0.1, 0.1);
        m.advance(LOSS, 0.1, 0.1);
        assert_eq!(m.events, 0);
    }

    #[test]
    fn only_nearby_new_faults_are_evidence() {
        for before in [
            Sample {
                failures: cause::ATTITUDE,
                ..FLIGHT
            },
            Sample {
                failures: 0,
                ..LOSS
            },
            Sample {
                disconnect: false,
                ..LOSS
            },
        ] {
            for (frames, expected) in [(1, 1), (2, 1), (8, 0)] {
                let mut m = tracking();
                for _ in 0..frames {
                    m.advance(before, 0.05, 0.05);
                }
                m.advance(LOSS, 0.05, 0.05);
                assert_eq!(m.events, expected, "{before:?}, {frames}");
            }
        }
    }

    #[test]
    fn manual_disconnect_takes_precedence_but_roll_trim_is_automatic() {
        for c in [Control::Acknowledge, Control::Manual] {
            let mut m = tracking();
            m.press(c);
            m.advance(LOSS, 0.05, 0.05);
            assert_eq!(m.events, 0);
        }
        let mut m = tracking();
        m.press(Control::RollTrim);
        let trim = Sample {
            failures: 0,
            ..LOSS
        };
        m.advance(trim, 0.02, 0.02);
        assert_eq!(m.cause, cause::ROLL_TRIM);
        m.advance(FLIGHT, 0.02, 0.02);
        assert_eq!((m.cause, m.acknowledged), (0, 0));
        for _ in 0..15 {
            m.advance(FLIGHT, 0.04, 0.04);
        }
        m.advance(trim, 0.03, 0.03);
        assert_eq!(m.events, 1);
        assert_eq!(m.cause, 0);
    }

    #[test]
    fn repeated_alerts_pause_and_time_compression() {
        let mut m = tracking();
        for cycle in 1..=2 {
            let failed = Sample {
                failures: cause::SYSTEM | cause::STALL,
                ..LOSS
            };
            m.advance(failed, 0.02, 0.02);
            let hold = Sample {
                disconnect: false,
                ..failed
            };
            assert!(!m.advance(hold, 0.0, 0.1));
            assert_eq!(m.age, 0.0);
            assert!(m.advance(hold, 0.1, 0.025));
            for _ in 0..9 {
                assert!(!m.advance(hold, 0.1, 0.025));
            }
            assert_eq!(m.cause, cause::SYSTEM | cause::STALL);
            assert_eq!(m.events, cycle);
            m.press(Control::Acknowledge);
            for _ in 0..10 {
                m.advance(FLIGHT, 0.1, 0.1);
            }
        }
        assert_eq!(m.acknowledged, 2);
        m.advance(LOSS, 0.05, 0.05);
        m.advance(LOSS, f64::NAN, 0.02);
        assert_eq!((m.cause, m.events), (0, 3));
    }
}
