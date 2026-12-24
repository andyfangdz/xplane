//! The electrical network in the simulator.
//!
//! The network model in `sr20g6_core::elec` solves the aircraft's DC system.
//! This module reads the cockpit into it, publishes its state, and makes the
//! simulator's own buses and consumers follow it through their failure
//! datarefs. The simulator's bus voltages cannot be written.
use crate::{
    board::Board,
    commands::{Action, Commands},
    engine,
    flight::{LB_PER_KG, num},
    runtime::Runtime,
    sim::{Handle, Ref, Sim},
    standby,
};
use sr20g6_core::{
    eis::limits::{self, Band, Bus, Source, Timers},
    elec::{BREAKERS, Breaker, Fuse, Inputs, Model, NODE_KEY, Node, group_of},
    num::clamp,
};

mod audio;
mod convenience;

/// Number of training faults inside the network.
pub const FAULT_COUNT: usize = 6;

/// Training faults inside the network, by position in [`State::fault`].
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fault {
    /// ALT 1 regulator runs away high.
    Alt1Volts = 0,
    /// ALT 2 regulator runs away high.
    Alt2Volts = 1,
    /// The overvoltage trip does not work.
    NoTrip = 2,
    /// The essential diode conducts both ways.
    Diode = 3,
    /// GPS 1 receiver, leaving COM, NAV and the GIA bus powered.
    Gps1 = 4,
    /// GPS 2 receiver.
    Gps2 = 5,
}

/// Command and dataref keys of the training faults.
pub const FAULT_KEY: [&str; FAULT_COUNT] = [
    "fault_alt1_volts",
    "fault_alt2_volts",
    "fault_no_trip",
    "fault_diode",
    "fault_gps1",
    "fault_gps2",
];
/// Display labels of the training faults.
pub const FAULT_LABEL: [&str; FAULT_COUNT] = [
    "ALT 1 overvolt",
    "ALT 2 overvolt",
    "Trip inoperative",
    "ESS diode short",
    "GPS 1 failure",
    "GPS 2 failure",
];

/// Bits of [`State::source_mask`]: the sources delivering current at once.
/// The older backup code stays as a priority indicator for existing readers.
pub mod feed {
    /// Alternator 1.
    pub const ALT1: i32 = 1;
    /// Alternator 2.
    pub const ALT2: i32 = 2;
    /// External power.
    pub const GROUND: i32 = 4;
    /// Battery 1.
    pub const BAT1: i32 = 8;
    /// Battery 2.
    pub const BAT2: i32 = 16;
}

/// A failure dataref held at 6 while the model leaves its item without
/// power. An instructor's schedule (1 to 5), an existing failure and a
/// repair all belong to someone else: they are never replaced, cleared or
/// fought.
#[derive(Clone, Copy, Debug)]
pub struct Slave {
    /// The failure dataref's name.
    pub path: &'static str,
    /// Its handle once found.
    pub handle: Handle,
    /// The plugin set the failure and may clear it.
    pub owned: bool,
    /// The plugin wanted the failure but someone else's state stands.
    pub held: bool,
}

impl Slave {
    /// A failure dataref not yet looked up.
    pub const fn new(path: &'static str) -> Self {
        Self {
            path,
            handle: Handle::NULL,
            owned: false,
            held: false,
        }
    }

    /// Failed by someone other than the plugin.
    pub fn external(&self, sim: &dyn Sim) -> bool {
        !self.handle.is_null() && !self.owned && sim.get_i(self.handle) == 6
    }

    /// Ask for the item to be failed or working.
    pub fn drive(&mut self, sim: &dyn Sim, want: bool) {
        if self.handle.is_null() {
            return;
        }
        let state = sim.get_i(self.handle);
        if self.owned && state != 6 {
            self.owned = false;
            self.held = true;
        }
        if !want {
            if self.owned && sim.can_write(self.handle) {
                sim.set_i(self.handle, 0);
            }
            self.owned = false;
            self.held = false;
            return;
        }
        if self.owned || self.held {
            return;
        }
        if state == 0 && sim.can_write(self.handle) {
            sim.set_i(self.handle, 6);
            if sim.get_i(self.handle) == 6 {
                self.owned = true;
                return;
            }
        }
        self.held = true;
    }

    /// Hand the flag back for a pause, replay or another aircraft. A repair
    /// made just before the pause must survive the resume.
    pub fn drop(&mut self, sim: &dyn Sim, same_aircraft: bool) {
        if self.owned && same_aircraft {
            if sim.get_i(self.handle) != 6 || !sim.can_write(self.handle) {
                self.held = true;
            } else {
                sim.set_i(self.handle, 0);
                if sim.get_i(self.handle) != 0 {
                    self.held = true;
                }
            }
        }
        self.owned = false;
    }
}

/// A simulator consumer and the breakers that feed it. With two breakers the
/// unit runs from either, unless `all` says it needs every one of them.
#[derive(Clone, Copy, Debug)]
pub struct Consumer {
    /// The consumer's failure dataref.
    pub fault: Slave,
    /// The breaker feeding it.
    pub a: Breaker,
    /// The second feed, if it has one.
    pub b: Option<Breaker>,
    /// Further breakers the unit needs as well as `a` and `b`: a system made
    /// of parts on separate circuits, such as the air conditioning.
    pub also: &'static [Breaker],
}

const fn consumer(path: &'static str, a: Breaker, b: Option<Breaker>) -> Consumer {
    Consumer {
        fault: Slave::new(path),
        a,
        b,
        also: &[],
    }
}

/// A consumer that needs `a` and every breaker in `also`.
const fn system(path: &'static str, a: Breaker, also: &'static [Breaker]) -> Consumer {
    Consumer {
        fault: Slave::new(path),
        a,
        b: None,
        also,
    }
}

impl Consumer {
    /// Every breaker involved, `a` first.
    pub fn breakers(&self) -> impl Iterator<Item = Breaker> + '_ {
        std::iter::once(self.a)
            .chain(self.b)
            .chain(self.also.iter().copied())
    }

    /// Whether the unit has the power it needs.
    pub fn powered(&self, fed: &[bool; Breaker::COUNT]) -> bool {
        (fed[self.a.index()] || self.b.is_some_and(|b| fed[b.index()]))
            && self.also.iter().all(|cb| fed[cb.index()])
    }
}

/// The air conditioning: condenser and compressor (A/C BUS 1 and 2), the
/// blower it blows through (CABIN FAN) and the environmental control panel
/// that commands it (CABIN AIR CONTROL). POH 7-59 and 7-60.
const AIR_CONDITIONING: &[Breaker] = &[Breaker::AcCompr, Breaker::CabinFan, Breaker::CabinAir];

/// Number of simulator consumers that follow their breakers.
pub const CONSUMER_COUNT: usize = 28;

/// A component failure that is not a breaker. These keep their old commands.
#[derive(Clone, Copy, Debug)]
pub struct Part {
    /// Display label.
    pub label: &'static str,
    /// Command and dataref key after `cb_`.
    pub key: &'static str,
    /// The component's failure dataref.
    pub fault: Slave,
    /// 1 while the component is failed for practice.
    pub open: f64,
    /// 1 where the simulator refused to follow.
    pub blocked: f64,
}

const fn part(label: &'static str, key: &'static str, path: &'static str) -> Part {
    Part {
        label,
        key,
        fault: Slave::new(path),
        open: 0.0,
        blocked: 0.0,
    }
}

/// Number of components that are not breakers.
pub const PART_COUNT: usize = 2;

/// Equipment with no simulator failure behind it, published as
/// `<key>_powered` so cards, the alert logic and the windows can show it.
/// See electrics.md for what each one is and why X-Plane cannot show it.
pub const EQUIPMENT: [(&str, Breaker); 11] = [
    ("conv_lights", Breaker::ConvLights),
    ("cabin_fan", Breaker::CabinFan),
    ("mfd_fan", Breaker::Fan1),
    ("pfd_fan", Breaker::Fan2),
    ("evs", Breaker::Evs),
    ("usb", Breaker::Usb),
    ("ice_light", Breaker::Ice),
    ("keypads", Breaker::Keypads),
    ("audio", Breaker::Audio),
    ("datalink", Breaker::Datalink),
    ("traffic", Breaker::Traffic),
];

