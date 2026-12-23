//! Airspeed calibration, stall warning and native TO/GA pitch reference.
//!
//! The simulator's installation-error interface is limited to the three
//! indicated airspeed instruments. The plugin never writes flight-model
//! speeds, calibrated airspeed or axes. Its one force, the propeller
//! installation loss, is in [`crate::airframe`].
pub(crate) mod approach;
pub(crate) mod comparison;
pub(crate) mod departure;
pub(crate) mod disconnect;
pub(crate) mod esp;
mod interlock;
mod lateral;
pub(crate) mod level;
mod minimum;
mod navigation;
mod preflight;
#[cfg(test)]
mod tests;
mod toga;
pub(crate) mod underspeed;
pub(crate) mod vertical;

use crate::{engine::on, flight::num, runtime::Runtime, sim::Ref};
use sr20g6_core::{airspeed::indicated_kias, num::max};

// Native director and release requests must all respect separate pitch
// and roll overrides as well as the combined flight director control.
const OVERRIDES: [&str; 9] = [
    "sim/operation/override/override_autopilot",
    "sim/operation/override/override_flightdir",
    "sim/operation/override/override_flightdir_ptch",
    "sim/operation/override/override_flightdir_roll",
    "sim/operation/override/override_flightcontrol",
    "sim/operation/override/override_control_surfaces",
    "sim/operation/override/override_joystick",
    "sim/operation/override/override_nav_heading",
    "sim/operation/override/override_gps",
];

const SECONDARY_STATIC_ERROR: &str = "sim/operation/failures/rel_static2_err";
const SECONDARY_INDICATOR: &str = "sim/operation/failures/rel_cop_asi";

#[derive(Clone, Copy, PartialEq)]
enum Source {
    /// Normal pressure estimate with the POH installation correction.
    Aircraft,
    /// Do not touch a failed or frozen display.
    Hold,
    /// Position error remains local to the host's affected pressure channel.
    Sensor(f32),
}

const PRIMARY_BLOCKAGE: &str = "sim/operation/failures/rel_static";
const ADC: [&str; 2] = [
    "sim/operation/failures/rel_adc_comp",
    "sim/operation/failures/rel_adc_comp_2",
];

/// Airspeed and stall-warning state.
#[derive(Clone, Debug)]
pub struct State {
    director: toga::Director,
    pub(crate) departure: departure::Departure,
    comparison: comparison::Check,
    pub(crate) lateral: lateral::Monitor,
    pub(crate) bank_scale: sr20g6_core::afcs::esp::BankScale,
    pub(crate) references: vertical::References,
    pub(crate) disconnect: disconnect::Warning,
    pub(crate) preflight: preflight::Checks,
    pub(crate) minimum: minimum::Alert,
    pub(crate) level: level::Level,
    pub(crate) protection: underspeed::Controller,
    /// Monitor captured GPS flight guidance and confirm roll reversion.
    pub navigation: navigation::Reversion,
    pub(crate) approach: approach::Approach,
    /// Stall-warning angle the plugin has set, or 0 while it leaves it alone.
    pub threshold: f64,
    /// Whether another writer was seen on the stall-warning angle.
    pub warned_conflict: bool,
    /// 1 while only the axial part of the airflow is sensed, under canopy.
    pub axial_pitot: f64,
    /// 1 while the plugin holds the airspeed override.
    pub owned: f64,
    /// Calibrated airspeed, kt.
    pub kcas: f64,
    /// Indicated airspeed the plugin writes, kt.
    pub calibrated: f64,
    /// Whether every dataref the calibration needs was found.
    pub available: bool,
    /// Pitot, static, airspeed and air-data failures.
    pub failures: [Ref; 14],
    /// The stall-warning angle, null when missing or read-only.
    pub stall_alpha: Ref,
    /// The stall-warning angle found before the plugin wrote its own.
    pub saved_alpha: f32,
    /// The parachute handle.
    pub canopy: Ref,
    /// The indicated airspeed override.
    pub lock: Ref,
    /// Speed of sound at the aircraft, m/s.
    pub sound: Ref,
    /// Static pressure at the aircraft, Pa.
    pub pressure: Ref,
    /// Sideslip, degrees.
    pub beta: Ref,
    /// Angle of attack, degrees.
    pub alpha: Ref,
    /// Alternate static source, 0 to 1.
    pub alternate: Ref,
    /// Pilot, copilot and standby airspeed indications.
    pub gauges: [Ref; 3],
    /// Read only when the secondary static source has a reported error.
    secondary_kcas: Ref,
    /// Pitot and static icing.
    pub ice: [Ref; 6],
}

