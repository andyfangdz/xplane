//! The standby module against a simulator in memory.
use super::*;
use crate::{electrics, runtime::testing, sim::fake::FakeSim};
use sr20g6_core::elec::Breaker;
use std::rc::Rc;

struct Rig {
    rt: Runtime,
    sim: Rc<FakeSim>,
    board: Board,
    commands: Commands,
}

impl Rig {
    /// Both batteries on, parked, the network bound.
    fn new() -> Self {
        let (mut rt, sim) = testing::runtime();
        rt.flight.enabled = 1.0;
        rt.flight.active = 1.0;
        rt.flight.matched = 1.0;
        rt.flight.oat = 15.0;
        let mut board = Board::default();
        let mut commands = Commands::default();
        electrics::start(&mut rt, &mut board, &mut commands);
        assert!(rt.electrics.bound && rt.standby.bound);
        sim.set_float(rt.electrics.capacity.name, 0, 240.0);
        sim.with(rt.electrics.charge.name, |v| {
            v.f[0] = 240.0;
            v.f[1] = 240.0;
        });
        let switches = rt.electrics.switches.name;
        sim.set_int(switches, 0, 1);
        sim.set_int(switches, 1, 1);
        sim.with(rt.electrics.buses.name, |v| {
            v.f[0] = 24.0;
            v.f[1] = 23.3;
            v.f[2] = 24.0;
        });
        sim.set_int(rt.refs.on_ground.name, 0, 1);
        Self {
            rt,
            sim,
            board,
            commands,
        }
    }

    fn run(&mut self, seconds: f64) {
        let mut t = 0.0;
        while t < seconds - 1e-9 {
            electrics::step(&mut self.rt, 0.1);
            t += 0.1;
        }
    }

    fn flag(&self, name: &str) -> i32 {
        self.sim.value(&format!("sim/operation/failures/{name}")).i[0]
    }

    fn dark(&self) -> bool {
        ["rel_ss_ahz", "rel_ss_alt", "rel_ss_asi"]
            .iter()
            .all(|f| self.flag(f) == 6)
    }

    fn lit(&self) -> bool {
        ["rel_ss_ahz", "rel_ss_alt", "rel_ss_asi"]
            .iter()
            .all(|f| self.flag(f) == 0)
    }

    fn read(&self, key: &str) -> f64 {
        self.board.read(&self.rt, key).expect(key)
    }

    fn press(&mut self, key: &str) {
        let action = self.commands.action(key).expect(key);
        crate::commands::dispatch(&mut self.rt, action);
    }

    fn airborne(&mut self, kt: f32) {
        self.sim.set_int(self.rt.refs.on_ground.name, 0, 0);
        let name = self.rt.standby.airspeed.name;
        self.sim.set_float(name, 0, kt);
    }
}

#[test]
fn controls_follow_power_and_keep_local_pressure_separate() {
    let mut r = Rig::new();
    r.run(0.5);
    let ref_name = r.rt.standby.glass.baro.name;
    r.sim.set_float(ref_name, 0, 29.92);
    r.sim.with(ref_name, |v| v.writable = true);
    r.sim.pressed.borrow_mut().clear();
    r.press("standby_right");
    r.press("standby_left");
    assert_eq!(
        &*r.sim.pressed.borrow(),
        &[
            "sim/instruments/barometer_stby_up",
            "sim/instruments/barometer_stby_down"
        ]
    );
    assert_eq!(r.read("standby_detent"), 0.);
    assert_eq!(r.read("standby_barometer_adjusting"), 1.);
    r.run(2.1);
    assert_eq!(r.read("standby_barometer_adjusting"), 0.);
    r.sim.set_float(ref_name, 0, 31.);
    r.press("standby_right");
    assert_eq!(r.sim.pressed.borrow().len(), 2);
    r.press("standby_push");
    r.rt.standby.knob.release();
    r.press("standby_left");
    assert!(r.rt.standby.knob.bias < 0.);
    r.press("standby_push");
    assert_eq!(r.rt.standby.knob.page, knob::Page::Flight);
    r.press("standby_push");
    r.run(2.1);
    assert_eq!(r.rt.standby.knob.page, knob::Page::Menu);
    r.press("standby_right");
    r.press("standby_push");
    r.press("standby_right");
    assert_eq!(r.read("standby_mbar"), 0.);
    r.press("standby_push");
    assert_eq!(r.read("standby_mbar"), 1.);
    r.run(10.2);
    assert_eq!(r.rt.standby.knob.page, knob::Page::Flight);
    r.sim.set_float(ref_name, 0, 29.92);
    r.press("standby_right");
    let value = r.sim.value(ref_name).f[0] * knob::HPA_PER_INHG;
    assert!((value - 1014.).abs() < 0.01);
    assert_eq!(r.sim.pressed.borrow().len(), 2);
}

