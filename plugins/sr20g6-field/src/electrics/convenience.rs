//! G6 POH 7-57/58 and 11934-S56 pp. 3–5. The optional lighting controller is on the always-fed
//! convenience branch. No writes to X-Plane's door switches or locks.
use super::{Action, Board, Commands, Runtime, num};

const OFF: u8 = 0;
const AUTO: u8 = 1;
const ON: u8 = 2;
// The POH only specifies several minutes with aircraft power off.
const TIMEOUT_S: f64 = 180.;
// Door activation only. The supplement gives a different time for a key fob.
const DOOR_S: f64 = 60.;
const HALO_HEIGHT_M: f32 = 300. * 0.3048;

#[derive(Debug, Clone)]
pub(super) struct Controller {
    mode: u8,
    last: [bool; 3],
    remaining: f64,
    door_s: f64,
    lit: [bool; 4],
    halo: f64,
}

impl Default for Controller {
    fn default() -> Self {
        Self {
            mode: AUTO,
            last: [false; 3],
            remaining: TIMEOUT_S,
            door_s: 0.,
            lit: [false; 4],
            halo: 0.,
        }
    }
}

impl Controller {
    pub(super) fn select(&mut self, mode: u8) {
        if mode <= ON && self.mode != mode {
            self.mode = mode;
            self.remaining = TIMEOUT_S;
            if mode == OFF {
                self.door_s = 0.;
            } else if self.last[0] || self.last[1] {
                self.door_s = DOOR_S;
            }
        }
    }

    fn request(&mut self, doors: [bool; 3], aircraft_power: bool, dt: f64) -> [bool; 4] {
        let [left, right, cargo] = doors;
        let cabin = left || right;
        self.door_s = if !cabin || self.mode == OFF {
            0.
        } else if (left && !self.last[0]) || (right && !self.last[1]) {
            DOOR_S
        } else {
            (self.door_s - dt).max(0.)
        };
        let request = [self.mode == ON || cabin, cabin, cargo, self.door_s > 0.];
        let opened = doors.iter().zip(self.last).any(|(&now, was)| now && !was);
        self.last = doors;
        if aircraft_power || opened || self.mode == OFF || !request.contains(&true) {
            self.remaining = TIMEOUT_S;
        } else {
            self.remaining = (self.remaining - dt).max(0.);
        }
        if self.mode == OFF || self.remaining <= 0. {
            [false; 4]
        } else {
            request
        }
    }

    fn recognition(&self, bat1: bool, ground: bool, height: f32, photo: f32) -> f64 {
        // BAT 2 or external power alone does not substitute for the BAT 1 switch.
        let enabled = if bat1 {
            ground || (height.is_finite() && (0.0..HALO_HEIGHT_M).contains(&height))
        } else {
            self.door_s > 0.
        };
        if self.mode == OFF || !enabled {
            return 0.;
        }
        // Estimated night floor. A missing sensor must not extinguish the halos.
        if photo.is_finite() {
            f64::from(photo.clamp(0.2, 1.))
        } else {
            1.
        }
    }

    pub(super) fn output(&mut self, request: [bool; 4], halo: f64, powered: bool) {
        self.lit = if powered { request } else { [false; 4] };
        self.halo = if powered { halo } else { 0. };
    }
}

pub(super) fn demand(rt: &mut Runtime, bat1: bool, dt: f64) -> ([bool; 4], f64) {
    let doors = &rt.study.doors;
    let mut ratios = [0_f32; 3];
    if !doors.bound() || rt.sim.get_vf(doors.handle, 0, &mut ratios) != 3 {
        ratios = [0.; 3];
    }
    let e = &mut rt.electrics;
    let power = (0..3).any(|index| e.model.group_live(index));
    let lamps = e
        .convenience
        .request(ratios.map(|v| v.is_finite() && v > 0.01), power, dt);
    let sensor = |r: &super::Ref| {
        if r.bound() {
            r.scalar(&*rt.sim)
        } else {
            f32::NAN
        }
    };
    let halo = e.convenience.recognition(
        bat1,
        rt.refs.on_ground.integer(&*rt.sim) != 0,
        sensor(&e.height_agl),
        sensor(&e.photocell),
    );
    (lamps, halo)
}

