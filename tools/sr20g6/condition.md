# IO-390 condition and servicing

This X-Plane model is for simulation only. Its wear, consumption and power
loss estimates have no real-world maintenance or flight-planning use.

## What the pilot can observe

- The dipstick starts at 7 US qt. A top-up restores the sump quantity and
  preserves the operating history. Combined service assumes repairs to all
  worn parts, cleaning plugs and an oil change. It clears deposits,
  wear and the service clock. Total running hours survive both.
- For service, keep the simulator unpaused and wait for the engine to stop,
  ground speed below 0.25 m/s, ground contact and the propeller below 1 rpm.
  The propeller can move briefly while a cold start loads. The monitor
  indicates when service is available. With the engine off, readings smaller
  than 0.01 rpm in either direction count as zero.
- Prolonged rich idle builds simulated plug deposits. Leaner idle limits
  buildup. A warm run-up or sustained engine load clears deposits gradually.
  A single-magneto check makes the effect of deposits more apparent.
  X-Plane owns the baseline ignition response and combustion during start.
- High power with cold oil, low oil under load, or excessive temperatures
  increase wear. Severe oil loss reduces pressure on the custom MFD,
  degrades governor authority and reduces engine power. The oil-temperature
  model, underlying simulator oil gauge and native CAS stay independent.
  Servicing leaves X-Plane failure settings untouched.
- The engine log identifies uneven starts and shows a cooling reminder after
  a failed crank or prolonged engagement. This is advisory. The model leaves the starter switch
  available and the simulator determines when the engine fires.
- The service reminder appears after 50 running hours. It assumes a broken-in
  engine and combines the recurring oil interval and a progressive inspection
  step. It ignores calendar time, first oil change, annual checks, and
  operator-specific schedules.

## Handbook basis

The [SR20 Perspective+ POH, P/N 11934-005, Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=32)
identifies the Lycoming IO-390-C3B6 installation. The comparisons use the
published Fahrenheit values to avoid errors from rounded Celsius equivalents.

| Printed pages | Inputs to the simulation |
| --- | --- |
| 2-6, 2-9, 4-24 | 100 °F oil minimum for takeoff. High-temperature thresholds above 235 °F oil or 465 °F CHT. |
| 4-10 to 4-14, 4-26, 4-27 | Priming depends on engine temperature. Extended rich idling can foul plugs. Leaning and warm operation affect the modeled deposits. |
| 7-36 to 7-38 | Oil pressure drives the propeller toward coarse pitch. The engine uses dual magnetos and a continuous-flow injection system. |
| 4-7, 8-14, 8-15 | Low oil below 6 qt. The sump holds 7 qt and the separate filter holds 1 qt. |
| 8-6, 8-14 | The progressive inspection program includes 50-hour steps. Recurring oil service has a 50-hour time component. |

## Estimated dynamics

[condition.rs](../../crates/sr20g6-core/src/condition.rs) receives running state, RPM, power,
mixture lever fraction, oil pressure and temperature, magneto selection,
oil pump status and CHT. Lever position is a proxy for richness. This model
does not solve cylinder chemistry or thermal dynamics. Only running samples from 400 RPM up count toward
elapsed hours. Invalid samples and timing gaps over one second leave the
stored state unchanged. A zero timestep reads current effects.

All rates and response curves below are simulator estimates. Let `u(x)`
clamp x to [0, 1], `P = u(power_pct / 100)`, and O and H denote oil and
cylinder temperatures in °F. Q is the midpoint sump quantity for a step.

~~~text
oil use (qt/h) = 0.020 + 0.060 P
cold = u((100 - O)/60) u((P - 0.5)/0.4)
hot = u((O - 235)/25) + u((H - 465)/50)
supply = u(sump_qt / 5.5)^2 times pump delivery (oil.rs)
pressure loss = u(1 - engine_oil_psi * supply / 25)
starvation = max(pressure loss u((RPM - 900)/500), u(1 - 2 supply))
wear per hour = 0.5 cold + 2 hot + 2 P u(6 - Q) + (3 + 27 P) starvation