#[test]
fn switching_off_selecting_on_and_returning_power() {
    for stay in [false, true] {
        let mut r = Rig::new();
        r.run(0.5);
        electrics::toggle(&mut r.rt, Breaker::StbyA as i32);
        electrics::toggle(&mut r.rt, Breaker::StbyB as i32);
        r.run(1.);
        assert_eq!(r.rt.standby.knob.page, knob::Page::Shutdown);
        assert_eq!(r.rt.standby.knob.cursor, 1);
        if stay {
            r.press("standby_left");
            assert_eq!(r.rt.standby.knob.cursor, 0);
        }
        r.press("standby_push");
        r.run(0.2);
        assert_eq!(r.lit(), stay);
        assert_eq!(r.read("standby_on_battery"), num(stay));
        assert_eq!(r.rt.standby.knob.page, knob::Page::Flight);
        if !stay {
            r.press("standby_left");
            r.press("standby_push");
            assert_eq!(r.read("standby_detent"), 0.);
            assert_eq!(r.rt.standby.knob.page, knob::Page::Flight);
        }
        electrics::toggle(&mut r.rt, Breaker::StbyA as i32);
        r.run(6.);
        assert!(r.lit());
        assert_eq!(r.read("standby_mode"), 2.);
    }
}

#[test]
fn separate_attitude_and_pressure_sources_with_lost_heading_link() {
    let mut r = Rig::new();
    r.run(0.5);
    r.rt.eis.last_baro = 29.92;
    r.sim.set_float(r.rt.standby.glass.baro.name, 0, 29.92);
    r.sim
        .set_float("sim/cockpit2/gauges/indicators/altitude_ft_stby", 0, 1000.);
    r.sim.set_float("sim/flightmodel/position/theta", 0, 7.);
    r.sim.set_float("sim/flightmodel/position/phi", 0, -12.);
    r.airborne(110.);
    let reading = glass::read(&r.rt);
    assert!(reading.sync && reading.heading.is_some());
    r.sim.set_int("sim/operation/failures/rel_g_arthorz", 0, 6);
    r.sim.set_int("sim/operation/failures/rel_adc_comp", 0, 6);
    let reading = glass::read(&r.rt);
    assert_eq!(reading.heading, None);
    assert_eq!(reading.attitude, Some([7., -12., 0.]));
    assert_eq!(reading.alt, Some(1000.));
    assert_eq!(reading.ias, Some(110.));
    r.sim.set_int("sim/operation/failures/rel_ss_alt", 0, 6);
    r.sim.set_float("sim/flightmodel/position/R", 0, 301.);
    let reading = glass::read(&r.rt);
    assert_eq!(reading.attitude, None);
    assert_eq!(reading.alt, None);
    assert_eq!(reading.ias, Some(110.));
}

