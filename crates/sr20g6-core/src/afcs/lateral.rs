//! Timed lateral-mode advisories. Perspective+ Pilot's Guide
//! 190-02183-03, pp. 398–399 and 504. These only report an observed
//! flight director mode. They never issue a mode or heading command.

/// The two modes with a reminder in this installation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Flight director roll hold.
    Roll,
    /// Heading select with an unchanged heading bug.
    Heading,
}

impl Mode {
    fn seconds(self) -> f64 {
        match self {
            Self::Roll => 30.,
            Self::Heading => 600.,
        }
    }
}

/// Magnetic ground track and selected CDI course in degrees. Dots are
/// positive with the needle right of center. Source changes restart the
/// check, even when the new course happens to match the old one.
#[derive(Clone, Copy, Debug)]
pub struct Course {
    pub source: i32,
    pub track: f32,
    pub obs: f32,
    pub dots: f32,
}

impl Course {
    /// Is the track parallel to, or opening away from, the course line?
    /// Project the unit track onto the right normal of the selected course.
    /// Do not use heading or the sign of cross-track error from a different
    /// instrument. The sine works in either semicircle, including north.
    fn misses(self) -> bool {
        if !(0..=2).contains(&self.source)
            || !(0.0..=360.).contains(&self.track)
            || !(0.0..=360.).contains(&self.obs)
            || !(0.12..=2.51).contains(&self.dots.abs())
        {
            return false;
        }
        let across = (self.track - self.obs).to_radians().sin();
        across * self.dots.signum() <= f32::EPSILON * 2.
    }
}

/// COURSE SEL (11934-S57 p. 10). The manufacturer does not specify a
/// threshold or delay. Ignore the central 0.12 dot and require a half
/// second of consistent geometry to reject transitory source readbacks.
#[derive(Clone, Copy, Debug, Default)]
pub struct Intercept {
    previous: Option<Course>,
    seconds: f64,
}

impl Intercept {
    pub fn observe(&mut self, sample: Option<Course>, dt: f64) {
        if dt == 0. {
            return;
        }
        let Some(s) = sample.filter(|s| s.misses() && dt > 0. && dt <= 1.) else {
            *self = Self::default();
            return;
        };
        let same = self
            .previous
            .replace(s)
            .is_some_and(|p| p.source == s.source && p.dots.signum() == s.dots.signum());
        self.seconds = if same {
            (self.seconds + dt).min(0.5)
        } else {
            0.
        };
    }

    pub fn due(self) -> bool {
        self.seconds + 1e-7 >= 0.5
    }
}

/// A continuous interval of active guidance, in simulation time.
#[derive(Clone, Copy, Debug, Default)]
pub struct Watch {
    mode: Option<Mode>,
    bug: f32,
    elapsed: f64,
}

impl Watch {
    /// A heading of 360 and a heading of 0 identify the same position.
    /// Roll hold ignores the heading bug. A pause does not advance time.
    pub fn observe(&mut self, mode: Option<Mode>, bug: f32, dt: f64) {
        if dt == 0. {
            return;
        }
        let Some(active) = mode else {
            *self = Self::default();
            return;
        };
        if !(0. < dt && dt <= 1.) || (active == Mode::Heading && !(0.0..=360.).contains(&bug)) {
            *self = Self::default();
            return;
        }
        let bearing = if active == Mode::Roll || bug == 360. {
            0.
        } else {
            bug
        };
        if self.mode != mode || self.bug != bearing {
            // Only credit the interval between two matching samples.
            self.mode = mode;
            self.bug = bearing;
            self.elapsed = 0.;
        } else {
            self.elapsed = (self.elapsed + dt).min(active.seconds());
        }
    }

    /// Return the active advisory once the full interval has elapsed.
    pub fn due(self) -> Option<Mode> {
        self.mode.filter(|m| self.elapsed + 1e-7 >= m.seconds())
    }

