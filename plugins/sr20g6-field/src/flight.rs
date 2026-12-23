//! What the plugin samples from the aircraft each frame, and the datarefs it
//! reads them from.
//!
//! Flags the plugin publishes are kept as `f64` holding 0 or 1, the value a
//! reader of the dataref sees.
use crate::sim::{Handle, Ref, Sim};
use sr20g6_core::{
    book::{Climb, Cruise},
    condition::{Condition, Effects},
    engine_health::{EngineTransients, WarmIntake},
    power::Tune,
};
use std::path::PathBuf;

/// The `version` dataref reports 139 for the 1.39 systems trial.
pub const VERSION: u32 = 139;
/// Watts in one horsepower.
pub const WATT_PER_HP: f64 = 745.699872;
/// Rated shaft power in watts.
pub const RATED: f64 = 215.0 * WATT_PER_HP;
/// Pounds in one kilogram.
pub const LB_PER_KG: f64 = 2.20462262;

/// 1.0 for true and 0.0 for false.
pub fn num(flag: bool) -> f64 {
    if flag { 1.0 } else { 0.0 }
}

/// The aircraft state shared by every part of the plugin.
#[derive(Clone, Debug)]
pub struct Flight {
    /// 1 while the plugin is switched on. Writable from outside.
    pub enabled: f64,
    /// 1 while the user's aircraft is the SR20 G6.
    pub matched: f64,
    /// 1 while the plugin is sampling and driving the aircraft.
    pub active: f64,
    /// 0 once the condition file could not be read or written.
    pub state_ok: f64,
    /// 1 while the engine runs.
    pub running: f64,
    /// Engine speed.
    pub rpm: f64,
    /// Raw manifold pressure in inHg for the engine model and diagnostics.
    pub map_inhg: f64,
    /// Local absolute pressure in Pa while parked, if available.
    pub parked_pressure_pa: Option<f64>,
    /// Time the stopped MAP and stationary inputs have agreed, capped at settling.
    pub map_rest_s: f64,
    /// Number of transitions to the stopped MAP indication on this flight.
    pub map_rests: f64,
    /// Shaft power as a percentage of rated power.
    pub power_pct: f64,
    /// Fuel flow, US gal/h.
    pub gph: f64,
    /// Power lever position, 0 to 1.
    pub lever: f64,
    /// Mixture control position, 0 to 1.
    pub mixture: f64,
    /// Pressure altitude, ft.
    pub pa: f64,
    /// Outside air temperature, deg C.
    pub oat: f64,
    /// Gross weight, lb.
    pub lb: f64,
    /// True airspeed, kt.
    pub tas: f64,
    /// Indicated airspeed, kt.
    pub ias: f64,
    /// Vertical speed, ft/min.
    pub fpm: f64,
    /// Flap deployment, percent.
    pub flaps: f64,
    /// Oil temperature, deg F.
    pub oil_f: f64,
    /// 1 while the handbook cruise figures apply.
    pub cruise_valid: f64,
    /// 1 while the handbook climb figures apply.
    pub climb_valid: f64,
    /// Handbook full-power fuel flow at this altitude, US gal/h.
    pub climb_flow: f64,
    /// Fraction of rated power currently removed by engine condition.
    pub loss: f64,
    /// 1 while the aircraft is parked with the engine stopped.
    pub park: f64,
    /// Governed speed the propeller control asks for.
    pub governor: f64,
    /// Throttle plate opening sent to the engine, 0 to 1.
    pub butterfly: f64,
    /// Blade angle the plugin commands, degrees.
    pub pitch: f64,
    /// 1 while the plugin holds the throttle and propeller overrides.
    pub coupled: f64,
    /// Fine-pitch stop, degrees.
    pub fine_stop: f64,
    /// How far the engine deck applies, 0 to 1.
    pub deck_weight: f64,
    /// Engine-deck shaft power, percent of rated.
    pub deck_pct: f64,
    /// Engine-deck fuel flow, US gal/h.
    pub deck_gph: f64,
    /// Factor applied to the simulator's power limit.
    pub power_trim: f64,
    /// Mixture relative to peak, from the engine deck.
    pub mixture_relative: f64,
    /// Mixture strength, from the engine deck.
    pub mixture_strength: f64,
    /// Calibration values, writable from outside for flight trials.
    pub tune: Tune,
    /// Whether one complete sample has been taken this flight.
    pub have_sample: bool,
    /// Cylinder head temperatures, deg F.
    pub cht_f: [f64; 4],
    /// Exhaust gas temperatures, deg F.
    pub egt_f: [f64; 4],
    /// Fuel in the left and right tanks, US gal.
    pub fuel_gal: [f64; 2],
    /// Handbook cruise figures for the present setting.
    pub cruise: Cruise,
    /// Handbook climb figures for the present conditions.
    pub climb: Climb,
    /// Engine condition carried between flights.
    pub condition: Condition,
    /// What that condition does to the engine now.
    pub effects: Effects,
    /// Priming, cranking and uneven-start state.
    pub engine_transients: EngineTransients,
    /// Fuel left in a warm intake after shutdown.
    pub warm_intake: WarmIntake,
    /// The simulator's own oil pressure, psi.
    pub oil_pressure: f64,
    /// Governor failure: -1 fine, 1 coarse, 2 both, 0 none.
    pub governor_failure: f64,
    /// Fuel in the intake, as the simulator reports it.
    pub intake_fuel: f64,
    /// Fuel pressure, psi.
    pub fuel_pressure: f64,
    /// 1 while a partial intake blockage is simulated.
    pub restricted: f64,
    /// 1 while alternate air bypasses that blockage.
    pub bypassed: f64,
    /// The aircraft's alternate-air knob, once the blockage has been used.
    pub air_knob: Handle,
    /// Whether the starter is engaged.
    pub cranking: bool,
    /// Whether the key selects a single magneto.
    pub single_mag: bool,
    /// Where engine condition is kept between flights.
    pub state_file: Option<PathBuf>,
    /// Whether the condition file has been read.
    pub loaded: bool,
    /// Whether the condition has changed since it was last saved.
    pub dirty: bool,
    /// Whether the condition file was unreadable and is being left alone.
    pub bad_state: bool,
    /// Seconds since the condition was last saved.
    pub unsaved: f64,
    /// Phase of the roughness oscillation, radians.
    pub phase: f64,
    /// Message at the foot of the engine-log window.
    pub notice: &'static str,
}

