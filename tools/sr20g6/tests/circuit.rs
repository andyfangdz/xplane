//! Test-only connector between the Field trial's existing takeoff and
//! landing pilots. One process per flight, no simulator bindings. Lines
//! carry observations in, pilot requests out. All distances are feet
//! in the runway frame. Positive cross-track is to the right.
use std::io::{self, BufRead, Write};

const RADIUS: f64 = 3500.;
const CRUISE_FT: f64 = 1550.;
const FINAL_FT: f64 = 1200.;

fn wrap(x: f64) -> f64 {
    (x + 180.).rem_euclid(360.) - 180.
}

fn slew(prev: f64, target: f64, limit: f64) -> f64 {
    prev + (target - prev).clamp(-limit, limit)
}

#[derive(Default, PartialEq, Debug, Copy, Clone)]
enum Leg {
    #[default]
    Climb,
    Outbound,
    Downwind,
    Inbound,
    Intercept,
    Final,
}

struct Pilot {
    leg: Leg,
    turn: f64,
    elevator: f64,
    roll: f64,
    power: f64,
    flaps: f64,
    boost: bool,
    trim_mix: bool,
    level_time: f64,
    previous: f64,
    climb_path: Option<f64>,
    approach_kias: f64,
    brisk_reduction: bool,
    meter_hold: bool,
}

impl Pilot {
    fn new(elevator: f64) -> Self {
        Self {
            leg: Leg::Climb,
            turn: 0.,
            elevator,
            roll: 0.,
            power: 0.7,
            flaps: 0.5,
            boost: true,
            trim_mix: false,
            level_time: 0.,
            previous: 0.,
            climb_path: None,
            approach_kias: 118.,
            brisk_reduction: false,
            meter_hold: false,
        }
    }

    fn horizontal(&mut self, along: f64, cross: f64, height: f64, speed: f64, angle: f64) -> f64 {
        // Roll out a few degrees early, allowing the bank to decay.
        match self.leg {
            Leg::Climb if along > 10500. && height > CRUISE_FT - 80. && speed > 155. => {
                self.turn = along;
                self.leg = Leg::Outbound;
            }
            Leg::Outbound if angle > 171. && angle < 230. => self.leg = Leg::Downwind,
            Leg::Downwind if along < -22000. => {
                self.turn = along;
                self.leg = Leg::Inbound;
            }
            Leg::Inbound if (angle > 353. || angle < 25.) && cross < 1500. => {
                self.leg = Leg::Intercept;
            }
            Leg::Intercept if along > -16500. && cross.abs() < 130. && wrap(angle).abs() < 5. => {
                self.leg = Leg::Final
            }
            _ => {}
        }
        let (course, bank) = match self.leg {
            Leg::Climb | Leg::Intercept | Leg::Final => ((-0.024 * cross).clamp(-20., 20.), 0.),
            Leg::Downwind => (180. + (0.024 * (cross - 2. * RADIUS)).clamp(-20., 20.), 0.),
            Leg::Outbound | Leg::Inbound => {
                let x = along - self.turn;
                let y = RADIUS - cross;
                let tangent = x.atan2(y).to_degrees();
                let radial = x.hypot(y) - RADIUS;
                let bank = (speed * speed / (32.174 * RADIUS)).atan().to_degrees();
                (tangent + (0.022 * radial).clamp(-23., 23.), bank)
            }
        };
        (bank + 1.5 * wrap(course - angle)).clamp(-25., 25.)
    }