    /// Time since selecting ROL, entering HDG or changing the selected
    /// heading. Stops at the applicable reminder threshold.
    pub fn seconds(self) -> f64 {
        self.elapsed
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Mode::{Heading, Roll};

    #[test]
    fn track_relative_to_the_course_line_including_north_and_reciprocals() {
        let mut s = Course {
            source: 0,
            track: 49.5,
            obs: 30.,
            dots: -2.5,
        };
        assert!(s.misses());
        s.obs = 355.;
        s.dots = 2.5;
        assert!(!s.misses());
        for (track, obs, dots, misses) in [
            (15., 350., 2.5, false),
            (350., 15., 2.5, true),
            (10., 100., -1.5, false),
            (270., 0., 1.5, true),
            (350., 10., -1.1, false),
            (180., 360., -1.1, true),
            (90., 90., 0.12, true),
            (0., 360., 2.5, true),
            (12., 12., 0.119, false),
            (21., 40., 17., false),
            (-1., 12., 1.5, false),
            (1., 370., -2.5, false),
            (f32::NAN, 34., 2., false),
            (10., 20., f32::NAN, false),
        ] {
            let raw = Course {
                source: 2,
                track,
                obs,
                dots,
            };
            assert_eq!(raw.misses(), misses, "{raw:?}");
        }
    }

    #[test]
    fn course_filters_brief_transitions_and_clears_with_lost_guidance() {
        for hz in [20, 60, 120] {
            let mut watch = Intercept::default();
            let mut s = Course {
                source: 0,
                track: 32.,
                obs: 300.,
                dots: -2.5,
            };
            let dt = 1. / f64::from(hz);
            for _ in 0..hz / 2 {
                watch.observe(Some(s), dt);
                assert!(!watch.due());
            }
            watch.observe(Some(s), dt);
            assert!(watch.due());
            watch.observe(None, 0.);
            assert!(watch.due());
            s.source = 2;
            watch.observe(Some(s), dt);
            assert!(!watch.due());
            watch.observe(Some(s), 0.5);
            assert!(watch.due());
            s.dots = 2.;
            watch.observe(Some(s), dt);
            assert!(!watch.due());
            s.dots = -2.;
            watch.observe(Some(s), dt);
            watch.observe(Some(s), 0.5);
            assert!(watch.due());
            watch.observe(None, dt);
            assert!(!watch.due());
        }
    }

    #[test]
    fn heading_requires_ten_continuous_minutes_since_the_last_heading_change() {
        let mut watch = Watch::default();
        for _ in 0..6000 {
            watch.observe(Some(Heading), 359., 0.1);
            assert_eq!(watch.due(), None);
        }
        for i in 0..6000 {
            watch.observe(Some(Heading), if i % 2 == 0 { 0. } else { 360. }, 0.1);
            assert_eq!(watch.due(), None);
        }
        watch.observe(Some(Heading), 0., 0.1);
        assert_eq!(watch.due(), Some(Heading));
        watch.observe(Some(Heading), 0., 0.5);
        assert_eq!(watch.due(), Some(Heading));
        watch.observe(Some(Heading), 1., 0.01);
        assert_eq!(watch.due(), None);
        assert_eq!(watch.seconds(), 0.);
    }

    #[test]
    fn roll_ignores_heading_and_does_not_inherit_elapsed_time() {
        let mut watch = Watch::default();
        for _ in 0..605 {
            watch.observe(Some(Heading), 125., 1.);
        }
        assert_eq!(watch.due(), Some(Heading));
        for i in 0..600 {
            watch.observe(Some(Roll), i as f32, 0.05);
            assert_eq!(watch.due(), None);
        }
        watch.observe(Some(Roll), f32::NAN, 0.05);
        assert_eq!(watch.due(), Some(Roll));
        watch.observe(None, 0., 0.);
        assert_eq!(watch.due(), Some(Roll));
        watch.observe(None, 0., 0.02);
        assert_eq!(watch.due(), None);
        watch.observe(Some(Roll), 0., 0.05);
        assert_eq!(watch.seconds(), 0.);
    }

    #[test]
    fn invalid_inputs_break_the_interval() {
        let mut watch = Watch::default();
        for (bug, dt) in [
            (f32::NAN, 1.),
            (-1., 1.),
            (361., 1.),
            (42., f64::NAN),
            (42., -1.),
            (42., 2.),
        ] {
            for _ in 0..601 {
                watch.observe(Some(Heading), 42., 1.);
            }
            assert_eq!(watch.due(), Some(Heading));
            watch.observe(Some(Heading), bug, dt);
            assert_eq!(watch.due(), None);
            assert_eq!(watch.seconds(), 0.);
        }
    }
}
