//! The simulator as the aircraft logic sees it.
//!
//! Every dataref read and write, command and window switch goes through
//! [`Sim`]. The plugin gives the logic the real simulator. Tests give it
//! [`fake::FakeSim`], a table of values held in memory.

/// A dataref or command the simulator has located. The null handle stands for
/// one it could not find: reads through it give zero and writes do nothing,
/// as the simulator itself treats a null reference.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub struct Handle(pub usize);

impl Handle {
    /// The handle of something that was not found.
    pub const NULL: Self = Self(0);

    /// Whether the simulator did not find it.
    pub fn is_null(self) -> bool {
        self.0 == 0
    }
}

/// The plugin's three floating windows.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Window {
    /// Engine log and load comparison.
    Log,
    /// The six-tab systems window.
    Systems,
    /// The circuit breaker panel.
    Breakers,
}

/// One entry of the flight plan in the navigator.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FmsEntry {
    /// False when the simulator reports an entry of unknown type.
    pub known: bool,
    /// The navigation database reference, or the simulator's "not found".
    pub nav_ref: i32,
    /// Degrees north.
    pub latitude: f32,
    /// Degrees east.
    pub longitude: f32,
}

/// The simulator services the aircraft logic uses.
///
/// Array reads return how many values the simulator supplied, which the
/// callers compare with what they asked for.
pub trait Sim {
    /// Locate a dataref by name.
    fn find(&self, name: &str) -> Handle;
    /// Whether the dataref accepts writes.
    fn can_write(&self, dataref: Handle) -> bool;
    /// Read an integer dataref.
    fn get_i(&self, dataref: Handle) -> i32;
    /// Write an integer dataref.
    fn set_i(&self, dataref: Handle, value: i32);
    /// Read a float dataref.
    fn get_f(&self, dataref: Handle) -> f32;
    /// Write a float dataref.
    fn set_f(&self, dataref: Handle, value: f32);
    /// Read a double dataref.
    fn get_d(&self, dataref: Handle) -> f64;
    /// Read `out.len()` integers starting at `offset`.
    fn get_vi(&self, dataref: Handle, offset: i32, out: &mut [i32]) -> i32;
    /// Read `out.len()` floats starting at `offset`.
    fn get_vf(&self, dataref: Handle, offset: i32, out: &mut [f32]) -> i32;
    /// Write floats starting at `offset`.
    fn set_vf(&self, dataref: Handle, offset: i32, values: &[f32]);
    /// Read `out.len()` bytes starting at `offset`.
    fn get_b(&self, dataref: Handle, offset: i32, out: &mut [u8]) -> i32;

    /// Locate a simulator command by name.
    fn find_command(&self, name: &str) -> Handle;
    /// Press and release a command.
    fn command_once(&self, command: Handle);

    /// File name of the user's aircraft, such as `SR20_G6.acf`.
    fn aircraft_file(&self) -> String;
    /// Write one line to the simulator log. The caller supplies the newline.
    fn log(&self, line: &str);

    /// Whether one of the plugin's windows is showing.
    fn window_visible(&self, window: Window) -> bool;
    /// Show or hide one of the plugin's windows.
    fn show_window(&self, window: Window, visible: bool);

    /// Whether the navigator's flight plan can be read.
    fn fms_available(&self) -> bool;
    /// Number of entries in a flight plan.
    fn fms_count(&self, plan: i32) -> i32;
    /// Index of the entry the navigator is flying to.
    fn fms_destination(&self, plan: i32) -> i32;
    /// One entry of a flight plan.
    fn fms_entry(&self, plan: i32, index: i32) -> FmsEntry;
    /// The navigation database reference of the active GPS destination.
    fn gps_destination(&self) -> i32;

    /// Request a spoken message through simulator preferences. A true
    /// return means submitted. Playback cannot be confirmed by the SDK.
    fn say(&self, _message: &str) -> bool {
        false
    }

    /// Start one crew alerting tone: mono 16-bit PCM at `hz`, played once on
    /// the cockpit audio bus. Returns false when nothing could be played.
    fn play_chime(&self, pcm: &std::sync::Arc<[u8]>, hz: i32) -> bool {
        let _ = (pcm, hz);
        false
    }
}

/// A named dataref and its handle once found.
#[derive(Clone, Copy, Debug)]
pub struct Ref {
    /// The dataref's name.
    pub name: &'static str,
    /// Its handle, null until [`Ref::bind`] finds it.
    pub handle: Handle,
}

impl Ref {
    /// A dataref not yet looked up.
    pub const fn new(name: &'static str) -> Self {
        Self {
            name,
            handle: Handle::NULL,
        }
    }

    /// Look the dataref up. Returns whether it exists.
    pub fn bind(&mut self, sim: &dyn Sim) -> bool {
        self.handle = sim.find(self.name);
        self.bound()
    }

    /// Whether the dataref was found.
    pub fn bound(&self) -> bool {
        !self.handle.is_null()
    }

    /// Forget the handle.
    pub fn unbind(&mut self) {
        self.handle = Handle::NULL;
    }

