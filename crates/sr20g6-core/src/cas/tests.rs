use super::*;

type Edit = fn(&mut Sample);

/// One row per message: a sample just inside the trigger, the level it
/// gives, and a sample just outside.
struct Case {
    id: Id,
    on: Edit,
    level: Level,
    off: Edit,
}

fn cases() -> Vec<Case> {
    vec![
        Case {
            id: Id::OilPress,
            on: |s| s.oil = 3.0,
            level: W,
            off: |s| s.oil = 0.0,
        },
        Case {
            id: Id::OilPress,
            on: |s| s.oil = 2.0,
            level: C,
            off: |s| s.oil = f64::NAN,
        },
        Case {
            id: Id::OilTemp,
            on: |s| s.oil_f = 235.1,
            level: W,
            off: |s| s.oil_f = 235.0,
        },
        Case {
            id: Id::Cht,
            on: |s| s.cht_f = 465.1,
            level: W,
            off: |s| s.cht_f = f64::NAN,
        },
        Case {
            id: Id::Cht,
            on: |s| s.cht_f = 435.0,
            level: C,
            off: |s| s.cht_f = 434.9,
        },
        Case {
            id: Id::Rpm,
            on: |s| s.rpm = 3.0,
            level: W,
            off: |s| s.rpm = 0.0,
        },
        Case {
            id: Id::FuelLowLeft,
            on: |s| s.fuel_side[0] = 3.0,
            level: W,
            off: |s| s.fuel_side[0] = 0.0,
        },
        Case {
            id: Id::FuelLowLeft,
            on: |s| s.fuel_side[0] = 2.0,
            level: C,
            off: |s| s.fuel_side[0] = f64::NAN,
        },
        Case {
            id: Id::FuelLowRight,
            on: |s| s.fuel_side[1] = 1.0,
            level: A,
            off: |s| s.fuel_side[1] = 0.0,
        },
        Case {
            id: Id::FuelLowTotal,
            on: |s| s.fuel_total = 2.0,
            level: C,
            off: |s| s.fuel_total = 0.0,
        },
        Case {
            id: Id::FuelImbalance,
            on: |s| s.imbalance = 1.0,
            level: A,
            off: |s| s.imbalance = 0.0,
        },
        Case {
            id: Id::FuelImbalance,
            on: |s| s.imbalance = 3.0,
            level: W,
            off: |s| s.imbalance = 0.0,
        },
        Case {
            id: Id::MBus1,
            on: |s| s.bus[0] = 2.0,
            level: C,
            off: |s| s.bus[0] = 0.0,
        },
        Case {
            id: Id::MBus2,
            on: |s| s.bus[1] = 3.0,
            level: W,
            off: |s| s.bus[1] = 0.0,
        },
        // ESS BUS has no caution: a yellow severity still shows the warning.
        Case {
            id: Id::EssBus,
            on: |s| s.bus[2] = 2.0,
            level: W,
            off: |s| s.bus[2] = 0.0,
        },
        Case {
            id: Id::CoLvlHigh,
            on: |s| s.co = 3.0,
            level: W,
            off: |s| s.co = 0.0,
        },
        Case {
            id: Id::Stall,
            on: |s| {
                s.in_air = true;
                s.stall = 1.0
            },
            level: W,
            off: |s| s.in_air = false,
        },
        Case {
            id: Id::BrakeTemp,
            on: |s| s.brake = 2.0,
            level: C,
            off: |s| s.brake = 0.0,
        },
        Case {
            id: Id::StartEngaged,
            on: |s| s.starter = 3.0,
            level: W,
            off: |s| s.starter = 0.0,
        },
        Case {
            id: Id::Batt1,
            on: |s| s.batt = 2.0,
            level: C,
            off: |s| s.batt = 0.0,
        },
        Case {
            id: Id::Alt1,
            on: |s| s.alt[0] = 2.0,
            level: C,
            off: |s| s.alt[0] = 0.0,
        },
        Case {
            id: Id::Alt2,
            on: |s| s.alt[1] = 2.0,
            level: C,
            off: |s| s.alt[1] = f64::NAN,
        },
        Case {
            id: Id::AvionicsOff,
            on: |s| s.avionics = 0.0,
            level: C,
            off: |s| s.avionics = f64::NAN,
        },
        Case {
            id: Id::PitotHeatFail,
            on: |s| s.heat_fail = 2.0,
            level: C,
            off: |s| s.heat_fail = 0.0,
        },
        Case {
            id: Id::PitotHeatReqd,
            on: |s| s.heat_reqd = 2.0,
            level: C,
            off: |s| s.heat_reqd = 0.0,
        },
        Case {
            id: Id::FlapsOverspeed,
            on: |s| s.overspeed = 2.0,
            level: C,
            off: |s| s.overspeed = 0.0,
        },
        Case {
            id: Id::TakeoffFlaps,
            on: |s| {
                s.engine_rpm = 2500.0;
                s.flap_pct = 0.0
            },
            level: C,
            off: |s| s.flap_pct = 50.0,
        },
        Case {
            id: Id::TakeoffFlaps,
            on: |s| {
                s.engine_rpm = 2500.0;
                s.flap_pct = 55.1
            },
            level: C,
            off: |s| s.engine_rpm = 2499.0,
        },
        Case {
            id: Id::StallWarnFail,
            on: |s| s.stall_available = 0.0,
            level: C,
            off: |s| s.stall_available = 1.0,
        },
        Case {
            id: Id::ParkBrake,
            on: |s| s.park = 2.0,
            level: C,
            off: |s| s.park = f64::NAN,
        },
        Case {
            id: Id::PfdFanFail,
            on: |s| s.fan[0] = 0.0,
            level: A,
            off: |s| s.display[0] = false,
        },
        Case {
            id: Id::ApMiscompare,
            on: |s| s.ap_miscompare = true,
            level: C,
            off: |s| s.ap_miscompare = false,
        },
        Case {
            id: Id::AltitudeSel,
            on: |s| s.deviation = Some(Deviation::Climb),
            level: A,
            off: |s| s.deviation = None,
        },
        Case {
            id: Id::NoAdcModes,
            on: |s| s.no_adc_modes = true,
            level: C,
            off: |s| s.no_adc_modes = false,
        },
        Case {
            id: Id::ApPfdAdc,
            on: |s| s.ap_pfd[0] = true,
            level: C,
            off: |s| s.ap_pfd[0] = false,
        },
        Case {
            id: Id::ApPfdAhrs,
            on: |s| s.ap_pfd[1] = true,
            level: C,
            off: |s| s.ap_pfd[1] = false,
        },
        Case {
            id: Id::RolMode,
            on: |s| s.lateral_reminder = Some(Mode::Roll),
            level: A,
            off: |s| s.lateral_reminder = None,
        },
        Case {
            id: Id::HdgMode,
            on: |s| s.lateral_reminder = Some(Mode::Heading),
            level: A,
            off: |s| s.lateral_reminder = None,
        },
        Case {
            id: Id::CourseSel,
            on: |s| s.course_missed = true,
            level: A,
            off: |s| s.course_missed = false,
        },
        Case {
            id: Id::MfdFanFail,
            on: |s| s.fan[1] = 0.0,
            level: A,
            off: |s| s.fan[1] = 1.0,
        },
    ]
}