impl Flight {
    const MAP_SETTLE_S: f64 = 0.25;

    /// A stopped manifold equalizes with local air. Only recognize the
    /// two observed native discrepancies. The lower-pressure fit checks
    /// the input at KSLC. It never supplies a display or engine value.
    fn stopped_map(&self) -> Option<f64> {
        let local = self.parked_pressure_pa? / 3386.39;
        let scaled = local * (28.92 / 29.92);
        let elevated = (24.75..=26.30).contains(&local)
            && (self.map_inhg - scaled.min(1.20 * local - 6.10)).abs() <= 0.02;
        (self.park == 1.0
            && (15.0..=33.0).contains(&local)
            && ((self.map_inhg - scaled).abs() <= 0.02 || elevated))
            .then_some(local)
    }

    /// A moving prop can cross zero several times on compression. Require
    /// consecutive still frames before changing the displayed source.
    /// A crank, recoil or invalid sample releases it immediately.
    pub fn update_map_rest(&mut self, dt: f64) {
        if self.stopped_map().is_none() || !dt.is_finite() || dt <= 0.0 {
            self.map_rest_s = 0.0;
        } else if self.map_rest_s < Self::MAP_SETTLE_S {
            self.map_rest_s = (self.map_rest_s + dt.min(0.05)).min(Self::MAP_SETTLE_S);
            if self.map_rest_s >= Self::MAP_SETTLE_S {
                self.map_rests += 1.0;
            }
        }
    }

    /// Indication only. Engine and fuel calculations retain their raw input.
    pub fn indicated_map_inhg(&self) -> f64 {
        if self.map_rest_s >= Self::MAP_SETTLE_S
            && let Some(ambient) = self.stopped_map()
        {
            return ambient;
        }
        self.map_inhg
    }
}

impl Default for Flight {
    fn default() -> Self {
        Self {
            enabled: 1.0,
            matched: 0.0,
            active: 0.0,
            state_ok: 1.0,
            running: 0.0,
            rpm: 0.0,
            map_inhg: 0.0,
            parked_pressure_pa: None,
            map_rest_s: 0.0,
            map_rests: 0.0,
            power_pct: 0.0,
            gph: 0.0,
            lever: 0.0,
            mixture: 0.0,
            pa: 0.0,
            oat: 0.0,
            lb: 0.0,
            tas: 0.0,
            ias: 0.0,
            fpm: 0.0,
            flaps: 0.0,
            oil_f: 0.0,
            cruise_valid: 0.0,
            climb_valid: 0.0,
            climb_flow: 0.0,
            loss: 0.0,
            park: 0.0,
            governor: 0.0,
            butterfly: 0.0,
            pitch: 0.0,
            coupled: 0.0,
            fine_stop: 0.0,
            deck_weight: 0.0,
            deck_pct: 0.0,
            deck_gph: 0.0,
            power_trim: 1.0,
            mixture_relative: 0.0,
            mixture_strength: 0.0,
            tune: Tune::default(),
            have_sample: false,
            cht_f: [0.0; 4],
            egt_f: [0.0; 4],
            fuel_gal: [0.0; 2],
            cruise: Cruise::default(),
            climb: Climb::default(),
            condition: Condition::default(),
            effects: Effects::default(),
            engine_transients: EngineTransients::default(),
            warm_intake: WarmIntake::default(),
            oil_pressure: 0.0,
            governor_failure: 0.0,
            intake_fuel: 0.0,
            fuel_pressure: 0.0,
            restricted: 0.0,
            bypassed: 0.0,
            air_knob: Handle::NULL,
            cranking: false,
            single_mag: false,
            state_file: None,
            loaded: false,
            dirty: false,
            bad_state: false,
            unsaved: 0.0,
            phase: 0.0,
            notice: "",
        }
    }
}

