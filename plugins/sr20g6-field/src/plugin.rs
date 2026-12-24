//! The plugin's entry points and everything it creates in X-Plane: windows,
//! the menu, commands, published datarefs, frame loops and display overlays.
//!
//! The aircraft logic never calls the SDK. It asks for what it needs through
//! [`Sim`] and the lists it fills at start, and this module carries that out.
use crate::{
    board::{Board, PREFIX},
    breaker_panel, cas,
    commands::{self, Action, Commands},
    eis::{self, KeyPhase, pages::Graphics},
    engine::{self, Message, models},
    instruments::{approach, departure, disconnect, level, vertical},
    panel,
    runtime::Runtime,
    sim::{FmsEntry, Handle, Sim, Window},
    sound::{self, speaker::Speaker},
    standby::{knob, screen},
    study,
};
use sr20g6_ui::surface::WindowSurface;
use std::{
    cell::RefCell,
    ffi::{c_char, c_int, c_void},
    rc::Rc,
    sync::Arc,
};
use xplane_g1000::Display;
use xplane_plugin::{
    AvionicsDraw, AvionicsParams, CallbackWindow, Command, CustomAvionics, FlightLoop,
    OwnedDataRef, PhaseFlightLoop, PluginMenu, PluginStateSlot, WindowHandler, WindowParams,
    c_string, enable_feature, fms_fix, fms_plan_api_available, plugin_directory,
    xplm::{self, LiveWindow},
};
use xplane_sdk_sys as sdk;

thread_local! {
    static STATE: PluginStateSlot<Plugin> = const { PluginStateSlot::new() };
}

/// Run `work` on the plugin and then refresh the published datarefs. `None`
/// when the plugin is not loaded or is already inside one of its callbacks.
fn enter<T>(work: impl FnOnce(&mut Plugin) -> T) -> Option<T> {
    STATE.with(|slot| {
        slot.with_mut(|plugin| {
            let out = work(plugin);
            plugin.sync();
            out
        })
    })
}

/// X-Plane as the aircraft logic sees it.
#[derive(Default)]
struct XPlane {
    datarefs: RefCell<Vec<xplm::DataRef>>,
    commands: RefCell<Vec<xplm::CommandRef>>,
    /// The engine-log, systems and breaker windows, in [`Window`] order.
    windows: RefCell<Vec<CallbackWindow>>,
}

impl XPlane {
    fn dataref(&self, handle: Handle) -> xplm::DataRef {
        handle
            .0
            .checked_sub(1)
            .and_then(|index| self.datarefs.borrow().get(index).copied())
            .unwrap_or(xplm::DataRef::NULL)
    }

    /// Left, top, right and bottom of a window, or zeros before it exists.
    fn geometry(&self, window: Window) -> [i32; 4] {
        self.windows
            .borrow()
            .get(window as usize)
            .map_or([0; 4], |window| LiveWindow::of(window).geometry())
    }
}

