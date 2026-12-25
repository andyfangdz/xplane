use super::*;
use crate::eis::data;
use crate::wb;
use crate::wb::route::{Forecast, sources};

#[test]
fn gps_loss() {
    assert!(sources(0, 0, 0, 0) == 3 && sources(1, 2, 4, 5) == 3);
    assert!(sources(6, 0, 0, 0) == 2 && sources(0, 6, 0, 0) == 1);
    assert!(sources(0, 0, 0, 6) == 1 && sources(0, 0, 6, 0) == 2);
    assert!(sources(6, 0, 6, 0) == 2 && sources(6, 0, 0, 6) == 0);
    assert!(sources(0, 6, 6, 0) == 0 && sources(0, 0, 6, 6) == 0);
    let fuel = |paths: i32| data::fuel(28.0, 1.0, 12.0, valid_speed(paths, 144.0));
    for paths in [1, 2, 3] {
        assert!(fuel(paths).range == 324.0 && fuel(paths).economy == 12.0);
    }
    assert!(valid_speed(1, 0.0) == 0.0 && valid_speed(0, 0.0).is_nan());
    assert!(valid_speed(-1, 144.0).is_nan());
    assert!(valid_speed(3, -1.0).is_nan() && valid_speed(3, f64::NAN).is_nan());
    let lost = fuel(sources(6, 6, 0, 0));
    assert!(lost.range.is_nan() && lost.economy.is_nan());
    assert!(lost.used == 1.0 && lost.remaining == 27.0 && lost.hours == 2.25);

    let mut route = Forecast::default();
    let mut input = wb::Inputs {
        airborne: true,
        initial_gal: 28.0,
        remaining_gal: 27.0,
        reserve_gal: 5.0,
        gph: 12.0,
        ..wb::Inputs::default()
    };
    let mut queries = 0;
    let mut sample = |paths: i32, nm: f64, dme: bool, fromto: i32, seq: i32| {
        route.update(
            0.02,
            paths,
            dme,
            fromto,
            seq,
            nm,
            144.0,
            |distance, speed| {
                queries += 1;
                distance / speed
            },
        );
        input.hours = route.hours;
        (wb::compute(&input), route, queries)
    };
    let (r, f, _) = sample(3, 180.0, true, 1, 0);
    assert!(r.estimated && f.hours == 1.25);
    let (r, _, q) = sample(3, 179.0, true, 1, 0);
    assert!(r.estimated && q == 1);
    let (r, _, q) = sample(2, 177.0, true, 1, 0); // single loss, resample now
    assert!(r.estimated && q == 2);
    // SR20FE_117c retained KLAX, TO and a decreasing distance with both
    // receiver failures set to 6. Invalidate even inside the one-second cache.
    let (no_fix, f, q) = sample(sources(6, 6, 0, 0), 170.11737, true, 1, 0);
    assert!(!no_fix.estimated && f.hours.is_nan() && q == 2);
    assert!(no_fix.landing.lb.is_nan() && no_fix.landing.fs.is_nan());
    assert!(no_fix.excess_lb.is_nan() && no_fix.landing_fuel_lb.is_nan());
    assert!(no_fix.current.lb.is_finite() && no_fix.zero.fs.is_finite());
    let (r, _, q) = sample(0, 170.0137, true, 1, 0);
    assert!(!r.estimated && q == 2);
    let (recovered, _, q) = sample(1, 144.0, true, 1, 0);
    assert!(q == 3 && recovered.estimated && recovered.landing_fuel_lb == 90.0);
    assert!(
        !sample(1, 144.0, false, 1, 0).0.estimated && !sample(1, 144.0, true, 0, 0).0.estimated
    );
    assert!(!sample(1, 144.0, true, 1, 1).0.estimated && !sample(1, 144.0, true, 1, 2).0.estimated);
    assert!(
        !sample(1, f64::NAN, true, 1, 0).0.estimated && !sample(1, -0.01, true, 1, 0).0.estimated
    );
    let (r, _, q) = sample(1, 138.0, true, 2, 0);
    assert!(r.estimated && q == 4);
}

