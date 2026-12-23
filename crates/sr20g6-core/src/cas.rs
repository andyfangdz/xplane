//! Crew alerting system: the message table, the message list the displays
//! show, acknowledgement and the aural alert schedule.
//!
//! Sources, paraphrased: POH section 2 (limits), sections 3 and 3A (one
//! procedure per message, with its level and, where given, its trigger) and
//! section 7 (annunciation and alert system); the annunciation appendix of
//! the Garmin pilot's guides for the window, the softkey and the tones
//! (190-00820-12) and, for this aircraft's Perspective+, the Alerts window
//! texts, level changes and power-up (190-02183-03).
//! Thresholds that neither source gives are estimates and say so.
//!
//! The plugin measures each condition from the aircraft's own models and
//! passes it in a [`Sample`]. A lost sensor is NaN and drops only the
//! messages that need it.

mod messages;
use crate::afcs::lateral::Mode;
use crate::eis::limits::{self, Band};
use crate::num::{max, min};
use messages::List;
pub use messages::{Faults, Message, Notice};

/// Message level, in increasing order of urgency.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Level {
    /// White.
    Advisory = 1,
    /// Yellow.
    Caution = 2,
    /// Red.
    Warning = 3,
}

impl Level {
    /// Level for a severity number: 1 advisory, 2 caution, 3 warning.
    pub fn from_severity(value: f64) -> Option<Self> {
        if value >= 2.5 {
            Some(Self::Warning)
        } else if value >= 1.5 {
            Some(Self::Caution)
        } else if value >= 0.5 {
            Some(Self::Advisory)
        } else {
            None
        }
    }

    /// Softkey annunciation for unacknowledged messages of this level.
    pub fn word(self) -> &'static str {
        match self {
            Self::Warning => "WARNING",
            Self::Caution => "CAUTION",
            Self::Advisory => "ADVISORY",
        }
    }
}

/// What the pilot hears when a message appears.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Aural {
    /// Silent.
    None,
    /// One double chime.
    Chime,
    /// One double chime, in the air only.
    ChimeInAir,
    /// Double chime repeated until acknowledged.
    Repeat,
    /// Double chime repeated until acknowledged, in the air only.
    RepeatInAir,
    /// The simulator's own stall horn; the plugin adds nothing.
    Horn,
}

impl Aural {
    /// The tone that applies on the ground or in the air.
    pub fn effective(self, in_air: bool) -> Self {
        match self {
            Self::ChimeInAir if in_air => Self::Chime,
            Self::RepeatInAir if in_air => Self::Repeat,
            Self::ChimeInAir | Self::RepeatInAir => Self::None,
            other => other,
        }
    }
}

/// Every message, in table order.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
#[allow(missing_docs)]
pub enum Id {
    OilPress,
    OilTemp,
    Cht,
    Rpm,
    FuelLowLeft,
    FuelLowRight,
    FuelLowTotal,
    FuelImbalance,
    MBus1,
    MBus2,
    EssBus,
    CoLvlHigh,
    Stall,
    Spin,
    BrakeTemp,
    StartEngaged,
    Batt1,
    Alt1,
    Alt2,
    AvionicsOff,
    PitotHeatFail,
    PitotHeatReqd,
    FlapsOverspeed,
    TakeoffFlaps,
    StallWarnFail,
    ParkBrake,
    PfdFanFail,
    MfdFanFail,
    FlapsClimb,
    ApMiscompare,
    AltitudeSel,
    NoAdcModes,
    ApPfdAdc,
    ApPfdAhrs,
    RolMode,
    HdgMode,
    CourseSel,
}

/// Number of messages.
pub const COUNT: usize = 37;