impl Sim for XPlane {
    fn find(&self, name: &str) -> Handle {
        let found = xplm::DataRef::find(&c_string(name));
        if found.is_null() {
            return Handle::NULL;
        }
        let mut known = self.datarefs.borrow_mut();
        let index = known
            .iter()
            .position(|dataref| *dataref == found)
            .unwrap_or_else(|| {
                known.push(found);
                known.len() - 1
            });
        Handle(index + 1)
    }
    fn can_write(&self, dataref: Handle) -> bool {
        let dataref = self.dataref(dataref);
        !dataref.is_null() && dataref.writable()
    }
    fn get_i(&self, dataref: Handle) -> i32 {
        self.dataref(dataref).get_i32()
    }
    fn set_i(&self, dataref: Handle, value: i32) {
        self.dataref(dataref).set_i32(value);
    }
    fn get_f(&self, dataref: Handle) -> f32 {
        self.dataref(dataref).get_f32()
    }
    fn set_f(&self, dataref: Handle, value: f32) {
        self.dataref(dataref).set_f32(value);
    }
    fn get_d(&self, dataref: Handle) -> f64 {
        self.dataref(dataref).get_f64()
    }
    fn get_vi(&self, dataref: Handle, offset: i32, out: &mut [i32]) -> i32 {
        self.dataref(dataref).get_i32s(offset, out)
    }
    fn get_vf(&self, dataref: Handle, offset: i32, out: &mut [f32]) -> i32 {
        self.dataref(dataref).get_f32s(offset, out)
    }
    fn set_vf(&self, dataref: Handle, offset: i32, values: &[f32]) {
        self.dataref(dataref).set_f32s(offset, values);
    }
    fn get_b(&self, dataref: Handle, offset: i32, out: &mut [u8]) -> i32 {
        self.dataref(dataref).get_bytes(offset, out)
    }
    fn find_command(&self, name: &str) -> Handle {
        let found = xplm::CommandRef::find(&c_string(name));
        if found.is_null() {
            return Handle::NULL;
        }
        let mut known = self.commands.borrow_mut();
        let index = known
            .iter()
            .position(|command| *command == found)
            .unwrap_or_else(|| {
                known.push(found);
                known.len() - 1
            });
        Handle(index + 1)
    }
    fn command_once(&self, command: Handle) {
        let found = command
            .0
            .checked_sub(1)
            .and_then(|index| self.commands.borrow().get(index).copied());
        if let Some(command) = found {
            command.once();
        }
    }
    fn aircraft_file(&self) -> String {
        let mut name = [0_u8; 256];
        let mut path = [0_u8; 512];
        xplm::nth_aircraft_model(0, &mut name, &mut path);
        let end = name
            .iter()
            .position(|&byte| byte == 0)
            .unwrap_or(name.len());
        String::from_utf8_lossy(&name[..end]).into_owned()
    }
    fn log(&self, line: &str) {
        xplm::debug_string(&c_string(line));
    }
    fn window_visible(&self, window: Window) -> bool {
        self.windows
            .borrow()
            .get(window as usize)
            .is_some_and(|window| LiveWindow::of(window).is_visible() != 0)
    }
    fn show_window(&self, window: Window, visible: bool) {
        if let Some(window) = self.windows.borrow().get(window as usize) {
            LiveWindow::of(window).set_visible(i32::from(visible));
        }
    }
    fn fms_available(&self) -> bool {
        fms_plan_api_available()
    }
    fn fms_count(&self, plan: i32) -> i32 {
        xplm::count_fms_flight_plan_entries(plan)
    }
    fn fms_destination(&self, plan: i32) -> i32 {
        xplm::destination_fms_flight_plan_entry(plan)
    }
    fn fms_entry(&self, plan: i32, index: i32) -> FmsEntry {
        let fix = fms_fix(plan, index);
        FmsEntry {
            known: fix.nav_type != sdk::xplm_Nav_Unknown,
            nav_ref: fix.nav_ref,
            latitude: fix.latitude,
            longitude: fix.longitude,
        }
    }
    fn gps_destination(&self) -> i32 {
        xplm::gps_destination()
    }
    fn say(&self, message: &str) -> bool {
        if std::env::args_os().any(|arg| arg == "--no_sound") {
            return false;
        }
        xplm::speak_string(&c_string(message));
        true
    }
    fn play_chime(&self, pcm: &Arc<[u8]>, hz: i32) -> bool {
        // A silent simulator has no FMOD bus. Avoid requesting a channel
        // during automated validation and leave the visual alert intact.
        if std::env::args_os().any(|arg| arg == "--no_sound") {
            return false;
        }
        // Cockpit bus, mono 16-bit, once. A failed play still completes.
        xplm::play_pcm_on_bus(
            Arc::clone(pcm),
            2, // FMOD_SOUND_FORMAT_PCM16
            hz,
            1,
            0,
            sdk::xplm_AudioInterior,
            Box::new(|_| {}),
        ) != 0
    }
}

/// The display overlays and key listeners the page logic asks for.
#[derive(Default)]
struct DisplayHost {
    graphics: Option<Graphics>,
    overlays: Vec<AvionicsDraw>,
    keys: Vec<Command>,
}

