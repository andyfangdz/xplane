//! Engine and propeller sound, synthesised as it plays. No recording is used.
//!
//! One crank angle drives everything. Four cylinders fire once each in two
//! turns, 180 degrees apart, and the three-blade propeller is bolted to the
//! same shaft. The firing tone is therefore twice shaft speed (90 Hz at
//! 2,700 rpm) and the blade tone three times (135 Hz). The pipes differ in
//! length and the cylinders in strength, which puts energy on the half
//! orders between them.
//!
//! The pulse shapes and the propeller's fall-off with tip speed follow the
//! physics. Pipe lengths, cylinder spread and the filters that stand for the
//! cabin and exhaust are this project's estimates, set against recordings by
//! `tools/sr20g6/sound_orders.py`.
pub mod filter;
mod space;
#[cfg(test)]
mod tests;
mod tuning;

use filter::{Biquad, Chain, Noise, Pole, share};
use space::Space;
use std::f64::consts::{PI, TAU};
use tuning::Tuning;

/// Samples per second.
pub const RATE: i32 = 48_000;
const HZ: f64 = RATE as f64;
/// Take-off shaft speed, the reference for loudness.
const RATED_RPM: f64 = 2700.0;
/// Propeller radius, m.
const RADIUS: f64 = 0.94;
/// Blade harmonics drawn.
const HARMONICS: usize = 14;
/// Samples between updates of the slow values.
const STEP: usize = 32;

/// Where the listener is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Place {
    /// In a front seat with the doors shut. Two channels.
    Cabin,
    /// Outside. One channel, placed in the world by the simulator.
    Outside,
}

impl Place {
    /// Interleaved channels in the output.
    pub fn channels(self) -> usize {
        match self {
            Self::Cabin => 2,
            Self::Outside => 1,
        }
    }
}

/// What the engine is doing and where it is heard from.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Drive {
    /// Shaft speed.
    pub rpm: f64,
    /// Manifold pressure, inHg.
    pub map_inhg: f64,
    /// Whether the cylinders are firing.
    pub burning: bool,
    /// Whether the starter is engaged.
    pub cranking: bool,
    /// One magneto only: slower and less even combustion.
    pub single_mag: bool,
    /// Rough running, from 0 to 1.
    pub roughness: f64,
    /// Door opening, from 0 to 1. Lets the outside sound into the cabin.
    pub door: f64,
    /// Distance to the listener, m.
    pub distance_m: f64,
    /// Cosine of the angle off the nose: 1 ahead, 0 abeam, -1 behind.
    pub aspect: f64,
    /// Loudness, 0 for silence.
    pub gain: f64,
}

impl Default for Drive {
    fn default() -> Self {
        Self {
            rpm: 0.0,
            map_inhg: 29.9,
            burning: false,
            cranking: false,
            single_mag: false,
            roughness: 0.0,
            door: 0.0,
            distance_m: 8.0,
            aspect: 0.0,
            gain: 1.0,
        }
    }
}

impl Drive {
    /// The same state with every value finite and inside its range.
    fn checked(self) -> Self {
        let within = |v: f64, lo: f64, hi: f64| if v.is_finite() { v.clamp(lo, hi) } else { lo };
        Self {
            rpm: within(self.rpm, 0.0, 3500.0),
            map_inhg: within(self.map_inhg, 0.0, 35.0),
            roughness: within(self.roughness, 0.0, 1.0),
            door: within(self.door, 0.0, 1.0),
            distance_m: within(self.distance_m, 1.0, 50_000.0),
            aspect: within(self.aspect, -1.0, 1.0),
            gain: within(self.gain, 0.0, 4.0),
            ..self
        }
    }
}

/// A sharp rise and a slower fall, 1 at `rise` degrees.
fn pulse(x: f64, rise: f64) -> f64 {
    if x <= 0.0 || x > 16.0 * rise {
        return 0.0;
    }
    x / rise * (1.0 - x / rise).exp()
}

