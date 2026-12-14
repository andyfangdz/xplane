//! The corrections the plugin writes into the simulator's engine and airframe:
//! the power limit, the fuel map, the propeller linkage, windmill friction,
//! wing efficiency, the manifold-pressure reference and the spare cylinder
//! columns of the stock engine page.
use super::{matches, on};
use crate::{
    flight::{RATED, num},
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};
use sr20g6_core::{
    engine_health::governor_rate,
    num::{clamp, max, min},
    power::{self, Deck},
};

/// Put the simulator's power limit back, unless another aircraft is loaded
/// or someone else has written it since.
pub(super) fn restore(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let engine = &rt.engine;
    if engine.written != 0.0 && matches(rt) && rt.refs.rated.scalar(&*sim) == engine.written {
        sim.set_f(rt.refs.rated.handle, engine.original);
    }
    rt.engine.written = 0.0;
    rt.flight.loss = 0.0;
    rt.flight.power_trim = 1.0;
}

/// The engine deck and the condition model share the simulator's power limit.
/// Shaft power is proportional to it at every throttle setting and manifold
/// pressure does not move. The simulator reads its own rating only when the
/// aircraft loads, so a value written to it in flight changes nothing. Inside
/// the handbook's range the limit is trimmed until shaft power is the
/// published figure for the engine's own state; a condition derate multiplies
/// that. Never restore over another aircraft or a new owner's value.
// The phase wraps at the same rounded period as before, not exactly 2 pi.
#[allow(clippy::approx_constant)]
pub(super) fn rating(rt: &mut Runtime, dt: f64, deck: &Deck) {
    let sim = rt.sim.clone();
    let derated = rt.flight.effects.power_loss > 0.0;
    if !on(rt.flight.running) || (!derated && deck.weight <= 0.0) {
        restore(rt);
        return;
    }
    let current = rt.refs.rated.scalar(&*sim);
    let engine = &mut rt.engine;
    if engine.written != 0.0 && current != engine.written {
        engine.written = 0.0;
        engine.conflict = true;
    }
    if engine.conflict || !current.is_finite() {
        restore(rt);
        return;
    }
    if engine.written == 0.0 {
        if (f64::from(current) - RATED).abs() > 200.0 || !rt.refs.rated.writable(&*sim) {
            return;
        }
        engine.original = current;
    }
    // This frame's power was made with the limit written last frame. The
    // derate is part of that limit, so the trim never works against it.
    let applied = if engine.written != 0.0 {
        f64::from(engine.written / engine.original)
    } else {
        1.0
    };
    let actual = f64::from(rt.refs.output.first(&*sim));
    engine
        .rating_trim
        .follow(deck.shaft_w, actual, applied, deck.weight, dt, 0.70, 1.12);
    let flight = &mut rt.flight;
    flight.power_trim = engine.rating_trim.blend(1.0, deck.weight);
    flight.loss = 0.0;
    if derated {
        flight.phase = (flight.phase + dt * 18.85) % 6.283185307;
        flight.loss = clamp(
            flight.effects.power_loss + 0.012 * flight.effects.roughness * flight.phase.sin(),
            0.0,
            0.96,
        );
    }
    engine.written = (f64::from(engine.original) * flight.power_trim * (1.0 - flight.loss)) as f32;
    sim.set_f(rt.refs.rated.handle, engine.written);
}

/// The fuel map the plugin scales. The simulator's rich ratio also changes
/// shaft power, so injector delivery is modelled through the brake specific
/// fuel consumption map instead and the pilot's mixture sets enrichment.
/// Inside the handbook's range the map is trimmed until fuel flow is the
/// deck's figure for the engine's air flow and mixture; outside it the
/// enrichment rule below stands. Thrust and the aircraft's state are never
/// driven to a handbook target.
#[derive(Clone, Debug, Default)]
pub struct FuelMap {
    /// The map as the aircraft loaded it.
    pub base: [f32; 4],
    /// The map as the plugin last wrote it.
    pub sent: [f32; 4],
    /// Whether the plugin's values are in place.
    pub owned: bool,
    /// Whether the map was unusable or changed by someone else.
    pub blocked: bool,
    /// Trim that brings fuel flow onto the deck.
    pub trim: power::Trim,
}