impl Default for State {
    fn default() -> Self {
        Self {
            director: toga::Director::default(),
            departure: departure::Departure::default(),
            comparison: comparison::Check::default(),
            lateral: lateral::Monitor::default(),
            bank_scale: Default::default(),
            references: vertical::References::default(),
            navigation: navigation::Reversion::default(),
            approach: approach::Approach::default(),
            disconnect: disconnect::Warning::default(),
            preflight: preflight::Checks::default(),
            minimum: minimum::Alert::default(),
            level: level::Level::default(),
            protection: underspeed::Controller::default(),
            threshold: 0.0,
            warned_conflict: false,
            axial_pitot: 0.0,
            owned: 0.0,
            kcas: 0.0,
            calibrated: 0.0,
            available: false,
            failures: [
                Ref::new("sim/operation/failures/rel_pitot"),
                Ref::new("sim/operation/failures/rel_pitot2"),
                Ref::new("sim/operation/failures/rel_pitot_stby"),
                Ref::new(PRIMARY_BLOCKAGE),
                Ref::new("sim/operation/failures/rel_static2"),
                Ref::new("sim/operation/failures/rel_static_stby"),
                Ref::new("sim/operation/failures/rel_static1_err"),
                Ref::new(SECONDARY_STATIC_ERROR),
                Ref::new("sim/operation/failures/rel_static_stby_err"),
                Ref::new("sim/operation/failures/rel_ss_asi"),
                Ref::new(SECONDARY_INDICATOR),
                Ref::new("sim/operation/failures/rel_g_asi"),
                Ref::new(ADC[0]),
                Ref::new(ADC[1]),
            ],
            stall_alpha: Ref::new("sim/aircraft/overflow/acf_stall_warn_alpha"),
            saved_alpha: 0.0,
            canopy: Ref::new("sim/cockpit2/switches/parachute_deploy"),
            lock: Ref::new("sim/operation/override/override_ias"),
            sound: Ref::new("sim/weather/aircraft/speed_sound_ms"),
            pressure: Ref::new("sim/weather/aircraft/barometer_current_pas"),
            beta: Ref::new("sim/flightmodel/position/beta"),
            alpha: Ref::new("sim/flightmodel/position/alpha"),
            alternate: Ref::new("sim/cockpit2/switches/alternate_static_air_ratio"),
            gauges: [
                Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_copilot"),
                Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_stby"),
            ],
            secondary_kcas: Ref::new(
                "sim/cockpit2/gauges/indicators/calibrated_airspeed_kts_copilot",
            ),
            ice: [
                Ref::new("sim/flightmodel/failures/pitot_ice"),
                Ref::new("sim/flightmodel/failures/pitot_ice2"),
                Ref::new("sim/flightmodel/failures/pitot_ice_stby"),
                Ref::new("sim/flightmodel/failures/stat_ice"),
                Ref::new("sim/flightmodel/failures/stat_ice2"),
                Ref::new("sim/flightmodel/failures/stat_ice_stby"),
            ],
        }
    }
}

impl State {
    /// The X1000 calls both takeoff and go-around GA. Only an observed
    /// ground selection can identify a real takeoff reference.
    pub(crate) fn takeoff_modes(&self) -> [bool; 2] {
        self.director.takeoff
    }
}

/// Forget a pitch conflict only on a fresh flight or plugin activation.
pub fn rearm_director(rt: &mut Runtime) {
    rt.instruments.director.rearm();
    rt.instruments.departure.reset();
    rt.instruments.comparison = comparison::Check::default();
    rt.instruments.lateral.reset();
    rt.instruments.bank_scale = Default::default();
    rt.instruments.protection.reset(&*rt.sim);
    rt.instruments.references.clear();
    rt.instruments.references.corrected = 0;
    rt.instruments.references.inputs = 0;
    rt.instruments.references.last = 0;
    rt.instruments.navigation.reset();
    rt.instruments.approach.reset();
    rt.instruments.level.reset();
    rt.instruments.disconnect.reset();
    rt.instruments.preflight.reset();
    rt.instruments.minimum = minimum::Alert::default();
}

/// Change the reference on selection only. The native autopilot
/// computes and displays the director bars.
pub fn director(rt: &mut Runtime, live: bool) {
    let sim = &*rt.sim;
    let ground = rt.refs.on_ground.integer(sim) != 0;
    let allowed = live && !comparison::miscompare(rt);
    rt.instruments.director.update(sim, allowed, ground);
    if !live {
        rt.instruments.comparison = comparison::Check::default();
        rt.instruments.lateral.reset();
        rt.instruments.bank_scale = Default::default();
        rt.instruments.protection.release(sim);
        rt.instruments.navigation.release();
        rt.instruments.approach.input(approach::Axis::Both);
        rt.instruments.references.clear();
        rt.instruments.disconnect.release();
        rt.instruments.preflight.suspend();
        rt.instruments.level.cancel();
        rt.instruments.departure.cancel();
        rt.instruments.minimum.cue = Default::default();
    }
}