/// Fall per blade harmonic, as a natural exponent. Gutin's tone varies as
/// J(mB, mB M), which falls as exp(-mB (acosh(1/M) - sqrt(1 - M^2))) below
/// the speed of sound. 70 % radius stands for the whole blade.
fn blade_decay(rpm: f64) -> f64 {
    let tip = rpm / 60.0 * TAU * RADIUS / 340.0;
    let mach = (0.7 * tip).clamp(0.02, 0.98);
    3.0 * ((1.0 / mach).acosh() - (1.0 - mach * mach).sqrt())
}

/// One cylinder's current stroke.
#[derive(Clone, Copy, Debug, Default)]
struct Cylinder {
    /// Strength of the charge being burned.
    charge: f64,
    /// Strength of the charge now leaving through the exhaust.
    spent: f64,
    /// Crank degrees this charge takes to burn.
    burn: f64,
    /// Slow drift of this cylinder's strength.
    drift: Pole,
    /// Degrees since combustion began and since the exhaust valve opened.
    since: [f64; 2],
}

/// The separate noises of one instant, before any filter.
#[derive(Clone, Copy, Debug, Default)]
struct Parts {
    exhaust: f64,
    roar: f64,
    thump: f64,
    intake: f64,
    ticks: f64,
    starter: f64,
}

/// Several noise bands side by side.
struct Bank(Vec<(f64, Biquad)>);

impl Bank {
    /// Each band is a centre, Hz, a level, dB, and a width factor.
    fn new(bands: &[[f64; 3]]) -> Self {
        let band = |&[hz, db, q]: &[f64; 3]| (10_f64.powf(db / 20.0), Biquad::band(HZ, hz, q));
        Self(bands.iter().map(band).collect())
    }

    fn run(&mut self, x: f64) -> f64 {
        self.0
            .iter_mut()
            .map(|(gain, band)| *gain * band.run(x))
            .sum()
    }
}

/// One listener's engine.
pub struct Voice {
    place: Place,
    tuning: Tuning,
    noise: Noise,
    /// Position in the two-turn cycle, from 0 to 1.
    cycle: f64,
    cylinders: [Cylinder; 4],
    rpm: Pole,
    map: Pole,
    gain: Pole,
    crank: Pole,
    /// Seconds since combustion began.
    firing_s: f64,
    was_cranking: bool,
    clunk: f64,
    tick: f64,
    whine: f64,
    motor_rpm: f64,
    /// Quick and slow unsteadiness of the shaft.
    hunting: [Pole; 2],
    /// Slow wander of each blade harmonic.
    wander: [Pole; HARMONICS],
    blade: [f64; HARMONICS],
    /// Loudness for the current state, from [`natural`].
    lift: f64,
    count: usize,
    air: [Pole; 2],
    flow: Pole,
    puff: Pole,
    /// The steady rush, which dies away slowly after combustion ends.
    rush: Pole,
    /// Sound that reaches the ear by way of the ground.
    ground: Vec<f64>,
    vortex: Pole,
    outside: Chain,
    roar: Bank,
    ticks: [Biquad; 3],
    starter: Bank,
    grind: Pole,
    /// How hard this compression loads the starter, and the last one passed.
    heave: f64,
    compression: usize,
    space: Space,
    /// The airframe's own ringing, which carries one pulse into the next.
    shell: Space,
    send: [Pole; 2],
    cabin: [Chain; 2],
    blades: [Chain; 2],
    wash: [Chain; 2],
    wash_noise: [Noise; 2],
    muffle: Pole,
}