fn fuel_points(rt: &Runtime) -> [Ref; 4] {
    [
        rt.refs.power_lo,
        rt.refs.power_hi,
        rt.refs.economy_lo,
        rt.refs.economy_hi,
    ]
}

/// Put the fuel map back if the plugin's values are still there.
pub(super) fn fuel_map_reset(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    if rt.engine.fuel_map.owned && matches(rt) {
        for (n, point) in fuel_points(rt).iter().enumerate() {
            let map = &rt.engine.fuel_map;
            if point.scalar(&*sim) == map.sent[n] {
                sim.set_f(point.handle, map.base[n]);
            }
        }
    }
    rt.engine.fuel_map.owned = false;
    rt.engine.enrichment = 1.0;
}

/// Scale the fuel map for this frame.
pub(super) fn fuel_map_update(rt: &mut Runtime, dt: f64, deck: &Deck) {
    let sim = rt.sim.clone();
    if rt.engine.fuel_map.blocked {
        return;
    }
    if !on(rt.flight.running) || (rt.flight.mixture <= 0.62 && deck.weight <= 0.0) {
        fuel_map_reset(rt);
        return;
    }
    let points = fuel_points(rt);
    for (n, point) in points.iter().enumerate() {
        let v = point.scalar(&*sim);
        let map = &rt.engine.fuel_map;
        if !(v > 0.0 && v < 1.0e-6_f32) || !point.writable(&*sim) || (map.owned && v != map.sent[n])
        {
            fuel_map_reset(rt);
            rt.engine.fuel_map.blocked = true;
            sim.log(
                "[SR20 G6] Fuel map unavailable or changed externally. Enrichment suspended.\n",
            );
            return;
        }
        if !map.owned {
            rt.engine.fuel_map.base[n] = v;
        }
    }
    let flight = &rt.flight;
    let altitude_fraction = clamp((flight.pa - 2000.0) / 6000.0, 0.0, 1.0);
    // A linear ramp let 13 % of mixture travel raise power a great deal with
    // almost no change in fuel flow. Delivery rises progressively toward the
    // full-rich stop instead.
    let rich = max(0.0, (flight.mixture - 0.62) / 0.38);
    // On the same scale as the airframe calibration.
    const LEAN_BSFC: f64 = 0.954;
    let rest = 1.0
        + ((1.0 - LEAN_BSFC) * rich + (0.30 - 0.065 * altitude_fraction) * rich * rich) / LEAN_BSFC;
    let engine = &mut rt.engine;
    // This frame's flow was metered with the map written last frame.
    let applied = if engine.fuel_map.owned {
        engine.enrichment
    } else {
        1.0
    };
    engine
        .fuel_map
        .trim
        .follow(deck.gph, flight.gph, applied, deck.weight, dt, 0.6, 2.0);
    engine.enrichment = engine.fuel_map.trim.blend(rest, deck.weight);
    for (n, point) in points.iter().enumerate() {
        let map = &mut engine.fuel_map;
        map.sent[n] = (f64::from(map.base[n]) * engine.enrichment) as f32;
        sim.set_f(point.handle, map.sent[n]);
    }
    engine.fuel_map.owned = true;
}

/// Hand the throttle and propeller overrides back.
pub(super) fn uncouple(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let flight = &mut rt.flight;
    if on(flight.coupled) {
        sim.set_i(rt.refs.pitch_lock.handle, 0);
        sim.set_i(rt.refs.throttle_lock.handle, 0);
    }
    flight.coupled = 0.0;
    flight.governor = 0.0;
    flight.butterfly = 0.0;
    flight.pitch = 0.0;
    flight.fine_stop = 0.0;
    flight.governor_failure = 0.0;
}

