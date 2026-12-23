//! Loading plan, the simulator readback comparison and the fuel and loading
//! page editor.
//!
//! The real calculator accepts a pilot's load sheet. X-Plane exposes only
//! front/rear row totals. Preserve both total mass and moment on import.

use super::model::{
    EMPTY_FS, EMPTY_LB, FUEL_LB_PER_GAL, Inputs, MISSING, TAXI_LB, USABLE_GAL, compute,
};
use crate::num::{clamp, max};

/// The pilot's loading plan.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Plan {
    /// Pilot, copilot, middle, left, right, baggage, lb.
    pub load: [f64; 6],
    /// Planned landing reserve and taxi allowance, in the trainer's LB units.
    pub reserve_lb: f64,
    /// Start, taxi and run-up allowance.
    pub taxi_lb: f64,
    /// Front, rear and cargo totals of the last import, lb.
    pub original: [f64; 3],
    /// The plan holds an imported load.
    pub valid: bool,
    /// The pilot has reviewed the seat split.
    pub verified: bool,
}

impl Default for Plan {
    fn default() -> Self {
        Self {
            load: [0.0; 6],
            reserve_lb: 0.0,
            taxi_lb: TAXI_LB,
            original: [0.0; 3],
            valid: false,
            verified: false,
        }
    }
}

impl Plan {
    /// Volume for the calculator and auxiliary readback.
    pub fn reserve_gal(&self) -> f64 {
        self.reserve_lb / FUEL_LB_PER_GAL
    }

    /// Take the simulator's row totals, unless they match the last import.
    pub fn import(&mut self, front: f64, rear: f64, cargo: f64) {
        if !(front + rear + cargo).is_finite() || front < 0.0 || rear < 0.0 || cargo < 0.0 {
            self.valid = false;
            return;
        }
        let observed = [front, rear, cargo];
        if self.valid
            && observed
                .iter()
                .zip(self.original.iter())
                .all(|(a, b)| (a - b).abs() < 0.01)
        {
            return;
        }
        self.original = observed;
        // One occupant per row up to 220 lb, then distribute the row.
        // All seats in each row have the same arm. Flag the split for review.
        self.load[0] = if front <= 220.01 {
            front
        } else {
            (front / 2.0).round()
        };
        self.load[1] = front - self.load[0];
        self.load[2] = if rear > 440.01 {
            (rear / 3.0).round()
        } else {
            0.0
        };
        self.load[3] = if rear <= 220.01 {
            rear
        } else {
            ((rear - self.load[2]) / 2.0).round()
        };
        self.load[4] = rear - self.load[2] - self.load[3];
        self.load[5] = cargo;
        self.verified = false;
        self.valid = true;
    }
}

/// Independent readback for the simulator utility.
///
/// Do not call `Plan::import` here: replacing an edited load would conceal
/// the very discrepancy being investigated. CG and gross mass come from the
/// flight model independently.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Measured {
    /// Front row, lb.
    pub front_lb: f64,
    /// Rear row, lb.
    pub rear_lb: f64,
    /// Baggage, lb.
    pub baggage_lb: f64,
    /// Fuel in the tanks, US gal.
    pub tanks_gal: f64,
    /// Totalizer fuel remaining, US gal.
    pub totalizer_gal: f64,
    /// Gross weight, lb.
    pub gross_lb: f64,
    /// CG offset from the empty station, metres.
    pub offset_m: f64,
}

impl Default for Measured {
    fn default() -> Self {
        Self {
            front_lb: MISSING,
            rear_lb: MISSING,
            baggage_lb: MISSING,
            tanks_gal: MISSING,
            totalizer_gal: MISSING,
            gross_lb: MISSING,
            offset_m: MISSING,
        }
    }
}

/// One measured value against its planned value.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Check {
    /// Simulator value.
    pub actual: f64,
    /// Planned value.
    pub planned: f64,
    /// Largest difference shown as agreement.
    pub tolerance: f64,
}

impl Default for Check {
    fn default() -> Self {
        Self {
            actual: MISSING,
            planned: MISSING,
            tolerance: 0.0,
        }
    }
}

impl Check {
    /// Both values are known.
    pub fn available(&self) -> bool {
        self.actual.is_finite() && self.planned.is_finite()
    }

    /// Both values are known and differ by more than the tolerance.
    pub fn differs(&self) -> bool {
        self.available() && (self.planned - self.actual).abs() > self.tolerance
    }
}

/// Plan against simulator, item by item.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Comparison {
    /// Front row.
    pub front: Check,
    /// Rear row.
    pub rear: Check,
    /// Baggage.
    pub baggage: Check,
    /// Total payload.
    pub payload: Check,
    /// Tank fuel against the planned fuel.
    pub fuel: Check,
    /// Tank fuel against the totalizer.
    pub totalizer: Check,
    /// Gross weight.
    pub gross: Check,
    /// CG station.
    pub station: Check,
}

impl Comparison {
    /// Every total can be compared.
    pub fn complete(&self) -> bool {
        self.payload.available()
            && self.fuel.available()
            && self.totalizer.available()
            && self.gross.available()
            && self.station.available()
    }

