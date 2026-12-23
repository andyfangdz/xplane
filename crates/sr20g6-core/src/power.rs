//! Engine deck for the IO-390 installation.
//!
//! The native engine still does the combustion, torque, manifold pressure and
//! fuel metering. Its power is linear in throttle opening and peaks sharply
//! with mixture, so it matches the handbook at one setting and drifts away
//! from it at wide-open throttle, at 2700 RPM and at best-power mixture. This
//! deck states the shaft power and fuel flow the handbook implies for the
//! engine's own state (manifold pressure, RPM, pressure altitude, outside air
//! temperature and mixture). The plugin trims the native rating and fuel map
//! until the engine delivers them.
//!
//! Nothing here reads airspeed, climb rate, weight or position. The aircraft
//! still has to fly to its performance with the thrust this power produces.

pub mod ground;

use crate::book_data::{ECONOMY_FUEL, POWER_PLANE, RICH_STRENGTH};
use crate::num::{clamp, max, min};

/// Rated power, hp.
pub const RATED_HP: f64 = 215.0;
/// Watts per horsepower.
pub const WATT_PER_HP: f64 = 745.699872;

/// Standard-day temperature, K, at a pressure altitude.
pub fn standard_k(pa_ft: f64) -> f64 {
    288.15 - 0.0019812 * pa_ft
}

/// Outside air temperature in kelvin, held above 180 K.
pub fn kelvin(oat_c: f64) -> f64 {
    max(180.0, oat_c + 273.15)
}

/// Standard pressure over sea-level pressure at a pressure altitude.
pub fn pressure_ratio(pa_ft: f64) -> f64 {
    max(0.1, 1.0 - 6.87535e-6 * pa_ft).powf(5.2561)
}

/// Air density over standard sea-level density.
pub fn density_ratio(pa_ft: f64, oat_c: f64) -> f64 {
    pressure_ratio(pa_ft) * 288.15 / kelvin(oat_c)
}

/// POH 5-31..32 percent power. One plane per RPM in manifold pressure and
/// altitude, fitted in generate.py, and the square root of the temperature
/// ratio off the standard day. The table prints the same power for a setting
/// whether it is leaned to best power or to best economy.
pub fn book_pct(map_inhg: f64, rpm: f64, pa_ft: f64, oat_c: f64) -> f64 {
    let p = &POWER_PLANE;
    let step = (rpm - 2500.0) / 200.0;
    let standard = p.base
        + p.per_inhg * map_inhg
        + p.per_kft * pa_ft / 1000.0
        + (p.per_step + p.per_inhg_step * map_inhg) * step;
    max(0.0, standard) * (standard_k(pa_ft) / kelvin(oat_c)).sqrt()
}

/// POH best-economy fuel flow, gal/h. It follows the air the engine draws,
/// not the power it makes: see generate.py.
pub fn economy_gph(map_inhg: f64, rpm: f64, pa_ft: f64, oat_c: f64) -> f64 {
    let f = &ECONOMY_FUEL;
    let air = f.per_inhg * map_inhg + f.base + f.per_kft * pa_ft / 1000.0;
    max(0.0, air)
        * (max(0.0, rpm) / 2500.0).powf(f.rpm_power)
        * (standard_k(pa_ft) / kelvin(oat_c)).powf(f.temperature_power)
}

/// Fuel over the best-economy flow at wide-open throttle and 2700 RPM that
/// the published maximum-power schedule needs, by pressure altitude. It grows
/// with altitude like an injector that meters by air volume: 1.24 at sea
/// level over the square root of the density ratio is within 3 %.
pub fn schedule_strength(pa_ft: f64) -> f64 {
    const LAST: i32 = RICH_STRENGTH.len() as i32 - 1;
    let x = (pa_ft - 2000.0) / 2000.0;
    let i = clamp(x.floor() as i32, 0, LAST - 1);
    // Extend the end segments. Sea level and 16,000 ft lie one step outside.
    let f = clamp(x - f64::from(i), -1.0, 2.0);
    let i = i as usize;
    RICH_STRENGTH[i] + f * (RICH_STRENGTH[i + 1] - RICH_STRENGTH[i])
}