/// Sample after EIS receiver validity is known for this frame.
pub fn guidance(rt: &mut Runtime, dt: f64) {
    // Drop the FD channels before a trim or equipment release request.
    comparison::step(rt, dt);
    level::step(rt, dt);
    underspeed::step(rt, dt);
    navigation::step(rt, dt);
    approach::step(rt, dt);
    disconnect::step(rt, dt);
    preflight::step(rt, dt);
    esp::step(rt);
    minimum::step(rt, dt);
    vertical::step(rt, dt);
    departure::step(rt, dt);
    lateral::step(rt, dt);
}

/// Follow the flap position with the stall-warning angle, or restore it.
///
/// The wing's pressure switch is modelled as a flap-dependent threshold in
/// airframe angle of attack. The simulator still owns the warning, the horn
/// and its failures.
#[allow(clippy::manual_range_contains)]
pub fn schedule_warning(rt: &mut Runtime, run: bool) {
    let sim = rt.sim.clone();
    let ratio_ref = rt.refs.flap;
    let s = &mut rt.instruments;
    if !s.stall_alpha.bound() || s.warned_conflict {
        return;
    }
    let current = s.stall_alpha.scalar(&*sim);
    if s.threshold != 0.0 && (f64::from(current) - s.threshold).abs() > 0.001 {
        s.warned_conflict = true;
        s.threshold = 0.0;
        return;
    }
    let ratio = f64::from(ratio_ref.scalar(&*sim));
    if !run || !(ratio >= 0.0 && ratio <= 1.0) {
        if s.threshold != 0.0 {
            sim.set_f(s.stall_alpha.handle, s.saved_alpha);
        }
        s.threshold = 0.0;
        return;
    }
    if s.threshold == 0.0 {
        if f64::from((current - 11.0).abs()) > 0.001 {
            return;
        }
        s.saved_alpha = current;
    }
    s.threshold = if ratio < 0.5 {
        10.5 - 3.4 * ratio
    } else {
        8.8 - 2.0 * (ratio - 0.5)
    };
    if (f64::from(current) - s.threshold).abs() > 0.0001 {
        sim.set_f(s.stall_alpha.handle, s.threshold as f32);
    }
}

/// Look up the datarefs. False leaves the simulator's own airspeed in place.
pub fn bind(rt: &mut Runtime) -> bool {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let s = &mut rt.instruments;
    s.director.bind(sim);
    s.protection.bind(sim);
    s.level.bind(sim);
    s.departure.bind(sim);
    s.lateral.bind(sim);
    s.references.bind(sim);
    s.navigation.bind(sim);
    s.approach.bind(sim);
    s.disconnect.bind(sim);
    s.secondary_kcas.bind(sim);
    if s.stall_alpha.bind(sim) && !s.stall_alpha.writable(sim) {
        s.stall_alpha.unbind();
    }
    for r in [
        &mut s.lock,
        &mut s.pressure,
        &mut s.sound,
        &mut s.alpha,
        &mut s.beta,
        &mut s.alternate,
        &mut s.canopy,
    ] {
        if !r.bind(sim) {
            return false;
        }
    }
    for r in &mut s.gauges {
        if !r.bind(sim) || !r.writable(sim) {
            return false;
        }
    }
    for r in &mut s.failures {
        if !r.bind(sim) {
            return false;
        }
    }
    for r in &mut s.ice {
        if !r.bind(sim) {
            return false;
        }
    }
    s.lock.writable(sim)
}

/// Give the airspeed indicators back to the simulator.
pub fn release(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let s = &mut rt.instruments;
    if on(s.owned) && s.lock.integer(&*sim) != 0 {
        sim.set_i(s.lock.handle, 0);
    }
    s.axial_pitot = 0.0;
    s.owned = 0.0;
    s.kcas = 0.0;
    s.calibrated = 0.0;
}

