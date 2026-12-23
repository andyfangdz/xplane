//! Right-hand pressure screen, horizontal installation. The pointer stays
//! in the middle as each scale moves. A separate drum shows the ones of
//! airspeed or the last two digits of altitude.
use super::*;
use crate::standby::knob::HPA_PER_INHG;
const MID: f32 = 124.;
const MAGENTA: Color = Color::from_rgb(237, 35, 220);

fn digits(p: &Pane, x: f32, y: f32, size: [f32; 2], value: &str) {
    p.font.text_transformed(
        &p.painter,
        p.at(x, y + 8. * size[1]),
        Large,
        TextAlign::Right,
        value,
        WHITE,
        size.into(),
        0.,
    );
}

fn barometer(p: &Pane, k: &Knob, r: Reading) {
    let ink = if k.green_s > 0. { GREEN } else { WHITE };
    p.text(160., 18., Medium, WHITE, "BARO");
    if r.sync && k.green_s <= 0. {
        p.poly(&[[129., 5.], [129., 17.], [135., 11.]], WHITE);
        p.poly(&[[191., 5.], [191., 17.], [185., 11.]], WHITE);
    }
    p.fill(119., 22., 201., 52., ink);
    p.fill(121., 24., 199., 50., BLACK);
    match r.baro {
        Some(v) => {
            let label = if k.settings[1] == 1 {
                format!("{:.0}", v * HPA_PER_INHG)
            } else {
                format!("{v:.2}")
            };
            p.text(160., 44., Large, ink, &label);
        }
        None => p.cross(124., 25., 196., 49., 3.),
    }
}

fn airspeed(p: &Pane, reading: Option<f32>) {
    let Some(v) = reading else {
        p.cross(5., 11., 106., 237., 7.);
        return;
    };
    let scale = v.max(20.);
    let y = |kt: f32| MID + (scale - kt) * 248. / 50.;
    // SR20 G6 indicated limits from the same table as the fallback MD302 tape.
    for (lo, hi, width, color) in [
        (71., 164., 10., GREEN),
        (164., 201., 10., YELLOW),
        (62., 110., 5., WHITE),
        (201., 550., 10., RED),
    ] {
        p.fill(0., y(hi).max(0.), width, y(lo).min(248.), color);
    }
    let centre = (scale / 5.).floor() as i32;
    for i in centre - 5..=centre + 6 {
        if !(4..=100).contains(&i) {
            continue;
        }
        let pos = y(i as f32 * 5.);
        let major = i.rem_euclid(2) == 0;
        p.fill(
            if major { 11. } else { 17. },
            pos - 1.3,
            26.,
            pos + 1.3,
            WHITE,
        );
        if major {
            p.text(50., pos + 6., Medium, WHITE, &(i * 5).to_string());
        }
    }
    for (inset, color) in [(0., WHITE), (2., BLACK)] {
        p.fill(29. + inset, 103. + inset, 104. - inset, 145. - inset, color);
        p.fill(75. + inset, 83. + inset, 104. - inset, 165. - inset, color);
        p.poly(
            &[[21. + inset, MID], [31. + inset, 116.], [31. + inset, 132.]],
            color,
        );
    }
    p.text(89., 182., Small, WHITE, "KTS");
    if v < 20. {
        p.text(66., 132., Large, WHITE, "---");
        return;
    }
    // Carry the tens at the same detent as the ones. The surrounding
    // digits scroll through the taller, clipped portion of the aperture.
    let ones = p.clip(77., 85., 102., 163.);
    let centre = v.round() as i32;
    for n in centre - 2..=centre + 2 {
        let y = MID + (v - n as f32) * 31.;
        digits(&ones, 100., y, [1.5, 1.65], &n.rem_euclid(10).to_string());
    }
    digits(p, 76., MID, [1.52, 1.65], &(centre / 10).to_string());
}

fn altitude(p: &Pane, k: &Knob, r: Reading) {
    let Some(alt) = r.alt else {
        p.cross(182., 63., 309., 237., 7.);
        return;
    };
    let metric = k.settings[0] != 0;
    let factor = if metric { 0.3048 } else { 1. };
    let units = if metric { "M" } else { "FEET" };
    let height = alt * factor;
    let y = |ft: f32| MID + (height - ft) * 248. / 400.;
    let centre = (height / 25.).floor() as i32;
    for n in centre - 8..=centre + 9 {
        let pos = y(n as f32 * 25.);
        let major = n.rem_euclid(4) == 0;
        p.fill(
            293.,
            pos - 1.3,
            if major { 313. } else { 304. },
            pos + 1.3,
            WHITE,
        );
        if major {
            let value = n * 25;
            let label = if value >= 0 {
                format!("{value:03}")
            } else {
                value.to_string()
            };
            p.font.text(
                &p.painter,
                p.at(286., pos + 6.),
                Medium,
                TextAlign::Right,
                &label,
                WHITE,
            );
        }
    }
    if k.settings[4] != 0 {
        let end = y(height + r.trend_ft * factor).clamp(0., 248.);
        p.fill(313., end.min(MID), 320., end.max(MID), MAGENTA);
    }
    for (inset, color) in [(0., WHITE), (2., BLACK)] {
        p.fill(
            166. + inset,
            103. + inset,
            285. - inset,
            145. - inset,
            color,
        );
        p.fill(244. + inset, 83. + inset, 285. - inset, 165. - inset, color);
        p.poly(
            &[
                [293. - inset, MID],
                [283. - inset, 116.],
                [283. - inset, 132.],
            ],
            color,
        );
    }
    let drum = p.clip(246., 85., 283., 163.);
    let tick = height / 20.;
    let nearest = tick.round() as i32;
    for i in nearest - 2..=nearest + 2 {
        let y = MID + (tick - i as f32) * 28.;
        digits(
            &drum,
            282.,
            y,
            [1.25, 1.22],
            &format!("{:02}", (i * 20).abs() % 100),
        );
    }
    let hundreds = (nearest * 20).abs() / 100;
    let sign = if nearest < 0 { "-" } else { "" };
    digits(p, 245., MID, [1.25, 1.22], &(hundreds % 10).to_string());
    if hundreds >= 10 || nearest < 0 {
        let prefix = if hundreds < 10 {
            sign.to_string()
        } else {
            format!("{sign}{}", hundreds / 10)
        };
        digits(p, 226., MID, [1.35, 1.65], &prefix);
    }
    p.text(197., 163., Small, WHITE, units);
}

pub(super) fn paint(p: &Pane, k: &Knob, reading: Reading) {
    p.fill(0., 0., 320., 248., BLACK);
    airspeed(p, reading.ias);
    altitude(p, k, reading);
    barometer(p, k, reading);
}
