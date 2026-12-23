//! Painting the pages with the shared G1000 widgets: one off-screen page per
//! display, copied onto the display.
//!
//! Everything here runs on the simulator's main thread inside the display
//! overlays' draw callbacks.
use super::{Composition, EngineFrame, Shown, dials, draw};
use crate::runtime::Runtime;
use std::time::Duration;
use xplane_g1000::{
    DISPLAY_SIZE, DisplayTarget, FontSize, Layer, Page, ProFont, TextAlign,
    widgets::{
        CylinderBars, InstrumentFont, InstrumentPainter, LinearScale, Renderer, ScaleRail, color,
        egui::Pos2,
    },
};

const WHITE: u32 = 0xffffffff;
const CYAN: u32 = 0xff00ffff;
const RED: u32 = 0xffff0000;
const YELLOW: u32 = 0xffffff00;
/// The cylinder bar green of the Garmin pilot's guide figures.
const GREEN: u32 = 0xff7bc359;

/// The cylinder head or exhaust temperature columns of the dial page.
fn temperatures(draw: &InstrumentPainter, font: &InstrumentFont, s: &EngineFrame, head: bool) {
    let x = if head { 65. } else { 417. };
    let values = if head { &s.cht } else { &s.egt };
    // -1 turns lean assist off. -2 is an unresolved tie for the first peak.
    let assist = !head && s.focus != -1;
    // A tied first peak can leave a unique Last marker below the bars.
    let bottom = if assist && (s.first >= 0 || s.last >= 0) {
        509.
    } else {
        520.
    };
    let range = if head { [100., 500.] } else { [1000., 1600.] };
    let scale = LinearScale {
        range,
        positions: [bottom, 346.],
    };
    let text = |x: f32, y: f32, size, ink, what: &str| {
        font.text(
            &draw.painter,
            draw.point([x, y]),
            size,
            TextAlign::Center,
            what,
            color(ink),
        );
    };
    let small = FontSize::Small;
    let medium = FontSize::Medium;
    text(
        x,
        320.,
        medium,
        WHITE,
        if head { "CHT °F" } else { "EGT °F" },
    );
    if values.iter().any(|v| !v.is_finite()) {
        draw.line([x + 20., 349.], [x + 190., 519.], YELLOW, 3.);
        draw.line([x + 20., 519.], [x + 190., 349.], YELLOW, 3.);
        return;
    }
    if s.declutter != 0 && (!head || values.iter().all(|&v| v < 435.)) {
        return;
    }
    let rail = ScaleRail {
        x,
        scale,
        color: WHITE,
        width: 1.5,
        bands: if head {
            &[(465., 500., RED), (435., 465., YELLOW)]
        } else {
            &[]
        },
        band: [2., 6.],
    };
    rail.paint(draw);
    let marks = |major: bool| {
        (range[0] as i32..=range[1] as i32)
            .step_by(if head { 50 } else { 100 })
            .filter(move |tick| (tick % 100 == 0) == major)
            .map(|tick| tick as f32)
    };
    rail.ticks(draw, marks(true), 15., 1.5);
    rail.ticks(draw, marks(false), 8., 1.5);
    for tick in marks(true) {
        text(
            x - if head { 21. } else { 25. },
            scale.position(tick) + 6.,
            small,
            WHITE,
            &tick.to_string(),
        );
    }
    // Four wide bars, as the four-cylinder engine page of the pilot's guide.
    let bars = CylinderBars {
        first: x + 43.,
        pitch: 38.,
        width: 20.,
        scale,
    };
    for (i, &v) in values.iter().enumerate() {
        let cx = bars.center(i);
        let baseline = if i % 2 == 0 { 345. } else { 319. };
        let hot = head && v >= 435.;
        let band = if head && v > 465. {
            RED
        } else if hot {
            YELLOW
        } else if (head && v >= 240.) || (!head && (1000. ..=1600.).contains(&v)) {
            GREEN
        } else {
            WHITE
        };
        let digits = if hot { band } else { WHITE };
        let focus = assist && s.focus == i as i32;
        let peak = (assist && s.peaks[i].is_finite()).then_some((s.peaks[i], CYAN));
        // A dotted leader joins each bar to its number.
        bars.column(i, baseline + 4., WHITE)
            .paint(draw, v, band, peak);
        if focus {
            draw.rect(cx - 19., baseline - 14., 38., 17., CYAN);
            draw.rect(cx - 17., baseline - 12., 34., 13., 0xff000000);
            draw.rect(cx - 6., bottom + 2., 12., 15., CYAN);
        }
        let inverted = digits == RED && s.flash != 0;
        if inverted {
            draw.rect(cx - 15., baseline - 13., 30., 16., RED);
        }
        text(
            cx,
            baseline,
            small,
            if inverted { WHITE } else { digits },
            &format!("{v:.0}"),
        );
        text(
            cx,
            bottom + 14.,
            small,
            if focus { 0xff000000 } else { WHITE },
            &(i + 1).to_string(),
        );
        if assist && i as i32 == s.first {
            text(cx, 542., small, CYAN, "1st");
        }
        if assist && i as i32 == s.last {
            text(cx, 542., small, CYAN, "Last");
        }
    }
    if assist {
        text(630., 431., small, WHITE, "Δ PEAK");
        let delta = match usize::try_from(s.first).ok().filter(|&i| i < 4) {
            Some(i) => format!("{:+.0}", values[i] - s.peaks[i]),
            None => "---".to_owned(),
        };
        text(630., 458., medium, WHITE, &delta);
    }
}

