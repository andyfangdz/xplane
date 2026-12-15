//! Magnetos and spark plugs beyond what the simulator models: a dead
//! magneto, a fouled plug, the left/right difference and what a run-up shows.
//! See condition.md.
//!
//! POH 7-38: two magnetos, two plugs a cylinder. The right magneto fires the
//! lower right and upper left plugs, the left magneto the lower left and
//! upper right ones, so each cylinder keeps one plug on either magneto.
//! POH 4-14: the drop on either magneto must not exceed 175 RPM and the two
//! must not differ by more than 50 RPM. POH 3-19: sudden roughness is
//! usually a magneto, mild roughness a fouled plug.
//!
//! The simulator already drops speed symmetrically on a single magneto,
//! about 67 RPM at the 2,200 RPM run-up. What this adds is an estimate:
//! the left magneto a little later than the right, single-plug combustion
//! running hotter in the exhaust, and a cylinder with no live plug.

use crate::num::clamp;

/// Ignition key positions as the simulator reports them.
pub mod key {
    /// Both magnetos grounded.
    pub const OFF: i32 = 0;
    /// Right magneto only.
    pub const RIGHT: i32 = 1;
    /// Left magneto only.
    pub const LEFT: i32 = 2;
    /// Both magnetos.
    pub const BOTH: i32 = 3;
    /// Starting.
    pub const START: i32 = 4;
}

/// Power lost with a cylinder that does not fire: a quarter of the engine.
pub const DEAD_CYLINDER_LOSS: f64 = 0.25;
/// Power lost per cylinder on one plug while the key is on BOTH. Estimate.
pub const ONE_PLUG_LOSS: f64 = 0.008;
/// Extra power lost on the left magneto alone, the left/right difference.
/// About 12 RPM more drop at the 2,200 RPM run-up, where propeller load goes
/// with the cube of speed. Estimate.
pub const LEFT_LATE_LOSS: f64 = 0.017;
/// Exhaust temperature rise of a cylinder firing on one plug, F. Estimate.
pub const ONE_PLUG_EGT_F: f64 = 40.0;
/// Exhaust temperature fall of a cylinder that does not fire, F. Estimate.
pub const DEAD_EGT_F: f64 = -550.0;
/// Head temperature fall a dead cylinder heads toward, F. Estimate.
pub const DEAD_CHT_F: f64 = -150.0;

/// The faults a pilot can select.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Faults {
    /// Dead magneto: 0 none, 1 left, 2 right.
    pub dead_magneto: i32,
    /// Fouled plug: 0 none, 1 to 4 the plug the left magneto fires in that
    /// cylinder, 5 to 8 the plug the right magneto fires in cylinder n - 4.
    pub fouled_plug: i32,
}

/// Live plugs of each cylinder: (left magneto's, right magneto's).
pub fn live_plugs(key_position: i32, f: &Faults) -> [(bool, bool); 4] {
    let left = matches!(key_position, key::LEFT | key::BOTH | key::START) && f.dead_magneto != 1;
    let right = matches!(key_position, key::RIGHT | key::BOTH | key::START) && f.dead_magneto != 2;
    let mut out = [(left, right); 4];
    for (n, plugs) in out.iter_mut().enumerate() {
        let cylinder = n as i32 + 1;
        if f.fouled_plug == cylinder {
            plugs.0 = false;
        }
        if f.fouled_plug == cylinder + 4 {
            plugs.1 = false;
        }
    }
    out
}

/// What the ignition does to the engine.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct IgnitionEffects {
    /// Fraction of power lost beyond the simulator's own single-magneto drop.
    pub power_loss: f64,
    /// Running roughness, 0..1.
    pub roughness: f64,
    /// Cylinders that do not fire.
    pub dead: [bool; 4],
}

/// Effects of the key position and faults on a running engine.
pub fn effects(key_position: i32, f: &Faults) -> IgnitionEffects {
    // OFF, or a position the model does not know: the simulator's own
    // ignition decides, as it does for a grounded key.
    if !(key::RIGHT..=key::START).contains(&key_position) {
        return IgnitionEffects::default();
    }
    let plugs = live_plugs(key_position, f);
    let single_key = matches!(key_position, key::LEFT | key::RIGHT);
    let mut out = IgnitionEffects::default();
    let mut dead = 0;
    for (n, &(l, r)) in plugs.iter().enumerate() {
        match (l, r) {
            (false, false) => {
                out.dead[n] = true;
                dead += 1;
            }
            // The simulator already takes the single-magneto loss.
            (true, false) | (false, true) if !single_key => out.power_loss += ONE_PLUG_LOSS,
            _ => {}
        }
    }
    if key_position == key::LEFT && dead < 4 {
        out.power_loss += LEFT_LATE_LOSS;
    }
    out.power_loss = clamp(
        out.power_loss + DEAD_CYLINDER_LOSS * f64::from(dead),
        0.0,
        1.0,
    );
    // One dead cylinder shakes the engine; all four stop it.
    out.roughness = if dead == 0 {
        0.0
    } else if dead == 4 {
        1.0
    } else {
        clamp(0.5 + 0.15 * f64::from(dead - 1), 0.0, 1.0)
    };
    out
}

/// Exhaust and head temperature offsets for the indications, following the
/// plugs with lags: seconds for exhaust gas, minutes for a cylinder head.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Temperatures {
    /// Added to each exhaust temperature, F.
    pub egt_f: [f64; 4],
    /// Added to each head temperature, F.
    pub cht_f: [f64; 4],
}

impl Temperatures {
    /// Advance by `dt` seconds. A stopped engine lets the offsets fade.
    pub fn step(&mut self, key_position: i32, f: &Faults, running: bool, dt: f64) {
        if !(dt > 0.0 && dt <= 1.0) {
            return;
        }
        let plugs = live_plugs(key_position, f);
        for (n, &(l, r)) in plugs.iter().enumerate() {
            let (egt, cht) = if !running {
                (0.0, 0.0)
            } else {
                match (l, r) {
                    (false, false) => (DEAD_EGT_F, DEAD_CHT_F),
                    (true, true) => (0.0, 0.0),
                    _ => (ONE_PLUG_EGT_F, 0.0),
                }
            };
            self.egt_f[n] += (egt - self.egt_f[n]) * -(-dt / 4.0).exp_m1();
            self.cht_f[n] += (cht - self.cht_f[n]) * -(-dt / 120.0).exp_m1();
        }
    }
}

#[cfg(test)]
mod tests;
