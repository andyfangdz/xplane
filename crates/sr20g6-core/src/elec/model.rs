// Index loops keep the arrays' fixed order of evaluation and summation.
#![allow(clippy::needless_range_loop)]

use super::{
    Alternator, BREAKERS, Battery, Breaker, FUSE_RATING, Fuse, Inputs, Net, Node, group_of,
};
use crate::num::{clamp, max};

const NODES: usize = Node::COUNT;
const CBS: usize = Breaker::COUNT;
const FUSES: usize = Fuse::COUNT;

#[derive(Clone, Copy)]
struct Link {
    a: Node,
    b: Node,
    ohms: f64,
    fuse: Option<Fuse>,
    closed: bool,
}

impl Link {
    fn through(&self, v: &[f64; NODES]) -> f64 {
        if self.closed {
            (v[self.a as usize] - v[self.b as usize]) / self.ohms
        } else {
            0.0
        }
    }
}

struct Diode {
    a: Node,
    b: Node,
    fuse: Fuse,
}

const DIODES: [Diode; 4] = [
    Diode {
        a: Node::Mdb1,
        b: Node::Mdb2,
        fuse: Fuse::Tie,
    },
    Diode {
        a: Node::Mdb1,
        b: Node::Edb,
        fuse: Fuse::EssMdb1,
    },
    Diode {
        a: Node::Mdb2,
        b: Node::Edb,
        fuse: Fuse::EssMdb2,
    },
    Diode {
        a: Node::Relay,
        b: Node::Edb,
        fuse: Fuse::EssBat,
    },
];
const DIODE_OHMS: f64 = 0.004;
const SOURCE_OHMS: f64 = 0.005;
const EXTERNAL_OHMS: f64 = 0.02;
const STARTER_OHMS: f64 = 0.085;
// Contactor coils hold from their own battery: amps at 28 V, estimated.
const BAT1_COIL: f64 = 0.6;
const BAT2_COIL: f64 = 0.3;

// Thresholds sit above the solver's rounding, which reaches a milliamp
// through the milliohm links.
const SLACK: f64 = 0.01;
const MOST: i32 = 96;

/// Changes `state` only if nothing else has changed in this pass.
fn set<T: PartialEq>(changed: &mut bool, state: &mut T, value: T) {
    if !*changed && *state != value {
        *state = value;
        *changed = true;
    }
}

fn alt_node(i: usize) -> Node {
    if i != 0 { Node::Mdb2 } else { Node::Mdb1 }
}

fn alt_field(i: usize) -> Breaker {
    if i != 0 {
        Breaker::Alt2Field
    } else {
        Breaker::Alt1Field
    }
}

fn alt_fuse(i: usize) -> Fuse {
    if i != 0 { Fuse::Alt2 } else { Fuse::Alt1 }
}

/// Loads requested on each breaker, amps at 28 V.
struct Demand {
    want: [f64; CBS],
    electronic: [bool; CBS],
}

impl Demand {
    fn unit(&mut self, cb: Breaker, a: f64) {
        self.want[cb as usize] += a;
        self.electronic[cb as usize] = true;
    }

    fn plain(&mut self, cb: Breaker, a: f64) {
        self.want[cb as usize] += a;
    }
}

