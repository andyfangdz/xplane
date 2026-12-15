//! The double chime, synthesised: two struck tones, the second a little
//! lower, each a decaying sum of a fundamental and two partials. Mono 16-bit
//! little-endian PCM. No recorded audio is used.
//!
//! The pitch, partials and timing are this project's choice; the Garmin
//! guide names the tone but does not describe it.

/// Sample rate, Hz.
pub const HZ: i32 = 22_050;
/// Length, seconds. Shorter than the core's tone spacing.
pub const SECONDS: f64 = 0.9;

/// One strike starting at `start` seconds.
fn strike(t: f64, start: f64, pitch: f64) -> f64 {
    let t = t - start;
    if t < 0.0 {
        return 0.0;
    }
    let attack = (t / 0.004).min(1.0);
    let decay = (-t / 0.18).exp();
    let tau = std::f64::consts::TAU;
    attack
        * decay
        * ((tau * pitch * t).sin()
            + 0.35 * (tau * 2.0 * pitch * t).sin()
            + 0.15 * (tau * 3.01 * pitch * t).sin())
}

/// The tone as PCM bytes.
pub fn double_chime() -> Vec<u8> {
    let n = (SECONDS * f64::from(HZ)) as usize;
    let mut out = Vec::with_capacity(2 * n);
    for i in 0..n {
        let t = i as f64 / f64::from(HZ);
        // Fade the last 20 ms so the sound ends without a click.
        let tail = ((SECONDS - t) / 0.02).clamp(0.0, 1.0);
        let v = 0.32 * tail * (strike(t, 0.0, 1046.5) + strike(t, 0.30, 830.6));
        let sample = (v.clamp(-1.0, 1.0) * f64::from(i16::MAX)) as i16;
        out.extend_from_slice(&sample.to_le_bytes());
    }
    out
}
