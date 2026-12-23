//! Independent pitch ladder, bank scale and slip ball. Coordinates are
//! top-down. A positive right bank rotates the world counterclockwise.
use super::*;

const SKY: Color = Color::from_rgb(66, 171, 226);
const EARTH: Color = Color::from_rgb(132, 28, 34);
const PITCH: f32 = 2.8;

fn rotated(x: f32, y: f32, angle: f32) -> [f32; 2] {
    let (sn, cs) = angle.sin_cos();
    [160. + x * cs - y * sn, 124. + x * sn + y * cs]
}

fn world(p: &Pane, pitch: f32, bank: f32) {
    let angle = -bank.to_radians();
    let edge = PITCH * pitch;
    let at = |x, y| rotated(x, y, angle);
    p.fill(0., 0., 320., 248., SKY);
    p.poly(
        &[
            at(-260., edge),
            at(260., edge),
            at(260., 365.),
            at(-260., 365.),
        ],
        EARTH,
    );
    p.line(at(-260., edge), at(260., edge), 3., WHITE);
    let ladder = p.clip(10., 18., 310., 219.);
    for n in -18_i32..=18 {
        let y = edge - n as f32 * 5. * PITCH;
        if n == 0 || y.abs() > 66. {
            continue;
        }
        let wide = n % 2 == 0;
        let x = if wide { 39. } else { 15. };
        ladder.line(at(-x, y), at(x, y), 2.7, WHITE);
        if wide {
            for side in [-1., 1.] {
                let [x, y] = at(55. * side, y + 6.);
                p.font.text_rotated(
                    &ladder.painter,
                    p.at(x, y),
                    Medium,
                    TextAlign::Center,
                    &(n * 5).abs().to_string(),
                    WHITE,
                    angle,
                );
            }
        }
        // Guide p.6. Chevrons point back to the horizon beyond ±45°.
        if pitch.abs() > 45. && n.abs() >= 10 && wide {
            let to = -n.signum() as f32 * 14.;
            ladder.line(at(-18., y + to), at(0., y + to * 0.2), 4., RED);
            ladder.line(at(18., y + to), at(0., y + to * 0.2), 4., RED);
        }
    }
    let polar = |a: f32, radius: f32| rotated(0., -radius, a.to_radians() + angle);
    for deg in [-60_i32, -45, -30, -20, -10, 10, 20, 30, 45, 60] {
        let d = deg as f32;
        if deg.abs() == 45 {
            p.poly(
                &[polar(d - 2.6, 113.), polar(d + 2.6, 113.), polar(d, 104.)],
                WHITE,
            );
        } else {
            let radius = if deg % 30 == 0 { 99. } else { 105. };
            p.line(polar(d, radius), polar(d, 116.), 4., WHITE);
        }
    }
    p.poly(&[[153., 38.], [167., 38.], [160., 19.]], WHITE);
    p.poly(&[at(-8., -121.), at(8., -121.), at(0., -105.)], WHITE);
}

fn airplane(p: &Pane, symbol: usize) {
    let shade = Color::from_rgb(170, 143, 23);
    for s in [-1., 1.] {
        let at = |x: f32, y| [160. + x * s, y];
        p.poly(
            &[at(115., 121.), at(75., 121.), at(71., 124.), at(115., 124.)],
            YELLOW,
        );
        p.poly(
            &[at(115., 127.), at(75., 127.), at(71., 124.), at(115., 124.)],
            shade,
        );
        match symbol {
            0 => {
                p.poly(&[at(0., 124.), at(47., 141.), at(0., 135.)], YELLOW);
                p.poly(&[at(0., 135.), at(47., 141.), at(0., 140.)], shade);
            }
            1 => {
                p.poly(&[at(3., 124.), at(48., 141.), at(9., 135.)], YELLOW);
                p.line(at(3., 124.), at(9., 135.), 3., shade);
            }
            _ => {
                p.line(at(75., 124.), at(29., 124.), 5., YELLOW);
                p.line(at(29., 124.), at(29., 135.), 5., YELLOW);
                p.fill(156., 120., 164., 128., YELLOW);
            }
        }
    }
}

fn compass(p: &Pane, hdg: Option<f32>) {
    let mut value = String::from("---");
    if let Some(h) = hdg {
        let centre = (h / 10.).round() as i32;
        for tick in centre - 6..=centre + 6 {
            let x = 160. + (tick as f32 * 10. - h) * 2.8;
            if (x - 160.).abs() < 40. {
                continue;
            }
            let n = tick.rem_euclid(36);
            if n % 3 == 0 {
                let label = match n {
                    0 => String::from("N"),
                    9 => String::from("E"),
                    18 => String::from("S"),
                    27 => String::from("W"),
                    _ => n.to_string(),
                };
                p.text(x, 245., Medium, WHITE, &label);
            } else {
                p.fill(x - 1.4, 239., x + 1.4, 248., WHITE);
            }
        }
        value = format!("{:03}", (h.round() as i32).rem_euclid(360));
    }
    p.fill(130., 220., 190., 248., WHITE);
    p.fill(132., 222., 188., 246., BLACK);
    p.text(160., 241., Medium, WHITE, &value);
    if value != "---" {
        // Heading from the primary avionics, marked by inward pointers.
        p.poly(&[[134., 229.], [134., 239.], [140., 234.]], GREY);
        p.poly(&[[186., 229.], [186., 239.], [180., 234.]], GREY);
    }
}

fn slip(p: &Pane, degrees: f32) {
    let x = 58.;
    p.painter.rect_filled(
        p.rect(10., 205., 106., 219.),
        4.,
        Color::from_black_alpha(205),
    );
    p.painter
        .circle_filled(p.at(x + (degrees * 4.).clamp(-40., 40.), 212.), 6., WHITE);
    for pos in [x - 8., x + 8.] {
        p.fill(pos - 1., 205., pos + 1., 219., WHITE);
    }
}

fn mask(p: &Pane) {
    // Subtle annuli darken the corners of the square glass.
    for i in 0..9 {
        p.painter.circle_stroke(
            p.at(160., 124.),
            125. + 9. * i as f32,
            Stroke::new(9.4, Color::from_black_alpha((i * 25 + 20) as u8)),
        );
    }
}

pub(super) fn paint(p: &Pane, md: &Md302, k: &Knob, reading: Reading) {
    if let Some([pitch, bank, ball]) = reading.attitude {
        world(p, pitch, bank);
        if k.settings[3] != 0 {
            mask(p);
        }
        airplane(p, k.settings[2]);
        slip(p, ball);
        compass(p, reading.heading);
    } else {
        p.cross(12., 12., 308., 236., 10.);
    }
    if md.on_battery() {
        p.fill(294., 7., 302., 11., WHITE);
        p.fill(289., 10., 307., 35., WHITE);
        p.fill(291., 12., 305., 33., BLACK);
        if md.low_battery() {
            p.cross(287., 8., 309., 37., 3.);
        } else {
            let y = 33. - (21. * md.charge) as f32;
            p.fill(291., y, 305., 33., GREEN);
        }
    }
}
