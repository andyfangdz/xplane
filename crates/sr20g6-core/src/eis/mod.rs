//! Engine indication system: page selection, startup prompt, colours and the
//! lean assist peak estimator.

pub mod data;
pub mod limits;

use crate::book::Cruise;
use crate::num::{clamp, max};

/// Which engine display the X1000 is showing.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
pub enum View {
    /// The stock display, not drawn over.
    #[default]
    Stock,
    /// The compact engine strip beside the map.
    Compact,
    /// The full-screen engine page.
    Engine,
    /// The reversionary engine strip.
    BackupStrip,
    /// The percent power field at the top of the pilot's normal display.
    Power,
}

/// True when the display has power and no failure.
pub fn powered(volts: f64, efis_fault: i32, screen_fault: i32) -> bool {
    volts > 12.0 && efis_fault != 6 && screen_fault != 6
}

/// The engine display for the current page.
pub fn layout(mode: i32, overlay: i32, title: &str, backup: bool, pilot: bool) -> View {
    // X1000 startup displays can differ. The PFD can already be in
    // reversion while the MFD still shows its database confirmation.
    if overlay != 0 {
        return View::Stock;
    }
    if backup {
        return View::BackupStrip;
    }
    // The simulator fills the pilot display's percent power field with shaft
    // power over its own power limit, which the engine deck trims in flight.
    // The field is drawn over so that it agrees with the engine pages.
    if pilot {
        return View::Power;
    }
    if title.is_empty() {
        return View::Stock;
    }
    let full = title == "ENGINE" || title == "EIS - ENGINE";
    // Reject mixed samples during a page transition.
    if mode == 3 && full {
        return View::Engine;
    }
    if mode == 0 && !full && !title.starts_with("EIS") {
        return View::Compact;
    }
    View::Stock
}

/// Progress of the one-shot startup prompt.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
pub enum Phase {
    /// No decision yet.
    #[default]
    Initial,
    /// A cold and dark start on the ground.
    Cold,
    /// Waiting for the database confirmation to clear.
    Database,
    /// The prompt has been given.
    Done,
    /// The flight started hot or airborne. No prompt.
    Excluded,
}

/// A new flight can reuse an already loaded aircraft. Watch for a reset
/// of the flight clock even after a previous prompt or a running start.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Startup {
    /// Current phase.
    pub phase: Phase,
    /// Flight time of the previous frame, seconds.
    pub previous: f64,
    /// Flight time when the current condition began, or -1.
    pub since: f64,
}

impl Default for Startup {
    fn default() -> Self {
        Self {
            phase: Phase::Initial,
            previous: -1.0,
            since: -1.0,
        }
    }
}

impl Startup {
    /// Note the flight time. True while a prompt can still be given.
    pub fn advance(&mut self, seconds: f64) -> bool {
        if !seconds.is_finite() || seconds < 0.0 {
            return false;
        }
        if seconds + 0.1 < self.previous {
            *self = Self::default();
        }
        self.previous = seconds;
        self.phase != Phase::Done && self.phase != Phase::Excluded
    }

    /// True exactly once, when the prompt should be shown.
    pub fn prompt(
        &mut self,
        cold: bool,
        firing: bool,
        grounded: bool,
        overlay: i32,
        view: View,
        nav_ready: bool,
    ) -> bool {
        if self.phase == Phase::Done || self.phase == Phase::Excluded {
            return false;
        }
        // Ground contact, engine rotation and switch positions need not
        // belong to the new aircraft on the very first physics frame.
        if cold && grounded && !firing && self.phase == Phase::Initial {
            self.phase = Phase::Cold;
        }
        let hot = self.phase == Phase::Initial && (firing || (view == View::Compact && nav_ready));
        if hot || (!grounded && self.phase != Phase::Initial) {
            if self.since < 0.0 {
                self.since = self.previous;
            }
            if self.previous - self.since >= 1.0 {
                self.phase = Phase::Excluded;
            }
            return false;
        }
        if self.phase == Phase::Cold && overlay == -1 {
            self.phase = Phase::Database;
        }
        if self.phase != Phase::Database || overlay != 0 || view != View::Compact || !nav_ready {
            self.since = -1.0;
            return false;
        }
        // Never spend the one-shot on a blank title or on transitional
        // combined flight instruments immediately after database ENT.
        if self.since < 0.0 {
            self.since = self.previous;
        }
        if self.previous - self.since < 0.25 {
            return false;
        }
        self.phase = Phase::Done;
        true
    }
}

/// Target fuel flow for the cruise row, or 0 when none applies.
#[allow(clippy::manual_range_contains)]
pub fn target(firing: bool, measured: f64, row: &Cruise) -> f64 {
    if firing
        && measured >= 40.0
        && measured < 75.0
        && row.valid
        && row.flow_valid
        && row.power_pct <= 75.0
    {
        return row.gph;
    }
    0.0
}

