//! Simulator-only IO-390 condition model. See condition.md for POH references
//! and the estimates used for the dynamics. No wall clock or SDK dependencies.

use crate::num::{clamp, max};

/// Persistent engine condition: running hours, oil quantity, plug fouling
/// and accumulated wear.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Condition {
    /// Engine running hours.
    pub hours: f64,
    /// Running hours since combined service.
    pub inspection_hours: f64,
    /// Dipstick, excluding oil in the filter.
    pub oil_qt: f64,
    /// Plug deposits, 0 clean to 1 fully fouled.
    pub fouling: f64,
    /// Accumulated stress, not remaining engine life.
    pub wear: f64,
}

impl Default for Condition {
    fn default() -> Self {
        Self {
            hours: 0.0,
            inspection_hours: 0.0,
            oil_qt: 7.0,
            fouling: 0.0,
            wear: 0.0,
        }
    }
}

impl Condition {
    /// True when every field is finite and inside its range.
    pub fn valid(&self) -> bool {
        self.hours.is_finite()
            && self.hours >= 0.0
            && self.inspection_hours >= 0.0
            && self.inspection_hours <= self.hours
            && self.oil_qt >= 0.0
            && self.oil_qt <= 7.0
            && self.fouling >= 0.0
            && self.fouling <= 1.0
            && self.wear >= 0.0
            && self.wear <= 1.0
    }

    /// Fill the oil to the 7 qt dipstick maximum.
    pub fn top_up(&mut self) {
        self.oil_qt = 7.0;
    }

    /// Combined service: top up the oil and clear the inspection timer,
    /// deposits and wear.
    pub fn service(&mut self) {
        self.top_up();
        self.wear = 0.0;
        self.fouling = 0.0;
        self.inspection_hours = 0.0;
    }

    /// Read a saved state record: schema `1` followed by hours, inspection
    /// hours, oil quantity, fouling and wear, separated by whitespace, with
    /// nothing but whitespace after the last number. Returns `None` for any
    /// other text or for a record that is not [`valid`](Self::valid).
    pub fn parse(text: &str) -> Option<Condition> {
        let mut scan = Scanner {
            text: text.as_bytes(),
            pos: 0,
        };
        let schema = scan.integer()?;
        let saved = Condition {
            hours: scan.real()?,
            inspection_hours: scan.real()?,
            oil_qt: scan.real()?,
            fouling: scan.real()?,
            wear: scan.real()?,
        };
        scan.skip_space();
        if schema == 1 && saved.valid() && scan.pos == scan.text.len() {
            Some(saved)
        } else {
            None
        }
    }

    /// The saved state record: schema, then each field with 17 significant
    /// digits, separated by spaces and ending in a newline.
    pub fn record(&self) -> String {
        format!(
            "1 {} {} {} {} {}\n",
            general17(self.hours),
            general17(self.inspection_hours),
            general17(self.oil_qt),
            general17(self.fouling),
            general17(self.wear)
        )
    }
}

/// One engine reading for [`step`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EngineSample {
    /// Engine speed.
    pub rpm: f64,
    /// Power in percent of rated.
    pub power_pct: f64,
    /// Mixture lever, 0..1.
    pub mixture: f64,
    /// Oil temperature in degrees C.
    pub oil_c: f64,
    /// Hottest cylinder head temperature in degrees C.
    pub cht_c: f64,
    /// Engine running.
    pub running: bool,
    /// Engine pressure, independent of gauge failure.
    pub oil_psi: f64,
    /// Oil pump failure active: no delivery at all, at once. The plugin
    /// passes the decaying [`delivery`](Self::delivery) instead.
    pub oil_pump_failed: bool,
    /// Fraction of normal pump delivery, from [`crate::oil::OilSystem`].
    pub delivery: f64,
    /// Oil leaking overboard while the engine runs, qt per hour.
    pub leak_qt_h: f64,
    /// Running on a single magneto.
    pub single_mag: bool,
}

impl EngineSample {
    /// A sample with normal oil pressure, a working pump and both magnetos.
    pub fn new(
        rpm: f64,
        power_pct: f64,
        mixture: f64,
        oil_c: f64,
        cht_c: f64,
        running: bool,
    ) -> Self {
        Self {
            rpm,
            power_pct,
            mixture,
            oil_c,
            cht_c,
            running,
            oil_psi: 75.0,
            oil_pump_failed: false,
            delivery: 1.0,
            leak_qt_h: 0.0,
            single_mag: false,
        }
    }
}

