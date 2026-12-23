//! Whether a crank fires: prime, flooding and the handbook start procedures.
//! See condition.md.
//!
//! POH 4-10: no prime for a warm engine, prime for the first start of the
//! day and in the cold. An under-primed cold engine will not fire. Over-
//! priming gives weak intermittent firing; it is cleared with the mixture at
//! cutoff, the power lever half open and several revolutions on the starter,
//! after which the engine starts. POH 4-11 and 4-25: prime with the mixture
//! rich for 3 to 5 seconds, 5 to 10 below 20 F, then cut off and crank.
//!
//! The simulator decides when its engine fires. The plugin owns the power
//! limit, so a crank the model says cannot start is held to a few percent of
//! power: the engine may cough but cannot run up. X-Plane's engine would go
//! on turning at 220 to 285 RPM on that, so once the starter is released the
//! plugin stops it with the simulator's engine failure for a few seconds. What
//! is left of the charge waits for the next crank.
//! The prime is the start model's equivalent seconds of boost-pump flow
//! ([`crate::engine_health::EngineTransients::prime_s`]).

use crate::num::clamp;

/// Power the gate leaves an engine that does not fire, as a fraction of the
/// limit. Not zero, so the simulator's engine never sees a null rating.
pub const NO_FIRE: f64 = 0.02;
/// Engine speed the starter cannot reach: the airflow turns the propeller.
pub const WINDMILL_RPM: f64 = 500.0;
/// Power of weak intermittent firing at its strongest.
pub const WEAK_FIRE: f64 = 0.12;
/// Minimum quality for sustained ignition and for releasing a wet charge.
const CATCH_QUALITY: f64 = 0.95;

/// Cold-soak fraction from oil temperature: 0 at 100 F, 1 at 65 F and below.
pub fn cold(oil_f: f64) -> f64 {
    clamp((100.0 - oil_f) / 35.0, 0.0, 1.0)
}

/// Least prime, in equivalent seconds, that fires: two seconds cold, none warm.
pub fn least_prime(oil_f: f64) -> f64 {
    2.0 * cold(oil_f)
}

/// Most prime that still fires: three seconds warm, six cold, ten at 20 F.
pub fn most_prime(oil_f: f64) -> f64 {
    3.0 + 3.0 * cold(oil_f) + 4.0 * clamp((40.0 - oil_f) / 20.0, 0.0, 1.0)
}

/// How well the charge in the intake fires, 0 to 1, with whether it is
/// short of fuel or flooded.
pub fn quality(prime_s: f64, oil_f: f64) -> (f64, bool, bool) {
    let least = least_prime(oil_f);
    let short = if least > 0.0 {
        clamp((prime_s - 0.5 * least) / (0.5 * least), 0.0, 1.0)
    } else {
        1.0
    };
    let wet = 1.0 - clamp((prime_s - most_prime(oil_f)) / 2.0, 0.0, 1.0);
    (short * wet, short < 1.0, wet < 1.0)
}

/// One reading for [`StartGate::step`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GateSample {
    /// The simulator reports its engine running.
    pub running: bool,
    /// The starter is engaged.
    pub cranking: bool,
    /// Engine speed.
    pub rpm: f64,
    /// Prime in the intake from the start model, equivalent seconds. Read
    /// while the engine is stopped; the gate keeps its own account once the
    /// simulator's engine fires.
    pub prime_s: f64,
    /// Oil temperature, F.
    pub oil_f: f64,
    /// Mixture lever, 0 cutoff to 1 full rich.
    pub mixture: f64,
    /// Power lever, 0..1.
    pub lever: f64,
    /// Fuel flow, gph.
    pub gph: f64,
}

/// The start in progress.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StartGate {
    /// The engine has caught and runs on its own.
    pub caught: bool,
    /// A crank from a stopped engine is in progress.
    pub armed: bool,
    /// Firing quality of the present charge, 0..1.
    pub quality: f64,
    /// Too little fuel to fire.
    pub short: bool,
    /// Flooded.
    pub flooded: bool,
    /// The fraction of the power limit the gate allows, 1 when open.
    pub factor: f64,
    /// Phase of the intermittent firing, radians.
    pub phase: f64,
    /// Charge in the intake during a held start, equivalent seconds.
    pub charge_s: f64,
    /// Excess primer actually observed and not yet used for clearing.
    pub wet_reserve: bool,
}

/// X-Plane's normalized intake fuel after the 3.5 s cold prime in the 1.17b
/// start test; what the simulator needs in its port to fire on a crank.
pub const PORT_FUEL: f64 = 0.275;