/// The mechanical linkage and the oil-governor servo. The simulator's
/// single-lever Cirrus mode ties throttle opening to engine speed; the
/// plugin separates the two on the engine side only. False when the frame
/// cannot be used.
#[allow(clippy::manual_range_contains)]
pub(super) fn linkage(rt: &mut Runtime, dt: f64) -> bool {
    let sim = rt.sim.clone();
    if !on(rt.flight.running) {
        rt.flight.bypassed = 0.0;
        uncouple(rt);
        return true;
    }
    let refs = &rt.refs;
    let flight = &mut rt.flight;
    if !(flight.lever >= 0.0 && flight.lever <= 1.01) {
        return false;
    }
    if !on(flight.coupled) {
        flight.pitch = f64::from(refs.blade.first(&*sim));
        if !flight.pitch.is_finite()
            || refs.pitch_lock.integer(&*sim) != 0
            || refs.throttle_lock.integer(&*sim) != 0
        {
            return false;
        }
        sim.set_i(refs.throttle_lock.handle, 1);
        sim.set_i(refs.pitch_lock.handle, 1);
        flight.coupled = 1.0;
        rt.engine.last_rpm = flight.rpm;
    }
    if refs.pitch_lock.integer(&*sim) == 0 || refs.throttle_lock.integer(&*sim) == 0 {
        return false;
    }
    const DETENT: f64 = 0.875;
    flight.butterfly = min(flight.lever / DETENT, 1.0);
    // An optional partial induction blockage limits the engine's effective
    // opening; the simulator's engine works out manifold pressure, speed and
    // flow from it. It needs the aircraft's own alternate-air control.
    let knob = !flight.air_knob.is_null();
    flight.bypassed = num(on(flight.restricted) && knob && sim.get_f(flight.air_knob) >= 0.5);
    if on(flight.restricted) && knob && !on(flight.bypassed) {
        flight.butterfly *= 0.75;
    }
    flight.governor = 2500.0 + 200.0 * clamp((flight.lever - DETENT) / (1.0 - DETENT), 0.0, 1.0);
    let rate =
        0.025 * (flight.rpm - flight.governor) + 0.003 * (flight.rpm - rt.engine.last_rpm) / dt;
    rt.engine.last_rpm = flight.rpm;
    flight.fine_stop = f64::from(refs.min_pitch.first(&*sim));
    let coarse_stop = f64::from(refs.max_pitch.first(&*sim));
    if !(flight.fine_stop >= 4.0
        && flight.fine_stop <= 15.0
        && coarse_stop >= 20.0
        && coarse_stop <= 35.0)
    {
        return false;
    }
    let fine = refs.prop_fine_fault.integer(&*sim) == 6;
    let coarse = refs.prop_coarse_fault.integer(&*sim) == 6;
    flight.governor_failure = if fine && coarse {
        2.0
    } else if fine {
        -1.0
    } else if coarse {
        1.0
    } else {
        0.0
    };
    let slew = governor_rate(rate, flight.effects.starvation, fine, coarse);
    flight.pitch = clamp(flight.pitch + slew * dt, flight.fine_stop, coarse_stop);
    let angle = flight.pitch as f32;
    let ratio = flight.butterfly as f32;
    sim.set_vf(refs.engine_throttle.handle, 0, &[ratio]);
    sim.set_vf(refs.pitch_out.handle, 0, &[angle]);
    true
}

/// Engine pumping and friction loss, calibrated only in a windmilling
/// descent. The simulator's stock 1.0 describes the donor IO-550, which keeps
/// full control of torque, blade pitch, engine speed, thrust and drag.
#[derive(Clone, Debug)]
pub struct Windmill {
    /// The friction ratio dataref, null when it is missing or read-only.
    pub friction: Ref,
    /// The ratio found before the plugin wrote its own.
    pub original: f32,
    /// The ratio in force, or 0 while the plugin leaves it alone.
    pub applied: f64,
    /// Whether someone else was seen writing the ratio.
    pub conflict_seen: bool,
}

impl Default for Windmill {
    fn default() -> Self {
        Self {
            friction: Ref::new("sim/aircraft2/engine/engine_friction_ratio"),
            original: 1.0,
            applied: 0.0,
            conflict_seen: false,
        }
    }
}

/// The friction ratio used while windmilling.
pub const WINDMILL_RATIO: f32 = 0.380;

/// Apply or withdraw the windmilling friction for this frame.
#[allow(clippy::neg_cmp_op_on_partial_ord)]
pub(super) fn windmill_update(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let flight = &rt.flight;
    let on_ground = rt.refs.on_ground.integer(&*sim);
    let mill = &mut rt.engine.windmill;
    if !mill.friction.bound() || mill.conflict_seen {
        return;
    }
    let now = mill.friction.scalar(&*sim);
    if mill.applied != 0.0 && !((now - WINDMILL_RATIO).abs() < 0.0001_f32) {
        mill.applied = 0.0;
        mill.conflict_seen = true;
        return;
    }
    if !live
        || on(flight.running)
        || flight.cranking
        || on_ground != 0
        || flight.rpm <= 500.0
        || flight.gph > 0.01
    {
        if mill.applied != 0.0 {
            sim.set_f(mill.friction.handle, mill.original);
        }
        mill.applied = 0.0;
        return;
    }
    if mill.applied == 0.0 && (now - 1.0).abs() < 0.0001_f32 {
        mill.original = now;
        sim.set_f(mill.friction.handle, WINDMILL_RATIO);
        if (mill.friction.scalar(&*sim) - WINDMILL_RATIO).abs() < 0.0001_f32 {
            mill.applied = f64::from(WINDMILL_RATIO);
        } else {
            mill.conflict_seen = true;
        }
    }
}

