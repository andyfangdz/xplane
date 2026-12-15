//! Drawing of the display pages: the engine strip, the full engine page, the
//! fuel entry and weight-and-balance pages, and the dial page under them.
//!
//! Each display callback first does its side effects on the runtime, then
//! describes the page as a [`Scene`] (static artwork on the cached
//! background layer, readings on the live indication layer) and an
//! [`EngineFrame`] for the dial page. [`Graphics`] paints both with the
//! shared G1000 widgets onto an off-screen page per display and copies it
//! onto the display. Tests read the description without painting.
mod cas;
mod dials;
mod display;
mod electrical;
mod fuel;
mod graphics;
mod scene;
mod strip;
mod wb_graph;
mod wb_load;
mod wb_page;

pub use graphics::Graphics;
pub use scene::Scene;

use crate::{eis::logic, runtime::Runtime};
use display::{BLACK, Band, Pen, limits};
use sr20g6_core::eis::{View, target};

/// State owned by the drawing code.
#[derive(Clone, Debug, Default)]
pub struct Extra {}

/// What the dial page shows this frame.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct EngineFrame {
    /// Power, RPM, manifold pressure, fuel flow, oil temperature and oil pressure.
    pub values: [f32; 6],
    /// The colour of each.
    pub colors: [u32; 6],
    /// Top of the fuel flow scale.
    pub top: f32,
    /// Handbook fuel flow target, or 0.
    pub target: f32,
    /// Which values flash.
    pub flash: u32,
    /// Cylinder head temperatures.
    pub cht: [f32; 4],
    /// Exhaust gas temperatures.
    pub egt: [f32; 4],
    /// Peak exhaust temperatures found by lean assist.
    pub peaks: [f32; 4],
    /// First cylinder to peak, or -1.
    pub first: i32,
    /// Last cylinder to peak, or -1.
    pub last: i32,
    /// Cylinder in focus.
    pub focus: i32,
    /// Whether the cylinder columns are decluttered.
    pub declutter: u32,
}

/// Fill in the dial page's readings, colours and lean assist marks.
pub fn indications(rt: &Runtime, frame: &mut EngineFrame, lean: f64) {
    let e = &rt.eis;
    let f = &rt.flight;
    let mut channel = |i: usize, raw: f64, band: Band, unavailable: bool| {
        frame.values[i] = if e.bad_gea || unavailable || band == Band::Invalid {
            f32::NAN
        } else {
            raw as f32
        };
        // The dial page takes ARGB; the page pens in `display` hold ABGR.
        frame.colors[i] = if band == Band::Red {
            0xffff0000
        } else if band == Band::Yellow {
            0xffffff00
        } else {
            0xffffffff
        };
    };
    channel(
        0,
        f.power_pct,
        limits::power(f.power_pct),
        e.bad_rpm || e.bad_map,
    );
    channel(1, f.rpm, limits::rpm(f.rpm, &e.delays), e.bad_rpm);
    channel(2, f.map_inhg, limits::manifold(f.map_inhg), e.bad_map);
    channel(
        3,
        f.gph,
        limits::flow(f.gph, limits::FLOW_SCALE.green_high),
        e.bad_flow,
    );
    channel(4, f.oil_f, limits::oil_temp(f.oil_f), e.bad_oil_t);
    channel(
        5,
        e.oil_psi,
        limits::oil_pressure(e.oil_psi, if e.bad_rpm { f64::NAN } else { f.rpm }),
        e.bad_oil_p,
    );
    frame.top = if e.bad_adc || e.bad_gea || e.bad_flow {
        0.0
    } else {
        f.climb_flow as f32
    };
    frame.target = lean as f32;
    frame.flash = u32::from(e.flash_seconds < 0.5);
    for i in 0..4 {
        frame.cht[i] = if e.bad_gea || e.bad_cht {
            f32::NAN
        } else {
            f.cht_f[i] as f32
        };
        frame.egt[i] = if e.bad_gea || e.bad_egt {
            f32::NAN
        } else {
            f.egt_f[i] as f32
        };
        frame.peaks[i] = if e.assist.found[i] {
            e.assist.high[i] as f32
        } else {
            f32::NAN
        };
    }
    // The first of the hottest cylinders.
    let mut hot = 0;
    for i in 1..4 {
        if f.egt_f[hot] < f.egt_f[i] {
            hot = i;
        }
    }
    frame.first = e.assist.first;
    frame.last = e.assist.last;
    // -2 keeps the peak marks without singling out a tied cylinder.
    frame.focus = if !e.assist.on {
        -1
    } else if e.assist.count == 0 {
        hot as i32
    } else if e.assist.first < 0 {
        -2
    } else {
        e.assist.first
    };
    frame.declutter = u32::from(e.declutter);
}

