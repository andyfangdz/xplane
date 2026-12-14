//! Comparisons with a fixed operand order.
//!
//! The standard `f64::max`, `f64::min` and `f64::clamp` skip a NaN operand or
//! panic on one. The models here pass invalid readings as NaN and rely on what
//! each comparison then returns, so these helpers spell the order out.

/// The larger value: `b` only when `a < b`. If either operand is NaN the
/// result is `a`.
#[inline]
pub fn max<T: PartialOrd>(a: T, b: T) -> T {
    if a < b { b } else { a }
}

/// The smaller value: `b` only when `b < a`. If either operand is NaN the
/// result is `a`.
#[inline]
pub fn min<T: PartialOrd>(a: T, b: T) -> T {
    if b < a { b } else { a }
}

/// `value` held between `low` and `high`. A NaN `value` is returned as it is.
#[inline]
pub fn clamp<T: PartialOrd>(value: T, low: T, high: T) -> T {
    if value < low {
        low
    } else if high < value {
        high
    } else {
        value
    }
}

#[cfg(test)]
mod tests {
    use super::{clamp, max, min};

    #[test]
    fn nan_operands_follow_the_documented_order() {
        assert_eq!(max(1.0, 2.0), 2.0);
        assert_eq!(min(1.0, 2.0), 1.0);
        assert_eq!(max(1.0, f64::NAN), 1.0);
        assert_eq!(min(1.0, f64::NAN), 1.0);
        assert!(max(f64::NAN, 1.0).is_nan());
        assert!(min(f64::NAN, 1.0).is_nan());
        assert_eq!(clamp(5.0, 0.0, 1.0), 1.0);
        assert_eq!(clamp(-5.0, 0.0, 1.0), 0.0);
        assert!(clamp(f64::NAN, 0.0, 1.0).is_nan());
        assert_eq!(clamp(3, 0, 2), 2);
    }
}
