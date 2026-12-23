//! MD302 pilot controls. Guide 9017846, flight mode and emergency operation.
//! Timing is in simulator seconds. No barometer writes from the menu.
use super::{Mode, Runtime};
use sr20g6_core::md302::Md302;

pub const PUSH: usize = 5;
pub const HPA_PER_INHG: f32 = 33.863_89;
pub const OPTIONS: [&str; 8] = [
    "ALT UNITS",
    "BARO UNITS",
    "SYMBOL",
    "ATT MASK",
    "ALT TREND",
    "INFO >",
    "EXIT MENU",
    "POWER OFF",
];
pub const VALUES: [&[&str]; 5] = [
    &["FEET", "METERS"],
    &["IN HG", "MBAR"],
    &["DELTA", "SPLIT", "TRADITIONAL"],
    &["OFF", "ON"],
    &["OFF", "ON"],
];

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(u8)]
pub enum Page {
    #[default]
    Flight,
    Brightness,
    Menu,
    Edit,
    Battery,
    Shutdown,
}

#[derive(Clone, Debug)]
pub struct Knob {
    pub page: Page,
    pub cursor: usize,
    pub choice: usize,
    pub settings: [usize; 5],
    pub bias: f32,
    pub green_s: f64,
    pub detents: i32,
    held: Option<f64>,
    timeout: f64,
}

impl Default for Knob {
    fn default() -> Self {
        Self {
            page: Page::Flight,
            cursor: 0,
            choice: 0,
            settings: [0, 0, 0, 0, 1],
            bias: 0.,
            green_s: 0.,
            detents: 0,
            held: None,
            timeout: 0.,
        }
    }
}

impl Knob {
    fn show(&mut self, page: Page) {
        self.page = page;
        self.timeout = 10.;
        self.held = None;
    }

    pub fn release(&mut self) {
        self.held = None;
    }

    pub fn tick(&mut self, md: &Md302, dt: f64) {
        self.green_s = (self.green_s - dt).max(0.);
        if !md.showing() {
            self.show(Page::Flight);
            self.bias = 0.;
            self.green_s = 0.;
        } else if md.mode == Mode::Countdown {
            if self.page != Page::Shutdown {
                self.show(Page::Shutdown);
                self.cursor = 1; // OFF highlighted until the pilot turns the knob.
            }
        } else if self.page == Page::Shutdown {
            self.show(Page::Flight);
        } else if let Some(seconds) = self.held {
            if seconds + dt >= 2. {
                self.cursor = 0;
                self.show(Page::Menu);
            } else {
                self.held = Some(seconds + dt);
            }
        } else if self.page != Page::Flight && self.page != Page::Battery {
            self.timeout -= dt;
            if self.timeout <= 0. {
                self.show(Page::Flight);
            }
        }
        if self.page == Page::Menu && !md.on_battery() {
            self.cursor = self.cursor.min(6);
        }
    }

    fn press(&mut self, md: &mut Md302) {
        match self.page {
            Page::Flight => {
                self.show(Page::Brightness);
                self.held = Some(0.);
            }
            Page::Brightness => self.show(Page::Flight),
            Page::Shutdown => {
                if self.cursor == 0 {
                    md.stay_on();
                } else {
                    md.power_off();
                }
                self.show(Page::Flight);
            }
            Page::Menu if self.cursor < VALUES.len() => {
                self.choice = self.settings[self.cursor];
                self.show(Page::Edit);
            }
            Page::Menu if self.cursor == 5 => self.show(Page::Battery),
            Page::Menu => {
                if self.cursor == 7 && md.on_battery() {
                    md.power_off();
                }
                self.show(Page::Flight);
            }
            Page::Edit => {
                self.settings[self.cursor] = self.choice;
                self.show(Page::Menu);
            }
            Page::Battery => self.show(Page::Menu),
        }
    }

    /// Return true only for a detent destined for the standby altimeter.
    fn turn(&mut self, right: bool, battery: bool) -> bool {
        self.detents = (self.detents + if right { 1 } else { -1 }).rem_euclid(16);
        let step = |v, n| if right { (v + 1) % n } else { (v + n - 1) % n };
        self.timeout = 10.;
        match self.page {
            Page::Flight => return true,
            Page::Brightness => {
                self.bias = (self.bias + if right { 0.05 } else { -0.05 }).clamp(-0.9, 0.9)
            }
            Page::Shutdown => self.cursor ^= 1,
            Page::Menu => self.cursor = step(self.cursor, if battery { 8 } else { 7 }),
            Page::Edit => self.choice = step(self.choice, VALUES[self.cursor].len()),
            Page::Battery => {}
        }
        false
    }
}

pub fn input(rt: &mut Runtime, index: usize) {
    let s = &mut rt.standby;
    if !s.bound || !s.model.showing() {
        return;
    }
    s.knob.tick(&s.model, 0.);
    if index == PUSH {
        s.knob.press(&mut s.model);
        return;
    }
    let right = index == 3;
    if !s.knob.turn(right, s.model.on_battery()) {
        return;
    }
    let sim = &*rt.sim;
    let baro = &s.glass.baro;
    if !baro.bound() || !baro.writable(sim) {
        return;
    }
    let reading = baro.scalar(sim);
    if !reading.is_finite() || (right && reading >= 31.) || (!right && reading <= 28.) {
        return;
    }
    if s.knob.settings[1] == 1 {
        let step = if right { 1. } else { -1. };
        let next = ((reading * HPA_PER_INHG).round() + step) / HPA_PER_INHG;
        sim.set_f(baro.handle, next.clamp(28., 31.));
    } else {
        let cmd = sim.find_command(if right {
            "sim/instruments/barometer_stby_up"
        } else {
            "sim/instruments/barometer_stby_down"
        });
        if cmd.is_null() {
            return;
        }
        sim.command_once(cmd);
    }
    s.knob.green_s = 2.;
}