impl Voice {
    /// A stopped engine. The seed separates the noise of two voices.
    pub fn new(place: Place, seed: u64) -> Self {
        let tuning = Tuning::standard();
        Self {
            place,
            noise: Noise::new(seed),
            cycle: 0.05,
            cylinders: [Cylinder::default(); 4],
            rpm: Pole::default(),
            map: Pole(29.9),
            gain: Pole::default(),
            crank: Pole::default(),
            firing_s: 0.0,
            was_cranking: false,
            clunk: 0.0,
            tick: 0.0,
            whine: 0.0,
            motor_rpm: 0.0,
            hunting: Default::default(),
            wander: [Pole::default(); HARMONICS],
            blade: [0.0; HARMONICS],
            lift: 1.0,
            count: 0,
            air: Default::default(),
            flow: Pole::default(),
            puff: Pole::default(),
            rush: Pole::default(),
            ground: vec![0.0; (0.00115 * HZ) as usize],
            vortex: Pole::default(),
            outside: tuning.outside.chain(HZ),
            roar: Bank::new(match place {
                Place::Cabin => tuning.roar_in,
                Place::Outside => tuning.roar_out,
            }),
            ticks: [1750.0, 3100.0, 4700.0].map(|hz| Biquad::band(HZ, hz, 3.0)),
            starter: Bank::new(match place {
                Place::Cabin => tuning.starter_in,
                Place::Outside => tuning.starter_out,
            }),
            grind: Pole::default(),
            heave: 1.0,
            compression: 0,
            space: match place {
                Place::Cabin => Space::new(HZ, 13.0, 0.10, 0.55),
                Place::Outside => Space::new(HZ, 31.0, 0.22, 0.40),
            },
            shell: Space::new(HZ, 23.0, 0.30, 0.10),
            send: Default::default(),
            cabin: [tuning.cabin.chain(HZ), tuning.cabin_right.chain(HZ)],
            blades: [tuning.blades.chain(HZ), tuning.blades_right.chain(HZ)],
            wash: [tuning.wash.chain(HZ), tuning.wash.chain(HZ)],
            wash_noise: [Noise::new(seed ^ 0x51), Noise::new(seed ^ 0xA7)],
            muffle: Pole::default(),
            tuning,
        }
    }

    /// Write the next `out.len() / channels` moments of sound.
    pub fn fill(&mut self, drive: &Drive, out: &mut [f32]) {
        let drive = drive.checked();
        let quick = share(HZ, 6.0);
        for frame in out.chunks_exact_mut(self.place.channels()) {
            let gain = self.gain.run(drive.gain, share(HZ, 12.0));
            let rpm = self.rpm.run(drive.rpm, quick);
            let map = self.map.run(drive.map_inhg, quick);
            if (gain < 1e-4 && drive.gain == 0.0) || (rpm < 1.0 && self.silent(&drive)) {
                frame.fill(0.0);
                self.cycle = (self.cycle + rpm / 120.0 / HZ).fract();
                self.follow(&drive);
                continue;
            }
            if self.count.is_multiple_of(STEP) {
                self.slow(&drive, rpm, map);
            }
            self.count = self.count.wrapping_add(1);
            let parts = self.engine(&drive, rpm, map);
            let gain = gain * self.lift;
            match self.place {
                Place::Outside => {
                    let sound = self.outside(&parts, &drive);
                    frame[0] = (gain * sound).tanh() as f32;
                }
                Place::Cabin => {
                    let sound = self.cabin(&parts, &drive);
                    frame[0] = (gain * sound[0]).tanh() as f32;
                    frame[1] = (gain * sound[1]).tanh() as f32;
                }
            }
        }
    }

    /// Nothing turns and nothing is dying away.
    fn silent(&self, drive: &Drive) -> bool {
        !drive.cranking && self.clunk < 1e-4 && self.motor_rpm < 1.0 && self.grind.0 < 1e-4
    }

    /// Keep the edges current while muted, so nothing starts late.
    fn follow(&mut self, drive: &Drive) {
        self.was_cranking = drive.cranking;
        self.firing_s = if drive.burning {
            self.firing_s + 1.0 / HZ
        } else {
            0.0
        };
    }

