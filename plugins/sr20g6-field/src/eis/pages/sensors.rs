//! Live sensor annunciations on the legacy PFD. Keep the native tapes,
//! failure flags, HSI, AFCS mode line and softkeys visible.
use super::{
    Composition,
    cas::{LEFT, WIDTH, spacing},
    display::{BLACK, Pen},
};
use crate::runtime::Runtime;
use sr20g6_core::eis::{Ink, RED, View, WHITE, YELLOW, sensors::field::*};

// Textures for the two GDUs share the same 1024 by 768 instrument grid.
// Only copy the small opaque label, never the whole area around it.
fn badge(c: &mut Composition, at: [u16; 2], width: u16, label: &str, bg: Ink, fg: Ink) {
    let [x, y] = at;
    let area = [x, y, x + width, y + 20];
    let [l, t, r, b] = area.map(f32::from);
    Pen::new(&mut c.cas, 0.0).live(|p| {
        p.rect(l, t, r, b, bg);
        p.label((l + r) * 0.5, t + 15.0, 11, fg, label);
    });
    c.extra.push(area);
}

/// Garmin 190-02183-03, table 7-6. The legacy strike lacks vertical
/// arrows. Use the same status cell and draw a short shaft and two legs.
fn elevator(c: &mut Composition, [x, y]: [u16; 2], up: bool) {
    let (l, t) = (f32::from(x), f32::from(y));
    let mid = l + 13.;
    let dir = if up { 1. } else { -1. };
    let tip = t + 10. - 6. * dir;
    let wing = tip + 5. * dir;
    let arrow = [
        [mid, tip],
        [mid, tip + 12. * dir],
        [mid, tip],
        [mid - 5., wing],
        [mid, tip],
        [mid + 5., wing],
    ];
    Pen::new(&mut c.cas, 0.).live(|p| {
        p.rect(l, t, l + 67., t + 20., YELLOW);
        p.lines(BLACK, 2.3, &arrow);
        p.label(l + 41., t + 15., 11, BLACK, "ELE");
    });
    c.extra.push([x, y, x + 67, y + 20]);
}

/// The simulator can keep drawing plausible OAT and ISA values after
/// losing the selected ADC. Mask just the numbers and their captions in
/// the PFD temperature boxes, preserving the surrounding rules and keys.
/// In display backup this space belongs to the engine strip.
fn temperature(c: &mut Composition) {
    for (x, label) in [(2_u16, "OAT"), (90, "ISA")] {
        let area = [x, 720, x + 82, 741];
        let [l, t, r, b] = area.map(f32::from);
        Pen::new(&mut c.cas, 0.0).live(|p| {
            p.rect(l, t, r, b, 0xff000030);
            p.flag_ink((l + r) * 0.5, (t + b) * 0.5, 39.0, 9.0, 0xff20155c);
            p.label((l + r) * 0.5, t + 16.0, 11, YELLOW, label);
        });
        c.extra.push(area);
    }
}

