//! The engine, fuel and weight-and-balance pages on the G1000 displays.
//!
//! `logic` samples the aircraft, follows the display's page and handles its
//! keys. `pages` draws.
pub mod logic;
pub mod pages;
pub mod sensors;

pub use logic::{
    Host, KEYS, KeyPhase, KeySpec, current_view, key_event, reset, reset_keys, sample_page, start,
    stop, suspend, toggle_wb,
};

use crate::sim::Ref;
use sr20g6_core::{
    eis::{
        Assist, Startup,
        data::{Stats, Totalizer},
        indication::Indicator,
        limits::Timers,
    },
    wb::{self, route::Forecast},
};

/// Each combined display owns its own ENGINE submenu. The normal strip
/// stays visible while choosing between ENGINE and SYSTEM.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Backup {
    /// Standard PFD softkeys.
    #[default]
    Normal,
    /// Engine strip and submenu.
    Engine,
    /// System strip and submenu.
    System,
}

/// State of the display pages.
#[derive(Clone, Debug)]
pub struct State {
    /// 1 while the four-cylinder engine pages replace the stock ones.
    pub selected: f64,
    /// 1 once the display overlays and keys are in place.
    pub registered: f64,
    /// Frames drawn of the full engine page.
    pub full_draws: f64,
    /// Frames drawn of the engine strip beside the map.
    pub compact_draws: f64,
    /// Frames the pilot's display was visited.
    pub pfd_draws: f64,
    /// Frames drawn of the strip on the pilot's display in reversion.
    pub backup_draws: f64,
    /// The lean-assist peak finder.
    pub assist: Assist,
    /// Where the power-up fuel prompt stands.
    pub startup: Startup,
    /// The same, as a published number.
    pub startup_stage: f64,
    /// Whether the cylinder columns are decluttered.
    pub declutter: bool,
    /// 1 while lean assist is on.
    pub assist_on: f64,
    /// Stage of the fuel entry page.
    pub fuel_stage: f64,
    /// 1 while declutter is on.
    pub declutter_on: f64,
    /// Clock for flashing warnings, s.
    pub flash_seconds: f64,
    /// The pilot's altimeter setting.
    pub main_baro: Ref,
    /// The standby altimeter setting.
    pub standby_baro: Ref,
    /// The pilot's setting last copied to the standby, or NaN to copy again.
    pub last_baro: f64,
    /// Which engine page the multifunction display shows.
    pub mode: Ref,
    /// Its page title.
    pub page: Ref,
    /// Its overlay window.
    pub overlay: Ref,
    /// Bus voltages.
    pub bus: Ref,
    /// The pilot display's overlay window.
    pub pilot_overlay: Ref,
    /// The battery switches.
    pub battery_switches: Ref,
    /// The avionics switch.
    pub avionics_master: Ref,
    /// Seconds since the flight began.
    pub flight_seconds: Ref,
    /// Pilot display computer failure.
    pub pilot_efis: Ref,
    /// Pilot display screen failure.
    pub pfd_fail: Ref,
    /// Multifunction display screen failure.
    pub mfd_fail: Ref,
    /// Reversionary mode.
    pub backup: Ref,
    /// ENGINE selections on the PFD and MFD respectively.
    pub submenu: [Backup; 2],
    /// Whether the aircraft hides the stock engine strip.
    pub killed: Ref,
    /// Multifunction display computer failure.
    pub efis: Ref,
    /// Engine and airframe unit failure.
    pub gea: Ref,
    /// Cylinder head temperature indication failure.
    pub cht_fail: Ref,
    /// Exhaust temperature indication failure.
    pub egt_fail: Ref,
    /// Fuel flow indication failure.
    pub ff_fail: Ref,
    /// Fuel quantity indication failure.
    pub qty_fail: Ref,
    /// Tachometer failure.
    pub rpm_fail: Ref,
    /// Manifold pressure indication failure.
    pub map_fail: Ref,
    /// Oil temperature indication failure.
    pub oil_t_fail: Ref,
    /// Oil pressure indication failure.
    pub oil_p_fail: Ref,
    /// First GPS receiver failure.
    pub gps1: Ref,
    /// Second GPS receiver failure.
    pub gps2: Ref,
    /// First integrated avionics unit failure.
    pub gia1: Ref,
    /// Second integrated avionics unit failure.
    pub gia2: Ref,
    /// Whether the navigator flies to or from its waypoint.
    pub gps_fromto: Ref,
    /// Outside air temperature probe failure.
    pub oat1: Ref,
    /// Second temperature probe failure.
    pub oat2: Ref,
    /// Air data computer failure.
    pub adc: Ref,
    /// Second air data computer failure.
    pub adc2: Ref,
    /// Indicated oil pressure.
    pub pressure: Ref,
    /// Alternator currents.
    pub alternators: Ref,
    /// Battery currents.
    pub batteries: Ref,
    /// Fuel on board when the totalizer was set, kg.
    pub init_kg: Ref,
    /// Fuel the totalizer has counted, kg.
    pub used_kg: Ref,
    /// The engine's share of that, kg.
    pub engine_kg: Ref,
    /// Payload station weights, kg.
    pub stations: Ref,
    /// Whether the navigator has a distance to its waypoint.
    pub gps_has_distance: Ref,
    /// That distance, NM.
    pub gps_distance: Ref,
    /// Waypoint sequencing mode.
    pub sequencing: Ref,
    /// What the keypad controls.
    pub gcu_mode: Ref,
    /// Oil pressure shown, psi.
    pub oil_psi: f64,
    /// Alternator 1, alternator 2 and battery 1 current shown, A.
    pub current_a: [f64; 3],
    /// Essential bus, main bus 1 and main bus 2 voltage shown.
    pub bus_v: [f64; 3],
    /// Fuel used, US gal.
    pub used_gal: f64,
    /// Corrects the simulator's cumulative counter for periods without engine data.
    pub meter: Totalizer,
    /// Tachometer indication lost.
    pub bad_rpm: bool,
    /// Manifold pressure indication lost.
    pub bad_map: bool,
    /// Oil temperature indication lost.
    pub bad_oil_t: bool,
    /// Oil pressure indication lost.
    pub bad_oil_p: bool,
    /// Fuel flow indication lost.
    pub bad_flow: bool,
    /// Engine and airframe unit lost.
    pub bad_gea: bool,
    /// Outside air temperature lost.
    pub bad_oat: bool,
    /// The simulator refused a totalizer write.
    pub fuel_write_error: bool,
    /// Cylinder head temperatures lost.
    pub bad_cht: bool,
    /// Exhaust temperatures lost.
    pub bad_egt: bool,
    /// Fuel quantity lost.
    pub bad_qty: bool,
    /// Air data from the selected side lost.
    pub bad_adc: bool,
    /// PFD source selection and sensor comparison.
    pub sensors: sensors::Sensors,
    /// Fuel remaining, range and endurance.
    pub stats: Stats,
    /// Delay timers of the engine page's alerts.
    pub delays: Timers,
    /// Sampled display estimate, independent of engine torque.
    pub power: Indicator,
    /// The loading kept for this flight.
    pub saved_plan: wb::Plan,
    /// The fuel and loading entry in progress.
    pub editor: wb::Editor,
    /// What the weight-and-balance sheet was computed from.
    pub calculation: wb::Inputs,
    /// The weight-and-balance sheet.
    pub sheet_result: wb::Result,
    /// Field under the cursor, or -1.
    pub wb_field: f64,
    /// 1 while the envelope is zoomed.
    pub wb_zoom: f64,
    /// Front seat load, lb.
    pub wb_pilot: f64,
    /// Zero-fuel weight, lb.
    pub wb_zfw: f64,
    /// Centre of gravity station, in.
    pub wb_station: f64,
    /// Current weight, lb.
    pub wb_current: f64,
    /// 1 while the landing figures are estimates.
    pub wb_estimated: f64,
    /// Planned taxi burn, lb.
    pub wb_taxi: f64,
    /// Reserve fuel, US gal.
    pub wb_reserve: f64,
    /// Time to the destination, h, or -1.
    pub wb_ete: f64,
    /// Fuel at landing, lb.
    pub wb_landing_fuel: f64,
    /// Fuel above the reserve at landing, lb.
    pub wb_excess: f64,
    /// Landing weight, lb.
    pub wb_landing: f64,
    /// Ramp weight, lb.
    pub wb_ramp: f64,
    /// Takeoff weight, lb.
    pub wb_takeoff: f64,
    /// Powered receiver paths (bit 0 GPS 1, bit 1 GPS 2), or -1 before sampling.
    pub gps_sources: f64,
    /// Receiver mask allowed for ground-based estimates. Zero during known
    /// native solution loss even with a surviving receiver. -1 before sampling.
    pub gps_solution: f64,
    /// Seconds left in the GPS integrity restored indication.
    pub gps_recovery: f64,
    /// A usable path has already been observed since initialization.
    pub gps_seen: bool,
    /// Range on the fuel remaining, NM, or -1.
    pub fuel_range_nm: f64,
    /// Economy, NM per US gal, or -1.
    pub fuel_economy: f64,
    /// Endurance on the fuel remaining, h, or -1.
    pub fuel_endurance_hr: f64,
    /// The time-to-destination estimate.
    pub forecast: Forecast,
    /// Whether the aircraft has left the ground this flight.
    pub in_air: bool,
    /// State owned by the page logic.
    pub keys: logic::Extra,
    /// State owned by the drawing code.
    pub pages: pages::Extra,
}

