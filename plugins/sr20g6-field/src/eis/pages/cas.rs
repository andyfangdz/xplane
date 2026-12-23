//! The crew alerting window beside the lower altimeter, the ALERTS softkey
//! and the Alerts window, drawn on the pilot display, in reversion, and on
//! the multifunction display when it is the only one left.
//!
//! Garmin 190-00820-12, figure A-1 and 190-00498-08, figure A-1 for the
//! layout; 190-02183-03, figure A-1 for the scroll bar. The message window
//! stands right of the vertical speed tape with its foot level with the
//! barometric setting and grows upward. The Alerts window is in the lower
//! right corner above the transponder and clock, which stay in view.
//! Positions are display texels, from the simulator's own pilot display: the
//! vertical speed pointer ends near x 877, the barometric setting at y 484,
//! and its own windows fill exactly the rectangle of [`ALERTS`].
use super::{
    Composition,
    display::{Align, BLACK, Pen, advance},
    scene::Spacing,
};
use crate::runtime::Runtime;
use sr20g6_core::{
    cas::{Cas, Entry, Level},
    eis::{CYAN, Ink, RED, WHITE, YELLOW},
};

/// Message window edges: left, right and foot.
pub(super) const LEFT: f32 = 880.0;
const RIGHT: f32 = 1024.0;
const BOTTOM: f32 = 484.0;
/// One message line.
const ROW: f32 = 19.0;
/// Lines that fit under the top of the altitude tape's window.
pub(super) const MAX_LINES: usize = 22;
/// The strike of both windows, its advance and cell height, which is also
/// the line spacing of the Alerts window.
const MEDIUM: i32 = 11;
const LINE: f32 = 24.0;
/// The pointer ends at 878. Allow two texels beyond its outline, then
/// leave a clear inset on both sides even for FLAPS OVERSPEED.
pub(super) const WIDTH: u16 = (RIGHT - LEFT) as u16;
const INSET: f32 = 2.;
pub(super) fn spacing(text: &str) -> Spacing {
    Spacing::fit(text, 10., RIGHT - LEFT - 2. * INSET - MEDIUM as f32)
}
/// Small strike advance, for the softkey.
const SMALL: i32 = 8;
/// The ALERTS softkey: the twelfth key of the softkey row.
pub(super) const SOFTKEY: [u16; 4] = [939, 742, 1024, 768];
/// The Alerts window.
pub(super) const ALERTS: [u16; 4] = [709, 488, 1015, 712];
/// Characters on one of its lines.
const COLUMNS: usize = 26;
/// Fill of an unlit softkey.
const KEY_FILL: Ink = 0xff202020;
/// Lines between the entries and the scroll bar's track.
const RULE: Ink = 0xff909090;

/// Colour of a level.
fn ink(level: Level) -> Ink {
    match level {
        Level::Warning => RED,
        Level::Caution => YELLOW,
        Level::Advisory => WHITE,
    }
}

/// Text on a lit fill of a level's colour.
fn on_fill(level: Level) -> Ink {
    if level == Level::Warning {
        WHITE
    } else {
        BLACK
    }
}

/// Outline of a rectangle.
fn outline(p: &mut Pen, [l, t, r, b]: [f32; 4], ink: Ink) {
    p.lines(
        ink,
        1.0,
        &[
            [l, t],
            [r, t],
            [r, t],
            [r, b],
            [r, b],
            [l, b],
            [l, b],
            [l, t],
        ],
    );
}

/// Top of the message window for these lines, its foot when empty.
pub(super) fn window_top(lines: &[Entry]) -> f32 {
    if lines.is_empty() {
        return BOTTOM;
    }
    let shown = lines.len().min(MAX_LINES);
    let unacked = lines.iter().filter(|e| !e.acked).count();
    let divider = if unacked > 0 && unacked < shown {
        3.0
    } else {
        0.0
    };
    BOTTOM - 4.0 - shown as f32 * ROW - divider
}