impl Id {
    /// Every message, in table order.
    pub const ALL: [Id; COUNT] = [
        Id::OilPress,
        Id::OilTemp,
        Id::Cht,
        Id::Rpm,
        Id::FuelLowLeft,
        Id::FuelLowRight,
        Id::FuelLowTotal,
        Id::FuelImbalance,
        Id::MBus1,
        Id::MBus2,
        Id::EssBus,
        Id::CoLvlHigh,
        Id::Stall,
        Id::Spin,
        Id::BrakeTemp,
        Id::StartEngaged,
        Id::Batt1,
        Id::Alt1,
        Id::Alt2,
        Id::AvionicsOff,
        Id::PitotHeatFail,
        Id::PitotHeatReqd,
        Id::FlapsOverspeed,
        Id::TakeoffFlaps,
        Id::StallWarnFail,
        Id::ParkBrake,
        Id::PfdFanFail,
        Id::MfdFanFail,
        Id::FlapsClimb,
        Id::ApMiscompare,
        Id::AltitudeSel,
        Id::NoAdcModes,
        Id::ApPfdAdc,
        Id::ApPfdAhrs,
        Id::RolMode,
        Id::HdgMode,
        Id::CourseSel,
    ];

    /// Position in [`Id::ALL`] and [`TABLE`].
    pub fn index(self) -> usize {
        self as usize
    }

    /// The table row.
    pub fn spec(self) -> &'static Spec {
        &TABLE[self.index()]
    }
}

/// One row of the message table.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Spec {
    /// Message.
    pub id: Id,
    /// Text as the window shows it.
    pub text: &'static str,
    /// Levels the message can take, most urgent first.
    pub levels: &'static [Level],
    /// Tone for the warning level.
    pub warning_tone: Aural,
    /// Tone for the caution level.
    pub caution_tone: Aural,
    /// Whether the condition comes from the aircraft. False: practice fault
    /// only, because the simulator cannot produce the failure.
    pub measured: bool,
    /// The Alerts window's sentence, as the unit words it.
    pub help: &'static str,
    /// Where the level and trigger come from.
    pub source: &'static str,
}

impl Spec {
    /// Tone for a level. Advisories are silent.
    pub fn tone(&self, level: Level) -> Aural {
        match level {
            Level::Warning => self.warning_tone,
            Level::Caution => self.caution_tone,
            Level::Advisory => Aural::None,
        }
    }

    /// The level the message shows for a condition severity: the highest
    /// allowed level at or below it, else the lowest allowed one (ESS BUS
    /// has only a warning).
    pub fn allowed(&self, level: Level) -> Level {
        self.levels
            .iter()
            .copied()
            .find(|&allowed| allowed <= level)
            .unwrap_or(self.levels[self.levels.len() - 1])
    }

    /// Highest level the message can take.
    pub fn top(&self) -> Level {
        self.levels[0]
    }

    /// The Alerts window's sentence at a level. Only the fuel quantity
    /// warnings are worded differently from the same message's lower levels.
    pub fn sentence(&self, level: Level) -> &'static str {
        match (self.id, level) {
            (Id::FuelLowLeft, Level::Warning) => "Check left fuel tank level.",
            (Id::FuelLowRight, Level::Warning) => "Check right fuel tank level.",
            (Id::FuelLowTotal, Level::Warning) => "Check fuel tank levels.",
            _ => self.help,
        }
    }
}

use Aural::{Chime, ChimeInAir, Horn, Repeat, RepeatInAir};
use Level::{Advisory as A, Caution as C, Warning as W};

macro_rules! row {
    ($id:ident, $text:expr, [$($l:expr),+], $w:expr, $c:expr, $m:expr, $help:expr, $src:expr) => {
        Spec {
            id: Id::$id,
            text: $text,
            levels: &[$($l),+],
            warning_tone: $w,
            caution_tone: $c,
            measured: $m,
            help: $help,
            source: $src,
        }
    };
}