fn one(cas: &mut Cas, s: &Sample) -> Vec<(Id, Level)> {
    cas.update(0.1, s);
    cas.lines().iter().map(|e| (e.id, e.level)).collect()
}

/// Alerting on displays that have had power for a while, nothing listed.
fn awake() -> Cas {
    let mut cas = Cas::default();
    cas.update(POWER_UP_S, &Sample::default());
    cas
}

#[test]
fn table_is_in_id_order_and_consistent() {
    assert_eq!(TABLE.len(), Id::ALL.len());
    for (i, spec) in TABLE.iter().enumerate() {
        assert_eq!(spec.id.index(), i, "{}", spec.text);
        assert_eq!(Id::ALL[i], spec.id);
        assert!(!spec.levels.is_empty());
        assert!(spec.levels.windows(2).all(|w| w[0] > w[1]), "{}", spec.text);
        if !spec.levels.contains(&W) {
            assert_eq!(spec.warning_tone, Aural::None, "{}", spec.text);
        }
        assert!(spec.text.len() <= 16 && spec.text == spec.text.to_uppercase());
        assert!(!spec.help.is_empty() && !spec.source.is_empty());
        assert!(spec.help.ends_with('.') && spec.help.is_ascii());
    }
    // Texts are unique.
    for a in &TABLE {
        assert_eq!(TABLE.iter().filter(|b| b.text == a.text).count(), 1);
    }
}

