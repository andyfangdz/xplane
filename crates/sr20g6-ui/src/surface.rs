//! One window's egui surface in X-Plane: input in, page drawn, actions out.
use crate::{
    page::Page,
    theme,
    view::{Action, ViewState},
};
use xplane_egui::{Geometry, Surface};
use xplane_plugin::{c_string, xplm};
use xplane_sdk_sys::XPLMWindowID;

/// The egui surface of one floating window.
pub struct WindowSurface {
    surface: Surface,
    view: ViewState,
    last_error: String,
    last_window: XPLMWindowID,
}

impl Default for WindowSurface {
    fn default() -> Self {
        Self::new()
    }
}

impl WindowSurface {
    pub fn new() -> Self {
        let surface = Surface::new();
        theme::apply(&surface.context);
        Self {
            surface,
            view: ViewState::default(),
            last_error: String::new(),
            last_window: std::ptr::null_mut(),
        }
    }

    /// Draw `page` into the window, whose left, top, right and bottom are
    /// `bounds` in global desktop boxels, and return what the pilot did since
    /// the last frame. A paint failure is logged once and still returns the
    /// actions.
    pub fn draw(&mut self, window: XPLMWindowID, bounds: [i32; 4], page: &Page) -> Vec<Action> {
        let [left, top, right, bottom] = bounds;
        let geometry = Geometry {
            left,
            top,
            right,
            bottom,
        };
        if right <= left || top <= bottom {
            return Vec::new();
        }
        self.last_window = window;
        let view = &mut self.view;
        let output = self
            .surface
            .window_frame(window, geometry, |ui| view.show(ui, page));
        let actions = self.view.take_actions();
        match self.surface.paint(window, geometry, output) {
            Ok(()) => self.last_error.clear(),
            Err(error) => {
                if error != self.last_error {
                    xplm::debug_string(&c_string(&format!("[SR20 G6] window: {error}\n")));
                    self.last_error = error;
                }
            }
        }
        actions
    }

    /// A mouse event in window coordinates (right and down from the top
    /// left). `phase` is the SDK's mouse status; `secondary` is a right click.
    pub fn mouse(&mut self, x: f32, y: f32, phase: i32, secondary: bool) {
        self.surface.mouse(
            x,
            y,
            phase,
            if secondary {
                egui::PointerButton::Secondary
            } else {
                egui::PointerButton::Primary
            },
        );
    }

    /// The pointer moved over the window, in window coordinates.
    pub fn hover(&mut self, x: f32, y: f32) {
        self.surface.mouse(x, y, 0, egui::PointerButton::Primary);
    }

    /// The wheel scrolls the content under the pointer and nothing else.
    pub fn wheel(&mut self, x: f32, y: f32, clicks: i32) {
        self.surface.scroll(x, y, clicks);
    }

    /// A key, or the loss of keyboard focus.
    pub fn key(&mut self, key: u8, virtual_key: u8, flags: i32, losing: bool) {
        self.surface.key(key, virtual_key, flags, losing);
    }

    /// Centre of control `id` as drawn in the last frame, in window
    /// coordinates. Used by the plugin's test pointer.
    pub fn control(&self, id: u32) -> Option<[f32; 2]> {
        let centre = self.view.hit_regions.get(&id)?.center();
        Some([centre.x, centre.y])
    }

    /// Centre of tab `index` as drawn in the last frame, in window
    /// coordinates. Used by the plugin's test pointer.
    pub fn tab(&self, index: usize) -> Option<[f32; 2]> {
        let centre = self.view.tab_regions.get(index)?.center();
        Some([centre.x, centre.y])
    }

    /// How far the body was scrolled down in the last frame, in points.
    pub fn scrolled(&self) -> f32 {
        self.view.body_scroll
    }

    /// Release held buttons and the keyboard when the window goes.
    pub fn hide(&mut self) {
        self.view.take_actions();
        self.surface.hide(self.last_window);
        self.last_window = std::ptr::null_mut();
    }
}