    /// Whether the simulator accepts writes to it.
    pub fn writable(&self, sim: &dyn Sim) -> bool {
        sim.can_write(self.handle)
    }

    /// Its value as an integer.
    pub fn integer(&self, sim: &dyn Sim) -> i32 {
        sim.get_i(self.handle)
    }

    /// Its value as a float.
    pub fn scalar(&self, sim: &dyn Sim) -> f32 {
        sim.get_f(self.handle)
    }

    /// The first element of a float array, or NaN when it is unavailable.
    pub fn first(&self, sim: &dyn Sim) -> f32 {
        let mut value = [0.0_f32];
        if sim.get_vf(self.handle, 0, &mut value) == 1 {
            value[0]
        } else {
            f32::NAN
        }
    }
}

#[cfg(test)]
pub mod fake {
    //! A simulator held in memory, for tests.
    use super::{FmsEntry, Handle, Sim, Window};
    use std::cell::{Cell, RefCell};

    /// One dataref: eight integer and eight float elements, a double and a
    /// few bytes. Element zero is the scalar value.
    #[derive(Clone, Debug)]
    pub struct Value {
        /// Integer elements.
        pub i: [i32; 8],
        /// Float elements.
        pub f: [f32; 8],
        /// The double value.
        pub d: f64,
        /// Byte content, for names and titles.
        pub b: Vec<u8>,
        /// Number of writes since the test last cleared it.
        pub writes: u32,
        /// Whether the simulator accepts writes.
        pub writable: bool,
    }

    impl Default for Value {
        fn default() -> Self {
            Self {
                i: [0; 8],
                f: [0.0; 8],
                d: 0.0,
                b: Vec::new(),
                writes: 0,
                writable: true,
            }
        }
    }

    /// A table of datarefs. Looking a name up creates it, so every dataref
    /// exists unless the test lists it in [`FakeSim::missing`].
    #[derive(Default)]
    pub struct FakeSim {
        names: RefCell<Vec<String>>,
        values: RefCell<Vec<Value>>,
        /// Names `find` and `find_command` refuse.
        pub missing: RefCell<Vec<String>>,
        /// Commands pressed through `command_once`, by name.
        pub pressed: RefCell<Vec<String>>,
        /// Lines written to the log.
        pub logged: RefCell<Vec<String>>,
        /// The aircraft file name reported.
        pub aircraft: RefCell<String>,
        /// Visibility of the three windows.
        pub windows: [Cell<bool>; 3],
        /// The navigator's flight plans, or None when they cannot be read.
        pub fms: RefCell<Option<FakeFms>>,
        /// Speech requests, before any computer audio preferences.
        pub spoken: RefCell<Vec<String>>,
        /// Crew alerting tones played: sample count and rate of each.
        pub chimes: RefCell<Vec<(usize, i32)>>,
    }

    /// Flight plans held in memory.
    #[derive(Clone, Debug, Default)]
    pub struct FakeFms {
        /// Entries of each plan, by plan number. A missing plan is empty.
        pub plans: Vec<Vec<FmsEntry>>,
        /// Index of the entry flown to, by plan number, or -1.
        pub destinations: Vec<i32>,
        /// Navigation reference of the active GPS destination.
        pub gps: i32,
    }

    impl FakeSim {
        /// A simulator with the SR20 G6 loaded and nothing else set.
        pub fn new() -> Self {
            let sim = Self::default();
            *sim.aircraft.borrow_mut() = "SR20_G6.acf".to_owned();
            sim
        }

        fn slot(&self, name: &str) -> Handle {
            let mut names = self.names.borrow_mut();
            let index = match names.iter().position(|known| known == name) {
                Some(index) => index,
                None => {
                    names.push(name.to_owned());
                    self.values.borrow_mut().push(Value::default());
                    names.len() - 1
                }
            };
            Handle(index + 1)
        }

        /// Read or change a dataref by name, creating it if needed.
        pub fn with<R>(&self, name: &str, change: impl FnOnce(&mut Value) -> R) -> R {
            let handle = self.slot(name);
            change(&mut self.values.borrow_mut()[handle.0 - 1])
        }

        /// A copy of a dataref's value.
        pub fn value(&self, name: &str) -> Value {
            self.with(name, |value| value.clone())
        }

        /// Set an integer element.
        pub fn set_int(&self, name: &str, index: usize, value: i32) {
            self.with(name, |slot| slot.i[index] = value);
        }

        /// Set a float element.
        pub fn set_float(&self, name: &str, index: usize, value: f32) {
            self.with(name, |slot| slot.f[index] = value);
        }

        fn read<R: Default>(&self, handle: Handle, read: impl FnOnce(&Value) -> R) -> R {
            match handle.0.checked_sub(1) {
                Some(index) => self
                    .values
                    .borrow()
                    .get(index)
                    .map(read)
                    .unwrap_or_default(),
                None => R::default(),
            }
        }

