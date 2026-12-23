//! Engine indication bands and alert delays.
//!
//! Cirrus SR20, 11934-005 Reissue A, 2-9 and 2-10. The printed scales
//! remain visible even while a transient is inside its annunciation delay.
//! All inputs are instrument units. A missing sample is represented by NaN.

/// Colour band of a reading.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Band {
    /// No annunciation colour at all.
    Normal,
    /// Outside the green arc but not a caution or warning.
    White,
    /// Inside the green arc.
    Green,
    /// Caution.
    Yellow,
    /// Warning.
    Red,
    /// Missing or impossible sample.
    Invalid,
}

/// Electrical bus whose voltage is shown.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Bus {
    /// Essential bus.
    Essential,
    /// Main bus 1.
    Main1,
    /// Main bus 2.
    Main2,
}

/// Source of a measured current.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Source {
    /// Alternator 1.
    Alt1,
    /// Alternator 2.
    Alt2,
    /// Battery 1.
    Battery,
}

/// Printed scale range and its green arc.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Scale {
    /// Bottom of the scale.
    pub low: f64,
    /// Top of the scale.
    pub high: f64,
    /// Bottom of the green arc.
    pub green_low: f64,
    /// Top of the green arc.
    pub green_high: f64,
}

const fn scale(low: f64, high: f64, green_low: f64, green_high: f64) -> Scale {
    Scale {
        low,
        high,
        green_low,
        green_high,
    }
}

/// Percent power.
pub const POWER_SCALE: Scale = scale(0.0, 100.0, 0.0, 100.0);
/// Engine RPM.
pub const RPM_SCALE: Scale = scale(0.0, 3000.0, 500.0, 2700.0);
/// Manifold pressure, inHg.
pub const MANIFOLD_SCALE: Scale = scale(10.0, 35.0, 15.0, 29.5);
/// Fuel flow, US gal/h. The upper green varies with altitude.
pub const FLOW_SCALE: Scale = scale(0.0, 25.0, 0.0, 21.0);
/// Oil temperature, degrees F.
pub const OIL_TEMP_SCALE: Scale = scale(75.0, 250.0, 100.0, 235.0);
/// Oil pressure, psi.
pub const OIL_PRESSURE_SCALE: Scale = scale(0.0, 115.0, 55.0, 95.0);
/// Cylinder head temperature, degrees F.
pub const CHT_SCALE: Scale = scale(100.0, 500.0, 240.0, 435.0);
/// Exhaust gas temperature, degrees F. Visible ticks per 7-35: 1000..1600.
pub const EGT_SCALE: Scale = scale(500.0, 1750.0, 1000.0, 1600.0);
/// Fuel quantity, US gal per side.
pub const TANK_SCALE: Scale = scale(0.0, 28.0, 10.0, 28.0);
/// Bus voltage.
pub const VOLTS_SCALE: Scale = scale(0.0, 36.0, 24.5, 32.0);
/// Alternator current, A.
///
/// 2-10 lists 75/40 A for ALT1/ALT2 but specifies green through 100 A on
/// both. Use the common display scale in Garmin 190-02183-03 Rev A fig. 3-5.
pub const ALT_SCALE: Scale = scale(0.0, 100.0, 2.0, 100.0);
/// Battery current, A. Negative is discharge.
pub const BATTERY_SCALE: Scale = scale(-59.0, 59.0, -4.0, 59.0);

/// Colour of a numeric label for a band.
///
/// Numeric labels are normally white, even against green scales (7-35, 7-36).
pub const fn readout(band: Band) -> Band {
    if matches!(band, Band::Green | Band::Normal) {
        Band::White
    } else {
        band
    }
}

/// Green inside the green arc, white outside, invalid when not finite.
pub fn in_green(value: f64, scale: Scale) -> Band {
    if !value.is_finite() {
        return Band::Invalid;
    }
    if value >= scale.green_low && value <= scale.green_high {
        Band::Green
    } else {
        Band::White
    }
}

/// RPM arc colour without the time delay of the red message.
pub fn rpm_arc(value: f64) -> Band {
    if !value.is_finite() || value < 0.0 {
        return Band::Invalid;
    }
    if value > RPM_SCALE.green_high {
        Band::Red
    } else {
        in_green(value, RPM_SCALE)
    }
}

/// RPM rounded to the displayed 10 RPM step.
pub fn display_rpm(value: f64) -> f64 {
    10.0 * (value / 10.0).round()
}

/// Manifold pressure band.
pub fn manifold(inhg: f64) -> Band {
    in_green(inhg, MANIFOLD_SCALE)
}

/// Percent power band.
pub fn power(pct: f64) -> Band {
    in_green(pct, POWER_SCALE)
}

