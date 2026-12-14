//! Models for the Cirrus SR20 G6 Field Edition, independent of the simulator.
//!
//! Every module takes measured values and returns numbers. None of them calls
//! the X-Plane SDK, so each is tested on its own.
#![forbid(unsafe_code)]

pub mod airspeed;
pub mod alerts;
pub mod book;
pub mod book_data;
pub mod braking;
pub mod condition;
pub mod eis;
pub mod elec;
pub mod engine_health;
pub mod num;
pub mod power;
pub mod wb;
