//! The station-versus-weight graph of the weight-and-balance page.
//!
//! Garmin 190-02183-03 Rev A, figures 5-81 and 5-82, with the SR20 envelope
//! of 11934-005 figure 2-1.
use super::display::{BAR_GREEN, BLACK, Pen, pt};
use sr20g6_core::{
    eis::{Ink, WHITE},
    num::max,
    wb::{self as mass, Point, Result},
};

const MAJOR: Ink = 0xff393939;
const MINOR: Ink = 0xff1c1c1c;
const LEFT: f32 = 230.0;
const RIGHT: f32 = 689.0;
const TOP: f32 = 100.0;
/// Amber of points outside the envelope.
const CAUTION: Ink = 0xff00bfff;

/// Whether a point can be plotted: missing coordinates and sentinel values
/// are rejected before the axes are sized.
fn usable(p: &Point) -> bool {
    p.lb > 0.0 && p.lb < 10000.0 && p.fs > 0.0 && p.fs < 250.0
}

struct Axes {
    bottom: f32,
    // The axes of the SR20 POH figure 2-1, widened only when necessary.
    fs_lo: i32,
    fs_hi: i32,
    lb_lo: i32,
    lb_hi: i32,
}

impl Axes {
    fn new(bottom: f32) -> Self {
        Self {
            bottom,
            fs_lo: 136,
            fs_hi: 150,
            lb_lo: 2000,
            lb_hi: 3200,
        }
    }

    fn include(&mut self, p: &Point) {
        if !usable(p) {
            return;
        }
        while p.fs < f64::from(self.fs_lo) + 0.5 {
            self.fs_lo -= 2;
        }
        while p.fs > f64::from(self.fs_hi) - 0.5 {
            self.fs_hi += 2;
        }
        while p.lb < f64::from(self.lb_lo) + 80.0 {
            self.lb_lo -= 200;
        }
        while p.lb > f64::from(self.lb_hi) - 40.0 {
            self.lb_hi += 200;
        }
    }

    fn x(&self, fs: f64) -> f32 {
        LEFT + (RIGHT - LEFT)
            * ((fs - f64::from(self.fs_lo)) / f64::from(self.fs_hi - self.fs_lo)) as f32
    }

    fn y(&self, lb_value: f64) -> f32 {
        self.bottom
            - (self.bottom - TOP)
                * ((lb_value - f64::from(self.lb_lo)) / f64::from(self.lb_hi - self.lb_lo)) as f32
    }

    fn pos(&self, p: &Point) -> [f32; 2] {
        pt(self.x(p.fs), self.y(p.lb))
    }

    fn grid(&self, pen: &mut Pen) {
        // Coarsen the labels when an unusually heavy or unbalanced load widens
        // the plot. An off-scale marker never sits on the envelope edge.
        let dx = (self.fs_hi - self.fs_lo + 13) / 14;
        let dy = 100 * ((self.lb_hi - self.lb_lo + 1199) / 1200);
        for col in self.fs_lo..=self.fs_hi {
            let cx = self.x(f64::from(col));
            let numbered = col % dx == 0;
            pen.rect(
                cx - 0.5,
                TOP,
                cx + 0.5,
                self.bottom,
                if numbered { MAJOR } else { MINOR },
            );
            if numbered {
                pen.label(cx, self.bottom + 16.0, 8, WHITE, &col.to_string());
            }
        }
        for row in (self.lb_lo..=self.lb_hi).step_by(50) {
            let cy = self.y(f64::from(row));
            let numbered = row % dy == 0;
            pen.rect(
                LEFT,
                cy - 0.5,
                RIGHT,
                cy + 0.5,
                if numbered { MAJOR } else { MINOR },
            );
            if numbered {
                pen.label(LEFT - 22.0, cy + 5.0, 8, WHITE, &row.to_string());
            }
        }
        let border = [
            pt(LEFT, TOP),
            pt(RIGHT, TOP),
            pt(RIGHT, self.bottom),
            pt(LEFT, self.bottom),
            pt(LEFT, TOP),
        ];
        pen.line_strip(MAJOR, 1.0, &border);
        pen.label(
            (LEFT + RIGHT) * 0.5,
            self.bottom + 37.0,
            11,
            WHITE,
            "Loaded Station - Inches Aft of Datum",
        );
        let center = (TOP + self.bottom) * 0.5;
        pen.vertical_label(180.0, center, 11, WHITE, "Loaded Weight LB");
    }

