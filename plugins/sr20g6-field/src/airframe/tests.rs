use super::*;
use crate::runtime::testing::runtime;

const THRUST: &str = "sim/flightmodel/engine/POINT_thrust";
const AXIAL: &str = "sim/flightmodel/forces/faxil_plug_acf";
const TAS: &str = "sim/flightmodel/position/true_airspeed";
const DAMPING: &str = "sim/aircraft/parts/acf_geardmp";
const TRAVEL: &str = "sim/flightmodel2/gear/tire_vertical_deflection_mtr";
const RATE: &str = "sim/flightmodel2/gear/total_deflection_rate";
const VY: &str = "sim/flightmodel/position/local_vy";

fn update(rt: &mut Runtime, live: bool) {
    super::update(rt, live, 0.01);
}

#[test]
fn compression_is_per_leg_and_fast_rebound_is_preserved() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(DAMPING, 0, 4099.);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
        sim.set_float(TRAVEL, i, 0.014);
    }
    sim.set_float(VY, 0, -1.1);
    sim.set_float(RATE, 1, 1.2);
    sim.set_float(RATE, 2, -0.06);
    update(&mut rt, true);
    let values = sim.value(DAMPING).f;
    assert_eq!(values[0], 4099.);
    assert!((values[1] / 11242. - 338.1 / 771.).abs() < 1e-6);
    assert_eq!(values[2], 11242.);
    assert_eq!(board.read(&rt, "damper_right_ratio"), Some(1.));
    sim.set_float(RATE, 1, 0.12);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
    sim.set_float(RATE, 1, -0.5);
    let before = sim.value(DAMPING).writes;
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).writes, before);
}

#[test]
fn slow_extension_unloads_once_in_the_newark_trace() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
    }
    sim.set_float(TRAVEL, 2, 0.055);
    sim.set_float(RATE, 2, -0.065);
    // 1.37A, flight 44. Two earlier external samples at 35.927 and
    // 35.982 s give the initial history. Infer their extension rates
    // from the measured load and K's fixed rebound coefficient.
    let mut supported = Vec::new();
    for (dt, x, v) in [
        (0.041, 0.016462, -0.04315),
        (0.055, 0.008791, -0.03100),
        (0.058, 0.007082, -0.02779),
        (0.0066, 0.007030, -0.02912),
        (0.0149, 0.007794, -0.03035),
        (0.0073, 0.008416, -0.03288),
        (0.0068, 0.008154, -0.03603),
        (0.0198, 0.007858, -0.03835),
        (0.0071, 0.006140, -0.04297),
    ] {
        let c = sim.value(DAMPING).f[1];
        supported.push(45680. * x + c * v > 0.);
        sim.set_float(TRAVEL, 1, x);
        sim.set_float(RATE, 1, v);
        super::update(&mut rt, true, dt);
        assert_eq!(sim.value(DAMPING).f[2], 11242.);
    }
    assert!(supported[0] && !supported.last().unwrap());
    assert!(!supported.windows(2).any(|p| !p[0] && p[1]));
    sim.set_float(RATE, 1, -0.06);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
}

#[test]
fn slowing_extension_has_bounded_memory_until_reversal() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
    }
    // 1.37B flight 14. Do not erase the first zero or merge any contacts.
    let mut supported = Vec::new();
    for (dt_ms, x_mm, v_mm_s) in [
        (6.78, 16.41, 44.51),
        (19.71, 15.02, 43.21),
        (6.78, 12.74, 39.93),
        (6.59, 9.95, 36.50),
        (21.12, 9.13, 34.62),
        (6.71, 7.62, 31.47),
        (6.65, 6.33, 28.83),
        (20.08, 6.81, 28.13),
        (6.84, 7.31, 27.80),
        (7.57, 6.73, 28.83),
        (14.95, 6.02, 29.52),
    ] {
        let c = sim.value(DAMPING).f[1];
        supported.push(45680. * x_mm > c * v_mm_s);
        sim.set_float(TRAVEL, 1, x_mm / 1000.);
        sim.set_float(RATE, 1, -v_mm_s / 1000.);
        super::update(&mut rt, true, dt_ms / 1000.);
    }
    assert!(supported[0] && !supported.last().unwrap());
    assert!(!supported.windows(2).any(|p| !p[0] && p[1]));
    sim.set_float(RATE, 1, -0.001);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 22484.);
    sim.set_float(RATE, 1, 0.01);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
    sim.set_float(RATE, 1, -0.001);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
}

