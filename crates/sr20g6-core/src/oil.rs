//! Oil delivery after a pump failure or oil loss, and what follows it: the
//! pressure the gauge shows, oil temperature rising, bearing damage, rough
//! running, power loss and finally seizure. See condition.md.
//!
//! The handbook gives the cues (POH 3-19 to 3-21: low or fluctuating oil
//! pressure, high oil temperature, roughness; "engine failure may be
//! imminent") but no times. Every time constant here is an estimate, chosen
//! so that an engine with no oil pressure at full power seizes in about ten
//! minutes and the handbook response, minimum power for sustained flight,
//! buys roughly half as long again. That is the order of magnitude reported
//! in published oil-loss accident narratives; Lycoming publishes no figure.

use crate::num::clamp;

/// Seconds for the pump's delivery to collapse after a pump failure.
pub const PUMP_DECAY_S: f64 = 2.0;
/// Seconds for pressure to build after the engine starts turning, warm.
pub const FILL_WARM_S: f64 = 1.5;
/// Extra seconds for pressure to build with cold oil (20 F and below).
pub const FILL_COLD_S: f64 = 5.0;
/// Seconds of full starvation at 75 % power that seize the engine.
pub const SEIZE_S: f64 = 600.0;
/// Oil temperature rise toward which full starvation at full power heads, F.
pub const HOT_RISE_F: f64 = 90.0;

/// Approximate the cold-oil pressure increment missing at a steady 1,600 RPM.
/// The two slopes fit the warm-up in the WPR23FA027 engine data. Do not
/// extrapolate to colder oil or beyond operating temperature. Ramp in with
/// pump speed. Retain the original low and high failure indications. The
/// result is monotone in native pressure even at the 37.52 psi maximum lift.
///
/// Apply before gallery fill and loss of supply. Never feed this indication
/// back into the simulator or use it to decide if lubrication is adequate.
pub fn cold_pressure(native: f64, rpm: f64, oil_f: f64) -> f64 {
    if !(native + rpm + oil_f).is_finite() || !(55.0..115.0).contains(&native) {
        return native;
    }
    let c = clamp((oil_f - 32.0) / 1.8, 15.0, 85.0);
    let extra = 0.24 * (85.0 - c) + 0.74 * (43.0 - c).max(0.0);
    let pump = clamp((rpm - 500.0) / 1000.0, 0.0, 1.0);
    let blend = ((native - 55.0) / 10.0)
        .min((115.0 - native) / 40.0)
        .min(1.0);
    native + extra * pump * blend
}

/// One reading for [`OilSystem::step`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OilSample {
    /// The engine fires.
    pub running: bool,
    /// Engine speed.
    pub rpm: f64,
    /// Power, percent of rated.
    pub power_pct: f64,
    /// Oil temperature as the simulator reports it, F.
    pub oil_f: f64,
    /// The simulator's oil-pump failure is active.
    pub pump_failed: bool,
    /// Oil starvation from the condition model, 0..1.
    pub starvation: f64,
}

/// The oil system's state through one flight. Damage is not carried between
/// flights; the condition model's wear is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OilSystem {
    /// Fraction of normal pump delivery, 1 with a working pump.
    pub delivery: f64,
    /// How far the galleries have filled since the engine started turning.
    pub gallery: f64,
    /// Oil temperature above the simulator's figure, F.
    pub temp_rise_f: f64,
    /// Bearing damage from running without oil, 0..1. 1 is seized.
    pub damage: f64,
    /// The engine has seized.
    pub seized: bool,
}

impl Default for OilSystem {
    fn default() -> Self {
        Self {
            delivery: 1.0,
            gallery: 0.0,
            temp_rise_f: 0.0,
            damage: 0.0,
            seized: false,
        }
    }
}

/// What the oil system does to the engine now.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct OilEffects {
    /// Running roughness, 0..1.
    pub roughness: f64,
    /// Fraction of power lost.
    pub power_loss: f64,
}

impl OilSystem {
    /// Seconds for pressure to build at an oil temperature.
    pub fn fill_s(oil_f: f64) -> f64 {
        FILL_WARM_S + FILL_COLD_S * clamp((100.0 - oil_f) / 80.0, 0.0, 1.0)
    }

    /// Advance by `dt` seconds. Invalid steps leave the state alone.
    pub fn step(&mut self, s: &OilSample, dt: f64) -> OilEffects {
        if dt > 0.0 && dt <= 1.0 && (s.rpm + s.power_pct + s.oil_f + s.starvation).is_finite() {
            let lag = |value: &mut f64, target: f64, tau: f64| {
                *value += (target - *value) * -(-dt / tau).exp_m1();
            };
            lag(
                &mut self.delivery,
                if s.pump_failed { 0.0 } else { 1.0 },
                PUMP_DECAY_S,
            );
            let turning = s.rpm > 100.0;
            let fill = if turning { Self::fill_s(s.oil_f) } else { 2.0 };
            lag(&mut self.gallery, if turning { 1.0 } else { 0.0 }, fill);
            let power = clamp(s.power_pct / 100.0, 0.0, 1.0);
            let starved = clamp(s.starvation, 0.0, 1.0);
            if s.running && !self.seized {
                let target = HOT_RISE_F * starved * (0.4 + power);
                let tau = if target > self.temp_rise_f {
                    90.0
                } else {
                    300.0
                };
                lag(&mut self.temp_rise_f, target, tau);
                // 0.25 + 0.75 = 1 at 75 % power: SEIZE_S of full starvation.
                self.damage = clamp(
                    self.damage + dt * starved * (0.25 + power) / SEIZE_S,
                    0.0,
                    1.0,
                );
                self.seized = self.damage >= 1.0;
            } else {
                lag(&mut self.temp_rise_f, 0.0, 300.0);
            }
        }
        self.effects()
    }

    /// Roughness and power loss from the damage so far.
    pub fn effects(&self) -> OilEffects {
        if self.seized {
            return OilEffects {
                roughness: 1.0,
                power_loss: 1.0,
            };
        }
        let d = self.damage;
        OilEffects {
            roughness: clamp((d - 0.35) / 0.45, 0.0, 1.0),
            power_loss: 0.6 * clamp((d - 0.4) / 0.6, 0.0, 1.0),
        }
    }

    /// The pressure the engine makes, from the simulator's figure and the
    /// condition model's supply fraction.
    pub fn pressure(&self, native_psi: f64, supply: f64) -> f64 {
        if self.seized {
            return 0.0;
        }
        native_psi * supply * self.gallery
    }
}

#[cfg(test)]
mod tests;