/// The whole 28 VDC network with its breakers, fuses, batteries and
/// alternators.
#[derive(Clone, Debug)]
pub struct Model {
    /// BAT 1 is an aircraft battery rated at the one-hour rate: 11 Ah in AMM
    /// 24-00 (the POH says 10). BAT 2 is two small sealed batteries, which
    /// are rated over twenty hours. BAT 1 holds every bus at 24 V or more
    /// with the avionics on (AMM 24-30 and 5-30). BAT 2 alone reads 23 to
    /// 25 V on the essential bus (POH 4-6).
    pub battery: [Battery; 2],
    /// ALT 1 and ALT 2.
    pub alternator: [Alternator; 2],
    /// Breaker pulled by the pilot.
    pub pulled: [bool; CBS],
    /// Breaker tripped by overload.
    pub tripped: [bool; CBS],
    /// Circuit shorted, a training fault.
    pub shorted: [bool; CBS],
    /// Fuse blown.
    pub blown: [bool; FUSES],
    /// Breaker thermal store.
    pub heat: [f64; CBS],
    /// Fuse thermal store.
    pub fuse_heat: [f64; FUSES],
    // Results of the last step.
    /// Node volts.
    pub v: [f64; NODES],
    /// Amps through each breaker.
    pub amps: [f64; CBS],
    /// Amps drawn through the breakers on each node.
    pub bus_amps: [f64; NODES],
    /// Amps through each fuse.
    pub fuse_amps: [f64; FUSES],
    /// Node is powered.
    pub live: [bool; NODES],
    /// Breaker is closed and its bus powered.
    pub fed: [bool; CBS],
    /// BAT 1 relay closed.
    pub relay_bat1: bool,
    /// BAT 2 relay closed.
    pub relay_bat2: bool,
    /// External power relay closed.
    pub relay_external: bool,
    /// Starter relay closed.
    pub relay_start: bool,
    /// The starter collapsed the bus and stays out until the key is released.
    pub stalled: bool,
    /// PFD powered from either feed.
    pub pfd: bool,
    /// MFD powered from either feed.
    pub mfd: bool,
    /// Standby attitude powered from either feed.
    pub standby: bool,
    /// Landing lights lit.
    pub lamp: bool,
    /// Starter amps.
    pub starter_amps: f64,
    /// Amps from the ground power cart.
    pub external_amps: f64,
    /// Solver passes in the last step.
    pub passes: i32,
    /// Steps that kept the last solution.
    pub unsolved: i32,
    siemens: [f64; CBS],
    display_feeds: [Option<Breaker>; 3],
    diode_on: [bool; 4],
    external_blocked: bool,
    stale: bool,
}

impl Default for Model {
    fn default() -> Self {
        let mut model = Self {
            battery: [
                Battery::new(11.0, 0.035, 11.0, 25.0, 25.7),
                Battery::essential_pair(),
            ],
            alternator: [
                Alternator::new(100.0, 27.7, 450.0),
                Alternator::new(70.0, 28.7, 600.0),
            ],
            pulled: [false; CBS],
            tripped: [false; CBS],
            shorted: [false; CBS],
            blown: [false; FUSES],
            heat: [0.0; CBS],
            fuse_heat: [0.0; FUSES],
            v: [0.0; NODES],
            amps: [0.0; CBS],
            bus_amps: [0.0; NODES],
            fuse_amps: [0.0; FUSES],
            live: [false; NODES],
            fed: [false; CBS],
            relay_bat1: false,
            relay_bat2: false,
            relay_external: false,
            relay_start: false,
            stalled: false,
            pfd: false,
            mfd: false,
            standby: false,
            lamp: false,
            starter_amps: 0.0,
            external_amps: 0.0,
            passes: 0,
            unsolved: 0,
            siemens: [0.0; CBS],
            display_feeds: [None; 3],
            diode_on: [false; 4],
            external_blocked: false,
            stale: false,
        };
        model.settle();
        model
    }
}

impl Model {
    /// Volts across a conducting isolation diode.
    pub const DIODE_VOLTS: f64 = 0.7;
    /// AMM 24-30: more than 32 V opens the breaker.
    pub const OVERVOLTAGE: f64 = 32.0;

    /// A cold aircraft at rest with charged batteries.
    pub fn new() -> Self {
        Self::default()
    }

    /// Breaker pulled or tripped.
    pub fn open(&self, cb: Breaker) -> bool {
        self.pulled[cb as usize] || self.tripped[cb as usize]
    }

    /// Breaker closed and its bus powered.
    pub fn usable(&self, cb: Breaker) -> bool {
        !self.open(cb) && self.live[BREAKERS[cb as usize].bus as usize]
    }

