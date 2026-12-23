//! The corrections the plugin writes into the simulator's engine and airframe:
//! the power limit, the fuel map, the propeller linkage, friction with the airflow driving the engine,
//! wing efficiency, the manifold-pressure reference and the spare cylinder
//! columns of the stock engine page.
use super::{matches, on};
use crate::{
    flight::RATED,
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
};
use sr20g6_core::{
    engine_health::{governor_demand, governor_rate},
    ignition, losses,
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
            // A start the gate holds keeps 2 % (start.rs).
            0.98,
        );
    }
    engine.written = (f64::from(engine.original) * flight.power_trim * (1.0 - flight.loss)) as f32;
    sim.set_f(rt.refs.rated.handle, engine.written);
}

/// The fuel map the plugin scales. The simulator's rich ratio also changes
/// shaft power, so injector delivery is modelled through the brake specific
/// fuel consumption map instead and the pilot's mixture sets enrichment.
/// Inside the handbook's range the map is trimmed until fuel flow is the
/// deck's figure for the engine's air flow and mixture. Below the governor
/// use a separate air-charge estimate. Thrust and the aircraft's state are never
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
    /// Whether `base` holds the map as the aircraft loaded it.
    pub owned_once: bool,
    /// Trim that brings fuel flow onto the deck.
    pub trim: power::Trim,
}

impl FuelMap {
    // Stay below the same strict bound used when reading the coefficients.
    const SFC_END: f32 = 1.0e-6;
    const NORMAL_LIMIT: f64 = 2.;

    /// At low manifold pressure the native engine can still turn rapidly
    /// with very little shaft output. A fixed 2x ceiling then clips the
    /// richer mixtures first as the engine moves away from best power.
    /// Allow up to one more unit of scale in this corner only. Use the
    /// same charge and governor anchors as the off-governor fuel estimate.
    fn limit(&self, rpm: f64, map_inhg: f64, part_weight: f64, ground: f64) -> f64 {
        let speed = clamp((rpm - 1800.) / 450., 0., 1.);
        let low_mp = clamp((12. - map_inhg) / 2., 0., 1.);
        // Ease to a flat limit as the governor transition begins.
        // At 1,213 RPM on the ground the old 2x ceiling limited the
        // charge estimate to 2.77 gal/h. Allow up to 2.6x only with
        // accepted low-speed induction and healthy part-load metering.
        // Never stack the two allowances or exceed a coefficient limit.
        let extra = part_weight * max(speed * (2. - speed) * low_mp, 0.60 * ground);
        let largest = self.base.into_iter().fold(0., f32::max);
        let safe = f64::from(Self::SFC_END.next_down()) / f64::from(largest);
        min(Self::NORMAL_LIMIT + extra, safe)
    }
}

pub(super) fn fuel_points(rt: &Runtime) -> [Ref; 4] {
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
    let trim = &mut rt.engine.fuel_map.trim;
    trim.value = min(trim.value, FuelMap::NORMAL_LIMIT);
    rt.engine.enrichment = 1.0;
}

