//! The commands the plugin creates under `sr20g6/field/`.
//!
//! Each module lists its commands when the plugin starts. The plugin creates
//! them in the simulator and calls [`dispatch`] when one is pressed.
use crate::{breaker_panel, electrics, panel, runtime::Runtime, sound, standby, study};

/// What a plugin command does.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    /// One of the engine-log window's actions, by position.
    Panel(usize),
    /// One of the systems window's buttons, by position.
    Study(usize),
    /// Show or hide the circuit breaker panel.
    BreakerPanel,
    /// Pull or reset a circuit breaker.
    Breaker(usize),
    /// Short or clear the circuit behind a breaker.
    Short(usize),
    /// Fail or restore a component that is not a breaker.
    Part(usize),
    /// Set or clear a training fault in the network.
    Fault(usize),
    /// One of the standby module's commands, by position.
    Standby(usize),
    /// Push every breaker in, replace fuses and clear the training faults.
    ResetBreakers,
    /// Connect or remove external power.
    GroundPower,
    /// Set the overhead convenience lighting selector.
    CabinLight(u8),
    /// Switch between the synthesised and the stock engine sound.
    Sound,
}

/// One command to create.
#[derive(Clone, Debug)]
pub struct Entry {
    /// Name after the prefix.
    pub key: String,
    /// The text the simulator shows for the command.
    pub description: String,
    /// What a press does.
    pub action: Action,
    /// Whether the command also gets an item in the plugin's menu.
    pub menu: bool,
}

/// The list of commands, in the order they were added. Menu items follow the
/// same order.
#[derive(Default)]
pub struct Commands {
    /// Every command added so far.
    pub entries: Vec<Entry>,
}

impl Commands {
    /// Add a command.
    pub fn add(&mut self, key: &str, description: &str, action: Action, menu: bool) {
        self.entries.push(Entry {
            key: key.to_owned(),
            description: description.to_owned(),
            action,
            menu,
        });
    }

    /// The action of a command, by the name after the prefix.
    pub fn action(&self, key: &str) -> Option<Action> {
        self.entries
            .iter()
            .find(|entry| entry.key == key)
            .map(|entry| entry.action)
    }
}

/// Carry out a plugin command at the moment it is pressed.
pub fn dispatch(rt: &mut Runtime, action: Action) {
    match action {
        Action::Panel(index) => panel::command(rt, index),
        Action::Study(index) => study::dispatch(rt, index),
        Action::BreakerPanel => breaker_panel::dispatch(rt),
        Action::Standby(index) => standby::handle(rt, index),
        Action::Sound => sound::toggle(rt),
        other => electrics::handle(rt, other),
    }
}