/// Panel graphics colour, packed ABGR.
pub type Ink = u32;
/// White.
pub const WHITE: Ink = 0xffffffff;
/// Green.
pub const GREEN: Ink = 0xff00a000;
/// Yellow.
pub const YELLOW: Ink = 0xff00ffff;
/// Red.
pub const RED: Ink = 0xff0000ff;
/// Cyan.
pub const CYAN: Ink = 0xffffff00;
/// Gray.
pub const GRAY: Ink = 0xffffffff;
/// Black.
pub const BLACK: Ink = 0xff000000;
/// Engine strip background.
pub const STRIP: Ink = 0xff202020;

/// Colour of a fuel message for its alert level.
pub fn fuel_ink(level: f64) -> Ink {
    if level == 3.0 {
        RED
    } else if level == 2.0 {
        YELLOW
    } else {
        WHITE
    }
}

/// Groundspeed, or NaN without a GPS solution.
///
/// Endurance is a fuel/flow calculation. Only distance and efficiency
/// require groundspeed. A missing GPS solution must not look like 0 kt.
pub fn valid_speed(sources: i32, knots: f64) -> f64 {
    if sources > 0 && sources <= 3 && knots.is_finite() && knots >= 0.0 {
        knots
    } else {
        f64::NAN
    }
}

/// Colour of a cylinder head or exhaust gas temperature.
#[allow(clippy::manual_range_contains)]
pub fn thermal_ink(is_cht: bool, f: f64) -> Ink {
    if !is_cht {
        return if f >= 1000.0 && f <= 1600.0 {
            GREEN
        } else {
            WHITE
        };
    }
    if f > 465.0 {
        return RED;
    }
    if f >= 435.0 {
        return YELLOW;
    }
    if f >= 240.0 { GREEN } else { WHITE }
}

/// Position of `v` between `lo` and `hi`, held between 0 and 1.
pub fn fraction(v: f64, lo: f64, hi: f64) -> f32 {
    clamp((v - lo) / (hi - lo), 0.0, 1.0) as f32
}

/// Lean assist peak estimator.
///
/// Garmin 190-02183-03 Rev A, Fig 3-18. The peak estimator is local to
/// these gauges. Only a measured mixture AND flow reduction arms detection.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Assist {
    /// Lean assist is active.
    pub on: bool,
    /// Each cylinder has passed its peak.
    pub found: [bool; 4],
    /// First cylinder to peak, or -1.
    pub first: i32,
    /// Last cylinder to peak, or -1.
    pub last: i32,
    /// Number of cylinders that have peaked.
    pub count: i32,
    /// Highest temperature seen on each cylinder.
    pub high: [f64; 4],
    /// Mixture ratio when armed.
    pub initial_mix: f64,
    /// Fuel flow when armed.
    pub initial_flow: f64,
}

impl Default for Assist {
    fn default() -> Self {
        Self {
            on: false,
            found: [false; 4],
            first: -1,
            last: -1,
            count: 0,
            high: [0.0; 4],
            initial_mix: 0.0,
            initial_flow: 0.0,
        }
    }
}

impl Assist {
    /// Start a new search from the current temperatures.
    pub fn arm(&mut self, temperatures: &[f64; 4], mix_ratio: f64, flow: f64) {
        *self = Self::default();
        self.on = true;
        self.initial_mix = mix_ratio;
        self.initial_flow = flow;
        self.high = *temperatures;
    }

    /// Add one frame of temperatures.
    #[allow(clippy::needless_range_loop)]
    pub fn sample(&mut self, temperatures: &[f64; 4], mix_ratio: f64, flow: f64) {
        if !self.on {
            return;
        }
        let leaning = self.initial_mix - mix_ratio >= 0.005 && self.initial_flow - flow >= 0.05;
        if !leaning && self.count == 0 {
            let (mix, initial_flow) = (self.initial_mix, self.initial_flow);
            self.arm(temperatures, mix, initial_flow);
            return;
        }
        let mut detected = 0;
        let mut cylinder = -1;
        for i in 0..4 {
            if self.found[i] {
                continue;
            }
            self.high[i] = max(self.high[i], temperatures[i]);
            if leaning && self.high[i] - temperatures[i] >= 5.0 {
                self.found[i] = true;
                detected += 1;
                cylinder = i as i32;
            }
        }
        // A single observation cannot order two or more simultaneous
        // crossings. Keep their measured peaks but omit ambiguous labels.
        if detected == 1 && self.count == 0 {
            self.first = cylinder;
        }
        self.count += detected;
        if detected == 1 && self.count == 4 {
            self.last = cylinder;
        }
    }
}

#[cfg(test)]
mod tests;