/// Draw the window, the softkey and, when open, the Alerts window onto a
/// composition, and list the rectangles to copy. With no message everything
/// is left to the simulator, its own ALERTS softkey included.
pub(super) fn draw(c: &mut Composition, rt: &Runtime, pilot: bool, flash_seconds: f64) {
    let cas = &rt.cas.cas;
    let lines = cas.lines();
    if !cas.has_alerts() {
        return;
    }
    let top = window_top(lines);
    let mut p = Pen::new(&mut c.cas, flash_seconds);
    p.live(|p| {
        if !lines.is_empty() {
            messages(p, cas, top);
        }
        softkey(p, cas);
        if cas.window_on(pilot) {
            alerts_window(p, cas, pilot);
        }
    });
    if !lines.is_empty() {
        c.extra.push([
            LEFT as u16,
            top.floor() as u16,
            RIGHT as u16,
            BOTTOM as u16 + 1,
        ]);
    }
    c.extra.push(SOFTKEY);
    if cas.window_on(pilot) {
        c.extra.push(ALERTS);
    }
}

/// The message window.
fn messages(p: &mut Pen, cas: &Cas, top: f32) {
    p.rect(LEFT, top, RIGHT, BOTTOM + 1.0, BLACK);
    outline(p, [LEFT + 0.5, top + 0.5, RIGHT - 0.5, BOTTOM + 0.5], WHITE);
    let mut y = top + 2.0;
    let unacked = cas.unacked();
    for (i, e) in cas.lines().iter().take(MAX_LINES).enumerate() {
        if i == unacked && i > 0 {
            // The white line between new and acknowledged messages.
            p.rect(LEFT + 2.0, y, RIGHT - 2.0, y + 2.0, WHITE);
            y += 3.0;
        }
        let flashing = !e.acked && cas.flash_on();
        let color = if flashing {
            p.rect(LEFT + 2.0, y, RIGHT - 2.0, y + ROW - 1.0, ink(e.level));
            on_fill(e.level)
        } else {
            ink(e.level)
        };
        p.spaced(
            LEFT + INSET,
            y + 15.0,
            MEDIUM,
            spacing(e.text()),
            color,
            e.text(),
        );
        y += ROW;
    }
}

/// The ALERTS softkey: the pending level flashes until acknowledged; then
/// the key stays lit while messages are listed.
fn softkey(p: &mut Pen, cas: &Cas) {
    let [l, t, r, b] = SOFTKEY.map(f32::from);
    let (label, level, on) = cas.softkey();
    let (fill, text) = match (level, on) {
        (Some(level), true) => (ink(level), on_fill(level)),
        (None, true) => (WHITE, BLACK),
        _ => (KEY_FILL, WHITE),
    };
    p.rect(l, t, r, b, BLACK);
    outline(p, [l, t, r - 1.0, b], WHITE);
    p.rect(l + 1.0, t + 1.0, r - 1.0, b, fill);
    p.text_at((l + r) / 2.0, t + 18.0, SMALL, text, label, Align::Center);
}

/// Break text into lines of at most `columns` characters between words.
fn wrap(text: &str, columns: usize) -> Vec<String> {
    let mut lines: Vec<String> = Vec::new();
    for word in text.split(' ') {
        match lines.last_mut() {
            Some(line) if line.len() + 1 + word.len() <= columns => {
                line.push(' ');
                line.push_str(word);
            }
            _ => lines.push(word.to_owned()),
        }
    }
    lines
}

/// Height of an entry in the Alerts window: its lines, two at least.
fn entry_height(lines: usize) -> f32 {
    lines.max(2) as f32 * LINE + 13.0
}

/// First entry shown: as far up the list as keeps the cursor's in view.
fn first_shown(heights: &[f32], cursor: usize, space: f32) -> usize {
    let mut used = heights[cursor];
    let above = heights[..cursor].iter().rev().take_while(|&&h| {
        used += h;
        used <= space
    });
    cursor - above.count()
}

