//! Current and bus voltage gauges of the full engine page.
//!
//! Alt 1, Alt 2 and Batt 1 are in amperes, Ess, M1 and M2 in volts. Battery
//! current is positive while charging and negative while discharging.
use super::{
    display::{BAND_GREEN, Band, Fmt, Pen, limits, warning_color},
    scene::{Tape, Tick},
};
use crate::runtime::Runtime;
use sr20g6_core::eis::{GRAY, RED, WHITE, YELLOW, limits::Scale};
use xplane_g1000::widgets::LinearScale;

pub(super) fn electrical(p: &mut Pen, rt: &Runtime, timers: &limits::Timers) {
    use limits::{Bus, Source};
    const SOURCES: [Source; 3] = [Source::Alt1, Source::Alt2, Source::Battery];
    const BUSES: [Bus; 3] = [Bus::Essential, Bus::Main1, Bus::Main2];
    const TITLES: [&str; 6] = ["Alt 1", "Alt 2", "Batt 1", "Ess", "M1", "M2"];
    const CENTERS: [f32; 6] = [721.0, 767.0, 817.0, 882.0, 931.0, 981.0];
    const TOP: f32 = 341.0;
    const BOTTOM: f32 = 424.0;
    // Garmin 190-02183-03 Rev A, SR20 Fig 3-5 puts +42 and +39 at 42% and
    // 39% on equal rails. Use the common 2..100 A green range from POH 2-10
    // despite its 75/40 A parenthetical scale captions.
    const ALTERNATOR: Scale = Scale {
        low: 0.0,
        high: 100.0,
        green_low: 2.0,
        green_high: 100.0,
    };
    let e = &rt.eis;
    p.label(772.0, 311.0, 8, WHITE, "Current (A)");
    p.label(934.0, 311.0, 8, WHITE, "Bus Volts (V)");
    for i in 0..6 {
        let amps = i < 3;
        let index = if amps { i } else { i - 3 };
        let scale = if amps {
            if i == 2 {
                limits::BATTERY_SCALE
            } else {
                ALTERNATOR
            }
        } else {
            limits::VOLTS_SCALE
        };
        let cx = CENTERS[i];
        let x = cx + 8.0;
        let [low, high, green_low, green_high] =
            [scale.low, scale.high, scale.green_low, scale.green_high].map(|v| v as f32);
        let tick = |value: f32, ink| Tick {
            value,
            length: 16.0,
            thickness: 2.0,
            ink,
        };
        // The bands stand left of a rail closed by a stub at each end.
        let mut tape = Tape {
            x: x - 1.0,
            scale: LinearScale {
                range: [low, high],
                positions: [BOTTOM, TOP],
            },
            bands: vec![(green_low, green_high, BAND_GREEN)],
            band_width: -8.0,
            rail_width: 2.0,
            pointer: [0.0, 16.0, 5.0],
            ticks: vec![tick(high, GRAY), tick(low, GRAY)],
        };
        p.label(cx, 333.0, 8, WHITE, TITLES[i]);
        if amps {
            tape.bands.push((low, green_low, YELLOW));
            if i == 2 {
                tape.ticks.push(tick(0.0, GRAY));
                p.label(x + 8.0, tape.scale.position(0.0) + 5.0, 7, WHITE, "0");
            }
        } else {
            // Red limit ticks on the essential bus, low amber bands on the
            // main buses. The voltage digits use the same limits.
            tape.ticks.push(tick(green_high, RED));
            if BUSES[index] == Bus::Essential {
                tape.ticks.push(tick(green_low, RED));
            } else {
                tape.bands.push((low, green_low, YELLOW));
            }
        }
        let raw = if amps {
            e.current_a[index]
        } else {
            e.bus_v[index]
        };
        let band = if amps {
            limits::amps(raw, SOURCES[index], timers)
        } else {
            limits::volts(raw, BUSES[index])
        };
        let failed = e.bad_gea || band == Band::Invalid;
        p.tape(tape, GRAY, (!failed).then_some((raw, warning_color(band))));
        if failed {
            p.flag(cx, 395.0, 17.0, 53.0);
            continue;
        }
        // Clamp only the pointer travel; the digits keep an off-scale value.
        // A discharge under half an ampere reads 0, not -0.
        let digits = if amps {
            if raw.abs() < 0.5 { 0.0 } else { raw.round() }
        } else {
            raw
        };
        p.number(
            cx,
            446.0,
            11,
            limits::readout(band),
            if amps { Fmt::Signed } else { Fmt::Tenths },
            digits,
        );
    }
}
