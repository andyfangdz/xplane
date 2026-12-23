//! Engine start transients, the warm intake film and the oil-driven
//! propeller governor.

use crate::num::{clamp, max, min};

/// Native X-Plane maintains a prime charge, but loses the warm intake
/// film at cutoff. Keep an estimate only for a recently running engine.
/// Return a single charge on the first crank. Never hold or refill the
/// simulator's value, even on a failed attempt or a stopped starter.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct WarmIntake {
    /// Estimated fuel film in the warm intake.
    pub film: f64,
    /// Charge returned on the last crank engagement.
    pub delivered: f64,
    /// Starter engaged on the previous step.
    pub turning: bool,
}

impl WarmIntake {
    /// Advance by `dt` seconds. Returns the charge delivered on the first
    /// crank sample of an attempt, otherwise 0.
    #[allow(clippy::too_many_arguments, clippy::manual_range_contains)]
    pub fn step(
        &mut self,
        running: bool,
        crank: bool,
        ground: bool,
        oil_f: f64,
        flow: f64,
        pressure: f64,
        mixture: f64,
        native: f64,
        dt: f64,
    ) -> f64 {
        if !(dt > 0.0 && dt <= 1.0 && (oil_f + flow + pressure + mixture + native).is_finite()) {
            return 0.0;
        }
        let engage = crank && !self.turning;
        self.turning = crank;
        if running && !crank && flow > 0.2 && pressure > 5.0 && mixture > 0.1 {
            let hot = clamp((oil_f - 85.0) / 25.0, 0.0, 1.0);
            self.film += (0.25 * hot - self.film) * (1.0 - (-dt / 2.0).exp());
        } else if !running {
            // A very wet port loses the excess quickly. Retained film
            // loses a finite amount per second even below that level.
            // These are simulator units, not a measured mass of fuel.
            let excess = (self.film - 0.18).max(0.);
            let drain = excess * (1. - (-dt / 45.).exp());
            self.film = (self.film - drain - 0.00016 * dt).max(0.);
        }
        if engage {
            self.delivered = if !running
                && ground
                && pressure > 5.0
                && mixture < 0.05
                && native >= 0.0
                && native < 0.001
                && self.film > 0.01
                && oil_f > 85.0
            {
                self.film
            } else {
                0.0
            };
            self.film = 0.0;
            return self.delivered;
        }
        0.0
    }
}

/// Blade rate demand in degrees/s, before oil pressure and failures. Above
/// the cruise detent, more lead counters the faster acceleration under power.
/// Increase proportional gain only on the coarse side so that advancing the
/// lever does not drive the blades harder into fine pitch. Differentiate
/// measured RPM to avoid a kick when the set speed changes.
pub fn governor_demand(rpm: f64, target: f64, rpm_per_s: f64) -> f64 {
    let travel = clamp((target - 2500.0) / 200.0, 0.0, 1.0);
    let error = rpm - target;
    0.025 * error + 0.040 * travel * max(error, 0.0) + (0.003 + 0.006 * travel) * rpm_per_s
}

/// The oil governor only drives pitch coarser when pressure is available.
/// Positive pitch rates are toward coarse. X-Plane owns the failure flags.
pub fn governor_rate(mut normal_rate: f64, starvation: f64, fine: bool, coarse: bool) -> f64 {
    if fine && coarse {
        return 0.0;
    }
    if fine {
        return -12.0;
    }
    if coarse {
        normal_rate = 12.0; // A coarse command still needs oil pressure.
    }
    clamp(normal_rate, -30.0, 30.0) * (1.0 - starvation) - 12.0 * starvation
}

/// One engine start reading for [`EngineTransients::advance`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StartSample {
    /// Starter engaged.
    pub cranking: bool,
    /// Engine running.
    pub running: bool,
    /// Mixture lever, 0..1.
    pub mixture: f64,
    /// Throttle lever, 0..1.
    pub lever: f64,
    /// Oil temperature in degrees F.
    pub oil_f: f64,
    /// Fuel pressure in psi.
    pub fuel_psi: f64,
    /// Fuel flow in gallons per hour.
    pub gph: f64,
    /// The charge left in the intake while the engine only fires weakly
    /// ([`crate::start::StartGate::held`]).
    pub held: Option<f64>,
}

