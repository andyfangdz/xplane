//! SR20 11934-S57 p. 28, no ice protection. These are alert thresholds,
//! independent of the minimum permitted AP speed and of the pressure switch.
//! This module never commands a flight director, servo or control surface.

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Limits {
    pub minimum: f64,
    pub callout: f64,
}

/// Only the detents have published numbers. While the flaps are in motion
/// use the nearest detent to actual deployment, not a switch request.
pub fn limits(flaps: f64) -> Option<Limits> {
    if !(0.0..=1.0).contains(&flaps) {
        return None;
    }
    let (minimum, callout) = if flaps < 0.25 {
        (80., 85.)
    } else if flaps < 0.75 {
        (76., 80.)
    } else {
        (70., 80.)
    };
    Some(Limits { minimum, callout })
}

#[derive(Clone, Copy, Default, Debug)]
pub struct SpeedCue {
    pub limits: Option<Limits>,
    pub visible: bool,
    armed: bool,
    recovery: f64,
}

impl SpeedCue {
    /// Sample only a coupled pilot AP in flight. On entry below the callout
    /// speed show the current label without announcing a spurious crossing.
    /// A sustained recovery of two knots for a second rearms the callout.
    /// This debounce is a simulator choice. There is no delay on MINSPD.
    pub fn advance(&mut self, kias: f64, flaps: f64, dt: f64) -> bool {
        if dt == 0.0 {
            return false;
        }
        let Some(limit) =
            limits(flaps).filter(|_| (1.0..=400.0).contains(&kias) && dt > 0.0 && dt <= 1.0)
        else {
            *self = Self::default();
            return false;
        };
        self.visible = kias <= limit.minimum;
        if self.limits.replace(limit).is_none() {
            self.armed = kias > limit.callout;
        }
        if kias >= limit.callout + 2.0 {
            self.recovery = (self.recovery + dt).min(1.0);
            if self.recovery + 1e-9 >= 1.0 {
                self.armed = true;
            }
        } else {
            self.recovery = 0.0;
        }
        if self.armed && kias <= limit.callout {
            self.armed = false;
            return true;
        }
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn no_ice_protection_indications_match_each_row_on_either_side() {
        for (flap, label, voice) in [(0., 80., 85.), (0.5, 76., 80.), (1., 70., 80.)] {
            let mut cue = SpeedCue::default();
            assert!(!cue.advance(voice + 0.01, flap, 0.05));
            assert!(cue.advance(voice, flap, 0.05));
            assert!(!cue.visible);
            assert!(!cue.advance(label + 0.01, flap, 0.05));
            assert!(!cue.visible);
            for _ in 0..120 {
                assert!(!cue.advance(label, flap, 0.05));
                assert!(cue.visible);
            }
            assert!(!cue.advance(label + 0.01, flap, 0.05));
            assert!(!cue.visible);
        }
    }

    #[test]
    fn no_calls_on_join_pause_chatter_or_a_momentary_excursion() {
        let mut cue = SpeedCue::default();
        assert!(!cue.advance(78., 0., 0.1));
        assert!(!cue.advance(120., 0., 0.));
        assert!(cue.visible);
        for _ in 0..30 {
            for v in [86.9, 85., 90., 84.8] {
                assert!(!cue.advance(v, 0., 0.1));
            }
        }
        for _ in 0..10 {
            assert!(!cue.advance(87., 0., 0.1));
        }
        assert!(cue.advance(85., 0., 0.1));
        assert!(!cue.visible);
    }

    #[test]
    fn invalid_inputs_drop_both_thresholds_and_transit_uses_nearest_flap() {
        for (v, f, dt) in [
            (f64::NAN, 0., 0.1),
            (0., 0., 0.1),
            (79., 1.1, 0.1),
            (79., f64::NAN, 0.1),
            (79., 0., f64::NAN),
            (79., 0., 1.1),
        ] {
            let mut cue = SpeedCue::default();
            assert!(!cue.advance(78., 0.2499, 0.1));
            assert!(cue.visible);
            assert!(!cue.advance(78., 0.25, 0.1));
            assert!(!cue.visible);
            assert!(!cue.advance(70., 0.75, 0.1));
            assert!(cue.visible);
            assert!(!cue.advance(v, f, dt));
            assert!(cue.limits.is_none() && !cue.visible);
        }
    }
}