#[test]
fn right_main_unloads_once_on_both_newark_137c_traces() {
    // Previous interval (ms), compression (mm), extension speed (mm/s).
    for trace in [
        [
            (6.836, 18.610, 43.93),
            (14.885, 17.369, 43.04),
            (7.889, 15.357, 41.38),
            (7.339, 12.776, 38.73),
            (15.129, 10.983, 36.56),
            (7.515, 9.150, 32.57),
            (7.683, 7.880, 29.18),
            (15.312, 6.746, 27.41),
            (6.836, 6.335, 25.28),
            (7.088, 7.575, 24.22),
            (19.402, 7.907, 24.05),
            (6.943, 7.753, 24.61),
            (6.790, 7.195, 26.00),
            (14.725, 7.383, 27.14),
        ],
        [
            (6.805, 21.617, 44.44),
            (19.714, 20.613, 44.50),
            (7.233, 17.261, 43.64),
            (6.943, 14.636, 41.25),
            (19.440, 12.980, 39.31),
            (6.882, 10.152, 35.45),
            (6.805, 8.558, 30.96),
            (14.862, 7.817, 29.07),
            (13.855, 6.121, 26.53),
            (14.725, 7.088, 24.30),
            (6.912, 7.602, 23.59),
            (6.912, 7.432, 24.16),
            (14.740, 6.969, 24.87),
            (6.912, 6.982, 26.40),
        ],
    ] {
        let (mut rt, sim) = runtime();
        let mut board = Board::default();
        start(&mut rt, &mut board);
        for i in 1..=2 {
            sim.set_float(DAMPING, i, 11242.);
        }
        let mut supported = Vec::new();
        for (dt_ms, x_mm, v_mm_s) in trace {
            let c = sim.value(DAMPING).f[2];
            supported.push(45680. * x_mm > c * v_mm_s);
            sim.set_float(TRAVEL, 2, x_mm / 1000.);
            sim.set_float(RATE, 2, -v_mm_s / 1000.);
            super::update(&mut rt, true, dt_ms / 1000.);
        }
        assert!(supported[0] && !supported.last().unwrap());
        assert!(!supported.windows(2).any(|p| !p[0] && p[1]));
    }
}

fn check_right_rebound(rows: &[(f64, f32, f32)], unloaded: usize) {
    // Each row sees the coefficient written after the previous frame.
    // Inputs are elapsed ms, tire compression mm and extension mm/s.
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
    }
    for (i, &(dt, x, v)) in rows.iter().enumerate() {
        let c = sim.value(DAMPING).f[2];
        assert_eq!(45680. * x > c * v, i < unloaded, "right main at frame {i}");
        sim.set_float(TRAVEL, 2, x / 1000.);
        sim.set_float(RATE, 2, -v / 1000.);
        super::update(&mut rt, true, dt / 1000.);
        assert_eq!(sim.value(DAMPING).f[1], 11242.);
    }
}

#[test]
fn caldwell_accelerating_extension_does_not_restore_support() {
    // 1.37E, cold 3150 lb, flight 44. Return on frame 7.
    check_right_rebound(
        &[
            (9.31, 11.56, 20.96),
            (14.61, 10.76, 25.23),
            (7.42, 11.95, 29.42),
            (7.71, 11.40, 34.47),
            (20.97, 10.78, 38.04),
            (6.68, 10.25, 44.47),
            (6.61, 12.34, 50.46),
            (21.39, 13.95, 54.11),
            (9.70, 15.29, 62.25),
            (14.99, 16.95, 71.42),
        ],
        5,
    );
}

#[test]
fn newark_slowing_extension_does_not_restore_support() {
    // 1.37F, ISA 3150 lb, flight 53. Return on frame 13.
    check_right_rebound(
        &[
            (10.132, 21.726, 44.94),
            (16.083, 19.714, 45.33),
            (8.057, 17.198, 44.52),
            (7.69, 13.994, 42.68),
            (15.717, 11.743, 40.69),
            (8.301, 9.651, 36.71),
            (7.66, 7.801, 32.95),
            (14.893, 6.64, 30.93),
            (9.216, 6.565, 28.71),
            (10.712, 7.682, 27.32),
            (16.541, 8.702, 26.92),
            (8.514, 9.186, 27.26),
            (16.846, 9.015, 28.57),
            (8.209, 9.948, 30.82),
            (15.503, 7.92, 34.02),
            (7.874, 8.41, 37.66),
        ],
        6,
    );
}