#[test]
fn runs_from_either_feed_then_its_own_battery() {
    let mut r = Rig::new();
    r.run(0.5);
    assert!(r.lit() && r.read("standby_mode") == 2.0 && r.read("standby_showing") == 1.0);
    r.airborne(120.0);
    electrics::toggle(&mut r.rt, Breaker::StbyA as i32);
    r.run(0.5);
    assert!(r.lit() && r.read("standby_on_battery") == 0.0);
    electrics::toggle(&mut r.rt, Breaker::StbyB as i32);
    r.run(0.5);
    assert!(r.lit() && r.read("standby_on_battery") == 1.0 && r.read("standby_mode") == 3.0);

    // A shortened battery for a card: two minutes, then dark.
    assert!(r.board.write(&mut r.rt, "standby_capacity_min", 2.0));
    assert!(r.read("standby_capacity_min") == 2.0);
    r.run(100.0);
    assert!(r.lit() && r.read("standby_low_battery") == 1.0);
    r.run(25.0);
    assert!(r.dark() && r.read("standby_mode") == 0.0);
    assert!(r.rt.electrics.standby_min == 0.0);
    // Nonsense capacities are ignored.
    assert!(r.board.write(&mut r.rt, "standby_capacity_min", 0.0));
    assert!(r.read("standby_capacity_min") == 2.0);

    // Power back: self test, then running and charging.
    electrics::toggle(&mut r.rt, Breaker::StbyB as i32);
    r.run(1.0);
    assert!(r.dark() && r.read("standby_mode") == 1.0);
    r.run(5.0);
    assert!(r.lit() && r.read("standby_mode") == 2.0 && r.read("standby_charge_pct") > 0.0);
}

#[test]
fn independent_of_the_garmin_air_data_and_attitude() {
    let mut r = Rig::new();
    r.run(0.5);
    for f in ["rel_g_arthorz", "rel_adc_comp", "rel_g_pfd", "rel_g_gia1"] {
        r.sim.set_int(&format!("sim/operation/failures/{f}"), 0, 6);
    }
    r.run(1.0);
    assert!(r.lit());
    // Pulling both ADAHRS breakers leaves the standby untouched too.
    for f in ["rel_g_arthorz", "rel_adc_comp", "rel_g_pfd", "rel_g_gia1"] {
        r.sim.set_int(&format!("sim/operation/failures/{f}"), 0, 0);
    }
    electrics::toggle(&mut r.rt, Breaker::Adahrs1 as i32);
    electrics::toggle(&mut r.rt, Breaker::Adahrs2 as i32);
    r.run(0.5);
    assert!(r.flag("rel_g_arthorz") == 6 && r.lit());
}

#[test]
fn its_own_failure_and_the_ground_shutdown() {
    let mut r = Rig::new();
    r.run(0.5);
    r.press("standby_fail");
    r.run(0.2);
    assert!(r.dark() && r.read("standby_failed") == 1.0);
    r.press("standby_fail");
    r.run(0.2);
    assert!(r.lit());
    r.press("standby_fail");
    r.press("cb_reset");
    r.run(0.2);
    assert!(r.lit() && r.read("standby_failed") == 0.0);

    // Parked, both feeds out: sixty seconds of countdown, then off.
    electrics::toggle(&mut r.rt, Breaker::StbyA as i32);
    electrics::toggle(&mut r.rt, Breaker::StbyB as i32);
    r.run(30.0);
    assert!(r.lit() && r.read("standby_mode") == 4.0);
    r.press("standby_keep_on");
    r.run(60.0);
    assert!(r.lit() && r.read("standby_mode") == 3.0);
    r.press("standby_power_off");
    r.run(0.2);
    assert!(r.dark() && r.read("standby_mode") == 0.0);
}

#[test]
fn a_pause_hands_the_flags_back_and_keeps_the_battery() {
    let mut r = Rig::new();
    r.run(0.5);
    r.press("standby_fail");
    r.run(0.2);
    assert!(r.dark());
    r.sim.set_int(r.rt.refs.paused.name, 0, 1);
    r.run(0.2);
    assert!(r.lit() && r.rt.standby.model.failed);
    r.sim.set_int(r.rt.refs.paused.name, 0, 0);
    r.run(0.2);
    assert!(r.dark());
    // Someone else's failure is never cleared.
    r.press("standby_fail");
    r.run(0.2);
    r.sim.set_int("sim/operation/failures/rel_ss_ahz", 0, 6);
    r.run(0.2);
    assert!(r.flag("rel_ss_ahz") == 6 && r.flag("rel_ss_alt") == 0);
}