rich = u((mixture - 0.8)/0.2)
idle = u((1400 - RPM)/400) u((0.25 - P)/0.15)
warm = u((RPM - 1400)/400) u((H - 180)/60)
lean = u((RPM - 1100)/700) (1 - rich)
deposit = rich idle / 1200
burn = max(warm, lean) / 90 + u((P - 0.25)/0.35) / 180
d(fouling)/dt = deposit (1 - fouling) - burn fouling   [per second]

threshold = 0.2 on a single magneto, otherwise 0.4
roughness = u((fouling - threshold)/(1 - threshold)) (1 - 0.5 P)
plug loss = roughness times 0.14 on a single magneto, otherwise times 0.05
wear loss = 0.03 u((wear - 0.1)/0.9) + 0.22 u((wear - 0.7)/0.3)
loss = max(plug loss + wear loss, 0.12 start_roughness)
total = 1 - (1 - loss)(1 - oil)(1 - ignition)(1 - feed)(1 - start gate)
~~~

Since 1.24 starvation no longer takes power at once. It drives the oil
system's damage (below), which brings roughness, power loss and seizure
over minutes.

Wear saturates at 1. The deposit equation uses an exact exponential step
for each constant sample. At 70% power, an hour consumes 0.062 simulated
quarts. At 900 RPM, 8% power and full rich, twenty minutes raises the
deposit fraction from zero to about 0.632. These are regression checks.

The rating reduction includes a 3 Hz variation of amplitude 0.012 times
the larger roughness value. Total loss is limited to 98% (the start gate's
2% floor). A seized engine is stopped through the simulator's engine failure
and a friction ratio of 10, which also stops the propeller: the simulator's
own seizure failure only cuts the power. The 5.5 qt pickup curve and starvation response are estimates.
Gauge failure alone cannot reduce power. The custom oil pressure gauge uses
the simulator's indicated pressure, adjusted for cold oil, times `supply`
times the gallery fill, or the oil model's decaying pressure while the pump
has failed. The native simulation, lubrication decisions and wear still
use the original inputs.

The 1.38 cold correction in [oil.rs](../../crates/sr20g6-core/src/oil.rs)
fits [one recorded G6 warm-up](../../docs/sr20g6/recorded-1.38.md).
At 1,500 RPM or above it adds 0.24 psi per °C below 85 °C and a further
0.74 psi per °C below 43 °C. It stops increasing below 15 °C. The
increment tapers to zero from 1,500 to 500 RPM. Its full value applies to
native readings of 65–75 psi. It tapers away toward 55 and 115 psi,
preserving native low and high failures. These slopes, breakpoints and
extrapolation limits are model assumptions. Oil grade and actual pressure
regulator setting for the recorded aircraft are unknown. Use
`eis_oil_psi` to check the custom gauge (-1 unavailable), `oil_psi` for
the modeled pump and `native_oil_psi` for the simulator's engine.

[engine_health.rs](../../crates/sr20g6-core/src/engine_health.rs) blends the normal governor
pitch rate toward a 12°/s return to the fine stop as starvation increases.
A governor fault requests 12°/s toward the selected stop. A coarse command
still depends on pressure. Simultaneous conflicting faults hold blade angle.
The plugin only reads the failures. `governor_failure` reports −1 for fine,
1 for coarse, 2 for both and 0 for neither.

The start model integrates stationary engine fuel flow with pressure above
5 psi and mixture above 5% travel. Its `prime_s` scale uses the measured
1.28 GPH reference from the 1.16 simulator prime test at about 23 psi.
Each second adds at most one equivalent second, capped at 15. The film
estimate decays with a 90 second time constant when delivery stops.
Cranking in cutoff accelerates clearing with throttle opening. The ratio
`intake_fuel` separately reports X-Plane's intake fuel state.