#[test]
fn newark_accelerating_extension_does_not_restore_support() {
    // 1.37F, ISA 3150 lb, flight 55. Return on frame 9.
    check_right_rebound(
        &[
            (7.08, 11.259, 19.88),
            (6.683, 12.346, 22.57),
            (14.435, 12.233, 24.74),
            (6.958, 12.004, 28.76),
            (6.836, 10.994, 32.49),
            (20.996, 9.853, 34.95),
            (8.148, 8.26, 39.21),
            (6.958, 10.178, 43.85),
            (14.526, 12.366, 46.84),
            (7.05, 15.288, 51.46),
            (6.775, 15.881, 57.13),
            (14.679, 15.754, 60.82),
        ],
        6,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn recovery_through_slow_extension_on_the_later_newark_trace() {
    // 1.38K, ISA 3150 lb, flight 06. The earlier external sample
    // initializes the speed history above its knee. The frame log
    // starts at row 1. First clear at 7, right main back at 15-16.
    check_right_rebound(
        &[
            (7.072, 21.867, 45.044),
            (6.969, 14.709, 37.84),
            (7.145, 13.807, 35.70),
            (14.389, 12.645, 34.11),
            (6.866, 11.499, 31.34),
            (6.893, 9.883, 28.71),
            (14.465, 9.034, 26.69),
            (7.229, 7.591, 23.66),
            (6.954, 8.270, 21.44),
            (14.748, 8.160, 20.54),
            (7.252, 7.959, 19.66),
            (6.920, 8.011, 19.56),
            (14.458, 8.228, 19.87),
            (7.248, 8.528, 21.03),
            (7.088, 9.103, 22.75),
            (14.202, 9.371, 24.45),
            (7.175, 9.734, 27.56),
            (6.878, 8.212, 31.01),
            (14.435, 6.756, 33.55),
            (6.920, 5.614, 37.73),
            (6.924, 6.692, 42.55),
        ],
        7,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn newark_k_0047_right_main_has_one_clearance() {
    // 1.38K, ISA 3150 lb. The recorded right main returned at frames
    // 8, 14-17.
    check_right_rebound(
        &[
            (14.374, 18.285, 43.03),
            (7.263, 15.853, 41.45),
            (7.111, 14.312, 38.91),
            (14.435, 12.396, 37.06),
            (7.050, 10.918, 33.45),
            (6.989, 9.789, 30.15),
            (14.648, 8.849, 27.79),
            (7.294, 8.038, 24.44),
            (6.836, 9.054, 21.98),
            (14.801, 9.363, 20.99),
            (7.111, 9.028, 19.84),
            (7.019, 8.396, 19.47),
            (14.404, 8.521, 19.68),
            (7.263, 8.662, 20.47),
            (7.172, 9.523, 22.03),
            (14.587, 9.962, 23.77),
            (7.507, 9.780, 27.29),
            (7.446, 9.477, 30.78),
            (14.862, 8.518, 33.53),
            (7.294, 7.127, 37.77),
            (7.050, 6.489, 42.56),
            (14.709, 7.535, 45.94),
        ],
        6,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn newark_k_0053_right_main_has_one_clearance() {
    // 1.38K, ISA 3150 lb. The recorded right main returned at frames
    // 14.
    check_right_rebound(
        &[
            (6.897, 19.391, 44.42),
            (14.282, 17.823, 44.07),
            (7.202, 15.286, 42.71),
            (7.019, 12.032, 40.18),
            (14.587, 10.431, 37.71),
            (7.202, 9.085, 33.87),
            (6.836, 7.202, 30.25),
            (14.893, 6.712, 28.32),
            (7.019, 7.370, 26.16),
            (7.141, 8.597, 24.67),
            (14.709, 9.236, 24.12),
            (7.080, 9.900, 23.93),
            (6.836, 9.559, 24.45),
            (14.832, 10.120, 25.20),
            (7.141, 10.819, 27.03),
            (7.202, 9.068, 29.42),
            (14.343, 9.093, 31.35),
            (6.958, 9.199, 34.60),
            (7.019, 8.318, 38.42),
        ],
        6,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn newark_k_0055_right_main_has_one_clearance() {
    // 1.38K, ISA 3150 lb. The recorded right main returned at frames
    // 8-9, 14-17.
    check_right_rebound(
        &[
            (7.324, 18.920, 44.29),
            (7.080, 16.392, 42.05),
            (19.836, 14.843, 40.32),
            (7.141, 12.117, 37.15),
            (7.324, 10.454, 33.07),
            (15.015, 9.737, 30.62),
            (7.080, 8.184, 26.72),
            (7.019, 8.355, 23.52),
            (14.832, 9.023, 21.96),
            (7.080, 9.142, 20.17),
            (6.897, 8.862, 19.37),
            (14.465, 8.264, 19.25),
            (7.202, 8.576, 19.66),
            (7.080, 8.983, 20.73),
            (14.343, 9.523, 22.01),
            (7.141, 9.866, 24.89),
            (7.263, 9.581, 28.18),
            (14.526, 9.429, 30.70),
            (7.446, 7.820, 34.88),
            (6.958, 6.568, 39.30),
            (14.832, 6.350, 42.51),
            (7.080, 7.638, 47.79),
        ],
        6,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn newark_z_0008_right_main_has_one_clearance() {
    // Z returned on rows 8, 14 and 16. Inputs start six frames before lift.
    check_right_rebound(
        &[
            (7.477, 17.987, 42.43),
            (14.236, 15.558, 41.04),
            (7.118, 14.057, 38.44),
            (6.767, 11.778, 35.50),
            (14.885, 10.945, 33.14),
            (7.118, 9.819, 29.41),
            (6.859, 8.266, 25.98),
            (14.854, 8.398, 24.03),
            (7.446, 9.477, 21.49),
            (6.866, 9.473, 19.75),
            (14.771, 9.319, 19.17),
            (7.088, 8.621, 18.74),
            (6.981, 9.014, 19.05),
            (19.539, 9.231, 19.77),
            (6.996, 10.144, 22.17),
            (7.065, 10.079, 25.49),
            (14.893, 9.816, 27.67),
            (7.401, 9.047, 31.50),
            (7.332, 7.677, 35.69),
            (14.442, 6.556, 38.84),
        ],
        6,
    );
}

#[cfg(feature = "rebound-138u")]
#[test]
fn rebound_lag_needs_both_slowing_and_low_relaxed_travel() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
        sim.set_float(RATE, i, -0.04);
    }
    sim.set_float(TRAVEL, 1, 0.005);
    sim.set_float(TRAVEL, 2, 0.02);
    update(&mut rt, true);
    sim.set_float(RATE, 1, -0.03);
    sim.set_float(RATE, 2, -0.03);
    update(&mut rt, true);
    let delta = (-0.01_f32 * 3131.84 / 771.).exp() / 3.;
    let values = sim.value(DAMPING).f;
    assert!((values[1] / 11242. - (1. + 2. * delta)).abs() < 1e-6);
    assert!((values[2] / 11242. - (1. + delta)).abs() < 1e-6);
    for i in 1..=2 {
        sim.set_float(RATE, i, -0.04);
    }
    update(&mut rt, true);
    assert_eq!(&sim.value(DAMPING).f[1..=2], &[11242.; 2]);
}

#[cfg(feature = "rebound-138u")]
#[test]
fn each_leg_relaxes_at_its_previously_applied_coefficient() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
        sim.set_float(RATE, i, -0.04);
    }
    sim.set_float(TRAVEL, 1, 0.005);
    sim.set_float(TRAVEL, 2, 0.02);
    update(&mut rt, true);
    for i in 1..=2 {
        sim.set_float(RATE, i, -0.03);
    }
    let mut history = [2. / 3., 1. / 3.];
    for dt in [0.01, 0.017, 0.027, 0.006, 0.04, 0.05] {
        let prior = sim.value(DAMPING).f;
        super::update(&mut rt, true, dt);
        for (i, excess) in history.iter_mut().enumerate() {
            let applied = f64::from(prior[i + 1]) / 11242.;
            *excess *= (-dt * 3131.84 / (771. * applied)).exp();
            let actual = f64::from(sim.value(DAMPING).f[i + 1]) / 11242.;
            assert!((actual - 1. - *excess).abs() < 1e-6);
        }
    }
    update(&mut rt, false);
    assert_eq!(&sim.value(DAMPING).f[1..=2], &[11242.; 2]);
    update(&mut rt, true);
    assert_eq!(&sim.value(DAMPING).f[1..=2], &[11242.; 2]);
}

#[cfg(feature = "rebound-138u")]
#[test]
fn slow_rebound_caps_transient_travel_and_releases_both_legs() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    let limit = 0.04 * 771. / 3131.84;
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
        sim.set_float(TRAVEL, i, limit * 0.75);
        sim.set_float(RATE, i, -0.02);
    }
    update(&mut rt, true);
    sim.set_float(TRAVEL, 1, limit);
    sim.set_float(TRAVEL, 2, 4. * limit);
    update(&mut rt, true);
    for i in 1..=2 {
        assert!((sim.value(DAMPING).f[i] / 11242. - 1.25).abs() < 1e-6);
    }
    // The reference travels with a time constant of c/k. On the
    // next frame both terms decay, faster on the more loaded leg.
    update(&mut rt, true);
    let first = sim.value(DAMPING).f[1];
    let second = sim.value(DAMPING).f[2];
    assert!(11242. < second && second < first && first < 11242. * 1.25);
    for _ in 0..2 {
        update(&mut rt, true);
    }
    assert_eq!(sim.value(DAMPING).f[2], 11242.);
    assert!(sim.value(DAMPING).f[1] > 11242.);
    sim.set_float(RATE, 1, -1e-8);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 22484.);
    sim.set_float(RATE, 1, 0.);
    sim.set_float(RATE, 2, 0.);
    update(&mut rt, true);
    assert_eq!(&sim.value(DAMPING).f[1..=2], &[11242.; 2]);
}

#[test]
fn tire_travel_memory_is_local_and_resets_before_compression() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
        sim.set_float(RATE, i, -0.05);
    }
    for (left, right) in [(0.01, 0.04), (0.012, 0.043)] {
        sim.set_float(TRAVEL, 1, left);
        sim.set_float(TRAVEL, 2, right);
        update(&mut rt, true);
    }
    let elevated = sim.value(DAMPING).f[1];
    assert!(elevated > 11242. && elevated < 11242. * 1.5);
    assert_eq!(sim.value(DAMPING).f[2], 11242.);
    update(&mut rt, true);
    assert!(sim.value(DAMPING).f[1] < elevated);
    sim.set_float(RATE, 1, 1.2);
    update(&mut rt, true);
    assert!((sim.value(DAMPING).f[1] / 11242. - 338.1 / 771.).abs() < 1e-6);
    sim.set_float(RATE, 1, -0.05);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
    sim.set_float(TRAVEL, 1, 0.01);
    update(&mut rt, true);
    sim.set_float(TRAVEL, 1, 0.);
    update(&mut rt, true);
    sim.set_float(TRAVEL, 1, 0.012);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1], 11242.);
}