    fn run(&mut self, v: [f64; 18]) -> Result<[f64; 7], &'static str> {
        if !v.iter().all(|x| x.is_finite()) {
            return Err("nonfinite observation");
        }
        let [
            now,
            along,
            cross,
            height,
            ground_fps,
            angle,
            kias,
            pitch,
            bank,
            beta,
            gamma,
            p,
            q,
            r,
            throttle,
            mixture,
            shaft,
            handle,
        ] = v;
        if self.previous != 0. && !(0.0001..0.55).contains(&(now - self.previous)) {
            return Err("clock gap");
        }
        let dt = if self.previous > 0. {
            (now - self.previous).min(0.15)
        } else {
            0.04
        };
        self.previous = now;
        if !(27.0..2400.).contains(&height)
            || !(66.0..164.).contains(&kias)
            || pitch.abs() > 16.
            || bank.abs() > 34.
            || along.abs() > 48500.
            || cross.abs() > 9900.
            || !(90.0..302.).contains(&ground_fps)
        {
            return Err("circuit envelope");
        }
        let goal = self.horizontal(along, cross, height, ground_fps, angle.rem_euclid(360.));
        let bank_error = goal - bank;
        self.roll = (self.roll + 0.006 * bank_error * dt).clamp(-0.13, 0.13);
        let roll = (self.roll + 0.033 * bank_error - 0.008 * p).clamp(-0.46, 0.46);
        let yaw = (-0.026 * beta - 0.012 * r + 0.003 * goal).clamp(-0.31, 0.31);
        let back = self.leg == Leg::Downwind;
        let base = self.leg == Leg::Inbound;
        let intercept = matches!(self.leg, Leg::Intercept | Leg::Final);
        let inbound = (back && along < -3500.) || base || intercept;
        if self.leg == Leg::Climb && height >= 450. && kias >= 92. {
            self.flaps = 0.;
        }
        if height > 1100. && !inbound {
            self.boost = false;
        }
        if inbound {
            self.boost = true;
            if kias <= 106. && self.flaps < 0.5 {
                self.flaps = 0.5;
            }
            if intercept && kias < 94. {
                self.flaps = 1.;
            }
        }
        if !(0.0..1.001).contains(&handle)
            || (self.flaps == 1. && kias > 100.)
            || (self.flaps == 0.5 && kias > 117.)
        {
            return Err("unexpected flap condition");
        }
        // The test holds power in the climb. Once level, regulate
        // speed with the throttle and path angle with the elevator.
        let descent = ((-along - 7000.) / 10000.).clamp(0., 1.);
        let target = if intercept {
            (50. - along * 3_f64.to_radians().tan()).min(FINAL_FT)
        } else if inbound {
            CRUISE_FT + descent * (FINAL_FT - CRUISE_FT)
        } else {
            CRUISE_FT
        };
        let climb = self.leg == Leg::Climb && height < CRUISE_FT - 120.;
        let normal = if self.flaps > 0. {
            (1.5 + 0.27 * (kias - 90.)).clamp(0.25, 5.2)
        } else {
            (4. + 0.24 * (kias - 102.)).clamp(0.3, 6.5)
        };
        let target_gamma = if intercept {
            (-3. + 0.055 * (target - height)).clamp(-6., 1.)
        } else {
            (0.022 * (target - height)).clamp(-3.5, if climb { normal } else { 4. })
        };
        // Keep the takeoff pilot's path through the 50-foot screen.
        // Slew into the acceleration climb instead of pitching directly
        // to the target for level acceleration on the next frame.
        let path = if climb {
            let x = slew(self.climb_path.unwrap_or(gamma), target_gamma, 0.68 * dt);
            self.climb_path = Some(x);
            x
        } else {
            self.climb_path = None;
            target_gamma
        };
        let diff = path - gamma;
        self.elevator = (self.elevator + 0.036 * diff * dt).clamp(-0.34, 0.46);
        let pull = (self.elevator + 0.049 * diff - 0.016 * q - 0.08 * (pitch - 11.).max(0.))
            .clamp(-0.5, 0.67);
        let target_speed = if intercept {
            79.
        } else if inbound {
            96.
        } else {
            118.
        };
        // The approach speed is a moving aim point. A sudden 22-knot
        // change caused a windmilling undershoot and a large change in
        // thrust at flap deployment.
        self.approach_kias = if self.brisk_reduction && back && inbound {
            // A separate power-change comparison keeps the original
            // downwind input while retaining the gradual final approach.
            target_speed
        } else {
            slew(self.approach_kias, target_speed, 0.85 * dt)
        };
        // The gradual transition only briefly crosses the recorded
        // low-power window. A separate comparison sets a fixed lever
        // once on downwind. RPM, pressure, fuel and EGT remain outputs.
        if back && inbound && (along <= -6720. || kias <= 103.) {
            self.meter_hold = false;
        }
        let demand = if climb {
            1.
        } else if self.meter_hold && back && inbound {
            // Keep the speed controller from winding up during the hold.
            self.approach_kias = kias;
            self.power = 0.356;
            self.power
        } else {
            let err = self.approach_kias - kias;
            self.power = (self.power + 0.003 * err * dt).clamp(0.24, 0.86);
            (self.power + 0.023 * err).clamp(0.12, 1.)
        };
        let lever = slew(throttle, demand, 0.16 * dt);
        // A single, bounded mixture excursion during stable low-power
        // flight. Restore full rich before descending or adding power.
        if back
            && !inbound
            && !self.boost
            && (height - CRUISE_FT).abs() < 100.
            && (kias - target_speed).abs() < 5.
            && (35.0..70.).contains(&shaft)
        {
            self.level_time += dt;
            if self.level_time > 5. {
                self.trim_mix = true;
            }
        }
        if inbound || !back || shaft > 73. || lever > 0.83 || along < 600. {
            self.trim_mix = false;
        }
        let mix = slew(mixture, if self.trim_mix { 0.8 } else { 1. }, 0.07 * dt);
        Ok([
            pull,
            roll,
            yaw,
            lever,
            mix,
            self.flaps,
            f64::from(self.boost),
        ])
    }
}

