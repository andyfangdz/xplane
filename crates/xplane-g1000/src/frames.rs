//! Whole-frame dumps of the aircraft engine pages, for comparing a change to
//! the shared widgets against the frames it produced before.
//!
//! `cargo test -p xplane-g1000 --features c182,da40 -- --ignored aircraft_frames`
//! with `XPLANE_PATH` set to the simulator folder writes one
//! `<name>-<width>x<height>.bgra` file per frame (top-down blue, green, red,
//! alpha) into `G1000_FRAME_DIR`. Two runs agree when the files are equal.
use crate::{Page, ProFont, widgets::Renderer};
use std::{path::PathBuf, time::Duration};

fn save(name: &str, page: &Page) {
    let dir = PathBuf::from(std::env::var_os("G1000_FRAME_DIR").expect("G1000_FRAME_DIR"));
    let [w, h] = page.size;
    std::fs::write(
        dir.join(format!("{name}-{w}x{h}.bgra")),
        page.pixels().unwrap(),
    )
    .unwrap();
}

fn font() -> ProFont {
    ProFont::load(&PathBuf::from(
        std::env::var_os("XPLANE_PATH").expect("XPLANE_PATH"),
    ))
    .unwrap()
}

#[cfg(feature = "da40")]
#[test]
#[ignore = "needs XPLANE_PATH and G1000_FRAME_DIR"]
fn da40_aircraft_frames() {
    use crate::da40::{Atlas, BG, EngineDisplay, Lean, Readout, Sample};
    let mut renderer = Renderer::default();
    let atlas = Atlas::new(renderer.context(), &font());
    let cruise = Sample {
        map: 24.5,
        rpm: 2400.,
        oil: 195.,
        op: 62.,
        flow: 9.4,
        fp: 22.,
        amps: 18.,
        volt: 28.1,
        tanks: [14.5, 17.],
        egt: [1410., 1455., 1380., 1432.],
        cht: [372., 391., 365., 380.],
        remaining: 31.5,
        used: 8.5,
        speed: 132.,
        hours: 412.3,
        sensors: true,
        pressure: Readout::oil(62., true, 0.1),
    };
    let hot = Sample {
        oil: 250.,
        op: 20.,
        flow: 21.,
        fp: 37.,
        amps: 78.,
        volt: 31.5,
        tanks: [2., 24.],
        egt: [1210., 1755., 1680., 1532.],
        cht: [480., 505., 465., 310.],
        pressure: Readout::oil(20., true, 0.1),
        ..cruise
    };
    let dead = Sample::default();
    let mut assist = Lean::default();
    assist.toggle();
    assist.update(&cruise);
    assist.update(&Sample {
        flow: 9.0,
        egt: [1400., 1440., 1385., 1436.],
        ..cruise
    });
    let leaned = Sample {
        flow: 8.6,
        egt: [1385., 1420., 1370., 1425.],
        ..cruise
    };
    assist.update(&leaned);
    for (name, sample, lean) in [
        ("da40-cruise", &cruise, Lean::default()),
        ("da40-hot", &hot, Lean::default()),
        ("da40-dead", &dead, Lean::default()),
        ("da40-lean", &leaned, assist),
    ] {
        for full in [true, false] {
            let width = if full { 1024 } else { 151 };
            let mut page = Page::new([width, 768], BG, Duration::ZERO).unwrap();
            assert!(renderer.update(&mut page, |ui, layer| {
                ui.add(EngineDisplay {
                    atlas: &atlas,
                    sample,
                    lean: &lean,
                    full,
                    layer,
                });
            }));
            save(
                &format!("{name}-{}", if full { "page" } else { "strip" }),
                &page,
            );
        }
    }
}

#[cfg(feature = "c182")]
#[test]
#[ignore = "needs XPLANE_PATH and G1000_FRAME_DIR"]
fn c182_aircraft_frames() {
    use crate::{
        Layer,
        c182::{self, Input, Strip},
        widgets::InstrumentFont,
    };
    let mut renderer = Renderer::default();
    let font = InstrumentFont::new(renderer.context(), &font());
    let cruise = Input {
        mp: 22.5,
        rpm: 2350.,
        rpm_readout: 2350.,
        fflow: 12.4,
        oil_psi: 58.,
        oil_f: 188.,
        vac: 5.1,
        hours: 1234.5,
        gal_used: 14.2,
        gal_rem: 60.5,
        fuel: [29., 31.5],
        volts: [28.0, 27.9],
        amps: [6.5, 0.4],
        egt: [1380., 1422., 1405., 1391., 1440., 1415.],
        cht: [352., 371., 366., 348., 380., 359.],
        selected: 4,
        ..Default::default()
    };
    let assist = Input {
        assist: true,
        peak: 1462.,
        selected: 2,
        ..cruise
    };
    let low = Input {
        fuel: [3.5, 7.],
        fuel_low: [true, false],
        oil_psi: 12.,
        oil_f: 250.,
        volts: [23.4, 23.2],
        amps: [-14., 2.],
        cht: [352., 371., 466., 348., 505., 359.],
        vac: 2.9,
        ..cruise
    };
    for (name, input) in [
        ("c182-dead", &Input::default()),
        ("c182-cruise", &cruise),
        ("c182-assist", &assist),
        ("c182-low", &low),
        (
            "c182-low-flash",
            &Input {
                flash_off: true,
                ..low
            },
        ),
    ] {
        for (tag, kind) in [
            ("engine", c182::Page::Engine),
            ("lean", c182::Page::Lean),
            ("system", c182::Page::System),
        ] {
            let mut scene = Strip::default();
            c182::build(kind, input, &mut scene);
            let mut page = Page::new([153, 687], 0xff202020, Duration::ZERO).unwrap();
            assert!(renderer.update(&mut page, |ui, layer| {
                c182::paint_strip_layer(ui, &scene, Some(&font), [0, 55], layer);
            }));
            save(&format!("{name}-{tag}"), &page);
        }
    }
    for assist in [false, true] {
        for (i, scene) in c182::lean_softkeys(assist).iter().enumerate() {
            let mut page = Page::new([1024, 768], 0xff000000, Duration::ZERO).unwrap();
            assert!(renderer.update(&mut page, |ui, layer| {
                if layer == Layer::Indications {
                    c182::paint_strip(ui, scene, Some(&font), [0, 0]);
                }
            }));
            save(&format!("c182-keys-{assist}-{i}"), &page);
        }
    }
}