/// Breakers whose consequence stays inside the plugin, with the reason the
/// simulator cannot show it. Every other breaker drives a simulator item.
pub const INERT: [(Breaker, &str); 5] = [
    (
        Breaker::Evs,
        "no EVS camera is fitted to this aircraft or modelled by the simulator",
    ),
    (
        Breaker::Usb,
        "the outlet's 36 W accessory load drops out; nothing in the simulator uses it",
    ),
    (
        Breaker::Ice,
        "the converted cockpit has no ice inspection light switch",
    ),
    (
        Breaker::Datalink,
        "the simulator's datalink weather has no failure flag",
    ),
    (
        Breaker::Traffic,
        "the simulator's traffic display has no failure flag",
    ),
];

/// Electrical state the rest of the plugin reads.
#[derive(Clone, Debug)]
pub struct State {
    convenience: convenience::Controller,
    audio: audio::Panel,
    /// Whether every dataref the network needs was found.
    pub bound: bool,
    /// 1 once the network has a solution for this flight.
    pub ready: f64,
    /// Main bus 1, main bus 2 and essential bus voltage.
    pub volts: [f64; 3],
    /// Load on the same three buses, A.
    pub loads: [f64; 3],
    /// Alternator 1, alternator 2 and battery 1 current, A.
    pub amps: [f64; 3],
    /// Energy left in each battery, Wh.
    pub reserve_wh: [f64; 2],
    /// Minutes left in each battery, or -1 while it is not discharging.
    pub reserve_min: [f64; 2],
    /// Which source carries the essential bus: the priority code.
    pub backup: f64,
    /// Fuel imbalance alert level.
    pub imbalance: f64,
    /// Low total fuel alert level.
    pub low_total: f64,
    /// Bus voltage alert levels.
    pub alert: [f64; 3],
    /// Alternator alert levels.
    pub alternator: [f64; 2],
    /// Left and right tank alert levels.
    pub fuel_side: [f64; 2],
    /// Battery alert level.
    pub battery_alert: f64,
    /// Fuel imbalance, US gal.
    pub imbalance_gal: f64,
    /// Whether each battery is connected.
    pub available: [f64; 2],
    /// Power each battery delivers, W.
    pub discharge_w: [f64; 2],
    /// Bit set of the sources feeding the aircraft.
    pub source_mask: f64,
    /// Voltage at every node of the network.
    pub node_volts: [f64; Node::COUNT],
    /// Current through every node of the network, A.
    pub node_amps: [f64; Node::COUNT],
    /// Battery currents, A.
    pub battery_amps: [f64; 2],
    /// Battery terminal voltages.
    pub battery_volts: [f64; 2],
    /// Battery state of charge, percent.
    pub charge_pct: [f64; 2],
    /// Whether each alternator is on line.
    pub alternator_online: [f64; 2],
    /// Battery 1, battery 2 and starter relay state.
    pub relay: [f64; 3],
    /// 1 while external power is connected.
    pub ground_power: f64,
    /// External power current, A.
    pub external_amps: f64,
    /// Starter current, A.
    pub starter_amps: f64,
    /// Number of open breakers.
    pub open_count: f64,
    /// Number of blown fuses.
    pub fuses_open: f64,
    /// Load on the convenience outlet, A.
    pub accessory: f64,
    /// Rejected stretches outside pause, this flight.
    pub interruptions: f64,
    /// Whether each air-data and attitude unit is fed.
    pub adahrs_fed: [f64; 2],
    /// Minutes left in the standby instrument's own battery. Kept for
    /// existing readers; the standby module owns the battery.
    pub standby_min: f64,
    /// 1 where each [`EQUIPMENT`] item has power.
    pub equipment: [f64; EQUIPMENT.len()],
    /// PFD and MFD cooling fan failed: the display is powered and its fan
    /// is not (POH 3A-15, AVIONICS FAN 2 cools the PFD, FAN 1 the MFD).
    pub fan_fail: [f64; 2],
    /// Breaker state: 1 pulled, 2 tripped.
    pub open: [f64; Breaker::COUNT],
    /// 1 where the simulator refused to follow a breaker.
    pub blocked: [f64; Breaker::COUNT],
    /// 1 where the circuit behind a breaker is shorted for practice.
    pub shorted: [f64; Breaker::COUNT],
    /// Training faults inside the network.
    pub fault: [f64; FAULT_COUNT],
    /// The battery switches.
    pub switches: Ref,

    /// The network itself.
    pub model: Model,
    /// Whether the network has been settled for this flight.
    pub warm: bool,
    /// Simulator consumers and the breakers that feed them.
    pub consumers: [Consumer; CONSUMER_COUNT],
    /// Main bus 1, main bus 2 and essential bus failures.
    pub bus_fault: [Slave; 3],
    /// Alternator failures.
    pub alt_fault: [Slave; 2],
    /// Battery failures.
    pub bat_fault: [Slave; 2],
    /// Starter failure.
    pub start_fault: Slave,
    /// The legacy navigator exposes one usable GPS solution. Drop it only
    /// while neither receiver path can supply a fix.
    pub gps_loss: Slave,
    /// Landing light failure.
    pub lamp_fault: Slave,
    /// Component failures that are not breakers.
    pub parts: [Part; PART_COUNT],
    /// The cabin fan speed, looked up on first use.
    pub fan_ref: Handle,
    /// Trim positions last frame.
    pub last_trim: [f64; 2],
    /// Seconds each distribution bus has been dead while the simulator's has
    /// a supply.
    pub dead_s: [f64; 3],
    /// Seconds each alternator has been switched on and turning without
    /// output.
    pub idle_s: [f64; 2],
    /// Display alert delays.
    pub timers: Timers,

    /// Bus voltages in the simulator.
    pub buses: Ref,
    /// Alternator switches.
    pub generators: Ref,
    /// Battery charge in the simulator, Wh.
    pub charge: Ref,
    /// Battery capacity in the simulator, Wh.
    pub capacity: Ref,
    /// Avionics switch.
    pub avionics: Ref,
    /// Navigation lights switch.
    pub nav_lights: Ref,
    /// Strobe switch.
    pub strobes: Ref,
    /// Landing light switch.
    pub landing: Ref,
    /// Pitot heat switch.
    pub pitot: Ref,
    /// Optional read-only transmitter activity on newer simulator builds.
    pub com_tx: [Ref; 2],
    /// Optional sensors for the Spectra recognition light controller.
    pub(crate) height_agl: Ref,
    photocell: Ref,
    /// Boost pump switch.
    pub boost: Ref,
    /// Flap handle.
    pub handle_ratio: Ref,
    /// Pitch trim position.
    pub pitch_trim: Ref,
    /// Roll trim position.
    pub roll_trim: Ref,
    /// Autopilot servos engaged.
    pub servos: Ref,
    /// Instrument lighting.
    pub dimmer: Ref,
    /// Air conditioning switch.
    pub cooling: Ref,
    /// Fuel at totalizer start, kg.
    pub initial: Ref,
    /// Fuel used by the totalizer, kg.
    pub used: Ref,
    /// Engine interface unit failure.
    pub gea_fault: Ref,
    /// Fuel quantity indication failure.
    pub quantity_fault: Ref,
    /// Pitot heat failure.
    pub heat_fault: Ref,
    /// GIA 1 failure.
    pub gia_a: Ref,
    /// GIA 2 failure.
    pub gia_b: Ref,
}