#[test]
fn damping_respects_other_trials_invalid_samples_and_competing_writes() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(VY, 0, -1.);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 7436.);
    }
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).writes, 0);
    for i in 1..=2 {
        sim.set_float(DAMPING, i, 11242.);
    }
    update(&mut rt, true);
    assert!(sim.value(DAMPING).f[1] < 6000.);
    sim.set_float(RATE, 2, f32::NAN);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1..3], [11242.; 2]);
    sim.set_float(RATE, 2, 0.);
    update(&mut rt, true);
    sim.set_float(DAMPING, 1, 7800.);
    update(&mut rt, true);
    assert_eq!(sim.value(DAMPING).f[1..3], [7800., 11242.]);
    assert_eq!(board.read(&rt, "damper_conflict"), Some(1.));
    reset(&mut rt);
    assert_eq!(sim.value(DAMPING).f[1], 7800.);
}

#[test]
fn pitch_adds_once_releases_and_follows_the_actual_flaps() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.;
    rt.instruments.alpha.bind(&*sim);
    let slot = "sim/flightmodel/forces/M_plug_acf";
    sim.set_float("sim/weather/rho", 0, 1.0);
    sim.set_float(THRUST, 0, 2000.);
    sim.set_float(TAS, 0, 48.);
    sim.set_float(slot, 0, -24.);
    sim.set_float(FLAPS, 0, 0.);
    update(&mut rt, true);
    let first = sim.value(slot).f[0];
    assert!(first > 500.);
    assert_eq!(first, (board.read(&rt, "wash_nm").unwrap() - 24.) as f32);
    update(&mut rt, true);
    assert_eq!(sim.value(slot).f[0], first);
    sim.set_float(FLAPS, 0, 0.5);
    update(&mut rt, true);
    assert_eq!(sim.value(slot).f[0], -24.);
    sim.set_float(FLAPS, 0, 0.);
    update(&mut rt, true);
    update(&mut rt, false);
    assert_eq!(sim.value(slot).f[0], -24.);
    update(&mut rt, true);
    sim.set_float(slot, 0, 12.);
    reset(&mut rt);
    assert_eq!(sim.value(slot).f[0], 12.);
    assert_eq!(board.read(&rt, "wash_nm"), Some(0.));
}