/// Calibration values. The plugin exposes them for flight trials. Accepted
/// values belong here as the defaults.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Tune {
    /// Mixture lever position of the native engine's peak power at sea-level
    /// density. Lever sweeps at 2,000, 6,000 and 10,000 ft put the peak at
    /// 0.79, 0.70 and 0.60: the simulator meters fuel by volume, so the peak
    /// moves leaner as the air thins. Peak EGT sits at about 0.80 of that
    /// position and combustion fails near 0.60.
    pub peak_lever: f64,
    /// Exponent of the density ratio in the peak-power lever position.
    pub peak_density_power: f64,
    /// Peak EGT, relative to the peak-power position.
    pub economy: f64,
    /// Power falls with fuel below this.
    pub lean_knee: f64,
    /// Fuel strength per unit of relative lever, lean of peak EGT.
    pub lean_fuel_slope: f64,
    /// Power per unit of relative lever below the knee.
    pub lean_power_slope: f64,
    /// Fuel strength at the peak-power position.
    pub best_power: f64,
    /// Full-rich flow over the maximum-power schedule.
    pub full_rich: f64,
    /// Power lost per unit of strength rich of best power. Fitted to the
    /// full-rich climb tables at 2,000 and 8,000 ft (3,150 lb) and 6,000 ft
    /// (2,600 lb): 2.5 % at 2,000 ft and 3.8 % at 8,000 ft.
    pub rich_loss: f64,
    /// Delivered power over the published figure.
    pub power_gain: f64,
    /// Delivered fuel flow over the published figure.
    pub fuel_gain: f64,
    /// Share of the simulator's warm-day manifold-pressure loss that is
    /// removed (intake_scale). 0 leaves the simulator's own figure.
    pub warm_map: f64,
}

impl Default for Tune {
    fn default() -> Self {
        Self {
            peak_lever: 0.844,
            peak_density_power: 1.12,
            economy: 0.80,
            lean_knee: 0.76,
            lean_fuel_slope: 0.875,
            lean_power_slope: 0.55,
            best_power: 1.12,
            full_rich: 1.04,
            rich_loss: 0.15,
            power_gain: 1.0,
            fuel_gain: 1.0,
            warm_map: 1.0,
        }
    }
}

/// The simulator's manifold pressure is its reference pressure (acf_mpmax,
/// 28.92 inHg here) times the pressure ratio, times the smaller of a ram term
/// and a throttle term that is proportional to T_isa / T. Wide open at
/// 2,700 RPM the throttle term is 1.027 at ISA. The gauge therefore sits on
/// the ram limit at and below ISA, and above ISA+5 it loses 0.35% a degree:
/// 1.4 inHg at 6,000 ft and ISA+23. The handbook lists the same manifold
/// pressures at ISA-30, ISA and ISA+30, as a pressure gauge would. Above ISA
/// the plugin raises the reference until manifold pressure is back on the ISA
/// limit or the temperature term is gone. At and below ISA it changes nothing.
///
/// Measured at 2,000 to 10,000 ft, ISA-16 to ISA+31 and 92 to 136 KIAS. The
/// gauge follows a throttle step within one half-second sample.
pub fn intake_limit(reference_inhg: f64, pa_ft: f64, kias: f64) -> f64 {
    let v = max(0.0, kias) * 0.514444;
    reference_inhg * pressure_ratio(pa_ft) + 0.27 * (0.6125 * v * v / 3386.39)
}

/// The next reference-pressure multiplier: see [`intake_limit`].
pub fn intake_scale(
    scale: f64,
    map_inhg: f64,
    limit_inhg: f64,
    pa_ft: f64,
    oat_c: f64,
    dt: f64,
    t: &Tune,
) -> f64 {
    let warm = 1.0
        + clamp(t.warm_map, 0.0, 1.0) * (clamp(kelvin(oat_c) / standard_k(pa_ft), 1.0, 1.25) - 1.0);
    let scale = clamp(scale, 1.0, warm);
    if !(map_inhg > 5.0 && limit_inhg > 5.0) {
        return scale;
    }
    let target = clamp(scale * limit_inhg / map_inhg, 1.0, warm);
    scale + (target - scale) * clamp(dt / 0.1, 0.0, 1.0)
}

