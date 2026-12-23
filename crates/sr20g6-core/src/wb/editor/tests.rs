use super::*;
use crate::wb::model::{glide_kias, maneuver_kias};

#[test]
fn main() {
    // POH 3-8, 3-16, 4-3 anchors and interior points. The two curves
    // have different lower limits and maneuvering has a 2700 lb knot.
    const _: () = assert!(glide_kias(2600.0) == 92.0 && glide_kias(3150.0) == 100.0);
    const _: () = assert!(glide_kias(2875.0) == 96.0);
    const _: () = assert!(maneuver_kias(2300.0) == 114.0 && maneuver_kias(2700.0) == 123.0);
    const _: () = assert!(maneuver_kias(3150.0) == 133.0);
    const _: () = assert!(maneuver_kias(2500.0) == 118.5 && maneuver_kias(2925.0) == 128.0);
    assert!(glide_kias(2599.9).is_nan() && glide_kias(3150.1).is_nan());
    assert!(maneuver_kias(2299.9).is_nan() && maneuver_kias(3150.1).is_nan());
    assert!(glide_kias(MISSING).is_nan() && maneuver_kias(MISSING).is_nan());

    let mut sim = Measured {
        front_lb: 400.0,
        rear_lb: 230.0,
        baggage_lb: 0.0,
        tanks_gal: 56.0,
        totalizer_gal: 56.0,
        gross_lb: 3150.0,
        offset_m: (146.1192126984 - 141.68) * 0.0254,
    };
    let mut plan = Plan::default();
    let mut c = compare(&sim, &plan, MISSING);
    assert!(!c.complete() && !c.payload.available() && c.fuel.available());
    plan.import(400.0, 230.0, 0.0);
    c = compare(&sim, &plan, MISSING);
    assert!(c.complete() && !c.mismatch());
    assert!(c.payload.planned == 630.0 && c.gross.actual == 3150.0);
    assert!((c.station.planned - 146.1192126984).abs() < 1e-8);
    // A seat swap between rows can preserve total payload and fuel.
    plan.load[0] -= 10.0;
    plan.load[2] += 10.0;
    c = compare(&sim, &plan, MISSING);
    assert!(c.mismatch() && c.front.differs() && c.rear.differs());
    assert!(!c.payload.differs() && !c.gross.differs() && c.station.differs());
    assert!(plan.load[2] == 10.0 && plan.original[1] == 230.0);
    plan.load[0] += 10.0;
    plan.load[2] -= 10.0;
    // Refueling a physical tank need not change the live totalizer.
    sim.totalizer_gal = 26.0;
    c = compare(&sim, &plan, MISSING);
    assert!(c.mismatch() && c.totalizer.differs() && c.fuel.differs());
    assert!(c.gross.planned == 2970.0 && c.gross.differs() && c.station.differs());
    c = compare(&sim, &plan, 56.0);
    assert!(c.mismatch() && c.totalizer.differs() && !c.fuel.differs());
    assert!(c.gross.planned == 3150.0 && sim.totalizer_gal == 26.0);
    sim.totalizer_gal = MISSING;
    c = compare(&sim, &plan, MISSING);
    assert!(!c.complete() && !c.fuel.available() && !c.station.available());
    assert!(c.payload.available() && !c.payload.differs());
    sim.totalizer_gal = 56.0;
    sim.offset_m = MISSING;
    c = compare(&sim, &plan, MISSING);
    assert!(!c.complete() && !c.station.available() && c.gross.available());
    sim.offset_m = (146.12 - 141.68) * 0.0254;
    sim.gross_lb += 0.02;
    sim.front_lb += 0.02;
    sim.tanks_gal -= 0.002;
    assert!(!compare(&sim, &plan, MISSING).mismatch());
    sim.baggage_lb = 5.0;
    assert!(compare(&sim, &plan, MISSING).baggage.differs());

    // SR20FE_115/landing/evidence.json, destination. The simulator had
    // eight more gallons than the totalizer, with the same 200 lb pilot.
    const KG_TO_LB: f64 = 2.20462262;
    let flight = Measured {
        front_lb: 200.0,
        rear_lb: 0.0,
        baggage_lb: 0.0,
        tanks_gal: (48.069855 + 48.987976) * KG_TO_LB / 6.0,
        totalizer_gal: (76.203545 - 0.9184048) * KG_TO_LB / 6.0,
        gross_lb: 1178.4224 * KG_TO_LB,
        offset_m: 0.031215118,
    };
    plan.import(200.0, 0.0, 0.0);
    c = compare(&flight, &plan, MISSING);
    assert!(c.mismatch() && c.complete() && !c.payload.differs());
    assert!((c.fuel.planned - c.fuel.actual + 8.0).abs() < 0.001);
    assert!((c.gross.planned - c.gross.actual + 48.0).abs() < 0.01);
    assert!((c.station.planned - 142.68323).abs() < 0.001);
    assert!((c.station.actual - 142.909).abs() < 0.001);
}

#[test]
fn tabs_and_weight_entry_follow_the_sr20_trainer() {
    let mut plan = Plan::default();
    plan.import(0.0, 0.0, 0.0);
    let mut m = Editor::default();
    m.open(56.0, &plan, false, false);
    assert!(!m.key(3) && m.proposed - m.prior_fuel == -30.0);
    assert!(!m.key(10) && m.proposed == 56.0 && m.stage == 1);
    assert!(!m.key(3) && !m.key(11) && m.stage == 2);
    assert_eq!(m.current_fuel(56.0, 0.3), 25.7);
    assert!(!m.key(19) && m.field == 7);
    assert!(!m.key(16) && m.field == 5);
    assert!(!m.key(15) && m.field == 7);
    for (digits, field) in [("12", 6), ("63", 0), ("185", 1)] {
        for digit in digits.bytes() {
            assert!(!m.key(i32::from(digit - b'0') + 20));
        }
        assert!(!m.key(17) && m.field == field);
    }
    let i = m.inputs(56.0, 0.5, 10.0, 1.0, false);
    assert_eq!((i.taxi_lb, i.reserve_gal, i.load[0]), (12.0, 10.5, 185.0));
    let result = compute(&i);
    assert_eq!(result.ramp.lb - result.takeoff.lb, 12.0);
    assert_eq!(result.ramp.lb - result.current.lb, 3.0);
    assert!(m.key(11));
    let mut confirmed = m.plan;
    confirmed.import(180.0, 0.0, 30.0);
    assert_eq!((confirmed.taxi_lb, confirmed.reserve_lb), (12.0, 63.0));
    assert_eq!(plan.taxi_lb, TAXI_LB);
    assert_eq!(plan.reserve_lb, 0.0);
}

#[test]
fn pound_fields_are_whole_bounded_and_reversible() {
    let mut plan = Plan::default();
    plan.import(100.0, 0.0, 0.0);
    let mut m = Editor::default();
    m.open(25.0, &plan, true, true);
    assert!(!m.key(19));
    for field in [7, 6] {
        assert_eq!(m.field, field);
        let start = *m.value();
        assert!(!m.key(30) && !m.editing);
        for code in [23, 23, 26, 29, 13] {
            assert!(!m.key(code));
        }
        assert_eq!(*m.value(), 336.0);
        assert!(!m.key(31) && *m.value() == 33.0);
        assert!(!m.key(18) && *m.value() == start);
        assert!(!m.key(20) && !m.key(14) && *m.value() == 0.0);
        assert!(!m.key(15));
    }
    assert_eq!(m.plan, plan);
}