/// What the current condition does to the engine.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Effects {
    /// Running roughness, 0..1.
    pub roughness: f64,
    /// Fraction of power lost.
    pub power_loss: f64,
    /// Contribution from accumulated deposits alone, before wear and failures.
    pub deposit_loss: f64,
    /// Fraction of normal oil delivery.
    pub oil_supply: f64,
    /// Oil starvation, 0..1.
    pub starvation: f64,
    /// Oil below the 6 qt minimum.
    pub oil_low: bool,
    /// 50-hour inspection due.
    pub inspection_due: bool,
    /// High power with cold oil.
    pub cold_abuse: bool,
    /// Oil or cylinder head over its limit.
    pub overheat: bool,
}

impl Default for Effects {
    fn default() -> Self {
        Self {
            roughness: 0.0,
            power_loss: 0.0,
            deposit_loss: 0.0,
            oil_supply: 1.0,
            starvation: 0.0,
            oil_low: false,
            inspection_due: false,
            cold_abuse: false,
            overheat: false,
        }
    }
}

/// Advance the condition by `dt_s` seconds of the given engine sample.
///
/// Call only in active simulation. A zero timestep queries the current effects.
#[allow(clippy::manual_range_contains)]
pub fn step(c: &mut Condition, s: &EngineSample, dt_s: f64) -> Effects {
    if !c.valid() {
        return Effects::default();
    }
    let mut out = Effects::default();
    // Reflect pickup and pump faults in the pressure indication even while
    // cranking, before the simulator reports combustion or 400 RPM.
    let update_status = |c: &Condition, out: &mut Effects| {
        out.oil_low = c.oil_qt < 6.0;
        out.inspection_due = c.inspection_hours >= 50.0;
        let pickup = clamp(c.oil_qt / 5.5, 0.0, 1.0);
        out.oil_supply = if s.oil_pump_failed {
            0.0
        } else {
            pickup * pickup * clamp(s.delivery, 0.0, 1.0)
        };
    };
    update_status(c, &mut out);
    // Discard clock discontinuities, uninitialized instruments and windmilling.
    if !(dt_s >= 0.0
        && dt_s <= 1.0
        && s.running
        && s.rpm >= 400.0
        && s.rpm <= 5000.0
        && s.power_pct >= -100.0
        && s.power_pct <= 200.0
        && s.mixture >= 0.0
        && s.mixture <= 1.0
        && s.oil_c >= -80.0
        && s.oil_c <= 250.0
        && s.cht_c >= -80.0
        && s.cht_c <= 500.0
        && s.oil_psi >= 0.0
        && s.oil_psi <= 500.0)
    {
        return out;
    }

    let unit = |x: f64| clamp(x, 0.0, 1.0);
    let power = unit(s.power_pct / 100.0);
    let oil_f = 32.0 + s.oil_c * 1.8;
    let cht_f = 32.0 + s.cht_c * 1.8;
    let cold = unit((100.0 - oil_f) / 60.0) * unit((power - 0.5) / 0.4);
    let hot = unit((oil_f - 235.0) / 25.0) + unit((cht_f - 465.0) / 50.0);
    out.cold_abuse = cold > 0.0;
    out.overheat = hot > 0.0;

    let elapsed_h = dt_s / 3600.0;
    c.hours += elapsed_h;
    c.inspection_hours += elapsed_h;
    let leak = if s.leak_qt_h.is_finite() {
        clamp(s.leak_qt_h, 0.0, 120.0)
    } else {
        0.0
    };
    let consumed = (0.020 + 0.060 * power + leak) * elapsed_h;
    // Midpoint quantity keeps the wear integral consistent across frame rates.
    let shortage = unit(6.0 - c.oil_qt + 0.5 * consumed);
    c.oil_qt = clamp(c.oil_qt - consumed, 0.0, 7.0);
    // The 6 qt minimum is a service limit, not an instantaneous failure.
    // Approximate loss of pump pickup below that limit. Do not feed a
    // broken oil-pressure instrument back into the mechanical model.
    update_status(c, &mut out);
    let pressure_loss = unit(1.0 - s.oil_psi * out.oil_supply / 25.0);
    // Ignore native pressure buildup while the starter brings the engine up.
    let loaded = unit((s.rpm - 900.0) / 500.0);
    out.starvation = max(pressure_loss * loaded, unit(1.0 - 2.0 * out.oil_supply));
    c.wear = unit(
        c.wear
            + elapsed_h
                * (0.5 * cold
                    + 2.0 * hot
                    + 2.0 * power * shortage
                    + (3.0 + 27.0 * power) * out.starvation),
    );

    // Rich, low-load idle accumulates deposits. Warm run-up, lean running
    // at elevated rpm and loaded operation burn them off. Integrate the linear
    // deposition/cleaning equation exactly for a constant input sample.
    let rich = unit((s.mixture - 0.8) / 0.2);
    let idle = unit((1400.0 - s.rpm) / 400.0) * unit((0.25 - power) / 0.15);
    let warm_runup = unit((s.rpm - 1400.0) / 400.0) * unit((cht_f - 180.0) / 60.0);
    let lean = unit((s.rpm - 1100.0) / 700.0) * (1.0 - rich);
    let deposit_rate = rich * idle / 1200.0;
    let burn_rate = max(warm_runup, lean) / 90.0 + unit((power - 0.25) / 0.35) / 180.0;
    let rate = deposit_rate + burn_rate;
    if rate > 0.0 {
        let equilibrium = deposit_rate / rate;
        c.fouling = unit(c.fouling + (equilibrium - c.fouling) * -(-rate * dt_s).exp_m1());
    }

    // A clean, healthy engine incurs exactly zero penalty, including at idle.
    // A mag check exposes deposits earlier. Native ignition still handles
    // the baseline change from two live plugs per cylinder to one.
    let start = if s.single_mag { 0.2 } else { 0.4 };
    out.roughness = unit((c.fouling - start) / (1.0 - start)) * (1.0 - 0.5 * power);
    // Starvation no longer takes power at once: the oil system turns it
    // into damage, roughness, power loss and seizure over minutes.
    out.deposit_loss = (if s.single_mag { 0.14 } else { 0.05 }) * out.roughness;
    out.power_loss =
        out.deposit_loss + 0.03 * unit((c.wear - 0.1) / 0.9) + 0.22 * unit((c.wear - 0.7) / 0.3);
    out
}