#[test]
fn every_message_turns_on_and_off_at_its_threshold() {
    let mut covered = std::collections::HashSet::new();
    for case in cases() {
        let mut cas = awake();
        let mut s = Sample::default();
        assert!(one(&mut cas, &s).is_empty(), "quiet sample shows nothing");
        (case.on)(&mut s);
        assert_eq!(
            one(&mut cas, &s),
            vec![(case.id, case.level)],
            "{:?} on",
            case.id
        );
        (case.off)(&mut s);
        assert!(one(&mut cas, &s).is_empty(), "{:?} off", case.id);
        covered.insert(case.id);
    }
    // FLAPS CLIMB has a timer, SPIN and the OIL TEMP caution are practice
    // faults; every other message is covered above.
    for id in Id::ALL {
        if !matches!(id, Id::FlapsClimb | Id::Spin) {
            assert!(covered.contains(&id), "{id:?} not covered");
        }
    }
}

#[test]
fn both_vertical_directions_share_one_silent_advisory() {
    let mut cas = awake();
    let mut s = Sample {
        deviation: Some(Deviation::Climb),
        ..Sample::default()
    };
    assert!(!cas.update(0.1, &s));
    assert_eq!(
        cas.lines()[0].sentence(),
        "Climbing away from selected altitude."
    );
    s.deviation = Some(Deviation::Descent);
    assert!(!cas.update(0.1, &s));
    assert_eq!(cas.lines().len(), 1);
    assert_eq!(
        cas.lines()[0].sentence(),
        "Descending away from selected altitude."
    );
    s.ap_miscompare = true;
    assert!(cas.update(0.1, &s));
    assert_eq!(cas.lines()[0].id, Id::ApMiscompare);
    s.ap_miscompare = false;
    s.deviation = None;
    assert!(one(&mut cas, &s).is_empty());
}

#[test]
fn flaps_climb_after_a_minute_of_climb() {
    let mut cas = awake();
    let mut s = Sample {
        in_air: true,
        engine_rpm: 2600.0,
        flap_pct: 50.0,
        fpm: 700.0,
        ..Sample::default()
    };
    for _ in 0..59 {
        cas.update(1.0, &s);
    }
    assert!(cas.lines().is_empty());
    cas.update(1.0, &s);
    assert_eq!(cas.lines()[0].id, Id::FlapsClimb);
    assert_eq!(cas.lines()[0].level, A);
    s.flap_pct = 0.0;
    cas.update(1.0, &s);
    assert!(cas.lines().is_empty());
    // Level flight resets the timer.
    s.flap_pct = 50.0;
    for _ in 0..30 {
        cas.update(1.0, &s);
    }
    s.fpm = 0.0;
    cas.update(1.0, &s);
    s.fpm = 700.0;
    for _ in 0..30 {
        cas.update(1.0, &s);
    }
    assert!(cas.lines().is_empty());
}

