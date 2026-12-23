//! The electrical adapter against a deterministic simulator in memory.
use super::*;
use crate::{runtime::testing, sim::fake::FakeSim};
use std::rc::Rc;

const FAILURES: &str = "sim/operation/failures/";

struct Rig {
    rt: Runtime,
    sim: Rc<FakeSim>,
    board: Board,
}

impl Rig {
    fn new() -> Self {
        let (mut rt, sim) = testing::runtime();
        rt.flight.enabled = 1.0;
        rt.flight.active = 1.0;
        rt.flight.matched = 1.0;
        rt.flight.running = 0.0;
        rt.flight.rpm = 0.0;
        rt.flight.oat = 15.0;
        rt.flight.fuel_gal = [10.0, 10.0];
        Self {
            rt,
            sim,
            board: Board::default(),
        }
    }

    fn failure(&self, name: &str) -> crate::sim::fake::Value {
        self.sim.value(&format!("{FAILURES}{name}"))
    }

    fn flag(&self, name: &str) -> i32 {
        self.failure(name).i[0]
    }

    fn set_flag(&self, name: &str, value: i32) {
        self.sim.set_int(&format!("{FAILURES}{name}"), 0, value);
    }

    fn step(&mut self, dt: f64) {
        step(&mut self.rt, dt);
    }

    fn run(&mut self, seconds: f64, dt: f64) {
        let mut t = 0.0;
        while t < seconds - 1e-9 {
            self.step(dt);
            t += dt;
        }
    }

    fn press(&mut self, action: Action) {
        handle(&mut self.rt, action);
    }

    fn breaker(&mut self, breaker: Breaker) {
        self.press(Action::Breaker(breaker.index()));
    }

    fn check_sensors(&self, primary: i32, secondary: i32) {
        for flag in ["rel_g_arthorz", "rel_adc_comp"] {
            assert_eq!(self.flag(flag), primary, "{flag}");
            assert_eq!(self.flag(&format!("{flag}_2")), secondary, "{flag}_2");
        }
    }

    fn owned_count(&mut self) -> usize {
        let mut n = 0;
        self.rt.electrics.each_slave(|s| {
            if s.owned {
                n += 1;
            }
        });
        n
    }

    fn set_i(&self, r: &Ref, index: usize, value: i32) {
        self.sim.set_int(r.name, index, value);
    }

    fn get_i(&self, r: &Ref, index: usize) -> i32 {
        self.sim.value(r.name).i[index]
    }

    fn engine(&mut self, on: bool) {
        self.rt.flight.running = num(on);
        self.rt.flight.rpm = if on { 2500.0 } else { 0.0 };
        let generators = self.rt.electrics.generators;
        self.set_i(&generators, 0, i32::from(on));
        self.set_i(&generators, 1, i32::from(on));
        // The simulator's own buses, as a probe session measured them.
        let switches = self.rt.electrics.switches;
        let main = self.get_i(&switches, 0) != 0 || on;
        let buses = self.rt.electrics.buses.name;
        let ess = main || self.get_i(&switches, 1) != 0;
        self.sim.with(buses, |v| {
            v.f[0] = if main {
                if on { 28.0 } else { 24.0 }
            } else {
                0.0
            };
            v.f[1] = if main {
                if on { 28.75 } else { 23.3 }
            } else {
                0.0
            };
            v.f[2] = if ess {
                if on { 28.05 } else { 24.0 }
            } else {
                0.0
            };
        });
    }

    fn e(&self) -> &State {
        &self.rt.electrics
    }

    fn label(&self) -> &'static str {
        source_label(&self.rt)
    }

    fn fed(&self, breaker: Breaker) -> bool {
        fed(&self.rt, breaker)
    }

    fn open(&self, breaker: Breaker) -> f64 {
        self.e().open[breaker.index()]
    }

    fn blocked(&self, breaker: Breaker) -> f64 {
        self.e().blocked[breaker.index()]
    }

    fn fuel_alerts(&mut self, left: f64, right: f64, remaining: f64) {
        fuel_alerts(&mut self.rt, left, right, remaining);
    }

    fn set_aircraft(&self, file: &str) {
        *self.sim.aircraft.borrow_mut() = file.to_owned();
    }
}

fn near(value: f64, low: f64, high: f64) -> bool {
    value >= low && value <= high
}

const BAT1: f64 = feed::BAT1 as f64;
const BAT2: f64 = feed::BAT2 as f64;

fn gps_rig() -> Rig {
    let mut r = Rig::new();
    start(&mut r.rt, &mut r.board, &mut Commands::default());
    assert!(r.rt.eis.gps1.bind(&*r.sim) && r.rt.eis.gps2.bind(&*r.sim));
    r.sim.set_float(r.e().capacity.name, 0, 240.);
    for i in 0..2 {
        r.sim.set_float(r.e().charge.name, i, 240.);
        r.set_i(&r.e().switches, i, 1);
    }
    r.engine(true);
    r.run(2., 0.02);
    assert!(r.fed(Breaker::Gia1) && r.fed(Breaker::Gia2));
    r
}

#[test]
fn gps_loss_uses_the_shared_solution_and_recovers_on_either_receiver() {
    use Fault::{Gps1, Gps2};
    for (first, second) in [(Gps1, Gps2), (Gps2, Gps1)] {
        let mut r = gps_rig();
        let a = Action::Fault(first as usize);
        let b = Action::Fault(second as usize);
        r.press(a);
        r.step(0.02);
        assert_eq!(r.failure("rel_gps").writes, 0);
        r.press(b);
        r.step(0.02);
        assert!(r.e().gps_loss.owned && r.flag("rel_gps") == 6);
        release(&mut r.rt);
        assert_eq!(r.flag("rel_gps"), 0);
        r.step(0.02);
        assert_eq!(r.flag("rel_gps"), 6);
        r.press(a);
        r.step(0.02);
        assert_eq!(r.flag("rel_gps"), 0);
        let cb = if first == Gps1 {
            Breaker::Gia1
        } else {
            Breaker::Gia2
        };
        r.breaker(cb);
        r.step(0.02);
        assert_eq!(r.flag("rel_gps"), 6);
        r.breaker(cb);
        r.step(0.02);
        assert_eq!(r.flag("rel_gps"), 0);
        r.press(a);
        r.step(0.02);
        reset(&mut r.rt);
        assert_eq!(r.flag("rel_gps"), 0);
        assert_eq!(r.e().fault, [0.0; FAULT_COUNT]);
        assert_eq!(r.failure("rel_gps2").writes, 0);
    }
}