/// Reads whitespace-separated numbers the way a formatted stream does in
/// the classic locale.
struct Scanner<'a> {
    text: &'a [u8],
    pos: usize,
}

impl Scanner<'_> {
    fn peek(&self) -> Option<u8> {
        self.text.get(self.pos).copied()
    }

    fn skip_space(&mut self) {
        while matches!(
            self.peek(),
            Some(b' ' | b'\t' | b'\n' | b'\x0b' | b'\x0c' | b'\r')
        ) {
            self.pos += 1;
        }
    }

    fn sign(&mut self) -> bool {
        match self.peek() {
            Some(b'-') => {
                self.pos += 1;
                true
            }
            Some(b'+') => {
                self.pos += 1;
                false
            }
            _ => false,
        }
    }

    fn digits(&mut self) -> usize {
        let start = self.pos;
        while matches!(self.peek(), Some(b'0'..=b'9')) {
            self.pos += 1;
        }
        self.pos - start
    }

    /// A decimal `int`; `None` when no digits follow or it overflows.
    fn integer(&mut self) -> Option<i32> {
        self.skip_space();
        let start = self.pos;
        self.sign();
        let first = self.pos;
        if self.digits() == 0 {
            return None;
        }
        let digits = std::str::from_utf8(&self.text[first..self.pos]).ok()?;
        let magnitude = digits.parse::<i64>().unwrap_or(i64::MAX);
        let value = if self.text[start] == b'-' {
            -magnitude
        } else {
            magnitude
        };
        i32::try_from(value).ok()
    }

    /// A `double`: sign, then decimal digits with an optional point and
    /// `e` exponent, or `0x` hexadecimal digits with an optional point and
    /// `p` exponent. `None` when no mantissa digits follow, when an exponent
    /// has no digits, or when a nonzero value overflows or underflows to 0.
    fn real(&mut self) -> Option<f64> {
        self.skip_space();
        let start = self.pos;
        let negative = self.sign();
        if self.peek() == Some(b'0') && matches!(self.text.get(self.pos + 1), Some(b'x' | b'X')) {
            self.pos += 2;
            let magnitude = self.hexadecimal()?;
            return Some(if negative { -magnitude } else { magnitude });
        }
        let mut count = self.digits();
        if self.peek() == Some(b'.') {
            self.pos += 1;
            count += self.digits();
        }
        if count == 0 {
            return None;
        }
        let mantissa_end = self.pos;
        if matches!(self.peek(), Some(b'e' | b'E')) {
            self.pos += 1;
            self.sign();
            if self.digits() == 0 {
                return None;
            }
        }
        let field = std::str::from_utf8(&self.text[start..self.pos]).ok()?;
        let value = field.parse::<f64>().ok()?;
        let nonzero = self.text[start..mantissa_end]
            .iter()
            .any(|&b| matches!(b, b'1'..=b'9'));
        (value.is_finite() && (value != 0.0 || !nonzero)).then_some(value)
    }

    /// The magnitude of a hexadecimal `double` after its `0x` prefix,
    /// rounded to nearest, ties to even.
    fn hexadecimal(&mut self) -> Option<f64> {
        let mut mantissa: u64 = 0;
        let mut significant = 0;
        let mut sticky = false;
        let mut exponent: i64 = 0;
        let mut count = 0;
        let mut fraction = false;
        loop {
            let digit = match self.peek() {
                Some(b'.') if !fraction => {
                    fraction = true;
                    self.pos += 1;
                    continue;
                }
                Some(b) => match (b as char).to_digit(16) {
                    Some(d) => u64::from(d),
                    None => break,
                },
                None => break,
            };
            self.pos += 1;
            count += 1;
            if significant < 16 {
                if mantissa != 0 || digit != 0 {
                    mantissa = mantissa << 4 | digit;
                    significant += 1;
                }
                if fraction {
                    exponent -= 4;
                }
            } else {
                sticky |= digit != 0;
                if !fraction {
                    exponent += 4;
                }
            }
        }
        if count == 0 {
            return None;
        }
        if matches!(self.peek(), Some(b'p' | b'P')) {
            self.pos += 1;
            let negative = self.sign();
            let first = self.pos;
            if self.digits() == 0 {
                return None;
            }
            let power = self.text[first..self.pos]
                .iter()
                .fold(0i64, |n, &b| (n * 10 + i64::from(b - b'0')).min(1 << 20));
            exponent += if negative { -power } else { power };
        }
        if mantissa == 0 {
            return Some(0.0);
        }
        // Normalise to a 64-bit mantissa, then keep 53 bits, or fewer for a
        // subnormal result.
        let lead = mantissa.leading_zeros();
        mantissa <<= lead;
        exponent -= i64::from(lead);
        let top = exponent + 63;
        let drop = if top >= -1022 { 11 } else { 11 + (-1022 - top) };
        let (kept, rounded_up) = if drop >= 64 {
            let half = drop == 64 && (mantissa > 1 << 63 || (mantissa == 1 << 63 && sticky));
            (0, half)
        } else {
            let dropped = mantissa & ((1u64 << drop) - 1);
            let half = 1u64 << (drop - 1);
            let kept = mantissa >> drop;
            let up = dropped > half || (dropped == half && (sticky || kept & 1 == 1));
            (kept, up)
        };
        let kept = kept + u64::from(rounded_up);
        if kept == 0 {
            return None;
        }
        let mut value = kept as f64;
        let mut scale = exponent + drop.min(64);
        while scale > 1000 {
            value *= f64::from_bits(2023 << 52);
            scale -= 1000;
        }
        while scale < -1000 {
            value *= f64::from_bits(23 << 52);
            scale += 1000;
        }
        value *= f64::from_bits(((scale + 1023) as u64) << 52);
        value.is_finite().then_some(value)
    }
}

