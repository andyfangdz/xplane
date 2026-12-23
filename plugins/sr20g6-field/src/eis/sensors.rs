//! Independent PFD sources and the indications available for comparisons.
//! The SENSOR softkeys share a row but select air data and attitude separately.
use crate::sim::{Ref, Sim};
use sr20g6_core::eis::sensors::{Comparison, Readings};

/// Zero-based receiver indices. Use one-based labels at the display boundary.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Selection {
    pub adc: usize,
    pub ahrs: usize,
}

impl Selection {
    /// Called only for a key on the X1000's native SENSOR row.
    pub fn press(&mut self, key: i32) {
        match key {
            3 | 4 => self.adc = (key - 3) as usize,
            6 | 7 => self.ahrs = (key - 6) as usize,
            _ => {}
        }
    }
}

/// X-Plane gauge indications are already corrected to local baro. Comparing
/// the two altitudes with different settings could give a spurious split.
#[derive(Clone, Debug)]
pub struct Sensors {
    /// PFD and MFD in display backup keep independent source selections.
    pub selected: [Selection; 2],
    pub comparison: Comparison,
    pub air: [bool; 2],
    pub attitude: [bool; 2],
    pub oat: [bool; 2],
    ahrs_fault: [Ref; 2],
    mag_fault: Ref,
    gyro: Ref,
    spin: Ref,
    vr: Ref,
    pilot_page: Ref,
    flags: [i32; 2],
    /// One second of valid, independent solutions before loss of unit 1.
    pub dual_seconds: f64,
    /// Number of automatic AHRS2 selections requested on this flight.
    pub transfers: u32,
    baro2: Ref,
    ias: [Ref; 2],
    alt: [Ref; 2],
    hdg: [Ref; 2],
    pitch: [Ref; 2],
    roll: [Ref; 2],
    ready: bool,
}

impl Default for Sensors {
    fn default() -> Self {
        Self {
            selected: [Selection::default(); 2],
            comparison: Comparison::default(),
            air: [false; 2],
            attitude: [false; 2],
            oat: [false; 2],
            ahrs_fault: [
                Ref::new("sim/operation/failures/rel_g_arthorz"),
                Ref::new("sim/operation/failures/rel_g_arthorz_2"),
            ],
            mag_fault: Ref::new("sim/operation/failures/rel_g_magmtr"),
            gyro: Ref::new("sim/cockpit/gyros/gyr_flag"),
            spin: Ref::new("sim/cockpit/gyros/gyr_spin"),
            vr: Ref::new("sim/graphics/VR/enabled"),
            pilot_page: Ref::new("sim/cockpit/g1000/g1000_n1_page"),
            flags: [-1; 2],
            dual_seconds: 0.0,
            transfers: 0,
            baro2: Ref::new("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_copilot"),
            ias: [
                Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_copilot"),
            ],
            alt: [
                Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_copilot"),
            ],
            hdg: [
                Ref::new("sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_copilot"),
            ],
            pitch: [
                Ref::new("sim/cockpit2/gauges/indicators/pitch_AHARS_deg_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/pitch_AHARS_deg_copilot"),
            ],
            roll: [
                Ref::new("sim/cockpit2/gauges/indicators/roll_AHARS_deg_pilot"),
                Ref::new("sim/cockpit2/gauges/indicators/roll_AHARS_deg_copilot"),
            ],
            ready: false,
        }
    }
}

impl Sensors {
    /// Keep the EIS even when a host lacks the comparison inputs.
    pub fn bind(&mut self, sim: &dyn Sim) {
        self.ready = true;
        // Additional guards for the native key sequence. Missing these
        // must disable transfer without suppressing the comparisons.
        self.spin.bind(sim);
        self.vr.bind(sim);
        self.pilot_page.bind(sim);
        for pair in [
            &mut self.ahrs_fault,
            &mut self.ias,
            &mut self.alt,
            &mut self.hdg,
            &mut self.pitch,
            &mut self.roll,
        ] {
            for r in pair {
                self.ready &= r.bind(sim);
            }
        }
        for r in [&mut self.mag_fault, &mut self.gyro, &mut self.baro2] {
            self.ready &= r.bind(sim);
        }
    }

    pub fn reset(&mut self) {
        self.selected = [Selection::default(); 2];
        self.dual_seconds = 0.0;
        self.transfers = 0;
        self.flags = [-1; 2];
        self.oat = [false; 2];
        self.comparison = Comparison::default();
        self.air = [false; 2];
        self.attitude = [false; 2];
    }