    /// Any item differs.
    pub fn mismatch(&self) -> bool {
        self.front.differs()
            || self.rear.differs()
            || self.baggage.differs()
            || self.payload.differs()
            || self.fuel.differs()
            || self.totalizer.differs()
            || self.gross.differs()
            || self.station.differs()
    }
}

/// Compare the simulator with the plan. A finite `proposed_gal` replaces the
/// totalizer as the planned fuel; pass `MISSING` otherwise.
pub fn compare(sim: &Measured, plan: &Plan, proposed_gal: f64) -> Comparison {
    let mut input = Inputs::default();
    for i in 0..6 {
        input.load[i] = if plan.valid { plan.load[i] } else { MISSING };
    }
    input.remaining_gal = if proposed_gal.is_finite() {
        proposed_gal
    } else {
        sim.totalizer_gal
    };
    let result = compute(&input);
    let check = |actual: f64, planned: f64, tolerance: f64| Check {
        actual,
        planned,
        tolerance,
    };
    // Display tolerances only, not extra CG or load envelope margins.
    Comparison {
        front: check(sim.front_lb, input.load[0] + input.load[1], 0.5),
        rear: check(
            sim.rear_lb,
            input.load[2] + input.load[3] + input.load[4],
            0.5,
        ),
        baggage: check(sim.baggage_lb, input.load[5], 0.5),
        payload: check(
            sim.front_lb + sim.rear_lb + sim.baggage_lb,
            result.zero.lb - EMPTY_LB,
            0.5,
        ),
        fuel: check(sim.tanks_gal, input.remaining_gal, 0.05),
        totalizer: check(sim.tanks_gal, sim.totalizer_gal, 0.05),
        gross: check(sim.gross_lb, result.current.lb, 0.5),
        station: check(EMPTY_FS + sim.offset_m / 0.0254, result.current.fs, 0.01),
    }
}

/// State of the fuel and loading pages.
///
/// Codes 1..12 are softkeys, 13..16 the two FMS rings, 17 ENT, 18 CLR,
/// 19 cursor, 20..29 GCU digits, 30 decimal point and 31 backspace.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Editor {
    /// 0 closed, 1 fuel page, 2 loading page.
    pub stage: i32,
    /// Initial usable fuel on entering the editor, US gal.
    pub original: f64,
    /// Initial usable fuel on the most recent visit to the fuel page.
    pub prior_fuel: f64,
    /// Proposed fuel, US gal.
    pub proposed: f64,
    /// The pilot changed the fuel.
    pub changed_fuel: bool,
    /// The CG graph is shown.
    pub graph: bool,
    /// The CG graph is zoomed.
    pub zoom: bool,
    /// Opened from the map page.
    pub from_map: bool,
    /// Stable readback IDs, 0..5 loads, 6 reserve, 7 taxi, -1 none.
    pub field: i32,
    /// Whole part typed so far, or -1.
    pub typed: i32,
    /// Field value before the edit.
    pub prior: f64,
    /// A field is being edited.
    pub editing: bool,
    /// The plan being edited.
    pub plan: Plan,
}

impl Default for Editor {
    fn default() -> Self {
        Self {
            stage: 0,
            original: 0.0,
            prior_fuel: 0.0,
            proposed: 0.0,
            changed_fuel: false,
            graph: false,
            zoom: false,
            from_map: false,
            field: -1,
            typed: -1,
            prior: 0.0,
            editing: false,
            plan: Plan::default(),
        }
    }
}

impl Editor {
    /// Open on the fuel page, or the loading page when `direct`.
    pub fn open(&mut self, initial_gal: f64, initial: &Plan, direct: bool, compact: bool) {
        *self = Self::default();
        if !initial_gal.is_finite() || !initial.valid {
            return;
        }
        self.plan = *initial;
        self.proposed = clamp(initial_gal, 0.0, USABLE_GAL);
        self.original = self.proposed;
        self.prior_fuel = self.proposed;
        self.stage = if direct { 2 } else { 1 };
        self.from_map = compact;
    }

    /// Cursor order on the GCU 479. Keep the public seat and reserve
    /// identifiers stable even though the two fuel entries come first.
    const ORDER: [i32; 8] = [7, 6, 0, 1, 2, 3, 4, 5];

    fn advance(&mut self, forward: bool) {
        let i = Self::ORDER
            .iter()
            .position(|&id| id == self.field)
            .unwrap_or(0);
        let n = Self::ORDER.len();
        self.field = Self::ORDER[(i + if forward { 1 } else { n - 1 }) % n];
    }

    /// The selected field's value, always in pounds.
    fn value(&mut self) -> &mut f64 {
        match self.field {
            7 => &mut self.plan.taxi_lb,
            6 => &mut self.plan.reserve_lb,
            i => &mut self.plan.load[i as usize],
        }
    }

    /// End the edit of the selected field, keeping or restoring its value.
    pub fn finish(&mut self, accept: bool) {
        if self.editing && !accept {
            *self.value() = self.prior;
        }
        self.editing = false;
        self.typed = -1;
    }