impl Default for State {
    fn default() -> Self {
        use Breaker::*;
        Self {
            convenience: convenience::Controller::default(),
            bound: false,
            ready: 0.0,
            volts: [0.0; 3],
            loads: [0.0; 3],
            amps: [0.0; 3],
            reserve_wh: [0.0; 2],
            reserve_min: [0.0; 2],
            backup: 0.0,
            imbalance: 0.0,
            low_total: 0.0,
            alert: [0.0; 3],
            alternator: [0.0; 2],
            fuel_side: [0.0; 2],
            battery_alert: 0.0,
            imbalance_gal: 0.0,
            available: [0.0; 2],
            discharge_w: [0.0; 2],
            source_mask: 0.0,
            node_volts: [0.0; Node::COUNT],
            node_amps: [0.0; Node::COUNT],
            battery_amps: [0.0; 2],
            battery_volts: [0.0; 2],
            charge_pct: [0.0; 2],
            alternator_online: [0.0; 2],
            relay: [0.0; 3],
            ground_power: 0.0,
            external_amps: 0.0,
            starter_amps: 0.0,
            open_count: 0.0,
            fuses_open: 0.0,
            accessory: 0.0,
            interruptions: 0.0,
            adahrs_fed: [0.0; 2],
            standby_min: 60.0,
            equipment: [0.0; EQUIPMENT.len()],
            fan_fail: [0.0; 2],
            open: [0.0; Breaker::COUNT],
            blocked: [0.0; Breaker::COUNT],
            shorted: [0.0; Breaker::COUNT],
            fault: [0.0; FAULT_COUNT],
            switches: Ref::new("sim/cockpit2/electrical/battery_on"),

            model: Model::default(),
            warm: false,
            consumers: [
                consumer("sim/operation/failures/rel_lites_nav", Nav, None),
                consumer("sim/operation/failures/rel_lites_strobe", Strobe, None),
                consumer("sim/operation/failures/rel_ice_pitot_heat1", Pitot, None),
                consumer("sim/operation/failures/rel_flap_act", Flaps, None),
                consumer("sim/operation/failures/rel_ele_fuepmp0", Pump, None),
                consumer("sim/operation/failures/rel_g_fuel", FuelQty, None),
                consumer("sim/operation/failures/rel_g_gea", Gea, None),
                consumer("sim/operation/failures/rel_stall_warn", Stall, None),
                consumer("sim/operation/failures/rel_trim_ail", RollTrim, None),
                consumer("sim/operation/failures/rel_trim_elv", PitchTrim, None),
                consumer("sim/operation/failures/rel_auto_servos", ApServos, None),
                consumer("sim/operation/failures/rel_g_gia1", Gia1, None),
                consumer("sim/operation/failures/rel_g_gia2", Gia2, None),
                consumer("sim/operation/failures/rel_com1", Com1, None),
                consumer("sim/operation/failures/rel_com2", Com2, None),
                consumer("sim/operation/failures/rel_xpndr", Xpndr, None),
                consumer("sim/operation/failures/rel_dme", Dme, None),
                // Each GSU 75 contains an ADC and an AHRS. The optional
                // second unit is fitted in this trial (POH 7, Avionics).
                consumer("sim/operation/failures/rel_g_arthorz", Adahrs1, None),
                consumer("sim/operation/failures/rel_adc_comp", Adahrs1, None),
                consumer("sim/operation/failures/rel_g_arthorz_2", Adahrs2, None),
                consumer("sim/operation/failures/rel_adc_comp_2", Adahrs2, None),
                consumer("sim/operation/failures/rel_g_pfd", PfdA, Some(PfdB)),
                consumer("sim/operation/failures/rel_g_mfd", MfdA, Some(MfdB)),
                // POH 7-56 and 7-57: instrument and panel flood lighting.
                // Without it the displays fall back to their photocells
                // (POH 3A-16), which the simulator's flags leave alone.
                consumer("sim/operation/failures/rel_lites_ins", CabinLights, None),
                consumer("sim/operation/failures/rel_clights", CabinLights, None),
                system("sim/operation/failures/rel_HVAC", AcCond, AIR_CONDITIONING),
                // POH 7-73: the FMS keyboard and the autopilot mode
                // controller. Without the controller the autopilot cannot be
                // engaged or moded.
                consumer("sim/operation/failures/rel_otto", Keypads, None),
                // POH 7-76 and 3A-23: the audio panel holds the marker beacon receiver.
                // Its fail-safe path keeps COM 1 on the pilot's headset.
                consumer("sim/operation/failures/rel_marker", Audio, None),
            ],
            bus_fault: [
                Slave::new("sim/operation/failures/rel_esys"),
                Slave::new("sim/operation/failures/rel_esys2"),
                Slave::new("sim/operation/failures/rel_esys3"),
            ],
            alt_fault: [
                Slave::new("sim/operation/failures/rel_genera0"),
                Slave::new("sim/operation/failures/rel_genera1"),
            ],
            bat_fault: [
                Slave::new("sim/operation/failures/rel_batter0"),
                Slave::new("sim/operation/failures/rel_batter1"),
            ],
            start_fault: Slave::new("sim/operation/failures/rel_startr0"),
            gps_loss: Slave::new("sim/operation/failures/rel_gps"),
            lamp_fault: Slave::new("sim/operation/failures/rel_lites_land"),
            parts: [
                part(
                    "MECH FUEL PUMP",
                    "mech_pump",
                    "sim/operation/failures/rel_fuepmp0",
                ),
                part(
                    "FUEL FLOW SENSOR",
                    "flow",
                    "sim/operation/failures/rel_FF_ind0",
                ),
            ],
            fan_ref: Handle::NULL,
            last_trim: [f64::NAN; 2],
            dead_s: [0.0; 3],
            idle_s: [0.0; 2],
            timers: Timers::default(),

            buses: Ref::new("sim/cockpit2/electrical/bus_volts"),
            generators: Ref::new("sim/cockpit2/electrical/generator_on"),
            charge: Ref::new("sim/cockpit/electrical/battery_charge_watt_hr"),
            capacity: Ref::new("sim/aircraft/electrical/battery_watt_hr_max"),
            avionics: Ref::new("sim/cockpit2/switches/avionics_power_on"),
            nav_lights: Ref::new("sim/cockpit2/switches/navigation_lights_on"),
            strobes: Ref::new("sim/cockpit2/switches/strobe_lights_on"),
            landing: Ref::new("sim/cockpit2/switches/landing_lights_on"),
            pitot: Ref::new("sim/cockpit2/ice/ice_pitot_heat_on_pilot"),
            com_tx: [Ref::new("sim/atc/com1_tx"), Ref::new("sim/atc/com2_tx")],
            height_agl: Ref::new("sim/flightmodel/position/y_agl"),
            photocell: Ref::new("sim/graphics/misc/photo_auto_atten"),
            audio: audio::Panel::default(),
            boost: Ref::new("sim/cockpit2/engine/actuators/fuel_pump_on"),
            handle_ratio: Ref::new("sim/cockpit2/controls/flap_ratio"),
            pitch_trim: Ref::new("sim/cockpit2/controls/elevator_trim"),
            roll_trim: Ref::new("sim/cockpit2/controls/aileron_trim"),
            servos: Ref::new("sim/cockpit2/autopilot/servos_on"),
            dimmer: Ref::new("sim/cockpit2/switches/instrument_brightness_ratio"),
            cooling: Ref::new("sim/cockpit2/pressurization/actuators/air_cond_on"),
            initial: Ref::new("sim/cockpit2/fuel/fuel_totalizer_init_kg"),
            used: Ref::new("sim/cockpit2/fuel/fuel_totalizer_sum_kg"),
            gea_fault: Ref::new("sim/operation/failures/rel_g_gea"),
            quantity_fault: Ref::new("sim/operation/failures/rel_g_fuel"),
            heat_fault: Ref::new("sim/operation/failures/rel_ice_pitot_heat1"),
            gia_a: Ref::new("sim/operation/failures/rel_g_gia1"),
            gia_b: Ref::new("sim/operation/failures/rel_g_gia2"),
        }
    }
}

impl State {
    /// Combine receiver training faults with external failures. Feeding
    /// back our own aggregate failure here could latch GPS 1 out when the
    /// pilot recovers only that receiver.
    pub fn gps_faults(&self, raw: [i32; 2]) -> [bool; 2] {
        [
            self.fault[Fault::Gps1 as usize] != 0.0 || (raw[0] == 6 && !self.gps_loss.owned),
            self.fault[Fault::Gps2 as usize] != 0.0 || raw[1] == 6,
        ]
    }

    /// Visit every failure dataref the network drives, in a fixed order.
    pub fn each_slave(&mut self, mut each: impl FnMut(&mut Slave)) {
        for c in &mut self.consumers {
            each(&mut c.fault);
        }
        for s in &mut self.bus_fault {
            each(s);
        }
        for s in &mut self.alt_fault {
            each(s);
        }
        for s in &mut self.bat_fault {
            each(s);
        }
        each(&mut self.start_fault);
        each(&mut self.gps_loss);
        each(&mut self.lamp_fault);
        for p in &mut self.parts {
            each(&mut p.fault);
        }
    }

