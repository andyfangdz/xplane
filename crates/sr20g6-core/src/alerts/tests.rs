use super::Alerts;

#[test]
fn main() {
    let mut a = Alerts::default();
    let sample = |a: &mut Alerts,
                  temp: f64,
                  kias: f64,
                  flap: f64,
                  crank: f64,
                  brake: f64,
                  heat: bool,
                  online: bool| {
        a.update(
            1.0, online, heat, false, temp, kias, flap, crank, true, 20.0, brake, 51.0,
        );
    };
    for _ in 0..15 {
        sample(&mut a, 5.0, 115.0, 100.0, 15.0, 269.0, false, true);
    }
    assert!(a.required == 0.0 && a.overspeed == 0.0 && a.starter == 0.0 && a.brake == 0.0);
    for _ in 0..4 {
        sample(&mut a, 4.0, 116.0, 100.0, 16.0, 280.0, false, true);
    }
    assert!(a.overspeed == 0.0 && a.brake == 0.0 && a.starter == 2.0);
    sample(&mut a, 4.0, 116.0, 100.0, 30.0, 293.0, false, true);
    assert!(a.overspeed == 2.0 && a.brake == 2.0 && a.starter == 2.0);
    for _ in 0..10 {
        sample(&mut a, 4.0, 156.0, 50.0, 31.0, 294.0, false, true);
    }
    assert!(a.required == 2.0 && a.overspeed == 2.0 && a.brake == 3.0 && a.starter == 3.0);
    assert!(a.co == 3.0 && a.oil == 3.0 && a.park == 2.0);
    sample(&mut a, 4.0, 155.0, 50.0, 0.0, 200.0, true, true);
    assert!(a.required == 0.0 && a.overspeed == 0.0 && a.heat == 2.0 && a.brake == 0.0);
    sample(&mut a, 4.0, 160.0, 50.0, 31.0, 294.0, true, false);
    assert!(
        a.heat == 0.0
            && a.brake == 0.0
            && a.co == 0.0
            && a.oil == 0.0
            && a.park == 0.0
            && a.starter == 0.0
    );
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.0, 0.0, true);
    assert!(a.brake_f == 60.0);
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.2, 0.2, true);
    assert!(a.brake_f > 60.0);
    let f = a.brake_f;
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.2, 0.2, false);
    assert!(a.brake_f < f && a.brake_f > 60.0);
}