    /// Distribution bus `group` (0 MDB 1, 1 MDB 2, 2 essential) powered.
    pub fn group_live(&self, group: usize) -> bool {
        if group == 0 {
            self.live[Node::Mdb1 as usize]
        } else if group == 1 {
            self.live[Node::Mdb2 as usize]
        } else {
            self.live[Node::Ess1 as usize] || self.live[Node::Ess2 as usize]
        }
    }

    /// Breaker amps drawn from distribution bus `group`.
    pub fn group_amps(&self, group: usize) -> f64 {
        let mut sum = 0.0;
        for node in &Node::ALL[Node::Main1 as usize..Node::Conv as usize] {
            if group_of(*node) == Some(group) {
                sum += self.bus_amps[*node as usize];
            }
        }
        if group == 2 {
            sum + self.bus_amps[Node::Ess1 as usize] + self.bus_amps[Node::Ess2 as usize]
        } else {
            sum
        }
    }

    /// Key at START only reaches the starter through its breaker and relay.
    pub fn starter_power(&self) -> bool {
        self.usable(Breaker::Starter) && self.live[Node::Relay as usize] && !self.stalled
    }

    /// A cold aircraft at rest, with the batteries as they are.
    pub fn settle(&mut self) {
        let none = Inputs::default();
        for _ in 0..3 {
            self.step(0.0, &none);
        }
    }

    /// Pushes every breaker in, clears shorts and replaces fuses.
    pub fn repair(&mut self) {
        for i in 0..CBS {
            self.pulled[i] = false;
            self.tripped[i] = false;
            self.shorted[i] = false;
            self.heat[i] = 0.0;
        }
        for i in 0..FUSES {
            self.blown[i] = false;
            self.fuse_heat[i] = 0.0;
        }
    }

    /// Advances the network by `dt` seconds. `dt` of zero settles it without
    /// heating or charging.
    pub fn step(&mut self, dt: f64, inputs: &Inputs) {
        // Relay coils see the previous solution.
        let hold = |closed: bool, coil: f64| coil > if closed { 11.0 } else { 16.0 };
        self.relay_external = inputs.external && inputs.bat1;
        self.relay_bat1 = inputs.bat1 && hold(self.relay_bat1, self.v[Node::Bat as usize]);
        // Model usable energy exhaustion at the end of the NP curve.
        // Resting volts alone must not reconnect an empty source. A
        // powered ESS bus can still recharge the pair through this path.
        let pair = &self.battery[1];
        self.relay_bat2 = inputs.bat2
            && !inputs.bat_failed[1]
            && hold(self.relay_bat2, pair.volts)
            && (pair.soc > 0.0 || self.v[Node::Ess1 as usize] > pair.emf());
        if !inputs.start {
            self.stalled = false;
        } else if self.relay_start && self.v[Node::Relay as usize] < 11.0 {
            self.stalled = true;
        }
        self.relay_start = inputs.start && self.usable(Breaker::Starter) && !self.stalled;
        for i in 0..2 {
            let field = alt_field(i);
            let excited = !self.open(field)
                && self.v[BREAKERS[field as usize].bus as usize]
                    > if self.alternator[i].online { 8.0 } else { 12.0 };
            let blown = self.blown[alt_fuse(i) as usize];
            let a = &mut self.alternator[i];
            a.limit = a.capability(inputs.rpm);
            a.target = if inputs.regulator[i] != 0 {
                33.5
            } else {
                a.set_volts
            };
            // Not self-starting: once it drops out it needs more RPM to return.
            let turning = inputs.rpm > if a.online { a.cut_in } else { a.cut_in + 60.0 };
            a.online = (if i != 0 { inputs.alt2 } else { inputs.alt1 })
                && excited
                && turning
                && !inputs.alt_failed[i]
                && !inputs.group_failed[i]
                && !blown;
            if !a.online {
                a.mode = 0;
            }
        }
        self.demand(inputs);
        self.solve(inputs);
        self.finish(dt, inputs);
    }