/// The Alerts window: each message's name and a sentence, in list order, the
/// name under the cursor inverted.
fn alerts_window(p: &mut Pen, cas: &Cas, pilot: bool) {
    let [l, t, r, b] = ALERTS.map(f32::from);
    p.rect(l, t, r, b, BLACK);
    outline(p, [l + 0.5, t + 0.5, r - 0.5, b - 0.5], WHITE);
    p.label((l + r) / 2.0, t + 17.0, MEDIUM, CYAN, "ALERTS");
    p.rect(l + 4.0, t + 20.0, r - 4.0, t + 21.0, WHITE);

    let lines: Vec<_> = cas
        .lines()
        .iter()
        .map(|e| (e.text(), e.sentence(), WHITE))
        .chain(cas.messages().iter().map(|m| {
            (
                m.id.title(),
                m.id.detail(),
                if m.active { WHITE } else { RULE },
            )
        }))
        .collect();
    let text: Vec<_> = lines
        .iter()
        .map(|(name, detail, _)| wrap(&format!("{name} - {detail}"), COLUMNS))
        .collect();
    let heights: Vec<f32> = text.iter().map(|t| entry_height(t.len())).collect();
    let (top, foot) = (t + 21.0, b - 3.0);
    let cursor = cas.cursor_on(pilot);
    let first = first_shown(&heights, cursor, foot - top);
    let left = l + 5.0;
    let right = left + advance(MEDIUM, &" ".repeat(COLUMNS));
    let mut y = top;
    let mut last = first;
    for i in first..lines.len() {
        if y + heights[i] > foot {
            break;
        }
        for (n, line) in text[i].iter().enumerate() {
            let baseline = y + 20.0 + n as f32 * LINE;
            let (name, _, color) = lines[i];
            p.text_at(left, baseline, MEDIUM, color, line, Align::Left);
            if n == 0 && i == cursor {
                let end = left + advance(MEDIUM, name);
                p.rect(
                    left - 1.0,
                    baseline - 16.0,
                    end + 1.0,
                    baseline + 4.0,
                    color,
                );
                p.text_at(left, baseline, MEDIUM, BLACK, name, Align::Left);
            }
        }
        y += heights[i];
        p.rect(left, y - 1.0, right, y, RULE);
        last = i + 1;
    }
    if first > 0 || last < lines.len() {
        scroll_bar(p, r - 8.0, [top + 4.0, foot - 2.0], cursor, lines.len());
    }
}

/// A scroll bar centred on `x` with its thumb at one entry of the list.
fn scroll_bar(p: &mut Pen, x: f32, [top, foot]: [f32; 2], at: usize, of: usize) {
    p.polygon(
        WHITE,
        &[[x, top], [x - 4.0, top + 4.0], [x + 4.0, top + 4.0]],
    );
    p.polygon(
        WHITE,
        &[[x, foot], [x + 4.0, foot - 4.0], [x - 4.0, foot - 4.0]],
    );
    let (top, foot) = (top + 6.0, foot - 6.0);
    p.rect(x - 1.0, top, x + 1.0, foot, RULE);
    let step = (foot - top) / of as f32;
    let thumb = top + step * at as f32;
    p.rect(x - 3.0, thumb, x + 3.0, thumb + step.max(8.0), WHITE);
}

#[cfg(test)]
mod tests {
    use super::super::{Shown, render, scene::Shape};
    use super::*;
    use crate::runtime::testing;
    use sr20g6_core::{
        cas::{Id, Sample},
        eis::View,
    };

    /// A runtime with four messages: two new, two acknowledged.
    fn busy() -> Runtime {
        let (mut rt, _sim) = testing::runtime();
        let cas = &mut rt.cas.cas;
        cas.update(1.0, &Sample::default());
        let mut s = Sample {
            park: 2.0,
            fan: [0.0, 1.0],
            ..Sample::default()
        };
        cas.update(0.1, &s);
        for _ in 0..3 {
            cas.press(); // the caution, the advisory, the window closed
        }
        assert!(!cas.any_window());
        s.co = 3.0;
        s.alt = [2.0, 0.0];
        cas.update(0.1, &s);
        rt
    }

    fn texts(c: &Composition) -> Vec<String> {
        c.cas
            .items
            .iter()
            .filter_map(|i| match &i.shape {
                Shape::Text { text, .. } | Shape::Spaced { text, .. } => Some(text.clone()),
                _ => None,
            })
            .collect()
    }

