//! Offline pictures of the three windows with sample data, for review.
//!
//! `SR20G6_PREVIEW_DIR=<folder> cargo test -p sr20g6-field --features preview preview -- --ignored`
//! with an `XPLM_64.dll` on PATH (the headless `xphost-sdk` build will do)
//! writes `<name>-<width>x<height>.bgra` files there (top-down rows of blue,
//! green, red and alpha); `tools/sr20g6/preview_png.py` turns them into PNG.
use super::*;
use crate::{
    board::Board, breaker_panel, commands::Commands, electrics, panel, runtime::testing,
    sim::fake::FakeSim,
};
use sr20g6_ui::{page::Page, theme, view::ViewState};
use std::{
    path::{Path, PathBuf},
    rc::Rc,
    time::Duration,
};
use xplane_g1000::{Layer, Page as Raster, widgets::Renderer};

/// Rasterise one window page at `size` and write it to the preview folder.
fn render(folder: &Path, name: &str, size: [u16; 2], page: &Page) {
    let mut renderer = Renderer::default();
    theme::apply(renderer.context());
    let c = theme::CANVAS;
    let background = u32::from_be_bytes([255, c.r(), c.g(), c.b()]);
    let mut raster = Raster::new(size, background, Duration::ZERO).expect("page size");
    let mut state = ViewState::default();
    // Grids and panels settle their sizes over the first frames.
    for _ in 0..4 {
        assert!(renderer.update(&mut raster, |ui, layer| {
            if layer == Layer::Indications {
                state.show(ui, page);
            }
        }));
    }
    let pixels = raster.pixels().expect("rasterised page");
    let path = folder.join(format!("{name}-{}x{}.bgra", size[0], size[1]));
    std::fs::write(&path, pixels).expect("write preview");
}

/// An aircraft in cruise with both batteries and alternators on line.
fn cruising() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = testing::runtime();
    let mut board = Board::default();
    let mut commands = Commands::default();
    electrics::start(&mut rt, &mut board, &mut commands);
    start(&mut rt, &mut Board::default(), &mut Commands::default());
    rt.flight.enabled = 1.0;
    rt.flight.matched = 1.0;
    rt.flight.active = 1.0;
    rt.flight.have_sample = true;
    sim.set_float(rt.electrics.capacity.name, 0, 240.0);
    sim.with(rt.electrics.charge.name, |v| {
        v.f[0] = 240.0;
        v.f[1] = 200.0;
    });
    sim.with(rt.electrics.switches.name, |v| {
        v.i[0] = 1;
        v.i[1] = 1;
    });
    electrics::step(&mut rt, 0.05);
    let f = &mut rt.flight;
    f.running = 1.0;
    f.rpm = 2500.0;
    f.map_inhg = 24.3;
    f.gph = 9.8;
    f.fuel_pressure = 24.6;
    f.oil_f = 196.0;
    f.lb = 2912.4;
    f.pa = 6500.0;
    f.oat = 4.5;
    f.ias = 131.0;
    f.tas = 146.0;
    f.fpm = -120.0;
    f.power_pct = 69.0;
    f.fuel_gal = [21.4, 20.9];
    f.cht_f = [372.0, 388.0, 441.0, 469.0];
    f.egt_f = [1342.0, 1360.0, 1371.0, 1338.0];
    f.condition.hours = 412.36;
    f.condition.oil_qt = 6.25;
    f.condition.inspection_hours = 38.4;
    f.condition.fouling = 0.04;
    f.condition.wear = 0.118;
    f.loss = 0.012;
    f.cruise_valid = 1.0;
    f.cruise.power_pct = 70.0;
    f.cruise.ktas = 147.0;
    f.cruise.gph = 10.1;
    f.cruise.flow_valid = true;
    f.climb_valid = 1.0;
    f.climb.kias = 96.0;
    f.climb.fpm = 710.0;
    f.climb_flow = 17.6;
    rt.eis.registered = 1.0;
    rt.eis.oil_psi = 62.0;
    rt.eis.standby_baro.bind(&*sim);
    sim.set_float(
        "sim/cockpit2/gauges/actuators/barometer_setting_in_hg_stby",
        0,
        29.92,
    );
    sim.set_int("sim/cockpit2/autopilot/flight_director_mode", 0, 2);
    sim.set_int("sim/cockpit2/autopilot/heading_mode", 0, 13);
    sim.set_int("sim/cockpit2/autopilot/altitude_mode", 0, 6);
    sim.set_int(
        "sim/cockpit2/radios/actuators/HSI_source_select_pilot",
        0,
        2,
    );
    sim.set_int("sim/cockpit2/autopilot/nav_status", 0, 2);
    for _ in 0..40 {
        step(&mut rt, 1.0);
    }
    sim.set_int("sim/cockpit2/autopilot/altitude_mode", 0, 5);
    for _ in 0..25 {
        step(&mut rt, 1.0);
    }
    sim.set_int("sim/cockpit2/autopilot/heading_mode", 0, 1);
    step(&mut rt, 1.0);
    rt.study.glide = 89.2;
    rt.study.maneuver = 110.6;
    (rt, sim)
}

#[test]
#[ignore = "writes pictures to SR20G6_PREVIEW_DIR"]
fn preview() {
    let folder = PathBuf::from(
        std::env::var_os("SR20G6_PREVIEW_DIR").expect("set SR20G6_PREVIEW_DIR to a folder"),
    );
    std::fs::create_dir_all(&folder).unwrap();
    let systems = [W as u16, H as u16];
    let (mut rt, _sim) = cruising();
    for (tab, name) in TABS.iter().enumerate() {
        rt.study.tab = tab as i32;
        render(
            &folder,
            &format!("systems-{tab}-{}", name.to_lowercase()),
            systems,
            &page(&rt),
        );
    }
    // The walkaround on the ramp, with samples taken and the dipstick out.
    let (mut ramp, sim) = cruising();
    ramp.flight.running = 0.0;
    ramp.flight.park = 1.0;
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    ramp.study.water.bind(&*sim);
    operate(&mut ramp, 4);
    operate(&mut ramp, 5);
    operate(&mut ramp, 8);
    ramp.study.draw_time = 1.2;
    operate(&mut ramp, 9);
    operate(&mut ramp, 12);
    ramp.study.cups[2] = 2;
    ramp.study.tab = RAMP;
    render(
        &folder,
        "systems-0-walkaround-parked",
        systems,
        &page(&ramp),
    );
    // Smallest allowed size: the content scrolls.
    rt.study.tab = PANEL;
    render(
        &folder,
        "systems-1-electrical-small",
        [W as u16, (H / 2) as u16],
        &page(&rt),
    );
    rt.study.tab = RAMP;
    rt.flight.have_sample = false;
    render(&folder, "systems-waiting", systems, &page(&rt));
    rt.flight.have_sample = true;

    // Breakers: one pulled, one tripped, one shorted.
    electrics::toggle(&mut rt, sr20g6_core::elec::Breaker::Pitot as i32);
    electrics::step(&mut rt, 0.05);
    rt.electrics.open[sr20g6_core::elec::Breaker::Com2 as usize] = 2.0;
    rt.electrics.shorted[sr20g6_core::elec::Breaker::Strobe as usize] = 1.0;
    let breakers = [breaker_panel::W as u16, breaker_panel::H as u16];
    render(&folder, "breakers", breakers, &breaker_panel::page(&rt));

    let log = [panel::WIDTH as u16, panel::HEIGHT as u16];
    render(&folder, "log-engine", log, &panel::page(&rt));
    rt.panel.comparing = true;
    render(&folder, "log-comparison", log, &panel::page(&rt));
}
