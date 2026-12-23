//! Weight and balance: the loading calculator, its editor and the
//! destination fuel estimate.

pub mod editor;
pub mod model;
pub mod route;

pub use editor::{Check, Comparison, Editor, Measured, Plan, compare};
pub use model::{
    AFT_FS, EMPTY_FS, EMPTY_LB, FUEL_FS, FUEL_LB_PER_GAL, Inputs, MAX_BAGGAGE_LB, MAX_LANDING_LB,
    MAX_RAMP_LB, MAX_TAKEOFF_LB, MIN_LB, MISSING, Point, Result, TAXI_LB, USABLE_GAL, at_fuel,
    compute, forward, glide_kias, maneuver_kias, percent_mac,
};
