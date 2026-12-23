use super::{
    EngineFrame, Shown,
    display::Pen,
    draw,
    fuel::draw_fuel,
    indications, render,
    scene::{Arc, Argb, Bar, Item, Rail, Scene, Shape, Tape},
    wb_graph::wb_graph,
};
use crate::runtime::{Runtime, testing::runtime};
use sr20g6_core::{
    eis::{View, data},
    wb::{self, Editor, Inputs, Plan, compute},
};
use xplane_g1000::{Display, FontSize, Layer, TextAlign};

const WHITE: Argb = 0xffffffff;
const RED: Argb = 0xffff0000;
const BAR_GREEN: Argb = 0xff00ff00;

/// The text runs of a scene with their layer and colour.
fn texts(scene: &Scene) -> Vec<(&str, Layer, Argb)> {
    scene
        .items
        .iter()
        .filter_map(|i| match &i.shape {
            Shape::Text { text, .. } => Some((text.as_str(), i.layer, i.ink)),
            _ => None,
        })
        .collect()
}

fn has_text(scene: &Scene, wanted: &str) -> bool {
    texts(scene).iter().any(|t| t.0 == wanted)
}

fn layer_of(scene: &Scene, wanted: &str) -> Layer {
    texts(scene)
        .into_iter()
        .find(|t| t.0 == wanted)
        .unwrap_or_else(|| panic!("{wanted}"))
        .1
}

/// Softkey labels by key number, with a trailing `*` when lit.
fn softkeys(scene: &Scene) -> [String; 13] {
    let mut keys: [String; 13] = Default::default();
    if let Some(row) = &scene.softkeys {
        for (i, key) in row.iter().enumerate() {
            keys[i + 1] = format!("{}{}", key.label, if key.lit { "*" } else { "" });
        }
    }
    keys
}

/// Left and right edge of a text run.
fn text_span(x: f32, size: FontSize, align: TextAlign, text: &str) -> [f32; 2] {
    let width = f32::from(size.cell()[0]) * text.chars().count() as f32;
    let left = align.left(x, width).round();
    [left, left + width]
}

/// Every point on the display, every run of text inside it, and every box
/// with its left edge left of its right and its top above its bottom.
fn assert_inside(scene: &Scene) {
    let point = |[x, y]: [f32; 2]| {
        assert!(
            (0.0..=1024.0).contains(&x) && (0.0..=768.0).contains(&y),
            "{x}, {y}"
        )
    };
    for item in &scene.items {
        match &item.shape {
            Shape::Fill(p) => {
                p.iter().copied().for_each(point);
                let axis_box = p.len() == 4
                    && p[0][0] == p[1][0]
                    && p[1][1] == p[2][1]
                    && p[2][0] == p[3][0]
                    && p[3][1] == p[0][1];
                if axis_box {
                    assert!(p[0][0] <= p[2][0] && p[0][1] <= p[1][1], "{p:?}");
                }
            }
            Shape::Strip(_, p) => p.iter().copied().for_each(point),
            Shape::Lines(_, p) => p.iter().flatten().copied().for_each(point),
            Shape::Text {
                x,
                y,
                size,
                align,
                text,
                vertical,
            } => {
                assert!(!text.is_empty() && text.len() < 80);
                if !vertical {
                    let [l, r] = text_span(*x, *size, *align, text);
                    point([l, *y]);
                    point([r, *y]);
                    point([l, *y - f32::from(size.baseline())]);
                }
            }
            Shape::Spaced {
                x,
                y,
                size,
                spacing,
                text,
            } => {
                assert!(!text.is_empty() && text.len() < 80);
                point([*x, *y - f32::from(size.baseline())]);
                point([x + spacing.span(text) + f32::from(size.cell()[0]), *y]);
            }
            Shape::Column { x, positions, .. } => {
                point([*x, positions[0]]);
                point([*x, positions[1]]);
            }
            Shape::Bar(bar, _) => bar.scale.positions.iter().for_each(|&x| point([x, bar.y])),
            Shape::Tape(tape, _) => tape
                .scale
                .positions
                .iter()
                .for_each(|&y| point([tape.x, y])),
            Shape::Arc(arc, _) => {
                let reach = arc.rim[0] + arc.rim[1];
                point([arc.center[0] - reach, arc.center[1] - reach]);
                point([arc.center[0] + reach, arc.center[1]]);
            }
            Shape::Rail(rail) => rail
                .scale
                .positions
                .iter()
                .for_each(|&y| point([rail.x, y])),
        }
    }
}

/// The gauges of a scene's cached layer and the readings of its live layer.
#[derive(Default)]
struct Gauges<'a> {
    bars: Vec<&'a Bar>,
    tapes: Vec<&'a Tape>,
    arcs: Vec<&'a Arc>,
    rails: Vec<&'a Rail>,
    /// Bar, tape and arc pointers in drawing order: reading and colour.
    pointers: Vec<(f32, Argb)>,
    /// Cylinder columns: centre, width, reading and colour.
    columns: Vec<(f32, f32, f32, Argb)>,
}

fn gauges(scene: &Scene) -> Gauges<'_> {
    let mut found = Gauges::default();
    for item in &scene.items {
        let cached = item.layer == Layer::Background;
        match &item.shape {
            Shape::Bar(bar, None) if cached => found.bars.push(bar),
            Shape::Tape(tape, None) if cached => found.tapes.push(tape),
            Shape::Arc(arc, None) if cached => found.arcs.push(arc),
            Shape::Rail(rail) if cached => found.rails.push(rail),
            Shape::Bar(_, Some(v)) | Shape::Tape(_, Some(v)) | Shape::Arc(_, Some(v))
                if !cached =>
            {
                found.pointers.push((*v, item.ink))
            }
            Shape::Column {
                x, width, value, ..
            } if !cached => found.columns.push((*x, *width, *value, item.ink)),
            Shape::Bar(..) | Shape::Tape(..) | Shape::Arc(..) | Shape::Rail(..) => {
                panic!("gauge on the wrong layer: {item:?}")
            }
            Shape::Column { .. } => panic!("cached column: {item:?}"),
            _ => {}
        }
    }
    found
}

fn fuel_scene(m: &Editor) -> Scene {
    let mut scene = Scene::default();
    draw_fuel(&mut Pen::new(&mut scene, 0.0), m);
    scene
}