    /// Values that change slowly: the strength of each blade harmonic.
    fn slow(&mut self, drive: &Drive, rpm: f64, map: f64) {
        // Outside, distance already brings an idling engine down.
        let narrow = match self.place {
            Place::Cabin => 0.7,
            Place::Outside => 0.55,
        };
        self.lift = self.tuning.level * natural(rpm, map).powf(-narrow);
        let ticks = HZ / STEP as f64;
        // The shaft hunts a little, more at a light and uneven idle.
        let loose = if drive.burning {
            0.0025 + 0.011 * (1.0 - filling(map)).max(0.0).powi(2) + 0.02 * drive.roughness
        } else {
            0.0
        };
        self.hunting[0].run(9.0 * loose * self.noise.bell(), share(ticks, 5.0));
        self.hunting[1].run(26.0 * loose * self.noise.bell(), share(ticks, 0.5));
        for cylinder in &mut self.cylinders {
            cylinder
                .drift
                .run(self.tuning.drift * self.noise.bell(), share(ticks, 0.25));
        }
        let step = share(ticks, 2.0);
        let speed = rpm / RATED_RPM;
        // Thrust per blade follows the square of shaft speed and the torque.
        // A windmilling propeller carries little.
        let torque = if drive.burning {
            0.15 + 0.85 * (map / 28.0).min(1.1).powi(2)
        } else {
            0.2
        };
        let load = speed * speed * torque;
        let beam = 1.0 - drive.aspect * drive.aspect;
        for (i, (wander, blade)) in self.wander.iter_mut().zip(&mut self.blade).enumerate() {
            let m = i as f64 + 1.0;
            let wander = wander.run(self.noise.bell(), step) * self.tuning.flutter;
            let level = match self.place {
                Place::Outside => {
                    let fall = (blade_decay(RATED_RPM) - m * blade_decay(rpm)).exp();
                    // Ahead of the disc the tone fades most, and more so for
                    // the higher harmonics.
                    let view = if drive.aspect > 0.0 {
                        0.06 + 0.94 * beam.powf(1.5)
                    } else {
                        0.35 + 0.65 * beam
                    };
                    let view = view * (0.6 + 0.4 * beam).powf(m - 1.0);
                    // Close by, the ground and the blades' own size fill in
                    // the quiet directions.
                    let view = view + 0.7 * (1.0 - view) * (-drive.distance_m / 45.0).exp();
                    m.sqrt() * fall * view
                }
                Place::Cabin => (-self.tuning.near_fall * (m - 1.0)).exp(),
            };
            *blade = load * level * (1.0 + wander).max(0.0);
        }
    }

