//! Two 320 × 248 panels from a single XPLM custom device. Each pane has
//! the aspect ratio of its physical window. Panel commands, fonts, textures
//! and clipping use the same renderer as the legacy Garmin overlays.
use super::{
    Mode, Runtime,
    glass::{self, Reading},
    knob::{Knob, Page as View},
};
use sr20g6_core::md302::Md302;
use std::time::Duration;
use xplane_g1000::{
    DISPLAY_SIZE,
    FontSize::{self, Large, Medium, Small},
    Layer, Page, ProFont, TextAlign,
    widgets::{
        InstrumentFont, Renderer,
        egui::{Color32 as Color, Painter, Pos2, Rect, Shape, Stroke, pos2},
    },
};

mod attitude;
mod messages;
mod tapes;

pub const SIZE: [u16; 2] = [640, 248];
const WHITE: Color = Color::WHITE;
const BLACK: Color = Color::from_rgb(7, 8, 10);
const RED: Color = Color::from_rgb(255, 30, 30);
const GREEN: Color = Color::from_rgb(106, 237, 55);
const YELLOW: Color = Color::from_rgb(252, 231, 56);
const BLUE: Color = Color::from_rgb(23, 92, 167);
const GREY: Color = Color::from_rgb(177, 180, 187);

struct Pane<'a> {
    painter: Painter,
    font: &'a InstrumentFont,
    x: f32,
}

impl Pane<'_> {
    fn at(&self, x: f32, y: f32) -> Pos2 {
        pos2(x + self.x, y)
    }

    fn rect(&self, l: f32, t: f32, r: f32, b: f32) -> Rect {
        Rect::from_min_max(self.at(l, t), self.at(r, b))
    }

    fn clip(&self, l: f32, t: f32, r: f32, b: f32) -> Self {
        Self {
            painter: self.painter.with_clip_rect(self.rect(l, t, r, b)),
            ..*self
        }
    }

    fn fill(&self, l: f32, t: f32, r: f32, b: f32, color: Color) {
        if r > l && b > t {
            self.painter.rect_filled(self.rect(l, t, r, b), 0., color);
        }
    }

    fn line(&self, a: [f32; 2], b: [f32; 2], width: f32, color: Color) {
        self.painter.line_segment(
            [self.at(a[0], a[1]), self.at(b[0], b[1])],
            Stroke::new(width, color),
        );
    }

    fn poly(&self, points: &[[f32; 2]], color: Color) {
        self.painter.add(Shape::convex_polygon(
            points.iter().map(|[x, y]| self.at(*x, *y)).collect(),
            color,
            Stroke::NONE,
        ));
    }

    // The y coordinate is the type baseline in screen pixels.
    fn text(&self, x: f32, y: f32, size: FontSize, ink: Color, label: &str) {
        self.font.text(
            &self.painter,
            self.at(x, y),
            size,
            TextAlign::Center,
            label,
            ink,
        );
    }

    fn cross(&self, l: f32, t: f32, r: f32, b: f32, width: f32) {
        self.line([l, t], [r, b], width, RED);
        self.line([l, b], [r, t], width, RED);
    }
}

pub struct Panel {
    renderer: Renderer,
    font: InstrumentFont,
    page: Page,
}

#[cfg(all(test, feature = "preview"))]
#[test]
#[ignore = "needs XPLANE_PATH and SR20G6_PREVIEW_DIR"]
fn preview_standby() {
    use std::{env, fs, path::PathBuf};
    let root = PathBuf::from(env::var_os("XPLANE_PATH").unwrap());
    let face = ProFont::load(&root).unwrap();
    let out = PathBuf::from(env::var_os("SR20G6_PREVIEW_DIR").unwrap());
    fs::create_dir_all(&out).unwrap();
    let save = |name: &str, m: &Md302, k: &Knob, reading: Reading| {
        let mut panel = Panel::new(&face).unwrap();
        panel.paint(m, k, reading);
        let px = panel.page.pixels().unwrap();
        assert_eq!(px.len(), 640 * 248 * 4);
        assert_eq!(px.chunks_exact(4).any(|p| p[1] > 120), m.mode != Mode::Off);
        fs::write(out.join(format!("standby-{name}-640x248.bgra")), px).unwrap();
    };
    let mut md = Md302::default();
    let mut k = Knob::default();
    let mut r = Reading {
        attitude: Some([0., 0., 0.]),
        heading: Some(221.8),
        ias: Some(0.),
        alt: Some(176.6),
        baro: Some(29.92),
        sync: true,
        trend_ft: 0.,
    };
    save("off", &md, &k, r);
    md.mode = Mode::Aircraft;
    save("parked", &md, &k, r);
    r.attitude = Some([4.1, 18., -0.4]);
    r.heading = Some(345.);
    r.ias = Some(93.4);
    r.alt = Some(2420.);
    r.trend_ft = 70.;
    save("flight", &md, &k, r);
    md.mode = Mode::Battery;
    r.sync = false;
    r.heading = None;
    r.attitude = Some([-2., -8., 1.]);
    k.green_s = 2.;
    save("battery", &md, &k, r);
    k.page = View::Menu;
    save("options", &md, &k, r);
    md.mode = Mode::Countdown;
    k.page = View::Shutdown;
    k.cursor = 1;
    save("power", &md, &k, r);
}

impl Panel {
    pub fn load() -> Option<Self> {
        let font = ProFont::load(&xplane_plugin::system_path()).ok()?;
        Self::new(&font)
    }

    fn new(face: &ProFont) -> Option<Self> {
        let renderer = Renderer::default();
        let font = InstrumentFont::new(renderer.context(), face);
        Some(Self {
            renderer,
            font,
            page: Page::new(SIZE, 0xff000000, Duration::from_millis(33))?,
        })
    }

    fn paint(&mut self, md: &Md302, k: &Knob, reading: Reading) -> bool {
        self.renderer.update(&mut self.page, |ui, layer| {
            if layer != Layer::Indications || md.mode == Mode::Off {
                return;
            }
            let pane = |x| {
                let p = Pane {
                    painter: ui.painter().clone(),
                    font: &self.font,
                    x,
                };
                p.clip(0., 0., 320., 248.)
            };
            let (left, right) = (pane(0.), pane(320.));
            if md.mode == Mode::Starting {
                messages::startup(&left, &right, md.start_s);
                return;
            }
            if md.failed {
                left.cross(12., 12., 308., 236., 10.);
                right.cross(12., 12., 308., 236., 10.);
                return;
            }
            match k.page {
                View::Menu | View::Edit | View::Battery => messages::menu(&left, md, k),
                View::Shutdown => messages::shutdown(&left, md, k),
                _ => {
                    attitude::paint(&left, md, k, reading);
                    if k.page == View::Brightness {
                        messages::brightness(&left, k.bias);
                    }
                }
            }
            tapes::paint(&right, k, reading);
        })
    }

    pub fn draw(&mut self, rt: &mut Runtime) {
        let s = &rt.standby;
        if self.paint(&s.model, &s.knob, glass::read(rt)) {
            // Page::blit uses the Garmin's top-left coordinate system.
            // Align its bottom edge with y=0 of the custom device.
            let [w, h] = SIZE;
            if self.page.blit([0, 0, w, h], [0, DISPLAY_SIZE[1] - h]) {
                rt.standby.glass.draws += 1;
            }
        }
    }
}
