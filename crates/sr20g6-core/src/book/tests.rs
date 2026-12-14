use super::*;

fn near(a: f64, b: f64) -> bool {
    (a - b).abs() < 1e-8
}

#[test]
#[allow(clippy::needless_range_loop)]
fn book_test() {
    let mut count = 0;
    for (j, band) in CRUISE_BANDS.iter().enumerate() {
        let pa = 2000.0 * (j as f64 + 1.0);
        for i in -1..=band.last_step {
            let high = i < 0;
            for k in 0..3 {
                let target = if high {
                    band.high[k]
                } else {
                    band.normal[i as usize][k]
                };
                let c = cruise(
                    pa,
                    isa_c(pa) + (k as f64 - 1.0) * 30.0,
                    if high { 2700.0 } else { 2500.0 },
                    band.wot - if high { 0.0 } else { f64::from(i) * 1.1 },
                );
                assert!(
                    c.valid
                        && c.flow_valid
                        && near(c.power_pct, target.power_pct)
                        && near(c.ktas, target.ktas)
                        && near(c.gph, target.gph)
                );
                count += 1;
            }
        }
    }
    assert_eq!(count, 144);
    count = 0;
    for d in 0..3 {
        for j in 0..(if d == 0 { 8 } else { 6 }) {
            let pa = f64::from(j) * 2000.0;
            let temp = [-20.0, 0.0, 20.0, 40.0, 50.0, isa_c(pa)];
            let band = &CLIMB_BANDS[d][j as usize];
            for w in 0..2 {
                for k in 0..6 {
                    let c = climb(
                        pa,
                        temp[k],
                        if w == 0 { 2600.0 } else { 3150.0 },
                        d as f64 * 50.0,
                    );
                    assert!(c.valid && near(c.kias, band.kias) && near(c.fpm, band.fpm[w][k]));
                    count += 1;
                }
            }
        }
    }
    assert_eq!(count, 240);
    let gph = [20.0, 18.0, 16.0, 15.0, 13.0];
    for (j, g) in gph.iter().enumerate() {
        assert!(near(max_power_gph(4000.0 * j as f64), *g));
    }

    // Hand-computed independent samples, including interpolated WOT and
    // a split across pressure altitude, MAP and temperature together.
    let isa = cruise(8000.0, -0.84, 2696.0, 21.6);
    assert!(isa.valid && near(isa.power_pct, 72.0) && near(isa.ktas, 152.0) && near(isa.gph, 11.9));
    let wot = cruise(3000.0, 9.06, 2705.0, 26.15);
    assert!(
        wot.valid && near(wot.power_pct, 87.0) && near(wot.ktas, 155.5) && near(wot.gph, 15.35)
    );
    let mid = cruise(3000.0, -5.94, 2490.0, 24.5);
    assert!(
        mid.valid
            && near(
                mid.power_pct,
                (81.0 + 77.0 + 77.0 + 73.0 + 76.0 + 72.0 + 71.0 + 67.0) / 8.0
            )
    );
    assert!(near(
        mid.ktas,
        (145.0 + 148.0 + 142.0 + 144.0 + 144.0 + 146.0 + 140.0 + 142.0) / 8.0
    ));
    assert!(!mid.flow_valid && mid.gph == 0.0); // crosses the 75% mixture boundary
    let econ = cruise(3000.0, -5.94, 2500.0, 21.2);
    assert!(
        econ.flow_valid
            && near(
                econ.gph,
                (12.5 + 10.9 + 11.7 + 10.3 + 11.4 + 9.9 + 10.6 + 9.3) / 8.0
            )
    );
    assert!(!cruise(6000.0, 3.12, 2700.0, 23.4 - 0.2).valid);
    assert!(!cruise(6000.0, 18.12, 2700.0, 23.4).flow_valid);
    let enroute = climb(1000.0, 13.02, 2875.0, 0.0);
    assert!(enroute.valid && near(enroute.kias, 96.5) && near(enroute.fpm, 950.0));
    assert!(near(climb(10000.0, 45.0, 3150.0, 100.0).fpm, -90.0));
    assert!(near(climb(0.0, 15.0, 3150.0, 50.0).fpm, 781.0));
    assert!(near(max_power_gph(10000.0), 15.5));

    let nan = f64::NAN;
    assert!(!cruise(1999.0, 15.0, 2500.0, 23.8).valid);
    assert!(!cruise(14001.0, -13.0, 2500.0, 16.0).valid);
    assert!(!cruise(6000.0, 34.0, 2500.0, 20.1).valid);
    assert!(!cruise(4000.0, 7.0, 2600.0, 25.2).valid);
    assert!(!cruise(4000.0, 7.0, 2700.0, 24.1).valid);
    assert!(!cruise(5000.0, 5.0, 2500.0, 16.6).valid); // missing 7th MAP step at 6000 ft
    assert!(!cruise(2000.0, 11.0, 2500.0, nan).valid);
    assert!(!cruise(nan, 11.0, 2500.0, 20.5).valid);
    assert!(!climb(5000.0, 5.0, 2599.0, 0.0).valid);
    assert!(!climb(5000.0, 5.0, 3151.0, 0.0).valid);
    assert!(!climb(5000.0, 5.0, 3000.0, 75.0).valid);
    assert!(!climb(12000.0, -9.0, 3000.0, 50.0).valid);
    assert!(!climb(5000.0, -21.0, 3000.0, 0.0).valid);
    assert!(!climb(5000.0, nan, 3000.0, 0.0).valid);
    assert!(!climb(5000.0, 5.0, 3000.0, nan).valid);
    assert!(
        max_power_gph(-1.0) == 0.0 && max_power_gph(16001.0) == 0.0 && max_power_gph(nan) == 0.0
    );
}
