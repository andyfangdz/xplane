//! The room around the sound: a cabin's walls, or the ground and hangars.
//!
//! Without it every pulse stands alone and the engine sounds like a machine
//! in a vacuum. Four delay lines feed each other through an even mix, each
//! losing its high notes on the way round.

/// Reverberation for one listener.
#[derive(Clone, Debug)]
pub struct Space {
    lines: [Vec<f64>; 4],
    at: usize,
    damp: [f64; 4],
    /// Gain once round each line, and how fast the high notes go.
    keep: [f64; 4],
    share: f64,
}

impl Space {
    /// `size_ms` is the longest path and `fade_s` the time to fall 60 dB.
    /// `dull` is the share of a step the damping filter takes.
    pub fn new(rate: f64, size_ms: f64, fade_s: f64, dull: f64) -> Self {
        // Path lengths with no common divisor, so no pitch of its own.
        let paths = [0.411, 0.573, 0.767, 1.0].map(|part| part * size_ms / 1000.0);
        Self {
            lines: paths.map(|s| vec![0.0; (s * rate) as usize + 1]),
            at: 0,
            damp: [0.0; 4],
            keep: paths.map(|s| 10_f64.powf(-3.0 * s / fade_s)),
            share: dull,
        }
    }

    /// Add one sample and hear two separate mixes of what comes back.
    pub fn run(&mut self, x: f64) -> [f64; 2] {
        let mut back = [0.0; 4];
        for (i, back) in back.iter_mut().enumerate() {
            let line = &self.lines[i];
            let heard = line[self.at % line.len()];
            self.damp[i] += self.share * (heard - self.damp[i]);
            *back = self.keep[i] * self.damp[i];
        }
        let half = 0.5 * back.iter().sum::<f64>();
        for (i, back) in back.iter().enumerate() {
            let line = &mut self.lines[i];
            let slot = self.at % line.len();
            line[slot] = x + back - half;
        }
        // The four lengths repeat together only after a very long time.
        self.at = self.at.wrapping_add(1);
        [back[0] - back[1] + back[2], back[1] - back[2] + back[3]]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dies_away_in_the_stated_time() {
        let mut space = Space::new(48_000.0, 18.0, 0.1, 0.9);
        let mut heard = Vec::new();
        for i in 0..9600 {
            heard.push(space.run(f64::from(u8::from(i == 0))));
        }
        let energy =
            |part: &[[f64; 2]]| part.iter().map(|v| v[0] * v[0] + v[1] * v[1]).sum::<f64>();
        let (early, late) = (energy(&heard[..1200]), energy(&heard[4800..6000]));
        assert!(early > 0.1 && late < 1e-5 * early, "{early} {late}");
        assert!(heard[..300].iter().all(|v| *v == [0.0; 2]));
    }
}