/// Wing span efficiency. The simulator derives it from the planform when the
/// aircraft loads (0.967 here) and the aircraft file has no field for it.
/// With that value the induced drag implied by the handbook's climb tables at
/// 2600 and 3150 lb is about a third too high, so light-weight climbs come out
/// too strong once the heavy ones match. The plugin scales the three wing
/// panels a side and leaves the tail and the propeller blades alone.
#[derive(Clone, Debug)]
pub struct Wing {
    /// The per-panel efficiency dataref, null when missing or read-only.
    pub efficiency: Ref,
    /// Calibration factor, published as `tune/wing_e`.
    pub factor: f64,
    /// The factor in force, or 0 while the plugin leaves the wing alone.
    pub applied: f64,
    /// The panels as the aircraft loaded them.
    pub loaded: [f32; WING_PANELS],
    /// The panels as the plugin last wrote them.
    pub sent: [f32; WING_PANELS],
    /// Whether the plugin's values are in place.
    pub owned: bool,
    /// Whether someone else changed the panels or the write did not hold.
    pub blocked: bool,
}

impl Default for Wing {
    fn default() -> Self {
        Self {
            efficiency: Ref::new("sim/aircraft/parts/acf_e"),
            factor: 1.0,
            applied: 0.0,
            loaded: [0.0; WING_PANELS],
            sent: [0.0; WING_PANELS],
            owned: false,
            blocked: false,
        }
    }
}

/// First wing panel in the efficiency array.
pub const WING_FIRST: i32 = 10;
/// Number of wing panels scaled.
pub const WING_PANELS: usize = 6;

fn same(a: &[f32; WING_PANELS], b: &[f32; WING_PANELS]) -> bool {
    a.iter().zip(b).all(|(x, y)| (x - y).abs() <= 1e-5_f32)
}

/// Apply or withdraw the wing efficiency calibration for this frame.
pub(super) fn wing_update(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let wing = &mut rt.engine.wing;
    if !wing.efficiency.bound() || wing.blocked {
        return;
    }
    let handle = wing.efficiency.handle;
    let mut now = [0.0_f32; WING_PANELS];
    if sim.get_vf(handle, WING_FIRST, &mut now) != WING_PANELS as i32 {
        return;
    }
    let wanted =
        live && wing.factor >= 0.8 && wing.factor <= 1.6 && (wing.factor - 1.0).abs() > 1e-6;
    if wing.owned && !same(&now, &wing.sent) {
        // A reload may hand back the planform value. Anything else means
        // another owner.
        if !same(&now, &wing.loaded) {
            wing.owned = false;
            wing.blocked = true;
            wing.applied = 0.0;
            sim.log("[SR20 G6] Wing efficiency changed externally. Calibration suspended.\n");
            return;
        }
        wing.owned = false;
    }
    if !wanted {
        if wing.owned {
            sim.set_vf(handle, WING_FIRST, &wing.loaded);
        }
        wing.owned = false;
        wing.applied = 0.0;
        return;
    }
    if !wing.owned {
        if now.iter().any(|&v| !(v > 0.90_f32 && v < 1.0_f32)) {
            return;
        }
        wing.loaded = now;
    }
    let mut next = [0.0_f32; WING_PANELS];
    for (slot, &loaded) in next.iter_mut().zip(&wing.loaded) {
        *slot = (f64::from(loaded) * wing.factor) as f32;
    }
    if !wing.owned || !same(&next, &wing.sent) {
        sim.set_vf(handle, WING_FIRST, &next);
        if sim.get_vf(handle, WING_FIRST, &mut wing.sent) != WING_PANELS as i32
            || !same(&next, &wing.sent)
        {
            sim.set_vf(handle, WING_FIRST, &wing.loaded);
            wing.blocked = true;
            wing.owned = false;
            wing.applied = 0.0;
            return;
        }
    }
    wing.owned = true;
    wing.applied = wing.factor;
}