#[test]
fn static_thrust_loses_the_fitted_share_and_adds_to_other_plugins() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 4000.0);
    sim.set_float(AXIAL, 0, 25.0);
    update(&mut rt, true);
    let expected = 4000.0 * rt.airframe.loss.share;
    assert!((rt.airframe.applied_n - expected).abs() < 1e-6);
    assert!((f64::from(sim.value(AXIAL).f[0]) - (25.0 + expected)).abs() < 0.01);
    assert_eq!(board.read(&rt, "prop_loss_n"), Some(rt.airframe.applied_n));
}

#[test]
fn climb_loss_fades_before_cruise_and_is_withdrawn_when_not_live() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 2500.0);
    sim.set_float(TAS, 0, 50.0);
    update(&mut rt, true);
    assert_eq!(rt.airframe.applied_n, 37.5);
    assert_eq!(sim.value(AXIAL).f[0], 37.5);
    update(&mut rt, true);
    assert_eq!(sim.value(AXIAL).f[0], 37.5);
    sim.set_float(TAS, 0, 65.0);
    update(&mut rt, true);
    assert_eq!(rt.airframe.applied_n, 0.0);
    assert_eq!(sim.value(AXIAL).f[0], 0.0);

    sim.set_float(TAS, 0, 0.0);
    update(&mut rt, false);
    assert_eq!(rt.airframe.applied_n, 0.0);
    assert_eq!(sim.value(AXIAL).f[0], 0.0);
}