    /// Restore the field being edited and remove the cursor.
    pub fn close_cursor(&mut self) {
        self.finish(false);
        self.field = -1;
    }

    /// Apply a key to the loading fields.
    pub fn edit(&mut self, code: i32) {
        if code == 19 {
            if self.field < 0 {
                self.field = Self::ORDER[0];
            } else {
                self.close_cursor();
            }
            return;
        }
        if self.field < 0 {
            return;
        }
        if code == 17 {
            self.finish(true);
            self.advance(true);
            return;
        }
        if code == 18 {
            if self.editing {
                self.finish(false);
            } else {
                self.close_cursor();
            }
            return;
        }
        if code == 15 || code == 16 {
            self.finish(false);
            self.advance(code == 15);
            return;
        }
        if !matches!(code, 13 | 14 | 20..=29 | 31) {
            return;
        }
        let ceiling = if self.field >= 6 {
            USABLE_GAL * FUEL_LB_PER_GAL
        } else {
            999.0
        };
        if !self.editing {
            self.prior = *self.value();
            self.editing = true;
        }
        if code == 13 || code == 14 {
            self.typed = -1;
            let step = if code == 13 { 1.0 } else { -1.0 };
            let v = self.value();
            *v = clamp(v.round() + step, 0.0, ceiling);
        } else if code == 31 {
            self.typed = (*self.value() as i32) / 10;
            *self.value() = f64::from(self.typed);
        } else {
            let next = max(0, self.typed).wrapping_mul(10).wrapping_add(code - 20);
            if f64::from(next) <= ceiling {
                self.typed = next;
                *self.value() = f64::from(next);
            }
        }
    }

    /// Discard the fuel proposal if its data source fails. Keep seats,
    /// reserves, graph and cursor independent of the lost flow indication.
    pub fn discard_fuel(&mut self) {
        self.changed_fuel = false;
        self.proposed = self.original;
        self.prior_fuel = self.original;
        self.stage = 2;
    }

    /// Close the editor without changes.
    pub fn cancel(&mut self) {
        self.close_cursor();
        self.proposed = self.original;
        self.stage = 0;
        self.changed_fuel = false;
        self.graph = false;
        self.zoom = false;
    }

    /// Apply a key code. True requests an explicit commit. The host owns the
    /// totalizer.
    pub fn key(&mut self, code: i32) -> bool {
        if self.stage == 0 {
            return false;
        }
        if self.stage == 1 {
            if code == 18 {
                self.cancel();
                return false;
            }
            if code == 17 || code == 11 {
                self.stage = 2;
                return false;
            }
            if code == 10 {
                // Undo stays here and refers to this visit. FUEL from
                // W&B starts another comparison against the pending value.
                self.proposed = self.prior_fuel;
            } else if code == 2 {
                self.proposed = USABLE_GAL;
            } else if code == 3 {
                self.proposed = 26.0;
            } else if (13..=16).contains(&code) {
                let step = if code <= 14 { 1.0 } else { 10.0 };
                self.proposed = clamp(
                    self.proposed + if code % 2 != 0 { step } else { -step },
                    0.0,
                    USABLE_GAL,
                );
            } else {
                return false;
            }
            self.changed_fuel = (self.proposed - self.original).abs() > 1e-6;
            return false;
        }
        if self.graph {
            if code == 3 {
                self.zoom = !self.zoom;
            }
            if code == 11 || code == 18 {
                self.zoom = false;
                self.graph = false;
            }
            return false;
        }
        if code == 10 || code == 1 {
            self.cancel();
            return false;
        }
        if code == 3 || code == 7 {
            self.close_cursor();
            if code == 3 {
                self.graph = true;
            } else {
                self.prior_fuel = self.proposed;
                self.stage = 1;
            }
        } else if code == 11 {
            self.finish(true);
            return true;
        } else if self.field >= 0 || code == 19 {
            self.edit(code);
        } else if code == 17 {
            return true;
        } else if code == 18 {
            self.cancel();
        }
        false
    }

    /// Current fuel after applying the proposed initial amount. Counted
    /// gallons do not reset as the pilot edits the ramp quantity.
    pub fn current_fuel(&self, initial: f64, used: f64) -> f64 {
        let start = if self.changed_fuel {
            self.proposed
        } else {
            initial
        };
        if start.is_finite() && start >= 0.0 && used.is_finite() && used >= 0.0 {
            (start - used).max(0.0)
        } else {
            f64::NAN
        }
    }

    /// Calculator inputs for the plan and the live fuel state.
    pub fn inputs(&self, initial: f64, used: f64, flow: f64, ete: f64, airborne: bool) -> Inputs {
        Inputs {
            load: self.plan.load,
            reserve_gal: self.plan.reserve_gal(),
            taxi_lb: self.plan.taxi_lb,
            // Without an explicit fuel proposal, loading edits and page views
            // must never restart the fuel-used clock. Ramp stays fixed.
            initial_gal: if self.changed_fuel {
                self.proposed
            } else {
                initial
            },
            remaining_gal: self.current_fuel(initial, used),
            gph: flow,
            hours: ete,
            airborne,
        }
    }
}

#[cfg(test)]
mod tests;