impl State {
    /// Power is calculated from engine and air data. The raw RPM and
    /// manifold readings remain usable after loss of both air data paths.
    pub fn power_available(&self) -> bool {
        !(self.bad_gea || self.bad_adc || self.bad_map || self.bad_rpm)
    }

    /// Keep an isolated OAT or flow failure local to that channel. Use
    /// the existing shaft indication outside the recorder calibration.
    /// Loss of RPM, MAP, the ADC or GEA still crosses out the gauge.
    pub fn power_value(&self, shaft: f64, bad_oat: bool) -> f64 {
        if bad_oat || self.bad_flow || !shaft.is_finite() {
            shaft
        } else {
            self.power.value().unwrap_or(shaft)
        }
    }

    /// Normal engine pages follow the PFD. In display backup, the MFD
    /// uses its own SENSOR row and can have a different ADC selected.
    pub fn missing_air(&self, backup_mfd: bool) -> (bool, bool) {
        let [pilot, multi] = self.sensors.selected;
        if backup_mfd && pilot.adc != multi.adc {
            (!self.sensors.air[multi.adc], !self.sensors.oat[multi.adc])
        } else {
            (self.bad_adc, self.bad_oat)
        }
    }

    /// Failed input flags before propagating loss of a common data path.
    /// This distinguishes a GEA outage from many failed probes.
    pub fn failed_inputs(&self) -> u32 {
        [
            self.bad_gea,
            self.bad_adc,
            self.bad_oat,
            self.bad_rpm,
            self.bad_map,
            self.bad_flow,
            self.bad_qty,
            self.bad_oil_t,
            self.bad_oil_p,
            self.bad_cht,
            self.bad_egt,
        ]
        .into_iter()
        .enumerate()
        .fold(0, |mask, (i, bad)| mask | (u32::from(bad) << i))
    }