    /// The datarefs the network reads, in lookup order.
    fn refs_mut(&mut self) -> [&mut Ref; 24] {
        [
            &mut self.buses,
            &mut self.switches,
            &mut self.generators,
            &mut self.charge,
            &mut self.capacity,
            &mut self.avionics,
            &mut self.nav_lights,
            &mut self.strobes,
            &mut self.landing,
            &mut self.pitot,
            &mut self.boost,
            &mut self.handle_ratio,
            &mut self.pitch_trim,
            &mut self.roll_trim,
            &mut self.servos,
            &mut self.dimmer,
            &mut self.cooling,
            &mut self.initial,
            &mut self.used,
            &mut self.gea_fault,
            &mut self.quantity_fault,
            &mut self.heat_fault,
            &mut self.gia_a,
            &mut self.gia_b,
        ]
    }
}

/// Text naming the sources delivering current now.
pub fn source_label(rt: &Runtime) -> &'static str {
    use feed::*;
    let e = &rt.electrics;
    let mask = e.source_mask as i32;
    let batt = (mask & (BAT1 | BAT2)) != 0;
    if mask & GROUND != 0 {
        if mask & (ALT1 | ALT2) != 0 {
            return if batt { "GPU + ALT + BAT" } else { "GPU + ALT" };
        }
        return if batt { "GPU + BAT" } else { "GPU" };
    }
    if (mask & (ALT1 | ALT2)) == (ALT1 | ALT2) {
        return if batt { "ALTS + BAT" } else { "ALT 1 + 2" };
    }
    if mask & ALT1 != 0 {
        return if batt { "ALT 1 + BAT" } else { "ALT 1" };
    }
    if mask & ALT2 != 0 {
        return if batt { "ALT 2 + BAT" } else { "ALT 2" };
    }
    if mask == (BAT1 | BAT2) {
        return "BAT 1 + 2";
    }
    if mask & BAT1 != 0 {
        return "BAT 1";
    }
    if mask & BAT2 != 0 {
        return "BAT 2";
    }
    if e.volts[0] > 0.0 || e.volts[1] > 0.0 || e.volts[2] > 0.0 {
        "NO DRAW"
    } else {
        "UNPOWERED"
    }
}

/// Whether the network has a solution and the breaker's circuit is powered.
pub fn fed(rt: &Runtime, breaker: Breaker) -> bool {
    rt.electrics.ready != 0.0 && rt.electrics.model.fed[breaker.index()]
}

/// Availability of the pressure-switch signal (POH 7-66). A live
/// breaker does not prove the detector is working. An external failure
/// survives a breaker cycle, and armed faults have no effect yet.
pub fn stall_detector(rt: &Runtime) -> bool {
    fed(rt, Breaker::Stall)
        && !rt
            .electrics
            .consumers
            .iter()
            .any(|c| c.a == Breaker::Stall && c.fault.external(&*rt.sim))
}

/// Whether the pitot heater is powered and not failed.
pub fn pitot_heat(rt: &Runtime) -> bool {
    fed(rt, Breaker::Pitot) && rt.electrics.heat_fault.integer(&*rt.sim) != 6
}

/// Fan detent and compressor request before checking circuit power.
/// The study panel also calls this on a press between flight loops.
pub(crate) fn cabin_request(e: &mut State, sim: &dyn Sim, running: bool) -> (f64, bool) {
    if e.fan_ref.is_null() {
        e.fan_ref = sim.find("laminar/sr22/climate_fan_speed");
    }
    let fan = if e.fan_ref.is_null() {
        0.0
    } else {
        match sim.get_f(e.fan_ref) {
            v @ (1.0 | 2.0 | 3.0) => f64::from(v),
            _ => 0.0,
        }
    };
    // With our own breaker failure the network resolves the four circuits
    // separately. An external rel_HVAC failure inhibits the cooling cycle.
    let cooling = fan != 0.0
        && running
        && e.cooling.bound()
        && e.cooling.integer(sim) == 1
        && !e
            .consumers
            .iter()
            .any(|item| item.a == Breaker::AcCond && item.fault.external(sim));
    (fan, cooling)
}

/// Text describing alternator `i` (0 or 1).
pub fn alternator_state(rt: &Runtime, i: usize) -> &'static str {
    let sim = &*rt.sim;
    let e = &rt.electrics;
    let a = &e.model.alternator[i];
    let field = if i != 0 {
        Breaker::Alt2Field
    } else {
        Breaker::Alt1Field
    };
    let mut on = [0_i32];
    sim.get_vi(e.generators.handle, i as i32, &mut on);
    let fuse = if i != 0 { Fuse::Alt2 } else { Fuse::Alt1 };
    if a.online {
        if a.mode == 2 { "AT LIMIT" } else { "ONLINE" }
    } else if e.alt_fault[i].external(sim) {
        "FAILED"
    } else if e.model.blown[fuse.index()] {
        "FUSE OPEN"
    } else if e.model.tripped[field.index()] {
        "TRIPPED"
    } else if e.model.pulled[field.index()] {
        "BREAKER OUT"
    } else if on[0] == 0 {
        "OFF"
    } else if a.limit <= 0.0 {
        "LOW RPM"
    } else {
        "NO FIELD"
    }
}

fn show_breakers(rt: &mut Runtime) {
    let e = &mut rt.electrics;
    e.open_count = 0.0;
    for i in 0..Breaker::COUNT {
        e.open[i] = if e.model.tripped[i] {
            2.0
        } else if e.model.pulled[i] {
            1.0
        } else {
            0.0
        };
        e.shorted[i] = num(e.model.shorted[i]);
        if e.open[i] != 0.0 {
            e.open_count += 1.0;
        }
    }
    e.fuses_open = 0.0;
    for &gone in &e.model.blown {
        if gone {
            e.fuses_open += 1.0;
        }
    }
}

fn forget(rt: &mut Runtime) {
    let e = &mut rt.electrics;
    e.model = Model::default();
    e.warm = false;
    e.fault = [0.0; FAULT_COUNT];
    for p in &mut e.parts {
        p.open = 0.0;
        p.blocked = 0.0;
    }
    e.blocked = [0.0; Breaker::COUNT];
    e.ground_power = 0.0;
    e.interruptions = 0.0;
    e.standby_min = 60.0;
    e.dead_s = [0.0; 3];
    for i in 0..2 {
        e.idle_s[i] = 0.0;
        e.last_trim[i] = f64::NAN;
    }
    show_breakers(rt);
}

/// Forget this flight: a new aircraft, airport or a disabled plugin.
pub fn clear(rt: &mut Runtime) {
    let same = rt.electrics.bound && engine::matches(rt);
    let sim = rt.sim.clone();
    rt.electrics.audio.clear(&*sim, same);
    rt.electrics.each_slave(|s| {
        s.drop(&*sim, same);
        s.held = false;
    });
    forget(rt);
    standby::clear(rt, same);
    let e = &mut rt.electrics;
    e.convenience = convenience::Controller::default();
    e.fan_ref = Handle::NULL;
    e.ready = 0.0;
    e.source_mask = 0.0;
    e.imbalance = 0.0;
    e.low_total = 0.0;
    e.battery_alert = 0.0;
    e.external_amps = 0.0;
    e.starter_amps = 0.0;
    e.backup = 3.0;
    e.imbalance_gal = -1.0;
    e.node_volts = [0.0; Node::COUNT];
    e.node_amps = [0.0; Node::COUNT];
    for i in 0..3 {
        e.volts[i] = 0.0;
        e.loads[i] = 0.0;
        e.amps[i] = 0.0;
        e.alert[i] = 0.0;
        e.relay[i] = 0.0;
        if i < 2 {
            e.reserve_wh[i] = 0.0;
            e.fuel_side[i] = 0.0;
            e.alternator[i] = 0.0;
            e.available[i] = 0.0;
            e.discharge_w[i] = 0.0;
            e.battery_amps[i] = 0.0;
            e.battery_volts[i] = 0.0;
            e.charge_pct[i] = 0.0;
            e.alternator_online[i] = 0.0;
            e.adahrs_fed[i] = 0.0;
            e.reserve_min[i] = -1.0;
        }
    }
    e.timers.reset();
}