/// The message table, in [`Id`] order.
pub const TABLE: [Spec; COUNT] = [
    row!(
        OilPress,
        "OIL PRESS",
        [W, C],
        RepeatInAir,
        ChimeInAir,
        true,
        "Oil pressure is out of range.",
        "POH 2-9, 3-21, 3A-8"
    ),
    row!(
        OilTemp,
        "OIL TEMP",
        [W, C],
        Repeat,
        Chime,
        true,
        "Oil temperature is high.",
        "POH 2-9, 3-21, 3A-8"
    ),
    row!(
        Cht,
        "CHT",
        [W, C],
        Repeat,
        Chime,
        true,
        "Cylinder head temperature is high.",
        "POH 2-9, 3-22"
    ),
    row!(
        Rpm,
        "RPM",
        [W],
        Repeat,
        Aural::None,
        true,
        "Check engine RPM.",
        "POH 2-8, 3-23"
    ),
    row!(
        FuelLowLeft,
        "FUEL LOW LEFT",
        [W, C, A],
        Repeat,
        Chime,
        true,
        "Left fuel tank is nearly empty.",
        "POH 3-24, 7-43"
    ),
    row!(
        FuelLowRight,
        "FUEL LOW RIGHT",
        [W, C, A],
        Repeat,
        Chime,
        true,
        "Right fuel tank is nearly empty.",
        "POH 3-24, 7-43"
    ),
    row!(
        FuelLowTotal,
        "FUEL LOW TOTAL",
        [W, C],
        Repeat,
        Chime,
        true,
        "Total fuel quantity is low.",
        "POH 3-25, 3A-10"
    ),
    row!(
        FuelImbalance,
        "FUEL IMBALANCE",
        [W, C, A],
        Repeat,
        Aural::None,
        true,
        "Fuel quantity imbalance has been detected.",
        "POH 3-25, 3A-10/11"
    ),
    row!(
        MBus1,
        "M BUS 1",
        [W, C],
        Repeat,
        ChimeInAir,
        true,
        "Check main power bus 1 voltage.",
        "POH 2-11, 3-26, 3A-11"
    ),
    row!(
        MBus2,
        "M BUS 2",
        [W, C],
        Repeat,
        ChimeInAir,
        true,
        "Check main power bus 2 voltage.",
        "POH 2-11, 3-27, 3A-12"
    ),
    row!(
        EssBus,
        "ESS BUS",
        [W],
        RepeatInAir,
        Aural::None,
        true,
        "Check essential power bus voltage.",
        "POH 2-11, 3-28"
    ),
    row!(
        CoLvlHigh,
        "CO LVL HIGH",
        [W],
        Repeat,
        Aural::None,
        true,
        "Carbon monoxide level is too high.",
        "POH 3-29"
    ),
    row!(
        Stall,
        "STALL",
        [W],
        Horn,
        Aural::None,
        true,
        "Stall warning.",
        "POH 7 stall warning"
    ),
    row!(
        Spin,
        "SPIN SPIN SPIN",
        [W],
        Repeat,
        Aural::None,
        false,
        "Spin entry detected - initiate recovery.",
        "POH 3-32"
    ),
    row!(
        BrakeTemp,
        "BRAKE TEMP",
        [W, C],
        Repeat,
        Chime,
        true,
        "Brake temperature is high.",
        "POH 3-35, 3A-21"
    ),
    row!(
        StartEngaged,
        "START ENGAGED",
        [W, C],
        Repeat,
        Chime,
        true,
        "Starter is engaged.",
        "POH 3-35, 3A-9"
    ),
    row!(
        Batt1,
        "BATT 1",
        [C],
        Aural::None,
        ChimeInAir,
        true,
        "Check battery 1 current.",
        "POH 3A-12"
    ),
    row!(
        Alt1,
        "ALT 1",
        [C],
        Aural::None,
        ChimeInAir,
        true,
        "Check alternator 1 current.",
        "POH 3A-13"
    ),
    row!(
        Alt2,
        "ALT 2",
        [C],
        Aural::None,
        ChimeInAir,
        true,
        "Check alternator 2 current.",
        "POH 3A-14"
    ),
    row!(
        AvionicsOff,
        "AVIONICS OFF",
        [C],
        Aural::None,
        Chime,
        true,
        "Avionics master switch is off.",
        "POH 3A-14"
    ),
    row!(
        PitotHeatFail,
        "PITOT HEAT FAIL",
        [C],
        Aural::None,
        Chime,
        true,
        "Pitot heat failure.",
        "POH 3A-18"
    ),
    row!(
        PitotHeatReqd,
        "PITOT HEAT REQD",
        [C],
        Aural::None,
        ChimeInAir,
        true,
        "Pitot heat is required.",
        "POH 3A-18"
    ),
    row!(
        FlapsOverspeed,
        "FLAPS OVERSPEED",
        [C],
        Aural::None,
        Chime,
        true,
        "Flaps are extended beyond airspeed limitations.",
        "POH 2-6, 3A-19"
    ),
    row!(
        TakeoffFlaps,
        "TAKEOFF FLAPS",
        [C],
        Aural::None,
        Chime,
        true,
        "Flaps not in takeoff configuration.",
        "POH 3A-20"
    ),
    row!(
        StallWarnFail,
        "STALL WARN FAIL",
        [C],
        Aural::None,
        Chime,
        true,
        "Stall warning is inoperative.",
        "POH 7 stall warning"
    ),
    row!(
        ParkBrake,
        "PARK BRAKE",
        [C],
        Aural::None,
        Aural::None,
        true,
        "Parking brake is set.",
        "POH 3A-22"
    ),
    row!(
        PfdFanFail,
        "PFD FAN FAIL",
        [A],
        Aural::None,
        Aural::None,
        true,
        "PFD cooling fan is inoperative.",
        "POH 3A-15"
    ),
    row!(
        MfdFanFail,
        "MFD FAN FAIL",
        [A],
        Aural::None,
        Aural::None,
        true,
        "MFD cooling fan is inoperative.",
        "POH 3A-15"
    ),
    row!(
        FlapsClimb,
        "FLAPS CLIMB",
        [A],
        Aural::None,
        Aural::None,
        true,
        "Flaps not set for enroute climb.",
        "POH 3A-20"
    ),
    row!(
        ApMiscompare,
        "AP MISCOMPARE",
        [C],
        Aural::None,
        Chime,
        true,
        "Attitude disagreement. Autopilot unavailable.",
        "11934-S57 pp. 7-8 and Garmin 190-02183-03 p. 503"
    ),
    row!(
        AltitudeSel,
        "ALTITUDE SEL",
        [A],
        Aural::None,
        Aural::None,
        true,
        "Climbing away from selected altitude.",
        "11934-S57 p. 9 and Garmin 190-02183-03 p. 504"
    ),
    row!(
        NoAdcModes,
        "NO ADC MODES",
        [C],
        Aural::None,
        Chime,
        true,
        "Autopilot air data modes unavailable.",
        "11934-S57 p. 9 and Garmin 190-02183-03 p. 503"
    ),
    row!(
        ApPfdAdc,
        "AP/PFD DIF ADC",
        [C],
        Aural::None,
        Chime,
        true,
        "Autopilot and PFD using different ADCs.",
        "Garmin 190-02183-03 p. 503"
    ),
    row!(
        ApPfdAhrs,
        "AP/PFD DIF AHRS",
        [C],
        Aural::None,
        Chime,
        true,
        "Autopilot and PFD using different AHRSs.",
        "11934-S57 p. 9 and Garmin 190-02183-03 p. 503"
    ),
    row!(
        RolMode,
        "ROL MODE",
        [A],
        Aural::None,
        Aural::None,
        true,
        "Roll mode is active.",
        "Garmin 190-02183-03 pp. 398 and 504"
    ),
    row!(
        HdgMode,
        "HDG MODE",
        [A],
        Aural::None,
        Aural::None,
        true,
        "Heading mode active for extended period.",
        "Garmin 190-02183-03 pp. 399 and 504"
    ),
    row!(
        CourseSel,
        "COURSE SEL",
        [A],
        Aural::None,
        Aural::None,
        true,
        "Current track will not intercept selected course.",
        "11934-S57 p. 10 and Garmin 190-02183-03 p. 504"
    ),
];

