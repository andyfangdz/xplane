//! Perspective+ AUX weight and balance.
//!
//! All weights in pounds, stations in inches aft of datum, volumes in US
//! gallons. No simulator I/O or stored page state.

/// Empty weight, lb. N31DK example from airframe.md, including oil and
/// unusable fuel.
pub const EMPTY_LB: f64 = 2184.0;
/// Empty weight station, inches.
pub const EMPTY_FS: f64 = 141.68;

// SR20 11934-005 Reissue A, 2-8, Fig. 2-1, 6-4 and Figs. 6-2/6-3.
// FAA TCDS A00009CH Rev 25 p.3, S/N 2220, 2339+ confirms FS 154.9.
// This matches the loading moments (15.49 per 100 lb), despite a 153.8
// table header in Reissue A. The 9 lb taxi moment is 1.394 thousand lb-in.

/// Fuel station, inches.
pub const FUEL_FS: f64 = 154.9;
/// Fuel density, lb per US gal.
pub const FUEL_LB_PER_GAL: f64 = 6.0;
/// Usable fuel, US gal.
pub const USABLE_GAL: f64 = 56.0;
/// Handbook allowance for starting, taxi and run-up, lb. Editable in W&B.
pub const TAXI_LB: f64 = 9.0;
/// Baggage limit, lb.
pub const MAX_BAGGAGE_LB: f64 = 130.0;
/// Maximum takeoff weight, lb.
pub const MAX_TAKEOFF_LB: f64 = 3150.0;
/// Maximum landing weight, lb.
pub const MAX_LANDING_LB: f64 = 3150.0;
/// Minimum flight weight of the envelope, lb.
pub const MIN_LB: f64 = 2100.0;
/// Aft CG limit, inches.
pub const AFT_FS: f64 = 148.1;
/// Ramp weight planning limit, lb.
///
/// Neither the POH nor this serial block of the TCDS lists a separate
/// zero-fuel or ramp limit. This is a planning threshold for the taxi burn.
pub const MAX_RAMP_LB: f64 = MAX_TAKEOFF_LB + TAXI_LB;
/// Current CG expressed as percent mean aerodynamic chord.
/// SR20 11934-005, section 6, LEMAC 133.1 in and MAC 47.7 in.
pub fn percent_mac(station: f64) -> f64 {
    100.0 * (station - 133.1) / 47.7
}

/// A value that cannot be calculated.
pub const MISSING: f64 = f64::NAN;

// POH 11934-005 Reissue A pp. 3-8, 3-16 and 4-3. Straight-line estimates
// between printed KIAS values only. Glide assumes flaps up, power off,
// windmilling propeller and still air. VO is distinct from the fixed VPD.

/// Best glide speed, KIAS, for a weight in lb. NaN outside 2600..3150 lb.
pub const fn glide_kias(lb: f64) -> f64 {
    if !(lb >= 2600.0 && lb <= 3150.0) {
        return MISSING;
    }
    92.0 + (lb - 2600.0) * 8.0 / 550.0
}

/// Maneuvering speed, KIAS, for a weight in lb. NaN outside 2300..3150 lb.
pub const fn maneuver_kias(lb: f64) -> f64 {
    if !(lb >= 2300.0 && lb <= 3150.0) {
        return MISSING;
    }
    if lb <= 2700.0 {
        114.0 + (lb - 2300.0) * 9.0 / 400.0
    } else {
        123.0 + (lb - 2700.0) * 10.0 / 450.0
    }
}

/// Loading calculator inputs.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Inputs {
    /// Pilot, copilot, middle, left, right, baggage.
    pub load: [f64; 6],
    /// Planned landing reserve, US gal.
    pub reserve_gal: f64,
    /// Planned fuel for start, taxi and run-up in pounds.
    pub taxi_lb: f64,
    /// Fuel at engine start, US gal.
    pub initial_gal: f64,
    /// Fuel now, US gal.
    pub remaining_gal: f64,
    /// Fuel flow, US gal/h.
    pub gph: f64,
    /// Destination ETE, missing without a route.
    pub hours: f64,
    /// The aircraft is flying.
    pub airborne: bool,
}

impl Default for Inputs {
    fn default() -> Self {
        Self {
            load: [0.0; 6],
            reserve_gal: 0.0,
            taxi_lb: TAXI_LB,
            initial_gal: 0.0,
            remaining_gal: 0.0,
            gph: 0.0,
            hours: MISSING,
            airborne: false,
        }
    }
}

/// A weight and station.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Point {
    /// Weight, lb.
    pub lb: f64,
    /// Station, inches.
    pub fs: f64,
    /// Flight envelope only, independent of baggage and ramp checks.
    pub inside: bool,
}

impl Default for Point {
    fn default() -> Self {
        Self {
            lb: MISSING,
            fs: MISSING,
            inside: false,
        }
    }
}

