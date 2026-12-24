//! The engine and propeller sound: what the synthesiser is told each frame.
//!
//! [`step`] turns the simulator's engine, camera and door state into one
//! [`Drive`] for the cabin and one for outside. The plugin's [`speaker`]
//! hands them to the audio thread. While both streams play, `sound_active`
//! is 1 and the aircraft's `.snd` file keeps the stock engine events silent.
//! If the streams cannot be opened, or the pilot picks the stock sound, it is
//! 0 and the stock events play as before.
pub(crate) mod speaker;
#[cfg(test)]
mod tests;

use crate::{
    board::Board,
    commands::{Action, Commands},
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::sound::Drive;

/// Distance from the aircraft's reference point to the cowl, m.
const COWL_M: f64 = 1.4;

/// The datarefs the sound follows. All of them also move in a replay, apart
/// from manifold pressure and the key.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Refs {
    speed: Ref,
    burning: Ref,
    starter: Ref,
    throttle: Ref,
    inside: Ref,
    doors: Ref,
    camera: [Ref; 3],
    place: [Ref; 3],
    velocity: [Ref; 3],
    pitch: Ref,
    heading: Ref,
    /// Whether the simulator has an audio system. It has none with
    /// `--no_sound` or in scripted test mode.
    audible: Ref,
}

impl Default for Refs {
    fn default() -> Self {
        Self {
            speed: Ref::new("sim/flightmodel2/engines/engine_rotation_speed_rad_sec"),
            burning: Ref::new("sim/flightmodel2/engines/engine_is_burning_fuel"),
            starter: Ref::new("sim/flightmodel2/engines/starter_is_running"),
            throttle: Ref::new("sim/flightmodel2/engines/throttle_used_ratio"),
            inside: Ref::new("sim/operation/sound/inside_ratio"),
            doors: Ref::new("sim/flightmodel2/misc/door_open_ratio"),
            camera: [
                Ref::new("sim/graphics/view/view_x"),
                Ref::new("sim/graphics/view/view_y"),
                Ref::new("sim/graphics/view/view_z"),
            ],
            place: [
                Ref::new("sim/flightmodel/position/local_x"),
                Ref::new("sim/flightmodel/position/local_y"),
                Ref::new("sim/flightmodel/position/local_z"),
            ],
            velocity: [
                Ref::new("sim/flightmodel/position/local_vx"),
                Ref::new("sim/flightmodel/position/local_vy"),
                Ref::new("sim/flightmodel/position/local_vz"),
            ],
            pitch: Ref::new("sim/flightmodel/position/theta"),
            heading: Ref::new("sim/flightmodel/position/psi"),
            audible: Ref::new("sim/operation/sound/has_sound"),
        }
    }
}

impl Refs {
    fn bind(&mut self, sim: &dyn Sim) -> bool {
        let mut found = true;
        for slot in [
            &mut self.speed,
            &mut self.burning,
            &mut self.starter,
            &mut self.throttle,
            &mut self.inside,
            &mut self.doors,
            &mut self.pitch,
            &mut self.heading,
            &mut self.audible,
        ]
        .into_iter()
        .chain(&mut self.camera)
        .chain(&mut self.place)
        .chain(&mut self.velocity)
        {
            found &= slot.bind(sim);
        }
        found
    }
}

/// What the audio thread needs this frame.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Scene {
    pub cabin: Drive,
    pub outside: Drive,
    /// The cowl in the simulator's local coordinates, m, and its speed, m/s.
    pub place: [f32; 3],
    pub velocity: [f32; 3],
}

/// The sound's state.
#[derive(Clone, Debug)]
pub struct State {
    refs: Refs,
    /// Whether every dataref was found.
    available: bool,
    /// The pilot's choice: this sound, or the stock one.
    pub wanted: bool,
    /// Whether the synthesised sound is playing in place of the stock one.
    pub active: bool,
    /// Loudness on top of the simulator's own sliders.
    pub level: f64,
    pub(crate) scene: Option<Scene>,
}

impl Default for State {
    fn default() -> Self {
        Self {
            refs: Refs::default(),
            available: false,
            wanted: true,
            active: false,
            level: 1.0,
            scene: None,
        }
    }
}

