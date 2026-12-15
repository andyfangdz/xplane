use super::*;

fn feed(gal: f64, running: bool, rpm: f64, boost: bool) -> FeedSample {
    FeedSample {
        selected_gal: gal,
        running,
        rpm,
        boost,
    }
}

#[test]
fn a_full_tank_costs_nothing_and_a_draining_one_surges_more_and_more() {
    let mut f = FuelFeed::default();
    for _ in 0..100 {
        assert_eq!(f.step(&feed(10.0, true, 2500.0, false), 0.05), 0.0);
    }
    let mut peaks = Vec::new();
    for gal in [0.35, 0.2, 0.05] {
        let mut peak: f64 = 0.0;
        let mut low: f64 = 1.0;
        for _ in 0..60 {
            let loss = f.step(&feed(gal, true, 2500.0, false), 0.05);
            peak = peak.max(loss);
            low = low.min(loss);
        }
        // Surges: the loss comes and goes.
        assert!(low < 0.01, "{gal}: {low}");
        peaks.push(peak);
    }
    assert!(
        peaks[0] < peaks[1] && peaks[1] < peaks[2] && peaks[2] < 0.8,
        "{peaks:?}"
    );
}

#[test]
fn switching_tanks_restores_power_and_the_boost_pump_clears_the_air_sooner() {
    for (boost, clear_s) in [(false, 8.0), (true, 1.6)] {
        let mut f = FuelFeed::default();
        f.step(&feed(0.0, true, 2400.0, false), 0.05);
        // The tank is dry: the simulator stops the engine.
        f.step(&feed(0.0, false, 1800.0, false), 0.05);
        assert!(f.starved && f.air_s == AIR_S);
        // The pilot selects the other tank, the windmilling engine relights.
        let mut t: f64 = 0.0;
        let mut loss = f.step(&feed(20.0, true, 1800.0, boost), 0.05);
        assert!(loss > 0.8, "{loss}");
        while f.starved && t < 30.0 {
            loss = f.step(&feed(20.0, true, 1800.0, boost), 0.05);
            t += 0.05;
        }
        assert!((t - clear_s).abs() < 0.15, "{boost}: {t}");
        assert_eq!(loss, 0.0);
    }
}

#[test]
fn no_tank_selected_reads_as_dry_and_bad_steps_do_nothing() {
    let mut f = FuelFeed::default();
    f.step(&feed(f64::NAN, true, 2400.0, false), 0.05);
    f.step(&feed(f64::NAN, false, 2000.0, false), 0.05);
    assert!(f.starved);
    let before = f;
    assert_eq!(f.step(&feed(5.0, true, 2400.0, false), 2.0), 0.0);
    assert_eq!(f, before);
}