    /// Pitch and bank from one aligned display source. Discard unusable
    /// readings instead of substituting the aircraft's true attitude.
    pub(crate) fn attitude_deg(&self, sim: &dyn Sim, i: usize) -> Option<(f32, f32)> {
        let mut spin = [0.0; 2];
        if !self.ready
            || !self.spin.bound()
            || !self.attitude[i]
            || self.flags[i] != 0
            || sim.get_vf(self.spin.handle, 0, &mut spin) != 2
            || !(0.97..=1.01).contains(&spin[i])
        {
            return None;
        }
        let pitch = self.pitch[i].scalar(sim);
        let bank = self.roll[i].scalar(sim);
        (pitch.abs() <= 90. && bank.abs() <= 180.).then_some((pitch, bank))
    }

    /// For the AFCS power-up check, both data types must be healthy on
    /// one unit. A live ADC alone must not mask an unaligned horizon.
    pub(crate) fn aligned_pair(&self, sim: &dyn Sim) -> bool {
        let mut spin = [0.0; 2];
        self.ready
            && self.spin.bound()
            && sim.get_vf(self.spin.handle, 0, &mut spin) == 2
            && (0..2).any(|i| {
                self.attitude[i]
                    && self.air[i]
                    && self.flags[i] == 0
                    && (0.97..=1.01).contains(&spin[i])
            })
    }

    /// Only allow one attempt, on the transition from two aligned units
    /// to a complete primary loss. Never queue a transfer for later.
    pub fn primary_lost(&mut self, sim: &dyn Sim, dt: f64, quiet: bool) -> bool {
        let armed = self.dual_seconds >= 1.0;
        let mut spin = [0.0; 2];
        let usable = quiet
            && self.ready
            && self.selected[0].ahrs == 0
            && self.vr.bound()
            && self.vr.integer(sim) == 0
            && self.mag_fault.integer(sim) == 0
            && self.flags[1] == 0
            && self.attitude[1]
            && self.air[1]
            && self.ahrs_fault[1].integer(sim) == 0
            && self.spin.bound()
            && sim.get_vf(self.spin.handle, 0, &mut spin) == 2
            && (0.97..=1.01).contains(&spin[1]);
        if usable
            && self.air[0]
            && self.attitude[0]
            && self.flags[0] == 0
            && (0.97..=1.01).contains(&spin[0])
            && self.ahrs_fault[0].integer(sim) == 0
        {
            self.dual_seconds = (self.dual_seconds + dt).min(1.0);
            return false;
        }
        self.dual_seconds = 0.0;
        if !armed
            || !usable
            || self.attitude[0]
            || self.air[0]
            || self.ahrs_fault[0].integer(sim) != 6
        {
            return false;
        }
        // No softkey action on a startup, invalid or unknown PFD page.
        let mut title = [0_u8; 64];
        self.pilot_page.bound()
            && sim.get_b(self.pilot_page.handle, 0, &mut title) > 0
            && title.starts_with(b"PFD - PFD\0")
    }

    pub fn sample(
        &mut self,
        sim: &dyn Sim,
        feeds: [bool; 2],
        adc: [Ref; 2],
        oat: [Ref; 2],
        baro1: f64,
    ) {
        for (i, powered) in feeds.into_iter().enumerate() {
            self.air[i] = powered && adc[i].integer(sim) != 6;
            self.oat[i] = self.air[i] && oat[i].integer(sim) != 6;
            self.attitude[i] =
                powered && self.ahrs_fault[i].bound() && self.ahrs_fault[i].integer(sim) != 6;
        }
        if !self.ready {
            self.comparison = Comparison::default();
            return;
        }
        self.flags = [-1; 2];
        let aligned = sim.get_vi(self.gyro.handle, 0, &mut self.flags) == 2 && self.flags == [0; 2];
        let baro2 = f64::from(self.baro2.scalar(sim));
        let same_baro = (baro1 - baro2).abs() < 0.005;
        let pair = |refs: [Ref; 2]| refs.map(|r| f64::from(r.scalar(sim)));
        self.comparison = Readings {
            ias: pair(self.ias),
            alt: pair(self.alt),
            hdg: pair(self.hdg),
            pitch: pair(self.pitch),
            roll: pair(self.roll),
        }
        .compare(
            self.air,
            self.attitude,
            self.mag_fault.integer(sim) != 6,
            aligned,
            same_baro,
        );
    }
}