#[test]
fn practice_faults_show_like_real_conditions() {
    let mut cas = awake();
    let s = Sample::default();
    cas.toggle_practice(Id::Spin);
    cas.toggle_practice(Id::PfdFanFail);
    cas.practice[Id::OilTemp.index()] = 2;
    let shown = one(&mut cas, &s);
    assert_eq!(
        shown,
        vec![(Id::Spin, W), (Id::OilTemp, C), (Id::PfdFanFail, A)]
    );
    cas.toggle_practice(Id::Spin);
    assert_eq!(one(&mut cas, &s).len(), 2);
}

#[test]
fn order_groups_by_level_newest_first_then_acknowledged() {
    let mut cas = awake();
    let mut s = Sample {
        park: 2.0,
        ..Sample::default()
    };
    cas.update(0.1, &s);
    s.fan[0] = 0.0;
    cas.update(0.1, &s);
    s.alt[0] = 2.0;
    cas.update(0.1, &s);
    s.co = 3.0;
    cas.update(0.1, &s);
    let ids: Vec<_> = cas.lines().iter().map(|e| e.id).collect();
    assert_eq!(
        ids,
        [Id::CoLvlHigh, Id::Alt1, Id::ParkBrake, Id::PfdFanFail]
    );
    assert_eq!(cas.unacked(), 4);
    assert_eq!(cas.softkey().0, "WARNING");
    assert_eq!(cas.press(), Press::Acknowledged(W));
    assert!(cas.any_window());
    assert_eq!(cas.softkey().0, "CAUTION");
    assert_eq!(cas.press(), Press::Acknowledged(C));
    assert!(
        cas.any_window(),
        "more to acknowledge keeps the window open"
    );
    // A new caution goes above the acknowledged ones.
    s.batt = 2.0;
    cas.update(0.1, &s);
    let ids: Vec<_> = cas.lines().iter().map(|e| (e.id, e.acked)).collect();
    assert_eq!(
        ids,
        [
            (Id::Batt1, false),
            (Id::PfdFanFail, false),
            (Id::CoLvlHigh, true),
            (Id::Alt1, true),
            (Id::ParkBrake, true),
        ]
    );
    assert_eq!(cas.unacked(), 2);
    assert_eq!(cas.press(), Press::Acknowledged(C));
    assert_eq!(cas.softkey().0, "ADVISORY");
    assert_eq!(cas.press(), Press::Acknowledged(A));
    // Lit while messages are listed, window open or not.
    assert_eq!(cas.softkey(), ("ALERTS", None, true));
    assert_eq!(cas.press(), Press::Window(false));
    assert_eq!(cas.softkey(), ("ALERTS", None, true));
    assert_eq!(cas.press(), Press::Window(true));
    assert_eq!(cas.press(), Press::Window(false));
    assert_eq!((cas.count(W), cas.count(C), cas.count(A)), (1, 3, 1));
}

#[test]
fn cleared_messages_leave_and_higher_levels_come_back_new() {
    let mut cas = awake();
    let mut s = Sample {
        fuel_total: 2.0,
        ..Sample::default()
    };
    cas.update(0.1, &s);
    cas.press();
    assert_eq!(cas.unacked(), 0);
    s.fuel_total = 3.0;
    cas.update(0.1, &s);
    assert_eq!(cas.lines()[0].level, W);
    assert!(!cas.lines()[0].acked);
    s.fuel_total = 0.0;
    cas.update(0.1, &s);
    assert!(cas.lines().is_empty());
    // Power off clears the list and the window.
    s.co = 3.0;
    cas.update(0.1, &s);
    cas.press();
    assert!(cas.any_window());
    s.powered = false;
    assert!(!cas.update(0.1, &s));
    assert!(cas.lines().is_empty() && !cas.any_window());
}

#[test]
fn flashing_until_acknowledged() {
    let mut cas = awake();
    let s = Sample {
        park: 2.0,
        ..Sample::default()
    };
    let mut phases = Vec::new();
    for _ in 0..10 {
        cas.update(0.25, &s);
        phases.push(cas.softkey().2);
    }
    assert!(phases.contains(&true) && phases.contains(&false));
    cas.press();
    for _ in 0..10 {
        cas.update(0.25, &s);
        assert_eq!(cas.softkey(), ("ALERTS", None, true));
    }
    cas.update(0.25, &Sample::default());
    assert_eq!(cas.softkey(), ("ALERTS", None, false));
}