/// `value` with 17 significant digits in the shortest of fixed or
/// exponent notation, trailing zeros removed (C `%.17g`).
fn general17(value: f64) -> String {
    const PRECISION: i32 = 17;
    if value.is_nan() {
        return if value.is_sign_negative() {
            "-nan(ind)".to_string()
        } else {
            "nan".to_string()
        };
    }
    if value.is_infinite() {
        return if value < 0.0 { "-inf" } else { "inf" }.to_string();
    }
    let scientific = format!("{:.*e}", (PRECISION - 1) as usize, value);
    let (mantissa, exponent) = scientific.split_once('e').unwrap_or((&scientific, "0"));
    let exponent: i32 = exponent.parse().unwrap_or(0);
    let negative = mantissa.starts_with('-');
    let digits: String = mantissa.chars().filter(char::is_ascii_digit).collect();
    let mut out = String::new();
    if negative {
        out.push('-');
    }
    if (-4..PRECISION).contains(&exponent) {
        let (whole, fraction) = if exponent >= 0 {
            let point = exponent as usize + 1;
            (digits[..point].to_string(), digits[point..].to_string())
        } else {
            let zeros = "0".repeat((-exponent - 1) as usize);
            ("0".to_string(), zeros + &digits)
        };
        out.push_str(&whole);
        let fraction = fraction.trim_end_matches('0');
        if !fraction.is_empty() {
            out.push('.');
            out.push_str(fraction);
        }
    } else {
        out.push_str(&digits[..1]);
        let fraction = digits[1..].trim_end_matches('0');
        if !fraction.is_empty() {
            out.push('.');
            out.push_str(fraction);
        }
        out.push('e');
        out.push(if exponent < 0 { '-' } else { '+' });
        out.push_str(&format!("{:02}", exponent.abs()));
    }
    out
}

#[cfg(test)]
mod tests;