impl eis::Host for DisplayHost {
    fn graphics(&mut self) -> bool {
        self.release_graphics();
        let Some(graphics) = Graphics::load() else {
            return false;
        };
        let mfd = Display::Mfd.overlay("SR20 G6 engine instruments", |target| {
            enter(|plugin| {
                if let Some(graphics) = plugin.display.graphics.as_mut() {
                    graphics.mfd(&mut plugin.rt, target);
                }
            });
        });
        let pfd = Display::PilotPfd.overlay("SR20 G6 backup engine strip", |target| {
            enter(|plugin| {
                if let Some(graphics) = plugin.display.graphics.as_mut() {
                    graphics.pfd(&mut plugin.rt, target);
                }
            });
        });
        let (Some(mfd), Some(pfd)) = (mfd, pfd) else {
            return false;
        };
        self.graphics = Some(graphics);
        self.overlays = vec![mfd, pfd];
        true
    }
    fn release_graphics(&mut self) {
        self.overlays.clear();
        self.graphics = None;
    }
    fn intercept(&mut self, index: usize) -> bool {
        let Some(key) = eis::KEYS.get(index) else {
            return false;
        };
        match Command::intercept(key.command, Some(key_pressed), true, index) {
            Ok(listener) => {
                self.keys.push(listener);
                true
            }
            Err(_) => false,
        }
    }
    fn release_keys(&mut self) {
        self.keys.clear();
    }
}

/// The loaded plugin.
struct Plugin {
    rt: Runtime,
    host: Rc<XPlane>,
    board: Board,
    /// One dataref per board entry, in the same order.
    exports: Vec<OwnedDataRef>,
    /// What each dataref was last set to.
    pushed: Vec<f32>,
    /// What each plugin command does, by the identifier it was created with.
    actions: Vec<Action>,
    display: DisplayHost,
    /// The engine sound's audio streams, while they play.
    speaker: Speaker,
    /// Register independently of the primary displays. Drop the callback
    /// before the page and its textures.
    standby: Option<(CustomAvionics, screen::Panel)>,
    /// The egui surfaces of the floating windows, in [`Window`] order.
    surfaces: [WindowSurface; 3],
    /// The after-physics and before-physics frame loops, while enabled.
    loops: Option<(PhaseFlightLoop, FlightLoop)>,
    /// Test-only pointer input for the windows.
    probe: Probe,
    _commands: Vec<Command>,
    /// The simulator's own engine start commands, listened to only.
    _automatic: Vec<Command>,
    _afcs_observers: Vec<Command>,
    _menu: PluginMenu,
}