/// Exhaust gas temperature band.
pub fn egt(f: f64) -> Band {
    in_green(f, EGT_SCALE)
}

/// Fuel flow band with the green arc ending at `top_gph`.
/// The full-scale green top is `FLOW_SCALE.green_high`.
pub fn flow(gph: f64, top_gph: f64) -> Band {
    if !top_gph.is_finite() || top_gph <= 0.0 || top_gph > FLOW_SCALE.green_high || gph < 0.0 {
        return Band::Invalid;
    }
    in_green(
        gph,
        scale(
            FLOW_SCALE.low,
            FLOW_SCALE.high,
            FLOW_SCALE.green_low,
            top_gph,
        ),
    )
}

/// Cylinder head temperature band.
pub fn cht(f: f64) -> Band {
    if !f.is_finite() {
        return Band::Invalid;
    }
    if f > 465.0 {
        return Band::Red;
    }
    if f >= CHT_SCALE.green_high {
        Band::Yellow
    } else {
        in_green(f, CHT_SCALE)
    }
}

/// Oil temperature band.
pub fn oil_temp(f: f64) -> Band {
    if !f.is_finite() {
        return Band::Invalid;
    }
    if f > OIL_TEMP_SCALE.green_high {
        Band::Red
    } else {
        in_green(f, OIL_TEMP_SCALE)
    }
}

/// Oil pressure arc colour, independent of RPM.
pub fn oil_pressure_arc(psi: f64) -> Band {
    if !psi.is_finite() || psi < 0.0 {
        return Band::Invalid;
    }
    if psi < 25.0 || psi > OIL_PRESSURE_SCALE.high {
        return Band::Red;
    }
    if psi < OIL_PRESSURE_SCALE.green_low || psi > OIL_PRESSURE_SCALE.green_high {
        return Band::Yellow;
    }
    Band::Green
}

/// Oil pressure band, with the low caution only above 1000 RPM.
#[allow(clippy::manual_range_contains)]
pub fn oil_pressure(psi: f64, engine_rpm: f64) -> Band {
    // 2-9 footnote b gives the strict RPM condition for the low caution.
    // Only the low caution depends on RPM. A failed tachometer must
    // not flag a healthy oil pressure transducer or suppress warnings.
    if psi >= 25.0
        && psi < OIL_PRESSURE_SCALE.green_low
        && (!engine_rpm.is_finite() || engine_rpm <= 1000.0)
    {
        return Band::White;
    }
    oil_pressure_arc(psi)
}

/// Bus voltage band. Low voltage is a warning on the essential bus.
pub fn volts(v: f64, bus: Bus) -> Band {
    if !v.is_finite() || v < 0.0 {
        return Band::Invalid;
    }
    if v > VOLTS_SCALE.green_high {
        return Band::Red;
    }
    if v < VOLTS_SCALE.green_low {
        return if bus == Bus::Essential {
            Band::Red
        } else {
            Band::Yellow
        };
    }
    Band::Green
}

/// Current arc colour without the time delay of the caution.
pub fn amps_arc(a: f64, source: Source) -> Band {
    if !a.is_finite() {
        return Band::Invalid;
    }
    // Use the next whole-amp boundary for the integer bands in 2-10.
    // A battery's charging current is positive. Alternators have no reverse range.
    if source == Source::Battery {
        if a <= -5.0 {
            return Band::Yellow;
        }
        return if a <= BATTERY_SCALE.green_high {
            Band::Green
        } else {
            Band::White
        };
    }
    if a < 0.0 {
        return Band::Invalid;
    }
    if a < ALT_SCALE.green_low {
        return Band::Yellow;
    }
    in_green(a, ALT_SCALE)
}

/// Time spent in each delayed alert range, seconds.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Timers {
    /// Time between 2710 and 2730 RPM.
    pub rpm_2710_s: f64,
    /// Time above 2730 RPM.
    pub rpm_over_2730_s: f64,
    /// Time with an ALT 1 low-current caution pending.
    pub alt1_s: f64,
    /// Time with an ALT 2 low-current caution pending.
    pub alt2_s: f64,
    /// Time with a battery discharge caution pending.
    pub battery_s: f64,
}

impl Timers {
    /// Clear every delay.
    pub fn reset(&mut self) {
        *self = Self::default();
    }

