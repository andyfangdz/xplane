//! Cirrus SR20 G6 Field Edition for X-Plane 12.
//!
//! The aircraft logic lives in the modules below and talks to the simulator
//! through [`sim::Sim`], so it runs in tests without X-Plane. The models it
//! steps are in the `sr20g6-core` crate.

pub mod airframe;
pub mod board;
pub mod breaker_panel;
pub mod cas;
pub mod commands;
pub mod eis;
pub mod electrics;
pub mod engine;
pub mod flight;
pub mod instruments;
pub mod panel;
mod plugin;
pub mod runtime;
pub mod sim;
pub mod sound;
pub mod standby;
pub mod study;

xplane_plugin::export_plugin! {
    metadata: xplane_plugin::PluginMetadata {
        name: "SR20 G6 Field Edition",
        signature: "org.xplane.community.sr20g6.field",
        description: "IO-390 condition, maintenance and POH reference monitor for SR20 G6.",
    },
    start: plugin::start,
    stop: plugin::stop,
    enable: plugin::enable,
    disable: plugin::disable,
    receive_message: plugin::receive_message,
}