impl Plugin {
    fn load() -> Result<Self, String> {
        let folder = plugin_directory().ok_or("cannot resolve the aircraft plugin folder")?;
        let host = Rc::new(XPlane::default());
        let mut rt = Runtime::new(host.clone());
        let mut board = Board::default();
        let mut listed = Commands::default();
        if !engine::start(
            &mut rt,
            folder.join("condition-v1.txt"),
            &mut board,
            &mut listed,
        ) {
            return Err(String::new());
        }

        let [left, top, _, _] = xplm::screen_bounds_global();
        let windows = [
            window(
                [left + 50, top - 70],
                [panel::WIDTH, panel::HEIGHT],
                c"SR20 G6   |   Field Edition",
                "SR20 G6 engine log",
                Utility(Window::Log),
            ),
            window(
                [left + 66, top - 68],
                [study::W, study::H],
                c"SR20 G6    |    Systems",
                "SR20 G6 systems",
                Utility(Window::Systems),
            ),
            window(
                [left + 96, top - 110],
                [breaker_panel::W, breaker_panel::H],
                c"SR20 G6    |    Circuit breakers",
                "SR20 G6 circuit breakers",
                Utility(Window::Breakers),
            ),
        ];
        for created in windows {
            host.windows
                .borrow_mut()
                .push(created.ok_or("cannot create a window")?);
        }

        let menu = PluginMenu::new("SR20 G6", None)?;
        let mut created = Vec::with_capacity(listed.entries.len());
        let mut actions = Vec::with_capacity(listed.entries.len());
        for (identifier, entry) in listed.entries.iter().enumerate() {
            let command = Command::create(
                &format!("{PREFIX}{}", entry.key),
                &entry.description,
                Some(command_pressed),
                true,
                identifier,
            )?;
            if entry.menu {
                menu.append_command(&entry.description, &command)?;
            }
            created.push(command);
            actions.push(entry.action);
        }

        let mut exports = Vec::with_capacity(board.len());
        let mut pushed = Vec::with_capacity(board.len());
        for entry in board.entries() {
            let value = (entry.read)(&rt) as f32;
            exports.push(OwnedDataRef::float(
                &format!("{PREFIX}{}", entry.key),
                value,
                entry.write.is_some(),
                Some(written),
            )?);
            pushed.push(value);
        }

        // Never latch the automatic disconnect warning if the pilot
        // cannot acknowledge it. Disconnect and trim always pass through.
        let mut observers = Vec::new();
        let mut can_ack = true;
        let mut watched = true;
        for (i, (name, control)) in disconnect::SWITCHES.iter().enumerate() {
            if let Ok(cmd) = Command::intercept(name, Some(afcs_control), true, i) {
                observers.push(cmd);
            } else {
                watched = false;
                if *control == sr20g6_core::afcs::Control::Acknowledge {
                    can_ack = false;
                }
            }
        }
        rt.instruments.disconnect.acknowledgements_bound = can_ack;
        let extra = approach::KEYS.iter().map(|(name, _)| name);
        for (i, name) in vertical::KEYS.iter().chain(extra).enumerate() {
            let index = disconnect::SWITCHES.len() + i;
            if let Ok(cmd) = Command::intercept(name, Some(afcs_control), true, index) {
                observers.push(cmd);
            } else {
                watched = false;
            }
        }
        rt.instruments.approach.watched = watched;
        rt.instruments.departure.watched = watched;
        Ok(Self {
            _afcs_observers: observers,
            rt,
            host,
            board,
            exports,
            pushed,
            actions,
            display: DisplayHost::default(),
            speaker: Speaker::default(),
            standby: None,
            surfaces: Default::default(),
            loops: None,
            probe: Probe::create()?,
            _commands: created,
            _automatic: models::AUTOMATIC
                .iter()
                .filter_map(|name| Command::intercept(name, Some(automatic_start), true, 0).ok())
                .collect(),
            _menu: menu,
        })
    }

    /// Take in values other software wrote, then publish the current state.
    fn sync(&mut self) {
        for (index, entry) in self.board.entries().iter().enumerate() {
            let Some(write) = entry.write.as_ref() else {
                continue;
            };
            let stored = self.exports[index].get_f32();
            if stored.to_bits() != self.pushed[index].to_bits() {
                write(&mut self.rt, stored);
            }
        }
        for (index, entry) in self.board.entries().iter().enumerate() {
            let value = (entry.read)(&self.rt) as f32;
            self.exports[index].set_f32(value);
            self.pushed[index] = value;
        }
        self.probe_state();
    }

    /// Give the audio thread this frame's engine and view.
    fn play(&mut self) {
        sound::step(&mut self.rt);
        let (active, line) = self.speaker.follow(self.rt.sound.scene.as_ref());
        self.rt.sound.active = active;
        if let Some(line) = line {
            self.rt.sim.log(&format!("[SR20 G6] {line}\n"));
        }
    }

    /// Give the audio streams back.
    fn mute(&mut self) {
        self.speaker.close();
        self.rt.sound.active = false;
    }

