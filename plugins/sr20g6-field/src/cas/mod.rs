//! Crew alerting: gathers each message's condition from the aircraft's own
//! models, runs the alerting logic in [`sr20g6_core::cas`], starts the
//! chimes and publishes the list for cards and the Systems window.
//!
//! Nothing here keeps a second copy of a model: bus voltages, alternator and
//! battery alerts and the fuel levels come from the electrical network, the
//! engine readings and their failure flags from the engine page sampling,
//! and the plugin's own alert conditions from the Systems state.
use crate::{
    board::Board,
    commands::{Action, Commands},
    electrics,
    runtime::Runtime,
    sim::Ref,
};
use sr20g6_core::{
    cas::{COUNT, Cas, Faults, Id, Level, Sample},
    eis::limits::{self, Band},
    elec::Breaker,
};
use std::sync::Arc;

pub mod outside;
pub mod sound;

/// The pilot display's rightmost softkey, which the window takes over while
/// it is drawn there.
pub const SOFTKEY: &str = "sim/GPS/g1000n1_softkey12";
/// The pilot display's FMS knob, which moves the Alerts window's cursor, and
/// the step each command makes down the list.
pub const KNOB: [(&str, i32); 4] = [
    ("sim/GPS/g1000n1_fms_outer_up", 1),
    ("sim/GPS/g1000n1_fms_outer_down", -1),
    ("sim/GPS/g1000n1_fms_inner_up", 1),
    ("sim/GPS/g1000n1_fms_inner_down", -1),
];
/// The simulator's own Alerts window in its overlay dataref.
const STOCK_ALERTS: i32 = 1;
/// The acknowledge command's number among the Systems commands, past the
/// window's own buttons.
pub const BUTTON: usize = 100;
/// Lines published as datarefs.
pub const LINES: usize = 12;

/// Crew alerting state.
pub struct State {
    /// The message list, acknowledgement and tone schedule.
    pub cas: Cas,
    /// The simulator's stall warning annunciator.
    pub stall: Ref,
    /// Displays that can show the window, PFD then MFD.
    pub display: [bool; 2],
    /// Tones the simulator accepted.
    pub played: f64,
    /// Draws of the window on either display.
    pub draws: f64,
    /// The window is drawn on the pilot display, so its softkey is ours.
    pub on_pfd: bool,
    /// The simulator's own Alerts window has been open under ours.
    pub under: bool,
    /// AUX – System Status. These counters are independent of CAS.
    pub ann_test: bool,
    pub test_chimes: u64,
    pub test_played: u64,
    /// The tone, built once.
    pub pcm: Arc<[u8]>,
    /// What another program's displays sound, or have us sound.
    pub outside: outside::Outside,
}

impl Default for State {
    fn default() -> Self {
        Self {
            cas: Cas::default(),
            stall: Ref::new("sim/cockpit2/annunciators/stall_warning"),
            display: [false; 2],
            played: 0.0,
            draws: 0.0,
            on_pfd: false,
            under: false,
            ann_test: false,
            test_chimes: 0,
            test_played: 0,
            pcm: sound::double_chime().into(),
            outside: outside::Outside::default(),
        }
    }
}

/// Severity of a model value, NaN when the model is not running.
fn level_or_lost(ready: bool, value: f64) -> f64 {
    if ready { value } else { f64::NAN }
}

/// 1 or 0, or NaN when unknown.
fn flag(known: bool, on: bool) -> f64 {
    if !known {
        f64::NAN
    } else if on {
        1.0
    } else {
        0.0
    }
}