#[test]
fn annunciator_test_only_uses_free_sound_slots() {
    let mut cas = awake();
    let quiet = Sample::default();
    let warning = Sample {
        co: 3.0,
        ..Sample::default()
    };
    assert!(cas.reserve_test_chime());
    for _ in 0..9 {
        assert!(!cas.update(0.1, &quiet));
        assert!(!cas.reserve_test_chime());
    }
    assert_eq!(cas.chimes, 0);
    assert!(cas.lines().is_empty());
    assert!(!cas.update(0.1, &quiet));
    assert!(cas.reserve_test_chime());
    // A warning requested during a test sounds at the next opening.
    assert!(!cas.update(0.25, &warning));
    assert!(!cas.reserve_test_chime());
    assert!(cas.update(0.75, &warning));
    assert_eq!(cas.chimes, 1);
    assert!(!cas.update(1.5, &warning));
    assert!(!cas.reserve_test_chime());
    assert!(cas.update(1.0, &warning));
    cas.press();
    assert!(!cas.update(1., &warning));
    assert!(cas.reserve_test_chime());
    assert_eq!(cas.chimes, 2);
    assert_eq!(cas.unacked(), 0);
}

#[test]
fn warning_chimes_repeat_until_acknowledged() {
    let mut cas = awake();
    let s = Sample {
        co: 3.0,
        ..Sample::default()
    };
    let mut times = Vec::new();
    for i in 0..100 {
        if cas.update(0.1, &s) {
            times.push(i);
        }
    }
    // First chime at once, then every REPEAT_S.
    assert_eq!(times[0], 0);
    assert!(times.len() >= 4);
    for w in times.windows(2) {
        assert_eq!(w[1] - w[0], 25);
    }
    let before = cas.chimes;
    cas.press();
    for _ in 0..100 {
        assert!(!cas.update(0.1, &s));
    }
    assert_eq!(cas.chimes, before);
}

#[test]
fn caution_chimes_once_and_silent_ones_stay_silent() {
    let mut cas = awake();
    let mut s = Sample {
        alt: [2.0, 0.0],
        ..Sample::default()
    };
    // ALT 1 is silent on the ground.
    let n = (0..50).filter(|_| cas.update(0.1, &s)).count();
    assert_eq!(n, 0);
    s.in_air = true;
    s.alt = [0.0, 0.0];
    cas.update(0.1, &s);
    s.alt = [2.0, 0.0];
    let n = (0..50).filter(|_| cas.update(0.1, &s)).count();
    assert_eq!(n, 1);
    // PARK BRAKE, FUEL IMBALANCE caution and advisories never chime.
    s.park = 2.0;
    s.imbalance = 2.0;
    s.fan = [0.0, 0.0];
    let n = (0..50).filter(|_| cas.update(0.1, &s)).count();
    assert_eq!(n, 0);
    // The stall horn is the simulator's.
    s.stall = 1.0;
    let n = (0..50).filter(|_| cas.update(0.1, &s)).count();
    assert_eq!(n, 0);
    assert_eq!(cas.chimes, 1);
}

#[test]
fn a_dead_detector_cannot_report_a_stall_and_a_failure_together() {
    let mut c = awake();
    let mut s = Sample {
        stall: 1.0,
        in_air: true,
        ..Sample::default()
    };
    for (signal, expected) in [
        (0.0, Some(Id::StallWarnFail)),
        (1.0, Some(Id::Stall)),
        (f64::NAN, None),
        (0.0, Some(Id::StallWarnFail)),
    ] {
        s.stall_available = signal;
        c.update(0.1, &s);
        let actual = c.lines().iter().map(|e| e.id).collect::<Vec<_>>();
        assert_eq!(actual, expected.into_iter().collect::<Vec<_>>());
    }
}