The [warm-start exercise](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=140)
uses a separate estimate of residual fuel. In the 1.17b test, the simulator
showed zero intake fuel throughout an immediate unprimed warm restart and
the engine did not fire. A cold start following a 3.5-second prime showed
roughly 0.275 in the native port before cranking.

The model estimates up to 0.25 of that normalized port capacity during
warm, fueled running. The estimate builds with a two-second time constant
and begins to decay at shutdown. The excess over 0.18 drains on a
45 s time scale. The film also loses 0.00016 of port capacity per second
until dry. See the [parked restart comparison](../../docs/sr20g6/engine-1.39-ap.md#one-warm-charge-after-parking)
for the simulation assumptions and uncertainty. On a ground restart with fuel
pressure, mixture at cutoff and no existing prime, the plugin transfers
the estimate to X-Plane's intake once on starter engagement. It expires
even after a failed attempt. `warm_film` is the amount still stored.
`warm_charge` is the requested transfer on the most recent engagement.
The warm-start logic and the flood-clearing logic cannot both supply fuel.
A stopped engine with warm oil alone has no reserve.
This is an empirical simulator approximation. It leaves starter, mixture,
ignition and first firing under pilot and simulator control. Actual fuel
film, hot soak and restart limits have no independent calibration.

On first firing, the dry threshold is two equivalent seconds at or below
65 °F oil and zero by 100 °F. The upper threshold is ten seconds at 20 °F,
six from 40 to 65 °F and three by 100 °F. Values interpolate linearly between
these points. Oil temperature approximates cold soak. The transient decays
with a three-second time constant. Running aircraft loads skip it.
The cooling reminder starts at 30 seconds following a failed crank or ten
seconds of engagement. More than 30 seconds of continuous engagement
raises it to 60 seconds. These are simulator cues. Starter damage and
injector spread have no real-aircraft calibration; starts and magnetos are
modelled since 1.24 (next section), with estimated figures.

## Failures, starts and run-up (1.24)

Each model is a pure function in `sr20g6-core` with its own tests; the
plugin side is [engine/models.rs](../../plugins/sr20g6-field/src/engine/models.rs).
Every figure in this section is an estimate unless a handbook page is
named; the handbook gives cues, not times.

**Time step.** The plugin integrates simulated seconds: the difference of
`sim/time/total_running_time_sec` between calls (clock.rs). The frame period
is wall time, and in the 1.24 simulator session a period-based step ran 1.2
times fast at 1x (the simulator slows itself at low frame rates) and about
3.9 times fast at 4x. With the clock, every model, timer and battery
advances with the flight model at any time ratio; a pause or a call with no
simulated time passing holds every value the plugin writes, so nothing
jumps on resume. When the clock cannot be read, stands still for eight
calls or restarts, the frame period times `sim/time/sim_speed_actual`
stands in. A step over one second is still rejected without a reset.

**Oil pump failure and oil loss** (oil.rs; POH 3-19 to 3-21 for the cues).
Delivery decays with a 2 s time constant after the pump fails. Pressure in
the galleries builds after the engine starts turning with a time constant
of 1.5 s warm, up to 6.5 s with oil at 20 °F and below. With no oil
pressure the oil temperature climbs toward 90 °F × (0.4 + power fraction)
above the simulator's figure (90 s rising, 300 s falling), and bearing
damage grows at starvation × (0.25 + power fraction) / 600 per second:
full starvation at 75 % power seizes the engine in about ten minutes, at
the handbook's minimum power for sustained flight (about 40 %) in about
15 minutes. Roughness begins at 35 % damage, power loss at 40 % (up to
60 % before seizure). The figures are chosen to match the order of
magnitude of published oil-loss accident narratives; Lycoming publishes
none. X-Plane has a wear-out of its own: after a pump failure its lubrication
ratio falls to zero in five minutes and takes the engine's power with it
(`SR20FE_SQ5`, `SR20FE_SQ6`: 42% power down to nothing in three and a half
minutes, with the damage here at 17%). The plugin keeps that ratio at one
while the pump has failed, so only the figures above apply.
Flown in cruise at 5,200 ft (`SR20FE_SQ7/i3-oil`, an engine already worn to
75 % of its power): 44 % power before the failure, 44 % at five minutes and
41 % at seven. With full power then asked for it made 56 %, fell below 40 %
and out of level flight at 10.7 minutes, and seized at 15.0 minutes; the
propeller stopped within a second. The propeller runs fast throughout, 2,900
to 3,150 RPM, because the governor has lost its oil too.
A selectable leak (`fault/oil_leak_qt_h`) drains the sump while the
engine runs and reaches the same chain through the pickup curve.

**Induction** (induction.rs; POH 7-32 and 7-36 for the system, 3-19 for
the cue). Filter impact ice grows at six times the airframe ice ratio's
growth below 2 °C and melts at 1/600 per second per degree above. A
blockage (ice, or `fault/induction_block`, or the study window's
"restricted intake" at 0.3) takes up to 85 % of the throttle opening.
ALT AIR bypasses the filter: the blockage no longer counts and the engine
deck uses an intake 15 °C warmer than outside air. The simulator itself
already takes manifold pressure for its alternate air path (about 2 inHg
at the 2,200 RPM run-up in the 1.18 start card); that is kept, not added
to.

**Starts** (start.rs; POH 4-10, 4-11, 4-24 to 4-26 for the procedures).
The least prime that fires is two equivalent seconds of boost-pump flow
with oil at 65 °F or colder, none by 100 °F; the most is three seconds warm,
six cold, ten at 20 °F. More than two seconds over the most floods the
engine. When the simulator's engine fires on a crank from a stopped engine
and the charge is outside the window, the plugin holds the power limit at
2 % (short of fuel) or lets it pulse to at most 12 % (flooded: weak,
intermittent firing). X-Plane's engine goes on turning at 220 to 285 RPM on
that little power, so when the starter is released the plugin empties the
simulator's intake and sets its engine failure until the propeller stands, for
three seconds at most. What is left of the charge waits for the next crank.
Cranking at cutoff with the power lever open dries
the charge as the start model does; a rich mixture keeps adding to it. A
charge inside the window lets the engine catch. As of 1.39 AP, only an
observed flood can leave a clearing reserve. If the native intake has
already emptied, the ground model can transfer that reserve once during
a clearing attempt. It caps the transfer at 0.275 normalized units,
reduced in proportion to the remaining equivalent prime below 3.5 seconds.
It never tops up an ordinary dry crank. `wet_reserve` tracks eligibility,
not fuel quantity. The advisory cooldown also covers weak combustion
that is still present on the frame the starter is released.

The gate stays open for an engine found running, a windmilling relight
and the first minute following an automatic or quick start. The simulator
cranks without priming on these commands. The gate acts through
the power limit the plugin already owns and those two values, which it writes
only during a start. Disabling the plugin or a new flight takes back an engine
failure the plugin set, and one set by anybody else is left alone.

**Magnetos and plugs** (ignition.rs; POH 4-14 limits of 175 RPM drop and
50 RPM difference, POH 3-19 for rough running). The simulator makes the
symmetric single-magneto drop (about 67 RPM at 2,200 RPM). The plugin adds
1.7 % power on the left magneto alone (about 12 RPM more drop), a plug that
fires alone runs its exhaust 40 °F hotter, and a cylinder with no live plug
loses a quarter of the power, runs rough, and its exhaust falls by about
550 °F within seconds and its head by 150 °F over minutes. `fault/magneto`
(1 left, 2 right) and `fault/plug` (1 to 4 the left magneto's plug in that
cylinder, 5 to 8 the right magneto's) are what a run-up should catch.

**Tank feed** (fuel_feed.rs; POH 3-10 and 3-19 for the response). Below
0.4 gal in the selected tank the outlet uncovers in turns: power surges
by up to 80 % at 0.7 Hz and fuel flow with it. The simulator stops the
engine when the tank is dry. After that the lines hold eight seconds of
air, cleared at one second per second by the engine-driven pump (turning
above 500 RPM) and four more with the boost pump, so switching tanks with
the boost pump on restores power in under two seconds and without it in
about eight.

**Foreign writers.** A correction that finds another writer stands down
alone (the rest keeps running), is reported in `sr20g6/field/conflict` as
a bit and in the log, and comes back after the value has been the
aircraft's own for two seconds, or when an aircraft or airport loads.

Read-only datarefs: `oil_psi`, `oil_delivery`, `oil_temp_rise_f`,
`oil_damage`, `seized`, `filter_ice`, `induction_blockage`,
`induction_opening`, `alt_air`, `start_caught`, `start_quality`,
`start_factor`, `start_charge_s`, `start_weak_peak`, `start_weak_s`,
`warm_charge`, `warm_film`, `wet_reserve`, `deposit_loss`,
`flooded`, `underprimed`, `feed_surge`,
`feed_air_s`, `starved`, `feed_loss`, `ignition_loss`, `dead_cylinders`,
`egt1_f`..`egt4_f`, `cht1_f`..`cht4_f`, `conflict`. Simulator check:
[engine_study.py](engine_study.py), one phase per run.

The weak-firing peak is the maximum allowed fraction of normal engine
power while a failed attempt is held by the ignition model. The duration
counts those physics frames. Both reset on a new starter engagement.
Separate reads of the firing flag and the instantaneous power fraction
can span the release of the starter.

In 1.39 AP, natural plug deposits continue to affect power and roughness.
They no longer release the ground induction and fuel corrections at
the first nonzero loss. The permitted loss must match the deposit
calculation, including ordinary timing on a single magneto. Wear,
faults, fuel starvation and weak firing keep their independent checks.
The plugin still releases its extra ground corrections on departure.

## Offline checks

From the repository root, run the model's checks in
[condition/tests.rs](../../crates/sr20g6-core/src/condition/tests.rs).

~~~powershell
cargo test -p sr20g6-core condition
~~~

The checks cover normal running, rich idle, warm and cold run-ups, recovery,
temperature boundaries, low oil, service, state validation, invalid sensor
samples, stopped engines, zero-timestep queries and agreement at 1 and
120 updates per second. The [headless plugin checks](tests/contract.py)
also exercise priming, starter timing, governor faults, severe oil loss and
restoration after disable. They use synthetic sensor inputs independently of
X-Plane's flight model.

## A complete engine cycle in the simulator

Use an isolated 1.39 trial and the hidden aircraft test session.
The two observers below are intended for that harness. Use the
same trial file and version on both. Keep full-rate simulation
and let the harness handle the exit and restoration.

1. Run `engine_cycle.py --soak 40` as a single card. Use
   `--soak 135 --brisk` to exercise a larger power change and
   `--soak 90 --meter` for a separate fixed-throttle segment.
   These are three distinct flights. The test starts cold, taxis,
   checks the magnetos, takes off at Caldwell, changes mixture
   in level flight, lands and stops before a warm restart.
2. Queue `condition_readback.py --previous 0002-cycle --reload`
   immediately after the cycle, substituting the actual sibling
   directory name. It requests a new cold flight and then a full
   aircraft reload. It compares both resulting states with the
   pre-reload file and the state after the flight. It never sets
   any of the persisted values. The optional `--standalone` mode
   replaces `--previous` for troubleshooting after a short ground
   test. It cannot verify a flight.
3. After the harness quits and restores the session, run
   `reference_cycle.py` with the session directory. This checks
   for a real unload and second plugin start. It also verifies
   the hashes of the scripts and trace, the checks throughout
   the flight and the exact condition record. The engine hours
   at reload precede subsequent running-engine tests.

See the [systems results](../../docs/sr20g6/engine-1.39-ap.md#post-flight-condition-and-controls).
The save file contains operating hours, time since inspection,
oil quantity, deposits and wear. Neither residual starting fuel
nor exhaust heat is part of this record.