fn main() -> Result<(), &'static str> {
    let mut pilot = None;
    let (brisk, meter) = match std::env::args().nth(1).as_deref() {
        Some("--brisk") => (true, false),
        Some("--meter") => (false, true),
        None => (false, false),
        _ => return Err("invalid downwind profile"),
    };
    for line in io::stdin().lock().lines() {
        let line = line.map_err(|_| "input")?;
        let values: Vec<f64> = line
            .split_ascii_whitespace()
            .map(str::parse)
            .collect::<Result<Vec<_>, _>>()
            .map_err(|_| "sample")?;
        if values.len() != 19 || !values[18].is_finite() {
            return Err("input length or initial elevator");
        }
        let p = pilot.get_or_insert_with(|| {
            let mut pilot = Pilot::new(values[18]);
            pilot.brisk_reduction = brisk;
            pilot.meter_hold = meter;
            pilot
        });
        let out = p.run(values[..18].try_into().map_err(|_| "width")?)?;
        println!(
            "{:?} {} {} {} {} {} {} {}",
            p.leg, out[0], out[1], out[2], out[3], out[4], out[5], out[6]
        );
        io::stdout().flush().map_err(|_| "output")?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample() -> [f64; 18] {
        [
            1., 0., 0., 100., 139., 0., 83., 5., 0., 0., 3., 0., 0., 0., 1., 1., 99., 0.5,
        ]
    }

    #[test]
    fn handoff_preserves_the_departure_path() {
        let mut pilot = Pilot::new(0.32);
        let mut x = sample();
        x[3] = 48.;
        x[6] = 79.;
        x[7] = 10.47;
        x[10] = 6.13;
        let controls = pilot.run(x).unwrap();
        assert!((controls[0] - 0.32).abs() < 0.01);
        for _ in 0..20 {
            x[0] += 0.1;
            let old = pilot.climb_path.unwrap();
            x[10] = old;
            pilot.run(x).unwrap();
            let change = old - pilot.climb_path.unwrap();
            assert!((0.02..0.105).contains(&change));
        }
    }

    #[test]
    fn transitions_follow_position_and_track() {
        let mut p = Pilot::new(0.2);
        p.horizontal(15200., 0., 600., 157., 0.);
        assert_eq!(p.leg, Leg::Climb);
        let bank = p.horizontal(17200., 0., 1500., 186., 0.);
        assert!(bank > 15. && bank < 22.);
        assert_eq!(p.leg, Leg::Outbound);
        for a in [30_f64, 90., 144., 170.] {
            let x = 17200. + RADIUS * a.to_radians().sin();
            let y = RADIUS * (1. - a.to_radians().cos());
            assert!((p.horizontal(x, y, 1550., 186., a) - bank).abs() < 0.01);
        }
        p.horizontal(17400., 7000., 1550., 184., 178.);
        assert_eq!(p.leg, Leg::Downwind);
        assert!(p.horizontal(0., 7230., 1550., 188., 180.) > 0.);
        p.horizontal(-22100., 7000., 1200., 166., 180.);
        assert_eq!(p.leg, Leg::Inbound);
        p.horizontal(-23000., 200., 1200., 166., 355.);
        assert_eq!(p.leg, Leg::Intercept);
        assert!(p.horizontal(-18400., 155., 1080., 135., 0.) < 0.);
        p.horizontal(-15500., 10., 870., 134., 359.);
        assert_eq!(p.leg, Leg::Final);
    }

    #[test]
    fn no_early_cleanup_or_leaning_at_high_power() {
        let mut p = Pilot::new(0.2);
        let mut x = sample();
        let y = p.run(x).unwrap();
        assert_eq!(y[3..], [1., 1., 0.5, 1.]);
        x[0] += 0.1;
        x[3] = 700.;
        assert_eq!(p.run(x).unwrap()[5], 0.5);
        x[0] += 0.1;
        x[6] = 93.;
        assert_eq!(p.run(x).unwrap()[5], 0.);
        p.leg = Leg::Downwind;
        x[2] = 7000.;
        x[1] = 10400.;
        x[3] = 1550.;
        x[4] = 201.;
        x[5] = 180.;
        x[6] = 118.;
        x[14] = 0.7;
        for i in 0..140 {
            x[0] += 0.1;
            if i == 70 {
                x[16] = 55.;
            }
            let y = p.run(x).unwrap();
            if i < 120 {
                assert_eq!(y[4], 1.);
            }
            if i == 139 {
                assert!(y[4] < 1.);
            }
        }
        x[0] += 0.1;
        x[16] = 90.;
        x[15] = 0.85;
        assert!(p.run(x).unwrap()[4] > 0.85);
    }

    #[test]
    fn fixed_lever_is_a_single_bounded_downwind_interval() {
        for early in [false, true] {
            let mut pilot = Pilot::new(0.1);
            pilot.leg = Leg::Downwind;
            pilot.power = 0.66;
            pilot.flaps = 0.;
            pilot.meter_hold = true;
            let mut x = sample();
            x[1] = -3400.;
            x[2] = 7000.;
            x[3] = 1550.;
            x[5] = 180.;
            x[6] = 118.;
            x[14] = 0.66;
            assert!(pilot.run(x).unwrap()[3] > 0.63);
            x[1] = -3510.;
            for i in 0..145 {
                x[0] += 0.1;
                x[1] -= 20.;
                x[6] -= 0.09;
                let cmd = pilot.run(x).unwrap();
                assert!((x[14] - cmd[3]).abs() <= 0.016001);
                x[14] = cmd[3];
                if i > 22 {
                    assert_eq!(x[14], 0.356);
                }
            }
            if early {
                x[6] = 102.;
            } else {
                x[1] = -6730.;
            }
            x[0] += 0.1;
            let cmd = pilot.run(x).unwrap();
            assert!(!pilot.meter_hold && (cmd[3] - 0.356).abs() <= 0.016001);
            x[0] += 0.1;
            x[6] = 104.;
            pilot.run(x).unwrap();
            assert!(!pilot.meter_hold);
        }
    }

    #[test]
    fn approach_does_not_immediately_command_idle() {
        let mut pilot = Pilot::new(0.1);
        pilot.leg = Leg::Downwind;
        pilot.power = 0.66;
        pilot.flaps = 0.;
        let mut v = sample();
        v[1] = -3610.;
        v[2] = 7000.;
        v[3] = 1550.;
        v[5] = 180.;
        v[6] = 118.;
        v[14] = 0.66;
        for _ in 0..10 {
            v[0] += 0.1;
            let u = pilot.run(v).unwrap();
            v[14] = u[3];
            assert!(u[3] > 0.63 && u[3] < 0.66);
            assert_eq!(&u[4..], &[1., 0., 1.]);
        }
        pilot.brisk_reduction = true;
        for _ in 0..20 {
            v[0] += 0.1;
            v[14] = pilot.run(v).unwrap()[3];
        }
        assert!(v[14] < 0.36);
    }

    #[test]
    fn rejects_stale_or_corrupt_telemetry() {
        let mut p = Pilot::new(0.);
        let mut x = sample();
        p.run(x).unwrap();
        assert!(p.run(x).is_err());
        x[0] += 0.04;
        x[3] = f64::NAN;
        assert!(p.run(x).is_err());
        x[3] = 400.;
        x[8] = 42.;
        assert!(p.run(x).is_err());
    }
}