/// Seconds of climb with flaps out before FLAPS CLIMB. Estimate: about the
/// time to the usual flap retraction height after a normal takeoff.
pub const CLIMB_FLAPS_S: f64 = 60.0;
/// Engine speed treated as takeoff or climb power. Estimate.
pub const POWER_RPM: f64 = 2500.0;
/// Seconds between repeated warning chimes. Estimate.
pub const REPEAT_S: f64 = 2.5;
/// Length of one double chime, seconds. Tones never overlap.
pub const CHIME_S: f64 = 1.0;
/// Messages present this soon after the displays get power count as seen: no
/// flashing and no tone. The unit does this at power-up; the time is an
/// estimate that covers the models' first samples.
pub const POWER_UP_S: f64 = 0.5;

/// Vertical guidance relative to the selected altitude.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Deviation {
    /// Positive VS with a target below the aircraft.
    Climb,
    /// Negative VS with a target above the aircraft.
    Descent,
}

/// One frame of measured conditions. Severity numbers are 0 off,
/// 1 advisory, 2 caution, 3 warning; NaN marks a lost sensor.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sample {
    /// At least one display can show the window. Off clears everything.
    pub powered: bool,
    /// Airborne.
    pub in_air: bool,
    /// Oil pressure severity from [`crate::alerts::oil_level`].
    pub oil: f64,
    /// Oil temperature, F.
    pub oil_f: f64,
    /// Hottest cylinder head, F.
    pub cht_f: f64,
    /// RPM severity from the engine page timers.
    pub rpm: f64,
    /// Severity per tank, left and right.
    pub fuel_side: [f64; 2],
    /// Total fuel severity.
    pub fuel_total: f64,
    /// Fuel imbalance severity.
    pub imbalance: f64,
    /// Severity for main bus 1, main bus 2 and the essential bus.
    pub bus: [f64; 3],
    /// Carbon monoxide severity.
    pub co: f64,
    /// Simulator stall warning, 1 on.
    pub stall: f64,
    /// Brake temperature severity.
    pub brake: f64,
    /// Starter severity.
    pub starter: f64,
    /// Battery 1 severity.
    pub batt: f64,
    /// Alternator severities.
    pub alt: [f64; 2],
    /// Avionics master switch: 1 on, 0 off.
    pub avionics: f64,
    /// Pitot heat fail severity.
    pub heat_fail: f64,
    /// Pitot heat required severity.
    pub heat_reqd: f64,
    /// Flap overspeed severity.
    pub overspeed: f64,
    /// Pressure switch powered and healthy (1), or unavailable (0).
    pub stall_available: f64,
    /// Parking brake severity.
    pub park: f64,
    /// Cooling fans powered, PFD then MFD: 1 yes, 0 no.
    pub fan: [f64; 2],
    /// Receiver, data path, radio and transponder indications.
    pub faults: Faults,
    /// Displays powered, PFD then MFD.
    pub display: [bool; 2],
    /// Engine speed, RPM.
    pub engine_rpm: f64,
    /// Flap position, percent.
    pub flap_pct: f64,
    /// Two valid attitude sources disagree in pitch or bank.
    pub ap_miscompare: bool,
    /// A coupled vertical-speed command directed away from the altitude bug.
    pub deviation: Option<Deviation>,
    /// The coupled autopilot has lost its air data input and reverted to PIT.
    pub no_adc_modes: bool,
    /// Live sources differ between the AP and PFD, ADC then AHRS.
    pub ap_pfd: [bool; 2],
    /// An unchanged selection has reached the reminder threshold.
    pub lateral_reminder: Option<Mode>,
    /// Track will miss the armed course in ROL.
    pub course_missed: bool,
    /// Vertical speed, feet per minute.
    pub fpm: f64,
}

