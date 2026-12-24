//! Everything the plugin knows about the aircraft, in one value.
//!
//! Each part of the plugin keeps its own state in a field named after it and
//! reaches the simulator only through `sim`. A test builds the same value
//! around a simulator held in memory.
use crate::{
    airframe, breaker_panel, cas, eis, electrics, engine,
    flight::{Flight, Refs},
    instruments, panel,
    sim::Sim,
    sound, standby, study,
};
use std::rc::Rc;

/// The plugin's state.
pub struct Runtime {
    /// The simulator. Clone the handle to keep it while changing other fields.
    pub sim: Rc<dyn Sim>,
    /// What was sampled from the aircraft this frame.
    pub flight: Flight,
    /// The datarefs the plugin cannot run without.
    pub refs: Refs,
    /// Engine deck, propeller linkage and the corrections applied to the simulator.
    pub engine: engine::State,
    /// Airspeed calibration and the stall-warning schedule.
    pub instruments: instruments::State,
    /// Propeller installation loss and brake authority.
    pub airframe: airframe::State,
    /// The engine-log window.
    pub panel: panel::State,
    /// The electrical network and what follows it in the simulator.
    pub electrics: electrics::State,
    /// The MD302 standby module.
    pub standby: standby::State,
    /// The systems window, ramp items, cabin and braking log.
    pub study: study::State,
    /// The circuit breaker window.
    pub cbpanel: breaker_panel::State,
    /// The engine and weight-and-balance pages on the displays.
    pub eis: eis::State,
    /// The crew alerting system.
    pub cas: cas::State,
    /// The engine and propeller sound.
    pub sound: sound::State,
}

impl Runtime {
    /// A plugin that has not started, attached to a simulator.
    pub fn new(sim: Rc<dyn Sim>) -> Self {
        Self {
            sim,
            flight: Flight::default(),
            refs: Refs::default(),
            engine: engine::State::default(),
            instruments: instruments::State::default(),
            airframe: airframe::State::default(),
            panel: panel::State::default(),
            electrics: electrics::State::default(),
            standby: standby::State::default(),
            study: study::State::default(),
            cbpanel: breaker_panel::State::default(),
            eis: eis::State::default(),
            cas: cas::State::default(),
            sound: sound::State::default(),
        }
    }
}

#[cfg(test)]
pub mod testing {
    //! A runtime around a simulator held in memory.
    use super::Runtime;
    use crate::sim::fake::FakeSim;
    use std::rc::Rc;

    /// A runtime and the simulator behind it, with the SR20 G6 loaded and the
    /// required datarefs found. Every dataref exists and reads zero until the
    /// test sets it.
    pub fn runtime() -> (Runtime, Rc<FakeSim>) {
        let sim = Rc::new(FakeSim::new());
        sim.with("sim/aircraft/view/acf_ICAO", |value| {
            value.b = b"SR20".to_vec()
        });
        let mut rt = Runtime::new(sim.clone());
        rt.refs.bind(&*sim).expect("every dataref exists");
        (rt, sim)
    }
}
