//! Pilot-facing controls, prompt and self test. No invented equipment
//! serial numbers, cell temperature or certified battery capacity.
use super::*;
use crate::standby::knob::{OPTIONS, VALUES};

const FOCUS: Color = Color::from_rgb(19, 120, 57);

pub(super) fn startup(left: &Pane, right: &Pane, elapsed: f64) {
    left.text(160., 94., Large, WHITE, "MD302");
    left.text(160., 134., Medium, WHITE, "STANDBY");
    left.fill(46., 164., 274., 169., GREY);
    left.fill(
        46.,
        164.,
        46. + (228. * elapsed / sr20g6_core::md302::START_S) as f32,
        169.,
        GREEN,
    );
    right.text(160., 130., Medium, WHITE, "SELF TEST");
}

pub(super) fn shutdown(p: &Pane, md: &Md302, k: &Knob) {
    p.fill(21., 17., 299., 231., WHITE);
    p.fill(23., 19., 297., 229., BLACK);
    p.fill(23., 19., 297., 51., Color::from_rgb(205, 29, 36));
    p.text(160., 42., Medium, WHITE, "POWERING DOWN");
    p.text(160., 87., Medium, WHITE, "AUTO SHUTDOWN IN");
    p.text(
        160.,
        118.,
        Large,
        WHITE,
        &format!("{:.0} SEC", md.countdown_s.ceil()),
    );
    p.text(160., 161., Medium, WHITE, "SELECT AND PUSH");
    for (i, (x, label)) in [(113., "ON"), (207., "OFF")].into_iter().enumerate() {
        if k.cursor == i {
            p.fill(x - 31., 183., x + 31., 217., WHITE);
            p.fill(x - 29., 185., x + 29., 215., FOCUS);
        }
        p.text(x, 207., Medium, WHITE, label);
    }
}

pub(super) fn brightness(p: &Pane, bias: f32) {
    p.fill(16., 39., 44., 187., Color::from_black_alpha(214));
    p.text(30., 57., Small, WHITE, "+");
    p.fill(25., 65., 35., 161., GREY);
    p.fill(25., 113. - 53. * bias, 35., 161., GREEN);
    p.text(30., 179., Small, WHITE, "-");
}

pub(super) fn menu(p: &Pane, md: &Md302, k: &Knob) {
    p.fill(18., 8., 302., 240., WHITE);
    p.fill(20., 10., 300., 238., BLACK);
    p.fill(20., 10., 300., 36., BLUE);
    if k.page == View::Battery {
        p.text(160., 30., Medium, WHITE, "BATTERY INFO");
        p.text(160., 79., Medium, WHITE, "ESTIMATED RUN TIME");
        p.text(
            160.,
            114.,
            Large,
            GREEN,
            &format!("{:.0} MIN", md.minutes()),
        );
        p.text(
            160.,
            162.,
            Medium,
            WHITE,
            &format!("CHARGE  {:.0}%", 100. * md.charge),
        );
        p.text(160., 213., Medium, WHITE, "PUSH TO RETURN");
        return;
    }
    p.text(160., 30., Medium, WHITE, "OPTIONS MENU");
    for (i, label) in OPTIONS.iter().enumerate() {
        if i == 7 && !md.on_battery() {
            continue;
        }
        let y = 54. + i as f32 * 24.;
        if k.cursor == i && k.page == View::Menu {
            p.fill(24., y - 18., 157., y + 5., FOCUS);
        }
        p.font.text(
            &p.painter,
            p.at(29., y),
            Medium,
            TextAlign::Left,
            label,
            WHITE,
        );
        if let Some(values) = VALUES.get(i) {
            let selected = k.page == View::Edit && k.cursor == i;
            let value = if selected {
                p.fill(159., y - 18., 296., y + 5., FOCUS);
                k.choice
            } else {
                k.settings[i]
            };
            p.text(
                228.,
                y,
                Medium,
                if selected { WHITE } else { GREY },
                values[value],
            );
        }
    }
}