#[test]
fn fuel_entry_editor_and_page() {
    let mut data = Plan::default();
    let mut m = Editor::default();
    m.open(20.0, &data, false, false);
    assert_eq!(m.stage, 0);
    data.import(180.0, 240.0, 0.0);
    m.open(f64::NAN, &data, false, false);
    assert_eq!(m.stage, 0);
    m.open(32.4, &data, false, false);
    assert_eq!(m.stage, 1);
    let scene = fuel_scene(&m);
    assert_inside(&scene);
    let keys = softkeys(&scene);
    assert!(keys[2] == "FULL" && keys[3] == "TABS" && keys[10] == "UNDO" && keys[11] == "W&B");
    assert!(has_text(&scene, "32.4") && has_text(&scene, "+0.0"));
    assert!(has_text(&scene, "56 GAL") && has_text(&scene, " 0 GAL"));
    assert!(!m.key(2) && m.proposed == 56.0);
    assert!(has_text(&fuel_scene(&m), "+23.6"));
    assert!(!m.key(13) && m.proposed == 56.0);
    assert!(!m.key(3) && m.proposed == 26.0);
    assert!(!m.key(13) && m.proposed == 27.0);
    assert!(!m.key(15) && m.proposed == 37.0);
    assert!(!m.key(16) && m.proposed == 27.0);
    assert!(!m.key(14) && m.proposed == 26.0);
    assert!(!m.key(11) && m.stage == 2);
    let calc = compute(&m.inputs(40.0, 8.0, 12.0, 1.0, true));
    assert!(calc.current.lb == 2712.0 && calc.takeoff.lb == 2751.0 && calc.landing.lb == 2640.0);
    assert!(!m.key(7) && m.stage == 1 && m.proposed == 26.0);
    assert!(has_text(&fuel_scene(&m), "+0.0"));
    assert!(!m.key(2) && has_text(&fuel_scene(&m), "+30.0"));
    assert!(!m.key(10) && m.stage == 1 && m.proposed == 26.0 && m.changed_fuel);
    assert!(!m.key(18) && m.stage == 0 && m.proposed == 32.4 && !m.changed_fuel);
    assert!(!m.key(17));
    m.open(0.2, &data, false, false);
    assert!(!m.key(16) && m.proposed == 0.0);
    assert!(!m.key(17) && m.stage == 2);
    assert!(!m.key(18) && m.stage == 0 && m.proposed == 0.2);
    for commit in [11, 17] {
        m.open(13.0, &data, false, false);
        assert!(!m.key(2) && !m.key(17) && m.key(commit));
        assert!(m.proposed == 56.0 && m.changed_fuel);
    }
    m.open(32.0, &data, true, true);
    assert!(m.stage == 2 && m.from_map && !m.changed_fuel);
    let calc = compute(&m.inputs(40.0, 8.0, 12.0, 1.0, true));
    assert!(calc.current.lb == 2796.0 && calc.ramp.lb == 2844.0 && calc.landing.lb == 2724.0);
    assert!(!m.key(3) && m.graph && !m.zoom);
    assert!(!m.key(3) && m.graph && m.zoom);
    assert!(!m.key(11) && !m.graph && !m.zoom);
    assert!(!m.key(19) && m.field == 7);
    assert!(!m.key(15) && m.field == 6);
    for digit in [23, 23] {
        assert!(!m.key(digit));
    }
    assert!(m.plan.reserve_lb == 33.0 && !m.key(17) && m.field == 0);
    assert!(!m.key(13) && m.editing && m.plan.load[0] == 181.0);
    assert!(!m.key(18) && !m.editing && m.plan.load[0] == 180.0);
    for digit in [21, 27, 25] {
        assert!(!m.key(digit));
    }
    assert!(m.plan.load[0] == 175.0 && !m.key(17) && !m.editing);
    assert_eq!(m.field, 1);
    assert!(!m.key(16) && m.field == 0);
    assert!(!m.key(16) && m.field == 6);
    assert_eq!(m.plan.reserve_gal(), 5.5);
    assert!(!m.key(15) && m.field == 0);
    assert!(!m.key(19) && m.field == -1);
    assert!(m.key(11) && !m.changed_fuel && m.plan.load[0] == 175.0 && data.load[0] == 180.0);
    let mut saved = m.plan;
    saved.import(180.0, 240.0, 0.0);
    assert!(saved.load[0] == 175.0 && saved.reserve_gal() == 5.5);
    saved.import(360.25, 445.3, 130.1);
    assert!(
        saved.load[0] + saved.load[1] == 360.25
            && saved.load[2] + saved.load[3] + saved.load[4] == 445.3
    );
    assert!(saved.load[5] == 130.1 && saved.reserve_gal() == 5.5);
    saved.import(0.0, f64::NAN, 0.0);
    assert!(!saved.valid);
}

/// What the graph check reads back from the shapes, in top-down display
/// texels, so it covers the chart projection.
#[derive(Default)]
struct Capture {
    lower: [f32; 2],
    upper: [f32; 2],
    triangle: [f32; 2],
    diamond: [f32; 2],
    square: [f32; 2],
    start: [f32; 2],
    end: [f32; 2],
    triangle_open: bool,
    square_open: bool,
}