#[test]
fn oil_press_warning_is_silent_on_the_ground_and_repeats_in_the_air() {
    let mut cas = awake();
    let mut s = Sample {
        oil: 3.0,
        ..Sample::default()
    };
    assert_eq!((0..50).filter(|_| cas.update(0.1, &s)).count(), 0);
    assert_eq!(cas.lines()[0].id, Id::OilPress);
    s.in_air = true;
    assert!((0..50).filter(|_| cas.update(0.1, &s)).count() >= 2);
}

#[test]
fn simultaneous_messages_share_one_chime_and_tones_never_overlap() {
    let mut cas = awake();
    let s = Sample {
        fuel_total: 2.0,
        heat_fail: 2.0,
        overspeed: 2.0,
        ..Sample::default()
    };
    assert!(cas.update(0.1, &s));
    assert_eq!((0..50).filter(|_| cas.update(0.1, &s)).count(), 0);
    let mut s2 = s;
    s2.brake = 2.0;
    // A caution arriving during the chime waits for it to end.
    let mut cas = awake();
    assert!(cas.update(0.1, &s));
    assert!(!cas.update(0.1, &s2));
    let n: Vec<_> = (0..20).map(|_| cas.update(0.1, &s2)).collect();
    assert_eq!(n.iter().filter(|&&b| b).count(), 1);
    assert_eq!(n.iter().position(|&b| b), Some(8));
}

#[test]
fn clear_keeps_the_chime_count() {
    let mut cas = awake();
    cas.update(
        0.1,
        &Sample {
            co: 3.0,
            ..Sample::default()
        },
    );
    cas.toggle_practice(Id::Spin);
    cas.clear();
    assert_eq!(cas.chimes, 1);
    assert_eq!(cas.practice, [0; COUNT]);
    assert!(cas.lines().is_empty());
}

#[test]
fn a_lower_level_moves_to_the_top_of_its_group_without_a_new_acknowledgement() {
    let mut cas = awake();
    let mut s = Sample {
        fuel_total: 3.0,
        ..Sample::default()
    };
    cas.update(0.1, &s);
    s.park = 2.0;
    cas.update(0.1, &s);
    while cas.unacked() > 0 {
        cas.press();
    }
    let chimes = cas.chimes;
    s.fuel_total = 2.0;
    for _ in 0..30 {
        assert!(!cas.update(0.1, &s));
    }
    let shown: Vec<_> = cas
        .lines()
        .iter()
        .map(|e| (e.id, e.level, e.acked))
        .collect();
    assert_eq!(
        shown,
        [(Id::FuelLowTotal, C, true), (Id::ParkBrake, C, true)]
    );
    assert_eq!(cas.chimes, chimes);
    // A new message that eases before the pilot sees it stays new.
    s.imbalance = 3.0;
    cas.update(0.1, &s);
    s.imbalance = 1.0;
    cas.update(0.1, &s);
    assert_eq!(
        (cas.lines()[0].id, cas.lines()[0].level),
        (Id::FuelImbalance, A)
    );
    assert!(!cas.lines()[0].acked);
}

#[test]
fn messages_present_at_power_up_count_as_seen() {
    let s = Sample {
        in_air: true,
        co: 3.0,
        park: 2.0,
        ..Sample::default()
    };
    let mut cas = Cas::default();
    for _ in 0..50 {
        assert!(!cas.update(0.1, &s));
    }
    assert_eq!((cas.lines().len(), cas.unacked(), cas.chimes), (2, 0, 0));
    assert_eq!(cas.softkey(), ("ALERTS", None, true));
    // Later ones are new, and so is everything after the power comes back.
    let mut later = s;
    later.stall_available = 0.0;
    cas.update(0.1, &later);
    assert_eq!(cas.unacked(), 1);
    later.powered = false;
    cas.update(0.1, &later);
    assert!(cas.lines().is_empty());
    later.powered = true;
    cas.update(0.1, &later);
    assert_eq!((cas.lines().len(), cas.unacked()), (3, 0));
}