impl Default for StartGate {
    /// Open: full power until a start that cannot fire is seen.
    fn default() -> Self {
        Self {
            caught: false,
            armed: false,
            quality: 0.0,
            short: false,
            flooded: false,
            factor: 1.0,
            phase: 0.0,
            charge_s: 0.0,
            wet_reserve: false,
        }
    }
}

impl StartGate {
    /// Let the running engine go: a start nobody has to get right.
    pub fn open(&mut self) {
        *self = Self {
            caught: true,
            quality: 1.0,
            phase: self.phase,
            ..Self::default()
        };
    }

    /// Only a witnessed flood can leave fuel for the clearing crank.
    /// A warm engine can have full firing quality at *zero* prime. That
    /// says nothing about fuel available in the port. Use the reserve
    /// once and never top up a native port as the starter empties it.
    pub fn clearing_charge(&mut self, s: &GateSample) -> Option<f64> {
        if self.wet_reserve
            && self.armed
            && !self.caught
            && s.cranking
            && !s.running
            && s.rpm < WINDMILL_RPM
            && s.mixture < 0.05
            && s.prime_s > 0.
            && quality(s.prime_s, s.oil_f).0 >= CATCH_QUALITY
        {
            self.wet_reserve = false;
            // Cap the port by the equivalent charge still present.
            Some(PORT_FUEL * (s.prime_s / 3.5).min(1.))
        } else {
            None
        }
    }

    /// The charge left in the intake while a running engine is held to weak
    /// firing, equivalent seconds.
    pub fn held(&self, running: bool) -> Option<f64> {
        (running && self.armed && !self.caught).then_some(self.charge_s)
    }

    /// Whether weak firing has lost the starter that kept it turning.
    pub fn dies(&self, s: &GateSample) -> bool {
        self.held(s.running).is_some() && !s.cranking
    }

    /// Advance by `dt` seconds. Returns the fraction of the power limit the
    /// engine may use: 1 unless a start is in progress that cannot fire.
    pub fn step(&mut self, s: &GateSample, dt: f64) -> f64 {
        if !(dt > 0.0
            && dt <= 1.0
            && (s.rpm + s.prime_s + s.oil_f + s.mixture + s.lever + s.gph).is_finite())
        {
            return self.factor;
        }
        if self.caught && s.running {
            return self.factor;
        }
        if !s.running {
            self.charge_s = s.prime_s;
        } else if self.armed && !self.caught {
            // Cranking at cutoff with the lever open blows the charge out, as
            // the start model does; a rich mixture keeps adding to it.
            let open = clamp(s.lever, 0.0, 1.0);
            if s.mixture < 0.05 {
                self.charge_s *= (-dt * (0.03 + 0.9 * open)).exp();
            } else {
                self.charge_s =
                    (self.charge_s + 0.5 * dt * clamp(s.gph / 1.28, 0.0, 1.0)).min(15.0);
            }
        }
        let (quality, short, flooded) = quality(self.charge_s, s.oil_f);
        self.quality = quality;
        self.short = short;
        self.flooded = flooded;
        // A slightly rich charge can still fire. These frames can use
        // the reserve from a failed flood, but must never re-arm it.
        if flooded && quality < CATCH_QUALITY {
            self.wet_reserve = true;
        } else if self.charge_s < 0.05 || short {
            self.wet_reserve = false;
        }
        if self.caught {
            // Stopped: caught until the propeller has run down.
            self.caught = s.rpm >= 100.0;
            return self.factor;
        }
        // Only a start seen from a stopped engine is gated. An engine found
        // running, or relit by a windmilling propeller, is left alone.
        if s.cranking && !s.running {
            self.armed = s.rpm < WINDMILL_RPM;
        }
        if !s.running {
            // Nothing to hold: the engine is not firing.
            self.factor = 1.0;
            return self.factor;
        }
        if quality >= CATCH_QUALITY || !self.armed {
            self.open();
            return self.factor;
        }
        if !s.cranking {
            self.factor = NO_FIRE;
            return self.factor;
        }
        // Weak firing: puffs at about two a second, never enough to run.
        self.phase = (self.phase + dt * 12.0) % std::f64::consts::TAU;
        let puff = 0.5 + 0.5 * self.phase.sin();
        // A wet charge fires weakly and intermittently; a dry one hardly.
        let fire = if flooded { 0.6 } else { quality };
        self.factor = NO_FIRE + (WEAK_FIRE - NO_FIRE) * fire * puff * puff;
        self.factor
    }
}

#[cfg(test)]
mod tests;