    #[test]
    fn window_on_the_pilot_display_in_normal_and_reversion() {
        let mut rt = busy();
        let c = render(&mut rt, true, View::Power).unwrap();
        assert_eq!(c.shown, Shown::Power);
        let t = texts(&c);
        let at = |s: &str| t.iter().position(|x| x == s).unwrap();
        assert!(at("CO LVL HIGH") < at("ALT 1"));
        assert!(at("ALT 1") < at("PARK BRAKE"));
        assert!(at("PARK BRAKE") < at("PFD FAN FAIL"));
        assert!(t.iter().any(|x| x == "WARNING"));
        assert_eq!(c.extra.len(), 2);
        assert_eq!(c.extra[1], SOFTKEY);
        // Beside the lower altimeter, its foot level with the barometric
        // setting, clear of the simulator's windows below.
        assert_eq!(c.extra[0], [880, 401, 1024, 485]);
        assert!(c.extra[0][3] < ALERTS[1]);
        assert!(rt.cas.on_pfd);
        assert_eq!(rt.cas.draws, 1.0);
        let c = render(&mut rt, true, View::BackupStrip).unwrap();
        assert_eq!(c.extra.len(), 2);
        // Both reversionary GDUs annunciate and share acknowledgements.
        rt.cas.display = [true, true];
        let c = render(&mut rt, false, View::BackupStrip).unwrap();
        assert_eq!(c.extra.len(), 2);
        assert!(texts(&c).iter().any(|x| x == "WARNING"));
        let c = render(&mut rt, false, View::Engine).unwrap();
        assert!(c.extra.is_empty());
        // The multifunction display alone carries it.
        rt.cas.display = [false, true];
        let c = render(&mut rt, false, View::BackupStrip).unwrap();
        assert_eq!(c.extra.len(), 2);
        // The stock display gives the softkey back.
        assert!(render(&mut rt, true, View::Stock).is_none());
        assert!(!rt.cas.on_pfd);
    }

    #[test]
    fn a_message_only_adds_the_lower_list_on_the_selected_gdu() {
        let (mut rt, _) = testing::runtime();
        let mut state = Sample::default();
        rt.cas.cas.update(1.0, &state);
        state.faults.gps[0] = true;
        rt.cas.cas.update(0.1, &state);
        for pilot in [true, false] {
            let c = render(&mut rt, pilot, View::BackupStrip).unwrap();
            assert_eq!(c.extra, [SOFTKEY]);
            assert_eq!(texts(&c), ["MESSAGE"]);
        }
        rt.cas.cas.press_on(false);
        let p = render(&mut rt, true, View::BackupStrip).unwrap();
        let m = render(&mut rt, false, View::BackupStrip).unwrap();
        assert_eq!(p.extra, [SOFTKEY]);
        assert_eq!(texts(&p), ["ALERTS"]);
        assert_eq!(m.extra, [SOFTKEY, ALERTS]);
        assert!(texts(&m).iter().any(|s| s.starts_with("GPS1 SERVICE -")));
        render(&mut rt, false, View::Compact);
        assert!(!rt.cas.cas.any_window());
    }

    #[test]
    fn empty_list_leaves_the_softkey_to_the_simulator() {
        let (mut rt, _sim) = testing::runtime();
        let c = render(&mut rt, true, View::Power).unwrap();
        assert!(c.extra.is_empty() && texts(&c).is_empty());
    }

    #[test]
    fn alerts_window_lists_names_and_sentences_under_a_moving_cursor() {
        let mut rt = busy();
        for _ in 0..2 {
            rt.cas.cas.press();
        }
        assert!(rt.cas.cas.any_window() && rt.cas.cas.unacked() == 0);
        let c = render(&mut rt, true, View::Power).unwrap();
        assert_eq!(c.extra[2], ALERTS);
        let t = texts(&c);
        let has = |t: &[String], s: &str| t.iter().any(|x| x == s);
        assert!(has(&t, "CO LVL HIGH - Carbon"));
        assert!(has(&t, "monoxide level is too"));
        assert!(has(&t, "ALT 1 - Check alternator 1"));
        assert!(!t.iter().any(|x| x.starts_with("PFD FAN FAIL - ")));
        // The last of four entries comes into view with the cursor.
        rt.cas.cas.scroll(3);
        let t = texts(&render(&mut rt, true, View::Power).unwrap());
        assert!(has(&t, "PFD FAN FAIL - PFD cooling"));
        assert!(!has(&t, "CO LVL HIGH - Carbon"));
    }

