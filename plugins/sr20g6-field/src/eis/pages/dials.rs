//! The dial page: the stock layout with the SR20 operating bands of
//! 11934-005 sections 2-9 and 2-10.
use super::EngineFrame;
use xplane_g1000::{
    FontSize, Layer, TextAlign,
    widgets::{DialRay, DialTicks, InstrumentFont, InstrumentPainter, RadialGauge, color},
};

const WHITE: u32 = 0xffff_ffff;
/// The operating band green of the Garmin pilot's guide figures.
const GREEN: u32 = 0xff65_bc46;
const RED: u32 = 0xffff_0000;
const YELLOW: u32 = 0xffff_ff00;
const CYAN: u32 = 0xff00_ffff;

struct Dial {
    x: f32,
    name: &'static str,
    range: [f32; 2],
    step: usize,
    major: &'static [f32],
    bands: &'static [(f32, f32, u32)],
}

// The two oil scales share a pivot but sweep in opposite directions.
const DIALS: [Dial; 6] = [
    Dial {
        x: 97.,
        name: "% Power",
        range: [0., 100.],
        step: 5,
        major: &[0., 20., 40., 60., 80., 100.],
        bands: &[(0., 100., GREEN)],
    },
    Dial {
        x: 304.,
        name: "RPM x100",
        range: [0., 3000.],
        step: 100,
        major: &[0., 500., 1000., 1500., 2000., 2500., 3000.],
        bands: &[(500., 2700., GREEN), (2700., 3000., RED)],
    },
    Dial {
        x: 511.,
        name: "Man \"Hg",
        range: [10., 35.],
        step: 1,
        major: &[10., 15., 20., 25., 30., 35.],
        bands: &[(15., 29.5, GREEN)],
    },
    Dial {
        x: 718.,
        name: "FFlow GPH",
        range: [0., 25.],
        step: 1,
        major: &[0., 5., 10., 15., 20., 25.],
        bands: &[],
    },
    Dial {
        x: 925.,
        name: "ºF",
        range: [75., 250.],
        step: 25,
        major: &[75., 100., 150., 200., 250.],
        bands: &[(100., 235., GREEN), (235., 250., RED)],
    },
    Dial {
        x: 925.,
        name: "PSI",
        range: [0., 115.],
        step: 10,
        major: &[0., 30., 60., 90., 115.],
        bands: &[
            (0., 25., RED),
            (25., 55., YELLOW),
            (55., 95., GREEN),
            (95., 115., YELLOW),
        ],
    },
];

fn scale(draw: &InstrumentPainter, center: [f32; 2], gauge: &RadialGauge<'_>, dial: &Dial) {
    let [lo, hi] = dial.range;
    let small: Vec<_> = (lo as usize..=hi as usize)
        .step_by(dial.step)
        .map(|v| v as f32)
        .filter(|v| !dial.major.contains(v))
        .collect();
    gauge.paint_marked(
        draw,
        center,
        &[
            DialTicks {
                values: &small,
                outer: 83.,
                inner: 77.,
                color: WHITE,
                width: 1.4,
            },
            DialTicks {
                values: dial.major,
                outer: 83.,
                inner: 71.,
                color: WHITE,
                width: 2.,
            },
        ],
        WHITE,
    );
}

fn flag(draw: &InstrumentPainter, x: f32, y: f32, w: f32, h: f32) {
    draw.segments(
        [
            [[x - w, y - h], [x + w, y + h]],
            [[x - w, y + h], [x + w, y - h]],
        ],
        YELLOW,
        3.,
    );
}