#[test]
fn the_window_needs_a_message_and_its_cursor_follows_one() {
    let mut cas = awake();
    assert_eq!(cas.press(), Press::Window(false));
    let mut s = Sample {
        park: 2.0,
        alt: [2.0, 2.0],
        ..Sample::default()
    };
    cas.update(0.1, &s);
    assert_eq!(cas.press(), Press::Acknowledged(C));
    assert!(cas.any_window());
    assert_eq!(cas.cursor(), 0);
    cas.scroll(-1);
    assert_eq!(cas.cursor(), 0);
    cas.scroll(1);
    let id = cas.lines()[1].id;
    // A new message above it does not move the cursor to another message.
    s.co = 3.0;
    cas.update(0.1, &s);
    assert_eq!(cas.lines()[cas.cursor()].id, id);
    cas.scroll(10);
    assert_eq!(cas.cursor(), 3);
    // Clearing the message under it returns the cursor to the top.
    let gone = cas.lines()[3].id;
    match gone {
        Id::ParkBrake => s.park = 0.0,
        Id::Alt1 => s.alt[0] = 0.0,
        _ => s.alt[1] = 0.0,
    }
    cas.update(0.1, &s);
    assert_eq!((cas.lines().len(), cas.cursor()), (3, 0));
    assert!(cas.any_window());
    cas.update(0.1, &Sample::default());
    assert!(!cas.any_window(), "an empty list closes the window");
}

#[test]
fn one_press_acknowledges_and_opens_and_the_next_closes() {
    let mut cas = awake();
    let mut s = Sample {
        co: 3.0,
        ..Sample::default()
    };
    cas.update(0.1, &s);
    assert_eq!(cas.press(), Press::Acknowledged(W));
    assert_eq!((cas.unacked(), cas.any_window()), (0, true));
    assert_eq!(cas.press(), Press::Window(false));
    // Below the warning already seen, the cursor opens on the new message.
    s.park = 2.0;
    cas.update(0.1, &s);
    assert_eq!(cas.press(), Press::Acknowledged(C));
    assert_eq!((cas.any_window(), cas.cursor()), (true, 1));
    assert_eq!(cas.lines()[1].id, Id::ParkBrake);
    // New while the window is open: acknowledged, window and cursor stay.
    s.fan[0] = 0.0;
    cas.update(0.1, &s);
    assert_eq!(cas.press(), Press::Acknowledged(A));
    assert_eq!((cas.any_window(), cas.cursor()), (true, 1));
    assert_eq!(cas.press(), Press::Window(false));
}

#[test]
fn fuel_quantity_warnings_have_their_own_sentences() {
    for id in Id::ALL {
        let spec = id.spec();
        let differs = spec.sentence(W) != spec.sentence(C);
        let fuel = matches!(id, Id::FuelLowLeft | Id::FuelLowRight | Id::FuelLowTotal);
        assert_eq!(differs, fuel, "{id:?}");
        assert_eq!(spec.sentence(C), spec.sentence(A));
    }
}