    /// Advance the crank by one sample and collect what it makes.
    fn engine(&mut self, drive: &Drive, rpm: f64, map: f64) -> Parts {
        self.follow_starter(drive, rpm);
        // A dead or cranked engine slows into each compression.
        let limp = if drive.burning {
            0.0
        } else {
            0.28 * (1.0 - rpm / 600.0).max(0.0)
        };
        let hunt = (self.hunting[0].0 + self.hunting[1].0).clamp(-0.05, 0.05);
        let turning = rpm * (1.0 + hunt + limp * (4.0 * TAU * self.cycle).cos());
        let before = self.cycle;
        let degrees = turning * 6.0 / HZ;
        self.cycle += degrees / 720.0;
        if drive.burning {
            self.firing_s += 1.0 / HZ;
        } else {
            self.firing_s = 0.0;
        }

        let t = &self.tuning;
        let speed = rpm / RATED_RPM;
        let lag = turning * 6.0;
        // Valves and gas limit how fast the exhaust opens at low speed.
        let open = (0.00032 * lag).max(13.0);
        let pulse_share = match self.place {
            Place::Cabin => t.rush_pulse[0],
            Place::Outside => t.rush_pulse[1],
        };
        let mut parts = Parts::default();
        for i in 0..4 {
            let start = i as f64 / 4.0;
            let fired = crossed(before, self.cycle, start);
            let opened = crossed(before, self.cycle, start + 0.18);
            if fired {
                let charge = charge(&mut self.noise, drive, map, self.firing_s);
                let cylinder = &mut self.cylinders[i];
                cylinder.charge = charge * (1.0 + cylinder.drift.0);
                cylinder.since[0] = 0.0;
                // One spark burns more slowly, and no two burns are alike.
                let burn = if drive.single_mag { 34.0 } else { 23.0 };
                cylinder.burn = burn * (1.0 + 0.10 * self.noise.bell()).max(0.5);
                self.tick = 1.0;
                if rpm < 330.0 {
                    // The magneto's impulse coupling snaps over at low speed.
                    self.tick = 2.8 * (1.0 + 0.4 * self.noise.bell()).max(0.3);
                }
            }
            let cylinder = &mut self.cylinders[i];
            if opened {
                cylinder.spent = cylinder.charge;
                cylinder.since[1] = 0.0;
            }
            cylinder.since[0] += degrees;
            cylinder.since[1] += degrees;
            let [burned, vented] = cylinder.since;
            parts.thump += t.block[i]
                * cylinder.charge
                * pulse(burned - t.block_ms[i] * lag / 1000.0, cylinder.burn);
            let x = vented - t.pipe_ms[i] * lag / 1000.0;
            let push = if (20.0..210.0).contains(&x) {
                0.28 * ((x - 20.0) / 190.0 * PI).sin().powi(2)
            } else {
                0.0
            };
            parts.exhaust += t.pipe[i] * cylinder.spent * (pulse(x, open) + push);
            // The next charge is drawn in half a turn after the exhaust opens.
            let y = vented - 170.0 - 0.4 * lag / 1000.0;
            if (0.0..200.0).contains(&y) {
                parts.intake -= (map / 29.0) * (y / 200.0 * PI).sin().powi(2);
            }
        }
        self.cycle = self.cycle.fract();

        // Gas, belts, gears and air make a steady rush. Each exhaust pulse
        // only swells it.
        let steady = if drive.burning {
            natural(rpm, map).powf(0.55)
        } else {
            0.35 * speed
        };
        // The pulses reach the ear smeared by the pipe and the cowling. Air
        // pushed out of a dead engine is only heard while it turns briskly.
        let puff = if drive.burning {
            1.0
        } else {
            (rpm / 400.0).min(1.0).powi(2)
        };
        let soft = self.puff.run(puff * parts.exhaust, share(HZ, 45.0));
        // The first firings are cracks in a cold pipe.
        let crack = if drive.burning {
            1.0 + 5.0 * (-self.firing_s / 0.7).exp()
        } else {
            1.0
        };
        let settle = if steady > self.rush.0 { 8.0 } else { 0.32 };
        let steady = self.rush.run(steady, share(HZ, settle));
        let rush = t.rush_steady * steady + crack * pulse_share * soft;
        parts.roar = self.roar.run(rush * self.noise.even());
        self.tick *= 1.0 - 1.0 / (0.0011 * HZ);
        let snap = self.noise.even() * self.tick * (0.25 + 0.75 * speed);
        parts.ticks = self.ticks.iter_mut().map(|band| band.run(snap)).sum();
        parts.starter = self.starter_sound();
        parts
    }

    fn follow_starter(&mut self, drive: &Drive, rpm: f64) {
        if drive.cranking && !self.was_cranking {
            self.clunk = 1.0;
        }
        self.was_cranking = drive.cranking;
        // Once the engine fires it outruns the pinion, which lets go.
        let engaged = f64::from(u8::from(drive.cranking)) * ((330.0 - rpm) / 110.0).clamp(0.0, 1.0);
        self.crank.run(engaged, share(HZ, 9.0));
        if engaged > 0.0 {
            self.motor_rpm = rpm;
        } else {
            self.motor_rpm *= 1.0 - 1.0 / (0.12 * HZ);
        }
        self.clunk *= 1.0 - 1.0 / (0.028 * HZ);
    }