/// This frame's conditions, read from the models that own them.
pub fn sample(rt: &Runtime) -> Sample {
    let sim = &*rt.sim;
    let el = &rt.electrics;
    let e = &rt.eis;
    let f = &rt.flight;
    let a = &rt.study.alerts;
    let ready = el.ready != 0.0;
    let fed = |b: Breaker| electrics::fed(rt, b);
    let pfd = (fed(Breaker::PfdA) || fed(Breaker::PfdB)) && e.pfd_fail.integer(sim) != 6;
    let mfd = (fed(Breaker::MfdA) || fed(Breaker::MfdB)) && e.mfd_fail.integer(sim) != 6;
    // The engine readings drop out with the engine data path or their own
    // sensor; every other message stays.
    let engine = e.registered != 0.0 && !e.bad_gea;
    let cht = if engine && !e.bad_cht {
        f.cht_f.iter().copied().fold(f64::NAN, f64::max)
    } else {
        f64::NAN
    };
    let rpm = if engine && !e.bad_rpm {
        f.rpm
    } else {
        f64::NAN
    };
    let rpm_level = match limits::rpm(rpm, &e.delays) {
        Band::Red => 3.0,
        _ => 0.0,
    };
    let fuel = ready && engine;
    let master = ready && el.avionics.bound() && el.avionics.integer(sim) != 0;
    // A dead circuit and an external failure can each remove a path.
    // Don't infer navigation loss from the absence of an active leg.
    let lost = |breaker| {
        !fed(breaker)
            || el
                .consumers
                .iter()
                .any(|c| c.a == breaker && c.fault.external(sim))
    };
    let faults = if master && (pfd || mfd) && e.registered != 0.0 {
        Faults {
            gps: el
                .gps_faults([&e.gps1, &e.gps2].map(|r| if r.bound() { r.integer(sim) } else { 0 })),
            // X1000 couples the native primary fault to both displays'
            // position solution. The aircraft's receiver practice faults
            // leave that flag clear when a usable path remains.
            position_lost: e.gps1.bound() && e.gps1.integer(sim) == 6,
            gia: [Breaker::Gia1, Breaker::Gia2].map(lost),
            com: [Breaker::Com1, Breaker::Com2].map(lost),
            xpdr: lost(Breaker::Xpndr),
        }
    } else {
        Faults::default()
    };
    Sample {
        powered: ready && (pfd || mfd),
        in_air: e.in_air,
        oil: a.oil,
        oil_f: if engine && !e.bad_oil_t {
            f.oil_f
        } else {
            f64::NAN
        },
        cht_f: cht,
        rpm: rpm_level,
        fuel_side: el.fuel_side.map(|v| level_or_lost(fuel, v)),
        fuel_total: level_or_lost(fuel, el.low_total),
        imbalance: level_or_lost(fuel, el.imbalance),
        bus: el.alert.map(|v| level_or_lost(ready && engine, v)),
        co: a.co,
        stall: flag(rt.cas.stall.bound(), rt.cas.stall.integer(sim) != 0),
        brake: a.brake,
        starter: a.starter,
        batt: level_or_lost(ready && engine, el.battery_alert),
        alt: el.alternator.map(|v| level_or_lost(ready && engine, v)),
        avionics: flag(ready && el.avionics.bound(), el.avionics.integer(sim) != 0),
        heat_fail: a.heat,
        heat_reqd: a.required,
        overspeed: a.overspeed,
        stall_available: flag(ready, electrics::stall_detector(rt)),
        park: a.park,
        // POH 3A-15: AVIONICS FAN 2 cools the PFD, FAN 1 the MFD.
        fan: [
            flag(ready, fed(Breaker::Fan2)),
            flag(ready, fed(Breaker::Fan1)),
        ],
        faults,
        display: [pfd, mfd],
        ap_miscompare: crate::instruments::comparison::miscompare(rt),
        deviation: crate::instruments::comparison::deviation(rt),
        no_adc_modes: crate::instruments::comparison::no_adc_modes(rt),
        ap_pfd: crate::instruments::comparison::different_sources(rt, pfd),
        lateral_reminder: rt.instruments.lateral.watch.due(),
        course_missed: rt.instruments.lateral.intercept.due(),
        engine_rpm: rpm,
        flap_pct: if ready { f.flaps } else { f64::NAN },
        fpm: if e.bad_adc { f64::NAN } else { f.fpm },
    }
}

/// Advance by one frame and start a tone when one is due.
pub fn step(rt: &mut Runtime, dt: f64) {
    outside::step(rt, dt);
    let s = sample(rt);
    rt.cas.display = s.display;
    for (unit, powered) in s.display.iter().enumerate() {
        if !powered && rt.cas.cas.window_on(unit == 0) {
            rt.cas.cas.dismiss(unit == 0);
        }
    }
    check_test_page(rt);
    let alert = rt.cas.cas.update(dt, &s) && !rt.cas.outside.sounds_alerts();
    let test =
        !alert && rt.cas.ann_test && s.display[1] && dt > 0. && rt.cas.cas.reserve_test_chime();
    if test {
        rt.cas.test_chimes += 1;
    }
    if alert || test {
        let pcm = Arc::clone(&rt.cas.pcm);
        if rt.sim.play_chime(&pcm, sound::HZ) {
            if alert {
                rt.cas.played += 1.0;
            } else {
                rt.cas.test_played += 1;
            }
        }
    }
}