        fn write(&self, handle: Handle, write: impl FnOnce(&mut Value)) {
            let Some(index) = handle.0.checked_sub(1) else {
                return;
            };
            if let Some(value) = self.values.borrow_mut().get_mut(index) {
                assert!(value.writable, "write to a read-only dataref");
                value.writes += 1;
                write(value);
            }
        }

        fn window(&self, window: Window) -> &Cell<bool> {
            &self.windows[window as usize]
        }
    }

    impl Sim for FakeSim {
        fn find(&self, name: &str) -> Handle {
            if self.missing.borrow().iter().any(|absent| absent == name) {
                return Handle::NULL;
            }
            self.slot(name)
        }
        fn can_write(&self, dataref: Handle) -> bool {
            self.read(dataref, |value| value.writable)
        }
        fn get_i(&self, dataref: Handle) -> i32 {
            self.read(dataref, |value| value.i[0])
        }
        fn set_i(&self, dataref: Handle, value: i32) {
            self.write(dataref, |slot| slot.i[0] = value);
        }
        fn get_f(&self, dataref: Handle) -> f32 {
            self.read(dataref, |value| value.f[0])
        }
        fn set_f(&self, dataref: Handle, value: f32) {
            self.write(dataref, |slot| slot.f[0] = value);
        }
        fn get_d(&self, dataref: Handle) -> f64 {
            self.read(dataref, |value| value.d)
        }
        fn get_vi(&self, dataref: Handle, offset: i32, out: &mut [i32]) -> i32 {
            self.read(dataref, |value| copy(&value.i, offset, out))
        }
        fn get_vf(&self, dataref: Handle, offset: i32, out: &mut [f32]) -> i32 {
            self.read(dataref, |value| copy(&value.f, offset, out))
        }
        fn set_vf(&self, dataref: Handle, offset: i32, values: &[f32]) {
            self.write(dataref, |slot| {
                let start = usize::try_from(offset).unwrap_or(usize::MAX);
                for (index, &value) in values.iter().enumerate() {
                    if let Some(place) = slot.f.get_mut(start.saturating_add(index)) {
                        *place = value;
                    }
                }
            });
        }
        fn get_b(&self, dataref: Handle, offset: i32, out: &mut [u8]) -> i32 {
            self.read(dataref, |value| copy(&value.b, offset, out))
        }
        fn find_command(&self, name: &str) -> Handle {
            self.find(name)
        }
        fn command_once(&self, command: Handle) {
            if let Some(name) = command
                .0
                .checked_sub(1)
                .and_then(|index| self.names.borrow().get(index).cloned())
            {
                self.pressed.borrow_mut().push(name);
            }
        }
        fn aircraft_file(&self) -> String {
            self.aircraft.borrow().clone()
        }
        fn log(&self, line: &str) {
            self.logged.borrow_mut().push(line.to_owned());
        }
        fn window_visible(&self, window: Window) -> bool {
            self.window(window).get()
        }
        fn show_window(&self, window: Window, visible: bool) {
            self.window(window).set(visible);
        }
        fn fms_available(&self) -> bool {
            self.fms.borrow().is_some()
        }
        fn fms_count(&self, plan: i32) -> i32 {
            self.fms.borrow().as_ref().map_or(0, |fms| {
                usize::try_from(plan)
                    .ok()
                    .and_then(|plan| fms.plans.get(plan))
                    .map_or(0, |entries| entries.len() as i32)
            })
        }
        fn fms_destination(&self, plan: i32) -> i32 {
            self.fms.borrow().as_ref().map_or(-1, |fms| {
                usize::try_from(plan)
                    .ok()
                    .and_then(|plan| fms.destinations.get(plan).copied())
                    .unwrap_or(-1)
            })
        }
        fn fms_entry(&self, plan: i32, index: i32) -> FmsEntry {
            let unknown = FmsEntry {
                known: false,
                nav_ref: -1,
                latitude: f32::NAN,
                longitude: f32::NAN,
            };
            self.fms.borrow().as_ref().map_or(unknown, |fms| {
                usize::try_from(plan)
                    .ok()
                    .and_then(|plan| fms.plans.get(plan))
                    .and_then(|entries| entries.get(usize::try_from(index).ok()?).copied())
                    .unwrap_or(unknown)
            })
        }
        fn gps_destination(&self) -> i32 {
            self.fms.borrow().as_ref().map_or(-1, |fms| fms.gps)
        }
        fn say(&self, message: &str) -> bool {
            self.spoken.borrow_mut().push(message.to_owned());
            true
        }
        fn play_chime(&self, pcm: &std::sync::Arc<[u8]>, hz: i32) -> bool {
            self.chimes.borrow_mut().push((pcm.len() / 2, hz));
            true
        }
    }

    fn copy<T: Copy>(from: &[T], offset: i32, out: &mut [T]) -> i32 {
        let Ok(start) = usize::try_from(offset) else {
            return 0;
        };
        let available = from.get(start..).unwrap_or(&[]);
        let count = available.len().min(out.len());
        out[..count].copy_from_slice(&available[..count]);
        count as i32
    }
}
