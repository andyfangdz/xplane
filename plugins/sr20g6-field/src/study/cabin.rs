//! Environmental panel, POH 11934-005 Reissue A, 7-63 to 7-65.
//! The valves describe a flow path. The handbook does not calibrate mass
//! flow, outlet shares, cabin temperature, mist or alternate static pressure.
use super::{Board, Ref, Runtime, electrics};
use crate::flight::num;
use sr20g6_core::elec::Breaker;

/// Positions in the study command list, independent of the window layout.
pub(super) const FIRST: i32 = 26;
pub(super) const RECIRC: i32 = FIRST + 4;

#[derive(Clone, Debug)]
pub(super) struct Cabin {
    mix: Ref,
    dimmer: Ref,
    brightness: f64,
    pub(super) powered: bool,
    pub(super) blower: f64,
    pub(super) hot: f64,
    pub(super) ac: bool,
    pub(super) can_recirc: bool,
    pub(super) recirc: bool,
    // Panel, panel/foot, panel/foot/windshield, windshield.
    pub(super) outlet: u8,
}

impl Default for Cabin {
    fn default() -> Self {
        Self {
            mix: Ref::new("laminar/sr22/temp_control"),
            dimmer: Ref::new("sim/cockpit2/electrical/instrument_brightness_ratio_auto"),
            brightness: 0.0,
            powered: false,
            blower: 0.0,
            hot: 0.0,
            ac: false,
            can_recirc: false,
            recirc: false,
            outlet: 0,
        }
    }
}

impl Cabin {
    pub(super) fn floor(&self) -> bool {
        matches!(self.outlet, 1 | 2)
    }

    pub(super) fn windshield(&self) -> bool {
        matches!(self.outlet, 2 | 3)
    }

    fn lamp(&self, selected: bool) -> f64 {
        self.brightness * num(self.powered && selected)
    }
}

pub(super) fn sample(rt: &mut Runtime) {
    let sim = &*rt.sim;
    let powered = electrics::fed(rt, Breaker::CabinAir);
    let fan = powered && electrics::fed(rt, Breaker::CabinFan);
    let (speed, requested) =
        electrics::cabin_request(&mut rt.electrics, sim, rt.flight.running != 0.0);
    let cooling =
        requested && electrics::fed(rt, Breaker::AcCond) && electrics::fed(rt, Breaker::AcCompr);

    let c = &mut rt.study.cabin;
    // XLua may register the knob datarefs after the aircraft loads.
    for data in [&mut c.mix, &mut c.dimmer] {
        if !data.bound() {
            data.bind(sim);
        }
    }
    c.powered = powered;
    let mut light = [0.0];
    c.brightness = if c.dimmer.bound()
        && sim.get_vf(c.dimmer.handle, 4, &mut light) == 1
        && light[0].is_finite()
    {
        f64::from(light[0].clamp(0.0, 1.0))
    } else {
        0.0
    };
    c.blower = if fan { speed } else { 0.0 };
    c.ac = c.blower > 0.0 && cooling;
    let mix = if c.mix.bound() {
        c.mix.scalar(sim)
    } else {
        f32::NAN
    };
    // OFF is ram air. At a fan detent the temperature demand sets the
    // hot/cold blend, except that A/C closes the hot side completely.
    c.hot = if c.blower > 0.0 && !c.ac && (0.0..=1.0).contains(&mix) {
        f64::from(mix)
    } else {
        0.0
    };
    // Allow for float roundoff at the full-cool stop, well below one
    // .025 knob increment. Regaining availability requires a new press.
    c.can_recirc = c.ac && mix.abs() < 0.0001;
    c.recirc &= c.can_recirc;
}

pub(super) fn press(rt: &mut Runtime, button: i32) {
    if super::click_blocked(rt) {
        return;
    }
    // A knob can have moved since the last flight loop.
    sample(rt);
    let c = &mut rt.study.cabin;
    if !c.powered {
        return;
    }
    if (FIRST..RECIRC).contains(&button) {
        c.outlet = (button - FIRST) as u8;
    } else if button == RECIRC && c.can_recirc {
        c.recirc = !c.recirc;
    }
}

pub(super) fn publish(board: &mut Board) -> bool {
    for (index, key) in [
        "vent_panel_lamp",
        "vent_feet_lamp",
        "vent_split_lamp",
        "vent_defrost_lamp",
    ]
    .into_iter()
    .enumerate()
    {
        if !board.value(key, move |rt| {
            let c = &rt.study.cabin;
            c.lamp(c.outlet as usize == index)
        }) {
            return false;
        }
    }
    board.value("cabin_blower", |rt| rt.study.cabin.blower)
        && board.value("cabin_outlet", |rt| f64::from(rt.study.cabin.outlet))
        && board.value("hot_air_ratio", |rt| rt.study.cabin.hot)
        && board.value("cabin_ac", |rt| num(rt.study.cabin.ac))
        && board.value("cabin_controller", |rt| num(rt.study.cabin.powered))
        && board.value("cabin_recirc", |rt| num(rt.study.cabin.recirc))
        && board.value("cabin_recirc_available", |rt| {
            num(rt.study.cabin.can_recirc)
        })
        && board.value("cabin_floor_open", |rt| num(rt.study.cabin.floor()))
        && board.value("cabin_defrost_open", |rt| num(rt.study.cabin.windshield()))
        && board.value("vent_ac_lamp", |rt| rt.study.cabin.lamp(rt.study.cabin.ac))
        && board.value("vent_recirc_lamp", |rt| {
            rt.study.cabin.lamp(rt.study.cabin.recirc)
        })
}