/// Hand the simulator's buses and consumers back for a pause or replay.
///
/// Also for a frame the plugin rejects (a long hitch, an implausible
/// reading): the failure flags go back and readings, clocks and requests
/// freeze, while the network keeps its breakers, charge and faults. They
/// last until the flight or the aircraft changes, replay starts or the
/// plugin is disabled. One rejected frame used to push a pulled breaker
/// back in and refill the batteries.
pub fn release(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    if rt.electrics.bound
        && rt.flight.matched != 0.0
        && rt.flight.enabled != 0.0
        && rt.refs.replay.integer(sim) == 0
        && engine::matches(rt)
    {
        rt.electrics.each_slave(|s| s.drop(sim, true));
        rt.electrics.audio.follow(sim, false);
        standby::release(rt, true);
        if rt.electrics.ready != 0.0 && rt.refs.paused.integer(sim) == 0 {
            rt.electrics.interruptions += 1.0;
        }
        rt.electrics.ready = 0.0;
    } else {
        clear(rt);
    }
}

/// Whether the pilot may operate breakers and faults now.
pub fn usable(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    rt.electrics.ready != 0.0
        && rt.flight.enabled != 0.0
        && rt.flight.active != 0.0
        && rt.flight.matched != 0.0
        && rt.refs.paused.integer(sim) == 0
        && rt.refs.replay.integer(sim) == 0
        && engine::matches(rt)
}

/// Push every breaker in, replace fuses and clear the training faults.
/// Battery charge stays as it is.
pub fn reset(rt: &mut Runtime) {
    let same = rt.electrics.bound && engine::matches(rt);
    let sim = rt.sim.clone();
    rt.electrics.each_slave(|s| {
        s.drop(&*sim, same);
        s.held = false;
    });
    let e = &mut rt.electrics;
    e.model.repair();
    e.fault = [0.0; FAULT_COUNT];
    rt.standby.model.failed = false;
    let e = &mut rt.electrics;
    for p in &mut e.parts {
        p.open = 0.0;
        p.blocked = 0.0;
    }
    e.blocked = [0.0; Breaker::COUNT];
    show_breakers(rt);
}

/// Pull or reset a breaker. An index outside the panel does nothing.
pub fn toggle(rt: &mut Runtime, breaker: i32) {
    if breaker < 0 || breaker >= Breaker::COUNT as i32 || !usable(rt) {
        return;
    }
    let i = breaker as usize;
    let model = &mut rt.electrics.model;
    if model.tripped[i] {
        model.tripped[i] = false;
    } else {
        model.pulled[i] = !model.pulled[i];
    }
    model.heat[i] = 0.0;
    show_breakers(rt);
}

/// Short or clear the circuit behind a breaker. The feeders have no
/// practice short.
pub fn toggle_short(rt: &mut Runtime, breaker: i32) {
    if breaker < 0
        || breaker >= Breaker::COUNT as i32
        || !usable(rt)
        || breaker == Breaker::EssPower as i32
        || breaker == Breaker::Bat2 as i32
        || breaker == Breaker::Avionics as i32
    {
        return;
    }
    let i = breaker as usize;
    rt.electrics.model.shorted[i] = !rt.electrics.model.shorted[i];
    show_breakers(rt);
}

/// Fail or restore a component that is not a breaker.
pub fn toggle_part(rt: &mut Runtime, part: i32) {
    if !usable(rt) {
        return;
    }
    let sim = rt.sim.clone();
    let Some(p) = usize::try_from(part)
        .ok()
        .and_then(|i| rt.electrics.parts.get_mut(i))
    else {
        return;
    };
    p.open = if p.open != 0.0 { 0.0 } else { 1.0 };
    p.fault.drive(&*sim, p.open != 0.0);
    p.blocked = num(p.fault.held);
}

/// Connect or remove external power. A cart only reaches a parked aircraft.
pub fn toggle_ground(rt: &mut Runtime) {
    if !usable(rt) {
        return;
    }
    let sim = &*rt.sim;
    rt.electrics.ground_power = if rt.electrics.ground_power == 0.0
        && rt.refs.on_ground.integer(sim) != 0
        && rt.refs.groundspeed.scalar(sim).abs() < 0.5
    {
        1.0
    } else {
        0.0
    };
}

fn severity(band: Band) -> f64 {
    match band {
        Band::Red => 3.0,
        Band::Yellow => 2.0,
        Band::White => 1.0,
        _ => 0.0,
    }
}

/// Fuel alerts from the two tank quantities and the totalizer's remaining
/// fuel, US gal (POH 3-24/25, 3A-10/11 and 7-43). Each imbalance level
/// latches strictly through its threshold until the measured imbalance is
/// below it. Sides are never inferred from the totalizer.
pub fn fuel_alerts(rt: &mut Runtime, left: f64, right: f64, remaining: f64) {
    let e = &mut rt.electrics;
    e.low_total = severity(limits::fuel_total(remaining, left, right));
    e.fuel_side[0] = severity(limits::tank_alert(left, right));
    e.fuel_side[1] = severity(limits::tank_alert(right, left));
    if !(left >= 0.0 && right >= 0.0 && (left + right).is_finite()) {
        e.imbalance = 0.0;
        e.imbalance_gal = -1.0;
        return;
    }
    let d = (left - right).abs();
    e.imbalance_gal = d;
    // The inputs come from two independent float kg channels. The round-trip
    // error at a published threshold counts as equality.
    let imbalance = e.imbalance;
    let reached = |gallons: f64, level: f64| {
        const TOLERANCE: f64 = 0.000004;
        d > gallons + TOLERANCE || (imbalance >= level && d >= gallons - TOLERANCE)
    };
    e.imbalance = if reached(9.5, 3.0) {
        3.0
    } else if reached(7.5, 2.0) {
        2.0
    } else if reached(5.5, 1.0) {
        1.0
    } else {
        0.0
    };
}

/// Read the cockpit into the network's inputs for one step.
#[allow(clippy::field_reassign_with_default, clippy::needless_range_loop)]
fn cockpit(rt: &mut Runtime, battery: &[i32; 2], generator: &[i32; 2], dt: f64) -> Inputs {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let mut inputs = Inputs::default();
    inputs.bat1 = battery[0] != 0;
    inputs.bat2 = battery[1] != 0;
    inputs.alt1 = generator[0] != 0;
    inputs.alt2 = generator[1] != 0;
    inputs.avionics = rt.electrics.avionics.integer(sim) != 0;
    if rt.electrics.ground_power != 0.0
        && (rt.refs.on_ground.integer(sim) == 0 || rt.refs.groundspeed.scalar(sim).abs() > 1.0)
    {
        rt.electrics.ground_power = 0.0;
    }
    inputs.external = rt.electrics.ground_power != 0.0;
    (inputs.convenience, inputs.halo) = convenience::demand(rt, inputs.bat1, dt);
    let mut key = [0_i32];
    let mut pump = [0_i32];
    sim.get_vi(rt.refs.key_position.handle, 0, &mut key);
    sim.get_vi(rt.electrics.boost.handle, 0, &mut pump);
    inputs.start = rt.flight.cranking || key[0] == 4;
    inputs.rpm = rt.flight.rpm;
    inputs.oat_c = rt.flight.oat;
    let e = &mut rt.electrics;
    inputs.nav = e.nav_lights.integer(sim) != 0;
    inputs.strobe = e.strobes.integer(sim) != 0;
    inputs.landing = e.landing.integer(sim) != 0;
    inputs.pitot = e.pitot.integer(sim) != 0;
    for (active, state) in inputs.com_tx.iter_mut().zip(&e.com_tx) {
        *active = state.bound() && state.integer(sim) == 1;
    }
    inputs.pump = pump[0] != 0;
    (inputs.fan, inputs.cooling) = cabin_request(e, sim, rt.flight.running != 0.0);
    inputs.flaps_moving =
        f64::from((e.handle_ratio.scalar(sim) - rt.refs.flap.scalar(sim)).abs()) > 0.005;
    // AP DISC stops the pitch motor even with the rocker still held.
    // Use observed motion, with no current after the last moving frame.
    let trim = [
        f64::from(e.pitch_trim.scalar(sim)),
        f64::from(e.roll_trim.scalar(sim)),
    ];
    let moving = |i: usize| {
        let change = trim[i] - e.last_trim[i];
        change.is_finite() && change.abs() > 1e-5
    };
    inputs.pitch_trim = moving(0);
    inputs.roll_trim = moving(1);
    e.last_trim = trim;
    inputs.servos = e.servos.integer(sim) != 0;
    let light = f64::from(e.dimmer.first(sim));
    inputs.dimmer = if light.is_finite() { light } else { 0.0 };
    inputs.accessory = e.accessory != 0.0;
    for i in 0..2 {
        inputs.alt_failed[i] = e.alt_fault[i].external(sim);
        inputs.bat_failed[i] = e.bat_fault[i].external(sim);
        inputs.regulator[i] = if e.fault[i] != 0.0 {
            if e.fault[Fault::NoTrip as usize] != 0.0 {
                2
            } else {
                1
            }
        } else {
            0
        };
    }
    for i in 0..3 {
        inputs.group_failed[i] = e.bus_fault[i].external(sim);
    }
    inputs.diode_short = e.fault[Fault::Diode as usize] != 0.0;
    inputs
}

