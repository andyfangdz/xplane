//! Small filters and a noise source for the engine sound.
use std::f64::consts::TAU;

/// Two-pole filter, transposed direct form II.
#[derive(Clone, Copy, Debug, Default)]
pub struct Biquad {
    b: [f64; 3],
    a: [f64; 2],
    z: [f64; 2],
}

impl Biquad {
    fn new(b: [f64; 3], a0: f64, a: [f64; 2]) -> Self {
        Self {
            b: b.map(|v| v / a0),
            a: a.map(|v| v / a0),
            z: [0.0; 2],
        }
    }

    /// A peak or dip of `db` at `hz`. The width is `hz / q`.
    pub fn peak(rate: f64, hz: f64, db: f64, q: f64) -> Self {
        let gain = 10_f64.powf(db / 40.0);
        let (sin, cos) = (TAU * hz / rate).sin_cos();
        let alpha = sin / (2.0 * q);
        Self::new(
            [1.0 + alpha * gain, -2.0 * cos, 1.0 - alpha * gain],
            1.0 + alpha / gain,
            [-2.0 * cos, 1.0 - alpha / gain],
        )
    }

    /// Pass below `hz`.
    pub fn low(rate: f64, hz: f64, q: f64) -> Self {
        let (sin, cos) = (TAU * hz / rate).sin_cos();
        let alpha = sin / (2.0 * q);
        let half = (1.0 - cos) / 2.0;
        Self::new(
            [half, 1.0 - cos, half],
            1.0 + alpha,
            [-2.0 * cos, 1.0 - alpha],
        )
    }

    /// Pass above `hz`.
    pub fn high(rate: f64, hz: f64, q: f64) -> Self {
        let (sin, cos) = (TAU * hz / rate).sin_cos();
        let alpha = sin / (2.0 * q);
        let half = f64::midpoint(1.0, cos);
        Self::new(
            [half, -(1.0 + cos), half],
            1.0 + alpha,
            [-2.0 * cos, 1.0 - alpha],
        )
    }

    /// Pass around `hz`, unity at the centre.
    pub fn band(rate: f64, hz: f64, q: f64) -> Self {
        let (sin, cos) = (TAU * hz / rate).sin_cos();
        let alpha = sin / (2.0 * q);
        Self::new([alpha, 0.0, -alpha], 1.0 + alpha, [-2.0 * cos, 1.0 - alpha])
    }

    /// Filter one sample.
    pub fn run(&mut self, x: f64) -> f64 {
        let y = self.b[0] * x + self.z[0];
        self.z[0] = self.b[1] * x - self.a[0] * y + self.z[1];
        self.z[1] = self.b[2] * x - self.a[1] * y;
        y
    }
}

/// Several filters one after another.
#[derive(Clone, Debug, Default)]
pub struct Chain(pub Vec<Biquad>);

impl Chain {
    /// Filter one sample.
    pub fn run(&mut self, x: f64) -> f64 {
        self.0.iter_mut().fold(x, |x, stage| stage.run(x))
    }
}

/// One-pole low pass whose corner may move.
#[derive(Clone, Copy, Debug, Default)]
pub struct Pole(pub f64);

impl Pole {
    /// Move towards `x`. `share` comes from [`share`].
    pub fn run(&mut self, x: f64, share: f64) -> f64 {
        self.0 += share * (x - self.0);
        self.0
    }
}

/// Fraction of a step a one-pole filter with corner `hz` takes per sample.
pub fn share(rate: f64, hz: f64) -> f64 {
    1.0 - (-TAU * hz / rate).exp()
}

/// Repeatable white noise.
#[derive(Clone, Copy, Debug)]
pub struct Noise(u64);

impl Noise {
    /// Start a sequence. Different seeds give unrelated noise.
    pub fn new(seed: u64) -> Self {
        Self(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1)
    }

    /// Next value, evenly spread from -1 to 1.
    pub fn even(&mut self) -> f64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 11) as f64 / (1_u64 << 52) as f64 - 1.0
    }

    /// Next value from a bell curve with a spread of 1.
    pub fn bell(&mut self) -> f64 {
        // Three even values have a variance of one between them.
        self.even() + self.even() + self.even()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn gain(mut filter: Biquad, hz: f64) -> f64 {
        let (mut sum, rate) = (0.0, 48_000.0);
        for i in 0..48_000 {
            let y = filter.run((TAU * hz * f64::from(i) / rate).sin());
            if i >= 24_000 {
                sum += y * y;
            }
        }
        10.0 * (sum / 12_000.0).log10()
    }

    #[test]
    fn filters_have_the_requested_response() {
        let rate = 48_000.0;
        assert!((gain(Biquad::peak(rate, 120.0, 9.0, 2.0), 120.0) - 9.0).abs() < 0.1);
        assert!(gain(Biquad::peak(rate, 120.0, 9.0, 2.0), 3000.0).abs() < 0.1);
        assert!(gain(Biquad::low(rate, 400.0, 0.7), 4000.0) < -35.0);
        assert!(gain(Biquad::high(rate, 400.0, 0.7), 40.0) < -35.0);
        assert!(gain(Biquad::band(rate, 400.0, 1.0), 400.0).abs() < 0.1);
    }

    #[test]
    fn noise_is_level_and_repeatable() {
        let (mut a, mut b) = (Noise::new(3), Noise::new(3));
        let (mut mean, mut square) = (0.0, 0.0);
        for _ in 0..100_000 {
            let x = a.bell();
            assert_eq!(x.to_bits(), b.bell().to_bits());
            mean += x / 1e5;
            square += x * x / 1e5;
        }
        assert!(mean.abs() < 0.02 && (square - 1.0).abs() < 0.03);
    }
}
