//! Optional GFC 700 underspeed protection for the non-ice SR20.
//!
//! SR20 11934-S57 pp. 27–29 controls mode classification and the speed
//! schedule. The control gains, filters, handback margin and timing are a
//! simulator model. They are not Garmin flight control software.
use super::minimum::limits;

// This installation uses the same 7° reference in TO and GA.
const TO_GA_PITCH: f64 = 7.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Critical,
    Speed,
}

impl Kind {
    /// This SR20 supplement puts FLC in the second group.
    pub fn mode(code: i32) -> Option<Self> {
        match code {
            6 | 8 | 10 => Some(Self::Critical),      // ALT, GS/GP, TO/GA
            3 | 4 | 5 | 9 | 20 => Some(Self::Speed), // PIT, VS, FLC, VNAV
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Input {
    pub kias: f64,
    pub flaps: f64,
    pub warning: bool,
    pub pitch: f64,
    pub vertical: i32,
    pub lateral: i32,
    pub fpm: f64,
    /// Difference between the held and measured altitude in ALT.
    pub altitude_error: f64,
    pub selected_fpm: f64,
    pub selected_pitch: f64,
    pub bar: f64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Guidance {
    pub kind: Kind,
    pub kias: f64,
    pub pitch: f64,
    pub repeat: bool,
    /// Original reference is again being tracked through the pitch channel.
    pub capturing: bool,
}

#[derive(Debug, Clone)]
struct Hold {
    kind: Kind,
    vertical: i32,
    lateral: i32,
    target: f64,
    pitch: f64,
    warning: bool,
    repeat: f64,
    recovered: f64,
    /// Time in the final high-speed part of a VS recapture.
    returning: f64,
    entry_bias: f64,
    /// Additional nose-down demand for a persistent shortfall in VS.
    speed_integral: f64,
    overrun: f64,
    capturing: bool,
    confirm: f64,
    integral: f64,
    previous: f64,
    pitch_rate: f64,
    prior_fpm: f64,
    fpm_rate: f64,
}

impl Hold {
    /// An increasing speed alone can result from descending. Use the
    /// measured climb and IAS trend to distinguish an addition of power
    /// from a continued descent at idle. The kinetic term estimates the
    /// rate of change of v²/(2g) in ft/min with IAS in knots.
    fn begin_capture(&mut self, s: Input, rate: f64, dt: f64) {
        let closing = s.kias - self.target;
        let specific_rate = s.fpm + (60. * 1.68781_f64.powi(2) / 32.174) * s.kias * rate;
        let enabled = match self.vertical {
            6 => {
                !s.warning
                    && closing > 0.2
                    && (rate >= 1.4
                        || specific_rate > 100.
                        || (s.altitude_error <= 55. && s.fpm >= -120.))
            }
            4 => closing > 0.6 && specific_rate >= s.selected_fpm - 100.,
            _ => false,
        };
        let lost = if self.kind == Kind::Critical {
            s.warning
        } else {
            closing < -0.25
        };
        if self.capturing && lost {
            self.capturing = false;
            self.recovered = 0.;
            self.confirm = 0.;
            self.repeat = 0.;
            self.integral = 0.;
            if self.kind == Kind::Critical {
                self.target = s.kias;
            }
        } else if !self.capturing {
            self.confirm = if enabled { self.confirm + dt } else { 0. };
            if self.confirm >= 0.18 {
                self.capturing = true;
                self.recovered = 0.;
            }
        }
    }

    /// Stay with the selected VS while the pitch servo is still carrying
    /// a large sustained demand. Releasing on speed alone can let pitch
    /// rebound several seconds later as the native trim starts to move.
    /// Bound this extension in both speed and time. Fade out the accumulated
    /// correction before the outer limit. Never change the pilot's dial.
    fn vs_return(&mut self, excess: f64, dt: f64) -> bool {
        if self.vertical != 4 || !self.capturing || excess < 13. {
            self.returning = 0.;
            return excess >= 13.;
        }
        self.returning = (self.returning + dt).min(8.);
        self.returning >= 8. || excess >= 22.
    }

    fn vs_weight(&self, excess: f64) -> f64 {
        let speed = (22. - excess) / 5.;
        let time = (8. - self.returning) / 4.;
        speed.min(time).clamp(0., 1.)
    }

    /// Follow the original altitude or VS through the change in power.
    /// Convert the remaining climb-rate error into a flight path angle
    /// and lead the pitch response. Limit windup as trim catches up.
    fn capture_pitch(&mut self, s: Input, limit: f64, dt: f64) -> f64 {
        let climb = if s.vertical == 6 {
            (s.altitude_error * 10.).clamp(-500., 760.)
        } else {
            s.selected_fpm
        };
        let slope = s.kias * 1.85;
        let path = ((climb - s.fpm) / slope).clamp(-8., 8.);
        let lead = if s.vertical == 4 {
            // During the power change the airplane can still be below
            // the selected VS but gaining several hundred ft/min each
            // second. Start unloading before crossing the reference.
            // With nose-up trim the airplane can continue pitching up
            // well after the bar moves below the nose. Integrate the
            // projected VS error, not just the error after crossing.
            // Two seconds of look-ahead at the filtered acceleration
            // leave the correction at zero on a steady shortfall.
            let trend = self.fpm_rate / slope;
            let projected = path - 2. * trend;
            self.integral = (self.integral + projected * dt * 0.9).clamp(-6.5, 0.);
            1.6 * self.pitch_rate + 3.1 * trend
        } else {
            0.55 * self.pitch_rate
        };
        let weight = if s.vertical == 4 {
            self.vs_weight(s.kias - self.target)
        } else {
            1.
        };
        (s.pitch + path + weight * self.integral - lead).min(limit)
    }
}

#[derive(Clone, Debug, Default)]
pub struct Protection {
    prior: Option<f64>,
    rate: f64,
    /// Prior sustained loss of airspeed in kt/s, bounded separately
    /// from the instantaneous estimate used to control the bar.
    deceleration: f64,
    armed_s: f64,
    active: Option<Hold>,
}

impl Protection {
    pub fn reset(&mut self) {
        *self = Self::default();
    }

    pub fn advance(&mut self, s: Input, dt: f64) -> Option<Guidance> {
        let Some((kind, limit)) = Kind::mode(s.vertical).zip(limits(s.flaps)) else {
            self.reset();
            return None;
        };
        if !(dt > 0.
            && dt <= 0.20
            && (40.0..=230.).contains(&s.kias)
            && (-30.0..=30.).contains(&s.pitch)
            && s.fpm.abs() <= 6000.
            && s.altitude_error.is_finite()
            && s.selected_fpm.is_finite()
            && s.selected_pitch.is_finite()
            && (-45.0..=45.).contains(&s.bar)
            && matches!(s.lateral, 0 | 1 | 2 | 10 | 13 | 14 | 18))
        {
            self.reset();
            return None;
        }
        let old = self.prior.replace(s.kias)?;
        let dv = s.kias - old;
        if dv.abs() > (12. * dt).max(1.5) {
            // A new air data source or a reposition is not a crossing.
            self.reset();
            return None;
        }
        // A single short sample can move measured speed through the
        // floor. Use only the preceding trend to confirm a fast entry.
        let prior_loss = (-self.rate).clamp(0., 1.5);
        self.deceleration += (prior_loss - self.deceleration) * dt / (0.35 + dt);
        self.rate += (dv / dt - self.rate) * dt / (0.31 + dt);
        self.rate = self.rate.clamp(-8., 8.);
        let min = limit.minimum;
        if self.active.is_none() {
            if s.kias > min + 1. && (kind == Kind::Speed || !s.warning) {
                self.armed_s = (self.armed_s + dt).min(1.);
            }
            let trigger = match kind {
                Kind::Critical => s.warning && s.kias < min + 10.,
                Kind::Speed => s.kias <= min && self.rate <= 0.,
            };
            if self.armed_s < 0.4 || !trigger {
                return None;
            }
            // In speed-limited modes X-Plane can already be pushing
            // the nose down with its pitch bar still several degrees
            // high. Remove the old reference progressively to avoid
            // a second pitch-down step from the same servo.
            let entry_bias = if kind == Kind::Speed {
                ((s.bar - s.pitch) * 0.8).clamp(0., 3.0)
            } else {
                0.
            };
            self.active = Some(Hold {
                kind,
                vertical: s.vertical,
                lateral: s.lateral,
                target: if kind == Kind::Critical { s.kias } else { min },
                pitch: s.pitch + entry_bias,
                // On a fast VS crossing the aircraft can lose two
                // more knots before the pitch changes. Preload only
                // the initial demand, never the bar itself. Release
                // this transient even if IAS then stays at MINSPD.
                entry_bias: if s.vertical == 4 {
                    // The largest losses come from entering the hold
                    // near one knot per second. Keep the shallow entry
                    // gain and steepen it as deceleration continues.
                    let fall = (-self.rate).min(self.deceleration);
                    let excess = (fall - 0.55).max(0.);
                    entry_bias - (excess * (6. + 24. * excess)).min(7.5)
                } else {
                    entry_bias
                },
                speed_integral: 0.,
                overrun: 0.,
                capturing: false,
                confirm: 0.,
                integral: 0.,
                previous: s.pitch,
                pitch_rate: 0.,
                prior_fpm: s.fpm,
                fpm_rate: 0.,
                warning: s.warning,
                repeat: 0.,
                recovered: 0.,
                returning: 0.,
            });
        }
        let h = self.active.as_mut()?;
        if h.vertical != s.vertical || (h.kind == Kind::Critical && h.lateral != s.lateral) {
            // Never reselect the old mode when a pilot changes modes.
            self.reset();
            return None;
        }
        h.pitch_rate += ((s.pitch - h.previous) / dt - h.pitch_rate) * dt / (0.22 + dt);
        h.pitch_rate = h.pitch_rate.clamp(-7., 7.);
        h.previous = s.pitch;
        h.fpm_rate += ((s.fpm - h.prior_fpm) / dt - h.fpm_rate) * dt / (0.32 + dt);
        h.fpm_rate = h.fpm_rate.clamp(-1100., 1100.);
        h.prior_fpm = s.fpm;
        let mut target_rate = 0.;
        if kind == Kind::Critical {
            if s.warning {
                h.target = (h.target + dt).min(min + 8.);
                target_rate = 1.;
            } else if h.warning {
                h.target = s.kias + 2.;
            }
        } else {
            h.target = min;
        }
        h.warning = s.warning;
        h.begin_capture(s, self.rate, dt);

        // A signed IAS error plus a filtered speed trend produce a change
        // from measured pitch. Falling IAS calls for less pitch. Bound the
        // director's slew independently of the simulator's own servo rates.
        let error = s.kias - h.target;
        let fallback = h.vs_return(s.kias - min, dt);
        let release_s = if h.entry_bias >= 0. {
            9.
        } else if self.rate < -0.25 {
            2.8
        } else {
            1.
        };
        h.entry_bias /= 1. + dt / release_s;
        let gain = if kind == Kind::Critical { 1.55 } else { 1.15 };
        // A slow entry with substantial nose-up trim can settle several
        // knots below MINSPD with the proportional command alone. Apply
        // a bounded correction to persistent underspeed only. Let the
        // speed error unwind it as the original VS becomes sustainable.
        if s.vertical == 4 {
            let accumulated = if h.capturing {
                error.max(0.)
            } else if error < 0. {
                (error + 0.5).min(0.)
            } else {
                error
            };
            h.speed_integral = (h.speed_integral + 0.6 * accumulated * dt).clamp(-4., 0.);
        }
        let mut change =
            (gain * error + 2.6 * (self.rate - target_rate) + h.entry_bias + h.speed_integral)
                .clamp(-12., 9.);
        if kind == Kind::Critical && s.warning {
            change = change.min(-4.);
        }

        // During an ALT recovery from nearly full nose-up trim the
        // airplane may climb through the bar for several seconds.
        // Reduce the command in proportion to the sustained excess.
        // Leave the servo and the trim entirely with the simulator.
        let ceiling = if s.vertical == 10 {
            // GA has a fixed pitch reference. Recovery must not call
            // for extra pitch to regain altitude as it does in ALT.
            TO_GA_PITCH
        } else if kind == Kind::Critical {
            let excess = (s.pitch - 8.).max(0.).min((s.pitch - h.pitch).max(0.));
            h.overrun += (excess - h.overrun) * dt / (0.68 + dt);
            9. - (h.overrun * 1.35).min(5.5)
        } else {
            11.
        };
        let speed_pitch = (s.pitch + change).clamp(-12., ceiling);
        let desired = if h.capturing {
            h.capture_pitch(s, speed_pitch, dt).clamp(-12., ceiling)
        } else {
            speed_pitch
        };
        h.pitch += (desired - h.pitch).clamp(-9. * dt, 3.5 * dt);

        // Do not trade the captured airspeed straight back into a
        // large altitude error. The measured climb and remaining error
        // determine when ALT can resume. Never change the stored target.
        let achieved = match s.vertical {
            6 => s.altitude_error <= 55. && s.fpm >= -120.,
            4 => {
                (s.fpm - s.selected_fpm).abs() < 145.
                    && h.pitch_rate.abs() < 0.8
                    && (s.pitch - h.pitch).abs() < 1.4
            }
            3 => s.pitch >= s.selected_pitch - 0.55,
            10 => s.pitch >= TO_GA_PITCH - 0.5 && h.pitch >= TO_GA_PITCH - 0.5,
            _ => true,
        };
        let enough = match kind {
            Kind::Critical => s.kias > h.target + 0.5 && (achieved || s.kias >= min + 9.),
            Kind::Speed => s.kias > min + 0.8 && (achieved || fallback),
        };
        if enough && (kind == Kind::Speed || !s.warning) && self.rate > -0.45 {
            h.recovered += dt;
        } else {
            h.recovered = 0.;
        }
        if h.recovered >= 0.35 {
            self.reset();
            return None;
        }
        if !h.capturing {
            h.repeat += dt;
        }
        let repeat = kind == Kind::Critical && h.repeat >= 5.;
        if repeat {
            h.repeat -= 5.;
        }
        Some(Guidance {
            kind,
            capturing: h.capturing,
            kias: h.target,
            pitch: h.pitch,
            repeat,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(vertical: i32, kias: f64) -> Input {
        Input {
            kias,
            flaps: 0.,
            vertical,
            lateral: 1,
            warning: false,
            pitch: 5.,
            altitude_error: 15.,
            fpm: 0.,
            selected_fpm: 0.,
            selected_pitch: 5.,
            bar: 5.,
        }
    }

    fn armed(mode: i32) -> Protection {
        let mut p = Protection::default();
        for _ in 0..20 {
            assert!(p.advance(sample(mode, 83.), 0.05).is_none());
        }
        p
    }

    #[test]
    fn noncritical_waits_for_minimum_and_keeps_the_lateral_mode_available() {
        for mode in [3, 4, 5, 9, 20] {
            for (flaps, minimum) in [(0., 80.), (0.5, 76.), (1., 70.)] {
                let mut p = armed(mode);
                let mut s = sample(mode, 83.);
                s.flaps = flaps;
                while s.kias > minimum {
                    s.warning = true;
                    assert!(p.advance(s, 0.05).is_none());
                    s.kias -= 0.25;
                }
                let g = p.advance(s, 0.05).unwrap();
                assert_eq!(g.kind, Kind::Speed);
                assert_eq!(g.kias, minimum);
                assert!(g.pitch < s.pitch);
                s.lateral = 2;
                for _ in 0..120 {
                    assert!(!p.advance(s, 0.05).unwrap().repeat);
                }
                s.warning = false;
                s.kias = minimum + 1.;
                for _ in 0..10 {
                    p.advance(s, 0.05);
                }
                assert!(p.active.is_none());
            }
        }
    }

    #[test]
    fn critical_waits_for_switch_targets_plus_two_and_repeats_at_five_seconds() {
        for mode in [6, 8, 10] {
            let mut p = armed(mode);
            let mut s = sample(mode, 83.);
            for _ in 0..40 {
                s.kias -= 0.25;
                assert!(p.advance(s, 0.05).is_none());
            }
            s.warning = true;
            for _ in 0..20 {
                p.advance(s, 0.05);
            }
            assert!((p.active.as_ref().unwrap().target - 74.).abs() < 1e-6);
            s.warning = false;
            s.kias = 73.5;
            let g = p.advance(s, 0.05).unwrap();
            assert_eq!(g.kind, Kind::Critical);
            assert_eq!(g.kias, 75.5);
            let mut calls = 0;
            for _ in 0..185 {
                if p.advance(s, 0.05).unwrap().repeat {
                    calls += 1;
                }
            }
            assert_eq!(calls, 2);
            s.lateral = 0;
            assert!(p.advance(s, 0.05).is_none());
            assert!(p.active.is_none());
        }
    }

    #[test]
    fn speed_protection_never_depends_on_the_stall_switch() {
        let mut p = Protection::default();
        let mut s = sample(4, 82.);
        s.warning = true;
        for _ in 0..22 {
            assert!(p.advance(s, 0.05).is_none());
        }
        s.kias = 81.;
        assert!(p.advance(s, 0.05).is_none());
        s.kias = 80.;
        assert_eq!(p.advance(s, 0.05).unwrap().kind, Kind::Speed);
        s.kias = 81.25;
        for _ in 0..40 {
            p.advance(s, 0.05);
        }
        assert!(p.active.is_none());
    }

    #[test]
    fn reduce_the_alt_command_on_pitch_overrun_and_rejoin_near_capture() {
        let mut p = armed(6);
        let mut s = sample(6, 83.);
        for _ in 0..11 {
            s.kias -= 1.;
            p.advance(s, 0.05);
        }
        s.warning = true;
        s.pitch = 10.;
        s.altitude_error = 162.;
        p.advance(s, 0.05).unwrap();
        s.warning = false;
        s.fpm = 630.;
        for _ in 0..40 {
            s.kias += 0.2;
            s.pitch = 13.;
            s.bar = p.advance(s, 0.05).unwrap().pitch;
        }
        assert!(s.bar < 6.);
        s.altitude_error = 50.;
        for _ in 0..10 {
            p.advance(s, 0.05);
        }
        assert!(p.active.is_none());
    }

    #[test]
    fn go_around_recovery_rejoins_the_configured_bar_without_an_altitude_pull_up() {
        let mut p = armed(10);
        let mut s = sample(10, 83.);
        s.flaps = 0.5;
        s.lateral = 10;
        s.pitch = TO_GA_PITCH;
        for _ in 0..34 {
            s.kias -= 0.5;
            assert!(p.advance(s, 0.05).is_none());
        }
        s.warning = true;
        for _ in 0..16 {
            s.bar = p.advance(s, 0.05).unwrap().pitch;
        }
        assert!(s.bar < s.pitch - 3.);
        s.warning = false;
        s.pitch = 4.;
        s.altitude_error = 900.;
        for _ in 0..70 {
            s.kias += 0.1;
            let g = p.advance(s, 0.05).unwrap();
            assert_eq!(g.kind, Kind::Critical);
            assert!(!g.capturing && g.pitch <= TO_GA_PITCH);
            s.bar = g.pitch;
        }
        assert_eq!(s.bar, TO_GA_PITCH);
        s.pitch = TO_GA_PITCH;
        for _ in 0..12 {
            p.advance(s, 0.05);
        }
        assert!(p.active.is_none());
    }

    #[test]
    fn second_warning_ends_altitude_capture_and_levels_again() {
        let mut p = armed(6);
        let mut s = sample(6, 83.);
        for _ in 0..11 {
            s.kias -= 1.;
            p.advance(s, 0.05);
        }
        s.altitude_error = 125.;
        s.warning = true;
        assert!(!p.advance(s, 0.05).unwrap().capturing);
        s.warning = false;
        s.fpm = -760.;
        for _ in 0..45 {
            let g = p.advance(s, 0.05).unwrap();
            assert!(!g.capturing);
        }
        for _ in 0..34 {
            s.kias += 0.15;
            p.advance(s, 0.05).unwrap();
        }
        for _ in 0..110 {
            let g = p.advance(s, 0.05).unwrap();
            assert!(g.capturing && !g.repeat);
        }
        s.warning = true;
        let g = p.advance(s, 0.05).unwrap();
        assert!(!g.capturing && !g.repeat);
    }

    #[test]
    fn remain_at_minimum_in_descent_until_energy_returns() {
        let mut p = armed(4);
        let mut s = sample(4, 83.);
        s.fpm = -900.;
        for _ in 0..6 {
            s.kias -= 0.5;
            p.advance(s, 0.05);
        }
        assert_eq!(p.advance(s, 0.05).unwrap().kind, Kind::Speed);
        for _ in 0..50 {
            s.kias += 0.02;
            assert!(!p.advance(s, 0.05).unwrap().capturing);
        }
        for _ in 0..20 {
            s.kias += 0.17;
            p.advance(s, 0.05).unwrap();
        }
        assert!(p.advance(s, 0.05).unwrap().capturing);
        for _ in 0..18 {
            s.kias -= 0.28;
            p.advance(s, 0.05).unwrap();
        }
        assert!(!p.advance(s, 0.05).unwrap().capturing);
    }

    #[test]
    fn speed_bias_begins_at_a_fast_vs_crossing_only() {
        for (mode, rate, expected) in [(4, 1.3, -7.5), (4, 0.4, 0.), (3, 1.3, 0.)] {
            let mut p = armed(mode);
            let mut s = sample(mode, 83.);
            while s.kias > 80. {
                assert!(p.advance(s, 0.05).is_none());
                s.kias -= rate * 0.05;
            }
            s.kias = 80.;
            let g = p.advance(s, 0.05).unwrap();
            assert_eq!(g.kias, 80.);
            assert!((g.pitch - s.pitch).abs() < 0.46);
            let h = p.active.as_ref().unwrap();
            assert_eq!(h.entry_bias, expected / (1. + 0.05 / 2.8));
            assert_eq!(h.speed_integral, 0.);
            for _ in 0..120 {
                p.advance(s, 0.05).unwrap();
            }
            assert!(p.active.as_ref().unwrap().entry_bias.abs() < 0.08);
        }
    }

    #[test]
    fn crossing_on_one_airspeed_sample_cannot_preload_the_fast_vs_response() {
        for hz in [10, 20, 60, 120] {
            let dt = 1. / f64::from(hz);
            let mut p = Protection::default();
            for _ in 0..2 * hz {
                assert!(p.advance(sample(4, 81.2), dt).is_none());
            }
            let s = sample(4, 79.95);
            let g = p.advance(s, dt).unwrap();
            assert!(p.rate < -2.);
            assert_eq!(p.active.unwrap().entry_bias, 0.);
            assert!((g.pitch - s.pitch).abs() <= 9. * dt + 1e-6);
        }
    }

    #[test]
    fn persistent_vs_deficit_is_bounded_and_unwinds_without_touching_other_modes() {
        for (mode, held, final_bias) in [(4, 78., -4.), (4, 79.6, 0.), (3, 78., 0.)] {
            let mut p = armed(mode);
            let mut s = sample(mode, 80.);
            s.fpm = -800.;
            s.selected_fpm = -200.;
            for speed in [82_f64, 81., 80., 79.65, 79.3, 78.9, 78.5, 78.] {
                s.kias = speed.max(held);
                p.advance(s, 0.05);
            }
            for _ in 0..180 {
                let g = p.advance(s, 0.05).unwrap();
                assert!(!g.capturing && g.pitch >= -12.);
            }
            assert_eq!(p.active.as_ref().unwrap().speed_integral, final_bias);
            if mode != 4 {
                continue;
            }
            for _ in 0..36 {
                s.kias += 0.12;
                p.advance(s, 0.05).unwrap();
            }
            for _ in 0..120 {
                p.advance(s, 0.05).unwrap();
            }
            assert_eq!(p.active.as_ref().unwrap().speed_integral, 0.);
            s.vertical = 3;
            assert!(p.advance(s, 0.05).is_none());
            assert!(p.active.is_none());
        }
    }

    #[test]
    fn vs_lead_unloads_while_still_below_the_commanded_rate() {
        let mut s = sample(4, 80.);
        s.fpm = -400.;
        let mut p = armed(4);
        for speed in [82., 81., 80.] {
            s.kias = speed;
            p.advance(s, 0.05);
        }
        let mut h = p.active.take().unwrap();
        s.pitch = 5.;
        let steady = h.capture_pitch(s, 11., 0.05);
        h.fpm_rate = 350.;
        let accelerating = h.capture_pitch(s, 11., 0.05);
        assert!(accelerating < s.pitch && s.pitch < steady);
        h.vertical = 6;
        s.vertical = 6;
        let altitude = h.capture_pitch(s, 11., 0.05);
        h.fpm_rate = -350.;
        assert_eq!(h.capture_pitch(s, 11., 0.05), altitude);
    }

    #[test]
    fn vs_recovery_anticipates_crossing_and_releases_the_bias() {
        for hz in [20, 60, 120] {
            let mut p = armed(4);
            let mut s = sample(4, 80.);
            for kias in [82., 81., 80.] {
                s.kias = kias;
                p.advance(s, 0.05);
            }
            let mut h = p.active.take().unwrap();
            s.kias = 87.;
            s.selected_fpm = -200.;
            s.fpm = -500.;
            let dt = 1. / f64::from(hz);
            // Still descending faster than selected. With a modest
            // closing rate no additional pitch correction is needed.
            h.fpm_rate = 80.;
            for _ in 0..hz {
                h.capture_pitch(s, 11., dt);
            }
            assert_eq!(h.integral, 0.);
            // The higher acceleration on power restoration projects
            // a crossing within two seconds even at this same VS.
            h.fpm_rate = 280.;
            for _ in 0..hz {
                h.capture_pitch(s, 11., dt);
            }
            assert!((-1.47..-1.44).contains(&h.integral));
            for _ in 0..6 * hz {
                h.capture_pitch(s, 11., dt);
            }
            assert_eq!(h.integral, -6.5);
            h.fpm_rate = 0.;
            for _ in 0..5 * hz {
                h.capture_pitch(s, 11., dt);
            }
            assert_eq!(h.integral, 0.);
            assert!(h.capture_pitch(s, 11., dt) > s.pitch);
        }
    }

    fn fast_descent(hz: i32) -> (Protection, Input) {
        let dt = 1. / f64::from(hz);
        let mut p = armed(4);
        let mut s = sample(4, 83.);
        s.selected_fpm = -200.;
        s.fpm = -430.;
        for n in 1..=3 * hz {
            s.kias = 83. - f64::from(n) * dt;
            p.advance(s, dt);
        }
        assert!(p.active.is_some());
        s.fpm = -850.;
        for n in 1..=7 * hz {
            s.kias = 80. - 1.8 * (f64::from(n) * dt / 4.).min(1.);
            s.bar = p.advance(s, dt).unwrap().pitch;
        }
        for n in 1..=8 * hz {
            let elapsed = f64::from(n) * dt;
            s.kias = 78.2 + 2. * elapsed;
            s.fpm = (-850. + (elapsed - 1.).max(0.) * 170.).min(-30.);
            let g = p
                .advance(s, dt)
                .expect("large residual after the speed crossing");
            assert!(!g.repeat);
            assert!((g.pitch - s.bar).abs() <= 9. * dt + 1e-5);
            s.bar = g.pitch;
        }
        assert!(p.active.as_ref().unwrap().capturing);
        assert!(s.pitch - s.bar > 5.);
        (p, s)
    }

    #[test]
    fn late_vs_recovery_cannot_persist_or_reselect_a_pilot_mode() {
        for hz in [20, 60, 120] {
            let dt = 1. / f64::from(hz);
            let (mut p, mut s) = fast_descent(hz);
            let mut pilot = s;
            pilot.vertical = 6;
            assert!(p.clone().advance(pilot, dt).is_none());
            let mut bounded = p.clone();
            let mut prior = s.bar;
            for n in 1..=9 * hz {
                match bounded.advance(s, dt) {
                    Some(g) => {
                        assert!(g.capturing);
                        assert!((g.pitch - prior).abs() <= 9. * dt + 1e-5);
                        prior = g.pitch;
                    }
                    None => {
                        assert!((7 * hz..9 * hz).contains(&n));
                        break;
                    }
                }
            }
            assert!(bounded.active.is_none());

            // A faster acceleration reaches the outer speed limit first.
            for n in 1..=6 * hz {
                s.kias = 94.2 + f64::from(n) * dt * 2.;
                if let Some(g) = p.advance(s, dt) {
                    assert!(s.kias < 103. && g.capturing);
                } else {
                    assert!(s.kias >= 102.);
                    break;
                }
            }
            assert!(p.active.is_none());
        }
    }

    #[test]
    fn vs_correction_blends_out_and_a_normal_capture_can_return_early() {
        let (mut p, mut s) = fast_descent(60);
        let h = p.active.as_mut().unwrap();
        assert_eq!(h.vs_weight(17.), 1.);
        assert_eq!(h.vs_weight(19.5), 0.5);
        assert_eq!(h.vs_weight(22.), 0.);
        h.returning = 6.;
        assert_eq!(h.vs_weight(14.), 0.5);
        assert!(!h.vs_return(12., 0.05));
        assert_eq!(h.returning, 0.);

        // Stay below the old speed fallback throughout. Only an
        // actual capture can return the pitch channel here.
        s.kias = 92.95;
        s.fpm = -300.;
        for _ in 0..200 {
            if p.advance(s, 0.05).is_none() {
                break;
            }
        }
        assert!(p.active.is_none());
    }

    #[test]
    fn no_activation_on_a_stale_or_discontinuous_sample() {
        let mut p = Protection::default();
        let s = sample(4, 79.);
        for _ in 0..100 {
            assert!(p.advance(s, 0.05).is_none());
        }
        for fresh in [sample(4, 60.), sample(4, f64::NAN), sample(7, 79.)] {
            let mut p = armed(4);
            assert!(p.advance(fresh, 0.05).is_none());
            assert!(p.advance(s, 0.05).is_none());
        }
        let mut p = armed(4);
        p.advance(sample(4, 82.), 0.05);
        p.advance(sample(4, 81.), 0.05);
        assert!(p.advance(sample(4, 80.), 0.05).is_some());
        assert!(p.advance(sample(3, 80.), 0.05).is_none());
        assert!(p.advance(s, 0.05).is_none());
    }
}
