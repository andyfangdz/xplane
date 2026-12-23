//! Flap lift, drag and pitching moment by flap position.
//!
//! X-Plane has one built-in lift curve for every flap and the aircraft file
//! only scales it: lift grows in proportion to deflection up to 20 degrees,
//! then at about a quarter of that rate. One scale cannot match the SR20 at
//! both 16 and 32 degrees. The scale is therefore a function of the flap
//! position, and so is the flaps' own nose-down moment, which decides how the
//! aircraft pitches as they travel. `tools/sr20g6/airframe.md`, "Flap lift",
//! gives the measurements behind the numbers.

/// A coefficient that is constant up to half flaps and then changes in
/// proportion to the position, up to full flaps.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Curve {
    /// Value from 0 to 50%.
    pub half: f64,
    /// Value at 100%.
    pub full: f64,
}

impl Curve {
    /// The value at flap position `flaps`, 0 to 1. NaN for anything else.
    pub fn at(&self, flaps: f64) -> f64 {
        if !(0.0..=1.0).contains(&flaps) {
            return f64::NAN;
        }
        self.half + (self.full - self.half) * (2.0 * flaps - 1.0).max(0.0)
    }
}

/// X-Plane's flap lift, drag and moment scales for the SR20.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Flaps {
    /// Scale on X-Plane's flap lift curve.
    pub lift: Curve,
    /// Drag scale. X-Plane applies the deflection law, including zero at clean.
    pub drag: Curve,
    /// Moment coefficient, negative nose down.
    pub moment: Curve,
}

impl Default for Flaps {
    fn default() -> Self {
        Self {
            lift: Curve {
                half: 0.65,
                full: 0.86,
            },
            // Separate scales for the two climb configurations. The native
            // flap model handles partial deployment through the first notch.
            drag: Curve {
                half: 0.044,
                full: 0.062,
            },
            moment: Curve {
                // Retraction and extension are paired in airframe.md.
                half: -0.25,
                full: -0.40,
            },
        }
    }
}

impl Flaps {
    /// Whether the parameters can be used.
    pub fn valid(&self) -> bool {
        [self.lift.half, self.lift.full]
            .iter()
            .all(|v| (0.2..=1.5).contains(v))
            && [self.drag.half, self.drag.full]
                .iter()
                .all(|v| (0.0..=0.2).contains(v))
            && [self.moment.half, self.moment.full]
                .iter()
                .all(|v| (-1.0..=0.0).contains(v))
    }
}

#[cfg(test)]
mod tests;
