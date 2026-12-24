//! Displays of another program in place of the simulator's.
//!
//! Such displays can sound their own alerts; ours are then silent, or each
//! would sound twice. For an autopilot of theirs that disconnects without a
//! sound, the other program can ask for the tone here.
use super::sound;
use crate::{electrics, engine::models, runtime::Runtime};
use sr20g6_core::elec::Breaker;
use std::sync::Arc;

/// Seconds that our chimes stay silent after they were last told to. The
/// other program has to repeat it, so they return if it stops.
const SILENT: f64 = 2.0;
/// Pulses in a group of the disconnect tone, the seconds from one to the next
/// and from a group to the next, as after a disconnect of the simulator's.
const GROUP: u8 = 3;
const PULSE: f64 = 0.26;
const PAUSE: f64 = 0.82;

/// The disconnect tone that was asked for.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
enum Tone {
    #[default]
    None,
    /// One group, after the pilot disconnected.
    Once,
    /// Until it is acknowledged, after any other disconnect.
    Repeated,
}

#[derive(Clone, Debug)]
pub struct Outside {
    /// Seconds for which another program still sounds the alerts.
    silent: f64,
    tone: Tone,
    pulses: u8,
    /// Seconds to the next pulse.
    gap: f64,
    pcm: Arc<[u8]>,
}

impl Default for Outside {
    fn default() -> Self {
        Self {
            silent: 0.0,
            tone: Tone::None,
            pulses: 0,
            gap: 0.0,
            pcm: sound::disconnect_pulse().into(),
        }
    }
}

impl Outside {
    /// Another program sounds the alerts (1), or no longer does (0).
    pub fn set_alerts(&mut self, on: f32) {
        self.silent = if on > 0.5 { SILENT } else { 0.0 };
    }

    pub fn sounds_alerts(&self) -> bool {
        self.silent > 0.0
    }

    /// 0 no tone, 1 one group, 2 until acknowledged. Anything else is ignored.
    pub fn set_tone(&mut self, tone: f32) {
        let tone = match tone {
            0.0 => Tone::None,
            1.0 => Tone::Once,
            2.0 => Tone::Repeated,
            _ => return,
        };
        // Written again it goes on, and does not start again.
        if self.tone != tone {
            self.tone = tone;
            self.pulses = 0;
            self.gap = 0.0;
        }
    }

    pub fn tone(&self) -> f64 {
        f64::from(self.tone as u8)
    }

    /// The pilot pressed the disconnect or the electric trim switch.
    pub fn acknowledge(&mut self) {
        self.tone = Tone::None;
    }

    /// Whether a pulse of the tone is due.
    fn advance(&mut self, real_dt: f64) -> bool {
        self.silent = (self.silent - real_dt).max(0.0);
        if self.tone == Tone::None {
            return false;
        }
        self.gap -= real_dt;
        if self.gap > 0.0 {
            return false;
        }
        self.pulses = (self.pulses + 1) % GROUP;
        self.gap = PULSE;
        if self.pulses == 0 {
            self.gap = PAUSE;
            if self.tone == Tone::Once {
                self.tone = Tone::None;
            }
        }
        true
    }
}

pub(super) fn step(rt: &mut Runtime, dt: f64) {
    if !dt.is_finite() || dt <= 0.0 {
        return;
    }
    // Time that runs faster would pile the pulses on each other.
    let real_dt = dt / models::time_ratio(rt).max(1.0);
    if rt.cas.outside.advance(real_dt) && electrics::fed(rt, Breaker::Audio) {
        rt.sim.play_chime(&rt.cas.outside.pcm, sound::HZ);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// When pulses are due in `seconds`, in steps of 10 ms.
    fn pulses(outside: &mut Outside, seconds: f64) -> Vec<f64> {
        let steps = (seconds * 100.0) as i32;
        let due = (0..steps).filter(|_| outside.advance(0.01));
        due.map(|step| f64::from(step) / 100.0).collect()
    }

    #[test]
    fn the_silence_ends_when_it_is_not_repeated() {
        let mut outside = Outside::default();
        assert!(!outside.sounds_alerts());
        for _ in 0..10 {
            outside.set_alerts(1.0);
            pulses(&mut outside, 1.0);
            assert!(outside.sounds_alerts());
        }
        pulses(&mut outside, 1.5);
        assert!(!outside.sounds_alerts());
        outside.set_alerts(1.0);
        outside.set_alerts(0.0);
        assert!(!outside.sounds_alerts());
    }

    #[test]
    fn a_disconnect_by_the_pilot_sounds_one_group() {
        let mut outside = Outside::default();
        assert!(pulses(&mut outside, 1.0).is_empty());
        outside.set_tone(1.0);
        assert_eq!(pulses(&mut outside, 5.0).len(), 3);
        assert_eq!(outside.tone(), 0.0);
    }

    #[test]
    fn any_other_sounds_until_it_is_acknowledged() {
        let mut outside = Outside::default();
        outside.set_tone(2.0);
        let first = pulses(&mut outside, 3.0);
        assert_eq!(first[0], 0.0);
        assert!((6..=9).contains(&first.len()), "{first:?}");
        // Neither the same again nor nonsense starts it anew.
        outside.set_tone(2.0);
        outside.set_tone(f32::NAN);
        outside.set_tone(7.0);
        assert_eq!(outside.tone(), 2.0);
        outside.acknowledge();
        assert!(pulses(&mut outside, 3.0).is_empty());
    }
}