/// Make the simulator's network agree with the model where it can.
#[allow(clippy::needless_range_loop)]
fn follow(
    rt: &mut Runtime,
    inputs: &Inputs,
    native: &[f32; 3],
    battery: &[i32; 2],
    generator: &[i32; 2],
    dt: f64,
) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let rpm = rt.flight.rpm;
    let e = &mut rt.electrics;
    let group = [
        e.model.group_live(0),
        e.model.group_live(1),
        e.model.group_live(2),
    ];
    // The simulator's bus 0 is MDB 1 with BAT 1 and ALT 1, bus 1 is MDB 2
    // with ALT 2 and a one-way feed from bus 0, bus 2 is essential with
    // BAT 2.
    let turning = rpm > 200.0;
    let mut supply = [false; 3];
    supply[0] =
        (battery[0] != 0 && !e.bat_fault[0].external(sim)) || (generator[0] != 0 && turning);
    supply[1] = supply[0] || (generator[1] != 0 && turning);
    supply[2] = supply[1] || battery[1] != 0;
    for g in 0..3 {
        // One solver frame without power must not restart the avionics.
        e.dead_s[g] = if !group[g] && supply[g] {
            e.dead_s[g] + dt
        } else {
            0.0
        };
        e.bus_fault[g].drive(sim, e.dead_s[g] > 0.15);
    }
    for i in 0..2 {
        let a = e.model.alternator[i];
        // Below its cut-in speed the alternator is healthy and silent. Its
        // field follows the bus one step late, which is not a failure either.
        e.idle_s[i] = if generator[i] != 0 && !a.online && rpm > a.cut_in + 60.0 {
            e.idle_s[i] + dt
        } else {
            0.0
        };
        e.alt_fault[i].drive(sim, e.idle_s[i] > 0.15);
    }
    e.bat_fault[0].drive(sim, false);
    let want = battery[1] != 0 && e.model.open(Breaker::Bat2);
    e.bat_fault[1].drive(sim, want);
    // Only while the key asks for it: a parked aircraft carries no failure.
    let want = inputs.start
        && !e.model.starter_power()
        && (native[0] > 1.0 || native[1] > 1.0 || native[2] > 1.0);
    e.start_fault.drive(sim, want);
    let want = inputs.landing && !e.model.lamp && group[0];
    e.lamp_fault.drive(sim, want);
    let reachable = |breaker: Breaker| {
        let bus = BREAKERS[breaker.index()].bus;
        group_of(bus).is_some_and(|g| group[g]) && (bus != Node::Avx || inputs.avionics)
    };
    e.blocked = [0.0; Breaker::COUNT];
    for c in &mut e.consumers {
        let powered = c.powered(&e.model.fed);
        // The native PFD can select either sensor even when that unit's
        // entire bus is dark. Cover both paths while the opposite bus is
        // live, e.g. BAT 2 alone. Still release all flags at power-off.
        let accessible = match c.a {
            Breaker::Adahrs1 | Breaker::Adahrs2 => group[1] || group[2],
            _ => c.breakers().any(reachable),
        };
        let want = !powered && accessible;
        c.fault.drive(sim, want);
        if c.fault.held {
            for cb in c.breakers() {
                e.blocked[cb.index()] = 1.0;
            }
        }
    }
    if e.alt_fault[0].held {
        e.blocked[Breaker::Alt1Field.index()] = 1.0;
    }
    if e.alt_fault[1].held {
        e.blocked[Breaker::Alt2Field.index()] = 1.0;
    }
    if e.bat_fault[1].held {
        e.blocked[Breaker::Bat2.index()] = 1.0;
    }
    if e.start_fault.held {
        e.blocked[Breaker::Starter.index()] = 1.0;
    }
    if e.lamp_fault.held {
        e.blocked[Breaker::Landing.index()] = 1.0;
    }
    let fed = &e.model.fed;
    // A single receiver failure in the SR20 trainer leaves the shared
    // solution intact. rel_gps alone puts *both* native displays in DR.
    // Don't select a different CDI, change the leg or write to rel_gps2.
    let receivers = [&rt.eis.gps1, &rt.eis.gps2];
    let lost = if receivers.iter().all(|r| r.bound()) && (group[1] || group[2]) {
        let gps = e.gps_faults(receivers.map(|r| r.integer(sim)));
        (gps[0] || !fed[Breaker::Gia1.index()] || e.gia_a.integer(sim) == 6)
            && (gps[1] || !fed[Breaker::Gia2.index()] || e.gia_b.integer(sim) == 6)
    } else {
        false
    };
    e.gps_loss.drive(sim, lost);
    // A failed COM 1 can still be selected but will be silent. Its
    // breaker and the normal receiver failures remain independent.
    let bypass = !fed[Breaker::Audio.index()]
        && (e.model.live[Node::Ess1.index()] || e.model.live[Node::Main2.index()]);
    e.audio.follow(sim, bypass);
    for (i, (_, cb)) in EQUIPMENT.iter().enumerate() {
        e.equipment[i] = num(fed[cb.index()]);
    }
    e.fan_fail = [
        num(e.model.pfd && !fed[Breaker::Fan2.index()]),
        num(e.model.mfd && !fed[Breaker::Fan1.index()]),
    ];
    for p in &mut e.parts {
        p.fault.drive(sim, p.open != 0.0);
        p.blocked = num(p.fault.held);
    }
}