#[test]
fn system_messages_are_silent_shared_and_clear_on_review() {
    let mut cas = Cas::default();
    let mut s = Sample::default();
    assert!(!cas.update(1.0, &s));
    s.faults.gps[0] = true;
    assert!(!cas.update(0.1, &s));
    assert!(cas.lines().is_empty());
    assert_eq!(cas.softkey().0, "MESSAGE");
    assert_eq!(cas.pending_count(), 1);
    assert_eq!(cas.messages()[0].id, Message::Gps1);
    assert!(!cas.update(0.5, &s));
    assert_eq!(cas.softkey(), ("MESSAGE", None, false));
    assert_eq!(cas.press_on(false), Press::Messages);
    assert!(!cas.window_on(true) && cas.window_on(false));
    assert_eq!(cas.softkey(), ("ALERTS", None, true));
    assert_eq!(cas.press(), Press::Window(true));
    s.faults.gps[1] = true;
    assert!(!cas.update(0.1, &s));
    assert_eq!(cas.messages().len(), 3);
    assert_eq!(cas.pending_count(), 2);
    assert_eq!(cas.cursor_on(false), 2);
    assert_eq!(cas.press(), Press::Messages);
    assert_eq!(cas.cursor_on(true), 0);
    assert_eq!(cas.messages()[0].id, Message::NavLost);
    cas.scroll_on(true, 1);
    assert_eq!((cas.cursor_on(true), cas.cursor_on(false)), (1, 2));
    s.faults.gps = [false; 2];
    assert!(!cas.update(0.1, &s));
    assert!(cas.messages().iter().all(|m| !m.active));
    assert_eq!(cas.press_on(false), Press::Window(false));
    assert_eq!(cas.messages().len(), 3);
    cas.dismiss(true);
    assert!(!cas.has_alerts());
    assert_eq!(cas.chimes, 0);
}

#[test]
fn higher_levels_take_priority_without_swallowing_new_messages() {
    let mut cas = Cas::default();
    let mut s = Sample::default();
    cas.update(1.0, &s);
    s.park = 2.0;
    s.faults.xpdr = true;
    cas.update(0.1, &s);
    assert_eq!(cas.unacked(), 1);
    assert_eq!(cas.pending_count(), 2);
    assert_eq!(cas.softkey().0, "CAUTION");
    assert_eq!(cas.press(), Press::Acknowledged(Level::Caution));
    assert_eq!(cas.softkey().0, "MESSAGE");
    assert_eq!(cas.press_on(false), Press::Messages);
    assert_eq!((cas.cursor_on(true), cas.cursor_on(false)), (0, 1));
    assert_eq!(cas.pending_count(), 0);
    s.powered = false;
    cas.update(0.1, &s);
    assert!(!cas.has_alerts() && !cas.any_window());
    s.powered = true;
    cas.update(0.1, &s);
    assert_eq!(cas.pending_count(), 0);
    assert!(cas.has_alerts());
}

#[test]
fn loss_of_both_receiver_paths_is_distinct_from_a_receiver_fault() {
    let mut cas = Cas::default();
    let mut s = Sample::default();
    cas.update(1.0, &s);
    for mask in 0_u8..32 {
        s.faults.position_lost = mask & 16 != 0;
        s.faults.gia = [mask & 1 != 0, mask & 2 != 0];
        s.faults.gps = [mask & 4 != 0, mask & 8 != 0];
        assert!(!cas.update(0.1, &s));
        let active = |id| cas.messages().iter().any(|m| m.id == id && m.active);
        assert_eq!(
            active(Message::NavLost),
            mask & 16 != 0 || (mask & 5 != 0 && mask & 10 != 0)
        );
        assert_eq!(active(Message::Path), mask & 3 != 0);
        assert_eq!(active(Message::Gps1), mask & 5 == 4);
        assert_eq!(active(Message::Gps2), mask & 10 == 8);
        assert!(!cas.any_window() && cas.lines().is_empty());
        if cas.message_pending() {
            cas.press();
            cas.dismiss(true);
        }
    }
}

#[test]
fn intermittent_messages_do_not_disappear_or_duplicate() {
    let mut cas = Cas::default();
    let mut s = Sample::default();
    cas.update(1.0, &s);
    s.faults.com[0] = true;
    cas.update(0.1, &s);
    s.faults.com[0] = false;
    cas.update(0.1, &s);
    assert!(cas.message_pending() && !cas.messages()[0].active);
    cas.press();
    s.faults.com[0] = true;
    cas.update(0.1, &s);
    assert!(cas.message_pending() && cas.messages()[0].active);
    assert_eq!(cas.messages().len(), 1);
    assert_eq!(cas.messages()[0].id, Message::Com1);
    cas.press();
    cas.dismiss(true);
    s.faults.com[0] = false;
    cas.update(0.1, &s);
    assert!(!cas.has_alerts());
}
