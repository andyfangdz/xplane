//! SR20 G6 11934-S57 pp. 2, 23–24 and Garmin 190-02183-03 pp. 490–491.
//! Only the bank scale has ESP limit indicators. The simulator drives
//! the servos. A displayed limit is not a measurement of stick force.

/// SR20 limits take precedence over the generic SR2x pitch envelope.
pub fn within_engagement(pitch: f32, bank: f32) -> bool {
    pitch.abs() <= 30. && bank.abs() <= 75.
}

/// Garmin uses GPS height when available. On loss of integrity, measured
/// true airspeed still permits roll protection. An unknown height with a
/// valid fix is not a loss-of-integrity event.
pub fn airborne(tas_kt: f64, gps: Option<(f64, f64)>) -> bool {
    let moving = tas_kt.is_finite() && tas_kt > 50.;
    match gps {
        None => moving,
        Some((ground_kt, agl_ft)) => {
            agl_ft.is_finite()
                && agl_ft > 200.
                && (moving || (ground_kt.is_finite() && ground_kt > 30.))
        }
    }
}

/// The two markers have separate engagement and release angles.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum BankScale {
    #[default]
    Hidden,
    Ready,
    Left,
    Right,
}

impl BankScale {
    /// Pitch and bank in degrees, positive up and right. None resets the
    /// protection history on a power interruption, AP coupling or AP DISC.
    pub fn sample(&mut self, attitude: Option<(f32, f32)>) {
        let Some((pitch, bank)) = attitude else {
            *self = Self::Hidden;
            return;
        };
        *self = if !within_engagement(pitch, bank) {
            Self::Hidden
        } else if bank > 45. || (bank > 30. && *self == Self::Right) {
            Self::Right
        } else if bank < -45. || (bank < -30. && *self == Self::Left) {
            Self::Left
        } else {
            Self::Ready
        };
    }

    /// Magnitudes in degrees. Zero means omit both marks.
    pub fn limits(self) -> [u8; 2] {
        match self {
            Self::Hidden => [0, 0],
            Self::Ready => [45, 45],
            Self::Left => [30, 45],
            Self::Right => [45, 30],
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn single_side_migrates_and_releases_only_at_thirty() {
        let mut b = BankScale::default();
        for sign in [1., -1.] {
            let active = if sign > 0. { [45, 30] } else { [30, 45] };
            for (bank, expected) in [
                (45., [45, 45]),
                (45.01, active),
                (75., active),
                (44., active),
                (30.01, active),
                (30., [45, 45]),
                (39., [45, 45]),
                (46., active),
            ] {
                b.sample(Some((0., bank * sign)));
                assert_eq!(b.limits(), expected, "{bank} {sign}");
            }
            b.sample(None);
            assert_eq!(b.limits(), [0, 0]);
            b.sample(Some((0., 39. * sign)));
            assert_eq!(b, BankScale::Ready);
        }
    }

    #[test]
    fn limits_do_not_survive_invalid_attitude_or_exceedance() {
        let mut b = BankScale::default();
        for sign in [-1., 1.] {
            for (pitch, bank) in [
                (30.01, 40.),
                (0., 75.01),
                (f32::NAN, 0.),
                (0., f32::INFINITY),
            ] {
                b.sample(Some((sign * 30., sign * 75.)));
                assert!(matches!(b, BankScale::Left | BankScale::Right));
                b.sample(Some((sign * pitch, sign * bank)));
                assert_eq!(b, BankScale::Hidden);
                b.sample(Some((sign * 20., sign * 40.)));
                assert_eq!(b, BankScale::Ready);
            }
        }
    }

    #[test]
    fn height_and_speed_are_strict_and_loss_of_fix_is_distinct() {
        assert!(!airborne(70., Some((120., 200.))));
        assert!(!airborne(50., Some((30., 201.))));
        assert!(airborne(50., Some((30.1, 201.))));
        assert!(airborne(50.1, Some((0., 200.1))));
        assert!(!airborne(51., Some((60., f64::NAN))));
        assert!(!airborne(f64::NAN, Some((f64::INFINITY, 300.))));
        assert!(!airborne(50., None));
        assert!(airborne(51., None));
    }
}
