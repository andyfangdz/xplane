//! Egui views of the SR20 G6 Field Edition utility windows: the engine log,
//! the six-tab systems window and the circuit breaker panel.
//!
//! The plugin describes what a window shows as a [`page::Page`] of plain
//! text, tones and controls, and gets back the [`view::Action`] the pilot
//! used. Nothing here knows the aircraft model or the simulator.
#![forbid(unsafe_code)]
pub mod page;
#[cfg(all(windows, feature = "xplane"))]
pub mod surface;
pub mod theme;
pub mod view;

pub use egui;
