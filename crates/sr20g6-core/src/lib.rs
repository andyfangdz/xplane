//! Models for the Cirrus SR20 G6 Field Edition, independent of the simulator.
//!
//! Every module takes measured values and returns numbers. None of them calls
//! the X-Plane SDK, so each is tested on its own.
#![forbid(unsafe_code)]

pub mod afcs;
pub mod airspeed;
pub mod alerts;
pub mod book;
pub mod book_data;
pub mod braking;
pub mod cas;
pub mod clock;
pub mod condition;
pub mod eis;
pub mod elec;
pub mod engine_health;
pub mod flaps;
pub mod fuel_feed;
pub mod ignition;
pub mod induction;
pub mod installation;
pub mod losses;
pub mod md302;
pub mod num;
pub mod oil;
pub mod power;
pub mod sound;
pub mod start;
pub mod wb;