/// Mixture lever position of peak power at a density ratio.
pub fn peak_power_lever(sigma: f64, t: &Tune) -> f64 {
    t.peak_lever * max(0.05, sigma).powf(t.peak_density_power)
}

/// The engine's mixture state.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Mixture {
    /// Lever over the peak-power position.
    pub relative: f64,
    /// Fuel flow over the best-economy flow at the same air flow.
    pub strength: f64,
    /// Shaft power over the published figure.
    pub power: f64,
}

/// Published power holds from just lean of peak EGT to the peak-power
/// position, because the handbook prints one power for both techniques.
/// Leaner, power falls faster than fuel. Richer, the extra fuel costs power.
pub fn mixture(lever: f64, pa_ft: f64, oat_c: f64, t: &Tune) -> Mixture {
    let peak = peak_power_lever(density_ratio(pa_ft, oat_c), t);
    let x = max(0.0, lever) / peak;
    if x <= t.economy {
        let strength = max(0.0, 1.0 - t.lean_fuel_slope * (t.economy - x));
        let power = if x < t.lean_knee {
            max(0.0, 1.0 - t.lean_power_slope * (t.lean_knee - x))
        } else {
            1.0
        };
        return Mixture {
            relative: x,
            strength,
            power,
        };
    }
    if x <= 1.0 {
        return Mixture {
            relative: x,
            strength: 1.0 + (t.best_power - 1.0) * (x - t.economy) / (1.0 - t.economy),
            power: 1.0,
        };
    }
    // The lever's remaining travel reaches the full-rich flow at its stop.
    // That flow follows the square root of air density, as the schedule does
    // with altitude, while the best-economy flow follows the air itself. A
    // hot day is therefore richer at the stop and a cold day leaner.
    let warmth = (kelvin(oat_c) / standard_k(pa_ft)).powf(ECONOMY_FUEL.temperature_power - 0.5);
    let full = max(
        t.best_power,
        t.full_rich * schedule_strength(pa_ft) * warmth,
    );
    let travel = clamp((lever - peak) / max(0.02, 1.0 - peak), 0.0, 1.0);
    let strength = t.best_power + (full - t.best_power) * travel;
    let rich = strength - t.best_power;
    Mixture {
        relative: x,
        strength,
        power: max(0.5, 1.0 - t.rich_loss * rich),
    }
}

/// Shaft power correction. Off the governor, keep native power and
/// estimate fuel independently of brake horsepower.
pub fn envelope(running: bool, rpm: f64, map_inhg: f64) -> f64 {
    if !running {
        return 0.0;
    }
    let ramp = |v: f64, lo: f64, hi: f64| clamp((v - lo) / (hi - lo), 0.0, 1.0);
    ramp(rpm, 2250.0, 2400.0) * ramp(map_inhg, 12.0, 14.0)
}

/// Targets for the native engine.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Deck {
    /// Envelope.
    pub weight: f64,
    /// Target shaft power.
    pub shaft_w: f64,
    /// Target fuel flow.
    pub gph: f64,
    /// Approximate part-load metering, distinct from the POH flow.
    pub part_gph: f64,
    /// Additional fuel feedback weight. No effect on power.
    pub part_weight: f64,
    /// Mixture state behind the targets.
    pub mix: Mixture,
}

impl Deck {
    /// Consumption target and amount of feedback. Use only the original
    /// schedule during a fault. No torque correction.
    pub fn metering(&self, healthy: bool) -> (f64, f64) {
        if !healthy || self.part_weight <= 0. {
            return (self.gph, self.weight);
        }
        (self.part_gph, self.part_weight + self.weight)
    }
}