#[test]
fn gps_practice_leaves_schedules_external_faults_and_manual_repairs_alone() {
    let mut r = gps_rig();
    for foreign in 1..=6 {
        r.set_flag("rel_gps", foreign);
        r.press(Action::Fault(Fault::Gps2 as usize));
        r.press(Action::Fault(Fault::Gps1 as usize));
        r.step(0.02);
        assert!(!r.e().gps_loss.owned && r.e().gps_loss.held);
        reset(&mut r.rt);
        assert_eq!(r.flag("rel_gps"), foreign);
    }
    r.set_flag("rel_gps", 0);
    r.set_flag("rel_gps2", 6);
    r.press(Action::Fault(Fault::Gps1 as usize));
    r.step(0.02);
    assert!(r.e().gps_loss.owned && r.flag("rel_gps") == 6);
    r.set_flag("rel_gps", 0);
    r.step(0.02);
    assert!(r.e().gps_loss.held && !r.e().gps_loss.owned);
    r.step(0.02);
    assert_eq!(r.flag("rel_gps"), 0);
    clear(&mut r.rt);
    assert_eq!(r.flag("rel_gps2"), 6);
}

#[test]
fn trim_draw_ends_with_motion_even_if_the_switch_is_held() {
    let mut r = Rig::new();
    start(&mut r.rt, &mut r.board, &mut Commands::default());
    r.sim.set_float(r.e().capacity.name, 0, 240.);
    r.sim.set_float(r.e().charge.name, 0, 240.);
    r.set_i(&r.e().switches, 0, 1);
    r.set_i(&r.e().switches, 1, 1);
    r.engine(true);
    r.run(2., 0.02);
    for (sensor, cb) in [
        (r.e().pitch_trim.name, Breaker::PitchTrim),
        (r.e().roll_trim.name, Breaker::RollTrim),
    ] {
        for sign in [1., -1.] {
            for n in 1..=8 {
                r.sim.set_float(sensor, 0, sign * 0.0005 * n as f32);
                r.step(0.005);
                assert!(
                    r.e().model.amps[cb.index()] > 0.7,
                    "{cb:?} sample {n} on {}",
                    r.label()
                );
            }
            r.step(0.005);
            assert_eq!(r.e().model.amps[cb.index()], 0.);
        }
        r.breaker(cb);
        r.sim.set_float(sensor, 0, 0.02);
        r.step(0.01);
        assert_eq!(r.e().model.amps[cb.index()], 0.);
        r.breaker(cb);
        r.step(0.01);
        assert_eq!(r.e().model.amps[cb.index()], 0.);
    }
}

#[test]
fn standby_panes_revert_on_field_disable_but_stay_dark_without_power() {
    let mut r = Rig::new();
    start(&mut r.rt, &mut r.board, &mut Commands::default());
    r.rt.standby.glass.device = true;
    r.rt.standby.glass.available = true;
    r.rt.standby.bound = true;
    assert_eq!(r.board.read(&r.rt, "standby_device"), Some(1.));
    r.rt.flight.enabled = 0.;
    clear(&mut r.rt);
    assert_eq!(r.board.read(&r.rt, "standby_device"), Some(0.));
    r.rt.flight.enabled = 1.;
    assert_eq!(r.board.read(&r.rt, "standby_device"), Some(1.));
    r.rt.standby.glass.available = false;
    assert_eq!(r.board.read(&r.rt, "standby_device"), Some(0.));
}

#[test]
fn convenience_branch_operates_with_the_bus_masters_off() {
    let mut r = Rig::new();
    let mut commands = Commands::default();
    start(&mut r.rt, &mut r.board, &mut commands);
    r.sim.set_float(r.e().capacity.name, 0, 240.);
    r.sim.set_float(r.e().charge.name, 0, 240.);
    assert!(r.rt.study.doors.bind(&*r.sim));
    let doors = r.rt.study.doors.name;
    r.step(0.1);
    assert!(r.fed(Breaker::ConvLights));
    assert_eq!(r.board.read(&r.rt, "cabin_light_mode"), Some(1.));
    assert_eq!(r.board.read(&r.rt, "dome_lit"), Some(0.));
    r.sim.set_float(doors, 1, 1.);
    r.step(0.1);
    assert_eq!(r.board.read(&r.rt, "dome_lit"), Some(1.));
    assert_eq!(r.board.read(&r.rt, "steps_lit"), Some(1.));
    assert!(r.board.read(&r.rt, "cb_conv_lights_amps").unwrap() > 0.55);
    r.breaker(Breaker::ConvLights);
    r.step(0.1);
    assert_eq!(r.board.read(&r.rt, "dome_lit"), Some(0.));
    assert_eq!(r.board.read(&r.rt, "cb_conv_lights_amps"), Some(0.));
    r.breaker(Breaker::ConvLights);
    r.sim.set_float(doors, 1, 0.);
    r.sim.set_float(doors, 2, 1.);
    r.step(0.1);
    assert_eq!(r.board.read(&r.rt, "baggage_lit"), Some(1.));
    assert_eq!(r.board.read(&r.rt, "steps_lit"), Some(0.));
    r.press(commands.action("cabin_light_off").unwrap());
    r.step(0.1);
    assert_eq!(r.board.read(&r.rt, "baggage_lit"), Some(0.));
    r.press(commands.action("cabin_light_on").unwrap());
    r.step(0.1);
    assert_eq!(r.board.read(&r.rt, "dome_lit"), Some(1.));
    assert_eq!(r.board.read(&r.rt, "steps_lit"), Some(0.));
    r.press(Action::Short(Breaker::ConvLights.index()));
    r.run(2., 0.1);
    assert_eq!(r.board.read(&r.rt, "fuse_conv_open"), Some(1.));
    assert_eq!(r.board.read(&r.rt, "dome_lit"), Some(0.));
    assert_eq!(r.board.read(&r.rt, "baggage_lit"), Some(0.));
}

