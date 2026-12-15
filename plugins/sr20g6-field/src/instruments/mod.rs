//! Airspeed calibration and the stall-warning schedule.
//!
//! The simulator's installation-error interface is limited to the three
//! indicated airspeed instruments. The plugin never writes flight-model
//! speeds, calibrated airspeed or axes. Its one force, the propeller
//! installation loss, is in [`crate::airframe`].
#[cfg(test)]
mod tests;

use crate::{engine::on, flight::num, runtime::Runtime, sim::Ref};
use sr20g6_core::{airspeed::indicated_kias, num::max};

/// Airspeed and stall-warning state.
#[derive(Clone, Debug)]
pub struct State {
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
    /// Pitot and static icing.
    pub ice: [Ref; 6],
}

impl Default for State {
    fn default() -> Self {
        Self {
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
                Ref::new("sim/operation/failures/rel_static"),
                Ref::new("sim/operation/failures/rel_static2"),
                Ref::new("sim/operation/failures/rel_static_stby"),
                Ref::new("sim/operation/failures/rel_static1_err"),
                Ref::new("sim/operation/failures/rel_static2_err"),
                Ref::new("sim/operation/failures/rel_static_stby_err"),
                Ref::new("sim/operation/failures/rel_ss_asi"),
                Ref::new("sim/operation/failures/rel_cop_asi"),
                Ref::new("sim/operation/failures/rel_g_asi"),
                Ref::new("sim/operation/failures/rel_adc_comp"),
                Ref::new("sim/operation/failures/rel_adc_comp_2"),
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
        10.5 - 6.0 * ratio
    } else {
        7.5 - 4.2 * (ratio - 0.5)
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

/// Whether the calibration may run: everything found, nobody else holding
/// the override and no pitot, static or air-data failure or icing.
fn healthy(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let s = &rt.instruments;
    if !s.available || (s.lock.integer(sim) != 0) != on(s.owned) {
        return false;
    }
    if s.failures.iter().any(|r| r.integer(sim) == 6) {
        return false;
    }
    if s.ice.iter().any(|r| r.scalar(sim) != 0.0) {
        return false;
    }
    true
}

/// Write the calibrated airspeed for this frame.
#[allow(clippy::manual_range_contains)]
pub fn update(rt: &mut Runtime) {
    if !healthy(rt) {
        release(rt);
        return;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    let s = &rt.instruments;
    let a = f64::from(s.sound.scalar(sim));
    let p = f64::from(s.pressure.scalar(sim));
    let v = f64::from(rt.refs.true_speed.scalar(sim));
    let f = f64::from(rt.refs.flap.scalar(sim));
    let alt = f64::from(s.alternate.scalar(sim));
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
    for gauge in &s.gauges {
        sim.set_f(gauge.handle, calibrated as f32);
    }
    s.axial_pitot = num(axial);
    rt.flight.ias = calibrated;
}