    /// Carry out one written test-pointer event, then clear it.
    fn probe(&mut self) {
        let event = self.probe.event.get_f32() as i32;
        if event == 0 {
            return;
        }
        self.probe.event.set_f32(0.0);
        let Some(window) = Probe::window(self.probe.window.get_f32()) else {
            return;
        };
        let [x, y] = [self.probe.x.get_f32(), self.probe.y.get_f32()];
        let value = self.probe.value.get_f32();
        let surface = &mut self.surfaces[window as usize];
        let mut found = None;
        match event {
            PROBE_DOWN => surface.mouse(x, y, sdk::xplm_MouseDown as c_int, false),
            PROBE_DRAG => surface.mouse(x, y, sdk::xplm_MouseDrag as c_int, false),
            PROBE_UP => surface.mouse(x, y, sdk::xplm_MouseUp as c_int, false),
            PROBE_WHEEL => surface.wheel(x, y, value as c_int),
            PROBE_HOVER => surface.hover(x, y),
            PROBE_CONTROL => found = Some(surface.control(value as u32)),
            PROBE_TAB => found = Some(surface.tab(value as usize)),
            PROBE_RESIZE => {
                // Keep the top left corner, as dragging the bottom right does.
                let [left, top, _, _] = self.host.geometry(window);
                if let Some(created) = self.host.windows.borrow().get(window as usize) {
                    LiveWindow::of(created).set_geometry(
                        left,
                        top,
                        left + x as c_int,
                        top - y as c_int,
                    );
                }
            }
            _ => return,
        }
        if let Some(found) = found {
            let [fx, fy] = found.unwrap_or([-1.0; 2]);
            self.probe.found_x.set_f32(fx);
            self.probe.found_y.set_f32(fy);
        }
        self.probe.count += 1.0;
        self.probe.done.set_f32(self.probe.count);
    }

    /// Publish what the test pointer's window shows.
    fn probe_state(&mut self) {
        let Some(window) = Probe::window(self.probe.window.get_f32()) else {
            return;
        };
        let [left, top, right, bottom] = self.host.geometry(window);
        self.probe.width.set_f32((right - left) as f32);
        self.probe.height.set_f32((top - bottom) as f32);
        self.probe.tab.set_f32(self.rt.study.tab as f32);
        self.probe
            .scroll
            .set_f32(self.surfaces[window as usize].scrolled());
    }
}

/// Test-pointer events, written to `test_pointer_event` with the window
/// (1 log, 2 systems, 3 breakers), x and y from the window's top left
/// and `value`. Resize takes the new width and height in x and y.
/// Control and tab look up where control or tab `value` was last drawn
/// and answer in `test_pointer_found_x` and `_y` (-1 when absent).
const PROBE_DOWN: i32 = 1;
const PROBE_DRAG: i32 = 2;
const PROBE_UP: i32 = 3;
const PROBE_WHEEL: i32 = 4;
const PROBE_RESIZE: i32 = 5;
const PROBE_HOVER: i32 = 6;
const PROBE_CONTROL: i32 = 7;
const PROBE_TAB: i32 = 8;

/// Test-only pointer input for the floating windows, for windows_card.py.
/// Nothing happens until a harness writes `test_pointer_event`. The window's
/// egui surface then gets the same calls the SDK's mouse, wheel and resize
/// callbacks make; synthetic OS input never reaches X-Plane windows.
struct Probe {
    window: OwnedDataRef,
    x: OwnedDataRef,
    y: OwnedDataRef,
    value: OwnedDataRef,
    event: OwnedDataRef,
    done: OwnedDataRef,
    found_x: OwnedDataRef,
    found_y: OwnedDataRef,
    width: OwnedDataRef,
    height: OwnedDataRef,
    tab: OwnedDataRef,
    scroll: OwnedDataRef,
    count: f32,
}

impl Probe {
    fn create() -> Result<Self, String> {
        let input = |name: &str| {
            OwnedDataRef::float(
                &format!("{PREFIX}test_pointer_{name}"),
                0.0,
                true,
                Some(written),
            )
        };
        let output = |name: &str| {
            OwnedDataRef::float(&format!("{PREFIX}test_pointer_{name}"), 0.0, false, None)
        };
        Ok(Self {
            window: input("window")?,
            x: input("x")?,
            y: input("y")?,
            value: input("value")?,
            event: input("event")?,
            done: output("done")?,
            found_x: output("found_x")?,
            found_y: output("found_y")?,
            width: output("width")?,
            height: output("height")?,
            tab: output("tab")?,
            scroll: output("scroll")?,
            count: 0.0,
        })
    }

    fn window(index: f32) -> Option<Window> {
        match index as i32 {
            1 => Some(Window::Log),
            2 => Some(Window::Systems),
            3 => Some(Window::Breakers),
            _ => None,
        }
    }
}