impl Capture {
    fn record(&mut self, ink: Argb, p: &[[f32; 2]], stroke: bool) {
        let n = p.len();
        // The first closed rectangle is the graph border; the key comes later.
        if stroke && n == 5 && self.upper[0] == 0.0 {
            self.upper = p[1];
            self.lower = p[3];
        }
        if ink != BAR_GREEN || p[0][1] > self.lower[1] {
            return;
        }
        if stroke && n > 5 {
            self.start = p[0];
            self.end = p[n - 1];
            return;
        }
        let (mut lo, mut hi) = (p[0], p[0]);
        for q in &p[1..] {
            lo = [lo[0].min(q[0]), lo[1].min(q[1])];
            hi = [hi[0].max(q[0]), hi[1].max(q[1])];
        }
        let center = [(lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0];
        if n == if stroke { 4 } else { 3 } {
            self.triangle = center;
            self.triangle_open = stroke;
        } else if !stroke && n == 4 && p[0][0] != p[1][0] && p[0][1] != p[1][1] {
            self.diamond = center;
        } else if n == if stroke { 5 } else { 4 } {
            self.square = center;
            self.square_open = stroke;
        }
    }
}

fn verify(remaining: f64, landing: f64, zoom: bool) -> f32 {
    let input = Inputs {
        load: [200.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        reserve_gal: 5.0,
        taxi_lb: wb::TAXI_LB,
        initial_gal: 28.0,
        remaining_gal: remaining / 6.0,
        gph: 10.0,
        hours: (remaining - landing) / 60.0,
        airborne: true,
    };
    let data = compute(&input);
    let mut scene = Scene::default();
    wb_graph(&mut Pen::new(&mut scene, 0.0), &data, zoom);
    let mut c = Capture::default();
    for item in &scene.items {
        match &item.shape {
            Shape::Fill(p) => c.record(item.ink, p, false),
            Shape::Strip(_, p) => c.record(item.ink, p, true),
            // No horizontal marker leaders.
            Shape::Lines(_, p) => {
                for pair in p {
                    assert_ne!(pair[1][1], pair[0][1]);
                }
            }
            _ => {}
        }
    }
    // The grid, envelope and key are cached; the plotted load is live.
    for item in &scene.items {
        let plotted = item.ink == BAR_GREEN
            && matches!(&item.shape, Shape::Fill(p) | Shape::Strip(_, p) if p[0][1] <= c.lower[1]);
        if plotted {
            assert_eq!(item.layer, Layer::Indications, "{item:?}");
        }
    }
    let width = f64::from(c.upper[0] - c.lower[0]);
    let height = f64::from(c.lower[1] - c.upper[1]);
    assert!(width > 0.0 && height > 0.0);
    let check = |actual: [f32; 2], expected: &wb::Point| {
        assert!(
            (f64::from(actual[0]) - (f64::from(c.lower[0]) + width * (expected.fs - 136.0) / 14.0))
                .abs()
                < 0.01
        );
        assert!(
            (f64::from(actual[1])
                - (f64::from(c.lower[1]) - height * (expected.lb - 2000.0) / 1200.0))
                .abs()
                < 0.01
        );
    };
    check(c.triangle, &data.takeoff);
    check(c.diamond, &data.current);
    check(c.square, &data.landing);
    check(c.start, &data.zero);
    check(
        c.end,
        if data.current.lb > data.takeoff.lb {
            &data.current
        } else {
            &data.takeoff
        },
    );
    if remaining == 166.0 || remaining == 159.0 {
        assert!(c.triangle_open);
    }
    if remaining == landing {
        assert!(c.square_open);
    }
    height as f32
}

#[test]
fn weight_and_balance_graph_positions_overlap_burn_and_zoom() {
    let normal = verify(166.0, 87.62, false);
    let zoomed = verify(166.0, 87.62, true);
    assert!(zoomed > normal);
    verify(120.0, 87.62, false); // Takeoff now sets the upper endpoint.
    verify(159.0, 159.0, true); // All three symbols share the same centre of gravity.
}

/// A runtime with the engine running normally and every indication valid.
fn running() -> Runtime {
    let (mut rt, _sim) = runtime();
    let f = &mut rt.flight;
    f.running = 1.0;
    f.rpm = 2500.0;
    f.map_inhg = 25.0;
    f.power_pct = 65.0;
    f.gph = 10.5;
    f.oil_f = 180.0;
    f.cht_f = [350.0, 360.0, 370.0, 340.0];
    f.egt_f = [1350.0, 1380.0, 1360.0, 1370.0];
    f.fuel_gal = [20.0, 20.0];
    f.climb_flow = 15.0;
    f.pa = 3000.0;
    f.oat = 10.0;
    let e = &mut rt.eis;
    e.oil_psi = 70.0;
    e.current_a = [40.0, 30.0, 2.0];
    e.bus_v = [28.0, 28.1, 28.2];
    e.stats = data::fuel(50.0, 10.0, 10.5, 140.0);
    e.used_gal = 10.0;
    e.flash_seconds = 0.7;
    rt
}

fn counters(rt: &Runtime) -> [f64; 4] {
    let e = &rt.eis;
    [e.full_draws, e.compact_draws, e.pfd_draws, e.backup_draws]
}

#[test]
fn stock_view_draws_nothing() {
    let (mut rt, _sim) = runtime();
    assert_eq!(draw(&mut rt, false), None);
    assert_eq!(draw(&mut rt, true), None);
    assert_eq!(counters(&rt), [0.0; 4]);
}

#[test]
fn parked_map_uses_the_same_live_reading_in_both_strips_and_the_dial_page() {
    let mut rt = running();
    rt.flight.running = 0.0;
    rt.flight.park = 1.0;
    rt.flight.rpm = 0.0;
    rt.flight.parked_pressure_pa = Some(29.731 * 3386.39);
    rt.flight.map_inhg = 28.7373;
    for _ in 0..6 {
        rt.flight.update_map_rest(0.05);
    }
    for (pfd, view) in [
        (false, View::Compact),
        (true, View::BackupStrip),
        (false, View::BackupStrip),
    ] {
        let page = render(&mut rt, pfd, view).unwrap();
        assert_eq!(layer_of(&page.scene, "29.7"), Layer::Indications);
        assert!(!has_text(&page.scene, "28.7"));
        for (map, gea) in [(true, false), (false, true)] {
            rt.eis.bad_map = map;
            rt.eis.bad_gea = gea;
            let failed = render(&mut rt, pfd, view).unwrap();
            assert!(!has_text(&failed.scene, "29.7"));
            assert!(!has_text(&failed.scene, "28.7"));
        }
        rt.eis.bad_map = false;
        rt.eis.bad_gea = false;
    }
    let dial = render(&mut rt, false, View::Engine).unwrap().dials.unwrap();
    assert!((dial.values[2] - 29.731).abs() < 0.00001);
    rt.flight.park = 0.0;
    let next = render(&mut rt, false, View::Compact).unwrap();
    assert_eq!(layer_of(&next.scene, "28.7"), Layer::Indications);
}

#[test]
fn compact_and_reversion_strips_draw_without_the_dial_page() {
    let mut rt = running();
    let c = render(&mut rt, false, View::Compact).unwrap();
    assert_eq!(rt.eis.compact_draws, 1.0);
    assert_eq!((c.shown, c.dials), (Shown::Strip, None));
    assert_eq!(c.shown.region(), [0, 57, 151, 742]);
    assert!(c.scene.softkeys.is_none());
    assert_inside(&c.scene);
    for text in [
        "RPM", "2500", "25.0", "65", "10.5", "180", "70", "+2", "28.0", "370", "1380",
    ] {
        assert!(has_text(&c.scene, text), "{text}");
    }
    // Captions are cached; readings are live.
    assert_eq!(layer_of(&c.scene, "RPM"), Layer::Background);
    assert_eq!(layer_of(&c.scene, "Oil PSI"), Layer::Background);
    assert_eq!(layer_of(&c.scene, "2500"), Layer::Indications);
    assert_eq!(layer_of(&c.scene, "1380"), Layer::Indications);
    // Everything stays inside the strip.
    for item in &c.scene.items {
        if let Shape::Fill(p) | Shape::Strip(_, p) = &item.shape {
            assert!(p.iter().all(|q| q[0] <= 151.0), "{item:?}");
        }
        if let Shape::Lines(_, p) = &item.shape {
            assert!(p.iter().flatten().all(|q| q[0] <= 151.0), "{item:?}");
        }
    }
    // Changing a reading leaves the cached background as it was.
    rt.flight.rpm = 2400.0;
    rt.flight.cht_f[0] = 380.0;
    let next = render(&mut rt, false, View::Compact).unwrap();
    assert!(next.scene.same_background(&c.scene) && next.scene != c.scene);
    assert_eq!(rt.eis.compact_draws, 2.0);

    let pfd = render(&mut rt, true, View::BackupStrip).unwrap();
    let mfd = render(&mut rt, false, View::BackupStrip).unwrap();
    assert_eq!((rt.eis.pfd_draws, rt.eis.backup_draws), (1.0, 1.0));
    // The crew alerting window and softkey are a separate layer (cas.rs).
    let page = |c: &super::Composition| (c.shown, c.scene.clone(), c.dials);
    assert_eq!(page(&pfd), page(&mfd));
    assert_eq!(page(&pfd), page(&next));
}

#[test]
fn the_strip_draws_its_gauges_with_the_shared_widgets_at_the_measured_sizes() {
    use xplane_g1000::widgets::BarStyle;
    const BAND: Argb = 0xff65bc46;
    const CYLINDER: Argb = 0xff7bc359;
    const YELLOW: Argb = 0xffffff00;
    let mut rt = running();
    let c = render(&mut rt, false, View::Compact).unwrap();
    let g = gauges(&c.scene);

    // Percent power: a six-texel band inside the rim, the pointer inside both.
    let [arc] = g.arcs[..] else { panic!("one arc") };
    assert_eq!((arc.band, arc.rim), ([59.0, 6.0], [63.0, 2.0]));
    assert_eq!(arc.bands, [(0.0, 100.0, BAND)]);
    assert!(arc.pointer[0] < arc.band[0] - arc.band[1] / 2.0 && arc.foot < arc.pointer[0]);

    // Fuel quantity left and right, then fuel flow: eight-texel bands.
    let [left, right, flow] = g.tapes[..] else {
        panic!("three tapes")
    };
    assert_eq!((left.band_width, right.band_width), (-8.0, 8.0));
    assert_eq!((left.x + 0.5 + right.x + 0.5) / 2.0, 39.5);
    assert_eq!(left.scale, right.scale);
    assert_eq!(left.bands, [(0.0, 10.0, YELLOW), (10.0, 28.0, BAND)]);
    assert_eq!(left.bands, right.bands);
    // Five gallons every fifteen texels and a red line at empty.
    assert_eq!(left.ticks.len(), 6);
    assert_eq!(left.scale.position(5.0) - left.scale.position(10.0), 15.0);
    assert_eq!((left.ticks[5].value, left.ticks[5].ink), (0.0, RED));
    assert_eq!((flow.band_width, flow.bands.len()), (-8.0, 0));
    // The altitude-dependent flow range is live, under the pointer.
    let range = c.scene.items.iter().position(|i| {
        i.ink == BAND && i.layer == Layer::Indications && matches!(i.shape, Shape::Fill(_))
    });
    let pointer = c
        .scene
        .items
        .iter()
        .position(|i| matches!(&i.shape, Shape::Tape(t, Some(_)) if t.x == flow.x));
    assert!(range.unwrap() < pointer.unwrap());

    // Oil temperature and pressure: thick bands on a hairline.
    let [temp, pressure] = g.bars[..] else {
        panic!("two bars")
    };
    assert_eq!(
        (temp.style, pressure.style),
        (BarStyle::BAND, BarStyle::BAND)
    );
    assert_eq!((temp.y, pressure.y), (429.0, 476.0));
    assert_eq!(temp.bands, [(100.0, 235.0, BAND), (235.0, 250.0, RED)]);
    assert_eq!(pressure.bands.len(), 4);
    assert_eq!(pressure.bands[2], (55.0, 95.0, BAND));

    // Power, both tanks, fuel flow, oil temperature and oil pressure.
    assert_eq!(
        g.pointers,
        [65.0, 20.0, 20.0, 10.5, 180.0, 70.0].map(|v| (v, WHITE))
    );

    // Cylinder heads over exhausts: four 14-texel bars each beside a rail.
    let [heads, exhausts] = g.rails[..] else {
        panic!("two rails")
    };
    assert_eq!((heads.x, heads.width, exhausts.x), (142.0, 2.0, 142.0));
    assert_eq!(heads.bands, [(465.0, 500.0, RED), (435.0, 465.0, YELLOW)]);
    assert!(exhausts.bands.is_empty());
    let count = |rail: &Rail| {
        rail.ticks
            .iter()
            .map(|t| t.values.len())
            .collect::<Vec<_>>()
    };
    assert_eq!((count(heads), count(exhausts)), (vec![5, 4], vec![7, 0]));
    assert_eq!(heads.ticks[1].values, [150.0, 250.0, 350.0, 450.0]);
    assert_eq!(g.columns.len(), 8);
    for (i, &(x, width, value, ink)) in g.columns.iter().enumerate() {
        let cylinder = i % 4;
        assert_eq!((x, width), (21.0 + 28.4 * cylinder as f32, 14.0));
        let source = if i < 4 {
            rt.flight.cht_f
        } else {
            rt.flight.egt_f
        };
        assert_eq!((value, ink), (source[cylinder] as f32, CYLINDER));
        // Neighbours leave half a bar's width between them.
        assert!(x + width / 2.0 < 135.0);
    }
    assert_eq!(layer_of(&c.scene, "GAL"), Layer::Indications);

    // A hot head turns its bar amber; a failed sensor takes the pointers and
    // bars away and leaves the scales.
    rt.flight.cht_f[2] = 440.0;
    let hot = render(&mut rt, false, View::Compact).unwrap();
    assert_eq!(gauges(&hot.scene).columns[2].3, YELLOW);
    rt.eis.bad_gea = true;
    let failed = render(&mut rt, false, View::Compact).unwrap();
    let g = gauges(&failed.scene);
    assert!(g.pointers.is_empty() && g.columns.is_empty());
    assert_eq!(
        (g.arcs.len(), g.tapes.len(), g.bars.len(), g.rails.len()),
        (1, 3, 2, 2)
    );
    assert!(failed.scene.same_background(&c.scene));
}

#[test]
fn every_callback_counts_even_when_nothing_changes() {
    let mut rt = running();
    for n in 1..=3 {
        render(&mut rt, false, View::Engine).unwrap();
        render(&mut rt, false, View::Compact).unwrap();
        render(&mut rt, true, View::BackupStrip).unwrap();
        render(&mut rt, false, View::BackupStrip).unwrap();
        assert_eq!(counters(&rt), [f64::from(n); 4]);
    }
}

#[test]
fn one_estimate_reaches_both_strips_the_dial_and_the_pfd_number() {
    use super::compose;
    let mut rt = running();
    rt.eis.power.sample(Some(72.2), 0.02);
    let mut frame = EngineFrame::default();
    indications(&rt, &mut frame, 0.);
    assert!((frame.values[0] - 72.2).abs() < 0.001);
    for (view, label) in [
        (Shown::Power, "72%"),
        (Shown::Strip, "72"),
        (Shown::System, "72"),
    ] {
        assert!(has_text(&compose(&rt, view, false).scene, label));
    }
    assert_eq!(rt.eis.power.value(), Some(72.2));
    rt.eis.bad_oat = true;
    assert!(has_text(&compose(&rt, Shown::Power, false).scene, "65%"));
    rt.eis.sensors.selected[1].adc = 1;
    rt.eis.sensors.air = [true; 2];
    rt.eis.sensors.oat = [false, true];
    assert!(has_text(&compose(&rt, Shown::Strip, true).scene, "72"));
    rt.eis.sensors.air[1] = false;
    assert!(!has_text(&compose(&rt, Shown::Strip, true).scene, "72"));
    rt.eis.bad_gea = true;
    indications(&rt, &mut frame, 0.);
    assert!(frame.values[0].is_nan());
    assert_eq!(rt.flight.power_pct, 65.);
}

#[test]
fn the_pilot_display_field_shows_the_strip_reading() {
    let mut rt = running();
    let c = render(&mut rt, true, View::Power).unwrap();
    assert_eq!((c.shown, c.dials), (Shown::Power, None));
    assert_eq!(c.shown.region(), [60, 8, 220, 48]);
    // The field is not a page: no counter moves and no softkeys are drawn.
    assert_eq!(counters(&rt), [0.0; 4]);
    assert!(c.scene.softkeys.is_none());
    assert_inside(&c.scene);
    assert_eq!(layer_of(&c.scene, "Power"), Layer::Background);
    assert_eq!(layer_of(&c.scene, "65%"), Layer::Indications);
    // Everything stays inside the part of the field that is drawn over.
    let [l, t, r, b] = c.shown.region().map(f32::from);
    for item in &c.scene.items {
        match &item.shape {
            Shape::Fill(p) => assert!(
                p.iter()
                    .all(|q| (l..=r).contains(&q[0]) && (t..=b).contains(&q[1])),
                "{item:?}"
            ),
            Shape::Text {
                x,
                y,
                size,
                align,
                text,
                ..
            } => {
                let [left, right] = text_span(*x, *size, *align, text);
                assert!(l <= left && right <= r && t < *y && *y < b, "{item:?}");
            }
            _ => panic!("{item:?}"),
        }
    }
    // The same rounding as the strip, three digits, and never negative.
    for (pct, text) in [(86.28, "86%"), (86.5, "86%"), (99.6, "100%"), (-0.4, "0%")] {
        rt.flight.power_pct = pct;
        let next = render(&mut rt, true, View::Power).unwrap();
        assert!(has_text(&next.scene, text), "{pct}");
        assert!(next.scene.same_background(&c.scene));
        let strip = render(&mut rt, true, View::BackupStrip).unwrap();
        assert!(has_text(&strip.scene, text.trim_end_matches('%')), "{pct}");
    }
    // A failed sensor flags the number and keeps the caption.
    rt.eis.bad_map = true;
    let failed = render(&mut rt, true, View::Power).unwrap();
    assert!(has_text(&failed.scene, "Power"));
    assert!(texts(&failed.scene).iter().all(|t| !t.0.ends_with('%')));
    assert!(
        failed
            .scene
            .items
            .iter()
            .any(|i| matches!(i.shape, Shape::Lines(..)))
    );
    // The other display has no such field.
    assert_eq!(render(&mut rt, false, View::Power), None);
}

#[test]
fn full_engine_page_fills_the_dial_page() {
    let mut rt = running();
    let c = render(&mut rt, false, View::Engine).unwrap();
    assert_eq!(rt.eis.full_draws, 1.0);
    assert_eq!(c.shown, Shown::Engine);
    assert_eq!(c.shown.region(), [0, 57, 1024, 768]);
    assert_inside(&c.scene);
    let frame = c.dials.expect("dial page");
    assert_eq!(frame.values, [65.0, 2500.0, 25.0, 10.5, 180.0, 70.0]);
    assert_eq!(frame.colors, [0xffffffff; 6]);
    assert_eq!(frame.top, 15.0);
    assert_eq!(frame.flash, 0);
    assert_eq!(frame.cht, [350.0, 360.0, 370.0, 340.0]);
    assert_eq!(frame.egt, [1350.0, 1380.0, 1360.0, 1370.0]);
    assert!(frame.peaks.iter().all(|v| v.is_nan()));
    assert_eq!(
        (frame.first, frame.last, frame.focus, frame.declutter),
        (-1, -1, -1, 0)
    );
    for text in [
        "Engine Temperatures",
        "Electrical",
        "Fuel Qty",
        "Fuel Calculation",
        "Air Data",
        "+40",
        "28.1",
        "10.0",
        "40.0",
        "3+49",
    ] {
        assert!(has_text(&c.scene, text), "{text}");
    }
    assert_eq!(layer_of(&c.scene, "Fuel Calculation"), Layer::Background);
    assert_eq!(layer_of(&c.scene, "+40"), Layer::Indications);
    assert_eq!(layer_of(&c.scene, "3+49"), Layer::Indications);
    let keys = softkeys(&c.scene);
    assert_eq!(
        [&keys[1], &keys[4], &keys[6]],
        ["ENGINE*", "DCLTR", "ASSIST"]
    );
    assert!(keys[2].is_empty() && keys[12].is_empty());

    // Declutter and lean assist light their keys and change the background.
    rt.eis.declutter = true;
    rt.eis.assist.on = true;
    let lit = render(&mut rt, false, View::Engine).unwrap();
    let keys = softkeys(&lit.scene);
    assert_eq!([&keys[4], &keys[6]], ["DCLTR*", "ASSIST*"]);
    assert!(!lit.scene.same_background(&c.scene));
    let frame = lit.dials.unwrap();
    assert_eq!((frame.declutter, frame.focus), (1, 1));

    // Without exhaust or flow data, lean assist has no key.
    rt.eis.bad_egt = true;
    let keys = softkeys(&render(&mut rt, false, View::Engine).unwrap().scene);
    assert!(keys[6].is_empty());
}

#[test]
fn lean_assist_peaks_reach_the_dial_page() {
    let mut rt = running();
    let a = &mut rt.eis.assist;
    a.on = true;
    a.count = 2;
    a.found = [true, false, true, false];
    a.high = [1400.0, 0.0, 1390.0, 0.0];
    a.first = 2;
    a.last = 0;
    let mut frame = EngineFrame::default();
    indications(&rt, &mut frame, 0.0);
    assert_eq!((frame.first, frame.last, frame.focus), (2, 0, 2));
    assert_eq!(frame.peaks[0], 1400.0);
    assert_eq!(frame.peaks[2], 1390.0);
    assert!(frame.peaks[1].is_nan() && frame.peaks[3].is_nan());
    // A tie for the first peak keeps the marks without a focus.
    rt.eis.assist.first = -1;
    indications(&rt, &mut frame, 0.0);
    assert_eq!(frame.focus, -2);
}

#[test]
fn loss_of_tachometer_leaves_valid_oil_pressure_visible() {
    let mut rt = running();
    rt.eis.bad_rpm = true;
    let mut frame = EngineFrame::default();
    for (psi, ink) in [
        (24.9, 0xffff0000),
        (25.0, 0xffffffff),
        (52.0, 0xffffffff),
        (70.0, 0xffffffff),
        (105.0, 0xffffff00),
        (116.0, 0xffff0000),
    ] {
        rt.eis.oil_psi = psi;
        indications(&rt, &mut frame, 0.0);
        assert!(frame.values[0].is_nan() && frame.values[1].is_nan());
        assert_eq!(frame.values[5], psi as f32);
        assert_eq!(frame.colors[5], ink);
    }
    rt.eis.bad_oil_p = true;
    indications(&rt, &mut frame, 0.0);
    assert!(frame.values[5].is_nan());
}

#[test]
fn indications_colour_and_flash_out_of_limit_values() {
    let mut rt = running();
    rt.flight.oil_f = 245.0;
    rt.flight.rpm = 2750.0;
    rt.eis.delays.rpm_over_2730_s = 6.0;
    rt.eis.flash_seconds = 0.2;
    rt.eis.bad_oil_p = true;
    rt.eis.assist.on = true;
    let mut frame = EngineFrame::default();
    indications(&rt, &mut frame, 9.5);
    assert_eq!(frame.colors[4], 0xffff0000);
    assert_eq!(frame.colors[1], 0xffff0000);
    assert_eq!(frame.values[4], 245.0);
    assert!(frame.values[5].is_nan());
    assert_eq!(frame.flash, 1);
    assert_eq!(frame.target, 9.5);
    // Lean assist on with no peak yet focuses the hottest exhaust.
    assert_eq!(frame.focus, 1);

    // A red reading flashes as white digits on a red box in the strip.
    let c = render(&mut rt, false, View::Compact).unwrap();
    let items = &c.scene.items;
    let at = items
        .iter()
        .position(|i| matches!(&i.shape, Shape::Text { text, .. } if text == "245"))
        .expect("oil temperature digits");
    assert_eq!(items[at].ink, WHITE);
    assert_eq!(items[at].layer, Layer::Indications);
    assert!(matches!(
        &items[at - 1],
        Item {
            ink: RED,
            layer: Layer::Indications,
            shape: Shape::Fill(_)
        }
    ));
    // The other flash phase: red digits, no box.
    rt.eis.flash_seconds = 0.7;
    let c = render(&mut rt, false, View::Compact).unwrap();
    let digits = texts(&c.scene).into_iter().find(|t| t.0 == "245").unwrap();
    assert_eq!(digits.2, RED);
    // The failed oil pressure crosses out its bar and its digits.
    let crosses = c
        .scene
        .items
        .iter()
        .filter(|i| i.ink == 0xffffff00 && matches!(i.shape, Shape::Lines(..)))
        .count();
    assert_eq!(crosses, 2);

    rt.eis.bad_gea = true;
    indications(&rt, &mut frame, 0.0);
    assert!(frame.values.iter().all(|v| v.is_nan()));
    assert!(frame.cht.iter().chain(&frame.egt).all(|v| v.is_nan()));
    assert_eq!(frame.top, 0.0);
}

/// The editor pages: fuel entry with the cursor, and weight and balance.
fn editor(rt: &mut Runtime, stage: u8, zoom: bool) {
    let mut plan = Plan::default();
    plan.import(180.0, 240.0, 30.0);
    rt.eis.editor.open(30.0, &plan, stage == 2, false);
    if stage == 2 {
        rt.eis.calculation = rt.eis.editor.inputs(40.0, 10.0, 10.5, 1.0, true);
        rt.eis.sheet_result = compute(&rt.eis.calculation);
        rt.eis.editor.field = 2;
        rt.eis.editor.editing = true;
        rt.eis.editor.zoom = zoom;
        rt.eis.editor.graph = zoom;
    }
}

#[test]
fn weight_and_balance_and_fuel_pages_draw_inside_the_display() {
    let mut rt = running();
    editor(&mut rt, 1, false);
    let c = render(&mut rt, false, View::Engine).unwrap();
    assert_eq!((c.shown, c.dials), (Shown::Editor, None));
    assert_inside(&c.scene);
    assert!(has_text(&c.scene, "Initial Usable Fuel") && has_text(&c.scene, "30.0"));
    // The strip beside the editor stays live.
    assert_eq!(layer_of(&c.scene, "2500"), Layer::Indications);

    for zoom in [false, true] {
        editor(&mut rt, 2, zoom);
        let c = render(&mut rt, false, View::Engine).unwrap();
        assert_inside(&c.scene);
        for text in [
            "AUX - WEIGHT AND BALANCE",
            "Station vs Weight",
            "Aircraft Load",
            "Pass M",
        ] {
            assert!(has_text(&c.scene, text), "{text}");
        }
        assert_eq!(has_text(&c.scene, "Aircraft Weight and Balance"), !zoom);
        let keys = softkeys(&c.scene);
        assert_eq!(keys[11] == "CONFIRM", !zoom);
        assert_eq!(keys[3] == "ZOOM*", zoom);
        assert!(c.scene.items.iter().any(|i| matches!(
            &i.shape,
            Shape::Text { text, vertical: true, .. } if text == "Loaded Weight LB"
        )));
    }
    assert_eq!(rt.eis.full_draws, 3.0);
}

#[test]
fn bezel_command_names_match_the_shared_display() {
    let keys: Vec<_> = crate::eis::KEYS.iter().map(|k| k.command).collect();
    let mut expected: Vec<_> = Display::Mfd.softkeys().map(|(_, name)| name).collect();
    for suffix in [
        "fms_inner_up",
        "fms_inner_down",
        "fms_outer_up",
        "fms_outer_down",
        "ent",
        "clr",
        "cursor",
    ] {
        expected.push(Display::Mfd.command_name(suffix));
    }
    assert_eq!(keys[..expected.len()], expected);
    assert!(
        keys[expected.len()..expected.len() + 19]
            .iter()
            .all(|k| k.starts_with("sim/GPS/gcu478/"))
    );
}

/// Pictures and texel checks of the painted pages. They link the simulator's
/// SDK through the shared rasteriser, so they are built only with the
/// `preview` feature and need the SDK library on the path:
/// `cargo test -p sr20g6-field --features preview -- --ignored`.
#[cfg(feature = "preview")]
mod pictures {
    use super::super::{Composition, Graphics};
    use super::*;
    use xplane_g1000::ProFont;

    /// The simulator's font, from the X-Plane folder in XPLANE_PATH.
    fn face() -> ProFont {
        let root = std::env::var_os("XPLANE_PATH").expect("set XPLANE_PATH to the X-Plane folder");
        ProFont::load(std::path::Path::new(&root)).expect("ProFont")
    }

    fn pixels(face: &ProFont, pilot: bool, c: &Composition) -> Vec<u8> {
        Graphics::render_offline(face, pilot, c).expect("page")
    }

    /// BGRA of one texel.
    fn texel(px: &[u8], x: usize, y: usize) -> [u8; 4] {
        let i = (y * 1024 + x) * 4;
        [px[i], px[i + 1], px[i + 2], px[i + 3]]
    }

    #[test]
    #[ignore = "needs XPLANE_PATH"]
    fn pages_paint_their_colours_in_place() {
        let face = face();
        let mut rt = running();
        rt.flight.oil_f = 245.0;
        rt.eis.flash_seconds = 0.2;
        let c = render(&mut rt, false, View::Compact).unwrap();
        let px = pixels(&face, false, &c);
        // Strip background, transparent beside it.
        assert_eq!(texel(&px, 5, 100), [0x20, 0x20, 0x20, 255]);
        assert_eq!(texel(&px, 300, 300)[3], 0);
        // The flashing red box behind the oil temperature digits.
        let red = (395..415).flat_map(|y| (110..145).map(move |x| (x, y)));
        assert!(
            red.clone()
                .any(|(x, y)| texel(&px, x, y) == [0, 0, 255, 255])
        );

        let c = render(&mut rt, false, View::Engine).unwrap();
        let px = pixels(&face, false, &c);
        // Lit ENGINE key, unlit DCLTR key, the black field and a dial disc.
        assert_eq!(texel(&px, 4, 765), [255; 4]);
        assert_eq!(texel(&px, 300, 765), [0x20, 0x20, 0x20, 255]);
        assert_eq!(texel(&px, 600, 650), [0, 0, 0, 255]);
        assert_eq!(texel(&px, 304 + 90, 164), [0x4d, 0x4d, 0x4d, 255]);

        let pfd = render(&mut rt, true, View::BackupStrip).unwrap();
        let px = pixels(&face, true, &pfd);
        assert_eq!(texel(&px, 5, 100), [0x20, 0x20, 0x20, 255]);
    }

    /// Writes every page state as `<name>-1024x768.bgra` into the folder in
    /// SR20G6_PREVIEW_DIR.
    #[test]
    #[ignore = "needs XPLANE_PATH and SR20G6_PREVIEW_DIR"]
    fn preview_pages() {
        let face = face();
        let out = std::path::PathBuf::from(std::env::var_os("SR20G6_PREVIEW_DIR").expect("folder"));
        std::fs::create_dir_all(&out).unwrap();
        let save = |name: &str, pilot: bool, c: &Composition| {
            let px = pixels(&face, pilot, c);
            std::fs::write(out.join(format!("{name}-1024x768.bgra")), px).unwrap();
        };
        let mut rt = running();
        rt.electrics.fuel_side = [0.0; 2];
        save(
            "engine",
            false,
            &render(&mut rt, false, View::Engine).unwrap(),
        );
        save(
            "compact",
            false,
            &render(&mut rt, false, View::Compact).unwrap(),
        );
        save(
            "backup_pfd",
            true,
            &render(&mut rt, true, View::BackupStrip).unwrap(),
        );
        save(
            "backup_mfd",
            false,
            &render(&mut rt, false, View::BackupStrip).unwrap(),
        );
        save(
            "power_field",
            true,
            &render(&mut rt, true, View::Power).unwrap(),
        );

        let mut hot = running();
        hot.flight.oil_f = 245.0;
        hot.flight.rpm = 2750.0;
        hot.eis.delays.rpm_over_2730_s = 6.0;
        hot.flight.cht_f = [350.0, 450.0, 470.0, 340.0];
        hot.eis.bus_v = [24.0, 28.1, 23.0];
        hot.flight.fuel_gal = [6.0, 12.0];
        hot.electrics.low_total = 1.0;
        hot.electrics.fuel_side = [1.0, 0.0];
        for (phase, seconds) in [("on", 0.2), ("off", 0.7)] {
            hot.eis.flash_seconds = seconds;
            save(
                &format!("exceed_{phase}"),
                false,
                &render(&mut hot, false, View::Engine).unwrap(),
            );
            save(
                &format!("exceed_strip_{phase}"),
                false,
                &render(&mut hot, false, View::Compact).unwrap(),
            );
        }

        let mut lean = running();
        let a = &mut lean.eis.assist;
        a.on = true;
        a.count = 2;
        a.found = [true, false, true, false];
        a.high = [1400.0, 0.0, 1395.0, 0.0];
        a.first = 2;
        a.last = 0;
        save(
            "assist",
            false,
            &render(&mut lean, false, View::Engine).unwrap(),
        );

        let mut clean = running();
        clean.eis.declutter = true;
        save(
            "declutter",
            false,
            &render(&mut clean, false, View::Engine).unwrap(),
        );

        let mut failed = running();
        failed.eis.bad_gea = true;
        save(
            "invalid",
            false,
            &render(&mut failed, false, View::Engine).unwrap(),
        );
        save(
            "invalid_strip",
            false,
            &render(&mut failed, false, View::Compact).unwrap(),
        );
        let mut partial = running();
        partial.eis.bad_oil_p = true;
        partial.eis.bad_cht = true;
        partial.eis.bad_flow = true;
        partial.eis.bad_oat = true;
        save(
            "invalid_some",
            false,
            &render(&mut partial, false, View::Engine).unwrap(),
        );

        let mut fuel = running();
        editor(&mut fuel, 1, false);
        let _ = fuel.eis.editor.key(13);
        save(
            "fuel",
            false,
            &render(&mut fuel, false, View::Engine).unwrap(),
        );

        let mut wb = running();
        editor(&mut wb, 2, false);
        save("wb", false, &render(&mut wb, false, View::Engine).unwrap());
        editor(&mut wb, 2, true);
        save(
            "wb_zoom",
            false,
            &render(&mut wb, false, View::Engine).unwrap(),
        );
        let mut heavy = running();
        let mut plan = Plan::default();
        plan.import(480.0, 500.0, 150.0);
        heavy.eis.editor.open(56.0, &plan, true, false);
        heavy.eis.calculation = heavy.eis.editor.inputs(56.0, 0.0, 10.5, 1.0, true);
        heavy.eis.sheet_result = compute(&heavy.eis.calculation);
        heavy.eis.editor.field = 6;
        save(
            "wb_overload",
            false,
            &render(&mut heavy, false, View::Engine).unwrap(),
        );
    }
}

#[test]
fn system_page_retains_upper_engine_values_and_uses_only_the_left_strip_and_keys() {
    use crate::eis::Backup;
    let mut rt = running();
    rt.flight.condition.hours = 30.4;
    rt.eis.forecast.hours = 2.;
    rt.eis.submenu = [Backup::System, Backup::Engine];
    let pfd = render(&mut rt, true, View::BackupStrip).unwrap();
    let mfd = render(&mut rt, false, View::BackupStrip).unwrap();
    assert_eq!(pfd.shown, Shown::System);
    assert_eq!(mfd.shown, Shown::Strip);
    assert_eq!(pfd.shown.region(), [0, 57, 151, 742]);
    for c in [&pfd, &mfd] {
        assert!(c.dials.is_none());
        assert_eq!(c.extra, [[0, 742, 939, 768]]);
        assert_inside(&c.scene);
        let row = softkeys(&c.scene);
        assert_eq!(row[11], "BACK");
        assert!(row[3..11].iter().all(String::is_empty) && row[12].is_empty());
        for word in ["RPM", "2500", "25.0", "65"] {
            assert!(has_text(&c.scene, word), "{word}");
        }
    }
    assert_eq!(&softkeys(&pfd.scene)[1..3], ["ENGINE", "SYSTEM*"]);
    assert_eq!(&softkeys(&mfd.scene)[1..3], ["ENGINE*", "SYSTEM"]);
    for word in [
        "Fuel Calc",
        "GAL Dest",
        "19.0",
        "FFlow GPH",
        "10.5",
        "10.0",
        "40.0",
        "3+49",
        "Econ NMPG",
        "13.3",
        "Electrical",
        "Batt1",
        "+2",
        "Alt1",
        "+40",
        "Alt2",
        "+30",
        "Ess Bus",
        "28.0",
        "M. Bus 1",
        "28.1",
        "M. Bus 2",
        "28.2",
        "Misc",
        "Eng Hrs",
        "30.4",
    ] {
        assert!(has_text(&pfd.scene, word), "{word}");
    }
    for hidden in ["Range", "Oxy PSI", "Anti-Ice GAL", "RST FUEL", "ASSIST"] {
        assert!(!has_text(&pfd.scene, hidden));
    }
    assert!(!has_text(&mfd.scene, "Electrical"));
    for item in &pfd.scene.items {
        if let Shape::Text {
            x,
            size,
            align,
            text,
            ..
        } = &item.shape
        {
            let [l, r] = text_span(*x, *size, *align, text);
            assert!(l >= 0.0 && r <= 151.0, "{text} {l} {r}");
        }
    }
    let c = render(&mut rt, true, View::Power).unwrap();
    assert!(c.scene.softkeys.is_none());
    assert_eq!(rt.eis.submenu, [Backup::Normal, Backup::Engine]);
}

#[test]
fn interrupted_system_keeps_used_remaining_and_hours_but_no_live_values() {
    use crate::eis::Backup;
    let mut rt = running();
    rt.flight.condition.hours = 30.4;
    rt.eis.forecast.hours = 2.;
    rt.eis.bad_gea = true;
    rt.eis.stats = data::fuel(50., 10., f64::NAN, 0.);
    rt.eis.submenu = [Backup::System, Backup::Engine];
    let c = render(&mut rt, true, View::BackupStrip).unwrap();
    for word in ["---", "10.0", "40.0", "--:--", "30.4"] {
        assert!(has_text(&c.scene, word), "{word}");
    }
    for word in ["2500", "25.0", "65", "10.5", "28.0", "+40", "19.0", "13.3"] {
        assert!(!has_text(&c.scene, word), "{word}");
    }
    assert_inside(&c.scene);
    let strip = render(&mut rt, false, View::BackupStrip).unwrap();
    assert!(has_text(&strip.scene, "10.0"));
    rt.eis.bad_gea = false;
    rt.eis.bad_adc = true;
    for v in [View::Power, View::BackupStrip] {
        let c = render(&mut rt, true, v).unwrap();
        assert!(!has_text(&c.scene, "65"));
    }
    let c = render(&mut rt, false, View::Engine).unwrap();
    let frame = c.dials.unwrap();
    assert!(frame.values[0].is_nan());
    assert!(frame.values[1].is_finite() && frame.values[2].is_finite());
}