fn step(
    initial: &mut Startup,
    sec: f64,
    cold: bool,
    firing: bool,
    ground: bool,
    ov: i32,
    view: View,
) -> bool {
    initial.advance(sec) && initial.prompt(cold, firing, ground, ov, view, view == View::Compact)
}

#[test]
fn main() {
    assert!(layout(0, 0, "NAV - DEFAULT NAV", false, false) == View::Compact);
    assert!(layout(3, 0, "ENGINE", false, false) == View::Engine);
    assert!(layout(3, 0, "EIS - ENGINE", false, false) == View::Engine);
    assert!(layout(0, 0, "ENGINE", false, false) == View::Stock);
    assert!(layout(3, 0, "NAV - DEFAULT NAV", false, false) == View::Stock);
    for mode in [1, 2, 4] {
        assert!(layout(mode, 0, "NAV - DEFAULT NAV", false, false) == View::Stock);
    }
    for overlay in [-2, -1, 1, 2] {
        assert!(layout(3, overlay, "ENGINE", false, false) == View::Stock);
    }
    // MFD database startup independent from pilot BAT 2 or both displays
    // in reversion. The pilot callback must never open a full engine page.
    assert!(layout(0, -1, "", false, false) == View::Stock);
    assert!(layout(0, 0, "", true, true) == View::BackupStrip);
    assert!(layout(0, -2, "", true, true) == View::Stock);
    // The pilot's normal display gets its percent power field and no more,
    // whatever the other display shows.
    assert!(layout(3, 0, "ENGINE", false, true) == View::Power);
    assert!(layout(0, 0, "NAV - DEFAULT NAV", false, true) == View::Power);
    assert!(layout(0, 0, "", false, true) == View::Power);
    assert!(layout(0, -1, "", false, true) == View::Stock);
    // The pilot display keeps its own parts beside any of its windows.
    for window in 1..=12 {
        assert!(layout(0, window, "", false, true) == View::Power);
        assert!(layout(0, window, "", true, true) == View::BackupStrip);
    }
    for pilot in [false, true] {
        assert!(layout(0, 0, "NAV - DEFAULT NAV", true, pilot) == View::BackupStrip);
        assert!(layout(3, 0, "ENGINE", true, pilot) == View::BackupStrip);
        assert!(layout(0, -2, "", true, pilot) == View::Stock);
    }
    assert!(layout(0, 1, "", true, false) == View::Stock);
    assert_eq!(layout(0, 1, "PFD - PFD", true, false), View::BackupStrip);
    assert_eq!(layout(0, -1, "PFD - PFD", true, false), View::Stock);
    assert_eq!(layout(0, 2, "PFD - PFD", false, false), View::Stock);
    assert!(powered(24.0, 0, 0) && !powered(0.0, 0, 0));
    assert!(!powered(28.0, 6, 0) && !powered(28.0, 0, 6) && !powered(f64::NAN, 0, 0));
    assert!(fuel_ink(1.0) == WHITE && fuel_ink(2.0) == YELLOW && fuel_ink(3.0) == RED);
    let initial = &mut Startup::default();
    // Already-running aircraft before a second flight on the same plugin.
    assert!(!step(initial, 1.0, false, true, true, -1, View::Stock));
    assert!(!step(initial, 3.0, false, true, true, 0, View::Compact));
    assert!(!step(initial, 6.0, true, false, true, -2, View::Stock)); // later shutdown
    assert!(initial.phase == Phase::Excluded);
    // Repeated flight request with delayed ground contact and a coasting prop.
    assert!(!step(initial, 0.02, false, true, false, 0, View::Compact));
    assert!(!step(initial, 0.1, false, false, false, 0, View::Stock));
    assert!(!step(initial, 2.0, false, false, false, 0, View::Stock));
    assert!(!step(initial, 20.0, true, false, true, -2, View::Stock));
    assert!(initial.phase == Phase::Cold);
    assert!(!step(initial, 59.0, false, false, true, -1, View::Stock));
    assert!(!step(
        initial,
        62.0,
        false,
        false,
        true,
        0,
        View::BackupStrip
    ));
    assert!(!step(initial, 63.0, false, false, true, 0, View::Stock));
    assert!(!step(initial, 64.0, false, false, true, 0, View::Compact));
    assert!(step(initial, 64.5, false, false, true, 0, View::Compact));
    assert!(!step(initial, 65.0, false, false, true, -1, View::Stock)); // MFD restart
    assert!(!step(initial, 66.0, false, false, true, 0, View::Compact));
    assert!(!step(initial, 67.0, false, false, true, 0, View::Compact));
    // Starting the engine between BAT ON and database ENT is allowed.
    assert!(!step(initial, 0.5, true, false, true, -2, View::Stock));
    assert!(!step(initial, 5.0, false, true, true, -1, View::Stock));
    assert!(!step(initial, 7.0, false, true, true, 0, View::Compact));
    assert!(step(initial, 8.0, false, true, true, 0, View::Compact));
    assert!(!step(initial, 0.5, true, false, true, -2, View::Stock));
    assert!(!step(initial, 5.0, false, true, true, -1, View::Stock));
    assert!(!step(initial, 9.0, false, true, false, 0, View::Compact));
    assert!(!step(initial, 11.0, false, true, false, 0, View::Compact));
    assert!(initial.phase == Phase::Excluded);
    assert!(layout(0, 0, "", false, false) == View::Stock);
    let row = Cruise {
        valid: true,
        power_pct: 67.0,
        ktas: 140.0,
        gph: 10.5,
        flow_valid: true,
    };
    assert!(target(true, 67.0, &row) == 10.5);
    assert!(target(true, 75.0, &row) == 0.0 && target(true, 53.0, &row) == 0.0);
    assert!(target(true, 57.0, &row) == 10.5);
    assert!(target(false, 67.0, &row) == 0.0 && target(true, 67.0, &Cruise::default()) == 0.0);
    let high_power = Cruise {
        valid: true,
        power_pct: 76.0,
        ktas: 145.0,
        gph: 12.8,
        flow_valid: true,
    };
    assert!(target(true, 67.0, &high_power) == 0.0);
    let no_flow = Cruise {
        flow_valid: false,
        ..row
    };
    assert!(target(true, 67.0, &no_flow) == 0.0);
    assert!(thermal_ink(true, 239.0) == WHITE && thermal_ink(true, 240.0) == GREEN);
    assert!(thermal_ink(true, 435.0) == YELLOW && thermal_ink(true, 465.0) == YELLOW);
    assert!(thermal_ink(true, 465.1) == RED && thermal_ink(false, 1400.0) == GREEN);
    assert!(
        fraction(-10.0, 0.0, 28.0) == 0.0
            && fraction(14.0, 0.0, 28.0) == 0.5f32
            && fraction(29.0, 0.0, 28.0) == 1.0
    );
}