    /// Gear grind and brush noise that swell as each piston tips over the top
    /// and sag into the next compression, with a thud as the pinion engages.
    /// Recorded starters are noise around 1 to 3 kHz with 8 to 18 dB of swell
    /// and only a trace of pitch.
    fn starter_sound(&mut self) -> f64 {
        let speed = (self.motor_rpm / 170.0).min(1.3);
        // 0 just past the top of a compression, 1 at the next.
        let past = (4.0 * self.cycle).fract();
        let compression = (4.0 * self.cycle) as usize;
        if compression != self.compression {
            // No two compressions leak or spin the same.
            self.compression = compression;
            self.heave = (1.0 + 0.45 * self.noise.bell()).clamp(0.35, 2.2);
        }
        let swell = 0.20 + self.heave * (-past / 0.30).exp();
        let level = 0.8 * self.crank.0 * speed * swell;
        self.grind.run(level, share(HZ, 45.0));
        if self.grind.0 < 1e-4 && self.clunk < 1e-4 {
            return self.starter.run(0.0);
        }
        // The fourth harmonic of 149 ring-gear teeth shows faintly near
        // 1.7 kHz in recordings. It wavers with the load.
        let load = 1.0 + 0.05 * (-past / 0.4).exp() + 0.012 * self.hunting[0].0;
        self.whine = (self.whine + self.motor_rpm * load / 60.0 * 596.0 / HZ).fract();
        let pitch = 0.05 * (TAU * self.whine).sin();
        self.starter
            .run(self.grind.0 * (self.noise.even() + pitch) + 1.1 * self.clunk * self.noise.even())
    }

    /// Sum of the blade harmonics at this crank angle.
    fn propeller(&self) -> f64 {
        // cos(n a + phase) by recurrence on the blade angle.
        let (sin, cos) = (3.0 * 2.0 * TAU * self.cycle).sin_cos();
        let (mut s, mut c, mut sum) = (0.0, 1.0, 0.0);
        for (i, &level) in self.blade.iter().enumerate() {
            (s, c) = (s * cos + c * sin, c * cos - s * sin);
            sum += level * if i % 2 == 0 { c } else { 0.6 * c + 0.8 * s };
        }
        sum
    }

    fn outside(&mut self, parts: &Parts, drive: &Drive) -> f64 {
        let t = &self.tuning;
        let speed = self.rpm.0 / RATED_RPM;
        // Sound leaves a pipe as the rate of change of its flow.
        let flow = parts.exhaust + 0.35 * parts.intake;
        let radiated = flow - self.flow.run(flow, share(HZ, 420.0));
        let mut exhaust = self.outside.run(t.exhaust_out * radiated);
        exhaust += parts.roar;
        exhaust *= 0.8 - 0.2 * drive.aspect;
        // Vortex noise from the blades, strongest as each one passes.
        let pass = 0.7 + 0.3 * (3.0 * 2.0 * TAU * self.cycle).cos();
        let white = self.wash_noise[0].even();
        let vortex = self.vortex.run(white, share(HZ, 1400.0)) - self.muffle.run(white, 0.03);
        let blades = t.blades_out * self.propeller() + t.vortex_out * vortex * pass * speed.powi(3);
        // Valve gear and starter do not carry far.
        let near = (10.0 / (drive.distance_m + 4.0)).min(1.0);
        let gear = near * (t.ticks_out * parts.ticks + parts.starter);
        let dry = exhaust + blades + gear;
        // Ground, walls and hangars answer above the lowest notes.
        let send = dry - self.send[0].run(dry, share(HZ, 260.0));
        let back = self.space.run(send);
        let direct = dry + t.space_out * back[0];
        let slot = self.count % self.ground.len();
        // It matters close by, on the ground.
        let ground = t.ground * (-drive.distance_m / 60.0).exp();
        let sound = direct + ground * self.ground[slot];
        self.ground[slot] = direct;
        // Air takes the high notes first.
        let corner = share(HZ, (1.2e6 / drive.distance_m).clamp(350.0, 20_000.0));
        let once = self.air[0].run(sound, corner);
        self.air[1].run(once, corner)
    }