/// Solve the network for this frame and make the simulator follow it.
#[allow(
    clippy::neg_cmp_op_on_partial_ord,
    clippy::nonminimal_bool,
    clippy::needless_range_loop
)]
pub fn step(rt: &mut Runtime, dt: f64) {
    if !rt.electrics.bound {
        return;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    if !(dt > 0.0 && dt <= 1.0)
        || rt.flight.active == 0.0
        || rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.paused.integer(sim) != 0
        || rt.refs.replay.integer(sim) != 0
        || !engine::matches(rt)
    {
        release(rt);
        return;
    }
    let mut native = [0.0_f32; 3];
    let mut wh = [0.0_f32; 2];
    let mut battery = [0_i32; 2];
    let mut generator = [0_i32; 2];
    let e = &rt.electrics;
    let full = f64::from(e.capacity.scalar(sim));
    if !(full > 0.0)
        || sim.get_vf(e.buses.handle, 0, &mut native) != 3
        || sim.get_vf(e.charge.handle, 0, &mut wh) != 2
        || sim.get_vi(e.switches.handle, 0, &mut battery) != 2
        || sim.get_vi(e.generators.handle, 0, &mut generator) != 2
        || !(full
            + f64::from(native[0])
            + f64::from(native[1])
            + f64::from(native[2])
            + f64::from(wh[0])
            + f64::from(wh[1]))
        .is_finite()
    {
        clear(rt);
        return;
    }
    let inputs = cockpit(rt, &battery, &generator, dt);
    let e = &mut rt.electrics;
    if !e.warm {
        // A flight that begins with the engine running starts settled.
        for _ in 0..8 {
            e.model.step(0.0, &inputs);
        }
        e.warm = true;
    }
    e.model.step(dt, &inputs);
    e.convenience.output(
        inputs.convenience,
        inputs.halo,
        e.model.fed[Breaker::ConvLights.index()],
    );
    e.ready = 1.0;
    show_breakers(rt);
    follow(rt, &inputs, &native, &battery, &generator, dt);

    // The simulator's battery voltage is 18 V plus 6 V times its charge
    // fraction. Hold that at the model's resting voltage so its buses never
    // die on their own.
    let e = &mut rt.electrics;
    if e.charge.writable(sim) {
        for i in 0..2 {
            let target = (full * clamp((e.model.battery[i].emf() - 18.0) / 6.0, 0.15, 1.0)) as f32;
            if (wh[i] - target).abs() > 0.25 {
                sim.set_vf(e.charge.handle, i as i32, &[target]);
            }
        }
    }

    const RAILS: [Bus; 3] = [Bus::Main1, Bus::Main2, Bus::Essential];
    let clean = |x: f64| if x.abs() < 0.05 { 0.0 } else { x };
    for i in 0..Node::COUNT {
        // Under a volt is a dead bus: a blocked diode leaves a fraction there.
        e.node_volts[i] = if e.model.v[i] < 1.0 {
            0.0
        } else {
            e.model.v[i]
        };
        e.node_amps[i] = clean(e.model.bus_amps[i]);
    }
    e.volts[0] = e.node_volts[Node::Mdb1.index()];
    e.volts[1] = e.node_volts[Node::Mdb2.index()];
    e.volts[2] = e.node_volts[Node::Ess2.index()];
    for i in 0..3 {
        e.loads[i] = clean(e.model.group_amps(i));
        let band = limits::volts(e.volts[i], RAILS[i]);
        e.alert[i] = if band == Band::Red {
            3.0
        } else if band == Band::Yellow {
            2.0
        } else {
            0.0
        };
    }
    const NOISE_A: f64 = 0.05;
    let g = [e.model.alternator[0].amps, e.model.alternator[1].amps];
    let b = [e.model.battery[0].amps, e.model.battery[1].amps];
    e.amps[0] = g[0];
    e.amps[1] = g[1];
    e.amps[2] = clean(b[0]);
    e.external_amps = clean(e.model.external_amps);
    e.starter_amps = clean(e.model.starter_amps);
    e.relay[0] = num(e.model.relay_bat1);
    e.relay[1] = num(e.model.relay_bat2);
    e.relay[2] = num(e.model.relay_external);
    let mut mask = 0;
    if e.external_amps > NOISE_A {
        mask |= feed::GROUND;
    }
    let connected = [
        e.model.relay_bat1 && !inputs.bat_failed[0],
        e.model.relay_bat2 && !e.model.open(Breaker::Bat2),
    ];
    // Keep the published Wh refs on the nominal 24 V nameplate scale.
    // Remaining service time accounts for rate and installed endurance.
    for i in 0..2 {
        if g[i] > NOISE_A {
            mask |= if i == 0 { feed::ALT1 } else { feed::ALT2 };
        }
        let battery = e.model.battery[i];
        e.alternator_online[i] = num(e.model.alternator[i].online);
        e.battery_amps[i] = clean(b[i]);
        e.battery_volts[i] = battery.volts;
        e.charge_pct[i] = 100.0 * battery.soc;
        e.reserve_wh[i] = 24.0 * battery.amp_hours * battery.soc;
        e.available[i] = if connected[i] && battery.soc > 0.0 {
            1.0
        } else {
            0.0
        };
        e.discharge_w[i] = if connected[i] && b[i] < -NOISE_A {
            -b[i] * battery.volts
        } else {
            0.0
        };
        e.reserve_min[i] = if e.discharge_w[i] > 0.0 {
            battery.minutes()
        } else {
            -1.0
        };
        if e.discharge_w[i] > 0.0 {
            mask |= if i == 0 { feed::BAT1 } else { feed::BAT2 };
        }
    }
    e.adahrs_fed[0] = num(e.model.fed[Breaker::Adahrs1.index()]);
    e.adahrs_fed[1] = num(e.model.fed[Breaker::Adahrs2.index()]);
    e.source_mask = f64::from(mask);
    e.backup = if mask & (feed::ALT1 | feed::ALT2 | feed::GROUND) != 0 {
        0.0
    } else if mask & feed::BAT1 != 0 {
        1.0
    } else if mask & feed::BAT2 != 0 {
        2.0
    } else {
        3.0
    };
    // POH 3A-12: the BATT 1 caution concerns unexpected discharge with ALT 1
    // working normally. The display colour follows its own timer.
    let alt1_normal = (mask & feed::ALT1) != 0
        && limits::amps_arc(g[0], Source::Alt1) == Band::Green
        && e.alert[0] == 0.0;
    if rt.flight.running != 0.0 {
        let discharge = if alt1_normal && (mask & feed::BAT1) != 0 {
            b[0]
        } else {
            0.0
        };
        e.timers
            .update(dt, rt.flight.rpm, g[0], g[1], discharge, e.volts[0]);
    } else {
        e.timers.reset();
    }
    for i in 0..2 {
        let source = if i == 0 { Source::Alt1 } else { Source::Alt2 };
        e.alternator[i] = if limits::amps(g[i], source, &e.timers) == Band::Yellow {
            2.0
        } else {
            0.0
        };
    }
    e.battery_alert = if limits::amps(b[0], Source::Battery, &e.timers) == Band::Yellow {
        2.0
    } else {
        0.0
    };
    let start_kg = f64::from(e.initial.scalar(sim));
    let burned = f64::from(e.used.scalar(sim));
    // Sample a copy. The EIS records the actual interval once in its
    // flight-loop step. Compare the same corrected count for low fuel.
    let mut meter = rt.eis.meter;
    let (initial, used) = meter.sample(start_kg * LB_PER_KG / 6.0, burned * LB_PER_KG / 6.0, true);
    let rem = sr20g6_core::eis::data::fuel(initial, used, f64::NAN, f64::NAN).remaining;
    let fed = &e.model.fed;
    let engine_data = fed[Breaker::Gea.index()]
        && e.gea_fault.integer(sim) != 6
        && ((fed[Breaker::Gia1.index()] && e.gia_a.integer(sim) != 6)
            || (fed[Breaker::Gia2.index()] && e.gia_b.integer(sim) != 6));
    let sensors =
        fed[Breaker::FuelQty.index()] && e.quantity_fault.integer(sim) != 6 && engine_data;
    let remaining = if !engine_data || sim.get_i(e.parts[1].fault.handle) == 6 {
        f64::NAN
    } else {
        rem
    };
    let left = if sensors {
        rt.flight.fuel_gal[0]
    } else {
        f64::NAN
    };
    let right = if sensors {
        rt.flight.fuel_gal[1]
    } else {
        f64::NAN
    };
    fuel_alerts(rt, left, right, remaining);
    standby::step(rt, dt);
}

/// Carry out one of the electrical commands at the moment it is pressed.
pub fn handle(rt: &mut Runtime, action: Action) {
    match action {
        Action::ResetBreakers => {
            reset(rt);
            rt.flight.restricted = 0.0;
            rt.flight.bypassed = 0.0;
        }
        Action::GroundPower => toggle_ground(rt),
        Action::CabinLight(position) => {
            if usable(rt) {
                rt.electrics.convenience.select(position);
            }
        }
        Action::Breaker(i) => toggle(rt, i as i32),
        Action::Short(i) => toggle_short(rt, i as i32),
        Action::Part(i) => toggle_part(rt, i as i32),
        Action::Fault(i) => {
            if i < FAULT_COUNT && usable(rt) {
                let fault = &mut rt.electrics.fault[i];
                *fault = if *fault != 0.0 { 0.0 } else { 1.0 };
            }
        }
        Action::Panel(_)
        | Action::Study(_)
        | Action::BreakerPanel
        | Action::Standby(_)
        | Action::Sound => {}
    }
}

/// Bind datarefs and list the published values and commands.
pub fn start(rt: &mut Runtime, board: &mut Board, commands: &mut Commands) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let mut ok = true;
    for r in rt.electrics.refs_mut() {
        if !r.bind(sim) {
            ok = false;
        }
    }
    // Missing activity data means idle receive. A transmitter indicator
    // must never become a prerequisite for electrical power.
    for r in &mut rt.electrics.com_tx {
        r.bind(sim);
    }
    rt.electrics.audio.bind(sim);
    rt.electrics.height_agl.bind(sim);
    rt.electrics.photocell.bind(sim);
    rt.electrics.each_slave(|s| {
        s.handle = sim.find(s.path);
        if s.handle.is_null() {
            ok = false;
        }
    });
    if !ok {
        sim.log("[SR20 G6] Electrical datarefs incomplete, bus simulation unavailable.\n");
        return;
    }
    for (i, breaker) in BREAKERS.iter().enumerate() {
        let key = format!("cb_{}", breaker.key);
        commands.add(
            &key,
            &format!("SR20 pull or reset {}", breaker.label),
            Action::Breaker(i),
            false,
        );
        commands.add(
            &format!("short_{}", breaker.key),
            &format!("SR20 short the circuit on {}", breaker.label),
            Action::Short(i),
            false,
        );
        board.value(&format!("{key}_open"), move |rt| rt.electrics.open[i]);
        board.value(&format!("{key}_blocked"), move |rt| rt.electrics.blocked[i]);
        board.value(&format!("{key}_amps"), move |rt| rt.electrics.model.amps[i]);
        board.value(&format!("short_{}", breaker.key), move |rt| {
            rt.electrics.shorted[i]
        });
    }
    for (i, p) in rt.electrics.parts.iter().enumerate() {
        let key = format!("cb_{}", p.key);
        commands.add(
            &key,
            &format!("SR20 fail or restore {}", p.label),
            Action::Part(i),
            false,
        );
        board.value(&format!("{key}_open"), move |rt| rt.electrics.parts[i].open);
        board.value(&format!("{key}_blocked"), move |rt| {
            rt.electrics.parts[i].blocked
        });
    }
    for i in 0..FAULT_COUNT {
        commands.add(
            FAULT_KEY[i],
            &format!("SR20 training fault: {}", FAULT_LABEL[i]),
            Action::Fault(i),
            false,
        );
        board.value(FAULT_KEY[i], move |rt| rt.electrics.fault[i]);
    }
    for (i, key) in NODE_KEY.iter().enumerate() {
        board.value(&format!("bus_{key}_volts"), move |rt| {
            rt.electrics.node_volts[i]
        });
        board.value(&format!("bus_{key}_amps"), move |rt| {
            rt.electrics.node_amps[i]
        });
    }
    commands.add(
        "cb_reset",
        "SR20 reset breakers, fuses and training faults",
        Action::ResetBreakers,
        false,
    );
    commands.add(
        "ground_power",
        "SR20 connect or remove external power",
        Action::GroundPower,
        false,
    );
    convenience::start(board, commands);
    type Read = fn(&Runtime) -> f64;
    let values: [(&str, Read); 50] = [
        ("electrics_ready", |rt| rt.electrics.ready),
        ("m1_volts", |rt| rt.electrics.volts[0]),
        ("m2_volts", |rt| rt.electrics.volts[1]),
        ("ess_volts", |rt| rt.electrics.volts[2]),
        ("m1_amps", |rt| rt.electrics.loads[0]),
        ("m2_amps", |rt| rt.electrics.loads[1]),
        ("ess_amps", |rt| rt.electrics.loads[2]),
        ("backup", |rt| rt.electrics.backup),
        ("m1_alert", |rt| rt.electrics.alert[0]),
        ("m2_alert", |rt| rt.electrics.alert[1]),
        ("ess_alert", |rt| rt.electrics.alert[2]),
        ("bat1_wh", |rt| rt.electrics.reserve_wh[0]),
        ("bat2_wh", |rt| rt.electrics.reserve_wh[1]),
        ("bat1_minutes", |rt| rt.electrics.reserve_min[0]),
        ("bat2_minutes", |rt| rt.electrics.reserve_min[1]),
        ("bat1_available", |rt| rt.electrics.available[0]),
        ("bat2_available", |rt| rt.electrics.available[1]),
        ("bat1_alert", |rt| rt.electrics.battery_alert),
        ("bat1_discharge_w", |rt| rt.electrics.discharge_w[0]),
        ("bat2_discharge_w", |rt| rt.electrics.discharge_w[1]),
        ("source_mask", |rt| rt.electrics.source_mask),
        ("alt1_alert", |rt| rt.electrics.alternator[0]),
        ("alt2_alert", |rt| rt.electrics.alternator[1]),
        ("fuel_imbalance", |rt| rt.electrics.imbalance),
        ("fuel_delta_gal", |rt| rt.electrics.imbalance_gal),
        ("fuel_low_total", |rt| rt.electrics.low_total),
        ("fuel_low_left", |rt| rt.electrics.fuel_side[0]),
        ("fuel_low_right", |rt| rt.electrics.fuel_side[1]),
        ("alt1_amps", |rt| rt.electrics.amps[0]),
        ("alt2_amps", |rt| rt.electrics.amps[1]),
        ("alt1_online", |rt| rt.electrics.alternator_online[0]),
        ("alt2_online", |rt| rt.electrics.alternator_online[1]),
        ("bat1_amps", |rt| rt.electrics.battery_amps[0]),
        ("bat2_amps", |rt| rt.electrics.battery_amps[1]),
        ("bat1_volts", |rt| rt.electrics.battery_volts[0]),
        ("bat2_volts", |rt| rt.electrics.battery_volts[1]),
        ("bat1_charge_pct", |rt| rt.electrics.charge_pct[0]),
        ("bat2_charge_pct", |rt| rt.electrics.charge_pct[1]),
        ("bat1_relay", |rt| rt.electrics.relay[0]),
        ("bat2_relay", |rt| rt.electrics.relay[1]),
        ("external_relay", |rt| rt.electrics.relay[2]),
        ("ground_power", |rt| rt.electrics.ground_power),
        ("external_amps", |rt| rt.electrics.external_amps),
        ("starter_amps", |rt| rt.electrics.starter_amps),
        ("breakers_open", |rt| rt.electrics.open_count),
        ("fuses_open", |rt| rt.electrics.fuses_open),
        // Supply to either input. A failed display can still have power.
        ("pfd_powered", |rt| {
            num(fed(rt, Breaker::PfdA) || fed(rt, Breaker::PfdB))
        }),
        ("mfd_powered", |rt| {
            num(fed(rt, Breaker::MfdA) || fed(rt, Breaker::MfdB))
        }),
        ("standby_battery_min", |rt| rt.electrics.standby_min),
        ("electrics_interruptions", |rt| rt.electrics.interruptions),
    ];
    for (key, read) in values {
        board.value(key, read);
    }
    // Unlike a panel breaker an MCU fuse cannot be pushed in. Expose its
    // branch and current for diagnosis without adding a reset command.
    const FUSE_KEYS: [&str; Fuse::COUNT] = [
        "alt1", "alt2", "bat1", "tie", "ess_mdb1", "ess_mdb2", "ess_bat", "main3", "ac1", "ac2",
        "main1", "main2", "noness", "ess1", "ess2", "conv",
    ];
    for (i, key) in FUSE_KEYS.iter().enumerate() {
        board.value(&format!("fuse_{key}_open"), move |rt| {
            num(rt.electrics.ready != 0.0 && rt.electrics.model.blown[i])
        });
        board.value(&format!("fuse_{key}_amps"), move |rt| {
            if rt.electrics.ready != 0.0 {
                rt.electrics.model.fuse_amps[i]
            } else {
                0.0
            }
        });
    }
    for (i, (key, _)) in EQUIPMENT.iter().enumerate() {
        board.value(&format!("{key}_powered"), move |rt| {
            rt.electrics.equipment[i]
        });
    }
    board.value("pfd_fan_fail", |rt| rt.electrics.fan_fail[0]);
    board.value("mfd_fan_fail", |rt| rt.electrics.fan_fail[1]);
    board.value("audio_direct", |rt| num(rt.electrics.audio.direct));
    board.value("audio_selection_blocked", |rt| {
        num(rt.electrics.audio.blocked)
    });
    rt.electrics.bound = true;
    standby::start(rt, board, commands);
}

/// Plugin stop.
pub fn stop(rt: &mut Runtime) {
    clear(rt);
    rt.electrics.bound = false;
    rt.standby.bound = false;
}

#[cfg(test)]
mod tests;