pub(super) fn paint(
    draw: &InstrumentPainter,
    font: &InstrumentFont,
    layer: Layer,
    s: &EngineFrame,
) {
    let text = |x, y, size, label: &str, ink| {
        font.text(
            &draw.painter,
            draw.point([x, y]),
            size,
            TextAlign::Center,
            label,
            color(ink),
        );
    };
    for (i, dial) in DIALS.iter().enumerate() {
        let x = dial.x;
        let center = [x, 164.];
        let disc = |r, ink| {
            draw.painter
                .circle_filled(draw.point(center), r, color(ink));
        };
        let (start, sweep, offset) = match i {
            4 => (140., 100., -25.),
            5 => (40., -100., 25.),
            _ => (165., 210., 0.),
        };
        let flow = [(0., s.top, GREEN)];
        let gauge = RadialGauge {
            radius: 80.,
            range: dial.range,
            start_degrees: start,
            sweep_degrees: sweep,
            bands: if i == 3 && s.top > 0. && s.top <= 21. {
                &flow
            } else {
                dial.bands
            },
            band_width: 6.,
            tick_intervals: 0,
            needle_inset: 0.,
            value: None,
            layer: Layer::Background,
        };
        let oil = i >= 4;
        if layer == Layer::Background {
            if i != 5 {
                disc(94., 0xff4d_4d4d);
                disc(84., 0xff1a_1a1a);
            }
            if i != 3 {
                scale(draw, center, &gauge, dial);
            }
            for &mark in dial.major {
                let [u, v] = gauge.point_at(center, if oil { 55. } else { 57. }, mark);
                let number = if i == 1 { mark / 100. } else { mark };
                text(u, v + 5., FontSize::Small, &number.to_string(), WHITE);
            }
            if i == 5 {
                draw.line(
                    gauge.point_at(center, 83., 115.),
                    gauge.point_at(center, 71., 115.),
                    RED,
                    3.,
                );
            }
            continue;
        }
        // Paint the fuel marks with the live altitude-dependent band so
        // the white graduations always sit on top of the green arc.
        if i == 3 {
            scale(draw, center, &gauge, dial);
        }
        let value = s.values[i];
        let ink = if value.is_finite() {
            s.colors[i]
        } else {
            WHITE
        };
        let label_y = if oil { 184. } else { 203. };
        text(x + offset, label_y, FontSize::Small, dial.name, ink);
        if !value.is_finite() {
            if oil {
                flag(draw, x + offset * 1.7, 151., 22., 24.);
                flag(draw, x + offset, 224., 16., 9.);
            } else {
                flag(draw, x, 161., 53., 26.);
                flag(draw, x, 224., 26., 10.);
            }
            continue;
        }
        if i == 3 && s.target > 0. && s.target <= dial.range[1] {
            let a = start + sweep * s.target / dial.range[1];
            draw.tri(
                [
                    gauge.point_at(center, 77., s.target),
                    DialRay::clockwise(center, a - 4.).point(90.),
                    DialRay::clockwise(center, a + 4.).point(90.),
                ],
                CYAN,
            );
        }
        let [dx, dy] = gauge.point_at([0., 0.], 3.8, value);
        draw.tri(
            [
                gauge.point_at(center, 76., value),
                [x - dy, center[1] + dx],
                [x + dy, center[1] - dx],
            ],
            ink,
        );
        disc(8., 0xff00_0000);
        let digits = match i {
            0 => format!("{:.0}", value.max(0.)),
            1 => format!("{:.0}", (value / 10.).round() * 10.),
            2 | 3 => format!("{value:.1}"),
            _ => format!("{value:.0}"),
        };
        let (size, y) = if oil {
            (FontSize::Medium, 231.)
        } else {
            (FontSize::Large, 232.)
        };
        let invert = ink == RED && s.flash != 0;
        if invert {
            let [w, h] = size.cell().map(f32::from);
            let width = w * digits.len() as f32 + 2.;
            draw.rect(
                x + offset - width / 2.,
                y - f32::from(size.baseline()),
                width,
                h,
                RED,
            );
        }
        text(
            x + offset,
            y,
            size,
            &digits,
            if invert { WHITE } else { ink },
        );
    }
}