// Figures 7-34 to 7-36. The X1000 retains the references underneath.
// Show them as armed only for axes currently giving way to a confirmed
// protection command. Do not synthesize a green AP or move the CDI.
fn protection(c: &mut Composition, rt: &Runtime, pilot: bool) {
    let w = &rt.instruments.protection;
    let state = w.state();
    if !matches!(state, 1 | 2) {
        return;
    }

    let cas = &rt.cas.cas;
    let top = super::cas::window_top(cas.lines()).floor() as u16;
    // Stack just clear of CAS. Even a completely full list must not
    // obscure a warning, the mode annunciator or a selected Alerts page.
    let (x, y) = if top >= 99 {
        (LEFT as u16, top - 41)
    } else if cas.window_on(pilot) {
        (549, 673)
    } else {
        (LEFT as u16, 488)
    };
    let (l, t) = (f32::from(x), f32::from(y));
    Pen::new(&mut c.cas, 0.).live(|p| {
        p.rect(l, t, l + f32::from(WIDTH), t + 40., BLACK);
        p.label(l + f32::from(WIDTH) * 0.5, t + 16., 11, RED, "UNDERSPEED");
        let line = "PROTECT ACTIVE";
        p.spaced(l + 2., t + 34., 11, spacing(line), RED, line);
    });
    c.extra.push([x, y, x + WIDTH, y + 40]);
    // A retained pitch LVL still conceals the native VS reference.
    if rt.instruments.level.pitch_active() {
        return;
    }

    let [lateral_to, vertical_to] = rt.instruments.takeoff_modes();
    let gps = rt.study.source.bound() && rt.study.source.integer(&*rt.sim) == 2;
    let grey = 0xff202020;
    if state == 1 && !rt.instruments.navigation.show_loss() {
        let lateral = match w.lateral {
            0 => "ROL",
            1 | 14 => "HDG",
            2 | 13 if gps => "GPS",
            10 if lateral_to => "TO",
            10 => "GA",
            18 => "TRK",
            _ => "",
        };
        if !lateral.is_empty() {
            Pen::new(&mut c.cas, 0.).live(|p| {
                p.rect(336., 30., 384., 54., grey);
                p.text_at(381., 50., 14, WHITE, lateral, super::display::Align::Right);
            });
            c.extra.push([336, 30, 384, 54]);
        }
    }
    let vertical = match w.vertical {
        3 => "PIT",
        4 => "VS",
        5 => "FLC",
        6 => "ALT",
        8 if gps => "GP",
        8 => "GS",
        9 => "VPTH",
        10 if vertical_to => "TO",
        10 => "GA",
        _ => return,
    };
    let reference = match w.vertical {
        4 if w.setting.abs() <= 9999. => Some((format!("{:+.0}", w.setting), "FPM")),
        5 if (1.0..=999.).contains(&w.setting) => Some((format!("{:.0}", w.setting), "KT")),
        6 if (-9999.0..=99999.).contains(&w.setting) => Some((format!("{:.0}", w.setting), "FT")),
        _ => None,
    };
    let right: u16 = if reference.is_some() {
        638
    } else if w.vertical == 9 {
        558
    } else {
        541
    };
    Pen::new(&mut c.cas, 0.).live(|p| {
        p.rect(493., 30., f32::from(right), 54., grey);
        p.text_at(498., 50., 14, WHITE, vertical, super::display::Align::Left);
        if let Some((value, units)) = reference {
            let end = 634. - super::display::advance(8, units);
            p.text_at(
                end - 2.,
                50.,
                14,
                WHITE,
                &value,
                super::display::Align::Right,
            );
            p.text_at(end, 50., 8, WHITE, units, super::display::Align::Left);
        }
    });
    c.extra.push([493, 30, right, 54]);
}

/// Perspective+ figures 8-73/74. The X1000 rotates the arc and its
/// graduation marks with the displayed AHRS. The fixed white pointer
/// and native 30° graduation remain in the original attitude layer.
fn roll_limits(c: &mut Composition, bank: f32, [left, right]: [u8; 2]) {
    // Native display coordinates. Radius 191. Straddle the arc, with
    // both legs above and below it. Outline the pair across an existing
    // single graduation, so the 30° marker cannot look like three bars.
    let mut pair = [[0.; 2]; 8];
    for (side, angle) in [-f32::from(left), f32::from(right)].into_iter().enumerate() {
        let (sin, cos) = (angle - bank).to_radians().sin_cos();
        for (leg, gap) in [-2.15, 2.15].into_iter().enumerate() {
            for (tip, radius) in [174., 212.].into_iter().enumerate() {
                pair[side * 4 + leg * 2 + tip] = [
                    463. + radius * sin + gap * cos,
                    283. + gap * sin - radius * cos,
                ];
            }
        }
    }
    Pen::new(&mut c.cas, 0.).live(|p| {
        p.lines(0xff3a3027, 4.4, &pair);
        p.lines(WHITE, 1.9, &pair);
    });
    // Keep the native yellow wings in front when the opposite mark
    // crosses them. Fixed clips avoid a new display list for each angle.
    // At rest the bottom section is empty.
    c.extra.push([246, 66, 680, 278]);
    if bank.abs() > 45. {
        c.extra.push([246, 291, 680, 399]);
    }
}