/// Which of the plugin's pages a display shows this frame.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Shown {
    /// The engine strip: beside the map, or the backup strip in reversion.
    Strip,
    /// The fuel entry or weight-and-balance page, with the strip.
    Editor,
    /// The full engine page with the dial page.
    Engine,
    /// The percent power field at the top of the pilot's normal display.
    Power,
}

impl Shown {
    /// The display rectangle the page covers: left, top, right, bottom.
    pub fn region(self) -> [u16; 4] {
        match self {
            Self::Strip => [0, 57, 151, 742],
            // The weight-and-balance title sits in the centre title band.
            Self::Editor => [0, 33, 1024, 768],
            Self::Engine => [0, 57, 1024, 768],
            // Inside the field's border, around the simulator's own text.
            Self::Power => strip::POWER_FIELD,
        }
    }
}

/// What a display shows this frame, described without painting.
#[derive(Clone, Debug, PartialEq)]
pub struct Composition {
    pub shown: Shown,
    pub scene: Scene,
    /// The dial page's readings, on the full engine page only.
    pub dials: Option<EngineFrame>,
    /// The crew alerting window and its softkey, all on the live layer.
    pub cas: Scene,
    /// Further rectangles to copy: the crew alerting window and its softkey.
    pub extra: Vec<[u16; 4]>,
}

/// Choose and describe the plugin's part of a display. None leaves the
/// display to the simulator.
pub fn draw(rt: &mut Runtime, pilot: bool) -> Option<Composition> {
    let view = logic::current_view(rt, pilot);
    render(rt, pilot, view)
}

/// [`draw`] for a view already chosen: the per-callback side effects, then
/// the description from the runtime as they left it.
fn render(rt: &mut Runtime, pilot: bool, view: View) -> Option<Composition> {
    let here = cas_here(rt, pilot, view);
    if pilot {
        rt.cas.on_pfd = here;
    }
    let shown = decide(rt, pilot, view)?;
    let mut c = compose(rt, shown);
    if here {
        cas::draw(&mut c, rt, rt.eis.flash_seconds);
        rt.cas.draws += 1.0;
    }
    Some(c)
}

/// Whether a display shows the crew alerting window: the pilot display in
/// normal and reversionary mode, and the multifunction display in
/// reversion when the pilot display is dark (POH 7).
fn cas_here(rt: &Runtime, pilot: bool, view: View) -> bool {
    match view {
        View::Power => pilot,
        View::BackupStrip => pilot || !rt.cas.display[0],
        _ => false,
    }
}