#[test]
fn network_drives_the_simulator_and_leaves_others_alone() {
    let mut r = Rig::new();
    let mut commands = Commands::default();
    start(&mut r.rt, &mut r.board, &mut commands);
    assert!(r.e().bound);
    let capacity = r.e().capacity;
    let charge = r.e().charge;
    let initial = r.e().initial;
    let switches = r.e().switches;
    let avionics = r.e().avionics;
    let pitot = r.e().pitot;
    let gia_a = r.e().gia_a;
    let paused = r.rt.refs.paused;
    let replay = r.rt.refs.replay;
    let on_ground = r.rt.refs.on_ground;
    let key_position = r.rt.refs.key_position;
    r.sim.set_float(capacity.name, 0, 240.0);
    r.sim.with(charge.name, |v| {
        v.f[0] = 240.0;
        v.f[1] = 240.0;
    });
    r.sim.set_float(initial.name, 0, 60.0);
    r.set_i(&on_ground, 0, 1);
    for name in [
        "cb_pump_open",
        "cb_nav_blocked",
        "cb_fuel_qty_open",
        "cb_mech_pump_open",
        "cb_flow_blocked",
        "electrics_ready",
        "m1_volts",
        "m2_amps",
        "ess_alert",
        "backup",
        "bat1_wh",
        "bat2_minutes",
        "pfd_powered",
        "mfd_powered",
        "fuse_conv_open",
        "fuse_alt2_amps",
        "source_mask",
        "bat2_available",
        "bat1_discharge_w",
        "alt1_alert",
        "fuel_imbalance",
        "bus_ess1_volts",
        "bus_avionics_amps",
        "cb_stby_a_amps",
        "short_pitot",
        "fault_alt1_volts",
        "fault_gps1",
        "fault_gps2",
        "ground_power",
        "alt2_amps",
        "bat1_charge_pct",
        "standby_device",
        "standby_draws",
        "standby_knob_page",
        "standby_cursor",
        "standby_detent",
        "standby_metric",
        "standby_mbar",
        "standby_barometer_adjusting",
        "audio_direct",
        "audio_selection_blocked",
    ] {
        assert!(r.board.has(name), "{name}");
    }
    assert_eq!(
        r.board.len(),
        4 * Breaker::COUNT
            + 2 * 2
            + FAULT_COUNT
            + 2 * Node::COUNT
            + 50
            + 2 * Fuse::COUNT
            + EQUIPMENT.len()
            + 2 // audio panel fail-safe selectors
            + 2
            + 8 // standby module state
            + 8 // standby panel and knob
            + 8 // selector, two timers, four lamp groups and halo level
    );
    assert_eq!(
        commands.entries.len(),
        2 * Breaker::COUNT + PART_COUNT + FAULT_COUNT + 2 + standby::COMMANDS.len() + 3
    );

    // Cold and dark. Nothing is claimed and the batteries are left alone.
    r.step(0.05);
    assert!(
        r.e().ready != 0.0
            && r.e().backup == 3.0
            && r.e().source_mask == 0.0
            && r.label() == "UNPOWERED"
    );
    assert!(
        r.e().volts == [0.0; 3] && r.owned_count() == 0 && r.sim.value(charge.name).writes == 0
    );
    assert!(
        near(r.e().reserve_wh[0], 263.9, 264.0)
            && r.e().reserve_wh[1] == 168.0
            && r.e().reserve_min[0] == -1.0
            && r.e().reserve_min[1] == -1.0
    );

    // BAT 2 alone: the essential buses, nothing else (POH 4-9, 7-56).
    r.set_i(&switches, 1, 1);
    r.engine(false);
    r.run(1.0, 0.05);
    assert!(r.e().backup == 2.0 && r.e().source_mask == BAT2 && r.label() == "BAT 2");
    assert!(
        near(r.e().volts[2], 23.0, 25.0)
            && r.e().volts[0] == 0.0
            && r.e().volts[1] == 0.0
            && r.e().available[1] != 0.0
            && r.e().available[0] == 0.0
    );
    assert!(
        near(r.e().reserve_min[1], 30.0, 32.0)
            && r.e().reserve_min[0] == -1.0
            && r.e().discharge_w[1] > 50.0
    );
    assert!(
        r.fed(Breaker::PfdA)
            && r.fed(Breaker::Adahrs1)
            && !r.fed(Breaker::MfdA)
            && !r.fed(Breaker::Nav)
            && !r.fed(Breaker::Adahrs2)
            && r.owned_count() == 2
    );
    r.check_sensors(0, 6);
    assert!(
        r.e().node_volts[Node::Ess1.index()] > 23.0
            && r.e().node_volts[Node::Main1.index()] == 0.0
            && r.e().relay[1] == 1.0
            && r.e().relay[0] == 0.0
    );

    // Power off completely. Do not leave the secondary unit failed.
    r.set_i(&switches, 1, 0);
    r.run(0.5, 0.05);
    r.check_sensors(0, 0);
    assert_eq!(r.owned_count(), 0);
    r.set_i(&switches, 1, 1);

    // Both batteries. BAT 1 carries the main buses.
    r.set_i(&switches, 0, 1);
    r.engine(false);
    r.run(1.0, 0.05);
    assert!(r.e().backup == 1.0 && r.e().source_mask == BAT1 + BAT2 && r.label() == "BAT 1 + 2");
    assert!(
        near(r.e().volts[0], 24.0, 26.0)
            && near(r.e().volts[0] - r.e().volts[1], 0.6, 0.85)
            && r.e().amps[2] < -3.0
    );
    assert!(
        near(r.e().reserve_min[0], 5.0, 240.0)
            && near(r.e().volts[2], 23.5, 25.0)
            && r.owned_count() == 0
    );
    assert!(
        r.e().battery_amps[0] == r.e().amps[2]
            && r.e().charge_pct[0] < 100.0
            && r.e().charge_pct[0] > 99.0
    );

    // Starter: heavy battery current. Its breaker stops the simulator's starter.
    let before = r.failure("rel_startr0").writes;
    r.set_i(&key_position, 0, 4);
    r.run(0.5, 0.05);
    assert!(
        near(r.e().starter_amps, 120.0, 260.0)
            && near(r.e().battery_volts[0], 15.0, 22.0)
            && r.flag("rel_startr0") == 0
    );
    r.breaker(Breaker::Starter);
    r.step(0.05);
    assert!(
        r.e().starter_amps == 0.0 && r.open(Breaker::Starter) == 1.0 && r.flag("rel_startr0") == 6
    );
    r.set_i(&key_position, 0, 0); // the claim goes with the key
    r.step(0.05);
    assert!(
        r.open(Breaker::Starter) == 1.0
            && r.flag("rel_startr0") == 0
            && r.failure("rel_startr0").writes == before + 2
    );
    r.breaker(Breaker::Starter);
    r.step(0.05);
    assert!(r.open(Breaker::Starter) == 0.0 && r.owned_count() == 0);

    // A flight that loads with the engine running spins up through both
    // cut-in speeds. A first solver once lost its way here and blew the
    // ALT 1 fuse. No fuse, breaker or failure flag may be touched.
    let flag0 = r.failure("rel_genera0").writes;
    let flag1 = r.failure("rel_genera1").writes;
    r.set_i(&avionics, 0, 1);
    r.engine(true);
    let mut t = 0.0;
    while t < 5.0 {
        r.rt.flight.rpm = if t < 1.5 {
            1.0 + 759.0 * t / 1.5
        } else {
            760.0
        };
        r.step(0.02);
        t += 0.02;
    }
    assert!(
        r.e().alternator_online[0] != 0.0
            && r.e().alternator_online[1] != 0.0
            && r.e().fuses_open == 0.0
            && r.e().open_count == 0.0
            && r.owned_count() == 0
    );
    assert!(
        r.failure("rel_genera0").writes == flag0
            && r.failure("rel_genera1").writes == flag1
            && r.e().model.unsolved == 0
    );
    assert!(
        near(r.e().volts[0], 27.2, 27.8)
            && near(r.e().volts[1], 28.2, 28.8)
            && alternator_state(&r.rt, 0) == "ONLINE"
    );
    // A blown MCU fuse is named, and the reset replaces it.
    r.rt.electrics.model.blown[Fuse::Alt1.index()] = true;
    r.run(1.0, 0.05);
    assert_eq!(r.board.read(&r.rt, "fuse_alt1_open"), Some(1.0));
    assert_eq!(r.board.read(&r.rt, "fuse_alt1_amps"), Some(0.0));
    assert_eq!(r.board.read(&r.rt, "fuse_alt2_open"), Some(0.0));
    assert_eq!(r.board.read(&r.rt, "pfd_powered"), Some(1.0));
    assert!(
        r.e().fuses_open == 1.0
            && alternator_state(&r.rt, 0) == "FUSE OPEN"
            && r.flag("rel_genera0") == 6
    );
    r.press(Action::ResetBreakers);
    r.run(1.0, 0.05);
    assert!(
        r.e().fuses_open == 0.0
            && r.e().alternator_online[0] != 0.0
            && r.flag("rel_genera0") == 0
            && r.owned_count() == 0
    );

    // Engine running: both alternators regulate (POH 7-55, AMM 24-30).
    r.rt.flight.rpm = 2500.0;
    r.run(5.0, 0.05);
    assert!(r.e().backup == 0.0 && r.e().source_mask == 3.0 && r.label() == "ALT 1 + 2");
    assert!(
        near(r.e().volts[0], 27.2, 27.8)
            && near(r.e().volts[1], 28.2, 28.8)
            && near(r.e().volts[1] - r.e().volts[2], 0.6, 0.85)
    );
    assert!(
        r.e().alternator_online[0] != 0.0
            && r.e().alternator_online[1] != 0.0
            && r.e().amps[0] > 2.0
            && r.e().amps[1] > 2.0
            && r.e().amps[2] >= 0.0
    );
    assert!(r.e().alert == [0.0; 3] && r.e().reserve_min[0] == -1.0 && r.owned_count() == 0);
    assert!(alternator_state(&r.rt, 0) == "ONLINE" && r.e().open_count == 0.0);
    // With every optional load off ALT 1 carries very little. Its bus is
    // healthy, so there is no caution (AMM 5-30).
    r.run(120.0, 1.0);
    assert!(
        r.e().amps[0] > 2.0
            && r.e().amps[0] < 6.0
            && near(r.e().amps[1], 8.0, 30.0)
            && r.e().alternator[0] == 0.0
            && r.e().alternator[1] == 0.0
            && r.e().battery_alert == 0.0
    );
    assert!(
        near(r.e().loads[0], 0.3, 4.0)
            && near(r.e().loads[1], 4.0, 20.0)
            && near(r.e().loads[2], 2.0, 6.0)
            && r.e().node_amps[Node::Avx.index()] > 1.0
    );

    // Every single-feed consumer follows its breaker and comes back.
    for c in 0..CONSUMER_COUNT {
        let consumer = r.e().consumers[c];
        let path = consumer.fault.path;
        let before = r.sim.value(path).writes;
        r.breaker(consumer.a);
        r.step(0.05);
        match consumer.b {
            None => {
                let fault = r.e().consumers[c].fault;
                let flag = r.sim.value(path);
                assert!(
                    r.open(consumer.a) == 1.0
                        && fault.owned
                        && flag.i[0] == 6
                        && flag.writes == before + 1
                        && r.blocked(consumer.a) == 0.0,
                    "{path}"
                );
            }
            Some(b) => {
                // The other feed carries it.
                assert!(
                    !r.e().consumers[c].fault.owned && r.sim.value(path).i[0] == 0,
                    "{path}"
                );
                r.breaker(b);
                r.step(0.05);
                assert!(
                    r.e().consumers[c].fault.owned
                        && r.sim.value(path).i[0] == 6
                        && r.e().open_count == 2.0,
                    "{path}"
                );
                r.breaker(b);
            }
        }
        r.breaker(consumer.a);
        r.step(0.05);
        let flag = r.sim.value(path);
        assert!(
            r.open(consumer.a) == 0.0
                && !r.e().consumers[c].fault.owned
                && flag.i[0] == 0
                && flag.writes == before + 2
                && r.e().open_count == 0.0,
            "{path}"
        );
        // A system needs every one of its breakers.
        for &cb in consumer.also {
            r.breaker(cb);
            r.step(0.05);
            assert!(r.sim.value(path).i[0] == 6, "{path} {cb:?}");
            r.breaker(cb);
            r.step(0.05);
            assert!(r.sim.value(path).i[0] == 0, "{path} {cb:?}");
        }
    }
    // Every breaker reaches the simulator or is listed as inert with its
    // reason, and the equipment list publishes every inert one.
    for cb in Breaker::ALL {
        let wired = r
            .e()
            .consumers
            .iter()
            .any(|c| c.breakers().any(|b| b == cb))
            || matches!(
                cb,
                Breaker::Alt1Field
                    | Breaker::Alt2Field
                    | Breaker::Bat2
                    | Breaker::Starter
                    | Breaker::Landing
                    | Breaker::ConvLights
                    | Breaker::StbyA
                    | Breaker::StbyB
                    | Breaker::EssPower
                    | Breaker::Avionics
                    | Breaker::Fan1
                    | Breaker::Fan2
            );
        let inert = INERT.iter().any(|(b, _)| *b == cb);
        assert!(wired != inert, "{cb:?}");
        if inert {
            assert!(EQUIPMENT.iter().any(|(_, b)| *b == cb), "{cb:?}");
        }
    }
    // A cooling fan out lights its display's fan advisory input.
    r.breaker(Breaker::Fan2);
    r.step(0.05);
    assert!(r.e().fan_fail == [1.0, 0.0] && r.board.read(&r.rt, "pfd_fan_powered") == Some(0.0));
    r.breaker(Breaker::Fan2);
    r.step(0.05);
    assert!(r.e().fan_fail == [0.0, 0.0] && r.board.read(&r.rt, "pfd_fan_powered") == Some(1.0));
    // The avionics switch and breaker remove the avionics bus only.
    r.breaker(Breaker::Avionics);
    r.step(0.05);
    assert!(r.flag("rel_xpndr") == 6 && r.flag("rel_dme") == 6 && r.flag("rel_com1") == 0);
    r.set_i(&avionics, 0, 0); // switch off: the simulator already has them dark
    r.step(0.05);
    assert!(r.flag("rel_xpndr") == 0 && r.owned_count() == 0);
    r.set_i(&avionics, 0, 1);
    r.breaker(Breaker::Avionics);
    r.step(0.05);
    assert!(r.flag("rel_xpndr") == 0 && r.fed(Breaker::Xpndr));

    // Someone else's failure states are never replaced or cleared.
    let pump = "rel_ele_fuepmp0";
    let pump_owned = |r: &Rig| r.e().consumers[4].fault.owned;
    assert_eq!(
        r.e().consumers[4].fault.path,
        "sim/operation/failures/rel_ele_fuepmp0"
    );
    for state in 1..=6 {
        r.set_flag(pump, state);
        let before = r.failure(pump).writes;
        r.breaker(Breaker::Pump);
        r.step(0.05);
        assert!(
            r.open(Breaker::Pump) == 1.0
                && r.blocked(Breaker::Pump) == 1.0
                && !pump_owned(&r)
                && r.flag(pump) == state
        );
        r.press(Action::ResetBreakers);
        r.step(0.05);
        assert!(
            r.open(Breaker::Pump) == 0.0
                && r.blocked(Breaker::Pump) == 0.0
                && r.flag(pump) == state
                && r.failure(pump).writes == before
        );
    }
    r.set_flag(pump, 0);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.flag(pump) == 6);
    r.set_flag(pump, 4); // A new instructor schedule must win.
    r.step(0.05);
    assert!(!pump_owned(&r) && r.blocked(Breaker::Pump) == 1.0 && r.flag(pump) == 4);
    r.set_flag(pump, 0);
    r.step(0.05);
    // Repaired: stay out until the breaker is reset.
    assert!(r.flag(pump) == 0 && r.blocked(Breaker::Pump) == 1.0);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.flag(pump) == 6 && pump_owned(&r));
    r.set_flag(pump, 0);
    r.set_i(&paused, 0, 1);
    release(&mut r.rt); // A repair between the last sample and pause must survive resume.
    assert!(r.e().ready == 0.0);
    r.set_i(&paused, 0, 0);
    r.step(0.05);
    assert!(r.open(Breaker::Pump) == 1.0 && r.blocked(Breaker::Pump) == 1.0 && r.flag(pump) == 0);
    r.press(Action::ResetBreakers);
    r.sim
        .with(&format!("{FAILURES}{pump}"), |v| v.writable = false);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.blocked(Breaker::Pump) == 1.0 && !pump_owned(&r) && r.flag(pump) == 0);
    r.sim
        .with(&format!("{FAILURES}{pump}"), |v| v.writable = true);
    r.press(Action::ResetBreakers);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.flag(pump) == 6);
    r.set_i(&paused, 0, 1);
    release(&mut r.rt);
    assert!(
        r.e().ready == 0.0 && !pump_owned(&r) && r.open(Breaker::Pump) == 1.0 && r.flag(pump) == 0
    );
    r.breaker(Breaker::Pump); // ignored while paused
    assert!(r.open(Breaker::Pump) == 1.0);
    r.set_i(&paused, 0, 0);
    r.step(0.05);
    assert!(pump_owned(&r) && r.flag(pump) == 6);
    // A rejected frame outside pause (a hitch over a second, a bad reading)
    // hands the flag back and keeps the network. One such frame used to
    // push a pulled breaker back in and refill the batteries.
    r.rt.electrics.model.battery[0].soc = 0.6;
    r.press(Action::Fault(Fault::Diode as usize));
    r.step(0.05);
    let before_skip = r.e().interruptions;
    r.rt.flight.active = 0.0;
    r.step(0.05);
    assert!(
        r.e().ready == 0.0
            && !pump_owned(&r)
            && r.flag(pump) == 0
            && r.e().interruptions == before_skip + 1.0
    );
    r.step(0.05);
    assert!(r.e().interruptions == before_skip + 1.0); // one stretch, however long
    r.rt.flight.active = 1.0;
    r.step(2.0);
    assert!(r.e().ready == 0.0 && r.e().interruptions == before_skip + 1.0);
    r.step(0.05);
    assert!(
        r.e().ready != 0.0
            && r.open(Breaker::Pump) == 1.0
            && pump_owned(&r)
            && r.flag(pump) == 6
            && r.e().fault[Fault::Diode as usize] == 1.0
    );
    assert!(near(r.e().model.battery[0].soc, 0.59, 0.61) && near(r.e().charge_pct[0], 59.0, 61.0));
    r.step(2.0);
    assert!(r.e().interruptions == before_skip + 2.0);
    r.press(Action::Fault(Fault::Diode as usize)); // ignored on a rejected frame
    r.step(0.05);
    assert!(r.e().ready != 0.0 && r.e().fault[Fault::Diode as usize] == 1.0);
    r.press(Action::Fault(Fault::Diode as usize));
    r.rt.electrics.model.battery[0].soc = 1.0;
    r.step(0.05);
    assert!(r.e().ready != 0.0 && r.e().fault[Fault::Diode as usize] == 0.0);
    r.set_i(&replay, 0, 1);
    release(&mut r.rt);
    assert!(
        r.e().ready == 0.0
            && r.open(Breaker::Pump) == 0.0
            && !pump_owned(&r)
            && r.flag(pump) == 0
            && r.e().interruptions == 0.0
    );
    r.set_i(&replay, 0, 0);
    r.run(1.0, 0.05);
    assert!(r.e().ready != 0.0 && r.e().alternator_online[0] != 0.0 && r.owned_count() == 0);

    // ALT 1 failed in the simulator: BAT 1 carries MAIN BUS 1, ALT 2 the rest.
    r.set_flag("rel_genera0", 6);
    // The cabin fan is on A/C BUS 2.
    r.sim.set_float("laminar/sr22/climate_fan_speed", 0, 3.0);
    r.run(19.0, 1.0);

    assert!(
        r.e().alternator_online[0] == 0.0
            && r.e().alternator_online[1] != 0.0
            && (r.e().source_mask as i32 & feed::BAT1) != 0
    );
    assert!(
        r.label() == "ALT 2 + BAT"
            && near(r.e().volts[0], 24.0, 26.0)
            && near(r.e().volts[1], 28.2, 28.8)
    );
    assert!(
        alternator_state(&r.rt, 0) == "FAILED"
            && r.e().alternator[0] == 0.0
            && r.e().amps[2] < -2.0
    );

    r.run(2.0, 1.0);
    // The expected draw after ALT 1 fails.
    assert!(r.e().alternator[0] == 2.0 && r.e().alternator[1] == 0.0 && r.e().battery_alert == 0.0);
    assert!(
        r.blocked(Breaker::Alt1Field) == 1.0
            && r.flag("rel_genera0") == 6
            && near(r.e().reserve_min[0], 2.0, 90.0)
    );
    r.set_flag("rel_genera0", 0);
    r.sim.set_float("laminar/sr22/climate_fan_speed", 0, 0.0);
    r.run(3.0, 0.05);
    assert!(
        r.e().alternator_online[0] != 0.0
            && r.e().amps[2] > 0.0
            && r.blocked(Breaker::Alt1Field) == 0.0
    );

    // The field breaker stops an alternator and the simulator's follows.
    r.breaker(Breaker::Alt2Field);
    r.run(1.0, 0.05);
    assert!(
        r.e().alternator_online[1] == 0.0 && r.flag("rel_genera1") == 6 && r.e().alt_fault[1].owned
    );
    assert!(
        alternator_state(&r.rt, 1) == "BREAKER OUT"
            && near(r.e().volts[0] - r.e().volts[1], 0.6, 0.85)
    );
    r.breaker(Breaker::Alt2Field);
    r.run(1.0, 0.05);
    assert!(r.e().alternator_online[1] != 0.0 && r.flag("rel_genera1") == 0);

    // Regulator runaway: the overvoltage protection opens that breaker.
    r.press(Action::Fault(Fault::Alt1Volts as usize));
    r.run(1.0, 0.05);
    assert!(
        r.e().fault[Fault::Alt1Volts as usize] == 1.0
            && r.open(Breaker::Alt1Field) == 2.0
            && r.e().alternator_online[0] == 0.0
    );
    assert!(
        alternator_state(&r.rt, 0) == "TRIPPED"
            && r.flag("rel_genera0") == 6
            && r.e().volts[0] < 32.0
    );
    r.breaker(Breaker::Alt1Field); // reset with the fault still there: it trips again
    r.run(1.0, 0.05);
    assert!(r.open(Breaker::Alt1Field) == 2.0);
    r.press(Action::Fault(Fault::NoTrip as usize));
    r.breaker(Breaker::Alt1Field);
    r.run(1.0, 0.05);
    assert!(r.open(Breaker::Alt1Field) == 0.0 && r.e().volts[0] > 32.0 && r.e().alert[0] == 3.0);
    r.press(Action::ResetBreakers);
    r.run(2.0, 0.05);
    assert!(
        r.e().fault[Fault::Alt1Volts as usize] == 0.0
            && r.e().fault[Fault::NoTrip as usize] == 0.0
            && near(r.e().volts[0], 27.2, 27.8)
            && r.owned_count() == 0
    );

    // A shorted circuit opens its own breaker and nothing else.
    r.set_i(&pitot, 0, 1);
    r.press(Action::Short(Breaker::Pitot.index()));
    r.run(2.0, 0.05);
    assert!(
        r.open(Breaker::Pitot) == 2.0
            && r.e().shorted[Breaker::Pitot.index()] == 1.0
            && r.e().open_count == 1.0
            && !pitot_heat(&r.rt)
    );
    assert!(r.flag("rel_ice_pitot_heat1") == 6 && r.fed(Breaker::Flaps));
    r.press(Action::Short(Breaker::EssPower.index())); // feeders have no practice short
    assert!(r.e().shorted[Breaker::EssPower.index()] == 0.0);
    r.press(Action::ResetBreakers);
    r.run(1.0, 0.05);
    assert!(
        r.e().open_count == 0.0
            && r.e().shorted[Breaker::Pitot.index()] == 0.0
            && pitot_heat(&r.rt)
            && r.flag("rel_ice_pitot_heat1") == 0
    );

    // Two independent sensor units, then the standby module on its own battery.
    r.check_sensors(0, 0);
    for (first, second, states) in [
        (Breaker::Adahrs1, Breaker::Adahrs2, [6, 0]),
        (Breaker::Adahrs2, Breaker::Adahrs1, [0, 6]),
    ] {
        r.breaker(first);
        r.step(0.05);
        r.check_sensors(states[0], states[1]);
        assert_eq!(r.e().adahrs_fed, states.map(|v| num(v == 0)));
        r.breaker(second);
        r.step(0.05);
        r.check_sensors(6, 6);
        r.breaker(first);
        r.step(0.05);
        r.check_sensors(states[1], states[0]);
        r.breaker(second);
        r.step(0.05);
        r.check_sensors(0, 0);
    }
    // Do not change an instructor's scheduled ADC or active AHRS failure.
    r.set_flag("rel_adc_comp", 3);
    r.set_flag("rel_g_arthorz_2", 6);
    r.breaker(Breaker::Adahrs1);
    r.breaker(Breaker::Adahrs2);
    r.step(0.05);
    assert_eq!(r.flag("rel_adc_comp"), 3);
    assert_eq!(r.flag("rel_g_arthorz"), 6);
    assert_eq!(r.flag("rel_adc_comp_2"), 6);
    assert_eq!(r.flag("rel_g_arthorz_2"), 6);
    r.press(Action::ResetBreakers);
    r.step(0.05);
    assert_eq!(r.flag("rel_adc_comp"), 3);
    assert_eq!(r.flag("rel_g_arthorz"), 0);
    assert_eq!(r.flag("rel_adc_comp_2"), 0);
    assert_eq!(r.flag("rel_g_arthorz_2"), 6);
    r.set_flag("rel_adc_comp", 0);
    r.set_flag("rel_g_arthorz_2", 0);
    r.breaker(Breaker::Adahrs1);
    r.breaker(Breaker::Adahrs2);
    r.step(0.05);
    r.check_sensors(6, 6);
    r.breaker(Breaker::StbyA);
    r.breaker(Breaker::StbyB);
    r.run(1.0, 0.05);
    assert!(
        r.flag("rel_ss_ahz") == 0
            && r.rt.standby.model.on_battery()
            && r.e().standby_min < 60.0
            && r.e().standby_min > 59.9
    );
    r.rt.standby.model.charge = 0.0002;
    r.run(2.0, 0.05);
    assert!(r.flag("rel_ss_ahz") == 6 && r.flag("rel_ss_alt") == 6 && r.flag("rel_ss_asi") == 6);
    r.press(Action::ResetBreakers);
    // Power back: five seconds of self test before it shows again.
    r.run(1.0, 0.05);
    assert!(r.flag("rel_ss_ahz") == 6 && r.flag("rel_adc_comp") == 0);
    r.run(5.0, 0.05);
    assert!(r.flag("rel_ss_ahz") == 0 && r.owned_count() == 0);

    // A flat BAT 1 with its switch on: the simulator's main buses follow.
    r.engine(false);
    r.rt.electrics.model.battery[0].soc = 0.0;
    r.step(0.1);
    assert!(r.flag("rel_esys") == 0); // not on a single frame
    r.run(0.5, 0.1);
    assert!(
        r.e().volts[0] == 0.0
            && r.e().volts[1] == 0.0
            && near(r.e().volts[2], 23.0, 25.0)
            && r.e().backup == 2.0
            && r.e().relay[0] == 0.0
    );
    assert!(r.flag("rel_esys") == 6 && r.flag("rel_esys2") == 6 && r.flag("rel_esys3") == 0);
    r.check_sensors(0, 6);
    let stored = r.sim.value(charge.name);
    assert!(stored.writes != 0 && near(f64::from(stored.f[0]), 35.0, 37.0) && stored.f[1] > 230.0);
    // Ground power needs a parked aircraft and the BAT 1 switch.
    r.press(Action::GroundPower);
    r.run(1.0, 0.05);
    assert!(
        r.e().ground_power == 1.0
            && r.e().relay[2] == 1.0
            && r.e().external_amps > 5.0
            && (r.e().source_mask as i32 & feed::GROUND) != 0
    );
    assert!(
        near(r.e().volts[0], 26.5, 28.1) && r.flag("rel_esys") == 0 && r.flag("rel_esys2") == 0
    );
    assert!(r.label() == "GPU" && r.e().battery_amps[0] > 0.0);
    r.set_i(&switches, 0, 0);
    r.run(1.0, 0.05);
    assert!(
        r.e().relay[2] == 0.0
            && r.e().volts[0] == 0.0
            && r.e().external_amps == 0.0
            && r.e().ground_power == 1.0
    );
    r.set_i(&switches, 0, 1);
    r.set_i(&on_ground, 0, 0); // it stays behind
    r.run(1.0, 0.05);
    assert!(r.e().ground_power == 0.0 && r.e().volts[0] == 0.0);
    r.press(Action::GroundPower);
    assert!(r.e().ground_power == 0.0);
    r.set_i(&on_ground, 0, 1);
    r.press(Action::ResetBreakers); // breakers and faults only: the charge stays
    r.step(0.05);
    assert!(r.e().charge_pct[0] < 5.0);
    r.rt.electrics.model.battery[0].soc = 1.0;
    r.run(1.0, 0.05);
    assert!(
        near(r.e().volts[0], 24.0, 26.0)
            && r.owned_count() == 0
            && r.sim.value(charge.name).f[0] == 240.0
    );

    // Fuel alerts keep their thresholds.
    r.fuel_alerts(10.0, 4.5, 30.0);
    assert!(r.e().imbalance == 0.0);
    r.fuel_alerts(4.49, 10.0, 30.0);
    assert!(r.e().imbalance == 1.0);
    r.fuel_alerts(4.5, 10.0, 30.0);
    assert!(r.e().imbalance == 1.0);
    r.fuel_alerts(4.51, 10.0, 30.0);
    assert!(r.e().imbalance == 0.0);
    let kg_roundtrip = |gal: f64| f64::from((gal * 6.0 / LB_PER_KG) as f32) * LB_PER_KG / 6.0;
    r.fuel_alerts(kg_roundtrip(28.0), kg_roundtrip(22.5), 30.0);
    assert!(r.e().imbalance == 0.0);
    r.fuel_alerts(10.0, 2.5, 30.0);
    assert!(r.e().imbalance == 1.0 && r.e().fuel_side[1] == 1.0);
    r.fuel_alerts(10.0, 2.0, 30.0);
    assert!(r.e().imbalance == 2.0);
    r.fuel_alerts(10.0, 2.5, 30.0);
    assert!(r.e().imbalance == 2.0);
    r.fuel_alerts(11.0, 1.0, 30.0);
    assert!(r.e().imbalance == 3.0);
    r.fuel_alerts(11.0, 1.5, 30.0);
    assert!(r.e().imbalance == 3.0);
    r.fuel_alerts(9.0, 2.0, 30.0);
    assert!(r.e().imbalance == 1.0);
    r.fuel_alerts(9.0, 3.5, 30.0);
    assert!(r.e().imbalance == 1.0);
    r.fuel_alerts(9.0, 4.0, 30.0);
    assert!(r.e().imbalance == 0.0);
    r.fuel_alerts(4.0, 3.0, 30.0);
    assert!(r.e().low_total == 2.0 && r.e().fuel_side[0] == 2.0);
    r.fuel_alerts(6.0, 0.5, 30.0);
    assert!(r.e().low_total == 3.0 && r.e().fuel_side[1] == 3.0);
    r.fuel_alerts(15.0, 15.0, 6.0);
    assert!(r.e().low_total == 3.0);
    r.fuel_alerts(f64::NAN, f64::NAN, 8.0);
    assert!(r.e().low_total == 2.0 && r.e().imbalance_gal == -1.0);
    r.fuel_alerts(f64::NAN, f64::NAN, f64::NAN);
    assert!(r.e().low_total == 0.0);
    // A failed quantity channel leaves the flow-derived value usable.
    // With flow also failed, tank quantity and imbalance are not inferred.
    r.sim
        .set_float(initial.name, 0, (8.0 * 6.0 / LB_PER_KG) as f32);
    r.rt.flight.fuel_gal = [12.0, 0.5];
    r.step(0.05);
    assert!(r.e().imbalance == 3.0 && r.e().fuel_side[1] == 3.0 && r.e().low_total == 2.0);
    r.breaker(Breaker::FuelQty);
    r.step(0.05);
    assert!(
        r.e().imbalance_gal == -1.0
            && r.e().imbalance == 0.0
            && r.e().fuel_side[1] == 0.0
            && r.e().low_total == 2.0
    );
    r.press(Action::Part(1));
    r.step(0.05);
    assert!(
        r.e().parts[1].open == 1.0
            && r.flag("rel_FF_ind0") == 6
            && r.e().low_total == 0.0
            && r.e().imbalance_gal == -1.0
    );
    r.breaker(Breaker::FuelQty);
    r.step(0.05);
    assert!(r.e().low_total == 0.0 && r.e().imbalance == 3.0 && r.e().fuel_side[1] == 3.0);
    r.press(Action::Part(1));
    r.breaker(Breaker::Gea);
    r.step(0.05);
    assert!(
        r.flag("rel_FF_ind0") == 0
            && r.e().low_total == 0.0
            && r.e().imbalance == 0.0
            && r.e().imbalance_gal == -1.0
    );
    r.press(Action::ResetBreakers);
    r.step(0.05);
    assert!(r.e().low_total == 2.0 && r.e().imbalance == 3.0 && r.e().fuel_side[1] == 3.0);
    r.set_i(&gia_a, 0, 6);
    r.step(0.05);
    assert!(r.e().low_total == 2.0 && r.e().imbalance == 3.0); // GIA 2 carries the engine data
    r.breaker(Breaker::Gia2);
    r.step(0.05);
    assert!(r.e().low_total == 0.0 && r.e().imbalance == 0.0);
    r.breaker(Breaker::Gia2);
    r.set_i(&gia_a, 0, 0);
    r.press(Action::Part(0));
    r.step(0.05);
    assert!(r.flag("rel_fuepmp0") == 6 && r.e().parts[0].open == 1.0);

    // Disabling hands everything back. Another aircraft is never touched.
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.flag(pump) == 6);
    r.rt.flight.enabled = 0.0;
    release(&mut r.rt);
    assert!(
        !pump_owned(&r)
            && r.flag(pump) == 0
            && r.flag("rel_fuepmp0") == 0
            && r.open(Breaker::Pump) == 0.0
            && r.owned_count() == 0
    );
    r.rt.flight.enabled = 1.0;
    r.step(0.05);
    r.breaker(Breaker::Pump);
    r.step(0.05);
    assert!(r.flag(pump) == 6);
    r.rt.flight.matched = 0.0;
    r.set_aircraft("Other.acf");
    release(&mut r.rt);
    assert!(!pump_owned(&r) && r.flag(pump) == 6);
    r.rt.flight.matched = 1.0;
    r.set_aircraft("SR20_G6.acf");
    r.set_flag(pump, 0);
    for name in [
        switches.name,
        r.e().generators.name,
        avionics.name,
        pitot.name,
        key_position.name,
    ] {
        assert_eq!(r.sim.value(name).writes, 0, "{name}");
    }
    stop(&mut r.rt);
    assert!(!r.e().bound);
}

#[test]
fn missing_datarefs_leave_the_network_unbound() {
    let (mut rt, sim) = testing::runtime();
    sim.missing
        .borrow_mut()
        .push("sim/operation/failures/rel_marker".to_owned());
    let mut board = Board::default();
    let mut commands = Commands::default();
    start(&mut rt, &mut board, &mut commands);
    assert!(!rt.electrics.bound && board.is_empty() && commands.entries.is_empty());
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Electrical datarefs incomplete, bus simulation unavailable.\n"]
    );

    // Without its own failure datarefs the standby module stays out; the
    // network still runs.
    let (mut rt, sim) = testing::runtime();
    sim.missing
        .borrow_mut()
        .push("sim/operation/failures/rel_ss_asi".to_owned());
    let mut board = Board::default();
    let mut commands = Commands::default();
    start(&mut rt, &mut board, &mut commands);
    assert!(rt.electrics.bound && !rt.standby.bound && !board.has("standby_mode"));
    step(&mut rt, 0.05);
}