#[test]
fn parameters_accept_only_valid_values() {
    let (mut rt, _sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    assert!(board.write(&mut rt, "tune/prop_loss", 0.2));
    assert!((rt.airframe.loss.share - 0.2).abs() < 1e-6);
    assert!(board.write(&mut rt, "tune/prop_loss", 0.9));
    assert!((rt.airframe.loss.share - 0.2).abs() < 1e-6);
    assert!(board.write(&mut rt, "tune/prop_loss_fade_to", 0.3));
    assert_eq!(rt.airframe.loss.fade_to, Loss::default().fade_to);
    assert!(!board.write(&mut rt, "prop_loss_n", 1.0));
}

const BRAKE: &str = "sim/aircraft/overflow/acf_brake_co";
const GROUND: &str = "sim/flightmodel/position/groundspeed";

#[test]
fn brake_coefficient_follows_ground_speed_and_is_restored() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 1.0);
    update(&mut rt, true);
    assert_eq!(
        f64::from(sim.value(BRAKE).f[0]),
        f64::from(rt.airframe.brakes.hold as f32)
    );
    sim.set_float(GROUND, 0, 30.0);
    update(&mut rt, true);
    assert_eq!(
        f64::from(sim.value(BRAKE).f[0]),
        f64::from(rt.airframe.brakes.coefficient(30.0) as f32)
    );
    update(&mut rt, false);
    assert_eq!(sim.value(BRAKE).f[0], 1.0);
    assert_eq!(rt.airframe.brake_sent, 0.0);
}

#[test]
fn combined_load_changes_symmetric_braking_and_releases_cleanly() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.study.left.bind(&*sim);
    rt.study.right.bind(&*sim);
    let wheel = "sim/flightmodel2/gear/tire_vertical_force_n_mtr";
    let left = "sim/cockpit2/controls/left_brake_ratio";
    let right = "sim/cockpit2/controls/right_brake_ratio";
    sim.set_float(BRAKE, 0, 0.55);
    sim.set_float(GROUND, 0, 34.);
    sim.set_float(wheel, 0, 3000.);
    sim.set_float(wheel, 1, 3000.);
    sim.set_float(wheel, 2, 3000.);
    sim.set_float(left, 0, 1.);
    wheel_load(&mut rt, 0.02);
    update(&mut rt, true);
    assert_eq!(rt.airframe.load_factor, 1.0);
    sim.set_float(right, 0, 1.);
    wheel_load(&mut rt, 0.02);
    update(&mut rt, true);
    assert_eq!(rt.airframe.main_load.newtons, 6000.);
    assert!((sim.value(BRAKE).f[0] - 1.5 * rt.airframe.brakes.fast as f32).abs() < 1e-5);
    assert_eq!(sim.value(left).f[0], 1.);
    assert_eq!(sim.value(right).f[0], 1.);
    rt.airframe.main_forces.unbind();
    wheel_load(&mut rt, 0.02);
    update(&mut rt, true);
    assert_eq!(rt.airframe.main_load.newtons, 0.);
    assert!((f64::from(sim.value(BRAKE).f[0]) - rt.airframe.brakes.fast).abs() < 1e-5);
    update(&mut rt, false);
    assert_eq!(sim.value(BRAKE).f[0], 0.55);
}