/// The side effects of one display callback: cancel the editor or lean
/// assist when the multifunction display leaves them, drop a failed GPS
/// source, and count the draw. Every callback that shows a page counts; the
/// pilot display's percent power field is not a page and has no counter.
fn decide(rt: &mut Runtime, pilot: bool, view: View) -> Option<Shown> {
    if view == View::Power {
        // Only the pilot's display has the field.
        return pilot.then_some(Shown::Power);
    }
    // A pilot display draw must never cancel the editor or lean assist on
    // the multifunction display.
    let home = if rt.eis.editor.from_map {
        View::Compact
    } else {
        View::Engine
    };
    if !pilot && view != home && (rt.eis.editor.stage != 0 || rt.eis.assist.on || rt.eis.declutter)
    {
        logic::reset_keys(rt);
    }
    if view == View::Stock {
        return None;
    }
    // A fault can arrive after sampling, even while paused. Only invalidate
    // here; recovery waits for the flight loop.
    if !pilot && rt.eis.gps_sources > 0.0 && logic::receiver_paths(rt) == 0 {
        rt.eis.gps_sources = 0.0;
        rt.eis.forecast = Default::default();
        rt.eis.stats.range = f64::NAN;
        rt.eis.stats.economy = f64::NAN;
        logic::report_fuel(rt);
        logic::update_wb(rt);
    }
    if view == View::BackupStrip {
        if pilot {
            rt.eis.pfd_draws += 1.0;
        } else {
            rt.eis.backup_draws += 1.0;
        }
        return Some(Shown::Strip);
    }
    if view == View::Compact && rt.eis.editor.stage == 0 {
        rt.eis.compact_draws += 1.0;
        return Some(Shown::Strip);
    }
    rt.eis.full_draws += 1.0;
    Some(if rt.eis.editor.stage != 0 {
        Shown::Editor
    } else {
        Shown::Engine
    })
}

/// Describe a page from the runtime, without changing it.
fn compose(rt: &Runtime, shown: Shown) -> Composition {
    let e = &rt.eis;
    let lean = if e.bad_gea || e.bad_flow || e.bad_map || e.bad_rpm || e.bad_adc || e.bad_oat {
        0.0
    } else {
        target(
            rt.flight.running != 0.0,
            rt.flight.power_pct,
            &rt.flight.cruise,
        )
    };
    let mut scene = Scene::default();
    let mut p = Pen::new(&mut scene, e.flash_seconds);
    let mut dials = None;
    match shown {
        Shown::Power => strip::power_field(&mut p, rt),
        Shown::Strip => strip::narrow(&mut p, rt, lean, &e.delays, false),
        Shown::Editor => {
            p.rect(0.0, 57.0, 1024.0, 742.0, BLACK);
            p.softkey(1, "", false);
            strip::narrow(&mut p, rt, lean, &e.delays, true);
            if e.editor.stage == 1 {
                fuel::draw_fuel(&mut p, &e.editor);
            } else {
                wb_page::paint(&mut p, rt, &e.editor, &e.calculation, &e.sheet_result);
            }
        }
        Shown::Engine => {
            let mut frame = EngineFrame::default();
            indications(rt, &mut frame, lean);
            dials = Some(frame);
            engine_page(&mut p, rt);
        }
    }
    Composition {
        shown,
        scene,
        dials,
        cas: Scene::default(),
        extra: Vec::new(),
    }
}

/// The full engine page around the dial page.
fn engine_page(p: &mut Pen, rt: &Runtime) {
    let e = &rt.eis;
    p.rect(0.0, 57.0, 1024.0, 742.0, BLACK);
    p.softkey(1, "", false);
    p.frame(19.0, 281.0, 676.0, 552.0, "Engine Temperatures");
    p.frame(690.0, 281.0, 1010.0, 454.0, "Electrical");
    electrical::electrical(p, rt, &e.delays);
    p.frame(690.0, 469.0, 797.0, 639.0, "Fuel Qty");
    p.frame(801.0, 469.0, 1010.0, 639.0, "Fuel Calculation");
    display::tanks_page(p, rt);
    display::fuel_calculation(p, rt);
    p.live(|p| display::fuel_messages(p, rt));
    p.frame(690.0, 655.0, 1010.0, 730.0, "Air Data");
    display::air_data(p, rt);
    p.softkey(1, "ENGINE", true);
    p.softkey(4, "DCLTR", e.declutter);
    if !e.bad_gea && !e.bad_egt && !e.bad_flow {
        p.softkey(6, "ASSIST", e.assist.on);
    }
    if logic::can_set_fuel(rt) {
        p.softkey(11, "FUEL-W&B", false);
    } else if e.bad_flow && !e.bad_gea {
        p.softkey(11, "W&B", false);
    }
}

#[cfg(test)]
mod tests;