/// Create one hidden floating window drawn with egui. It opens at `size`.
/// It can grow to twice that and shrink to half the height, where the
/// content scrolls, but never below the width the layout was made for.
fn window(
    corner: [i32; 2],
    size: [i32; 2],
    title: &std::ffi::CStr,
    label: &'static str,
    handler: impl WindowHandler + 'static,
) -> Option<CallbackWindow> {
    let [left, top] = corner;
    let [width, height] = size;
    let created = CallbackWindow::create_panel(
        WindowParams {
            bounds: [left, top, left + width, top - height],
            visible: false,
            decoration: sdk::xplm_WindowDecorationRoundRectangle,
            layer: sdk::xplm_WindowLayerFloatingWindows,
        },
        label,
        handler,
    )?;
    let live = LiveWindow::of(&created);
    live.set_title(title);
    live.set_resizing_limits(width, height / 2, width * 2, height * 2);
    Some(created)
}

/// The engine-log, systems or breaker window.
struct Utility(Window);

impl Utility {
    /// A mouse event at desktop `x`, `y`, handed to the window's surface.
    fn mouse(&self, x: c_int, y: c_int, status: c_int, secondary: bool) -> c_int {
        let window = self.0;
        enter(|plugin| {
            let [left, top, _, _] = plugin.host.geometry(window);
            let surface = &mut plugin.surfaces[window as usize];
            surface.mouse((x - left) as f32, (top - y) as f32, status, secondary);
        });
        1
    }
}

impl WindowHandler for Utility {
    fn draw(&self, id: sdk::XPLMWindowID) {
        let window = self.0;
        enter(|plugin| {
            let page = match window {
                Window::Log => panel::page(&plugin.rt),
                Window::Systems => study::page(&plugin.rt),
                Window::Breakers => breaker_panel::page(&plugin.rt),
            };
            let bounds = plugin.host.geometry(window);
            let actions = plugin.surfaces[window as usize].draw(id, bounds, &page);
            for action in actions {
                match window {
                    Window::Log => {}
                    Window::Systems => study::apply(&mut plugin.rt, action),
                    Window::Breakers => breaker_panel::apply(&mut plugin.rt, action),
                }
            }
        });
    }
    fn click(&self, _: sdk::XPLMWindowID, x: c_int, y: c_int, status: c_int) -> c_int {
        self.mouse(x, y, status, false)
    }
    fn right_click(&self, _: sdk::XPLMWindowID, x: c_int, y: c_int, status: c_int) -> c_int {
        self.mouse(x, y, status, true)
    }
    fn cursor(&self, _: sdk::XPLMWindowID, x: c_int, y: c_int) -> sdk::XPLMCursorStatus {
        let window = self.0;
        enter(|plugin| {
            let [left, top, _, _] = plugin.host.geometry(window);
            plugin.surfaces[window as usize].hover((x - left) as f32, (top - y) as f32);
        });
        sdk::xplm_CursorArrow as sdk::XPLMCursorStatus
    }
    /// The wheel scrolls the window's content and never changes a control.
    fn wheel(
        &self,
        _: sdk::XPLMWindowID,
        x: c_int,
        y: c_int,
        wheel: c_int,
        clicks: c_int,
    ) -> c_int {
        if wheel != 0 {
            return 1;
        }
        let window = self.0;
        enter(|plugin| {
            let [left, top, _, _] = plugin.host.geometry(window);
            plugin.surfaces[window as usize].wheel((x - left) as f32, (top - y) as f32, clicks);
        });
        1
    }
    fn key(
        &self,
        _: sdk::XPLMWindowID,
        key: c_char,
        flags: sdk::XPLMKeyFlags,
        virtual_key: c_char,
        losing_focus: bool,
    ) {
        let window = self.0;
        enter(|plugin| {
            plugin.surfaces[window as usize].key(key as u8, virtual_key as u8, flags, losing_focus);
        });
    }
}

/// One of the plugin's own commands. Every phase is consumed.
extern "C" fn command_pressed(
    _: sdk::XPLMCommandRef,
    phase: sdk::XPLMCommandPhase,
    refcon: *mut c_void,
) -> c_int {
    if phase == sdk::xplm_CommandBegin as sdk::XPLMCommandPhase {
        let identifier = Command::identifier_from_refcon(refcon);
        enter(|plugin| {
            if let Some(&action) = plugin.actions.get(identifier) {
                commands::dispatch(&mut plugin.rt, action);
            }
        });
    } else if phase == sdk::xplm_CommandEnd as sdk::XPLMCommandPhase {
        let identifier = Command::identifier_from_refcon(refcon);
        enter(|plugin| {
            if matches!(
                plugin.actions.get(identifier),
                Some(Action::Standby(knob::PUSH))
            ) {
                plugin.rt.standby.knob.release();
            }
        });
    }
    0
}