/// A local film proxy uses delivered fuel during priming. X-Plane retains
/// control of the actual injected fuel, ignition, starter and first firing.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct EngineTransients {
    /// Seconds of prime fuel in the intake.
    pub prime_s: f64,
    /// Seconds of the current or last crank.
    pub crank_s: f64,
    /// Remaining starter cooldown in seconds.
    pub cooldown_s: f64,
    /// Roughness after the first firing, 0..1.
    pub start_roughness: f64,
    /// A crank has happened since the engine last ran.
    pub pending: bool,
    /// Starter engaged on the previous step.
    pub was_cranking: bool,
    /// Engine running on the previous step.
    pub was_running: bool,
}

impl EngineTransients {
    /// Advance by `dt` seconds of the given sample.
    pub fn advance(&mut self, s: &StartSample, dt: f64) {
        if !(dt > 0.0
            && dt <= 1.0
            && (s.mixture + s.lever + s.oil_f + s.fuel_psi + s.gph + s.held.unwrap_or(0.0))
                .is_finite())
        {
            return;
        }
        let unit = |n: f64| clamp(n, 0.0, 1.0);
        if s.cranking {
            if !self.was_cranking {
                self.crank_s = 0.0;
            }
            self.crank_s += dt;
            if self.crank_s > 30.0 + 1.0e-6 {
                self.cooldown_s = 60.0;
            } else if self.crank_s >= 10.0 - 1.0e-6 {
                self.cooldown_s = max(self.cooldown_s, 30.0);
            }
        } else {
            // POH 4-11 between attempts, 3-35 after prolonged engagement.
            // A wet engine can still report combustion on the release
            // frame. A held attempt cannot sustain itself without the
            // starter and requires the same cooling interval as a dry one.
            if self.was_cranking && (!s.running || s.held.is_some()) {
                self.cooldown_s = max(self.cooldown_s, 30.0);
            }
            self.cooldown_s = max(0.0, self.cooldown_s - dt);
        }
        if let Some(charge) = s.held {
            // Weak firing burns little: the next crank meets what is left.
            self.prime_s = clamp(charge, 0.0, 15.0);
            self.start_roughness = 0.0;
            self.pending = true;
        } else if !s.running {
            self.start_roughness = 0.0;
            if s.cranking {
                self.pending = true;
                if s.mixture < 0.05 {
                    self.prime_s *= (-dt * (0.03 + 0.9 * unit(s.lever))).exp();
                } else {
                    self.prime_s = min(15.0, self.prime_s + dt * unit(s.gph / 1.28));
                }
            } else {
                // Stopped, boost-powered prime. Scale to measured flow for
                // this installation (1.28 gph with the electric pump on).
                if s.fuel_psi > 5.0 && s.mixture > 0.05 {
                    self.prime_s = min(15.0, self.prime_s + dt * unit(s.gph / 1.28));
                } else {
                    self.prime_s *= (-dt / 90.0).exp();
                }
            }
        } else if self.pending || (s.cranking && !self.was_running) {
            let cold = unit((100.0 - s.oil_f) / 35.0);
            let dry = unit((2.0 * cold - self.prime_s) / 2.0);
            // POH 4-25 allows up to ten seconds below 20 F. Oil is
            // the cold-soak proxy. Blend back to the warm schedule.
            let allowance = 3.0 + 3.0 * cold + 4.0 * unit((40.0 - s.oil_f) / 20.0);
            let flooded = unit((self.prime_s - allowance) / 4.0);
            self.start_roughness = max(dry, flooded);
            self.prime_s = 0.0;
            self.pending = false;
        } else {
            self.prime_s = 0.0;
            self.start_roughness *= (-dt / 3.0).exp();
            if self.start_roughness < 0.001 {
                self.start_roughness = 0.0;
            }
        }
        self.was_cranking = s.cranking;
        self.was_running = s.running;
    }
}

#[cfg(test)]
mod tests;