/// Loading calculator results.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Result {
    /// Zero fuel.
    pub zero: Point,
    /// Ramp, with the initial fuel.
    pub ramp: Point,
    /// Takeoff, after the taxi burn.
    pub takeoff: Point,
    /// Now, with the remaining fuel.
    pub current: Point,
    /// At the destination.
    pub landing: Point,
    /// Fuel at the destination, lb. Negative is a shortfall.
    pub landing_fuel_lb: f64,
    /// Fuel above the reserve at the destination, lb.
    pub excess_lb: f64,
    /// A destination estimate was made.
    pub estimated: bool,
}

impl Default for Result {
    fn default() -> Self {
        Self {
            zero: Point::default(),
            ramp: Point::default(),
            takeoff: Point::default(),
            current: Point::default(),
            landing: Point::default(),
            landing_fuel_lb: MISSING,
            excess_lb: MISSING,
            estimated: false,
        }
    }
}

/// Forward CG limit at a weight, or NaN outside the weight range.
///
/// Straight lines through the three Fig. 2-1 vertices. Do not interpolate
/// the rounded moment/1000 entries of the planning chart for the graph.
pub const fn forward(lb: f64) -> f64 {
    if lb < MIN_LB || lb > MAX_TAKEOFF_LB {
        return MISSING;
    }
    if lb < 2700.0 {
        137.8 + 1.3 * (lb - MIN_LB) / 600.0
    } else {
        139.1 + 2.0 * (lb - 2700.0) / 450.0
    }
}

/// The zero fuel point with `fuel_lb` of fuel added.
#[allow(clippy::neg_cmp_op_on_partial_ord)]
#[allow(clippy::manual_range_contains)]
pub fn at_fuel(zero: &Point, fuel_lb: f64) -> Point {
    if !(zero.lb > 0.0) || !zero.fs.is_finite() || !fuel_lb.is_finite() || fuel_lb < 0.0 {
        return Point::default();
    }
    let lb = zero.lb + fuel_lb;
    if !lb.is_finite() {
        return Point::default();
    }
    // Keep a point exactly on a boundary unchanged at zero fuel.
    let fs = zero.fs + (FUEL_FS - zero.fs) * (fuel_lb / lb);
    // Allow double roundoff on the line itself (137.8 + .65 vs 138.45).
    const ROUNDOFF: f64 = 8.0 * f64::EPSILON * AFT_FS;
    let inside = lb >= MIN_LB
        && lb <= MAX_TAKEOFF_LB
        && fs >= forward(lb) - ROUNDOFF
        && fs <= AFT_FS + ROUNDOFF;
    Point { lb, fs, inside }
}

/// Zero fuel, ramp, takeoff, current and destination points.
///
/// Garmin 190-02183-03 Rev A, pp. 264-267. Static initial fuel sets the
/// ramp and takeoff weights. Current and destination use the live totalizer.
#[allow(clippy::neg_cmp_op_on_partial_ord)]
pub fn compute(input: &Inputs) -> Result {
    let mut out = Result::default();
    const ARMS: [f64; 6] = [143.5, 143.5, 180.0, 180.0, 180.0, 208.0];
    let mut weight = EMPTY_LB;
    let mut moment = EMPTY_LB * EMPTY_FS;
    for (&load, arm) in input.load.iter().zip(ARMS) {
        if !load.is_finite() || load < 0.0 {
            return out;
        }
        weight += load;
        moment += load * arm;
    }
    if !moment.is_finite() {
        return out;
    }
    out.zero = at_fuel(
        &Point {
            lb: weight,
            fs: moment / weight,
            inside: false,
        },
        0.0,
    );

    if input.initial_gal >= 0.0 && input.initial_gal <= USABLE_GAL {
        let fuel = input.initial_gal * FUEL_LB_PER_GAL;
        out.ramp = at_fuel(&out.zero, fuel);
        // A short fill cannot burn more taxi fuel than is on board.
        if input.taxi_lb.is_finite() && input.taxi_lb >= 0.0 {
            out.takeoff = at_fuel(&out.zero, (fuel - input.taxi_lb).max(0.0));
        }
    }
    if !(input.remaining_gal >= 0.0 && input.remaining_gal <= USABLE_GAL) {
        return out;
    }
    out.current = at_fuel(&out.zero, input.remaining_gal * FUEL_LB_PER_GAL);
    if !input.airborne || !(input.hours >= 0.0) || !(input.gph >= 0.0) {
        return out;
    }
    let landing_fuel = (input.remaining_gal - input.gph * input.hours) * FUEL_LB_PER_GAL;
    if !landing_fuel.is_finite() {
        return out;
    }
    out.estimated = true;
    out.landing_fuel_lb = landing_fuel;
    if input.reserve_gal.is_finite() && input.reserve_gal >= 0.0 {
        out.excess_lb = landing_fuel - input.reserve_gal * FUEL_LB_PER_GAL;
    }
    // Preserve the signed shortfall and Garmin weight equation for the
    // numeric fields. A negative fuel mass has no physical CG to plot.
    if landing_fuel < 0.0 {
        out.landing.lb = out.zero.lb + landing_fuel;
    } else {
        out.landing = at_fuel(&out.zero, landing_fuel);
    }
    out
}

#[cfg(test)]
mod tests;
