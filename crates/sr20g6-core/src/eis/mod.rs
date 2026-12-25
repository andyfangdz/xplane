//! Engine indication system: page selection, startup prompt, colours and the
//! lean assist peak estimator.

pub mod arrival;
pub mod climb;
pub mod data;
pub mod exhaust;
pub mod ground;
pub mod indication;
pub mod limits;
pub mod sensors;

use crate::book::Cruise;
use crate::num::clamp;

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
    // Negative overlays are those startup pages. The pilot display's windows
    // (alerts, timer, nearest, flight plan and so on) open in its lower right
    // corner, clear of everything drawn there for the pilot.
    // In reversion an MFD explicitly titled PFD also uses those lower
    // windows. A mixed page during startup or reversion remains stock.
    let backup_pfd = backup && title == "PFD - PFD";
    if overlay < 0 || (overlay != 0 && !pilot && !backup_pfd) {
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

/// Percent power from which the target fuel flow shows. The handbook only says
/// that it goes at low power. Garmin's trainer shows none at 53 and one at 57.
const TARGET_FROM: f64 = 55.0;

/// Target fuel flow for the cruise row, or 0 when none applies.
#[allow(clippy::manual_range_contains)]
pub fn target(firing: bool, measured: f64, row: &Cruise) -> f64 {
    if firing
        && measured >= TARGET_FROM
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
/// Garmin 190-02183-03 Rev A, Fig 3-18, and the Cirrus Perspective pilot's
/// guide, 3.3: the first cylinder to peak is marked "1st" and its present
/// temperature is shown as a deviation from its peak; each later peak is
/// marked on its bar and the last one "Last". The estimator is local to these
/// gauges. Only a measured mixture AND flow reduction arms detection.
///
/// A peak is the highest temperature a cylinder reached while the pilot
/// leaned. It is confirmed only once the cylinder has stayed at least
/// [`PEAK_DIP_F`] below it for [`PEAK_SETTLE_S`] without a break, so a
/// one-sample dip from probe noise or a lever jiggle marks nothing. The
/// order of peaks is the order of the peak times, not of the confirmations,
/// so two cylinders confirmed in one sample are still ordered.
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
    /// Seconds since the search was armed.
    pub clock: f64,
    /// When each cylinder reached its highest temperature, s.
    pub peak_at: [f64; 4],
    /// Seconds each cylinder has stayed below its peak by the dip.
    pub below_s: [f64; 4],
    /// Ignore a return toward rich after a completed sweep.
    leanest_mix: f64,
    /// A sustained, hotter reading can disprove an early confirmation.
    warming: [HigherPeak; 4],
}

#[derive(Debug, Clone, Copy, Default, PartialEq)]
struct HigherPeak {
    seconds: f64,
    high: f64,
    at: f64,
}

/// Fall below a cylinder's highest temperature that can mark a peak, F.
pub const PEAK_DIP_F: f64 = 5.0;
/// Seconds the fall must last without a break.
pub const PEAK_SETTLE_S: f64 = 2.0;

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
            clock: 0.0,
            peak_at: [0.0; 4],
            below_s: [0.0; 4],
            leanest_mix: 1.0,
            warming: [HigherPeak::default(); 4],
        }
    }
}

impl Assist {
    /// Start a new search from the current temperatures.
    pub fn arm(&mut self, temperatures: &[f64; 4], mix_ratio: f64, flow: f64) {
        *self = Self::default();
        self.on = true;
        self.initial_mix = mix_ratio;
        self.leanest_mix = mix_ratio;
        self.initial_flow = flow;
        self.high = *temperatures;
    }

    /// Add `dt` seconds of temperatures.
    #[allow(clippy::needless_range_loop)]
    pub fn sample(&mut self, temperatures: &[f64; 4], mix_ratio: f64, flow: f64, dt: f64) {
        if !self.on || !(dt > 0.0 && dt <= 1.0) {
            return;
        }
        let leaning = self.initial_mix - mix_ratio >= 0.005 && self.initial_flow - flow >= 0.05;
        if !leaning && self.count == 0 {
            let (mix, initial_flow) = (self.initial_mix, self.initial_flow);
            self.arm(temperatures, mix, initial_flow);
            return;
        }
        self.clock += dt;
        let before = self.found;
        self.leanest_mix = self.leanest_mix.min(mix_ratio);
        for i in 0..4 {
            if self.found[i] {
                // A brief local maximum can qualify while flow is falling,
                // before this cylinder has reached its real high. Apply the
                // same temperature band and dwell in both directions. Keep
                // the hottest sample's original time, not the end of the dwell.
                let candidate = &mut self.warming[i];
                let excess = temperatures[i] - self.high[i];
                if !leaning
                    || mix_ratio - self.leanest_mix >= 0.005
                    || !excess.is_finite()
                    || excess <= 0.
                {
                    *candidate = HigherPeak::default();
                    continue;
                }
                // A noisy plateau can straddle the edge of the 5 F band.
                // Count only the warm side of the band and discard the
                // candidate entirely on a return to the original peak.
                if excess < PEAK_DIP_F {
                    continue;
                }
                if temperatures[i] > candidate.high {
                    candidate.high = temperatures[i];
                    candidate.at = self.clock;
                }
                candidate.seconds += dt;
                if candidate.seconds < PEAK_SETTLE_S - 1e-9 {
                    continue;
                }
                self.high[i] = candidate.high;
                self.peak_at[i] = candidate.at;
                *candidate = HigherPeak::default();
                self.found[i] = false;
                self.count -= 1;
                self.below_s[i] = 0.;
                // This sample belongs to the hotter interval. Require a
                // fresh, uninterrupted fall before marking the new peak.
                continue;
            }
            if temperatures[i] > self.high[i] {
                self.high[i] = temperatures[i];
                self.peak_at[i] = self.clock;
            }
            if leaning && self.high[i] - temperatures[i] >= PEAK_DIP_F {
                self.below_s[i] += dt;
            } else {
                self.below_s[i] = 0.0;
            }
            if self.below_s[i] >= PEAK_SETTLE_S - 1e-9 {
                self.found[i] = true;
                self.count += 1;
            }
        }
        // Two peaks at the same moment cannot be ordered: no label then.
        let earliest = |pick: &[bool; 4], latest: bool| {
            let mut best = -1;
            let mut tied = false;
            for i in 0..4 {
                if !pick[i] {
                    continue;
                }
                if best < 0 {
                    best = i as i32;
                    continue;
                }
                let (t, b) = (self.peak_at[i], self.peak_at[best as usize]);
                if t == b {
                    tied = true;
                } else if (t > b) == latest {
                    best = i as i32;
                    tied = false;
                }
            }
            if tied { -1 } else { best }
        };
        if self.found != before {
            // A slower fall can confirm a genuinely earlier high later.
            // Reconsider all confirmed times, including ties and the
            // initial sample, whenever another cylinder qualifies.
            self.first = earliest(&self.found, false);
            self.last = if self.count == 4 {
                earliest(&self.found, true)
            } else {
                -1
            };
        }
    }
}

#[cfg(test)]
mod tests;