impl Default for Sample {
    fn default() -> Self {
        let nan = f64::NAN;
        Self {
            powered: true,
            in_air: false,
            oil: 0.0,
            oil_f: nan,
            cht_f: nan,
            rpm: 0.0,
            fuel_side: [0.0; 2],
            fuel_total: 0.0,
            imbalance: 0.0,
            bus: [0.0; 3],
            co: 0.0,
            stall: 0.0,
            brake: 0.0,
            starter: 0.0,
            batt: 0.0,
            alt: [0.0; 2],
            avionics: 1.0,
            heat_fail: 0.0,
            heat_reqd: 0.0,
            overspeed: 0.0,
            stall_available: 1.0,
            park: 0.0,
            fan: [1.0; 2],
            faults: Faults::default(),
            display: [true; 2],
            engine_rpm: nan,
            flap_pct: nan,
            ap_miscompare: false,
            deviation: None,
            no_adc_modes: false,
            ap_pfd: [false; 2],
            lateral_reminder: None,
            course_missed: false,
            fpm: nan,
        }
    }
}

/// A message in the list.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Entry {
    /// Message.
    pub id: Id,
    /// Current level.
    pub level: Level,
    /// Order of appearance; larger is newer.
    pub seq: u32,
    /// Acknowledged by the pilot.
    pub acked: bool,
    /// Direction of the ALTITUDE SEL message in the Alerts window.
    descent: bool,
}