    fn envelope(&self, pen: &mut Pen) {
        // The SR20 POH has no separate maximum zero-fuel weight line.
        let forward_edge = |wt: f64| pt(self.x(mass::forward(wt)), self.y(wt));
        let aft = self.x(mass::AFT_FS);
        let vertices = [
            forward_edge(mass::MIN_LB),
            forward_edge(2700.0),
            forward_edge(mass::MAX_TAKEOFF_LB),
            pt(aft, self.y(mass::MAX_TAKEOFF_LB)),
            pt(aft, self.y(mass::MIN_LB)),
            forward_edge(mass::MIN_LB),
        ];
        pen.line_strip(WHITE, 2.0, &vertices);
    }
}

fn status(p: &Point) -> Ink {
    if p.inside { BAR_GREEN } else { CAUTION }
}

/// The path of the centre of gravity as fuel is added to the zero-fuel
/// point, green inside the envelope and amber outside.
fn burn(pen: &mut Pen, axes: &Axes, zero: &Point, fuel_lb: f64) {
    #[allow(clippy::neg_cmp_op_on_partial_ord)]
    if !usable(zero) || !(fuel_lb > 0.0) {
        return;
    }
    // Sample physical stations, including the fuel left after landing. Split
    // the path at the interpolated crossing wherever the status changes.
    const STEPS: i32 = 96;
    let mut line = Vec::with_capacity(STEPS as usize + 2);
    line.push(axes.pos(zero));
    let mut inside = zero.inside;
    for i in 1..=STEPS {
        let fuel_now = fuel_lb * f64::from(i) / f64::from(STEPS);
        let p = mass::at_fuel(zero, fuel_now);
        if !usable(&p) {
            return;
        }
        if p.inside != inside {
            let mut lo = fuel_lb * f64::from(i - 1) / f64::from(STEPS);
            let mut hi = fuel_now;
            for _ in 0..12 {
                let mid = (lo + hi) * 0.5;
                if mass::at_fuel(zero, mid).inside == inside {
                    lo = mid;
                } else {
                    hi = mid;
                }
            }
            let crossing = axes.pos(&mass::at_fuel(zero, (lo + hi) * 0.5));
            line.push(crossing);
            pen.line_strip(if inside { BAR_GREEN } else { CAUTION }, 3.0, &line);
            line.clear();
            line.push(crossing);
            inside = p.inside;
        }
        line.push(axes.pos(&p));
    }
    pen.line_strip(if inside { BAR_GREEN } else { CAUTION }, 3.0, &line);
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Symbol {
    Takeoff,
    Landing,
    Current,
}

fn symbol(pen: &mut Pen, shape: Symbol, x: f32, y: f32, ink: Ink) {
    // A dark outline keeps the symbols apart from the burn path and grid.
    for pass in 0..2 {
        let color = if pass == 1 { ink } else { BLACK };
        let r: f32 = if pass == 1 { 6.0 } else { 7.5 };
        match shape {
            Symbol::Takeoff => {
                let tri = [pt(x + r, y), pt(x - r, y - r), pt(x - r, y + r)];
                pen.polygon(color, &tri);
            }
            Symbol::Landing => pen.rect(x - r, y - r, x + r, y + r, color),
            Symbol::Current => {
                let diamond = [
                    pt(x - r - 1.0, y),
                    pt(x, y - r - 1.0),
                    pt(x + r + 1.0, y),
                    pt(x, y + r + 1.0),
                ];
                pen.polygon(color, &diamond);
            }
        }
    }
}

/// The centre of every symbol is a measurement, so overlapping points get
/// nested outlines rather than a sideways offset that would read as a
/// different centre of gravity.
fn plot_marker(
    pen: &mut Pen,
    shape: Symbol,
    x: f32,
    y: f32,
    ink: Ink,
    outline: bool,
    triple: bool,
) {
    if !outline {
        symbol(pen, shape, x, y, ink);
        return;
    }
    if shape == Symbol::Current {
        let diamond = [
            pt(x - 4.0, y),
            pt(x, y - 4.0),
            pt(x + 4.0, y),
            pt(x, y + 4.0),
        ];
        pen.polygon(BLACK, &diamond);
        let small = [
            pt(x - 3.0, y),
            pt(x, y - 3.0),
            pt(x + 3.0, y),
            pt(x, y + 3.0),
        ];
        pen.polygon(ink, &small);
        return;
    }
    let ring = |pen: &mut Pen, vertices: &[[f32; 2]]| {
        pen.line_strip(BLACK, 4.0, vertices);
        pen.line_strip(ink, 2.3, vertices);
    };
    if shape == Symbol::Takeoff {
        const R: f32 = 10.0;
        let tri = [
            pt(x + R, y),
            pt(x - R, y - R),
            pt(x - R, y + R),
            pt(x + R, y),
        ];
        ring(pen, &tri);
    } else {
        let r: f32 = if triple { 14.0 } else { 8.0 };
        let sq = [
            pt(x - r, y - r),
            pt(x + r, y - r),
            pt(x + r, y + r),
            pt(x - r, y + r),
            pt(x - r, y - r),
        ];
        ring(pen, &sq);
    }
}

fn markers(pen: &mut Pen, axes: &Axes, r: &Result, land: bool) {
    let near_each_other = |a: &Point, b: &Point| {
        usable(a)
            && usable(b)
            && (axes.x(a.fs) - axes.x(b.fs)).abs() < 13.0
            && (axes.y(a.lb) - axes.y(b.lb)).abs() < 13.0
    };
    let tc = near_each_other(&r.takeoff, &r.current);
    let tl = land && near_each_other(&r.takeoff, &r.landing);
    let cl = land && near_each_other(&r.current, &r.landing);
    let draw = |pen: &mut Pen, p: &Point, shape: Symbol, close: bool| {
        if usable(p) {
            plot_marker(
                pen,
                shape,
                axes.x(p.fs),
                axes.y(p.lb),
                status(p),
                close,
                tc && tl && cl,
            );
        }
    };
    if land {
        draw(pen, &r.landing, Symbol::Landing, tl || cl);
    }
    draw(pen, &r.takeoff, Symbol::Takeoff, tc || tl);
    draw(pen, &r.current, Symbol::Current, tc || cl);
}

fn legend(pen: &mut Pen, b: f32, r: &Result, zoom: bool, land: bool) {
    let y = b - 43.0 - if zoom { 23.0 } else { 0.0 };
    let outline = [
        pt(166.0, y - 21.0),
        pt(694.0, y - 21.0),
        pt(694.0, b - 9.0),
        pt(166.0, b - 9.0),
        pt(166.0, y - 21.0),
    ];
    pen.line_strip(MAJOR, 1.5, &outline);
    pen.label(235.0, y + 6.0, 11, WHITE, "Take Off");
    symbol(pen, Symbol::Takeoff, 294.0, y, BAR_GREEN);
    pen.label(416.0, y + 6.0, 11, WHITE, "Landing");
    symbol(pen, Symbol::Landing, 469.0, y, BAR_GREEN);
    pen.label(596.0, y + 6.0, 11, WHITE, "Current");
    symbol(pen, Symbol::Current, 649.0, y, BAR_GREEN);
    if zoom {
        pen.layer = xplane_g1000::Layer::Indications;
        let readout = |pen: &mut Pen, x: f32, p: &Point| {
            if usable(p) {
                pen.label(
                    x,
                    y + 27.0,
                    8,
                    if p.inside { WHITE } else { CAUTION },
                    &format!("{:.0} LB  {:.2} IN", p.lb, p.fs),
                );
            } else {
                pen.label(x, y + 27.0, 8, WHITE, "---- LB  ---- IN");
            }
        };
        readout(pen, 255.0, &r.takeoff);
        readout(pen, 430.0, &if land { r.landing } else { Point::default() });
        readout(pen, 605.0, &r.current);
        pen.layer = xplane_g1000::Layer::Background;
    }
    let row = b - 43.0;
    pen.label(290.0, row + 29.0, 11, WHITE, "Normal Envelope");
    pen.rect(383.0, row + 17.0, 398.0, row + 29.0, WHITE);
    pen.rect(385.0, row + 19.0, 396.0, row + 27.0, BLACK);
    pen.label(522.0, row + 29.0, 11, WHITE, "Fuel Burn");
    pen.rect(584.0, row + 22.0, 628.0, row + 25.0, BAR_GREEN);
}

/// Draw the graph, taller when zoomed.
pub(super) fn wb_graph(pen: &mut Pen, result: &Result, zoom: bool) {
    let bottom: f32 = if zoom { 703.0 } else { 449.0 };
    pen.rect(155.0, 80.0, 705.0, bottom, BLACK);
    pen.frame(155.0, 80.0, 705.0, bottom, "Station vs Weight");
    let mut axes = Axes::new(bottom - if zoom { 139.0 } else { 116.0 });
    let land = result.estimated
        && result.landing_fuel_lb >= 0.0
        && result.landing_fuel_lb.is_finite()
        && usable(&result.landing);
    let mut highest = result.zero.lb;
    // Ramp includes taxi fuel: a static planning figure, not the start of
    // the trace in flight. Current counts while taxi is incomplete.
    for p in [&result.zero, &result.takeoff, &result.current] {
        axes.include(p);
        if usable(p) {
            highest = max(highest, p.lb);
        }
    }
    if land {
        axes.include(&result.landing);
        highest = max(highest, result.landing.lb);
    }
    axes.grid(pen);
    axes.envelope(pen);
    pen.live(|pen| {
        burn(pen, &axes, &result.zero, highest - result.zero.lb);
        markers(pen, &axes, result, land);
    });
    legend(pen, bottom, result, zoom, land);
}