/// Removing the visible cancel key also stops the repeating test.
/// Leave the tail of a double chime already on the bus to finish.
fn check_test_page(rt: &mut Runtime) {
    use crate::eis::logic::{current_view, system_status};
    if rt.cas.ann_test && !system_status(rt, current_view(rt, false)) {
        rt.cas.ann_test = false;
    }
}

/// Before each frame: with the plugin off, another aircraft loaded or a
/// replay running, nothing is alerting. The list is forgotten so no stale
/// message or tone survives into the next flight. A pause keeps it.
pub fn hold(rt: &mut Runtime) {
    check_test_page(rt);
    let away = rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.replay.integer(&*rt.sim) != 0;
    if away && (rt.cas.cas.has_alerts() || rt.cas.cas.any_window() || practice_count(rt) > 0.0) {
        clear(rt);
    }
    // Another of the simulator's windows opened in the same place, or CLR
    // closed the one underneath: ours goes with it.
    let stock = stock_open(rt);
    let cas = &mut rt.cas;
    if !cas.cas.window_on(true) {
        cas.under = false;
    } else if cas.on_pfd && cas.under && !stock {
        cas.cas.dismiss(true);
        cas.under = false;
    } else {
        cas.under |= stock;
    }
}

/// Whether the simulator has its own Alerts window open on the pilot display.
fn stock_open(rt: &Runtime) -> bool {
    let overlay = &rt.eis.pilot_overlay;
    overlay.bound() && overlay.integer(&*rt.sim) == STOCK_ALERTS
}

/// Press of the pilot display's ALERTS softkey while the alerting window is
/// drawn there. True when the simulator should act on the press too.
///
/// Its own Alerts window opens and closes with ours, underneath and in the
/// same place: the simulator then puts away whatever else it had open there,
/// and closing ours does not uncover it. With no message of the aircraft's
/// the key is the simulator's alone and shows the messages it keeps itself,
/// such as airspace ahead, which no dataref gives.
pub fn key(rt: &mut Runtime) -> bool {
    if !rt.cas.cas.has_alerts() {
        return true;
    }
    let was = rt.cas.cas.window_on(true);
    rt.cas.cas.press();
    let open = rt.cas.cas.window_on(true);
    open != was && open != stock_open(rt)
}

/// The acknowledge command and the Systems window's button: the same as the
/// softkey. With the messages on the multifunction display alone there is no
/// window of the simulator's to open.
pub fn press(rt: &mut Runtime) {
    if !rt.cas.on_pfd || (rt.cas.cas.window_on(false) && !rt.cas.cas.window_on(true)) {
        rt.cas.cas.press_on(false);
    } else if key(rt) {
        // The plugin is busy with this press, so its own handler for the
        // softkey stands aside and the simulator gets the command.
        let softkey = rt.sim.find_command(SOFTKEY);
        rt.sim.command_once(softkey);
    }
}

/// Where the aircraft presents alerts and accepts acknowledgement.
pub fn shown_here(_rt: &Runtime, pilot: bool, view: sr20g6_core::eis::View) -> bool {
    use sr20g6_core::eis::View;
    match view {
        View::Power => pilot,
        View::BackupStrip => true,
        _ => false,
    }
}

/// Turn a knob on the display carrying the list. Both knob rings scroll.
pub fn turn(rt: &mut Runtime, pilot: bool, index: usize) -> bool {
    let used = (!pilot || rt.cas.on_pfd) && rt.cas.cas.window_on(pilot);
    if used && let Some(&(_, step)) = KNOB.get(index) {
        rt.cas.cas.scroll_on(pilot, step);
    }
    used
}

/// Forget this flight's messages and practice faults. Counters stay.
pub fn clear(rt: &mut Runtime) {
    rt.cas.ann_test = false;
    rt.cas.cas.clear();
    rt.cas.outside.acknowledge();
    rt.cas.on_pfd = false;
    rt.cas.under = false;
}