#[test]
fn another_brake_writer_suspends_the_schedule_until_it_lets_go() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 1.0);
    update(&mut rt, true);
    sim.set_float(BRAKE, 0, 0.7);
    update(&mut rt, true);
    assert!(rt.airframe.brake_blocked);
    assert_eq!(sim.value(BRAKE).f[0], 0.7);
    update(&mut rt, true);
    assert_eq!(sim.value(BRAKE).f[0], 0.7);
    let mask = crate::engine::conflict::current(&rt);
    assert_eq!(mask & crate::engine::conflict::BRAKES, 64);
    crate::engine::conflict::recover(&mut rt, 5.0);
    assert!(rt.airframe.brake_blocked, "still another writer's value");
    sim.set_float(BRAKE, 0, 1.0);
    for _ in 0..25 {
        crate::engine::conflict::recover(&mut rt, 0.1);
    }
    update(&mut rt, true);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - rt.airframe.brakes.hold as f32).abs() < 1e-6);
}

#[test]
fn an_uncleared_force_is_not_added_twice_and_is_taken_back() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 4000.0);
    sim.set_float(AXIAL, 0, 25.0);
    // Nothing clears the force between these frames.
    for _ in 0..5 {
        update(&mut rt, true);
    }
    let own = rt.airframe.applied_n;
    assert!((f64::from(sim.value(AXIAL).f[0]) - (25.0 + own)).abs() < 0.01);
    // Withdrawn: the foreign 25 N stays.
    update(&mut rt, false);
    assert!((sim.value(AXIAL).f[0] - 25.0).abs() < 0.01);
    assert_eq!(rt.airframe.applied_n, 0.0);
    // A cleared force (as X-Plane does after each step) is written afresh.
    update(&mut rt, true);
    sim.set_float(AXIAL, 0, 0.0);
    update(&mut rt, true);
    assert!((f64::from(sim.value(AXIAL).f[0]) - own).abs() < 0.01);
}

#[test]
fn an_aircraft_reload_is_not_another_writer() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 0.55);
    sim.set_float(GROUND, 0, 10.0);
    update(&mut rt, true);
    assert!((sim.value(BRAKE).f[0] - 0.269).abs() < 1e-5);
    // The aircraft file is read again: its own value is back.
    sim.set_float(BRAKE, 0, 0.55);
    reset(&mut rt);
    update(&mut rt, true);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - 0.269).abs() < 1e-5);
    // A new airport without a reload: the plugin's value is handed back.
    reset(&mut rt);
    assert!((sim.value(BRAKE).f[0] - 0.55).abs() < 1e-5);
    // A suspension ends with the next load as well.
    update(&mut rt, true);
    sim.set_float(BRAKE, 0, 0.7);
    update(&mut rt, true);
    assert!(rt.airframe.brake_blocked);
    reset(&mut rt);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - 0.7).abs() < 1e-5);
}

const SLAT: &str = "sim/flightmodel2/controls/slat1_deploy_ratio";
const FLAPS: &str = "sim/cockpit2/controls/flap_system_deploy_ratio";

#[test]
fn the_stalling_angle_follows_the_flaps_and_not_the_handle() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    // Full flaps with the motor dead and the handle up: X-Plane has run the
    // slat back, the flaps are still down.
    sim.set_float(FLAPS, 0, 1.0);
    sim.set_float(SLAT, 0, 0.0);
    update(&mut rt, false);
    assert_eq!(sim.value(SLAT).f[0], 0.0);
    update(&mut rt, true);
    assert_eq!(sim.value(SLAT).f[0], 1.0);
    for (flaps, share) in [(0.5, 0.35), (0.25, 0.175), (0.75, 0.675), (0.0, 0.0)] {
        sim.set_float(FLAPS, 0, flaps);
        update(&mut rt, true);
        assert!((sim.value(SLAT).f[0] - share).abs() < 1e-6);
    }
    // Nothing more to write once it is there, or for a bad reading.
    let writes = sim.value(SLAT).writes;
    update(&mut rt, true);
    sim.set_float(FLAPS, 0, f32::NAN);
    update(&mut rt, true);
    assert_eq!(sim.value(SLAT).writes, writes);
}

const LIFT: &str = "sim/aircraft/controls/acf_flap_cl";
const DRAG: &str = "sim/aircraft/controls/acf_flap_cd";
const MOMENT: &str = "sim/aircraft/controls/acf_flap_cm";

