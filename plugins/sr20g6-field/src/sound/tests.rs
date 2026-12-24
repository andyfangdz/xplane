use super::*;
use crate::{commands::dispatch, runtime::testing::runtime, sim::fake::FakeSim};
use std::rc::Rc;

fn rig() -> (Runtime, Rc<FakeSim>, Board, Commands) {
    let (mut rt, sim) = runtime();
    let (mut board, mut commands) = (Board::default(), Commands::default());
    assert!(start(&mut rt, &mut board, &mut commands));
    sim.set_int(rt.sound.refs.audible.name, 0, 1);
    sim.set_float(rt.sound.refs.speed.name, 0, 282.743);
    sim.set_int(rt.sound.refs.burning.name, 0, 1);
    sim.set_float(rt.refs.manifold.name, 0, 28.0);
    sim.set_int(rt.refs.key_position.name, 0, 3);
    (rt, sim, board, commands)
}

fn scene_of(rt: &mut Runtime) -> Scene {
    step(rt);
    rt.sound.scene.expect("the sound is wanted")
}

#[test]
fn follows_the_engine_and_the_view() {
    let (mut rt, sim, ..) = rig();
    let inside = rt.sound.refs.inside.name;
    sim.set_float(inside, 0, 1.0);
    let s = scene_of(&mut rt);
    assert!((s.cabin.rpm - 2700.0).abs() < 0.1 && s.cabin.burning && !s.cabin.single_mag);
    assert_eq!((s.cabin.gain, s.outside.gain), (1.0, 0.0));
    assert_eq!(s.cabin.map_inhg, 28.0);

    sim.set_float(inside, 0, 0.0);
    sim.set_int(rt.refs.key_position.name, 0, 1);
    let s = scene_of(&mut rt);
    assert_eq!((s.cabin.gain, s.outside.gain), (0.0, 1.0));
    assert!(s.outside.single_mag);

    // Heading east, the camera 50 m ahead of the cowl and then behind it.
    sim.set_float(rt.sound.refs.heading.name, 0, 90.0);
    for (x, aspect) in [(50.0 + COWL_M, 1.0), (-50.0 + COWL_M, -1.0)] {
        sim.set_float(rt.sound.refs.camera[0].name, 0, x as f32);
        let s = scene_of(&mut rt);
        assert!((s.outside.distance_m - 50.0).abs() < 0.01);
        assert!((s.outside.aspect - aspect).abs() < 1e-6);
        assert!((s.place[0] - COWL_M as f32).abs() < 1e-5);
    }
}

#[test]
fn quiet_in_a_pause_and_absent_elsewhere() {
    let (mut rt, sim, _, commands) = rig();
    sim.set_int(rt.refs.paused.name, 0, 1);
    let s = scene_of(&mut rt);
    assert_eq!((s.cabin.gain, s.outside.gain), (0.0, 0.0));
    sim.set_int(rt.refs.paused.name, 0, 0);

    let action = commands.action("engine_sound").expect("listed");
    dispatch(&mut rt, action);
    step(&mut rt);
    assert!(rt.sound.scene.is_none());
    dispatch(&mut rt, action);
    step(&mut rt);
    assert!(rt.sound.scene.is_some());

    sim.set_int(rt.sound.refs.audible.name, 0, 0);
    step(&mut rt);
    assert!(rt.sound.scene.is_none());
    sim.set_int(rt.sound.refs.audible.name, 0, 1);

    *sim.aircraft.borrow_mut() = "Other.acf".into();
    step(&mut rt);
    assert!(rt.sound.scene.is_none());
}

#[test]
fn a_replay_takes_load_from_the_lever() {
    let (mut rt, sim, ..) = rig();
    sim.set_int(rt.refs.replay.name, 0, 1);
    sim.set_float(rt.refs.manifold.name, 0, 0.0);
    sim.set_float(rt.sound.refs.throttle.name, 0, 1.0);
    let full = scene_of(&mut rt).cabin.map_inhg;
    sim.set_float(rt.sound.refs.throttle.name, 0, 0.1);
    let idle = scene_of(&mut rt).cabin.map_inhg;
    assert!(full > 29.0 && (10.0..14.0).contains(&idle));
}

#[test]
fn missing_inputs_leave_the_stock_sound() {
    let (mut rt, sim) = runtime();
    let missing = rt.sound.refs.inside.name;
    sim.missing.borrow_mut().push(missing.into());
    assert!(start(
        &mut rt,
        &mut Board::default(),
        &mut Commands::default()
    ));
    step(&mut rt);
    assert!(rt.sound.scene.is_none() && !rt.sound.active);
    assert_eq!(sim.logged.borrow().len(), 1);
}