#[test]
fn hotter_egt_can_reopen_a_cylinder_without_losing_the_other_peaks() {
    for hz in [1, 10, 60, 120] {
        let mut a = Assist::default();
        let dt = 1. / f64::from(hz);
        a.arm(&[1300.; 4], 0.8, 12.);
        for _ in 0..2 * hz {
            a.sample(&[1290., 1310., 1310., 1310.], 0.78, 11.8, dt);
        }
        assert_eq!((a.count, a.first), (1, 0));
        for _ in 0..2 * hz {
            a.sample(&[1290., 1300., 1300., 1300.], 0.76, 11.6, dt);
        }
        assert_eq!((a.count, a.first, a.last), (4, 0, -1));

        // A hot excursion, interrupted by a return to the old high,
        // cannot permanently displace the existing peak.
        for _ in 0..hz {
            a.sample(&[1500., 1300., 1300., 1300.], 0.75, 11.5, dt);
        }
        a.sample(&[1300.; 4], 0.75, 11.5, dt);
        assert_eq!(a.high[0], 1300.);
        let at = a.clock + dt;
        for _ in 0..hz {
            a.sample(&[1400., 1300., 1300., 1300.], 0.74, 11.4, dt);
        }
        assert_eq!((a.count, a.first), (4, 0));
        // Inside the old peak band. No new evidence in either direction.
        for _ in 0..hz {
            a.sample(&[1303., 1300., 1300., 1300.], 0.74, 11.4, dt);
        }
        assert_eq!(a.high[0], 1300.);
        for _ in 0..hz {
            a.sample(&[1399., 1300., 1300., 1300.], 0.73, 11.3, dt);
        }
        assert_eq!(a.high, [1400., 1310., 1310., 1310.]);
        assert!((a.peak_at[0] - at).abs() < 1e-6);
        assert_eq!(a.found, [false, true, true, true]);
        assert_eq!((a.count, a.first, a.last), (3, -1, -1));

        for _ in 0..2 * hz - 1 {
            a.sample(&[1380., 1300., 1300., 1300.], 0.72, 11.2, dt);
        }
        assert_eq!(a.count, 3);
        a.sample(&[1380., 1300., 1300., 1300.], 0.72, 11.2, dt);
        assert_eq!((a.count, a.first, a.last), (4, -1, 0));
        // A deliberate richening through peak preserves the comparison
        // even while the lever is still leaner than its initial setting.
        for _ in 0..4 * hz {
            a.sample(&[1450.; 4], 0.75, 11.5, dt);
        }
        assert_eq!((a.count, a.first, a.last), (4, -1, 0));
        assert_eq!(a.high, [1400., 1310., 1310., 1310.]);
    }
}