impl Entry {
    /// Text as shown.
    pub fn text(&self) -> &'static str {
        self.id.spec().text
    }

    /// The Alerts window's sentence for this message at its level.
    pub fn sentence(&self) -> &'static str {
        if self.id == Id::AltitudeSel && self.descent {
            "Descending away from selected altitude."
        } else {
            self.id.spec().sentence(self.level)
        }
    }
}

/// What a press of the ALERTS softkey did.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Press {
    /// Acknowledged every unacknowledged message of this level. The Alerts
    /// window is open after it.
    Acknowledged(Level),
    /// Acknowledged system messages without a CAS annunciation.
    Messages,
    /// Opened or closed the Alerts window.
    Window(bool),
}

/// Severity from a single measurement: NaN and non-positive are off.
fn severity(value: f64) -> Option<Level> {
    if value.is_finite() {
        Level::from_severity(value)
    } else {
        None
    }
}

/// Crew alerting state.
#[derive(Clone, Debug, PartialEq)]
pub struct Cas {
    entries: Vec<Entry>,
    seq: u32,
    /// Practice level per message, 0 off; shown like a real condition.
    pub practice: [u8; COUNT],
    climb_s: f64,
    flash_s: f64,
    cool_s: f64,
    repeat_s: f64,
    pending: bool,
    /// Time the displays have had power, up to [`POWER_UP_S`].
    up_s: f64,
    messages: Vec<Notice>,
    lists: [List; 2],
    /// Double chimes started since the flight began.
    pub chimes: u64,
}

impl Default for Cas {
    fn default() -> Self {
        Self {
            entries: Vec::with_capacity(COUNT),
            seq: 0,
            practice: [0; COUNT],
            climb_s: 0.0,
            flash_s: 0.0,
            cool_s: 0.0,
            repeat_s: 0.0,
            pending: false,
            up_s: 0.0,
            messages: Vec::with_capacity(Message::ALL.len()),
            lists: Default::default(),
            chimes: 0,
        }
    }
}

