//! The adjustable side of the sound: levels, pipe lengths and filters.
use super::filter::{Biquad, Chain};

/// A filter described by its corners and peaks.
#[derive(Clone, Debug)]
pub(super) struct Shape {
    /// High-pass and low-pass corners, Hz.
    pub pass: [f64; 2],
    /// Peaks and dips: frequency, dB and width factor.
    pub peaks: &'static [[f64; 3]],
}

impl Shape {
    pub fn chain(&self, rate: f64) -> Chain {
        let mut stages = vec![
            Biquad::high(rate, self.pass[0], 0.7),
            Biquad::low(rate, self.pass[1], 0.6),
        ];
        let peaks = self.peaks.iter();
        stages.extend(peaks.map(|&[hz, db, q]| Biquad::peak(rate, hz, db, q)));
        Chain(stages)
    }
}

/// Every estimate the sound uses.
#[derive(Clone, Debug)]
pub(super) struct Tuning {
    /// Overall loudness.
    pub level: f64,
    /// How strongly each cylinder is heard at the tailpipe, in firing order.
    pub pipe: [f64; 4],
    /// Extra travel time from each cylinder to the tailpipe, ms.
    pub pipe_ms: [f64; 4],
    /// How strongly each cylinder shakes the cabin through the mount.
    pub block: [f64; 4],
    /// Travel time from each cylinder through the mount to the cabin, ms.
    pub block_ms: [f64; 4],
    /// How far each cylinder's strength wanders.
    pub drift: f64,
    /// Steady and pulsing shares of the rushing noise.
    pub rush_steady: f64,
    pub rush_pulse: [f64; 2],
    /// How far each blade harmonic wanders.
    pub flutter: f64,
    /// Fall of the blade harmonics on the windshield, natural exponent each.
    pub near_fall: f64,

    pub exhaust_out: f64,
    pub roar_out: &'static [[f64; 3]],
    pub space_out: f64,
    /// Strength of the reflection from the ground.
    pub ground: f64,
    pub blades_out: f64,
    pub vortex_out: f64,
    pub ticks_out: f64,
    pub starter_out: &'static [[f64; 3]],
    pub outside: Shape,

    pub exhaust_in: f64,
    pub thump_in: f64,
    pub intake_in: f64,
    pub roar_in: &'static [[f64; 3]],
    pub space_in: f64,
    /// Direct and ringing shares of what shakes the cabin.
    pub shell: [f64; 2],
    pub blades_in: f64,
    pub wash_in: f64,
    pub ticks_in: f64,
    pub starter_in: &'static [[f64; 3]],
    pub cabin: Shape,
    pub cabin_right: Shape,
    pub blades: Shape,
    pub blades_right: Shape,
    pub wash: Shape,
}

impl Tuning {
    pub fn standard() -> Self {
        Self {
            level: 1.75,
            pipe: [1.0, 0.98, 0.8, 1.2],
            pipe_ms: [0.0, 0.2, 1.0, 0.13],
            block: [1.0, 1.51, 1.25, 1.31],
            block_ms: [0.0, 1.66, 1.96, 1.13],
            drift: 3.5,
            rush_steady: 0.45,
            rush_pulse: [0.12, 0.30],
            flutter: 0.35,
            near_fall: 1.2,

            exhaust_out: 0.42,
            // Centre Hz, dB, width.
            roar_out: &[
                [340.0, -11.0, 0.8],
                [900.0, -16.0, 0.8],
                [2000.0, -23.0, 0.8],
                [4600.0, -39.0, 0.8],
            ],
            space_out: 0.45,
            ground: 0.45,
            blades_out: 0.17,
            vortex_out: 0.18,
            ticks_out: 0.10,
            starter_out: &[
                [280.0, -39.0, 1.2],
                [720.0, -36.0, 1.5],
                [1250.0, -33.0, 1.8],
                [1850.0, -26.0, 2.2],
                [2800.0, -30.0, 1.8],
                [4300.0, -36.0, 1.3],
            ],
            outside: Shape {
                pass: [45.0, 2200.0],
                peaks: &[[99.0, 7.6, 1.0], [343.0, -6.0, 1.0]],
            },

            exhaust_in: 0.012,
            thump_in: 0.17,
            intake_in: 0.05,
            roar_in: &[
                [120.0, -21.0, 0.9],
                [330.0, -23.0, 0.9],
                [900.0, -31.0, 0.8],
                [2000.0, -47.0, 0.8],
                [4500.0, -60.0, 0.8],
            ],
            space_in: 0.5,
            shell: [0.66, 0.66],
            blades_in: 0.024,
            wash_in: 0.38,
            ticks_in: 0.012,
            starter_in: &[
                [110.0, -18.0, 0.8],
                [300.0, -26.0, 1.0],
                [680.0, -32.0, 1.4],
                [1250.0, -45.0, 1.5],
                [1850.0, -48.0, 1.8],
                [3000.0, -56.0, 1.2],
            ],
            cabin: Shape {
                pass: [55.0, 900.0],
                peaks: &[
                    [33.0, -9.0, 1.0],
                    [74.0, -8.0, 1.1],
                    [270.0, -2.7, 4.0],
                    [596.0, 6.5, 1.4],
                ],
            },
            cabin_right: Shape {
                pass: [55.0, 900.0],
                peaks: &[
                    [33.0, -9.0, 1.0],
                    [79.0, -7.0, 1.1],
                    [235.0, -3.0, 3.5],
                    [560.0, 6.5, 1.4],
                ],
            },
            blades: Shape {
                pass: [55.0, 900.0],
                peaks: &[[130.0, 8.0, 1.0]],
            },
            blades_right: Shape {
                pass: [55.0, 900.0],
                peaks: &[[138.0, 7.0, 1.0]],
            },
            wash: Shape {
                pass: [70.0, 390.0],
                peaks: &[],
            },
        }
    }
}
