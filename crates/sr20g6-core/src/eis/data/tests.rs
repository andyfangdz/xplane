use super::*;

#[test]
fn main() {
    let f = fuel(26.0, 3.4, 14.6, 168.0);
    assert!(f.used == 3.4 && f.remaining == 22.6);
    assert!(
        (f.hours * 60.0).round() == 93.0
            && f.range.round() == 260.0
            && (f.economy * 10.0).round() == 115.0
    );
    assert!(fuel(56.0, 0.0, 9.0, 0.0).economy == 0.0 && fuel(56.0, 0.0, 9.0, 0.0).range == 0.0);
    assert!(fuel(20.0, 21.0, 10.0, 120.0).remaining == 0.0);
    assert!(fuel(26.0, 0.0, 0.0, 0.0).hours.is_nan() && fuel(26.0, 0.0, -1.0, 10.0).range.is_nan());
    assert!(
        fuel(26.0, 4.0, f64::NAN, 12.0).remaining == 22.0
            && fuel(26.0, 4.0, f64::NAN, 12.0).economy.is_nan()
    );
    assert!(
        fuel(26.0, 4.0, 10.0, f64::NAN).range.is_nan()
            && fuel(26.0, 4.0, 10.0, f64::NAN).hours == 2.2
    );
    assert!(
        fuel(f64::NAN, 4.0, 10.0, 120.0).range.is_nan()
            && fuel(f64::NAN, 4.0, 10.0, 120.0).economy == 12.0
    );
    assert!(
        fuel(56.0, f64::NAN, 10.0, 150.0).used.is_nan()
            && fuel(56.0, -1.0, 10.0, 150.0).remaining.is_nan()
    );
    for altitude in [-1100.0, 0.0, 3000.0, 6000.0, 11000.0, 17500.0] {
        let isa = 15.0 - 0.0065 * 0.3048 * altitude;
        assert!((air(altitude, isa).density_ft - altitude).abs() < 1.0e-6);
        assert!((air(altitude, isa + 10.0).isa_delta - 10.0).abs() < 1.0e-6);
        assert!(air(altitude, isa - 10.0).density_ft < altitude - 1000.0);
    }
    assert!(air(f64::NAN, 15.0).density_ft.is_nan() && air(0.0, -275.0).density_ft.is_nan());
}