pub(super) fn draw(c: &mut Composition, rt: &Runtime, pilot: bool, view: View) {
    let e = &rt.eis;
    if pilot && view == View::Power && e.bad_oat {
        temperature(c);
    }
    let unit = usize::from(!pilot);
    if let Some((bank, limits)) = crate::instruments::esp::marks(rt, unit) {
        roll_limits(c, bank, limits);
    }
    let sel = e.sensors.selected[unit];
    let faults = e.sensors.comparison;
    // Garmin table 7-6. Equipment status remains visible after AP DISC.
    // Keep it above the airspeed tape, clear of the source selection tags.
    use sr20g6_core::afcs::{fault, preflight::Phase};
    let slot = [169, 61];
    let equipment = rt.instruments.disconnect.faults;
    match rt.instruments.preflight.test.phase {
        _ if rt.instruments.disconnect.status_lost => {}
        Phase::Checking => badge(c, slot, 67, "PFT", WHITE, BLACK),
        Phase::Failed => badge(c, slot, 67, "PFT", RED, WHITE),
        Phase::Align => badge(c, slot, 67, "AFCS", RED, WHITE),
        _ if rt.instruments.disconnect.mistrim != 0 => {
            elevator(c, slot, rt.instruments.disconnect.mistrim > 0);
        }
        _ => {
            if let Some(label) = fault::label(equipment) {
                badge(c, slot, 67, label, RED, WHITE);
            }
        }
    }
    // Figure 7-33. Use the speed reference cell directly above the
    // native tape. The AFCS fault slot ends at y=81. The first source
    // badge starts at x=248. Leave all three boundaries undisturbed.
    if rt.instruments.minimum.cue.visible {
        Pen::new(&mut c.cas, 0.0).live(|p| {
            p.rect(154.0, 82.0, 242.0, 113.0, YELLOW);
            p.label(198.0, 105.0, 14, BLACK, "MINSPD");
        });
        c.extra.push([154, 82, 242, 113]);
    }
    let mut y = 61;
    for (side, label) in [(sel.adc, "USING ADC2"), (sel.ahrs, "USING AHRS2")] {
        if side == 1 {
            badge(c, [248, y], 128, label, 0xffa35700, WHITE);
            y += 21;
        }
    }
    // Table 2-4. A white mark means one or both channels unavailable.
    // A valid comparison outside tolerance is black on amber.
    for (field, label, position) in [
        (IAS, "IAS", [251, 310]),
        (ALT, "ALT", [656, 310]),
        (HDG, "HDG", [504, 407]),
        (PIT, "PIT", [656, 93]),
        (ROL, "ROL", [616, 93]),
    ] {
        if faults.missing & field != 0 {
            badge(c, position, 38, label, WHITE, BLACK);
        } else if faults.disagree & field != 0 {
            badge(c, position, 38, label, YELLOW, BLACK);
        }
    }
    // Perspective+ figure 7-24. Replace the two GA glyphs only on a
    // ground selection. Match the original dark grey and large GDU strike.
    // A new lateral or vertical mode takes its own cell back immediately.
    let [lateral_to, vertical_to] = rt.instruments.takeoff_modes();
    for (x, visible) in [(353u16, lateral_to), (511, vertical_to)] {
        if visible && (x != 353 || !rt.instruments.navigation.show_loss()) {
            let cx = f32::from(x);
            Pen::new(&mut c.cas, 0.0).live(|p| {
                p.rect(cx - 17., 30., cx + 17., 54., 0xff202020);
                p.label(cx, 50., 14, 0xff00ff00, "TO");
            });
            c.extra.push([x - 17, 30, x + 17, 54]);
        }
    }
    // Only one lateral selection can appear to the left of TO. Replace
    // the complete armed cell when switching between HDG and a course.
    if lateral_to && let Some(label) = rt.instruments.departure.label() {
        Pen::new(&mut c.cas, 0.).live(|p| {
            p.rect(268., 30., 322., 54., 0xff202020);
            p.label(295., 50., 13, WHITE, label);
        });
        c.extra.push([268, 30, 322, 54]);
    }
    // The armed FLC cell is to the right of the native white ALTS.
    if vertical_to && rt.instruments.departure.armed() {
        Pen::new(&mut c.cas, 0.).live(|p| {
            p.rect(697., 30., 745., 54., 0xff202020);
            p.label(721., 50., 13, WHITE, "FLC");
        });
        c.extra.push([697, 30, 745, 54]);
    }
    protection(c, rt, pilot);
    // Garmin 190-02183-03, fig. 7-32. Enter with both cells confirmed,
    // then follow each active axis. Keep the other mode and arms native.
    let level = &rt.instruments.level;
    let state = rt.instruments.protection.state();
    for (roll, active, left, right, suspended) in [
        (true, level.roll_active(), 336u16, 384u16, state == 1),
        (false, level.pitch_active(), 493, 638, state == 2),
    ] {
        if !active {
            continue;
        }
        let fg = if suspended { WHITE } else { 0xff00ff00 };
        Pen::new(&mut c.cas, 0.).live(|p| {
            // Include the previous mode flash and restore the lower rule.
            let (l, r) = (f32::from(left), f32::from(right));
            p.rect(l, 28., r, 54., 0xff202020);
            p.rect(l, 54., r, 56., 0xffbcbcbc);
            if roll {
                p.text_at(381., 50., 14, fg, "LVL", super::display::Align::Right);
            } else {
                p.text_at(498., 50., 14, fg, "LVL", super::display::Align::Left);
            }
        });
        c.extra.push([left, 28, right, 56]);
    }
    // Figure 7-3. Flash the name of the lost mode on the lateral
    // annunciator. Let the X1000 show ROL on alternate half-seconds.
    if rt.instruments.navigation.show_loss() {
        Pen::new(&mut c.cas, 0.0).live(|p| {
            p.rect(338.0, 29.0, 384.0, 55.0, YELLOW);
            p.label(361.0, 50.0, 14, BLACK, "GPS");
        });
        c.extra.push([338, 29, 384, 55]);
    }
    // Figure 7-3. The lost mode flashes, not the replacement mode.
    // Cover the host's yellow rectangle on both halves of a flash.
    let a = &rt.instruments.approach;
    for (left, right, time, lost, active) in [
        (336u16, 384u16, a.loc_flash, "LOC", "ROL"),
        (493, 542, a.gs_flash, "GS", "PIT"),
    ] {
        if time > 0. {
            let (bg, fg, label) = if (10. - time).fract() < 0.5 {
                (YELLOW, BLACK, lost)
            } else {
                (0xff202020, 0xff00ff00, active)
            };
            Pen::new(&mut c.cas, 0.).live(|p| {
                let (l, r) = (f32::from(left), f32::from(right));
                p.rect(l, 28., r, 54., bg);
                p.rect(l, 54., r, 56., 0xffbcbcbc);
                p.label((l + r) * 0.5, 50., 14, fg, label);
            });
            c.extra.push([left, 28, right, 56]);
        }
    }
    // Figure 7-30. Cover only the native pilot AP cell. Preserve the
    // director's lateral and vertical modes and the yaw damper field.
    let disc = &rt.instruments.disconnect.monitor;
    if disc.cause != 0 {
        let (bg, fg) = if disc.red_background() {
            (RED, WHITE)
        } else {
            (WHITE, RED)
        };
        Pen::new(&mut c.cas, 0.0).live(|p| {
            p.rect(396.0, 28.0, 429.0, 56.0, bg);
            p.label(412.5, 50.0, 14, fg, "AP");
        });
        c.extra.push([396, 28, 429, 56]);
    }
    // Lose the integrity indication only on a known solution outage.
    // The simulator continues to own the HSI, DR mode and CDI.
    if e.gps_solution == 0.0 {
        badge(c, [233, 640], 86, "GPS LOI", YELLOW, BLACK);
    } else if e.gps_recovery > 0.0 {
        badge(c, [233, 640], 98, "INTEG OK", BLACK, WHITE);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        eis::pages::{render, scene::Shape},
        runtime::testing,
    };

    fn labels(rt: &mut Runtime, pilot: bool, view: View) -> Vec<String> {
        let c = render(rt, pilot, view).unwrap();
        c.cas
            .items
            .iter()
            .filter_map(|item| match &item.shape {
                Shape::Text { text, .. } => Some(text.clone()),
                _ => None,
            })
            .collect()
    }

    #[test]
    fn selected_temperature_loss_flags_only_the_two_pilot_temperature_boxes() {
        let (mut rt, _) = testing::runtime();
        rt.eis.bad_oat = true;
        assert_eq!(labels(&mut rt, true, View::Power), ["OAT", "ISA"]);
        for pilot in [true, false] {
            assert!(labels(&mut rt, pilot, View::BackupStrip).is_empty());
        }
        rt.eis.bad_oat = false;
        assert!(labels(&mut rt, true, View::Power).is_empty());
    }

    #[test]
    fn three_open_feeds_lose_equipment_status_but_not_the_disconnect() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.disconnect.faults = 8;
        rt.instruments.disconnect.monitor.cause = 4;
        rt.instruments.disconnect.status_lost = true;
        assert_eq!(labels(&mut rt, true, View::Power), ["AP"]);
        assert_eq!(labels(&mut rt, false, View::BackupStrip), ["AP"]);
        rt.instruments.disconnect.monitor.cause = 0;
        assert!(labels(&mut rt, true, View::Power).is_empty());
    }

    #[test]
    fn elevator_uses_one_status_slot_and_only_on_flight_displays() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.disconnect.faults = 4;
        for direction in [-1, 1] {
            rt.instruments.disconnect.mistrim = direction;
            assert_eq!(labels(&mut rt, true, View::Power), ["ELE"]);
            assert_eq!(labels(&mut rt, false, View::BackupStrip), ["ELE"]);
            assert!(labels(&mut rt, false, View::Engine).is_empty());
            let panel = render(&mut rt, true, View::Power).unwrap();
            assert!(panel.extra.contains(&[169, 61, 236, 81]));
        }
        rt.instruments.disconnect.mistrim = 0;
        assert_eq!(labels(&mut rt, true, View::Power), ["PTRM"]);
    }

    #[test]
    fn minimum_speed_is_above_the_tape_and_outside_the_other_badges() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.minimum.cue.visible = true;
        rt.instruments.disconnect.faults = 4;
        rt.eis.sensors.selected[0].press(4);
        assert_eq!(
            labels(&mut rt, true, View::Power),
            ["PTRM", "MINSPD", "USING ADC2"]
        );
        assert_eq!(
            labels(&mut rt, false, View::BackupStrip),
            ["PTRM", "MINSPD"]
        );
        let panel = render(&mut rt, true, View::Power).unwrap();
        for rect in [[154, 82, 242, 113], [169, 61, 236, 81], [248, 61, 376, 81]] {
            assert!(panel.extra.contains(&rect));
        }
        assert!(labels(&mut rt, false, View::Engine).is_empty());
    }

    #[test]
    fn disconnect_occupies_one_cell_only_on_flight_displays() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.disconnect.monitor.cause = 2;
        for age in [0.1, 0.8, 21.2] {
            rt.instruments.disconnect.monitor.age = age;
            assert_eq!(labels(&mut rt, true, View::Power), ["AP"]);
            assert_eq!(labels(&mut rt, true, View::BackupStrip), ["AP"]);
            assert_eq!(labels(&mut rt, false, View::BackupStrip), ["AP"]);
            assert!(labels(&mut rt, false, View::Compact).is_empty());
            assert!(labels(&mut rt, false, View::Engine).is_empty());
            let frame = render(&mut rt, true, View::Power).unwrap();
            assert!(frame.extra.contains(&[396, 28, 429, 56]));
        }
        rt.instruments.disconnect.monitor.cause = 0;
        assert!(labels(&mut rt, true, View::Power).is_empty());
    }

    #[test]
    fn one_equipment_fault_above_the_tape_clears_independently_of_the_ap_cell() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.disconnect.faults = 15;
        rt.instruments.disconnect.monitor.cause = 4;
        rt.eis.sensors.selected[0].press(4);
        assert_eq!(
            labels(&mut rt, true, View::Power),
            ["AFCS", "USING ADC2", "AP"]
        );
        assert_eq!(labels(&mut rt, false, View::BackupStrip), ["AFCS", "AP"]);
        assert!(labels(&mut rt, false, View::Engine).is_empty());
        let frame = render(&mut rt, true, View::Power).unwrap();
        assert!(frame.extra.contains(&[169, 61, 236, 81]));
        rt.instruments.disconnect.monitor.cause = 0;
        rt.instruments.disconnect.faults = 7;
        assert_eq!(
            labels(&mut rt, true, View::BackupStrip),
            ["PTRM", "USING ADC2"]
        );
        rt.instruments.disconnect.faults = 0;
        assert_eq!(labels(&mut rt, true, View::Power), ["USING ADC2"]);
    }

    #[test]
    fn localizer_and_glideslope_alerts_are_independent_on_each_flight_display() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.approach.gs_flash = 9.8;
        assert_eq!(labels(&mut rt, true, View::Power), ["GS"]);
        rt.instruments.approach.loc_flash = 9.8;
        for pilot in [true, false] {
            assert_eq!(labels(&mut rt, pilot, View::BackupStrip), ["LOC", "GS"]);
        }
        assert!(labels(&mut rt, false, View::Compact).is_empty());
        rt.instruments.approach.loc_flash = 5.2;
        rt.instruments.approach.gs_flash = 5.2;
        assert_eq!(labels(&mut rt, true, View::Power), ["ROL", "PIT"]);
        rt.instruments.approach.gs_flash = 0.;
        assert_eq!(labels(&mut rt, true, View::Power), ["ROL"]);
        rt.instruments.approach.loc_flash = 0.;
        assert!(labels(&mut rt, true, View::Power).is_empty());
    }

    #[test]
    fn lateral_loss_alternates_with_native_roll_and_never_covers_the_map() {
        let (mut rt, _) = testing::runtime();
        rt.instruments.navigation.flash = 9.8;
        assert_eq!(labels(&mut rt, true, View::Power), ["GPS"]);
        assert_eq!(labels(&mut rt, false, View::BackupStrip), ["GPS"]);
        assert!(labels(&mut rt, false, View::Compact).is_empty());
        rt.instruments.navigation.flash = 9.3;
        assert!(labels(&mut rt, true, View::Power).is_empty());
    }

    #[test]
    fn source_tags_follow_each_sensor_row_and_leave_the_map_alone() {
        let (mut rt, _) = testing::runtime();
        assert!(labels(&mut rt, true, View::Power).is_empty());
        rt.eis.sensors.selected[0].press(7);
        rt.eis.sensors.selected[1].press(4);
        rt.eis.sensors.comparison.missing = HDG | PIT | ROL;
        rt.eis.sensors.comparison.disagree = ALT | IAS;
        rt.eis.gps_solution = 0.0;
        let expected = ["USING AHRS2", "IAS", "ALT", "HDG", "PIT", "ROL", "GPS LOI"];
        assert_eq!(labels(&mut rt, true, View::Power), expected);
        assert_eq!(labels(&mut rt, true, View::BackupStrip), expected);
        let mut other = expected;
        other[0] = "USING ADC2";
        assert_eq!(labels(&mut rt, false, View::BackupStrip), other);
        assert!(labels(&mut rt, false, View::Compact).is_empty());
        assert!(labels(&mut rt, false, View::Engine).is_empty());
        rt.eis.gps_solution = 2.0;
        rt.eis.gps_recovery = 4.3;
        assert_eq!(
            labels(&mut rt, true, View::Power).last().unwrap(),
            "INTEG OK"
        );
    }
}