/// Plugin start: bind datarefs, list published values and the command.
pub fn start(rt: &mut Runtime, board: &mut Board, commands: &mut Commands) -> bool {
    let sim = rt.sim.clone();
    rt.sound.available = rt.sound.refs.bind(&*sim);
    if !rt.sound.available {
        sim.log("[SR20 G6] Engine sound inputs missing. Using the stock sound.\n");
    }
    commands.add(
        "engine_sound",
        "Engine sound: Field Edition or stock",
        Action::Sound,
        true,
    );
    board.value("sound_active", |rt| f64::from(rt.sound.active))
        && board.writable(
            "sound_field",
            |rt| f64::from(rt.sound.wanted),
            |rt, value| rt.sound.wanted = value >= 0.5,
        )
        && board.writable(
            "sound_level",
            |rt| rt.sound.level,
            |rt, value| {
                if value.is_finite() && (0.0..=3.0).contains(&value) {
                    rt.sound.level = f64::from(value);
                }
            },
        )
}

/// The command: switch between this sound and the stock one.
pub fn toggle(rt: &mut Runtime) {
    rt.sound.wanted = !rt.sound.wanted;
}

/// Read the simulator once per frame, also while paused and in a replay.
pub fn step(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let ready = rt.sound.available
        && rt.sound.wanted
        && rt.sound.refs.audible.integer(sim) != 0
        && crate::engine::matches(rt);
    rt.sound.scene = ready.then(|| scene(rt, sim));
}

fn scene(rt: &Runtime, sim: &dyn Sim) -> Scene {
    let refs = &rt.sound.refs;
    let paused = rt.refs.paused.integer(sim) != 0;
    let replay = rt.refs.replay.integer(sim) != 0;
    let element = |slot: &Ref| {
        let mut value = [0_i32];
        sim.get_vi(slot.handle, 0, &mut value);
        value[0]
    };
    let rpm = f64::from(refs.speed.first(sim)).abs() * 60.0 / std::f64::consts::TAU;
    // Manifold pressure is not recorded, so a replay takes it from the lever.
    let map_inhg = if replay {
        let lever = f64::from(refs.throttle.first(sim));
        (29.5 - 19.0 * (1.0 - lever) * (rpm / 1000.0).min(1.0)).max(10.0)
    } else {
        f64::from(rt.refs.manifold.first(sim))
    };
    let key = element(&rt.refs.key_position);
    let mut doors = [0.0_f32; 2];
    sim.get_vf(refs.doors.handle, 0, &mut doors);

    let (yaw_sin, yaw_cos) = f64::from(refs.heading.scalar(sim)).to_radians().sin_cos();
    let (up, level) = f64::from(refs.pitch.scalar(sim)).to_radians().sin_cos();
    // Local x is east, y up and z south.
    let nose = [yaw_sin * level, up, -yaw_cos * level];
    let mut place = [0.0; 3];
    let mut away = [0.0; 3];
    for i in 0..3 {
        place[i] = sim.get_d(refs.place[i].handle) + COWL_M * nose[i];
        away[i] = f64::from(refs.camera[i].scalar(sim)) - place[i];
    }
    let distance_m = away.iter().map(|v| v * v).sum::<f64>().sqrt().max(1.0);
    let aspect = (0..3).map(|i| away[i] * nose[i]).sum::<f64>() / distance_m;

    let inside = f64::from(refs.inside.first(sim)).clamp(0.0, 1.0);
    let gain = if paused { 0.0 } else { rt.sound.level };
    let drive = Drive {
        rpm,
        map_inhg,
        burning: element(&refs.burning) != 0,
        cranking: element(&refs.starter) != 0,
        single_mag: !replay && matches!(key, 1 | 2),
        roughness: if replay {
            0.0
        } else {
            rt.flight.effects.roughness
        },
        door: f64::from(doors[0].max(doors[1])),
        distance_m,
        aspect,
        gain: 0.0,
    };
    Scene {
        cabin: Drive {
            gain: gain * inside.sqrt(),
            ..drive
        },
        outside: Drive {
            gain: gain * (1.0 - inside).sqrt(),
            ..drive
        },
        place: place.map(|v| v as f32),
        velocity: refs.velocity.map(|slot| slot.scalar(sim)),
    }
}