/// First-order fresh air charge per cycle. At low brake power a large
/// share of combustion covers engine and accessory losses. Scaling fuel
/// solely by shaft output missed the measured 1,500–1,700 RPM region.
/// Use an ideal residual at ambient pressure in the clearance volume,
/// with induction temperature shared by both terms. Ratio 8.9 per the
/// IO-390-C IOM. Normalize at the airframe's rated MP and RPM on ISA.
fn part_flow(map_inhg: f64, rpm: f64, pa_ft: f64, oat_c: f64) -> f64 {
    const WOT: f64 = 28.92;
    const RATED: f64 = 2700.;
    const RESIDUAL: f64 = 29.92 / 8.9;
    let fresh = max(0., map_inhg - RESIDUAL * pressure_ratio(pa_ft));
    economy_gph(WOT, RATED, 0., 15.)
        * (rpm / RATED)
        * (fresh / (WOT - RESIDUAL))
        * (288.15 / kelvin(oat_c))
}

/// Shaft power and fuel flow the handbook implies for the engine's state.
pub fn deck(
    running: bool,
    lever: f64,
    map_inhg: f64,
    rpm: f64,
    pa_ft: f64,
    oat_c: f64,
    t: &Tune,
) -> Deck {
    if !(map_inhg + rpm + pa_ft + oat_c + lever).is_finite() {
        return Deck::default();
    }
    let mix = mixture(lever, pa_ft, oat_c, t);
    // Preserve cutoff, cranking, closed-throttle idle, deep leaning and
    // windmilling. The two speed weights sum to at most one everywhere.
    let ramp = |v: f64, lo: f64, hi: f64| clamp((v - lo) / (hi - lo), 0., 1.);
    let mixture_duty = ramp(lever, 0.62, 0.76);
    let part_weight = if running {
        ramp(rpm, 1000., 1150.)
            * (1. - ramp(rpm, 2250., 2400.))
            * ramp(map_inhg, 7.2, 10.)
            * mixture_duty
    } else {
        0.
    };
    let governed = economy_gph(map_inhg, rpm, pa_ft, oat_c) * mix.strength * t.fuel_gain;
    let part_gph = if part_weight > 0. {
        // Interpolate between fixed RPM anchors, independently of
        // feedback authority. Crossfading instantaneous rates over
        // 150 RPM caused a dip with increasing RPM at constant MP.
        // Join at the start of the original transition for a very
        // lean lever and at its end for full low-speed authority.
        const START: f64 = 1800.;
        let join = 2250. + 150. * mixture_duty;
        if rpm >= join {
            governed
        } else {
            let high = economy_gph(map_inhg, join, pa_ft, oat_c);
            // At very low MP the estimate can exceed the upper
            // anchor. Cap it there rather than reverse the slope.
            let low = min(high, part_flow(map_inhg, min(rpm, START), pa_ft, oat_c));
            (low + (high - low) * ramp(rpm, START, join)) * mix.strength * t.fuel_gain
        }
    } else {
        0.
    };
    Deck {
        weight: envelope(running, rpm, map_inhg),
        shaft_w: book_pct(map_inhg, rpm, pa_ft, oat_c) / 100.0
            * RATED_HP
            * WATT_PER_HP
            * mix.power
            * t.power_gain,
        gph: governed,
        part_gph,
        part_weight,
        mix,
    }
}

/// A multiplier that moves a native value onto its target. `applied` is the
/// multiplier in force when `actual` was measured. The native value is
/// proportional to it, so one step would land on the target; the lag only
/// rides through sensor delay and lever movement.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Trim {
    /// The learned multiplier.
    pub value: f64,
}

impl Default for Trim {
    fn default() -> Self {
        Self { value: 1.0 }
    }
}

impl Trim {
    /// Move toward the multiplier that lands `actual` on `target`.
    #[allow(clippy::too_many_arguments)]
    pub fn follow(
        &mut self,
        target: f64,
        actual: f64,
        applied: f64,
        weight: f64,
        dt: f64,
        lo: f64,
        hi: f64,
    ) {
        if !(weight > 0.0 && target > 0.0 && actual > 0.0 && applied > 0.0 && dt > 0.0) {
            return;
        }
        let wanted = clamp(applied * target / actual, lo, hi);
        self.value += min(1.0, dt / 0.3) * (wanted - self.value);
    }

    /// Fade to `rest` outside the envelope.
    pub fn blend(&self, rest: f64, weight: f64) -> f64 {
        rest + weight * (self.value - rest)
    }
}

#[cfg(test)]
mod tests;