    fn feed(&self, a: Breaker, b: Breaker, previous: Option<Breaker>) -> Option<Breaker> {
        let ua = self.usable(a);
        let ub = self.usable(b);
        if ua && ub {
            // One display's load can reverse a few millivolts of bus
            // difference, sending the same load back every frame. Retain
            // a valid source within this estimated transfer deadband.
            const TRANSFER_V: f64 = 0.075;
            let diff =
                self.v[BREAKERS[a.index()].bus as usize] - self.v[BREAKERS[b.index()].bus as usize];
            if diff.abs() <= TRANSFER_V && (previous == Some(a) || previous == Some(b)) {
                return previous;
            }
            return Some(if diff >= 0.0 { a } else { b });
        }
        if ua {
            Some(a)
        } else if ub {
            Some(b)
        } else {
            None
        }
    }

    // Amps at 28 V on each breaker. Electronics hold their power as the
    // voltage moves. Motors, heaters and coils behave as resistors.
    // Check the combined load against AMM 24-30 (BAT 1, avionics on).
    // See electrics.md for the equipment configuration and estimates.
    fn demand(&mut self, inputs: &Inputs) {
        use Breaker::*;
        let mut d = Demand {
            want: [0.0; CBS],
            electronic: [false; CBS],
        };
        // The panel has 12-inch screens. Estimate the GDU 1250A draw
        // between the two sizes in Garmin 190-00716-N1, Table 2-1.
        let display = if inputs.oat_c <= -15.0 { 1.02 } else { 0.78 };
        let pfd_feed = self.feed(PfdA, PfdB, self.display_feeds[0]);
        let mfd_feed = self.feed(MfdA, MfdB, self.display_feeds[1]);
        let stby_feed = self.feed(StbyA, StbyB, self.display_feeds[2]);
        self.display_feeds = [pfd_feed, mfd_feed, stby_feed];
        self.pfd = pfd_feed.is_some();
        self.mfd = mfd_feed.is_some();
        self.standby = stby_feed.is_some();
        if let Some(cb) = pfd_feed {
            d.unit(cb, display);
        }
        if let Some(cb) = mfd_feed {
            d.unit(cb, display);
        }
        if let Some(cb) = stby_feed {
            // MD302 guide 9017846 Rev K, nominal power on one feed.
            d.unit(cb, 6.0 / 28.0);
        }
        // Estimated LED loads at 28 V in addition to the controller's
        // standing draw. The permanently fed branch has its own fuse.
        let [interior, steps, baggage, ground] = inputs.convenience;
        d.plain(
            ConvLights,
            0.02 + if interior { 0.55 } else { 0. }
                + if steps { 0.20 } else { 0. }
                + if baggage { 0.16 } else { 0. }
                + if ground { 0.24 } else { 0. }
                + 0.40 * clamp(inputs.halo, 0., 1.),
        );
        // The knob is a request. Use the same available-bus test as the
        // display feeds. With no controller or fan there is no blower
        // demand. Treat the two cooling loads as a single enabled cycle.
        let fan = if self.usable(CabinAir) && self.usable(CabinFan) {
            clamp(inputs.fan, 0.0, 3.0)
        } else {
            0.0
        };
        let cooling = inputs.cooling && fan > 0.0 && self.usable(AcCond) && self.usable(AcCompr);
        d.plain(AcCond, if cooling { 11.0 } else { 0.0 });
        d.plain(AcCompr, if cooling { 3.0 } else { 0.0 });
        d.plain(Alt1Field, self.alternator[0].field);
        d.plain(Alt2Field, self.alternator[1].field);
        d.plain(CabinFan, 3.2 * fan);
        d.plain(Starter, if inputs.start { 0.8 } else { 0.0 });
        d.plain(Fan1, 0.25);
        d.plain(Fan2, 0.25);
        d.unit(Nav, if inputs.nav { 1.0 } else { 0.0 });
        d.unit(Strobe, if inputs.strobe { 2.0 } else { 0.0 });
        d.plain(Pitot, if inputs.pitot { 5.0 } else { 0.0 });
        d.plain(Flaps, if inputs.flaps_moving { 6.5 } else { 0.08 });
        // Both wing tip lights, straight from the breaker (AMM 33-40).
        d.unit(Landing, if inputs.landing { 4.0 } else { 0.0 });
        // The camera is absent. The breaker and its supply remain available.
        // AMM 24-50: two dual outlets and the 12 V / headset power card.
        // Comparable no-load budgets, see electrics.md. No headset fitted.
        const OUTLETS_IDLE: f64 = 2. * 0.025 + 0.080;
        d.unit(
            Usb,
            OUTLETS_IDLE + if inputs.accessory { 36.0 / 28.0 } else { 0.0 },
        );
        // GIA 63W installation requirements, 190-00303-05 §1.4.10.
        // Model P605 without superflags, P601 at an estimated receive
        // load or the documented transmit ceiling. Independent breakers.
        for (i, (gia, radio, adahrs)) in [(Gia1, Com1, Adahrs1), (Gia2, Com2, Adahrs2)]
            .into_iter()
            .enumerate()
        {
            d.unit(gia, 27.5 / 28.0);
            // GIA 63W, P601 budget at 27.5 V for receive or transmit.
            let com = if inputs.com_tx[i] { 4.3 } else { 0.3 };
            d.unit(radio, com * 27.5 / 28.0);
            // One GSU 75 and GMU 44 per side, 190-01639-00 §1.4.
            d.unit(adahrs, 0.38 * 27.5 / 28.0);
        }
        d.plain(Pump, if inputs.pump { 3.0 } else { 0.0 });
        d.unit(Gea, 0.2);
        d.plain(Stall, 0.1);
        d.plain(RollTrim, if inputs.roll_trim { 0.8 } else { 0.0 });
        d.plain(PitchTrim, if inputs.pitch_trim { 1.0 } else { 0.0 });
        d.plain(Ice, if inputs.ice { 1.0 } else { 0.0 });
        d.plain(CabinLights, 0.1 + clamp(inputs.dimmer, 0.0, 1.0));
        d.unit(FuelQty, 0.1);
        d.unit(ApServos, 0.2 + if inputs.servos { 1.2 } else { 0.0 });
        d.unit(Keypads, 0.25);
        d.plain(CabinAir, 0.1);
        d.unit(Dme, 0.1);
        d.unit(Audio, 0.4);
        d.unit(Datalink, 0.25);
        // GTX 345 typical, external position source (190-00734-11).
        d.unit(Xpndr, 0.36);
        d.unit(Traffic, 0.2);
        for (i, cb) in Breaker::ALL.iter().enumerate() {
            let bus = BREAKERS[i].bus as usize;
            let at = clamp(self.v[bus], 18.0, 32.0);
            self.siemens[i] = if self.open(*cb) {
                0.0
            } else if d.electronic[i] {
                if self.live[bus] {
                    d.want[i] * 28.0 / (at * at)
                } else {
                    0.0
                }
            } else {
                d.want[i] / 28.0
            };
            if self.shorted[i] && !self.open(*cb) {
                self.siemens[i] += 4.0 * BREAKERS[i].rating / 28.0;
            }
        }
        self.lamp = inputs.landing && self.usable(Landing);
    }