    #[test]
    fn every_entry_fits_the_alerts_window() {
        let space = f32::from(ALERTS[3] - ALERTS[1]) - 24.0;
        for id in Id::ALL {
            for &level in id.spec().levels {
                let text = format!("{} - {}", id.spec().text, id.spec().sentence(level));
                let lines = wrap(&text, COLUMNS);
                assert_eq!(lines.join(" "), text);
                assert!(lines.iter().all(|l| l.len() <= COLUMNS), "{lines:?}");
                // The name stays whole on the first line for the cursor.
                assert!(lines[0].starts_with(id.spec().text));
                assert!(entry_height(lines.len()) * 2.0 < space, "{lines:?}");
            }
        }
        // Every cursor position shows its own entry.
        let heights = [61.0, 85.0, 61.0, 61.0, 85.0];
        for cursor in 0..heights.len() {
            let first = first_shown(&heights, cursor, space);
            assert!(heights[first..=cursor].iter().sum::<f32>() <= space);
            assert!(first == 0 || heights[first - 1..=cursor].iter().sum::<f32>() > space);
        }
    }

    #[test]
    fn window_height_counts_the_divider() {
        let rt = busy();
        let lines = rt.cas.cas.lines();
        assert_eq!(window_top(lines), BOTTOM - 4.0 - 4.0 * ROW - 3.0);
        assert_eq!(window_top(&[]), BOTTOM);
        let mut many = Cas::default();
        for id in Id::ALL {
            many.toggle_practice(id);
            // The longest message ends inside the display.
            let text = id.spec().text;
            let edge = LEFT + INSET + spacing(text).span(text) + MEDIUM as f32;
            assert!(edge <= RIGHT - INSET, "{text}");
        }
        many.update(0.1, &Sample::default());
        assert!(window_top(many.lines()) > 57.0, "clear of the title bar");
    }

    /// Writes the window states as `cas_<name>-1024x768.bgra` into the
    /// folder in SR20G6_PREVIEW_DIR.
    #[cfg(feature = "preview")]
    #[test]
    #[ignore = "needs XPLANE_PATH and SR20G6_PREVIEW_DIR"]
    fn preview_cas() {
        use super::super::Graphics;
        let root = std::env::var_os("XPLANE_PATH").expect("XPLANE_PATH");
        let face = xplane_g1000::ProFont::load(std::path::Path::new(&root)).expect("ProFont");
        let out = std::path::PathBuf::from(std::env::var_os("SR20G6_PREVIEW_DIR").expect("dir"));
        std::fs::create_dir_all(&out).unwrap();
        let save = |name: &str, rt: &mut Runtime, view: View| {
            let c = render(rt, true, view).unwrap();
            let px = Graphics::render_offline(&face, true, &c).expect("page");
            std::fs::write(out.join(format!("cas_{name}-1024x768.bgra")), px).unwrap();
        };
        let mut rt = busy();
        // Flash phases follow the alerting clock.
        rt.cas.cas.update(
            0.0,
            &Sample {
                park: 2.0,
                fan: [0.0, 1.0],
                co: 3.0,
                alt: [2.0, 0.0],
                ..Sample::default()
            },
        );
        save("normal_lit", &mut rt, View::Power);
        let s = Sample {
            park: 2.0,
            fan: [0.0, 1.0],
            co: 3.0,
            alt: [2.0, 0.0],
            ..Sample::default()
        };
        rt.cas.cas.update(0.6, &s);
        save("normal_dark", &mut rt, View::Power);
        save("backup", &mut rt, View::BackupStrip);
        rt.cas.cas.press();
        rt.cas.cas.press();
        save("window", &mut rt, View::Power);
        rt.cas.cas.scroll(3);
        save("scrolled", &mut rt, View::Power);
        let mut all = busy();
        for id in Id::ALL {
            all.cas.cas.toggle_practice(id);
        }
        all.cas.cas.update(0.1, &Sample::default());
        save("all", &mut all, View::Power);
        // The alerts nearest the full width of the window.
        let mut long = busy();
        long.cas.cas = Cas::default();
        for id in Id::ALL {
            if id.spec().text.len() >= 13 {
                long.cas.cas.toggle_practice(id);
            }
        }
        long.cas.cas.update(0.1, &Sample::default());
        save("length", &mut long, View::Power);
    }
}