#[test]
fn simultaneous_confirmation_and_retraction_recalculates_both_labels() {
    let mut a = Assist::default();
    a.arm(&[1300.; 4], 0.9, 12.);
    for _ in 0..2 {
        a.sample(&[1290., 1301., 1301., 1301.], 0.8, 11., 1.);
    }
    assert_eq!((a.first, a.count), (0, 1));
    for _ in 0..2 {
        a.sample(&[1400., 1290., 1301., 1301.], 0.75, 10.5, 1.);
    }
    assert_eq!((a.first, a.count), (1, 1));
    assert_eq!(a.found, [false, true, false, false]);
    for _ in 0..2 {
        a.sample(&[1390., 1290., 1290., 1290.], 0.73, 10.3, 1.);
    }
    assert_eq!((a.count, a.first, a.last), (4, -1, 0));

    // Reopen a formerly unique Last. A different cylinder can become
    // Last only after all four have once more qualified.
    for _ in 0..2 {
        a.sample(&[1410., 1290., 1290., 1290.], 0.7, 10., 1.);
    }
    assert_eq!((a.count, a.first, a.last), (3, -1, -1));
    a.arm(&[1400.; 4], 0.85, 11.5);
    assert_eq!(a.count, 0);
    assert_eq!(a.high, [1400.; 4]);
}

#[test]
fn lean_assist_orders_late_confirmations_by_highest_sample_time() {
    // Peak 1 and 3 tie when requested. Cylinder 2 passes the drop
    // threshold sooner and is the first provisional indication.
    for tie in [false, true] {
        let mut a = Assist::default();
        a.arm(&[1300.0; 4], 0.8, 12.0);
        a.sample(
            &[1350.0, 1310.0, if tie { 1345.0 } else { 1310.0 }, 1310.0],
            0.78,
            11.8,
            1.0,
        );
        a.sample(&[1349.0, 1360.0, 1340.0, 1320.0], 0.76, 11.6, 1.0);
        for _ in 0..2 {
            a.sample(&[1348.0, 1353.0, 1341.0, 1340.0], 0.74, 11.4, 1.0);
        }
        assert_eq!((a.first, a.last, a.count), (1, -1, 1));
        a.sample(&[1343.0, 1350.0, 1333.0, 1370.0], 0.72, 11.2, 1.0);
        for _ in 0..2 {
            a.sample(&[1341.0, 1349.0, 1332.0, 1360.0], 0.7, 11.0, 1.0);
        }
        assert_eq!(a.count, 4);
        assert_eq!((a.first, a.last), (if tie { -1 } else { 0 }, 3));
    }
}