#[test]
fn competing_drag_writer_releases_the_entire_group() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(LIFT, 0, 0.7);
    sim.set_float(DRAG, 0, 0.0585);
    sim.set_float(MOMENT, 0, -0.306);
    sim.set_float(FLAPS, 0, 0.5);
    update(&mut rt, true);
    assert_eq!(sim.value(DRAG).f[0], rt.airframe.flaps.drag.half as f32);
    sim.set_float(DRAG, 0, 0.08);
    update(&mut rt, true);
    crate::engine::conflict::recover(&mut rt, 5.0);
    assert!(rt.airframe.flaps_blocked);
    assert_eq!(sim.value(DRAG).f[0], 0.08);
    assert_eq!(sim.value(LIFT).f[0], 0.7);
    assert_eq!(sim.value(MOMENT).f[0], -0.306);
    sim.set_float(DRAG, 0, 0.0585);
    for _ in 0..25 {
        crate::engine::conflict::recover(&mut rt, 0.1);
    }
    update(&mut rt, true);
    assert_eq!(sim.value(DRAG).f[0], rt.airframe.flaps.drag.half as f32);
    reset(&mut rt);
    assert_eq!(sim.value(DRAG).f[0], 0.0585);
}

#[test]
fn flap_coefficients_follow_the_flaps_and_are_handed_back() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(LIFT, 0, 0.7);
    sim.set_float(MOMENT, 0, -0.306);
    let f = rt.airframe.flaps;
    for flaps in [0.0_f32, 0.5, 0.75, 1.0] {
        sim.set_float(FLAPS, 0, flaps);
        update(&mut rt, true);
        assert_eq!(sim.value(LIFT).f[0], f.lift.at(f64::from(flaps)) as f32);
        assert_eq!(sim.value(MOMENT).f[0], f.moment.at(f64::from(flaps)) as f32);
    }
    // Nothing more to write while the flaps rest.
    let writes = sim.value(LIFT).writes;
    update(&mut rt, true);
    assert_eq!(sim.value(LIFT).writes, writes);
    // A bad position and a stop both give the aircraft its values back.
    sim.set_float(FLAPS, 0, f32::NAN);
    update(&mut rt, true);
    assert_eq!(
        (sim.value(LIFT).f[0], sim.value(MOMENT).f[0]),
        (0.7, -0.306)
    );
    sim.set_float(FLAPS, 0, 1.0);
    update(&mut rt, true);
    update(&mut rt, false);
    assert_eq!(
        (sim.value(LIFT).f[0], sim.value(MOMENT).f[0]),
        (0.7, -0.306)
    );
}

#[test]
fn another_flap_writer_suspends_both_coefficients_until_it_lets_go() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(LIFT, 0, 0.7);
    sim.set_float(MOMENT, 0, -0.306);
    update(&mut rt, true);
    sim.set_float(LIFT, 0, 1.2);
    update(&mut rt, true);
    assert!(rt.airframe.flaps_blocked);
    // Its value stays and the other one is the aircraft's own again.
    assert_eq!(
        (sim.value(LIFT).f[0], sim.value(MOMENT).f[0]),
        (1.2, -0.306)
    );
    let mask = crate::engine::conflict::current(&rt);
    assert_eq!(mask, crate::engine::conflict::FLAPS);
    crate::engine::conflict::recover(&mut rt, 5.0);
    assert!(rt.airframe.flaps_blocked, "still another writer's value");
    sim.set_float(LIFT, 0, 0.7);
    for _ in 0..25 {
        crate::engine::conflict::recover(&mut rt, 0.1);
    }
    update(&mut rt, true);
    assert!(!rt.airframe.flaps_blocked);
    assert_eq!(sim.value(LIFT).f[0], rt.airframe.flaps.lift.half as f32);
}

#[test]
fn an_aircraft_reload_keeps_the_new_flap_coefficients() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(LIFT, 0, 0.7);
    sim.set_float(MOMENT, 0, -0.306);
    update(&mut rt, true);
    // The aircraft file was read again with other values.
    sim.set_float(LIFT, 0, 0.8);
    sim.set_float(MOMENT, 0, -0.3);
    reset(&mut rt);
    assert_eq!((sim.value(LIFT).f[0], sim.value(MOMENT).f[0]), (0.8, -0.3));
    update(&mut rt, true);
    assert!(!rt.airframe.flaps_blocked);
    update(&mut rt, false);
    assert_eq!((sim.value(LIFT).f[0], sim.value(MOMENT).f[0]), (0.8, -0.3));
    // The live parameters take only usable values.
    assert!(board.write(&mut rt, "tune/flap_lift_full", 0.9));
    assert!((rt.airframe.flaps.lift.full - 0.9).abs() < 1e-6);
    assert!(board.write(&mut rt, "tune/flap_lift_full", 9.0));
    assert!((rt.airframe.flaps.lift.full - 0.9).abs() < 1e-6);
}