/// Deposits reduce combustion efficiency, not the air entering the
/// cylinders. Keep charge metering through gradual fouling and normal
/// magneto timing on the ground only. No tolerance on the total loss:
/// any other derate still hands part-load fueling back to the simulator.
pub(super) fn charge_allowed(rt: &Runtime) -> bool {
    let f = &rt.flight;
    if f.cranking || !f.fuel_pressure.is_finite() || f.fuel_pressure <= 0. {
        return false;
    }
    if f.effects.power_loss == 0. {
        return true;
    }
    let m = &rt.engine.models;
    if rt.refs.on_ground.integer(&*rt.sim) != 1
        || f.engine_transients.start_roughness > 0.
        || m.faults != ignition::Faults::default()
        || m.feed_loss > 0.
        || m.oil.seized
        || m.stop_s > 0.
    {
        return false;
    }
    let mut expected = f.effects.deposit_loss;
    if f.single_mag && m.ignition.power_loss == ignition::LEFT_LATE_LOSS {
        expected = super::models::combine(expected, ignition::LEFT_LATE_LOSS);
    } else if m.ignition.power_loss != 0. {
        return false;
    }
    f.effects.power_loss == expected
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
        if !(v > 0.0 && v < FuelMap::SFC_END)
            || !point.writable(&*sim)
            || (map.owned && v != map.sent[n])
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
    rt.engine.fuel_map.owned_once = true;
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
    let healthy = charge_allowed(rt);
    let engine = &mut rt.engine;
    // This frame's flow was metered with the map written last frame.
    let applied = if engine.fuel_map.owned {
        engine.enrichment
    } else {
        1.0
    };
    let (gph, weight) = deck.metering(healthy);
    let part_weight = if healthy && !flight.single_mag {
        deck.part_weight
    } else {
        0.
    };
    let limit = engine.fuel_map.limit(
        flight.rpm,
        flight.map_inhg,
        part_weight,
        engine.intake_air.ground.weight,
    );
    let trim = &mut engine.fuel_map.trim;
    // Do not carry extra scale through a throttle advance, a fault or idle.
    trim.value = min(trim.value, limit);
    trim.follow(gph, flight.gph, applied, weight, dt, 0.6, limit);
    engine.enrichment = min(trim.blend(rest, weight), limit);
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
        rt.engine.conflicts.startup_closed = true;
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
    let refs = &rt.refs;
    let conflicts = &mut rt.engine.conflicts;
    // A paired clear at startup can follow several seconds at idle on the
    // ramp (3.232 s on H). Keep the original maximum for a loaded lever.
    // Only an uninterrupted idle start earns the longer window. End both
    // on first movement, shutdown or throttle use, even if later reversed.
    const STARTUP_PAIR_S: f64 = 2.25;
    const IDLE_PAIR_S: f64 = 6.;
    const IDLE: f64 = 0.01;
    conflicts.startup_s += dt;
    if !conflicts.startup_closed {
        let lever = rt.flight.lever;
        let initial = *conflicts.startup_lever.get_or_insert(lever);
        let idle = initial <= IDLE && lever <= IDLE;
        let limit = if idle { IDLE_PAIR_S } else { STARTUP_PAIR_S };
        conflicts.startup_closed = !(conflicts.startup_s <= limit
            && on(rt.flight.running)
            && (lever - initial).abs() <= IDLE
            && (lever <= IDLE) == (initial <= IDLE)
            && refs.on_ground.integer(&*sim) == 1
            && refs.groundspeed.scalar(&*sim).abs() < 0.25);
    }
    if !on(rt.flight.running) {
        rt.flight.bypassed = 0.0;
        uncouple(rt);
        return true;
    }
    let flight = &mut rt.flight;
    if !(flight.lever >= 0.0 && flight.lever <= 1.01) {
        return false;
    }
    let pitch = refs.pitch_lock.integer(&*sim);
    let throttle = refs.throttle_lock.integer(&*sim);
    let held = pitch != 0 || throttle != 0;
    let retry_pair = on(flight.coupled) && !held && !conflicts.startup_closed;
    if retry_pair {
        // Re-enter the acquisition path to seed pitch and RPM and verify both.
        conflicts.startup_closed = true;
        flight.coupled = 0.;
    }
    if !on(flight.coupled) {
        flight.pitch = f64::from(refs.blade.first(&*sim));
        if !flight.pitch.is_finite() {
            return false;
        }
        // Another writer holds the overrides: the governor stands down and
        // the rest of the model keeps running on the simulator's own
        // linkage. It takes them back once they have been free two seconds.
        let quiet = &mut conflicts.quiet[0];
        if held {
            if !conflicts.overrides {
                sim.log(&format!("[SR20 G6] Overrides occupied before acquisition (pitch={pitch}, throttle={throttle}, t={:.3}).\n", conflicts.startup_s));
            }
            conflicts.startup_closed = true;
            conflicts.overrides = true;
            quiet.settled(false, dt);
            return true;
        }
        if conflicts.overrides {
            if !quiet.settled(true, dt) {
                return true;
            }
            conflicts.overrides = false;
            *quiet = Default::default();
        }
        sim.set_i(refs.throttle_lock.handle, 1);
        sim.set_i(refs.pitch_lock.handle, 1);
        flight.coupled = 1.0;
        rt.engine.last_rpm = flight.rpm;
    }
    let pitch = refs.pitch_lock.integer(&*sim);
    let throttle = refs.throttle_lock.integer(&*sim);
    if pitch == 0 || throttle == 0 {
        sim.log(&format!("[SR20 G6] Override readback lost (pitch={pitch}, throttle={throttle}, t={:.3}, ground={}, speed={:.2}).\n",
            conflicts.startup_s, refs.on_ground.integer(&*sim), refs.groundspeed.scalar(&*sim)));
        conflicts.startup_closed = true;
        // Someone else released an override the plugin held. Let go of the
        // other one too: left behind, it would freeze its lever with nobody
        // driving it, and would look like another writer's from then on.
        sim.set_i(refs.pitch_lock.handle, 0);
        sim.set_i(refs.throttle_lock.handle, 0);
        flight.coupled = 0.0;
        flight.governor = 0.0;
        flight.butterfly = 0.0;
        conflicts.overrides = true;
        conflicts.quiet[0] = Default::default();
        return true;
    }
    if retry_pair {
        sim.log(&format!(
            "[SR20 G6] Both overrides cleared at startup. Reacquired and verified at rest (t={:.3}, dt={dt:.3}).\n",
            conflicts.startup_s,
        ));
    }
    const DETENT: f64 = 0.875;
    flight.butterfly = min(flight.lever / DETENT, 1.0);
    // Filter ice or a selected blockage limits the engine's effective
    // opening; the simulator's engine works out manifold pressure, speed and
    // flow from it. Alternate air bypasses the filter (induction.rs).
    let opening = rt.engine.models.induction.opening;
    if opening > 0.0 {
        flight.butterfly *= opening;
    }
    flight.governor = 2500.0 + 200.0 * clamp((flight.lever - DETENT) / (1.0 - DETENT), 0.0, 1.0);
    let acceleration = (flight.rpm - rt.engine.last_rpm) / dt;
    let rate = governor_demand(flight.rpm, flight.governor, acceleration);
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

/// Engine pumping and friction loss while the airflow drives the propeller:
/// with the engine dead in flight, idling with the throttle closed, and seized
/// (`sr20g6_core::losses`). The simulator keeps full control of torque, blade
/// pitch, engine speed, thrust and drag.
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

/// The ratio this frame calls for, 1 to leave the simulator's own.
fn wanted_loss(rt: &Runtime, live: bool) -> f64 {
    let flight = &rt.flight;
    if live && rt.engine.models.oil.seized {
        losses::SEIZED
    } else if !live || flight.cranking || flight.rpm.is_nan() || flight.rpm <= 500.0 {
        1.0
    } else if on(flight.running) {
        losses::firing(flight.lever, flight.tas / 1.94384449, flight.rpm)
    } else if rt.refs.on_ground.integer(&*rt.sim) != 0 || flight.gph > 0.01 {
        1.0
    } else {
        losses::windmilling(flight.rpm)
    }
}

/// Apply or withdraw the friction ratio for this frame.
pub(super) fn windmill_update(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let want = wanted_loss(rt, live) as f32;
    let mill = &mut rt.engine.windmill;
    if !mill.friction.bound() || mill.conflict_seen {
        return;
    }
    let same = |a: f32, b: f32| (a - b).abs() < 0.0001_f32;
    let now = mill.friction.scalar(&*sim);
    if mill.applied != 0.0 && !same(now, mill.applied as f32) {
        mill.applied = 0.0;
        mill.conflict_seen = true;
        return;
    }
    if want == 1.0 {
        if mill.applied != 0.0 {
            sim.set_f(mill.friction.handle, mill.original);
        }
        mill.applied = 0.0;
        return;
    }
    if mill.applied == 0.0 {
        // Only the aircraft's own value is replaced.
        if !same(now, 1.0) {
            return;
        }
        mill.original = now;
    }
    sim.set_f(mill.friction.handle, want);
    if same(mill.friction.scalar(&*sim), want) {
        mill.applied = f64::from(want);
    } else {
        mill.applied = 0.0;
        mill.conflict_seen = true;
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
    /// Additional low-speed induction factor accepted by the simulator.
    pub ground: power::ground::Induction,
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
            ground: power::ground::Induction::default(),
        }
    }
}

/// Apply or withdraw the warm-day manifold-pressure correction for this frame.
pub(super) fn intake_air_update(
    rt: &mut Runtime,
    live: bool,
    dt: f64,
    ground: power::ground::Induction,
) {
    let sim = rt.sim.clone();
    let flight = &rt.flight;
    let air = &mut rt.engine.intake_air;
    air.ground = power::ground::Induction::default();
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
    let warm = if live {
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
    // Limit the rise while the engine catches. A rapid opening or
    // advancing into the takeoff regime must remove it immediately.
    let next_scale = warm * (1. + ground.extra);
    air.scale = if live {
        next_scale.min(air.scale.max(warm) + dt * 0.8)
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
    if ground.extra > 0. {
        air.ground.extra = (air.scale / warm - 1.).max(0.);
        air.ground.weight = ground.weight * (air.ground.extra / ground.extra).min(1.);
    }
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
