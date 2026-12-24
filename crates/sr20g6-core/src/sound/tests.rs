use super::*;

fn render(place: Place, drive: Drive, seconds: f64) -> Vec<f64> {
    let mut voice = Voice::new(place, 7);
    let n = place.channels();
    let mut out = vec![0.0_f32; (seconds * HZ) as usize * n];
    voice.fill(&drive, &mut out);
    // Judge the settled half, first channel.
    out.chunks_exact(n)
        .skip((seconds * HZ) as usize / 2)
        .map(|frame| f64::from(frame[0]))
        .collect()
}

fn rms(x: &[f64]) -> f64 {
    (x.iter().map(|v| v * v).sum::<f64>() / x.len() as f64).sqrt()
}

/// Strength of one frequency.
fn tone(x: &[f64], hz: f64) -> f64 {
    let (mut re, mut im) = (0.0, 0.0);
    for (i, v) in x.iter().enumerate() {
        let window = 1.0 - (TAU * i as f64 / x.len() as f64).cos();
        let (sin, cos) = (TAU * hz * i as f64 / HZ).sin_cos();
        re += v * window * cos;
        im += v * window * sin;
    }
    2.0 * re.hypot(im) / x.len() as f64
}

fn power(rpm: f64, map_inhg: f64) -> Drive {
    Drive {
        rpm,
        map_inhg,
        burning: true,
        ..Drive::default()
    }
}

#[test]
fn four_cylinders_and_three_blades() {
    // At 2,700 rpm the shaft turns 45 times a second.
    for place in [Place::Cabin, Place::Outside] {
        let x = render(place, power(2700.0, 28.5), 6.0);
        let firing = tone(&x, 90.0);
        let blades = tone(&x, 135.0);
        // Between the lines, and where six cylinders would have none.
        for off in [97.0, 128.0, 146.0] {
            assert!(firing > 6.0 * tone(&x, off), "{place:?} {off}");
            assert!(blades > 6.0 * tone(&x, off), "{place:?} {off}");
        }
        // Unequal cylinders put weaker lines on the half orders.
        let half = tone(&x, 4.5 * 45.0);
        assert!(half > 2.0 * tone(&x, 4.25 * 45.0) && half < firing.max(blades));
    }
}

#[test]
fn louder_with_power_and_silent_when_stopped() {
    for place in [Place::Cabin, Place::Outside] {
        let level = |drive| rms(&render(place, drive, 4.0));
        let idle = level(power(900.0, 11.0));
        let cruise = level(power(2500.0, 23.0));
        let takeoff = level(power(2700.0, 28.5));
        assert!(idle > 0.003 && cruise > 1.5 * idle && takeoff > 1.05 * cruise);
        assert!(takeoff < 0.4);
        assert_eq!(level(Drive::default()), 0.0);
        let muted = Drive {
            gain: 0.0,
            ..power(2700.0, 28.5)
        };
        assert_eq!(level(muted), 0.0);
        // Windmilling without combustion is much quieter.
        let dead = Drive {
            burning: false,
            ..power(1200.0, 20.0)
        };
        assert!(level(dead) < 0.7 * level(power(1200.0, 20.0)));
    }
}

#[test]
fn propeller_tones_fade_with_tip_speed() {
    let at = |rpm| {
        let far = Drive {
            distance_m: 200.0,
            ..power(rpm, 28.0)
        };
        let x = render(Place::Outside, far, 6.0);
        let shaft = rpm / 60.0;
        tone(&x, 3.0 * shaft) / tone(&x, 2.0 * shaft)
    };
    let (fast, slow) = (at(2700.0), at(1500.0));
    assert!(fast > 2.0 * slow, "{fast} {slow}");
    assert!(blade_decay(2700.0) < 1.3 && blade_decay(900.0) > 3.0);
}

