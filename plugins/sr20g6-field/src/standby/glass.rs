//! Listen to the standby pressure instruments, not the pilot ADC. Simulate
//! a separate inertial source from body motion. Only the optional magnetic
//! heading and automatic barometer setting use the primary avionics.
use super::{Ref, Runtime, Sim};
use crate::flight::num;

#[derive(Clone, Debug)]
pub struct Glass {
    pub baro: Ref,
    altitude: Ref,
    pitch: Ref,
    roll: Ref,
    rates: [Ref; 3],
    slip: Ref,
    heading: Ref,
    heading_failure: Ref,
    last_alt: Option<(f32, f32)>,
    trend: f32,
    pub available: bool,
    pub device: bool,
    pub draws: u64,
}

impl Default for Glass {
    fn default() -> Self {
        Self {
            baro: Ref::new("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_stby"),
            altitude: Ref::new("sim/cockpit2/gauges/indicators/altitude_ft_stby"),
            pitch: Ref::new("sim/flightmodel/position/theta"),
            roll: Ref::new("sim/flightmodel/position/phi"),
            rates: [
                Ref::new("sim/flightmodel/position/P"),
                Ref::new("sim/flightmodel/position/Q"),
                Ref::new("sim/flightmodel/position/R"),
            ],
            slip: Ref::new("sim/cockpit2/gauges/indicators/slip_deg"),
            heading: Ref::new("sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_pilot"),
            heading_failure: Ref::new("sim/operation/failures/rel_g_arthorz"),
            last_alt: None,
            trend: 0.,
            available: false,
            device: false,
            draws: 0,
        }
    }
}

impl Glass {
    pub fn bind(&mut self, sim: &dyn Sim) {
        self.available = true;
        for r in [
            &mut self.baro,
            &mut self.altitude,
            &mut self.pitch,
            &mut self.roll,
            &mut self.slip,
            &mut self.heading,
            &mut self.heading_failure,
        ]
        .into_iter()
        .chain(self.rates.iter_mut())
        {
            self.available &= r.bind(sim);
        }
    }

    pub fn clear(&mut self) {
        self.last_alt = None;
        self.trend = 0.;
    }

    // A filtered derivative of the standby altimeter. A change of setting
    // is not a climb. The six-second lookahead is from guide 9017846 p.12.
    pub fn update(&mut self, sim: &dyn Sim, live: bool, dt: f32) {
        if !self.available || !live || !(0.001..=0.25).contains(&dt) {
            self.clear();
            return;
        }
        let alt = self.altitude.scalar(sim);
        let pressure = self.baro.scalar(sim);
        if !alt.is_finite() || !pressure.is_finite() {
            self.clear();
            return;
        }
        if let Some((prev, baro)) = self.last_alt {
            if baro != pressure || (prev - alt).abs() > 100. {
                self.trend = 0.;
            } else {
                let projected = 6. * (alt - prev) / dt;
                self.trend += (projected - self.trend) * dt / (0.9 + dt);
            }
        }
        self.last_alt = Some((alt, pressure));
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Reading {
    pub attitude: Option<[f32; 3]>,
    pub heading: Option<f32>,
    pub alt: Option<f32>,
    pub ias: Option<f32>,
    pub baro: Option<f32>,
    pub sync: bool,
    pub trend_ft: f32,
}

pub fn read(rt: &Runtime) -> Reading {
    let sim = &*rt.sim;
    let s = &rt.standby;
    let g = &s.glass;
    if !s.bound || !g.available || !s.model.showing() {
        return Reading::default();
    }
    let failed = |i: usize| sim.get_i(s.faults[i].handle) == 6;
    let pitch = g.pitch.scalar(sim);
    let bank = g.roll.scalar(sim);
    let slip = g.slip.scalar(sim);
    let heading = g.heading.scalar(sim);
    let alt = g.altitude.scalar(sim);
    let ias = s.airspeed.scalar(sim);
    let baro = g.baro.scalar(sim);
    let feeding = rt.eis.last_baro.is_finite()
        && rt.eis.last_baro > 0.
        && rt.electrics.ready != 0.
        && (rt.electrics.volts[1] > 12. || rt.electrics.volts[2] > 12.);
    let attitude_ok = !failed(0)
        && pitch.is_finite()
        && bank.is_finite()
        && slip.is_finite()
        && g.rates.iter().all(|r| r.scalar(sim).abs() <= 300.);
    Reading {
        attitude: attitude_ok.then_some([pitch, bank, slip]),
        heading: (feeding && heading.is_finite() && g.heading_failure.integer(sim) != 6)
            .then_some(heading.rem_euclid(360.)),
        alt: (!failed(1) && (-1500. ..=55000.).contains(&alt)).then_some(alt),
        ias: (!failed(2) && ias.is_finite() && ias <= 500.).then_some(ias.max(0.)),
        baro: (27.999..=31.001).contains(&baro).then_some(baro),
        sync: feeding && (rt.eis.last_baro - f64::from(baro)).abs() < 0.0005,
        trend_ft: g.trend,
    }
}

pub fn publish(board: &mut crate::board::Board) {
    // The OBJ must revert to the two native panes on Field disable even
    // while the SDK still has a registered device. A flat battery or a
    // failed module, by contrast, continues to own the glass.
    board.value("standby_device", |rt| {
        num(rt.flight.enabled > 0.
            && rt.standby.glass.device
            && rt.standby.bound
            && rt.standby.glass.available)
    });
    board.value("standby_draws", |rt| rt.standby.glass.draws as f64);
    board.value("standby_knob_page", |rt| {
        f64::from(rt.standby.knob.page as u8)
    });
    board.value("standby_cursor", |rt| rt.standby.knob.cursor as f64);
    board.value("standby_detent", |rt| f64::from(rt.standby.knob.detents));
    board.value("standby_metric", |rt| rt.standby.knob.settings[0] as f64);
    board.value("standby_mbar", |rt| rt.standby.knob.settings[1] as f64);
    board.value("standby_barometer_adjusting", |rt| {
        num(rt.standby.knob.green_s > 0.)
    });
}
