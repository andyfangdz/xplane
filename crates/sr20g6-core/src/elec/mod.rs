//! SR20 G6 28 VDC system, solved as a network every step. Structure and
//! set points: AMM 12137-002 (the G6 manual) 24-00, 24-30 with figure
//! 24-30-1, 24-40 and 24-50, and POH 11934-005 Reissue A, 7-46..7-57 with
//! figure 7-11. Where the two differ the AMM is followed: it is later and
//! its drawing agrees with its text. See electrics.md for the load estimates,
//! the BAT 2 endurance fit and the alternator curves.
//! No simulator calls here. The electrics adapter connects this to X-Plane.

mod model;
mod network;

pub use model::Model;
pub use network::Net;

use crate::num::{clamp, max, min};

macro_rules! indexed {
    ($(#[$meta:meta])* $name:ident { $($(#[$vmeta:meta])* $variant:ident = $value:literal,)* }) => {
        $(#[$meta])*
        #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
        #[repr(usize)]
        pub enum $name {
            $($(#[$vmeta])* $variant = $value,)*
        }

        impl $name {
            /// Number of entries.
            pub const COUNT: usize = [$($name::$variant),*].len();
            /// Every entry, in index order.
            pub const ALL: [$name; Self::COUNT] = [$($name::$variant),*];

            /// Position in the arrays indexed by this type.
            pub const fn index(self) -> usize {
                self as usize
            }

            /// The entry at an array position, if there is one.
            pub fn from_index(index: usize) -> Option<Self> {
                Self::ALL.get(index).copied()
            }
        }

        impl From<$name> for usize {
            fn from(value: $name) -> usize {
                value as usize
            }
        }
    };
}

indexed! {
    /// Network nodes. `Bat` is the BAT 1 terminal, where external power also
    /// lands. `Relay` is the BAT 1 relay output, which feeds the starter and
    /// one essential diode.
    Node {
        /// BAT 1 terminal.
        Bat = 0,
        /// BAT 1 relay output.
        Relay = 1,
        /// Main distribution bus 1.
        Mdb1 = 2,
        /// Main distribution bus 2.
        Mdb2 = 3,
        /// Essential distribution bus.
        Edb = 4,
        /// Essential bus 1.
        Ess1 = 5,
        /// Essential bus 2.
        Ess2 = 6,
        /// Main bus 1.
        Main1 = 7,
        /// Main bus 2.
        Main2 = 8,
        /// Main bus 3.
        Main3 = 9,
        /// Non-essential bus.
        Noness = 10,
        /// A/C bus 1.
        Ac1 = 11,
        /// A/C bus 2.
        Ac2 = 12,
        /// Avionics bus.
        Avx = 13,
        /// Convenience lighting.
        Conv = 14,
    }
}

/// Node keys, used in dataref names.
pub const NODE_KEY: [&str; Node::COUNT] = [
    "bat1_terminal",
    "bat1_relay",
    "mdb1",
    "mdb2",
    "edb",
    "ess1",
    "ess2",
    "main1",
    "main2",
    "main3",
    "noness",
    "ac1",
    "ac2",
    "avionics",
    "conv",
];
/// Node labels for display.
pub const NODE_LABEL: [&str; Node::COUNT] = [
    "BAT 1",
    "RELAY",
    "MAIN DIST 1",
    "MAIN DIST 2",
    "ESS DIST",
    "ESS BUS 1",
    "ESS BUS 2",
    "MAIN BUS 1",
    "MAIN BUS 2",
    "MAIN BUS 3",
    "NON ESS",
    "A/C BUS 1",
    "A/C BUS 2",
    "AVIONICS",
    "CONV",
];

/// A panel circuit breaker. `column` and `row` place the breaker in a
/// drawing of the panel.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BreakerSpec {
    /// Key used in dataref and command names.
    pub key: &'static str,
    /// Panel label.
    pub label: &'static str,
    /// Bus the breaker hangs on.
    pub bus: Node,
    /// Rating in amps.
    pub rating: f64,
    /// Panel column.
    pub column: i32,
    /// Panel row.
    pub row: i32,
}

indexed! {
    /// Panel circuit breakers in figure 7-11 order: four columns, top to
    /// bottom.
    Breaker {
        /// CONV LIGHTS.
        ConvLights = 0,
        /// A/C COND.
        AcCond = 1,
        /// ALT 1 field.
        Alt1Field = 2,
        /// A/C COMPR.
        AcCompr = 3,
        /// CABIN FAN.
        CabinFan = 4,
        /// STARTER.
        Starter = 5,
        /// AVIONICS FAN 1.
        Fan1 = 6,
        /// NAV LIGHTS.
        Nav = 7,
        /// STROBE LIGHTS.
        Strobe = 8,
        /// PITOT HEAT.
        Pitot = 9,
        /// FLAPS.
        Flaps = 10,
        /// LANDING LIGHTS.
        Landing = 11,
        /// EVS CAMERA.
        Evs = 12,
        /// 12V & USB POWER.
        Usb = 13,
        /// MFD A.
        MfdA = 14,
        /// AVIONICS FAN 2.
        Fan2 = 15,
        /// GPS NAV GIA 2.
        Gia2 = 16,
        /// COM 2.
        Com2 = 17,
        /// ADAHRS 2.
        Adahrs2 = 18,
        /// FUEL PUMP.
        Pump = 19,
        /// PFD B.
        PfdB = 20,
        /// ALT 2 field.
        Alt2Field = 21,
        /// ENGINE INSTR.
        Gea = 22,
        /// STALL WARNING.
        Stall = 23,
        /// ROLL TRIM.
        RollTrim = 24,
        /// PITCH TRIM.
        PitchTrim = 25,
        /// ESSENTIAL POWER.
        EssPower = 26,
        /// BAT 2.
        Bat2 = 27,
        /// GPS NAV GIA 1.
        Gia1 = 28,
        /// COM 1.
        Com1 = 29,
        /// ADAHRS 1.
        Adahrs1 = 30,
        /// STDBY ATTD A.
        StbyA = 31,
        /// PFD A.
        PfdA = 32,
        /// AVIONICS.
        Avionics = 33,
        /// ICE LIGHTS.
        Ice = 34,
        /// STDBY ATTD B.
        StbyB = 35,
        /// MFD B.
        MfdB = 36,
        /// CABIN LIGHTS.
        CabinLights = 37,
        /// FUEL QTY.
        FuelQty = 38,
        /// AP SERVOS.
        ApServos = 39,
        /// KEYPADS / AP CTRL.
        Keypads = 40,
        /// CABIN AIR CONTROL.
        CabinAir = 41,
        /// DME / ADF.
        Dme = 42,
        /// AUDIO PANEL.
        Audio = 43,
        /// DATA LINK / WX.
        Datalink = 44,
        /// XPONDER.
        Xpndr = 45,
        /// TRAFFIC.
        Traffic = 46,
    }
}

const fn cb(
    key: &'static str,
    label: &'static str,
    bus: Node,
    rating: f64,
    column: i32,
    row: i32,
) -> BreakerSpec {
    BreakerSpec {
        key,
        label,
        bus,
        rating,
        column,
        row,
    }
}

/// Every panel breaker, indexed by [`Breaker`].
pub const BREAKERS: [BreakerSpec; Breaker::COUNT] = {
    use Node::*;
    [
        cb("conv_lights", "CONV LIGHTS", Conv, 5.0, 0, 3),
        cb("ac_cond", "A/C COND", Ac1, 15.0, 0, 4),
        cb("alt1", "ALT 1", Ac1, 5.0, 0, 5),
        cb("ac_compr", "A/C COMPR", Ac2, 5.0, 0, 6),
        cb("cabin_fan", "CABIN FAN", Ac2, 15.0, 0, 7),
        cb("starter", "STARTER", Noness, 2.0, 0, 8),
        cb("fan1", "AVIONICS FAN 1", Noness, 3.0, 0, 9),
        cb("nav", "NAV LIGHTS", Noness, 5.0, 0, 11),
        cb("strobe", "STROBE LIGHTS", Noness, 5.0, 0, 12),
        cb("pitot", "PITOT HEAT", Noness, 7.5, 0, 13),
        cb("flaps", "FLAPS", Noness, 10.0, 0, 14),
        cb("landing", "LANDING LIGHTS", Main3, 15.0, 1, 2),
        cb("evs", "EVS CAMERA", Main3, 5.0, 1, 4),
        cb("usb", "12V & USB POWER", Main3, 5.0, 1, 5),
        cb("mfd_a", "MFD A", Main3, 5.0, 1, 6),
        cb("fan2", "AVIONICS FAN 2", Main2, 5.0, 1, 8),
        cb("gia2", "GPS NAV GIA 2", Main2, 5.0, 1, 9),
        cb("com2", "COM 2", Main2, 7.5, 1, 10),
        cb("adahrs2", "ADAHRS 2", Main2, 5.0, 1, 11),
        cb("pump", "FUEL PUMP", Main2, 5.0, 1, 13),
        cb("pfd_b", "PFD B", Main2, 5.0, 1, 14),
        cb("alt2", "ALT 2", Ess2, 5.0, 2, 2),
        cb("gea", "ENGINE INSTR", Ess2, 3.0, 2, 3),
        cb("stall", "STALL WARNING", Ess2, 2.0, 2, 4),
        cb("roll_trim", "ROLL TRIM", Ess2, 2.0, 2, 5),
        cb("pitch_trim", "PITCH TRIM", Ess2, 2.0, 2, 6),
        cb("ess_power", "ESSENTIAL POWER", Ess1, 20.0, 2, 7),
        cb("bat2", "BAT 2", Ess1, 20.0, 2, 8),
        cb("gia1", "GPS NAV GIA 1", Ess1, 5.0, 2, 9),
        cb("com1", "COM 1", Ess1, 7.5, 2, 10),
        cb("adahrs1", "ADAHRS 1", Ess1, 5.0, 2, 11),
        cb("stby_a", "STDBY ATTD A", Ess1, 5.0, 2, 13),
        cb("pfd_a", "PFD A", Ess1, 5.0, 2, 14),
        cb("avionics", "AVIONICS", Main1, 10.0, 3, 0),
        cb("ice", "ICE LIGHTS", Main1, 5.0, 3, 1),
        cb("stby_b", "STDBY ATTD B", Main1, 5.0, 3, 2),
        cb("mfd_b", "MFD B", Main1, 5.0, 3, 3),
        cb("cabin_lights", "CABIN LIGHTS", Main1, 5.0, 3, 4),
        cb("fuel_qty", "FUEL QTY", Main1, 3.0, 3, 5),
        cb("ap_servos", "AP SERVOS", Main1, 5.0, 3, 6),
        cb("keypads", "KEYPADS / AP CTRL", Main1, 5.0, 3, 7),
        cb("cabin_air", "CABIN AIR CONTROL", Main1, 2.0, 3, 8),
        cb("dme", "DME / ADF", Avx, 3.0, 3, 9),
        cb("audio", "AUDIO PANEL", Avx, 5.0, 3, 10),
        cb("datalink", "DATA LINK / WX", Avx, 5.0, 3, 11),
        cb("xpndr", "XPONDER", Avx, 2.0, 3, 12),
        cb("traffic", "TRAFFIC", Avx, 5.0, 3, 13),
    ]
};

indexed! {
    /// Fuses inside the MCU, AMM figure 24-30-1. ALT 2 has 60 A there and in
    /// the AMM text. The POH text still gives 80 A, and a 7.5 A landing light
    /// fuse the G6 does not have: its wing tip lights run from their breaker.
    Fuse {
        /// ALT 1, 100 A.
        Alt1 = 0,
        /// ALT 2, 60 A.
        Alt2 = 1,
        /// BAT 1, 125 A.
        Bat1 = 2,
        /// Bus tie, 80 A.
        Tie = 3,
        /// Essential feed from MDB 1, 50 A.
        EssMdb1 = 4,
        /// Essential feed from MDB 2, 50 A.
        EssMdb2 = 5,
        /// Essential feed from BAT 1, 50 A.
        EssBat = 6,
        /// Main bus 3, 30 A.
        Main3 = 7,
        /// A/C bus 1, 30 A.
        Ac1 = 8,
        /// A/C bus 2, 30 A.
        Ac2 = 9,
        /// Main bus 1, 30 A.
        Main1 = 10,
        /// Main bus 2, 30 A.
        Main2 = 11,
        /// Non-essential bus, 30 A.
        Noness = 12,
        /// Essential bus 1, 30 A.
        Ess1 = 13,
        /// Essential bus 2, 30 A.
        Ess2 = 14,
        /// Convenience lighting, 5 A.
        Conv = 15,
    }
}

/// Fuse ratings in amps, indexed by [`Fuse`].
pub const FUSE_RATING: [f64; Fuse::COUNT] = [
    100.0, 60.0, 125.0, 80.0, 50.0, 50.0, 50.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0, 30.0, 5.0,
];
/// Fuse labels for display, indexed by [`Fuse`].
pub const FUSE_LABEL: [&str; Fuse::COUNT] = [
    "ALT 1 100A",
    "ALT 2 60A",
    "BAT 1 125A",
    "BUS TIE 80A",
    "ESS FROM MDB 1 50A",
    "ESS FROM MDB 2 50A",
    "ESS FROM BAT 1 50A",
    "MAIN BUS 3 30A",
    "A/C BUS 1 30A",
    "A/C BUS 2 30A",
    "MAIN BUS 1 30A",
    "MAIN BUS 2 30A",
    "NON ESS 30A",
    "ESS BUS 1 30A",
    "ESS BUS 2 30A",
    "CONV 5A",
];

/// Cockpit switches, demand and faults for one step.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Inputs {
    /// BAT 1 switch.
    pub bat1: bool,
    /// BAT 2 switch.
    pub bat2: bool,
    /// ALT 1 switch.
    pub alt1: bool,
    /// ALT 2 switch.
    pub alt2: bool,
    /// AVIONICS switch.
    pub avionics: bool,
    /// A 28 V cart is plugged in.
    pub external: bool,
    /// Key held at START.
    pub start: bool,
    /// Engine RPM.
    pub rpm: f64,
    /// Outside air temperature, degrees C.
    pub oat_c: f64,
    // Demand: switch positions and motors that are running.
    /// NAV lights on.
    pub nav: bool,
    /// Strobes on.
    pub strobe: bool,
    /// Landing lights on.
    pub landing: bool,
    /// Pitot heat on.
    pub pitot: bool,
    /// COM 1 and COM 2 actively transmitting, independent of audio selection.
    pub com_tx: [bool; 2],
    /// Fuel pump on.
    pub pump: bool,
    /// Ice lights on.
    pub ice: bool,
    /// Air conditioning running.
    pub cooling: bool,
    /// Flap motor running.
    pub flaps_moving: bool,
    /// Pitch trim motor running.
    pub pitch_trim: bool,
    /// Roll trim motor running.
    pub roll_trim: bool,
    /// Autopilot servos engaged.
    pub servos: bool,
    /// Something plugged into the accessory socket.
    pub accessory: bool,
    /// Cabin fan, 0..3.
    pub fan: f64,
    /// Panel and cabin lighting, 0..1.
    pub dimmer: f64,
    /// Dome/footwells, steps, baggage, wingtip ground lights.
    pub convenience: [bool; 4],
    /// Recognition lights, dimmed by the glare shield photocell, 0..1.
    pub halo: f64,
    // Faults.
    /// Alternator failed.
    pub alt_failed: [bool; 2],
    /// Battery failed.
    pub bat_failed: [bool; 2],
    /// MDB 1, MDB 2, or both essential buses cut off from every source.
    pub group_failed: [bool; 3],
    /// 1 runs away high, 2 the same with the overvoltage trip inoperative.
    pub regulator: [i32; 2],
    /// The MDB 2 to essential feed conducts both ways.
    pub diode_short: bool,
}

impl Default for Inputs {
    fn default() -> Self {
        Self {
            bat1: false,
            bat2: false,
            alt1: false,
            alt2: false,
            avionics: false,
            external: false,
            start: false,
            rpm: 0.0,
            oat_c: 15.0,
            nav: false,
            strobe: false,
            landing: false,
            pitot: false,
            com_tx: [false; 2],
            pump: false,
            ice: false,
            cooling: false,
            flaps_moving: false,
            pitch_trim: false,
            roll_trim: false,
            servos: false,
            accessory: false,
            fan: 0.0,
            dimmer: 0.0,
            convenience: [false; 4],
            halo: 0.0,
            alt_failed: [false; 2],
            bat_failed: [false; 2],
            group_failed: [false; 3],
            regulator: [0; 2],
            diode_short: false,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Discharge {
    Peukert,
    EssentialPair,
}

/// BAT 2 wiring in series with the two batteries.
const BAT2_WIRING_OHMS: f64 = 0.02;

/// Empirical charge acceptance after a BAT 1 start. These terms change
/// the current the circuit can deliver. They add no stored energy.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Crank {
    /// Share of the recent discharge that followed a heavy starter draw.
    pulse: f64,
    /// Recent Ah still contributing to the short recovery.
    fast_ah: f64,
    /// Long recovery amplitude, normalized to a full start.
    slow: f64,
}

impl Crank {
    const EMPTY: Self = Self {
        pulse: 0.,
        fast_ah: 0.,
        slow: 0.,
    };

    /// Split recent discharge just once, on the first positive current.
    /// Use the same prospective split in the network solve.
    fn split(self, recent: f64) -> (f64, f64) {
        let starting = recent * self.pulse;
        (recent - starting, self.fast_ah + starting)
    }
}

/// A battery and its state of charge.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Battery {
    curve: Discharge,
    /// Capacity, quoted at `rate_amps`. Faster discharge returns less.
    pub amp_hours: f64,
    /// Internal resistance when charged.
    pub ohms: f64,
    /// Discharge rate the capacity is quoted at.
    pub rate_amps: f64,
    /// Most charging current it ever accepts.
    pub max_charge: f64,
    /// Volts under a light load when charged.
    pub full: f64,
    /// Fraction of the modeled service charge remaining, 0..1.
    pub soc: f64,
    /// Ah drawn recently, which a charger returns quickly.
    pub surface: f64,
    crank: Crank,
    /// Amps, charging is positive.
    pub amps: f64,
    /// Terminal volts.
    pub volts: f64,
    /// Taking all the charge it accepts.
    pub limited: bool,
}

impl Battery {
    /// A charged battery.
    pub const fn new(
        amp_hours: f64,
        ohms: f64,
        rate_amps: f64,
        max_charge: f64,
        full: f64,
    ) -> Self {
        Self {
            curve: Discharge::Peukert,
            amp_hours,
            ohms,
            rate_amps,
            max_charge,
            full,
            soc: 1.0,
            surface: 0.0,
            crank: Crank::EMPTY,
            amps: 0.0,
            volts: 0.0,
            limited: false,
        }
    }

    /// Two 12 V, 7 Ah blocks in series (POH 7-46).
    const fn essential_pair() -> Self {
        Self {
            curve: Discharge::EssentialPair,
            ..Self::new(7.0, 0.09, 0.35, 10.0, 25.2)
        }
    }

    /// Installed endurance calibration, distinct from a battery's rated Ah.
    /// At the 1.38 reference load the bench curve gives about 70 minutes.
    /// POH 3-13 gives ~30 minutes on the PFD. Fit a single usable fraction
    /// for *all* BAT 2 charging and discharging, including partial loads.
    /// This is a simulation assumption, not a measured battery condition.
    fn service_ah(&self) -> f64 {
        match self.curve {
            Discharge::Peukert => self.amp_hours,
            Discharge::EssentialPair => self.amp_hours * 0.435,
        }
    }

    /// Genesis NP application manual, Table 3. Constant-current capacities
    /// to the published end voltages. Interpolate in amperes and continue
    /// the existing Peukert slope beyond the highest tabulated current.
    fn np7_capacity(out: f64) -> f64 {
        const POINTS: [(f64, f64); 5] =
            [(0.35, 7.0), (0.65, 6.5), (1.2, 6.0), (1.8, 5.4), (4.2, 4.2)];
        if out <= POINTS[0].0 {
            return POINTS[0].1;
        }
        for &[(a, lo), (b, hi)] in POINTS.array_windows() {
            if out <= b {
                return lo + (hi - lo) * (out - a) / (b - a);
            }
        }
        4.2 * (4.2 / out).powf(0.25)
    }

    /// Open-circuit volts.
    pub fn emf(&self) -> f64 {
        // The NP pair still has open-circuit voltage when its service
        // reserve runs out (EnerSys Fig. 6). Keep the BAT 1 starter model.
        if self.curve == Discharge::EssentialPair || self.soc > 0.1 {
            self.full - 2.4 * (1.0 - self.soc)
        } else {
            10.0 + 10.0 * (self.full - 12.16) * self.soc
        }
    }

    /// A discharged battery sags much further under the same load.
    pub fn resistance(&self) -> f64 {
        let base = self.ohms * (1.0 + 3.0 * (1.0 - self.soc) * (1.0 - self.soc));
        // Approximate the knee under load in the last 10%. At 4.2 A
        // the empty pair reaches 1.60 V/cell (Table 3) including wiring:
        // 22.8 V - 4.2 A * (0.36 + 0.48 + 0.02) ohm = 19.19 V.
        match self.curve {
            Discharge::Peukert => base,
            Discharge::EssentialPair => base + 0.48 * max(0.0, 1.0 - 10.0 * self.soc),
        }
    }

    /// Charging amps it accepts now.
    pub fn acceptance(&self) -> f64 {
        let (ordinary, fast) = self.crank.split(self.surface);
        let base = self.amp_hours * (0.03 + 2.5 * (1.0 - self.soc));
        let recovery = (8. / 0.14) * fast + 2. * self.crank.slow;
        min(self.max_charge, base + 80. * ordinary + recovery)
    }

    /// Amps of capacity used by a discharge of `out` amps.
    pub fn drain(&self, out: f64) -> f64 {
        match self.curve {
            Discharge::Peukert => out * max(1.0, out / self.rate_amps).powf(0.25),
            Discharge::EssentialPair => out * self.amp_hours / Self::np7_capacity(out),
        }
    }

    /// Moves the charge on by `dt` seconds at the present current.
    pub fn integrate(&mut self, dt: f64) {
        self.advance(dt, 0.);
    }

    fn advance(&mut self, dt: f64, starter_amps: f64) {
        if !dt.is_finite() || dt <= 0. {
            return;
        }
        if self.amps < 0.0 {
            self.soc -= self.drain(-self.amps) * dt / 3600.0 / self.service_ah();
            // Include only current the battery actually supplied. A starter
            // on external power may draw little or nothing from BAT 1.
            if starter_amps > 0. && self.curve == Discharge::Peukert {
                // About 300 A s flowed through the starter in the reference
                // simulator start. Shorter cranks scale down continuously.
                let pulse = min(starter_amps, -self.amps) * dt / 300.;
                self.crank.pulse = min(1., self.crank.pulse + pulse);
                self.crank.slow = min(1., self.crank.slow + pulse);
            }
            self.surface = min(
                max(0., 0.03 * self.amp_hours - self.crank.fast_ah),
                self.surface - self.amps * dt / 3600.0,
            );
        } else if self.amps > 0. {
            let (ordinary, fast) = self.crank.split(self.surface);
            if fast > 0. || self.crank.slow > 0. {
                // The recorder fit assumes spare charging capacity. At low
                // idle, only the delivered share can relax the response.
                let elapsed = dt * clamp(self.amps / self.acceptance(), 0., 1.);
                self.crank.fast_ah = fast * (-elapsed / 24.).exp();
                self.crank.slow *= (-elapsed / 1400.).exp();
                self.crank.pulse = 0.;
            }
            self.soc += 0.95 * self.amps * dt / 3600.0 / self.service_ah();
            self.surface = max(0.0, ordinary - self.amps * dt / 3600.0);
        }
        self.soc = clamp(self.soc, 0.0, 1.0);
    }

    /// Minutes at the present load, or -1 when not discharging. BAT 2
    /// normally supplies regulated electronics. Project their power at
    /// half the remaining charge so falling volts raise the forecast amps.
    /// This estimate is read-only. Actual dropout follows the circuit.
    pub fn minutes(&self) -> f64 {
        if self.amps >= -0.05 {
            return -1.0;
        }
        let mut amps = -self.amps;
        if self.curve == Discharge::EssentialPair && self.volts > 0.0 {
            let mut mid = *self;
            mid.soc *= 0.5;
            let open = mid.emf();
            let resistance = mid.resistance() + BAT2_WIRING_OHMS;
            let watts = amps * self.volts;
            let volts = 0.5 * (open + max(0.0, open * open - 4.0 * resistance * watts).sqrt());
            amps = watts / max(11.0, volts);
        }
        60.0 * self.soc * self.service_ah() / self.drain(amps)
    }
}

/// An alternator and its regulator.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Alternator {
    /// Rated amps.
    pub rated: f64,
    /// Regulator volts.
    pub set_volts: f64,
    /// Engine RPM where output starts.
    pub cut_in: f64,
    /// Field excited and turning fast enough.
    pub online: bool,
    /// 0 no output, 1 regulating, 2 at its current limit.
    pub mode: i32,
    /// Output amps.
    pub amps: f64,
    /// Field current drawn from its breaker, amps at 28 V.
    pub field: f64,
    /// Most amps available at the present RPM.
    pub limit: f64,
    /// Volts the regulator holds.
    pub target: f64,
    /// Seconds spent above the overvoltage limit.
    pub over_s: f64,
}

impl Alternator {
    /// A stopped alternator.
    pub const fn new(rated: f64, set_volts: f64, cut_in: f64) -> Self {
        Self {
            rated,
            set_volts,
            cut_in,
            online: false,
            mode: 0,
            amps: 0.0,
            field: 0.0,
            limit: 0.0,
            target: 0.0,
            over_s: 0.0,
        }
    }

    /// Most amps available at an engine RPM.
    pub fn capability(&self, rpm: f64) -> f64 {
        if rpm > self.cut_in {
            self.rated * min(1.0, 1.3 * (1.0 - self.cut_in / rpm))
        } else {
            0.0
        }
    }
}

/// Each panel bus hangs off one MCU distribution bus: 0 MDB 1, 1 MDB 2, 2
/// essential. `None` for the battery side.
pub const fn group_of(node: Node) -> Option<usize> {
    use Node::*;
    match node {
        Main3 | Ac1 | Ac2 | Mdb1 => Some(0),
        Main1 | Main2 | Noness | Avx | Mdb2 => Some(1),
        Ess1 | Ess2 | Edb => Some(2),
        _ => None,
    }
}

#[cfg(test)]
mod tests;