/// The preflight check can withhold a new on-ground engagement.
/// Confirmed LVL can keep the active VS channel on a pilot VS press.
/// A confirmed ground TO can arm NAV or FLC for the climb.
extern "C" fn afcs_control(
    _: sdk::XPLMCommandRef,
    phase: sdk::XPLMCommandPhase,
    refcon: *mut c_void,
) -> c_int {
    let index = Command::identifier_from_refcon(refcon);
    let begin = phase == sdk::xplm_CommandBegin as sdk::XPLMCommandPhase;
    let end = phase == sdk::xplm_CommandEnd as sdk::XPLMCommandPhase;
    if let Some(key) = index.checked_sub(disconnect::SWITCHES.len()) {
        let consumed = enter(|plugin| {
            let rt = &mut plugin.rt;
            if let Some(offset) = key.checked_sub(vertical::KEYS.len()) {
                if let Some(&(name, axis)) = approach::KEYS.get(offset) {
                    if !end {
                        rt.instruments.approach.input(axis);
                    }
                    return departure::control(rt, name, axis, begin, end)
                        || level::select_vs(rt, name, begin, end);
                }
            } else {
                if !end {
                    rt.instruments.approach.input(approach::Axis::Pitch);
                }
                if departure::select(rt, key, begin, end) {
                    return true;
                }
                if !end {
                    vertical::observe(rt, key, begin);
                }
            }
            false
        })
        .unwrap_or(false);
        return i32::from(!consumed);
    }
    let consumed = enter(|plugin| {
        if !end {
            plugin.rt.instruments.approach.input(approach::Axis::Both);
        }
        if begin
            && let Some(&(name, control)) = disconnect::SWITCHES.get(index)
            && (control == sr20g6_core::afcs::Control::Manual
                || name == "sim/autopilot/ap_disc_trim_interrupt")
        {
            plugin.rt.instruments.departure.cancel();
        }
        disconnect::consume(&mut plugin.rt, index, begin, end)
    })
    .unwrap_or(false);
    i32::from(!consumed)
}

/// The simulator is starting the engine for the pilot. Always passed on.
extern "C" fn automatic_start(
    _: sdk::XPLMCommandRef,
    phase: sdk::XPLMCommandPhase,
    _: *mut c_void,
) -> c_int {
    if phase == sdk::xplm_CommandBegin as sdk::XPLMCommandPhase {
        enter(|plugin| models::automatic_start(&mut plugin.rt));
    }
    1
}

/// A display key the page logic listens to. Passed on unless it says otherwise.
extern "C" fn key_pressed(
    _: sdk::XPLMCommandRef,
    phase: sdk::XPLMCommandPhase,
    refcon: *mut c_void,
) -> c_int {
    let phase = if phase == sdk::xplm_CommandBegin as sdk::XPLMCommandPhase {
        KeyPhase::Begin
    } else if phase == sdk::xplm_CommandEnd as sdk::XPLMCommandPhase {
        KeyPhase::End
    } else {
        KeyPhase::Continue
    };
    let index = Command::identifier_from_refcon(refcon);
    enter(|plugin| eis::key_event(&mut plugin.rt, index, phase)).unwrap_or(1)
}

/// Other software wrote one of the writable datarefs.
fn written() {
    enter(Plugin::probe);
}

extern "C" fn before_physics(_: f32, _: f32, _: c_int, _: *mut c_void) -> f32 {
    enter(|plugin| {
        engine::flight_loop(&mut plugin.rt);
        cas::hold(&mut plugin.rt);
    });
    -1.0
}

extern "C" fn after_physics(_: f32, _: f32, _: c_int, _: *mut c_void) -> f32 {
    enter(|plugin| {
        engine::display(&mut plugin.rt);
        plugin.play();
    });
    -1.0
}