    /// These three data paths are needed for the lean assist control
    /// and its peak tracker. The label and handler use the same rule.
    pub fn assist_available(&self) -> bool {
        !(self.bad_gea || self.bad_egt || self.bad_flow)
    }
}

impl Default for State {
    fn default() -> Self {
        Self {
            selected: 1.0,
            registered: 0.0,
            full_draws: 0.0,
            compact_draws: 0.0,
            pfd_draws: 0.0,
            backup_draws: 0.0,
            assist: Assist::default(),
            startup: Startup::default(),
            startup_stage: 0.0,
            declutter: false,
            assist_on: 0.0,
            fuel_stage: 0.0,
            declutter_on: 0.0,
            flash_seconds: 0.0,
            main_baro: Ref::new("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot"),
            standby_baro: Ref::new("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_stby"),
            last_baro: f64::NAN,
            mode: Ref::new("sim/cockpit/g1000/g1000_n2_eis"),
            page: Ref::new("sim/cockpit/g1000/g1000_n2_page"),
            overlay: Ref::new("sim/cockpit/g1000/g1000_n2_overlay"),
            bus: Ref::new("sim/cockpit2/electrical/bus_volts"),
            pilot_overlay: Ref::new("sim/cockpit/g1000/g1000_n1_overlay"),
            battery_switches: Ref::new("sim/cockpit2/electrical/battery_on"),
            avionics_master: Ref::new("sim/cockpit2/switches/avionics_power_on"),
            flight_seconds: Ref::new("sim/time/total_flight_time_sec"),
            pilot_efis: Ref::new("sim/operation/failures/rel_efis_1"),
            pfd_fail: Ref::new("sim/operation/failures/rel_g_pfd"),
            mfd_fail: Ref::new("sim/operation/failures/rel_g_mfd"),
            backup: Ref::new("sim/cockpit2/EFIS/G1000_reversionary_mode"),
            submenu: [Backup::Normal; 2],
            killed: Ref::new("sim/graphics/misc/kill_g1000_engine"),
            efis: Ref::new("sim/operation/failures/rel_efis_2"),
            gea: Ref::new("sim/operation/failures/rel_g_gea"),
            cht_fail: Ref::new("sim/operation/failures/rel_CHT_ind_0"),
            egt_fail: Ref::new("sim/operation/failures/rel_EGT_ind_0"),
            ff_fail: Ref::new("sim/operation/failures/rel_FF_ind0"),
            qty_fail: Ref::new("sim/operation/failures/rel_g_fuel"),
            rpm_fail: Ref::new("sim/operation/failures/rel_RPM_ind_0"),
            map_fail: Ref::new("sim/operation/failures/rel_MP_ind_0"),
            oil_t_fail: Ref::new("sim/operation/failures/rel_oilt_ind_0"),
            oil_p_fail: Ref::new("sim/operation/failures/rel_oilp_ind_0"),
            gps1: Ref::new("sim/operation/failures/rel_gps"),
            gps2: Ref::new("sim/operation/failures/rel_gps2"),
            gia1: Ref::new("sim/operation/failures/rel_g_gia1"),
            gia2: Ref::new("sim/operation/failures/rel_g_gia2"),
            gps_fromto: Ref::new("sim/cockpit/radios/gps_fromto"),
            oat1: Ref::new("sim/operation/failures/rel_g_oat"),
            oat2: Ref::new("sim/operation/failures/rel_tat_2"),
            adc: Ref::new("sim/operation/failures/rel_adc_comp"),
            adc2: Ref::new("sim/operation/failures/rel_adc_comp_2"),
            pressure: Ref::new("sim/cockpit2/engine/indicators/oil_pressure_psi"),
            alternators: Ref::new("sim/cockpit2/electrical/generator_amps"),
            batteries: Ref::new("sim/cockpit2/electrical/battery_amps"),
            init_kg: Ref::new("sim/cockpit2/fuel/fuel_totalizer_init_kg"),
            used_kg: Ref::new("sim/cockpit2/fuel/fuel_totalizer_sum_kg"),
            engine_kg: Ref::new("sim/cockpit2/fuel/fuel_totalizer_sum_engine_kg"),
            stations: Ref::new("sim/flightmodel/weight/m_stations"),
            gps_has_distance: Ref::new("sim/cockpit2/radios/indicators/gps_has_dme"),
            gps_distance: Ref::new("sim/cockpit2/radios/indicators/gps_dme_distance_nm"),
            sequencing: Ref::new("sim/cockpit/radios/gps_sequencing"),
            gcu_mode: Ref::new("sim/cockpit/g1000/gcu478_input_sel"),
            oil_psi: f64::NAN,
            current_a: [0.0; 3],
            bus_v: [0.0; 3],
            used_gal: f64::NAN,
            meter: Totalizer::default(),
            bad_rpm: false,
            bad_map: false,
            bad_oil_t: false,
            bad_oil_p: false,
            bad_flow: false,
            bad_gea: false,
            bad_oat: false,
            fuel_write_error: false,
            bad_cht: false,
            bad_egt: false,
            bad_qty: false,
            bad_adc: false,
            sensors: sensors::Sensors::default(),
            stats: Stats::default(),
            delays: Timers::default(),
            power: Indicator::default(),
            saved_plan: wb::Plan::default(),
            editor: wb::Editor::default(),
            calculation: wb::Inputs::default(),
            sheet_result: wb::Result::default(),
            wb_field: -1.0,
            wb_zoom: 0.0,
            wb_pilot: 0.0,
            wb_zfw: 0.0,
            wb_station: 0.0,
            wb_current: 0.0,
            wb_estimated: 0.0,
            wb_reserve: 0.0,
            wb_taxi: wb::TAXI_LB,
            wb_ete: -1.0,
            wb_landing_fuel: 0.0,
            wb_excess: 0.0,
            wb_landing: 0.0,
            wb_ramp: 0.0,
            wb_takeoff: 0.0,
            gps_sources: -1.0,
            gps_solution: -1.0,
            gps_recovery: 0.0,
            gps_seen: false,
            fuel_range_nm: -1.0,
            fuel_economy: -1.0,
            fuel_endurance_hr: -1.0,
            forecast: Forecast::default(),
            in_air: false,
            keys: logic::Extra::default(),
            pages: pages::Extra::default(),
        }
    }
}