/// The manifold-pressure reference, raised on a warm day: see
/// [`power::intake_scale`]. Never restored over another aircraft or a new
/// owner's value.
#[derive(Clone, Debug)]
pub struct IntakeAir {
    /// The reference pressure dataref, null when missing or read-only.
    pub reference: Ref,
    /// The reference as the aircraft loaded it, inHg.
    pub loaded: f32,
    /// The reference as the simulator holds it after the plugin's write.
    pub sent: f32,
    /// Whether the plugin's value is in place.
    pub owned: bool,
    /// Whether someone else changed the reference or the write did not hold.
    pub blocked: bool,
    /// The multiplier in force, published as `map_scale`.
    pub scale: f64,
}

impl Default for IntakeAir {
    fn default() -> Self {
        Self {
            reference: Ref::new("sim/aircraft/engine/acf_mpmax"),
            loaded: 0.0,
            sent: 0.0,
            owned: false,
            blocked: false,
            scale: 1.0,
        }
    }
}

/// Apply or withdraw the warm-day manifold-pressure correction for this frame.
pub(super) fn intake_air_update(rt: &mut Runtime, live: bool, dt: f64) {
    let sim = rt.sim.clone();
    let flight = &rt.flight;
    let air = &mut rt.engine.intake_air;
    if !air.reference.bound() || air.blocked {
        return;
    }
    let handle = air.reference.handle;
    let now = air.reference.scalar(&*sim);
    if air.owned && now != air.sent {
        air.owned = false;
        air.scale = 1.0;
        // A reload hands back the aircraft's value. Anything else means
        // another owner.
        if now != air.loaded {
            air.blocked = true;
            sim.log(
                "[SR20 G6] Manifold-pressure reference changed externally. Warm-day correction suspended.\n",
            );
            return;
        }
    }
    if live && !air.owned {
        if !(now > 27.0_f32 && now < 31.0_f32) {
            return;
        }
        air.loaded = now;
    }
    air.scale = if live {
        power::intake_scale(
            air.scale,
            flight.map_inhg,
            power::intake_limit(f64::from(air.loaded), flight.pa, flight.ias),
            flight.pa,
            flight.oat,
            dt,
            &flight.tune,
        )
    } else {
        1.0
    };
    if air.scale <= 1.0 {
        if air.owned {
            sim.set_f(handle, air.loaded);
        }
        air.owned = false;
        air.scale = 1.0;
        return;
    }
    let next = (f64::from(air.loaded) * air.scale) as f32;
    sim.set_f(handle, next);
    air.sent = air.reference.scalar(&*sim);
    if (air.sent - next).abs() > 1e-3_f32 {
        sim.set_f(handle, air.loaded);
        air.owned = false;
        air.blocked = true;
        air.scale = 1.0;
        return;
    }
    air.owned = true;
}

/// The two unused cylinder columns of the stock engine page. The page always
/// reserves six; the plugin leaves the spare pair at zero Fahrenheit rather
/// than show cylinders the engine does not have. These are the cockpit
/// indications, never the engine's own temperatures.
#[derive(Clone, Copy, Debug, Default)]
pub struct SpareColumns {
    /// What the columns held before the plugin blanked them.
    pub saved: [f32; 2],
    /// Whether the columns are blanked.
    pub applied: bool,
}

impl SpareColumns {
    /// Zero Fahrenheit, in Celsius.
    pub const BLANK: f32 = -32.0_f32 / 1.8_f32;

    /// Blank the spare columns of `gauge`, or put them back.
    pub fn show(&mut self, sim: &dyn Sim, gauge: Handle, hide: bool) {
        if !hide && !self.applied {
            return;
        }
        let mut v = [0.0_f32; 2];
        if sim.get_vf(gauge, 4, &mut v) != 2 {
            return;
        }
        for (value, saved) in v.iter_mut().zip(&mut self.saved) {
            if !self.applied || (*value - Self::BLANK).abs() > 0.01_f32 {
                *saved = *value;
            }
            *value = if hide { Self::BLANK } else { *saved };
        }
        sim.set_vf(gauge, 4, &v);
        self.applied = hide;
    }
}