#[test]
fn starter_then_silence() {
    let mut voice = Voice::new(Place::Cabin, 1);
    let mut out = vec![0.0_f32; 2 * RATE as usize];
    let crank = Drive {
        rpm: 170.0,
        cranking: true,
        ..Drive::default()
    };
    voice.fill(&crank, &mut out);
    let level = |out: &[f32]| rms(&out.iter().map(|&v| f64::from(v)).collect::<Vec<_>>());
    assert!(level(&out) > 0.002);
    for _ in 0..4 {
        voice.fill(&Drive::default(), &mut out);
    }
    assert_eq!(level(&out), 0.0);
}

/// Levels of successive short stretches, relative to their mean.
fn swell(x: &[f64], seconds: f64) -> Vec<f64> {
    let levels: Vec<f64> = x.chunks_exact((seconds * HZ) as usize).map(rms).collect();
    let mean = levels.iter().sum::<f64>() / levels.len() as f64;
    levels.iter().map(|v| v / mean).collect()
}

#[test]
fn the_starter_is_noise_that_swells_with_each_compression() {
    let crank = Drive {
        rpm: 170.0,
        cranking: true,
        ..Drive::default()
    };
    for place in [Place::Cabin, Place::Outside] {
        let x = render(place, crank, 6.0);
        // No siren: every frequency near the gear mesh stays a small part.
        let loudest = (300..2600).step_by(3).map(|hz| tone(&x, f64::from(hz)));
        assert!(loudest.fold(0.0, f64::max) < 0.25 * rms(&x), "{place:?}");
        let levels = swell(&x, 0.02);
        let high = levels.iter().copied().fold(0.0, f64::max);
        let low = levels.iter().copied().fold(f64::MAX, f64::min);
        assert!(high > 3.0 * low, "{place:?} {high} {low}");
    }
    // An engine that has caught outruns its starter.
    let level = |cranking| {
        let running = Drive {
            cranking,
            ..power(900.0, 12.0)
        };
        rms(&render(Place::Outside, running, 4.0))
    };
    assert!((level(true) / level(false) - 1.0).abs() < 0.1);
}

#[test]
fn the_rush_between_firings_never_stops() {
    for place in [Place::Cabin, Place::Outside] {
        let x = render(place, power(1000.0, 11.5), 4.0);
        // The difference of neighbours keeps only the high notes.
        let high: Vec<f64> = x.windows(2).map(|w| w[1] - w[0]).collect();
        let low = swell(&high, 0.004).into_iter().fold(f64::MAX, f64::min);
        assert!(low > 0.3, "{place:?} {low}");
    }
}

#[test]
fn one_magneto_is_less_even() {
    let spread = |drive: Drive| {
        let x = render(Place::Outside, drive, 8.0);
        let turn = (HZ / 30.0) as usize;
        let levels: Vec<f64> = x.chunks_exact(turn).map(rms).collect();
        let mean = levels.iter().sum::<f64>() / levels.len() as f64;
        rms(&levels.iter().map(|v| v / mean - 1.0).collect::<Vec<_>>())
    };
    let both = power(1800.0, 15.0);
    let one = Drive {
        single_mag: true,
        ..both
    };
    let rough = Drive {
        roughness: 0.8,
        ..both
    };
    assert!(spread(one) > 1.05 * spread(both));
    assert!(spread(rough) > 2.0 * spread(both));
}

#[test]
fn bad_inputs_stay_finite() {
    let bad = Drive {
        rpm: f64::NAN,
        map_inhg: f64::INFINITY,
        burning: true,
        cranking: true,
        single_mag: true,
        roughness: 9.0,
        door: -3.0,
        distance_m: 0.0,
        aspect: f64::NAN,
        gain: 1e9,
    };
    for place in [Place::Cabin, Place::Outside] {
        for drive in [bad, Drive { rpm: 1e9, ..bad }] {
            let x = render(place, drive, 0.5);
            assert!(x.iter().all(|v| v.is_finite() && v.abs() <= 1.0));
        }
    }
}