    /// Advance once per active simulation frame. Inactive rendering passes
    /// never count time. A failed channel clears only its own pending delay.
    /// AMM 5-30: the ALT 1 message needs Main Bus 1 below 27 V as well as
    /// less than 2 A, because a healthy ALT 1 can carry very little. ALT 2
    /// has no such condition. An unknown voltage counts as low. Pass 0 for
    /// `main1_volts` when the bus voltage is not known.
    #[allow(clippy::neg_cmp_op_on_partial_ord)]
    #[allow(clippy::manual_range_contains)]
    pub fn update(
        &mut self,
        dt_s: f64,
        engine_rpm: f64,
        alt1_a: f64,
        alt2_a: f64,
        battery_a: f64,
        main1_volts: f64,
    ) {
        if !dt_s.is_finite() || dt_s < 0.0 {
            self.reset();
            return;
        }
        let elapsed = |clock_s: &mut f64, in_range: bool| {
            if !in_range {
                *clock_s = 0.0;
            } else if *clock_s < 31.0 {
                *clock_s += dt_s;
            }
        };
        elapsed(
            &mut self.rpm_2710_s,
            engine_rpm >= 2710.0 && engine_rpm <= 2730.0,
        );
        elapsed(
            &mut self.rpm_over_2730_s,
            engine_rpm.is_finite() && engine_rpm > 2730.0,
        );
        elapsed(
            &mut self.alt1_s,
            amps_arc(alt1_a, Source::Alt1) == Band::Yellow && !(main1_volts >= 27.0),
        );
        elapsed(
            &mut self.alt2_s,
            amps_arc(alt2_a, Source::Alt2) == Band::Yellow,
        );
        elapsed(
            &mut self.battery_s,
            amps_arc(battery_a, Source::Battery) == Band::Yellow,
        );
    }
}

/// The small time tolerance keeps exact frame-count thresholds deterministic
/// at common dt values. RPM specifies strictly more than 5 or 10 seconds.
pub const TIME_EPSILON_S: f64 = 1e-6;

/// RPM band including the delayed red message.
#[allow(clippy::manual_range_contains)]
pub fn rpm(value: f64, t: &Timers) -> Band {
    let arc = rpm_arc(value);
    if arc != Band::Red {
        return arc;
    }
    if (value >= 2710.0 && value <= 2730.0 && t.rpm_2710_s > 10.0 + TIME_EPSILON_S)
        || (value > 2730.0 && t.rpm_over_2730_s > 5.0 + TIME_EPSILON_S)
    {
        return Band::Red;
    }
    Band::White
}

/// Current band including the delayed caution.
pub fn amps(a: f64, source: Source, t: &Timers) -> Band {
    let arc = amps_arc(a, source);
    if arc != Band::Yellow {
        return arc;
    }
    let elapsed = match source {
        Source::Alt1 => t.alt1_s,
        Source::Alt2 => t.alt2_s,
        Source::Battery => t.battery_s,
    };
    let delay = if source == Source::Battery {
        30.0
    } else {
        20.0
    };
    if elapsed + TIME_EPSILON_S >= delay {
        Band::Yellow
    } else {
        Band::White
    }
}

/// Fuel tank gauge band.
///
/// 2-10 provides the scale. The individual warnings in 3-24 and the
/// annunciations in 7-43 use different thresholds from the printed bands.
pub fn tank(gal: f64) -> Band {
    if !gal.is_finite() || gal < 0.0 {
        return Band::Invalid;
    }
    if gal == 0.0 {
        return Band::Red;
    }
    if gal < TANK_SCALE.green_low {
        Band::Yellow
    } else {
        in_green(gal, TANK_SCALE)
    }
}

/// Low fuel alert for one tank, given the other tank's quantity.
#[allow(clippy::manual_range_contains)]
pub fn tank_alert(gal: f64, other_gal: f64) -> Band {
    if !gal.is_finite() || gal < 0.0 {
        return Band::Invalid;
    }
    if gal < 1.0 {
        return Band::Red;
    }
    if gal >= 8.2 {
        return Band::Normal;
    }
    if other_gal >= 0.0 && other_gal < 8.2 {
        Band::Yellow
    } else {
        Band::White
    }
}

/// Total fuel band.
pub fn totalizer(gal: f64) -> Band {
    if !gal.is_finite() || gal < 0.0 {
        return Band::Invalid;
    }
    if gal < 7.0 {
        return Band::Red;
    }
    if gal <= 10.0 {
        Band::Yellow
    } else {
        Band::Green
    }
}

/// Worst of the calculated and the sensed total fuel bands.
pub fn fuel_total(remaining: f64, left: f64, right: f64) -> Band {
    let calculated = totalizer(remaining);
    let sensed = if left >= 0.0 && right >= 0.0 {
        totalizer(left + right)
    } else {
        Band::Invalid
    };
    if calculated == Band::Red || sensed == Band::Red {
        return Band::Red;
    }
    if calculated == Band::Yellow || sensed == Band::Yellow {
        return Band::Yellow;
    }
    if calculated == Band::Invalid {
        sensed
    } else {
        calculated
    }
}

#[cfg(test)]
mod tests;