/// One display's off-screen page and what its cached background shows.
struct Surface {
    page: Page,
    /// The page kind and scene whose background the page holds.
    cached: Option<(Shown, super::Scene)>,
}

impl Surface {
    fn new() -> Option<Self> {
        Some(Self {
            page: Page::new(DISPLAY_SIZE, 0, Duration::from_millis(33))?,
            cached: None,
        })
    }

    /// Repaint the background when it would differ, then the indications
    /// when they are due. Painting reads only the composition.
    fn paint(&mut self, renderer: &mut Renderer, font: &InstrumentFont, c: &Composition) -> bool {
        let same = self
            .cached
            .as_ref()
            .is_some_and(|(shown, scene)| *shown == c.shown && scene.same_background(&c.scene));
        if !same {
            self.page.invalidate();
            self.cached = Some((c.shown, c.scene.clone()));
        }
        renderer.update(&mut self.page, |ui, layer| {
            let draw = InstrumentPainter {
                painter: ui.painter().clone(),
                origin: Pos2::ZERO,
            };
            c.scene.paint(&draw, font, layer);
            c.cas.paint(&draw, font, layer);
            if let Some(s) = &c.dials {
                // The dial page sits over the full engine page's black field.
                let [l, t, r, b] = [0., 57., 1024., 553.];
                let draw = InstrumentPainter {
                    painter: ui.painter().with_clip_rect(
                        xplane_g1000::widgets::egui::Rect::from_min_max(
                            Pos2::new(l, t),
                            Pos2::new(r, b),
                        ),
                    ),
                    origin: Pos2::ZERO,
                };
                dials::paint(&draw, font, layer, s);
                if layer == Layer::Indications {
                    temperatures(&draw, font, s, true);
                    temperatures(&draw, font, s, false);
                }
            }
        })
    }
}

/// The renderer, the display font and one cached page per display.
///
/// Dropping it releases the pages, then the font. Drop the display overlays
/// that call it first.
pub struct Graphics {
    renderer: Renderer,
    font: InstrumentFont,
    mfd: Surface,
    pfd: Surface,
}

impl Graphics {
    /// Load the font and build the pages. None when the simulator cannot.
    pub fn load() -> Option<Self> {
        Self::with_font(&ProFont::load(&xplane_plugin::system_path()).ok()?)
    }

    /// Build the pages with an already loaded font.
    fn with_font(face: &ProFont) -> Option<Self> {
        let renderer = Renderer::default();
        let font = InstrumentFont::new(renderer.context(), face);
        Some(Self {
            renderer,
            font,
            mfd: Surface::new()?,
            pfd: Surface::new()?,
        })
    }

    /// Paint a composition onto one display's page. True when the page is
    /// ready to copy.
    fn paint(&mut self, pilot: bool, c: &Composition) -> bool {
        let surface = if pilot { &mut self.pfd } else { &mut self.mfd };
        surface.paint(&mut self.renderer, &self.font, c)
    }

    fn present(&mut self, rt: &mut Runtime, target: &mut DisplayTarget, pilot: bool) {
        let Some(c) = draw(rt, pilot) else {
            return;
        };
        if self.paint(pilot, &c) {
            let [l, t, r, b] = c.shown.region();
            let page = if pilot {
                &mut self.pfd.page
            } else {
                &mut self.mfd.page
            };
            target.blit(page, [l, t, r, b], [l, t]);
            for &[l, t, r, b] in &c.extra {
                target.blit(page, [l, t, r, b], [l, t]);
            }
        }
    }

    /// Draw over the multifunction display.
    pub fn mfd(&mut self, rt: &mut Runtime, target: &mut DisplayTarget) {
        self.present(rt, target, false);
    }

    /// Draw over the pilot's display.
    pub fn pfd(&mut self, rt: &mut Runtime, target: &mut DisplayTarget) {
        self.present(rt, target, true);
    }
}

#[cfg(all(test, feature = "preview"))]
impl Graphics {
    /// Offline: paint a composition and read the page back, top-down BGRA.
    pub(super) fn render_offline(face: &ProFont, pilot: bool, c: &Composition) -> Option<Vec<u8>> {
        let mut graphics = Self::with_font(face)?;
        graphics.paint(pilot, c);
        let page = if pilot {
            &graphics.pfd.page
        } else {
            &graphics.mfd.page
        };
        page.pixels().map(<[u8]>::to_vec)
    }
}
