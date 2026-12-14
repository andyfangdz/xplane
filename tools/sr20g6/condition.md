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
supply = u(sump_qt / 5.5)^2, or 0 for a failed oil pump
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
loss = max(plug loss + wear loss, 0.96 starvation, 0.12 start_roughness)
~~~

Wear saturates at 1. The deposit equation uses an exact exponential step
for each constant sample. At 70% power, an hour consumes 0.062 simulated
quarts. At 900 RPM, 8% power and full rich, twenty minutes raises the
deposit fraction from zero to about 0.632. These are regression checks.

The rating reduction includes a 3 Hz variation of amplitude 0.012 times
the larger roughness value. Total loss is limited to 96%. This is a severe
loss of power model, without mechanical seizure. The 5.5 qt pickup curve
and starvation response are estimates. Gauge failure alone cannot reduce
power. The custom oil pressure gauge scales the indicated pressure by
`supply`. The engine calculation uses the separate physical pressure channel.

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
and decays over 240 seconds when stopped. On a ground restart with fuel
pressure, mixture at cutoff and no existing prime, the plugin transfers
the estimate to X-Plane's intake once on starter engagement. It expires
even after a failed attempt. `warm_charge` reports the requested transfer.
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
raises it to 60 seconds. These are simulator cues. Flooded no-start behavior, individual magneto RPM
drops, starter damage and injector spread have no real-aircraft calibration.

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