#[test]
fn one_cylinder_cannot_be_first_and_last_on_a_four_cylinder_sweep() {
    let mut a = Assist::default();
    a.arm(&[1300.0; 4], 0.8, 12.0);
    for values in [
        [1330.0, 1320.0, 1310.0, 1300.0],
        [1329.0, 1330.0, 1320.0, 1310.0],
        [1328.0, 1329.0, 1330.0, 1320.0],
        [1327.0, 1328.0, 1329.0, 1330.0],
        [1327.0, 1328.0, 1329.0, 1320.0],
        [1327.0, 1328.0, 1329.0, 1320.0],
        [1322.0; 4],
        [1321.0; 4],
    ] {
        a.sample(&values, 0.7, 11.5, 1.0);
    }
    assert_eq!((a.count, a.first, a.last), (4, 0, 3));
}

#[test]
fn lean_assist_waits_for_a_settled_peak() {
    let mut trace = Assist::default();
    let mut temperatures = [1400.0, 1410.0, 1405.0, 1395.0];
    trace.arm(&temperatures, 0.83, 11.0);
    // No leaning yet: a dip re-arms rather than marks.
    temperatures[0] -= 10.0;
    trace.sample(&temperatures, 0.83, 10.5, 0.5);
    assert!(trace.count == 0 && trace.high[0] == 1390.0);
    // A one-sample dip while leaning is noise: nothing is marked.
    temperatures[0] += 16.0;
    trace.sample(&temperatures, 0.81, 10.4, 0.5);
    temperatures[0] -= 6.0;
    trace.sample(&temperatures, 0.80, 10.3, 0.5);
    temperatures[0] += 6.0;
    trace.sample(&temperatures, 0.80, 10.3, 0.5);
    assert!(trace.count == 0 && trace.below_s[0] == 0.0);
    // Cylinder 1 falls six degrees and stays there: two seconds to confirm.
    temperatures[0] -= 6.0;
    for _ in 0..3 {
        trace.sample(&temperatures, 0.79, 10.25, 0.5);
        assert!(trace.count == 0);
    }
    trace.sample(&temperatures, 0.79, 10.25, 0.5);
    assert!(trace.count == 1 && trace.high[0] == 1406.0 && trace.first == 0 && trace.last == -1);
    // Cylinders 4 then 2 peak; both confirm in one sample and are ordered.
    temperatures[3] += 3.0;
    trace.sample(&temperatures, 0.78, 10.1, 0.5);
    temperatures[1] += 3.0;
    trace.sample(&temperatures, 0.78, 10.1, 0.5);
    temperatures[1] -= 9.0;
    temperatures[3] -= 9.0;
    for _ in 0..4 {
        trace.sample(&temperatures, 0.77, 10.0, 0.5);
    }
    assert!(trace.count == 3 && trace.first == 0 && trace.last == -1);
    // Cylinder 3 peaked when armed and is last to confirm, but cylinder 2
    // peaked latest. Reconsider the first marker when 3 confirms.
    temperatures[2] -= 7.0;
    for _ in 0..4 {
        trace.sample(&temperatures, 0.76, 9.9, 0.5);
    }
    assert!(trace.count == 4 && trace.first == 2 && trace.last == 1);
    // Peaks at the same moment cannot be ordered.
    trace.arm(&temperatures, 0.76, 9.9);
    for t in &mut temperatures {
        *t -= 8.0;
    }
    for _ in 0..4 {
        trace.sample(&temperatures, 0.74, 9.6, 0.5);
    }
    assert!(trace.count == 4 && trace.first == -1 && trace.last == -1);
    for (i, t) in temperatures.iter().enumerate() {
        assert!(trace.found[i] && trace.high[i] == t + 8.0);
    }
    // A rejected step changes nothing.
    let before = trace;
    trace.sample(&temperatures, 0.5, 5.0, 1.5);
    assert_eq!(trace, before);
}