/// Return the selected source ratio once for both ownership and calibration.
/// POH 3A-17 and 5-12 use the cabin source when the normal ports are blocked.
/// Only a fully open valve bypasses that one blockage. Leave the failure
/// itself, the altimeters and the vertical speed instruments with X-Plane.
fn available_source(rt: &Runtime) -> Option<(f64, [Source; 3])> {
    let sim = &*rt.sim;
    let s = &rt.instruments;
    if !s.available || (s.lock.integer(sim) != 0) != on(s.owned) {
        return None;
    }
    let alt = f64::from(s.alternate.scalar(sim));
    // An ADC outage does not change the pitot pressure at the other
    // instruments. With an ordinary static source, keep their POH correction
    // and never update the failed side. X1000 still flags that side. Mixed
    // alternate-static failures and all physical obstructions stay native.
    let mut live = [Source::Aircraft; 3];
    let mut single = false;
    for r in &s.failures {
        if r.integer(sim) != 6 || (r.name == PRIMARY_BLOCKAGE && alt == 1.0) {
            continue;
        }
        if alt != 0.0 {
            return None;
        }
        // Only handle a local display or pressure fault in isolation.
        // Yield mixed failures to X-Plane, including an ADC plus any
        // physical fault. Neither of these paths changes static pressure.
        if single {
            return None;
        }
        if let Some(side) = ADC.iter().position(|name| *name == r.name) {
            live[side] = Source::Hold;
        } else if live == [Source::Aircraft; 3] {
            single = true;
            live[1] = match r.name {
                SECONDARY_INDICATOR => Source::Hold,
                SECONDARY_STATIC_ERROR if s.secondary_kcas.bound() => {
                    let kcas = s.secondary_kcas.scalar(sim);
                    if !kcas.is_finite() || kcas < 0.0 {
                        return None;
                    }
                    Source::Sensor(kcas)
                }
                _ => return None,
            };
        } else {
            return None;
        }
    }
    if s.ice.iter().any(|r| r.scalar(sim) != 0.0) {
        return None;
    }
    Some((alt, live))
}

/// Write the calibrated airspeed for this frame.
#[allow(clippy::manual_range_contains)]
pub fn update(rt: &mut Runtime) {
    let Some((alt, live)) = available_source(rt) else {
        release(rt);
        return;
    };
    let sim = rt.sim.clone();
    let sim = &*sim;
    let s = &rt.instruments;
    let a = f64::from(s.sound.scalar(sim));
    let p = f64::from(s.pressure.scalar(sim));
    let v = f64::from(rt.refs.true_speed.scalar(sim));
    let f = f64::from(rt.refs.flap.scalar(sim));
    let aoa = f64::from(s.alpha.scalar(sim));
    let slip = f64::from(s.beta.scalar(sim));
    let unusual = slip.abs() >= 20.0 || aoa.abs() >= 25.0;
    let axial = unusual && s.canopy.integer(sim) == 1 && rt.refs.on_ground.integer(sim) == 0;
    if !(v >= 0.0
        && v < 130.0
        && a > 240.0
        && a < 400.0
        && p > 30000.0
        && p < 115000.0
        && (aoa + slip).is_finite()
        && (!unusual || axial)
        && f >= 0.0
        && f <= 1.0
        && alt >= 0.0
        && alt <= 1.0)
    {
        release(rt);
        return;
    }
    // A forward-facing tube cannot measure negative dynamic pressure. Under
    // canopy, outside the handbook's calibration, only the positive axial
    // velocity is approximated. Other unusual attitudes stay with the
    // simulator.
    const RAD: f64 = std::f64::consts::PI / 180.0;
    let sensed = if axial {
        v * max(0.0, (aoa * RAD).cos() * (slip * RAD).cos())
    } else {
        v
    };
    let impact = p * ((1.0 + 0.2 * (sensed / a) * (sensed / a)).powf(3.5) - 1.0);
    let kcas =
        (340.294 / 0.5144444444) * (5.0 * ((1.0 + impact / 101325.0).powf(2.0 / 7.0) - 1.0)).sqrt();
    let primary = indicated_kias(kcas, f, false);
    let calibrated = if axial {
        kcas
    } else {
        primary + alt * (indicated_kias(kcas, f, true) - primary)
    };
    let s = &mut rt.instruments;
    s.kcas = kcas;
    s.calibrated = calibrated;
    if !calibrated.is_finite() {
        release(rt);
        return;
    }
    if !on(s.owned) {
        sim.set_i(s.lock.handle, 1);
        if s.lock.integer(sim) == 0 {
            return;
        }
        s.owned = 1.0;
    }
    for (gauge, source) in s.gauges.iter().zip(live) {
        let ias = match source {
            Source::Aircraft => calibrated as f32,
            Source::Hold => continue,
            Source::Sensor(v) => indicated_kias(f64::from(v), f, false) as f32,
        };
        sim.set_f(gauge.handle, ias);
    }
    s.axial_pitot = num(axial);
    rt.flight.ias = calibrated;
}