pub(super) fn start(board: &mut Board, commands: &mut Commands) {
    for (key, title, mode) in [
        ("cabin_light_off", "SR20 convenience lights OFF", OFF),
        ("cabin_light_auto", "SR20 convenience lights AUTO", AUTO),
        ("cabin_light_on", "SR20 convenience lights ON", ON),
    ] {
        commands.add(key, title, Action::CabinLight(mode), false);
    }
    board.value("cabin_light_mode", |rt| {
        f64::from(rt.electrics.convenience.mode)
    });
    board.value("conv_remaining_s", |rt| rt.electrics.convenience.remaining);
    board.value("wingtip_remaining_s", |rt| rt.electrics.convenience.door_s);
    board.value("halo_level", |rt| rt.electrics.convenience.halo);
    for (index, key) in ["dome_lit", "steps_lit", "baggage_lit", "ground_lit"]
        .into_iter()
        .enumerate()
    {
        board.value(key, move |rt| num(rt.electrics.convenience.lit[index]));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn door_inputs_and_breaker_are_independent() {
        for bits in 0..8 {
            let doors = [bits & 1 != 0, bits & 2 != 0, bits & 4 != 0];
            for mode in [OFF, AUTO, ON] {
                let mut c = Controller::default();
                c.select(mode);
                let demand = c.request(doors, true, 0.1);
                let cabin = bits & 3 != 0;
                let expected = [
                    mode == ON || (mode == AUTO && cabin),
                    mode != OFF && cabin,
                    mode != OFF && doors[2],
                    mode != OFF && cabin,
                ];
                c.output(demand, 0.4, true);
                assert_eq!(c.lit, expected);
                assert_eq!(c.halo, 0.4);
                c.output(demand, 0.4, false);
                assert_eq!(c.lit, [false; 4]);
                assert_eq!(c.halo, 0.);
                c.output(demand, 0.4, true);
                assert_eq!(c.lit, expected);
            }
        }
    }

    #[test]
    fn permanent_feed_times_out_until_an_event() {
        let mut c = Controller::default();
        c.select(ON);
        let closed = [false; 3];
        for _ in 0..200 {
            assert!(c.request(closed, true, 1.)[0]);
        }
        for _ in 0..179 {
            assert!(c.request(closed, false, 1.)[0]);
        }
        assert_eq!(c.request(closed, false, 1.), [false; 4]);
        c.select(ON);
        assert_eq!(c.request(closed, false, 1.), [false; 4]);
        let open = [true, false, false];
        assert_eq!(c.request(open, false, 1.), [true, true, false, true]);
        for _ in 0..181 {
            c.request(open, false, 1.);
        }
        assert_eq!(c.request(open, false, 1.), [false; 4]);
        assert!(c.request(open, true, 1.)[0]);
    }

    #[test]
    fn door_timeout_is_independent_of_height_and_master_power() {
        let left = [true, false, false];
        let cargo = [true, false, true];
        for power in [false, true] {
            let mut c = Controller::default();
            assert!(c.request(left, power, 0.1)[3]);
            for _ in 0..59 {
                assert!(c.request(left, power, 1.)[3]);
            }
            assert_eq!(c.recognition(false, true, 0., 0.5), 0.5);
            assert_eq!(c.request(cargo, power, 1.), [true, true, true, false]);
            assert_eq!(c.recognition(false, true, 0., 1.), 0.);
            assert_eq!(c.recognition(true, true, 100., 1.), 1.);
            assert!(c.request([true; 3], power, 0.1)[3]);
            assert!(!c.request([false; 3], power, 0.1)[3]);
            assert_eq!(c.recognition(false, true, 0., 1.), 0.);
        }
    }

    #[test]
    fn automatic_halo_height_and_dimming() {
        let mut c = Controller::default();
        for mode in [ON, AUTO, OFF] {
            c.select(mode);
            let lit = mode != OFF;
            assert_eq!(
                c.recognition(true, false, 91.43, 0.75),
                if lit { 0.75 } else { 0. }
            );
            assert_eq!(c.recognition(true, false, 91.44, 1.), 0.);
            assert_eq!(c.recognition(true, false, 91.45, 1.), 0.);
            assert_eq!(c.recognition(true, false, f32::NAN, 1.), 0.);
            assert_eq!(
                c.recognition(true, true, f32::NAN, f32::NAN),
                if lit { 1. } else { 0. }
            );
            assert_eq!(c.recognition(true, true, 0., -1.) > 0., lit);
            assert_eq!(c.recognition(false, true, 0., 1.), 0.);
        }
    }
}