pub(crate) fn start() -> bool {
    enable_feature("XPLM_USE_NATIVE_PATHS");
    match Plugin::load() {
        Ok(plugin) => {
            STATE.with(|slot| slot.replace(Some(plugin)));
            enter(|_| ());
            true
        }
        Err(reason) => {
            if !reason.is_empty() {
                xplm::debug_string(&c_string(&format!("[SR20 G6] {reason}\n")));
            }
            false
        }
    }
}

fn standby_screen() -> Option<(CustomAvionics, screen::Panel)> {
    let panel = screen::Panel::load()?;
    let device = CustomAvionics::create_panel(
        AvionicsParams {
            id: c"SR20_MD302",
            name: c"SR20 G6 standby",
            size: screen::SIZE.map(i32::from),
            on_demand: false,
        },
        "SR20 G6 standby display",
        || {
            enter(|plugin| {
                if let Some((_, panel)) = &mut plugin.standby {
                    panel.draw(&mut plugin.rt);
                }
            });
        },
        |_, ambient, _| {
            // The internal battery is independent of all native bus indices.
            // Use the SDK's photocell recommendation plus the manual bias.
            STATE
                .with(|slot| slot.with_mut(|p| (ambient + p.rt.standby.knob.bias).clamp(0.025, 1.)))
                .unwrap_or(ambient)
        },
    )?;
    Some((device, panel))
}

fn release_standby(plugin: &mut Plugin) {
    plugin.rt.standby.glass.device = false;
    plugin.standby = None;
}

pub(crate) fn stop() {
    enter(|plugin| {
        plugin.loops = None;
        plugin.mute();
        release_standby(plugin);
        engine::stop(&mut plugin.rt, &mut plugin.display);
    });
    STATE.with(|slot| slot.replace(None));
}

pub(crate) fn enable() -> bool {
    enter(|plugin| {
        engine::enable(&mut plugin.rt);
        let Ok(after) = PhaseFlightLoop::after_physics(Some(after_physics)) else {
            return false;
        };
        let Ok(before) = FlightLoop::register(Some(before_physics), -1.0) else {
            return false;
        };
        plugin.loops = Some((after, before));
        eis::start(&mut plugin.rt, &mut plugin.display);
        if plugin.rt.standby.glass.available && plugin.standby.is_none() {
            plugin.standby = standby_screen();
        }
        plugin.rt.standby.glass.device = plugin.standby.is_some();
        if !plugin.rt.standby.glass.device {
            plugin
                .rt
                .sim
                .log("[SR20 G6] Standby screen unavailable. Using native panel.\n");
        }
        true
    })
    .unwrap_or(false)
}

pub(crate) fn disable() {
    enter(|plugin| {
        plugin.loops = None;
        plugin.mute();
        release_standby(plugin);
        engine::disable(&mut plugin.rt, &mut plugin.display);
    });
}

pub(crate) fn receive_message(from: sdk::XPLMPluginID, message: c_int, parameter: *mut c_void) {
    if from != sdk::XPLM_PLUGIN_XPLANE as sdk::XPLMPluginID {
        return;
    }
    // The parameter is the bank. Only the first one carries these buses.
    if parameter as usize == sdk::xplm_MasterBank as usize {
        match u32::try_from(message) {
            Ok(sdk::XPLM_MSG_FMOD_BANK_UNLOADING) => {
                enter(Plugin::mute);
                return;
            }
            Ok(sdk::XPLM_MSG_FMOD_BANK_LOADED) => {
                enter(|plugin| plugin.speaker.renew());
                return;
            }
            _ => {}
        }
    }
    let user = parameter.is_null();
    let message = match u32::try_from(message) {
        Ok(sdk::XPLM_MSG_AIRPORT_LOADED) => Message::AirportLoaded,
        Ok(sdk::XPLM_MSG_PLANE_LOADED) => Message::PlaneLoaded { user },
        Ok(sdk::XPLM_MSG_PLANE_UNLOADED) => Message::PlaneUnloaded { user },
        _ => return,
    };
    enter(|plugin| engine::message(&mut plugin.rt, message));
}
