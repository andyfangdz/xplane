//! The values the plugin publishes as float datarefs under `sr20g6/field/`.
//!
//! Each module lists what it publishes when the plugin starts. The plugin then
//! registers one dataref per entry and refreshes them whenever the aircraft
//! state changes. A test reads the same entries without a simulator.
use crate::runtime::Runtime;

/// Prefix of every dataref and command the plugin creates.
pub const PREFIX: &str = "sr20g6/field/";

type Read = Box<dyn Fn(&Runtime) -> f64>;
type Write = Box<dyn Fn(&mut Runtime, f32)>;

/// One published value.
pub struct Entry {
    /// Name after the prefix.
    pub key: String,
    /// Reads the current value.
    pub read: Read,
    /// Accepts a value written from outside, for the few writable ones.
    pub write: Option<Write>,
}

/// The list of published values, in the order they were added.
#[derive(Default)]
pub struct Board {
    entries: Vec<Entry>,
}

impl Board {
    /// Publish a read-only value. Returns false when the name is taken.
    pub fn value(&mut self, key: &str, read: impl Fn(&Runtime) -> f64 + 'static) -> bool {
        self.add(key, Box::new(read), None)
    }

    /// Publish a value other software may write. Returns false when the name
    /// is taken.
    pub fn writable(
        &mut self,
        key: &str,
        read: impl Fn(&Runtime) -> f64 + 'static,
        write: impl Fn(&mut Runtime, f32) + 'static,
    ) -> bool {
        self.add(key, Box::new(read), Some(Box::new(write)))
    }

    fn add(&mut self, key: &str, read: Read, write: Option<Write>) -> bool {
        if self.entries.iter().any(|entry| entry.key == key) {
            return false;
        }
        self.entries.push(Entry {
            key: key.to_owned(),
            read,
            write,
        });
        true
    }

    /// Every entry, in the order added.
    pub fn entries(&self) -> &[Entry] {
        &self.entries
    }

    /// Number of entries.
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// Whether nothing is published.
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Whether a name is published.
    pub fn has(&self, key: &str) -> bool {
        self.entries.iter().any(|entry| entry.key == key)
    }

    /// The current value of a published name.
    pub fn read(&self, rt: &Runtime, key: &str) -> Option<f64> {
        self.entries
            .iter()
            .find(|entry| entry.key == key)
            .map(|entry| (entry.read)(rt))
    }

    /// Write a published name as other software would. Returns false when
    /// the name is unknown or read-only.
    pub fn write(&self, rt: &mut Runtime, key: &str, value: f32) -> bool {
        match self
            .entries
            .iter()
            .find(|entry| entry.key == key)
            .and_then(|entry| entry.write.as_ref())
        {
            Some(write) => {
                write(rt, value);
                true
            }
            None => false,
        }
    }
}
