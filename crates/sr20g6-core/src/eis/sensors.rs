//! Dual ADAHRS sensor comparator. Cirrus Perspective+ Pilot's Guide,
//! 190-02183-03 Rev A, table 2-4. Data availability and agreement are
//! independent of which source the pilot has selected.

/// Fields in the published comparator mask and on the display.
pub mod field {
    /// Indicated airspeed.
    pub const IAS: u8 = 1;
    /// Altitude.
    pub const ALT: u8 = 2;
    /// Magnetic heading.
    pub const HDG: u8 = 4;
    /// Pitch.
    pub const PIT: u8 = 8;
    /// Bank.
    pub const ROL: u8 = 16;
}

/// The two sides' instrument indications, in the same units on each side.
#[derive(Clone, Copy, Debug, Default)]
pub struct Readings {
    /// Knots indicated.
    pub ias: [f64; 2],
    /// Altitude in feet at each local barometric setting.
    pub alt: [f64; 2],
    /// Magnetic heading in degrees.
    pub hdg: [f64; 2],
    /// Pitch in degrees.
    pub pitch: [f64; 2],
    /// Bank in degrees.
    pub roll: [f64; 2],
}

/// White marks signal a missing input. Amber marks signal disagreement
/// between two valid readings. Do not manufacture a VDI comparison from
/// ordinary altitude. That requires temperature-compensated altitudes.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Comparison {
    /// Fields missing one or both data sources.
    pub missing: u8,
    /// Fields outside the disagreement limit.
    pub disagree: u8,
}

impl Comparison {
    /// Low byte for white marks, high byte for amber marks.
    pub fn mask(self) -> u16 {
        u16::from_le_bytes([self.missing, self.disagree])
    }
}

impl Readings {
    /// Only compare altitudes when the pressure settings agree. Don't
    /// compare the attitude channels during gyro alignment.
    pub fn compare(
        self,
        air: [bool; 2],
        attitude: [bool; 2],
        heading_valid: bool,
        aligned: bool,
        same_baro: bool,
    ) -> Comparison {
        use field::*;
        let mut result = Comparison::default();
        let mut check = |bit: u8, pair: [f64; 2], valid: bool, compare: bool, limit: f64| {
            if !valid || !pair.iter().all(|v| v.is_finite()) {
                result.missing |= bit;
            } else if compare {
                let diff = (pair[0] - pair[1]).abs();
                let distance = if bit == HDG || bit == ROL {
                    let angle = diff % 360.0;
                    angle.min(360.0 - angle)
                } else {
                    diff
                };
                if distance > limit {
                    result.disagree |= bit;
                }
            }
        };
        let speed = self.ias[0].max(self.ias[1]);
        let air = air == [true; 2];
        let attitude = attitude == [true; 2];
        check(
            IAS,
            self.ias,
            air,
            speed > 35.0,
            if speed > 80.0 { 7.0 } else { 10.0 },
        );
        check(ALT, self.alt, air, same_baro, 200.0);
        check(HDG, self.hdg, attitude && heading_valid, aligned, 6.0);
        check(PIT, self.pitch, attitude, aligned, 5.0);
        check(ROL, self.roll, attitude, aligned, 6.0);
        result
    }
}

#[cfg(test)]
mod tests {
    use super::{field::*, *};
    const BOTH: [bool; 2] = [true; 2];

    #[test]
    fn ias_thresholds_use_the_faster_sensor_and_strict_limits() {
        for (high, low, alert) in [
            (35., 0., false),
            (35.01, 0., true),
            (60., 50., false),
            (60., 49.99, true),
            (80., 72., false),
            (80.01, 72., true),
            (120., 113., false),
            (120., 112.99, true),
        ] {
            for ias in [[high, low], [low, high]] {
                let r = Readings {
                    ias,
                    ..Readings::default()
                };
                assert_eq!(
                    r.compare(BOTH, BOTH, true, true, true).disagree == IAS,
                    alert,
                    "{ias:?}"
                );
            }
        }
    }

    #[test]
    fn compass_wrap_and_bank_wrap_use_the_shortest_angle() {
        let mut r = Readings {
            alt: [400., 600.],
            hdg: [358., 4.],
            roll: [-177., 177.],
            pitch: [-3., 2.],
            ..Readings::default()
        };
        assert_eq!(r.compare(BOTH, BOTH, true, true, true).mask(), 0);
        r.alt[1] += 0.01;
        r.hdg[1] += 0.01;
        r.pitch[1] += 0.01;
        r.roll[1] -= 0.01;
        assert_eq!(
            r.compare(BOTH, BOTH, true, true, true).disagree,
            ALT | HDG | PIT | ROL
        );
        assert_eq!(r.compare(BOTH, BOTH, true, false, false).mask(), 0);
        assert_eq!(
            r.compare(BOTH, BOTH, false, true, false),
            Comparison {
                missing: HDG,
                disagree: PIT | ROL
            }
        );
    }

    #[test]
    fn loss_overrides_splits_even_on_the_unselected_side() {
        let r = Readings {
            ias: [122., 0.],
            alt: [3100., 0.],
            hdg: [180., 0.],
            pitch: [8., 0.],
            roll: [15., 0.],
        };
        for one_or_none in [[true, false], [false, true], [false, false]] {
            let c = r.compare(one_or_none, BOTH, true, true, true);
            assert_eq!(c.missing, IAS | ALT);
            assert_eq!(c.disagree, HDG | PIT | ROL);
            assert_eq!(
                r.compare(one_or_none, one_or_none, true, true, true).mask(),
                31
            );
        }
        let r = Readings {
            ias: [f64::NAN, 90.],
            ..Readings::default()
        };
        assert_eq!(r.compare(BOTH, BOTH, true, true, true).missing, IAS);
    }
}