    fn solve(&mut self, inputs: &Inputs) {
        use Node::*;
        let gone = inputs.group_failed;
        // A failed distribution bus is cut off from everything wired to it.
        let cut = |node: Node| (node == Mdb1 && gone[0]) || (node == Mdb2 && gone[1]);
        let link = |a: Node, b: Node, ohms: f64, fuse: Option<Fuse>, closed: bool| Link {
            a,
            b,
            ohms,
            fuse,
            closed,
        };
        let mut links = [
            link(Bat, Conv, 0.02, Some(Fuse::Conv), true),
            link(Bat, Relay, 0.002, None, self.relay_bat1),
            link(Relay, Mdb1, 0.001, Some(Fuse::Bat1), true),
            link(Mdb1, Main3, 0.012, Some(Fuse::Main3), true),
            link(Mdb1, Ac1, 0.012, Some(Fuse::Ac1), true),
            link(Mdb1, Ac2, 0.012, Some(Fuse::Ac2), true),
            link(Mdb2, Main1, 0.012, Some(Fuse::Main1), true),
            link(Mdb2, Main2, 0.012, Some(Fuse::Main2), true),
            link(Mdb2, Noness, 0.012, Some(Fuse::Noness), true),
            link(Edb, Ess2, 0.012, Some(Fuse::Ess2), !gone[2]),
            link(
                Edb,
                Ess1,
                0.014,
                Some(Fuse::Ess1),
                !gone[2] && !self.open(Breaker::EssPower),
            ),
            link(
                Main1,
                Avx,
                0.01,
                None,
                inputs.avionics && !self.open(Breaker::Avionics),
            ),
        ];
        for l in &mut links {
            l.closed = l.closed
                && !cut(l.a)
                && !cut(l.b)
                && match l.fuse {
                    None => true,
                    Some(f) => !self.blown[f as usize],
                };
        }
        let mut path = [false; 4];
        for d in 0..4 {
            path[d] =
                !self.blown[DIODES[d].fuse as usize] && !cut(DIODES[d].a) && !cut(DIODES[d].b);
        }
        let bat1_on = !inputs.bat_failed[0];
        let bat2_on = self.relay_bat2 && !self.open(Breaker::Bat2) && !gone[2];
        let bat1_ohms = self.battery[0].resistance();
        let bat2_ohms = self.battery[1].resistance() + super::BAT2_WIRING_OHMS;
        // Starter back EMF. Held on with the engine running it spins free.
        let back = clamp(0.02 * inputs.rpm, 0.0, 14.0);
        // Diodes, charge limits and alternator limits each have a few linear
        // states. Solve, then change the first one that disagrees with the
        // answer, and repeat. Changing several at once can cycle for ever.
        let last = self.v;
        let was_on = self.diode_on;
        let was_limited = [self.battery[0].limited, self.battery[1].limited];
        let was_blocked = self.external_blocked;
        let was_mode = [self.alternator[0].mode, self.alternator[1].mode];
        let mut changed;
        self.passes = 1;
        loop {
            let mut net = Net::new();
            for l in &links {
                if l.closed {
                    net.tie(l.a, l.b, 1.0 / l.ohms);
                }
            }
            for d in 0..4 {
                if !path[d] {
                    continue;
                }
                if d == 2 && inputs.diode_short {
                    net.tie(DIODES[d].a, DIODES[d].b, 1.0 / DIODE_OHMS);
                } else if self.diode_on[d] {
                    net.drop(DIODES[d].a, DIODES[d].b, Self::DIODE_VOLTS, DIODE_OHMS);
                }
            }
            if bat1_on {
                if self.battery[0].limited {
                    net.inject(Bat, -self.battery[0].acceptance());
                } else {
                    net.source(Bat, self.battery[0].emf(), bat1_ohms);
                }
            }
            if bat2_on {
                if self.battery[1].limited {
                    net.inject(Ess1, -self.battery[1].acceptance());
                } else {
                    net.source(Ess1, self.battery[1].emf(), bat2_ohms);
                }
            }
            if self.relay_external && !self.external_blocked {
                net.source(Bat, 28.0, EXTERNAL_OHMS);
            }
            for i in 0..2 {
                let a = &self.alternator[i];
                if a.mode == 1 {
                    net.source(alt_node(i), a.target, SOURCE_OHMS);
                } else if a.mode == 2 {
                    net.inject(alt_node(i), a.limit);
                }
            }
            if self.relay_start {
                net.source(Relay, back, STARTER_OHMS);
            }
            if self.relay_bat1 {
                net.shunt(Bat, BAT1_COIL / 28.0);
            }
            if bat2_on {
                net.shunt(Ess1, BAT2_COIL / 28.0);
            }
            for i in 0..CBS {
                net.shunt(BREAKERS[i].bus, self.siemens[i]);
            }
            net.solve(&mut self.v);
            changed = false;
            let charge =
                |b: &mut Battery, volts: f64, ohms: f64, connected: bool, changed: &mut bool| {
                    if !connected {
                        b.limited = false;
                        return;
                    }
                    let offered = (volts - b.emf()) / ohms;
                    if !b.limited {
                        if offered > b.acceptance() + SLACK {
                            set(changed, &mut b.limited, true);
                        }
                    } else if offered < b.acceptance() - SLACK {
                        set(changed, &mut b.limited, false);
                    }
                };
            charge(
                &mut self.battery[0],
                self.v[Bat as usize],
                bat1_ohms,
                bat1_on,
                &mut changed,
            );
            charge(
                &mut self.battery[1],
                self.v[Ess1 as usize],
                bat2_ohms,
                bat2_on,
                &mut changed,
            );
            for i in 0..2 {
                let volts = self.v[alt_node(i) as usize];
                let a = &mut self.alternator[i];
                if !a.online {
                    continue;
                }
                // Rectified output: none above the set point, never more than the limit.
                let out = (a.target - volts) / SOURCE_OHMS;
                if a.mode == 0 {
                    if out > SLACK {
                        set(&mut changed, &mut a.mode, 1);
                    }
                } else if a.mode == 1 {
                    if out > a.limit + SLACK {
                        set(&mut changed, &mut a.mode, 2);
                    } else if out < -SLACK {
                        set(&mut changed, &mut a.mode, 0);
                    }
                } else if out < a.limit - SLACK {
                    set(&mut changed, &mut a.mode, 1);
                }
            }
            // A cart cannot take current back.
            if self.relay_external {
                if !self.external_blocked {
                    if self.v[Bat as usize] > 28.001 {
                        set(&mut changed, &mut self.external_blocked, true);
                    }
                } else if self.v[Bat as usize] < 27.999 {
                    set(&mut changed, &mut self.external_blocked, false);
                }
            } else {
                self.external_blocked = false;
            }
            // Conducting means current, not only the forward drop: an
            // unloaded bus must not be held 0.7 V below a dead one, and
            // two dead buses must not float apart around the drop.
            // Every diode that should block is opened before any closes:
            // a wrongly conducting one distorts the voltages the rest see.
            for closing in 0..2 {
                for d in 0..4 {
                    if !path[d] || self.diode_on[d] == (closing != 0) {
                        continue;
                    }
                    let from = self.v[DIODES[d].a as usize];
                    let across = from - self.v[DIODES[d].b as usize];
                    // A conducting diode holds its feeding side at the drop or
                    // above, so the two limits leave every real answer alone.
                    if closing != 0 {
                        if from > Self::DIODE_VOLTS + 0.05 && across > Self::DIODE_VOLTS + 1e-4 {
                            set(&mut changed, &mut self.diode_on[d], true);
                        }
                    } else if from < Self::DIODE_VOLTS - 0.04
                        || (across - Self::DIODE_VOLTS) / DIODE_OHMS < -SLACK
                    {
                        set(&mut changed, &mut self.diode_on[d], false);
                    }
                }
            }
            if !changed || self.passes >= MOST {
                break;
            }
            self.passes += 1;
        }
        // No consistent answer: keep the last one, and let nothing heat or
        // charge on it. The sweep in the tests never gets here.
        self.stale = changed;
        if self.stale {
            self.unsolved += 1;
            self.v = last;
            self.diode_on = was_on;
            self.external_blocked = was_blocked;
            for i in 0..2 {
                self.battery[i].limited = was_limited[i];
                self.alternator[i].mode = if self.alternator[i].online {
                    was_mode[i]
                } else {
                    0
                };
            }
        }
        self.fuse_amps = [0.0; FUSES];
        for l in &links {
            if let Some(f) = l.fuse {
                self.fuse_amps[f as usize] = l.through(&self.v);
            }
        }
        for d in 0..4 {
            let x = &DIODES[d];
            let across = self.v[x.a as usize] - self.v[x.b as usize];
            self.fuse_amps[x.fuse as usize] = if !path[d] {
                0.0
            } else if d == 2 && inputs.diode_short {
                across / DIODE_OHMS
            } else if self.diode_on[d] {
                (across - Self::DIODE_VOLTS) / DIODE_OHMS
            } else {
                0.0
            };
        }
        for i in 0..2 {
            let volts = self.v[alt_node(i) as usize];
            let a = &mut self.alternator[i];
            a.amps = if a.mode == 1 {
                (a.target - volts) / SOURCE_OHMS
            } else if a.mode == 2 {
                a.limit
            } else {
                0.0
            };
            self.fuse_amps[alt_fuse(i) as usize] = a.amps;
        }
        let settle_battery = |b: &mut Battery, volts: f64, ohms: f64, connected: bool| {
            b.amps = if !connected {
                0.0
            } else if b.limited {
                b.acceptance()
            } else {
                (volts - b.emf()) / ohms
            };
            b.volts = if connected { volts } else { b.emf() };
        };
        settle_battery(
            &mut self.battery[0],
            self.v[Bat as usize],
            bat1_ohms,
            bat1_on,
        );
        settle_battery(
            &mut self.battery[1],
            self.v[Ess1 as usize],
            bat2_ohms,
            bat2_on,
        );
        self.external_amps = if self.relay_external && !self.external_blocked {
            (28.0 - self.v[Bat as usize]) / EXTERNAL_OHMS
        } else {
            0.0
        };
        self.starter_amps = if self.relay_start {
            max(0.0, (self.v[Relay as usize] - back) / STARTER_OHMS)
        } else {
            0.0
        };
        self.bus_amps = [0.0; NODES];
        for i in 0..CBS {
            let bus = BREAKERS[i].bus as usize;
            self.amps[i] = self.siemens[i] * self.v[bus];
            self.bus_amps[bus] += self.amps[i];
        }
        self.amps[Breaker::EssPower as usize] = links[10].through(&self.v).abs();
        self.amps[Breaker::Bat2 as usize] = self.battery[1].amps.abs();
        self.amps[Breaker::Avionics as usize] = links[11].through(&self.v).abs();
    }