impl Cas {
    /// Level of every message for this sample, before practice faults.
    /// Advances the timers this layer owns.
    pub fn evaluate(&mut self, seconds: f64, s: &Sample) -> [Option<Level>; COUNT] {
        let mut out = [None; COUNT];
        let mut set = |id: Id, level: Option<Level>| {
            out[id.index()] = level.map(|l| id.spec().allowed(l));
        };
        set(Id::OilPress, severity(s.oil));
        set(
            Id::OilTemp,
            (limits::oil_temp(s.oil_f) == Band::Red).then_some(Level::Warning),
        );
        set(
            Id::Cht,
            match limits::cht(s.cht_f) {
                Band::Red => Some(Level::Warning),
                Band::Yellow => Some(Level::Caution),
                _ => None,
            },
        );
        set(Id::Rpm, severity(s.rpm));
        set(Id::FuelLowLeft, severity(s.fuel_side[0]));
        set(Id::FuelLowRight, severity(s.fuel_side[1]));
        set(Id::FuelLowTotal, severity(s.fuel_total));
        set(Id::FuelImbalance, severity(s.imbalance));
        set(Id::MBus1, severity(s.bus[0]));
        set(Id::MBus2, severity(s.bus[1]));
        set(Id::EssBus, severity(s.bus[2]));
        set(Id::CoLvlHigh, severity(s.co));
        set(
            Id::Stall,
            (s.in_air && s.stall_available == 1.0 && s.stall >= 0.5).then_some(Level::Warning),
        );
        set(Id::BrakeTemp, severity(s.brake));
        set(Id::StartEngaged, severity(s.starter));
        set(Id::Batt1, severity(s.batt));
        set(Id::Alt1, severity(s.alt[0]));
        set(Id::Alt2, severity(s.alt[1]));
        set(
            Id::AvionicsOff,
            (s.avionics == 0.0).then_some(Level::Caution),
        );
        set(Id::PitotHeatFail, severity(s.heat_fail));
        set(Id::PitotHeatReqd, severity(s.heat_reqd));
        set(Id::FlapsOverspeed, severity(s.overspeed));
        // Takeoff power on the ground and flaps away from 50%. The power
        // threshold is an estimate.
        set(
            Id::TakeoffFlaps,
            (!s.in_air && s.engine_rpm >= POWER_RPM && (s.flap_pct - 50.0).abs() > 5.0)
                .then_some(Level::Caution),
        );
        set(
            Id::StallWarnFail,
            (s.stall_available == 0.0).then_some(Level::Caution),
        );
        set(Id::ParkBrake, severity(s.park));
        set(
            Id::PfdFanFail,
            (s.display[0] && s.fan[0] == 0.0).then_some(Level::Advisory),
        );
        set(
            Id::MfdFanFail,
            (s.display[1] && s.fan[1] == 0.0).then_some(Level::Advisory),
        );
        // Climbing at climb power with flaps still out for a while. All
        // three thresholds are estimates.
        let climbing = s.in_air && s.flap_pct > 5.0 && s.engine_rpm >= POWER_RPM && s.fpm > 300.0;
        self.climb_s = if climbing {
            min(self.climb_s + seconds, CLIMB_FLAPS_S)
        } else {
            0.0
        };
        set(
            Id::FlapsClimb,
            (self.climb_s >= CLIMB_FLAPS_S - 1.0e-6).then_some(Level::Advisory),
        );
        set(Id::ApMiscompare, s.ap_miscompare.then_some(Level::Caution));
        set(Id::AltitudeSel, s.deviation.map(|_| Level::Advisory));
        set(Id::NoAdcModes, s.no_adc_modes.then_some(Level::Caution));
        set(Id::ApPfdAdc, s.ap_pfd[0].then_some(Level::Caution));
        set(Id::ApPfdAhrs, s.ap_pfd[1].then_some(Level::Caution));
        set(Id::CourseSel, s.course_missed.then_some(Level::Advisory));
        if let Some(mode) = s.lateral_reminder {
            set(
                match mode {
                    Mode::Roll => Id::RolMode,
                    Mode::Heading => Id::HdgMode,
                },
                Some(Level::Advisory),
            );
        }
        out
    }