/// A published line: message number (1 based, table order) plus 100 times
/// the level plus 1000 when acknowledged; 0 for an empty line.
pub fn line_code(rt: &Runtime, i: usize) -> f64 {
    rt.cas.cas.lines().get(i).map_or(0.0, |e| {
        (e.id.index() + 1) as f64
            + 100.0 * e.level as u8 as f64
            + if e.acked { 1000.0 } else { 0.0 }
    })
}

/// 0 Alerts, 1 Advisory, 2 Caution, 3 Warning, 4 Message.
pub fn softkey_code(rt: &Runtime) -> f64 {
    let cas = &rt.cas.cas;
    match cas.pending_level() {
        Some(level) => f64::from(level as u8),
        None if cas.message_pending() => 4.0,
        None => 0.0,
    }
}

fn message_mask(rt: &Runtime, include: impl Fn(&sr20g6_core::cas::Notice) -> bool) -> f64 {
    f64::from(
        rt.cas
            .cas
            .messages()
            .iter()
            .filter(|m| include(m))
            .fold(0, |bits, m| bits | m.id.bit()),
    )
}

/// Toggle a practice fault by message number, 1 based.
pub fn practice(rt: &mut Runtime, number: f32) {
    let n = number.round();
    if n >= 1.0 && n <= COUNT as f32 {
        rt.cas.cas.toggle_practice(Id::ALL[n as usize - 1]);
    }
}

/// Number of practice faults set.
pub fn practice_count(rt: &Runtime) -> f64 {
    rt.cas.cas.practice.iter().filter(|&&p| p != 0).count() as f64
}

/// Bind the stall annunciator, publish the values and the acknowledge
/// command. False refuses to load.
pub fn start(rt: &mut Runtime, board: &mut Board, commands: &mut Commands) -> bool {
    let sim = rt.sim.clone();
    rt.cas.stall.bind(&*sim);
    commands.add(
        "cas_ack",
        "Crew alerts: acknowledge and open the Alerts window, or close it",
        Action::Study(BUTTON),
        false,
    );
    let count = |level: Level| move |rt: &Runtime| rt.cas.cas.count(level) as f64;
    let mut ok = board.value("cas_warnings", count(Level::Warning))
        && board.value("cas_cautions", count(Level::Caution))
        && board.value("cas_advisories", count(Level::Advisory))
        && board.value("cas_unacked", |rt| rt.cas.cas.unacked() as f64)
        && board.value("cas_softkey", softkey_code)
        && board.value("cas_window", |rt| {
            f64::from(u8::from(rt.cas.cas.any_window()))
        })
        && board.value("cas_window_pfd", |rt| {
            f64::from(u8::from(rt.cas.cas.window_on(true)))
        })
        && board.value("cas_window_mfd", |rt| {
            f64::from(u8::from(rt.cas.cas.window_on(false)))
        })
        && board.value("cas_cursor_pfd", |rt| rt.cas.cas.cursor_on(true) as f64)
        && board.value("cas_cursor_mfd", |rt| rt.cas.cas.cursor_on(false) as f64)
        && board.value("cas_message_active", |rt| message_mask(rt, |m| m.active))
        && board.value("cas_message_pending", |rt| message_mask(rt, |m| !m.acked))
        && board.value("cas_message_cleared", |rt| message_mask(rt, |m| !m.active))
        && board.value("cas_cursor", |rt| rt.cas.cas.cursor() as f64)
        && board.value("ann_test", |rt| f64::from(u8::from(rt.cas.ann_test)))
        && board.value("ann_test_chimes", |rt| rt.cas.test_chimes as f64)
        && board.value("ann_test_played", |rt| rt.cas.test_played as f64)
        && board.value("cas_chimes", |rt| rt.cas.cas.chimes as f64)
        && board.value("cas_played", |rt| rt.cas.played)
        && board.value("cas_draws", |rt| rt.cas.draws)
        && board.writable("cas_practice", practice_count, practice)
        && board.writable(
            "cas_sounded_outside",
            |rt| f64::from(u8::from(rt.cas.outside.sounds_alerts())),
            |rt, on| rt.cas.outside.set_alerts(on),
        )
        && board.writable(
            "ap_disconnect_tone",
            |rt| rt.cas.outside.tone(),
            |rt, tone| rt.cas.outside.set_tone(tone),
        );
    for i in 0..LINES {
        ok = ok && board.value(&format!("cas_line_{i}"), move |rt| line_code(rt, i));
    }
    ok
}

#[cfg(test)]
mod tests;
