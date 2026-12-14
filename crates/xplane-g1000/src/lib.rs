//! Custom pages and overlays for the built-in X-Plane G1000.
#![doc = include_str!("../README.md")]

#[cfg(all(feature = "c182", windows))]
pub mod c182;
#[cfg(all(feature = "da40", windows))]
pub mod da40;
mod text;
#[cfg(windows)]
pub mod widgets;
pub use text::{GlyphGrid, TextAlign};
mod profont;
pub use profont::{FontSize, FontStrike, PROFONT_PATH, ProFont};

/// Native G1000 page size, in texels.
pub const DISPLAY_SIZE: [u16; 2] = [1024, 768];

#[cfg(windows)]
mod command;
#[cfg(windows)]
mod display;
#[cfg(windows)]
pub mod map;
#[cfg(windows)]
mod page;
#[cfg(windows)]
mod panel;

#[cfg(all(test, windows, any(feature = "c182", feature = "da40")))]
mod frames;

#[cfg(windows)]
pub use display::{Display, DisplayTarget};
#[cfg(windows)]
pub use page::{Layer, Page};