    #[allow(clippy::neg_cmp_op_on_partial_ord)]
    fn finish(&mut self, dt: f64, inputs: &Inputs) {
        for i in 0..NODES {
            self.live[i] = self.v[i] > if self.live[i] { 9.5 } else { 11.5 };
        }
        for (i, cb) in Breaker::ALL.iter().enumerate() {
            self.fed[i] = self.usable(*cb);
        }
        if !(dt > 0.0) || self.stale {
            return;
        }
        // One thermal law for breakers and fuses: twice the rating opens
        // in two seconds, a dead short in well under one.
        let warm = |store: &mut f64, load: f64, rating: f64| {
            let x = load.abs() / rating;
            *store = max(0.0, *store + dt * if x > 1.0 { x * x - 1.0 } else { -0.5 });
            *store > 6.0
        };
        for i in 0..CBS {
            if warm(&mut self.heat[i], self.amps[i], BREAKERS[i].rating) {
                self.tripped[i] = true;
                self.heat[i] = 0.0;
            }
        }
        for i in 0..FUSES {
            if warm(&mut self.fuse_heat[i], self.fuse_amps[i], FUSE_RATING[i]) {
                self.blown[i] = true;
            }
        }
        for i in 0..2 {
            let volts = self.v[alt_node(i) as usize];
            let a = &mut self.alternator[i];
            a.field = if a.online {
                1.0 + 2.5 * a.amps / a.rated
            } else {
                0.0
            };
            // Each field control module watches its own bus while it drives the field.
            let high = a.mode != 0 && volts > Self::OVERVOLTAGE && inputs.regulator[i] != 2;
            a.over_s = if high { a.over_s + dt } else { 0.0 };
            if a.over_s > 0.15 {
                self.tripped[alt_field(i) as usize] = true;
                a.over_s = 0.0;
            }
        }
        self.battery[0].advance(dt, self.starter_amps);
        self.battery[1].integrate(dt);
    }
}