macro_rules! refs {
    ($($(#[$doc:meta])* $field:ident = $name:literal,)*) => {
        /// The simulator datarefs the plugin cannot run without.
        // No handles for the pilot's axis commands, except read-only lever sampling.
        #[derive(Clone, Debug)]
        pub struct Refs {
            $($(#[$doc])* pub $field: Ref,)*
        }

        impl Default for Refs {
            fn default() -> Self {
                Self { $($field: Ref::new($name),)* }
            }
        }

        impl Refs {
            /// Look every dataref up. Returns the name of the first one the
            /// simulator does not have.
            pub fn bind(&mut self, sim: &dyn Sim) -> Result<(), &'static str> {
                $(if !self.$field.bind(sim) { return Err(self.$field.name); })*
                Ok(())
            }
        }
    };
}

// In the order the plugin looks them up and reports a missing one.
refs! {
    paused = "sim/time/paused",
    replay = "sim/operation/prefs/replay_mode",
    period = "sim/operation/misc/frame_rate_period",
    icao = "sim/aircraft/view/acf_ICAO",
    on_ground = "sim/flightmodel/failures/onground_any",
    groundspeed = "sim/flightmodel/position/groundspeed",
    altitude = "sim/flightmodel2/position/pressure_altitude",
    temperature = "sim/weather/aircraft/temperature_ambient_deg_c",
    oil_p = "sim/flightmodel/engine/ENGN_oil_press_psi",
    fuel_p = "sim/flightmodel/engine/ENGN_fuel_press_psi",
    intake = "sim/flightmodel2/engines/engine_fuel_in_intake",
    key_position = "sim/cockpit2/engine/actuators/ignition_key",
    starter = "sim/cockpit2/engine/actuators/starter_hit",
    pump_fault = "sim/operation/failures/rel_oilpmp0",
    prop_fine_fault = "sim/operation/failures/rel_prpfin0",
    prop_coarse_fault = "sim/operation/failures/rel_prpcrs0",
    weight = "sim/flightmodel/weight/m_total",
    tanks = "sim/flightmodel/weight/m_fuel",
    true_speed = "sim/flightmodel/position/true_airspeed",
    indicated = "sim/flightmodel/position/indicated_airspeed",
    vertical = "sim/flightmodel/position/vh_ind_fpm",
    flap = "sim/cockpit2/controls/flap_system_deploy_ratio",
    throttle = "sim/flightmodel/engine/ENGN_thro",
    mix = "sim/flightmodel/engine/ENGN_mixt",
    ignition = "sim/flightmodel/engine/ENGN_running",
    tach = "sim/flightmodel/engine/ENGN_tacrad",
    manifold = "sim/flightmodel/engine/ENGN_MPR",
    fuel = "sim/flightmodel/engine/ENGN_FF_",
    output = "sim/cockpit2/engine/indicators/power_watts",
    rated = "sim/aircraft2/engine/max_power_limited_watts",
    oil = "sim/flightmodel/engine/ENGN_oil_temp_c",
    cht = "sim/flightmodel2/engines/CHT_CYL_cel",
    egt = "sim/flightmodel2/engines/EGT_CYL_cel",
    throttle_lock = "sim/operation/override/override_throttles",
    pitch_lock = "sim/operation/override/override_prop_pitch",
    engine_throttle = "sim/flightmodel/engine/ENGN_thro_use",
    pitch_out = "sim/flightmodel/engine/POINT_pitch_deg_use",
    blade = "sim/flightmodel2/engines/prop_pitch_deg",
    cht_display = "sim/cockpit2/engine/indicators/CHT_CYL_deg_cel",
    egt_display = "sim/cockpit2/engine/indicators/EGT_CYL_deg_cel",
    power_lo = "sim/aircraft/overflow/SFC_best_pwr_lo_recip",
    power_hi = "sim/aircraft/overflow/SFC_best_pwr_hi_recip",
    economy_lo = "sim/aircraft/overflow/SFC_best_eco_lo_recip",
    economy_hi = "sim/aircraft/overflow/SFC_best_eco_hi_recip",
    min_pitch = "sim/aircraft/prop/acf_min_pitch",
    max_pitch = "sim/aircraft/prop/acf_max_pitch",
}
