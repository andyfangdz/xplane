//! Fuel statistics and air data for the engine display.
//!
//! Garmin 190-02183-03 Rev A, fig. 3-5 and Fuel Statistics (pp. 269-270).
//! Inputs are totalizer gallons, US gal/h and GPS groundspeed in knots.

/// The totalizer only counts fuel while it receives engine data. X-Plane's
/// cumulative counter continues to advance during an instrument outage.
#[derive(Debug, Default, Clone, Copy)]
pub struct Totalizer {
    last: Option<Reading>,
    interrupted: bool,
}

#[derive(Debug, Clone, Copy)]
struct Reading {
    initial: f64,
    raw: f64,
    missed: f64,
}

impl Totalizer {
    /// Return initial and indicated used fuel in gallons. An interrupted
    /// link holds the last pair. On reacquisition exclude the gap, including
    /// the first interval with no known rate. A native reset starts a new
    /// count. Re-entering initial fuel alone preserves the count.
    pub fn sample(&mut self, initial: f64, raw: f64, receiving: bool) -> (f64, f64) {
        if !receiving {
            self.interrupted = true;
            return self
                .last
                .map_or((f64::NAN, f64::NAN), |r| (r.initial, r.raw - r.missed));
        }
        if !raw.is_finite() || raw < 0.0 || !initial.is_finite() || initial < 0.0 {
            // A corrupt reading must not replace the stored pair. Keep a
            // pending outage open until there is a usable sample.
            return (f64::NAN, f64::NAN);
        }
        let missed = match self.last {
            Some(r) if raw >= r.raw && self.interrupted => (raw - r.raw) + r.missed,
            Some(r) if raw >= r.raw => r.missed,
            _ => 0.0,
        };
        self.interrupted = false;
        self.last = Some(Reading {
            initial,
            raw,
            missed,
        });
        (initial, raw - missed)
    }
}

/// Fuel statistics. Each value is NaN when it cannot be calculated.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Stats {
    /// Fuel used, US gal.
    pub used: f64,
    /// Fuel remaining by the totalizer, US gal.
    pub remaining: f64,
    /// Endurance, hours.
    pub hours: f64,
    /// Range, nautical miles.
    pub range: f64,
    /// Economy, nautical miles per US gal.
    pub economy: f64,
}

impl Default for Stats {
    fn default() -> Self {
        Self {
            used: f64::NAN,
            remaining: f64::NAN,
            hours: f64::NAN,
            range: f64::NAN,
            economy: f64::NAN,
        }
    }
}

impl Stats {
    /// Fuel at the end of the active route at present flow. A negative
    /// figure indicates a shortfall. Missing inputs leave the field blank.
    pub fn destination(&self, ete: f64, flow: f64) -> f64 {
        if ete >= 0.0 && flow > 0.0 && self.hours.is_finite() {
            let result = self.remaining - ete * flow;
            if result.is_finite() {
                return result;
            }
        }
        f64::NAN
    }
}

/// Fuel statistics from the initial and used totalizer gallons, flow and
/// groundspeed.
#[allow(clippy::neg_cmp_op_on_partial_ord)]
pub fn fuel(initial: f64, used: f64, flow: f64, knots: f64) -> Stats {
    let mut s = Stats::default();
    if used >= 0.0 && used.is_finite() {
        s.used = used;
        // A totalizer at zero does not imply empty physical tanks.
        if initial >= 0.0 && initial.is_finite() {
            s.remaining = if initial > used { initial - used } else { 0.0 };
        }
    }
    if !(flow > 0.0) || !flow.is_finite() {
        return s;
    }
    s.hours = s.remaining / flow;
    if knots >= 0.0 && knots.is_finite() {
        s.range = s.hours * knots;
        s.economy = knots / flow;
    }
    s
}

/// Density altitude and ISA deviation. Each value is NaN when unknown.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Atmosphere {
    /// Density altitude, feet.
    pub density_ft: f64,
    /// Deviation from ISA temperature, degrees C.
    pub isa_delta: f64,
}

impl Default for Atmosphere {
    fn default() -> Self {
        Self {
            density_ft: f64::NAN,
            isa_delta: f64::NAN,
        }
    }
}

/// Density altitude and ISA deviation from pressure altitude and outside air
/// temperature.
pub fn air(pressure_ft: f64, temperature_c: f64) -> Atmosphere {
    // Invert the ISA troposphere density equation at ambient pressure.
    const H: f64 = 288.15 / (0.0065 * 0.3048);
    const EXPONENT: f64 = 5.25588;
    if !(pressure_ft + temperature_c).is_finite()
        || temperature_c <= -273.15
        || pressure_ft > 36089.0
        || pressure_ft < -5000.0
    {
        return Atmosphere::default();
    }
    let theta = 1.0 - pressure_ft / H;
    let sigma = theta.powf(EXPONENT) * 288.15 / (273.15 + temperature_c);
    Atmosphere {
        density_ft: H * (1.0 - sigma.powf(1.0 / (EXPONENT - 1.0))),
        isa_delta: temperature_c - (theta * 288.15 - 273.15),
    }
}

#[cfg(test)]
mod tests;