    fn cabin(&mut self, parts: &Parts, drive: &Drive) -> [f64; 2] {
        let speed = self.rpm.0 / RATED_RPM;
        let blades = self.propeller();
        let open = if drive.door > 0.0 {
            drive.door * self.outside(parts, drive)
        } else {
            0.0
        };
        let t = &self.tuning;
        let drum =
            t.exhaust_in * parts.exhaust + t.thump_in * parts.thump - t.intake_in * parts.intake;
        let small = parts.roar + t.ticks_in * parts.ticks + parts.starter;
        let send = small + 0.6 * drum;
        let send = send - self.send[1].run(send, share(HZ, 220.0));
        let back = self.space.run(send);
        let ring = self.shell.run(drum);
        let t = &self.tuning;
        // Prop wash over the windshield and through the vents.
        let wash = t.wash_in * (0.05 + 0.95 * speed.powf(2.2)) * (0.35 + 0.65 * self.map.0 / 28.0);
        let mut out = [0.0; 2];
        for (side, out) in out.iter_mut().enumerate() {
            let noise = self.wash_noise[side].even();
            *out = self.cabin[side].run(t.shell[0] * drum + t.shell[1] * ring[side])
                + self.blades[side].run(t.blades_in * blades)
                + self.wash[side].run(wash * noise)
                + 0.8 * small
                + t.space_in * back[side]
                + open;
        }
        out
    }
}

/// Whether the cycle passed `mark` between two samples.
fn crossed(before: f64, after: f64, mark: f64) -> bool {
    (before < mark && after >= mark) || (after >= 1.0 && after - 1.0 >= mark && before >= mark)
}

/// Share of a full charge that a manifold pressure gives.
fn filling(map_inhg: f64) -> f64 {
    ((map_inhg - 3.5) / 25.0).clamp(0.05, 1.2)
}

/// Rough loudness of the running engine as an amplitude, 1 at take-off. By
/// this model an idle is about 24 dB down. Recordings, whose cameras even out
/// their level, keep 8 to 17 and commercial sound packs 14 to 25. The voice
/// narrows it so an idle is about 8 dB down in the cabin and 10 outside.
fn natural(rpm: f64, map_inhg: f64) -> f64 {
    let speed = (rpm / RATED_RPM).max(0.25);
    (speed.powf(1.2) * filling(map_inhg)).max(0.03)
}

/// How hard one cylinder fires this time.
fn charge(noise: &mut Noise, drive: &Drive, map: f64, firing_s: f64) -> f64 {
    let filled = filling(map);
    if !drive.burning {
        // Only air is squeezed and let go.
        return 0.20 * filled;
    }
    let settling = (-firing_s / 0.8).exp();
    // Light charges burn unevenly. Full power is steady.
    let uneven = 0.035
        + 0.13 * (1.0 - filled).max(0.0).powi(2)
        + 0.30 * settling
        + 0.35 * drive.roughness
        + if drive.single_mag { 0.10 } else { 0.0 };
    // The first charges catch one here and one there.
    let missed = 0.75 * (-firing_s / 0.35).exp() + 0.22 * drive.roughness;
    let strength = if drive.single_mag { 0.93 } else { 1.0 };
    let draw = noise.bell();
    if f64::midpoint(noise.even(), 1.0) < missed {
        return 0.15 * filled;
    }
    filled * strength * (1.0 + 0.6 * settling) * (1.0 + uneven * draw).max(0.1)
}