    /// Advance by `seconds`. Returns true when a double chime should start
    /// now.
    pub fn update(&mut self, seconds: f64, s: &Sample) -> bool {
        let seconds = max(seconds, 0.0);
        self.flash_s = (self.flash_s + seconds) % 1.0;
        let mut levels = self.evaluate(seconds, s);
        for id in Id::ALL {
            let practice = Level::from_severity(f64::from(self.practice[id.index()]));
            let practice = practice.map(|l| id.spec().allowed(l));
            levels[id.index()] = max(levels[id.index()], practice);
        }
        if !s.powered {
            levels = [None; COUNT];
        }
        let starting = self.up_s < POWER_UP_S;
        self.up_s = if s.powered {
            min(self.up_s + seconds, POWER_UP_S)
        } else {
            0.0
        };
        // A message that drops to a lower level moves to the top of its new
        // group and needs no new acknowledgement. One that rises leaves the
        // list with the cleared ones and comes back as a new message.
        let descent = s.deviation == Some(Deviation::Descent);
        for e in &mut self.entries {
            if e.id == Id::AltitudeSel {
                e.descent = descent;
            }
            if let Some(level) = levels[e.id.index()]
                && level < e.level
            {
                self.seq += 1;
                e.level = level;
                e.seq = self.seq;
            }
        }
        self.entries
            .retain(|e| levels[e.id.index()] == Some(e.level));
        let mut chime = false;
        for id in Id::ALL {
            let Some(level) = levels[id.index()] else {
                continue;
            };
            if self.entries.iter().any(|e| e.id == id) {
                continue;
            }
            self.seq += 1;
            self.entries.push(Entry {
                id,
                level,
                seq: self.seq,
                acked: starting,
                descent: id == Id::AltitudeSel && descent,
            });
            chime |= !starting
                && matches!(
                    id.spec().tone(level).effective(s.in_air),
                    Aural::Chime | Aural::Repeat
                );
        }
        self.update_messages(s.powered, starting, s.faults);
        self.sort();
        let repeating = self
            .entries
            .iter()
            .any(|e| !e.acked && e.id.spec().tone(e.level).effective(s.in_air) == Aural::Repeat);
        self.cool_s = max(self.cool_s - seconds, 0.0);
        if repeating {
            self.repeat_s -= seconds;
            chime |= self.repeat_s <= 1.0e-9;
        } else {
            self.repeat_s = 0.0;
        }
        if !s.powered {
            self.pending = false;
            return false;
        }
        self.pending |= chime;
        if self.pending && self.cool_s <= 1.0e-9 {
            self.pending = false;
            self.cool_s = CHIME_S;
            self.repeat_s = REPEAT_S;
            self.chimes += 1;
            return true;
        }
        false
    }

    /// Share the existing sound channel with the optional annunciator
    /// test. A real alert always gets the next free slot. The test
    /// never acknowledges an entry, creates one or resets its repeat.
    pub fn reserve_test_chime(&mut self) -> bool {
        if self.pending || self.cool_s > 1.0e-9 || self.pending_level() == Some(Level::Warning) {
            return false;
        }
        self.cool_s = CHIME_S;
        true
    }

    fn sort(&mut self) {
        self.entries.sort_by(|a, b| {
            a.acked
                .cmp(&b.acked)
                .then(b.level.cmp(&a.level))
                .then(b.seq.cmp(&a.seq))
        });
    }

    /// The list as shown, top line first: unacknowledged messages, then
    /// acknowledged ones; each part by level, newest first.
    pub fn lines(&self) -> &[Entry] {
        &self.entries
    }

    /// Number of unacknowledged lines, which all sit above the divider.
    pub fn unacked(&self) -> usize {
        self.entries.iter().filter(|e| !e.acked).count()
    }

    /// Number of lines at a level.
    pub fn count(&self, level: Level) -> usize {
        self.entries.iter().filter(|e| e.level == level).count()
    }

    /// Most urgent unacknowledged level.
    pub fn pending_level(&self) -> Option<Level> {
        self.entries
            .iter()
            .filter(|e| !e.acked)
            .map(|e| e.level)
            .max()
    }

    /// Whether flashing items are in their bright phase.
    pub fn flash_on(&self) -> bool {
        self.flash_s < 0.5
    }

    /// The ALERTS softkey label, its level when it annunciates, and whether
    /// the label is lit now. With every message seen it stays lit while any
    /// is listed.
    pub fn softkey(&self) -> (&'static str, Option<Level>, bool) {
        match self.pending_level() {
            Some(level) => (level.word(), Some(level), self.flash_on()),
            None if self.message_pending() => ("MESSAGE", None, self.flash_on()),
            None => ("ALERTS", None, self.has_alerts()),
        }
    }

    /// Toggle the practice fault for a message at its highest level.
    pub fn toggle_practice(&mut self, id: Id) {
        let slot = &mut self.practice[id.index()];
        *slot = if *slot == 0 { id.spec().top() as u8 } else { 0 };
    }

    /// Forget the list, the timers and the practice faults. The chime count
    /// stays so cards can compare counts across resets.
    pub fn clear(&mut self) {
        let chimes = self.chimes;
        *self = Self {
            chimes,
            ..Self::default()
        };
    }
}

#[cfg(test)]
mod tests;
