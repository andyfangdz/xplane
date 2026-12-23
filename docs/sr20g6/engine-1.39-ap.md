# SR20 G6 engine systems in 1.39 AP

See the [final AP measurements](verification-1.39-ap.md) for the
installed build, the [restart and oil traces](thermal-1.39-ap.svg)
and the remaining limitations. The notes below include development
trials that preceded the final rerun.

These are simulator tests on the separate Field aircraft.
The [Rhino test aircraft](rhino-1.38v.md) stays at 1.38V.
The [AO checks](ground-1.39.md#verification-on-ao) found a
fuel-flow drop during rich ground running and left uncertainty
in hot starts and 1,600 RPM exhaust temperatures. The tests here
include off-nominal simulated starts, alternate control inputs
and a complete flight to separate those effects. The results do
not establish real aircraft procedures or limits.

## What changed

The [condition model](../../crates/sr20g6-core/src/condition.rs)
now reports the power loss from deposits separately. On the ground
the [fuel calculation](../../plugins/sr20g6-field/src/engine/adjust.rs)
recognizes that exact loss, including its combination with the normal
single-magneto timing loss. Fouling still changes power and
roughness. The mixture and charge still control fuel input. An
independent ignition fault, a fuel interruption, additional wear
loss, a seizure or a failed start is outside this exception. Airborne
derates and the external-writer guard retain their previous behavior.

The simulation accumulates deposits during rich, low-load running.
It burns them off with heat, load or a lean mixture at higher RPM.
The onset of roughness in this model is 0.40 on both magnetos and
0.20 on one. The rates, fractions, thresholds and loss factors
are simulation assumptions. The qualitative effect of rich operation
and low temperature on plug fouling is discussed in the
[Lycoming IO-390-C maintenance manual, chapter 74](https://www.lycoming.com/content/maintenance-manual-IO-390-C-Series).
The operating context is the [SR20 handbook, Section 4](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=140),
P/N 11934-005, Reissue A with TC 21-01. All deliberate faults and
timing variations below are simulator experiments.

### Starting fuel and starter release

The [start gate](../../crates/sr20g6-core/src/start.rs)
used to treat an acceptable fuel-to-air condition as evidence
of available fuel. On warm cranks the quality calculation can give
a perfect rating with no prime at all. Repeated writes of 0.275 to
the native intake could then keep filling an empty port.

AP separates two sources. A witnessed running engine can leave a
[decaying film](../../crates/sr20g6-core/src/engine_health.rs)
for one attempt. A witnessed flood can leave a clearing charge, capped
by the remaining equivalent prime. The existing native intake takes
precedence. Turning the starter again cannot create either supply.
A slightly rich charge can be good enough for sustained ignition.
An intermediate build allowed that overlap to re-arm the reserve.
The failing test saw 0.275 return after emptying the intake. AP
requires a flood severe enough to prevent sustained ignition before
setting the reserve. A slow pass through the overlap now releases
fuel once. Tests cover oil at 45, 83 and 168 °F and a separate
plugin check empties the native port during the crossover.
These are normalized simulator quantities. Recorder fuel flow
does not measure the film.
A weak engine can still report combustion during starter release.
It now gets the same cooling advisory as a dry failed attempt.
This indication does not lock out the starter.

### Evidence of weak firing

During an early AP test, a web query saw a normal start factor while
the shaft was absorbing power. A query for several values can span
different simulation frames. The plugin now accumulates duration and
maximum weak power factor on the flight loop and retains them through
release until the next engagement. The [recovery observer](../../tools/sr20g6/restart_sequence.py)
keeps the independently queried value for diagnosis. It checks the
accumulated values, the actual shaft output, fuel state, starter,
oil pressure and a sustained idle after recovery.

The same tests exposed a second issue. A flooded crank produced
over 1,200 °F of native gas temperature at less than 245 RPM.
The cockpit bank mean rose almost 300 °F. The start gate was
already limiting power to weak pulses. The probes were responding
as though the engine had started.

The [probe model](../../crates/sr20g6-core/src/eis/ground.rs)
now sees the current frame's start decision. A starter-dependent
pulse only heats the fast element. Its input is the positive
gas excess over the coast temperature times the fraction of firing
above the gate's 2% numerical floor. The pulse decays on the
existing six-second time scale. The original cooling clock and
stored heat continue. Successful firing inherits the current
indication once. The four native readings are never written.

### Recorded crank-and-stop events

The [crank comparison](../../tools/sr20g6/reference_crank.py)
reads the same 5,135 de-duplicated recording files as the ground
mixture review. Require three one-second samples below 50 RPM,
a first observation at or above 60, two to five samples turning,
a peak of at least 120 and below 300 RPM, then three samples below
50. Apply the stationary motion guards and require all four EGT
and CHT channels. One event per file per comparison. Subtract the
mean of the four EGTs one sample before cranking from the maximum
bank mean through the third stopped sample.

| Oil before crank | Files by group | Peak rise p10 / median / p90 | Largest rise |
| --- | ---: | ---: | ---: |
| Below 110 °F | 10 / 3 / 25 | −0.66 / 8.87 / 26.26 °F | 48.81 °F |
| 110 °F or above | 3 / 0 / 7 | −0.98 / 3.49 / 8.53 °F | 14.56 °F |

These are observed low-speed events. The recordings do not identify
the starter command, control positions or cause of the stop.
The comparison uses four evenly spaced simulator sampling phases.
The narrower subset also requires oil, outside temperature, bank EGT
and bank CHT within 25 °F, 10 °C, 60 °F and 20 °F before cranking.
For the cold excess-prime test 16 files met all four criteria.
Their median rise was 13.25 °F. No file met those criteria for
the hot excess-prime test. The 50 °F software regression threshold
is a gross-error check on the model.

### Separate the pilot from the probes

The data logger samples once a second. Its first point above
500 RPM can lag firing. The [stationary reader](../../tools/sr20g6/reference_start_thermal.py)
keeps the original match and score. It also resamples each
higher-rate simulation trace at offsets of 0, 0.25, 0.5, 0.75
and 1 second. The recordings stay fixed across these five checks.
They show timing sensitivity. The primary result always uses zero.
AO's 135-second restart gives 45.94 °F at zero,
29.19 °F at half a second and about 21 °F at one second.

A second diagnostic moves the throttle sooner. It uses the same
engine and probe code, changes the pilot's starter pulse and allows
the early lever movement only after combustion, indicated oil
pressure and mixture restoration. Neither test sets engine RPM,
oil temperature, EGT or intake fuel directly.

With the first AP pressure calibration, both 135-second tests
began near 498 °F EGT and 295 °F CHT. Against the three recorded
starts used for the original sustained comparison, earlier power
reduced RPM error over the first six readings from 381 to 131
and EGT error over seconds 0–15 from 36.02 to 15.50 °F. The
faster run's own match retained only two of the three files
because one missed its speed criterion by 7.6 RPM. Its primary
two-file score was 24.06 °F. Neither the three-file diagnostic
nor the sampling sensitivity substitutes for the primary result.

## Probes through descent and rollout

The first continuous flight exposed a boundary that the level-flight
tests had missed. With full rich restored, the aircraft passed
18 inHg at about 118 KIAS. Cruise compensation faded from 0.91
to 0.44 and then 0.02. The indicated bank mean dropped from
1,201.82 to 1,109.81 °F in about a tenth of a second. Raw gas
temperature changed by about 4 °F. Once established with full
flaps, the four indicated EGTs averaged 1,032 °F.
At the same controls the median of 799 recorded flights was
1,320 °F. The head temperatures averaged 287 °F against 319 °F.
Those numbers come from the early flight with a firm landing and
an unsuccessful observer cleanup check. It is a diagnostic trace,
excluded from verification.

### Data selection

[The comparison](../../tools/sr20g6/reference_arrival.py)
uses continuous segments in the same 5,135 files. For stable
flight take 10 adjacent readings at a time, with no overlap.
Require oil above 130 °F, all four exhaust and head channels,
airspeed and attitude data, and ranges smaller than 150 RPM,
1.15 US gal/h and 1 inHg per window. For the low-altitude
curve require 2,175–2,590 RPM, 10–23.5 inHg, 70–140 KIAS,
pressure altitude between −400 and 4,900 ft, bank below 28°
and vertical speed below 1,100 ft/min in magnitude. Use the
same normalized flow convention as [cruise](egt-1.39.md).
The fitted range is 10.65 to 15.30 normalized US gal/h.
The recorder has no mixture-lever channel.

Separate files by even and odd ordinal in the de-duplicated
input stream. Each file has equal initial weight regardless
of the number of steady windows. Estimate the bank mean with
ten iterations of a robust least-squares fit with a 20 °F
transition. The terms are manifold pressure, normalized flow,
outside temperature, pressure times flow, squared flow and RPM.
The fit on 1,368 files has 21.39 °F mean absolute error.
Turnover of the quadratic at very rich settings would be
misleading. The implementation limits the flow coordinate at
14.6 on that side. The four additive cylinder offsets sum to zero.

| Unused for fitting | Files | Bank bias | Bank mean absolute error |
| --- | ---: | ---: | ---: |
| All | 1,382 | −0.47 °F | 20.43 °F |
| Group 1 | 332 | +14.26 °F | 17.48 °F |
| Group 2 | 63 | +5.28 °F | 13.39 °F |
| Group 3 | 987 | −5.79 °F | 21.87 °F |
| Below 16 inHg | 1,283 | −3.18 °F | 23.87 °F |

The holdout measures the steady curve against recorded **inputs**.
The files come from the same three systems. The cylinder offsets
and dynamic comparisons use pooled data. Compare the flying
simulation separately. For its final approach use seconds
−42 to −23 from the downward 70 KIAS crossing. Select the first
eligible hold per file within 85 RPM, 0.65 US gal/h, 1 inHg,
12 knots, 1,250 ft, 10 °C and 430 ft/min of that window. Keep
the native and indicated results on the same simulation clock.

### Dynamics and protection

* For a brisk reduction, 205 files (37 / 19 / 149) have a
  qualifying 18 inHg crossing and a drop below 9.5 inHg and
  4 US gal/h by second three. The largest one-second decrease
  from two seconds before to three seconds after the crossing
  had a median of 33.01 °F and a 90th percentile of 54.24 °F.
  The largest was 79.04 °F. Relative to second −2, the median
  changes at +2, +5 and +10 were −28.14, −113.76 and −205.41 °F.
  At +5 the recorded median was 4.34 inHg and 1.44 US gal/h.
  The earlier simulation was closer to 7.7 inHg and 2.1 US gal/h.
  Treat the transient as a comparison of shape and timing.
* For arrival, 99 files (34 / 2 / 63) have similar preceding
  load, a descent, a downward 70 KIAS crossing and subsequent
  deceleration. The median EGT at −11, 0, +8 and +22 seconds
  is 1,315, 1,165, 1,053 and 1,030 °F. The corresponding CHT
  values are 310, 309, 308 and 305 °F. The speed crossing
  provides a common clock. It does not indicate wheel contact.
* For head cooling, 14 files (6 / 0 / 8) provide three full
  minutes of comparable history, with similar entry power,
  speed and head temperature. The median within-file change
  by 70 KIAS was −23.55 °F and by 30 seconds later −31.55 °F.
  The medians of individual changes differ from subtracting
  the two cross-sectional medians.

[The arrival model](../../crates/sr20g6-core/src/eis/arrival.rs)
keeps a five-second probe response between the ordinary cruise
estimate and reduced power. At very low charge the steady fit
gives way to a bounded gas offset. The correction requires a
warm, running engine, nearly full-rich mixture and a plausible
relationship between power, throttle and manifold pressure.
The test allows the propeller to drive a throttled engine.
Cutoff, torque loss with an open throttle, an outlying probe
or a failed health check bypasses the estimate. A ground roll
can only inherit it from flight and hands back to the normal
ground model between 22 and 12 m/s. Small native differences
pass through. Ignition and plug effects are added separately.

The head model retains only previously observed heat. Its
205-second cooling time and maximum 65 °F residual are
assumptions. It preserves individual differences and can
only raise the ordinary reading up to a hottest head of
350 °F. A hotter reading or a large channel excursion passes
through immediately. A separate regression gives the same
engine two different probe histories. Both produce exactly
the same plug clearing. The engine condition calculation
uses native head temperatures before any display updates.

## Metering during plug fouling

The [ground observer](../../tools/sr20g6/engine_ground.py)
uses rich low-power running to build deposits, a fixed throttle
to cross the onset of derating, then separate mixture and
higher-power clearing holds. It operates the simulated controls.
It never sets a deposit level. It reads plugin flow, X-Plane's
fuel mass rate, tank mass and the engine page's totalizer.

On the first corrected build the index rose from 0.026 to
0.382 during rich running near 980 RPM. At constant controls
it then rose through 0.40 to 0.416. Flow on either side
averaged 3.0563 and 3.0483 US gal/h. The largest adjacent
change was 0.00031 US gal/h or less. At a fixed lever near
1,200 RPM the mixture excursion reduced flow from 2.85 to
2.20 US gal/h, and the return to rich restored 2.85. With
the lean, higher-speed hold at about 1,700 RPM the index
fell from 0.277 to 0.084 in 125 seconds.

The right and left drops were 81 and 89 RPM with deposits
and 67 and 79 RPM after clearing. These are sequential
measurements. Heat during the first magneto test already
reduced the index from 0.37 to 0.28, so the checks exercise
single-magneto sensitivity. They do not measure a both-magneto
derate above 0.40. The fixed-control window does that separately.
Over each of three fuel intervals, tank and totalizer errors
against integrated flow were within 0.84%.

## Fuel flow on downwind

The pilot in the first gradual trial spent less than three seconds
continuously near 2,490 RPM and 11.6 inHg. Fuel flow there was
about 3.8 US gal/h. This is a transient diagnostic. The existing
[power model](../../crates/sr20g6-core/src/power/ground.rs)
fades the shaft schedule between 14 and 12 inHg. At these pressures
the propeller can turn the engine with very little net shaft power.
Losing the shaft estimate also removed the estimate for metered fuel.

The new fuel calculation supplies the missing fraction of steady
charge while throttled in flight. It leaves the commanded power
and governor alone. The pressure, speed, mixture, temperature
and health checks control when it can act. Power loss at an open
throttle, low fuel pressure, a stopped engine, cranking and ground
operation are covered by separate tests. The change is in the
simulated fuel consumed as well as the number on the engine page.

To measure it, a separate [test pilot](../../tools/sr20g6/tests/circuit.rs)
holds a fixed throttle position early on downwind. The simulator
determines manifold pressure, RPM, airspeed, fuel flow and temperatures.
The normal speed controller takes over again at the first of two
limits, 103 KIAS or 6,720 ft back from the threshold in the runway
coordinate frame. This is independent of the brisk and gradual
tests and makes no change to the aircraft package.

Select windows within 60 RPM and 0.4 inHg of the pressures and
speeds above, 12 kt of 110 KIAS, 10 °C of 19 °C and 1,250 ft of
1,700 ft pressure altitude. Limit vertical speed to less than
500 ft/min in magnitude. Leave fuel flow out of the matching
variables. Use the first eligible ten-reading window per recording.
In the simulator keep the longest continuous visit in the first
40 seconds after crossing 18 inHg. Report its duration, then
the median for visits of at least three seconds. For visits of
at least ten seconds also keep the last ten readings at one-second
intervals, with the same stability checks for pressure, speed of
rotation and fuel flow. An unstable result remains in the report.

## What a 1,600 RPM match means

There are three separate questions for the first two minutes.

1. How do the probes warm at broadly similar RPM? The historical
   comparison includes all eight stationary starts at this power.
   It compares each sensor with the median of that same sensor
   at each second.
2. How similar are the controls? The last minute must be within
   50 RPM, 0.25 US gal/h and 0.5 inHg, using the median of each
   measurement over those 60 seconds. This set can change when
   the simulated pressure, fuel flow or even the time of a small
   throttle adjustment changes.
3. What changed for a fixed set of recordings? Keep both original
   AO selections by passing the historical RPM, flow and pressure
   to the [reader](../../tools/sr20g6/reference_start_thermal.py).
   This freezes membership without claiming continued agreement
   on the new control values.

For every such subset the reader reports `pooled_separation_f`.
It takes the absolute difference between the eight-start median
and the subset median at each second for each of the four EGTs.
It then averages the 240 differences. For any single simulation
trace, adding its two mean absolute errors must give at least
that separation. Averaging cylinders before taking absolute
differences would hide disagreements of opposite sign.

| AO selection | Reference separation | AO error against eight | AO error against subset |
| --- | ---: | ---: | ---: |
| Standard | 39.054 °F | 13.41 °F | 25.67 °F |
| Direct | 42.220 °F | 17.24 °F | 24.98 °F |

AO was within 0.03 °F of the mathematical minimum **sum** in both
comparisons. This says nothing about an individual sensor's absolute
accuracy. It means that tuning one trace to make one of these numbers
much smaller necessarily moves it away from the other target.

On the early AP metering trial both pilots selected the same two
flights, with only 7.69 °F between that reference and the
eight-start median. One of the two original files had a bank mean
near 1,165 °F with little cylinder separation. The new pair had
bank means near 1,220 and 1,240 °F. Recorded mixture position
is unknown. The broad group includes very different histories of
fuel flow, pressure and prior engine heat. A single set of
fixed simulated controls cannot reproduce them all.

The revised probe uses the measured speed and the mean head
temperature. At high flow the fast element starts with a 4.75 s
time constant. The slow element can respond in 50 s on cold heads
and returns to 65 s as the heads warm. A witnessed hot stop can
shorten the latter separately as power returns. The response
depends on heat retained in the heads and heat lost at the probes.
No elapsed time from a scripted control change is an input.
Head heating itself stays unchanged. On the early trial, head
temperature rose about 110 °F over two minutes while the two
closest recordings rose 109.5 and 110.8 °F.

## Post-flight condition and controls

A new flight can reuse a plugin already in memory. For this
test the [observer](../../tools/sr20g6/condition_readback.py)
requests a cold flight and reads the saved hours, time since
service, oil quantity, plug deposits and wear. It then asks
X-Plane to reload the **same aircraft** while stopped. The
[review](../../tools/sr20g6/reference_cycle.py) requires both
unloads, both initializations and a clean quit in the simulator
log. It checks observer and trace digests, the exact saved
record and the five numerical values in both loads, each to
within one millionth. The captured bytes are from the moment
of the reload, before the subsequent running-engine check.

The first circuit and a shorter parked test exposed a failure.
All five quantities returned intact. During the complete reload
X-Plane reported a running-start preference of one and a stopped,
unpowered engine. The original initialization left the selector
at LEFT, turned on the avionics switch and left the CAPS safety
pin out. The test stopped there.

The [systems conversion](../../tools/sr20g6/caps.py) now checks
for this combination on the first physics update. It requires
the machine on the ground near zero speed, a stopped engine,
both batteries and generators off, starter, ignition and pump
off, throttle closed, mixture at cutoff, and the unchanged
combination of selector, avionics and CAPS controls. It does
not write the simulator preference. The check is then spent.
The [Lua tests](../../tools/sr20g6/tests/caps.lua) cover normal
running starts, auto-start, individual power sources, air and
ground movement, commands, pause, replay, and later changes
to the same switches. On each live cold load the observer
checks the switches throughout initialization and requires
the parked interlock before accepting the reading.

## Heat through the run-up

A complete flight exposed a problem with ground indications at
the 2,200 RPM check. The previous correction lost authority from
1,750 to 2,250 RPM. At 2,200 it had only 2.8% left. On an early
continuous run, throttling back took native gas from 1,086 to
748 °F in a quarter second. The displayed mean fell from
1,104 to 815 °F and then rebounded as RPM fell. The head
indication dropped 14 °F while the native heads were still
warming. Matching the earlier idle and cut-off results did
not detect either discontinuity.

[The run-up comparison](../../tools/sr20g6/reference_runup.py)
uses the stationary and continuity checks from the ground mixture
review and a downward crossing through 1,800 RPM. Require 18
readings from seconds −20 to −3 with a median between 2,020 and
2,300 RPM, all above 1,860 RPM, spans below 265 RPM and 1.65 inHg
and oil above 80 °F. At seconds +7 to +13 require every reading
between 490 and 1,350 RPM. Of 1,460 events in the 5,135 files,
the first qualifying event per file gives 1,454 examples
(362 / 86 / 1,006). From −2 to +13, the median largest change
in bank EGT over one second is 20.47 °F. The 90th percentile
is 39.43 °F and the largest is 70.28 °F. For head temperature
those values are 0.40, 0.56 and 17.86 °F. These are recordings
of a power reduction. They do not establish ignition position.

For the simulator use the same crossing and one-second spacing.
Measure the largest change at four sampling offsets, keeping
the zero offset for the main comparison. Compare with files
that match the median before the reduction within 85 RPM,
25 °F oil temperature, 10 °C outside temperature and 900 ft
pressure altitude. One additional comparison limits differences
in fuel flow to 0.75 US gal/h and manifold pressure to 1 inHg.
A separate comparison limits the difference in subsequent idle
speed to 120 RPM. Never match on exhaust temperature.

At low speed and a moderate throttle setting, AP now retains
the ground response through the magneto check and return to
idle. The extension tapers out between 60% and 80% throttle,
between 4 and 11 m/s groundspeed and between 2,250 and 2,500
RPM. The existing departure limits apply at high throttle.
The ignition model still adds individual cylinder effects.

### A longer warm-up

The [warm-up comparison](../../tools/sr20g6/reference_warmup.py)
uses the first 330 seconds from the first reading above 500 RPM
after a stop. Keep slow taxi below 13 knots groundspeed and power
below 1,750 RPM from the tenth second. Require continuous motion,
power and temperature channels over the interval. Match mean speed
of rotation within 120 RPM, initial oil and mean head temperature
within 10 and 15 °F respectively and outside temperature within
10 °C. Each file contributes at most once.

The first full flight matched 118 files. The head indication
tracked the median for three minutes, then stopped gaining
ground relative to the native reading. A 32 °F limit clipped
the estimate. At 330 seconds the rise was 163.48 °F against
a median rise of 185.90 °F. AP keeps the same heat equation
and raises the available margin gradually to 64 °F as the
coldest head warms from 135 to 185 °F. The hottest head and
input continuity guards still apply. Temperature history alone
cannot change plug deposits, mixture, oil pressure or power.

## Stationary pressure at run-up

The lower-speed pressure correction originally tapered out at
2,100 RPM. This gave a particularly flat manifold pressure
response from 1,800 to 2,000 RPM. The first seven-hold test
used a normal start, warm-up, magneto check and idle check,
then fixed throttle for 16 seconds per setting from 2,200 down
to 1,600. Each last ten-second sample needs spans below 75 RPM,
0.45 US gal/h and 0.75 inHg. Require three wheels down and
a stationary, healthy engine on both magnetos.

The [reference](../../tools/sr20g6/reference_runup.py) uses
disjoint ten-second stationary blocks, matched within 50 RPM,
25 °F oil temperature, 10 °C ambient temperature and 900 ft
pressure altitude. Use the median of qualifying blocks per file
before pooling. Fuel and pressure are outcomes. The recordings
do not identify mixture or ignition key position. In particular,
a 2,100 RPM record can be a single-magneto reading at the same
throttle as a higher both-magneto speed.

An additional low-speed opening range retains part of the intake
correction through the run-up. Its influence falls to zero at
11 m/s, 68% throttle or 2,390 RPM. The earlier taxi correction
still applies separately wherever larger. The charge estimate
transfers back to the original fuel schedule between 2,180 and
2,250 RPM. The same model applies at a normal ground magneto
check. The old ceiling on the single-magneto fuel coefficient
remains. No extra ground correction is active at full throttle
or off the ground.

Compare the pressures with measured shaft power as well as the
file medians. The [local chart approximation](../../tools/sr20g6/reference_static.py)
uses the IO-390-C installation and operation manual, Figure C-1,
near sea level. For example the first test at 2,114 RPM gave
83.6 hp. Forcing pressure to the recorded median would imply
about 103 hp on that approximation. The approximation omits
the installation effects and exact mixture. It serves as a cross-check only. A pressure shortfall can remain where these
references disagree.

## Departure probes

The first full instrumented circuit showed mean bank differences
of −130 °F EGT and +54 °F CHT in climb. All 121 one-second
readings of both banks were outside the respective central 80%
bands of the matching recordings. A separate issue at takeoff
power was a rise of 74 °F EGT in under 0.2 s as the stationary
model released.

The [departure comparison](../../tools/sr20g6/reference_climb.py)
uses the first crossing of 1,800 RPM during acceleration from
low speed, with seven seconds before it and 180 seconds after
it at 1 Hz. Require a takeoff, sustained high power, altitude
gain, valid probes and no gap. This gives 1,705 candidate
departures. Use at most one per file in each comparison.

The EGT fit uses five disjoint 20-second intervals from +40
to +139 s at sustained power. Screen on speed, flow, pressure,
temperature and normalized charge. Fit on even-numbered files.
The inputs are fuel flow normalized by RPM, manifold pressure
and absolute temperature, its square, manifold pressure relative
to local station pressure, ambient temperature and RPM. Using
absolute manifold pressure alone for the pressure term reversed
the measured trend with altitude. Ten least-squares passes reduce
the influence of errors above 20 °F.

| Recorded controls | Files | Mean bank error °F | Mean absolute error °F |
| --- | ---: | ---: | ---: |
| Fit | 407 | +0.78 | 11.06 |
| Odd-numbered files | 438 | +1.71 | 10.32 |
| Odd, group 1 | 154 | +2.20 | 8.71 |
| Odd, group 2 | 21 | +1.84 | 11.51 |
| Odd, group 3 | 263 | +1.41 | 11.17 |

These numbers use the bounded, rounded formula and the recorded
controls. The check files informed the choice of model, so they
cannot establish accuracy on a new aircraft. The files come from
only three recorder groups. The installation uses zero-sum cylinder
offsets close to the four median residuals. It passes through small
native cylinder deviations and responds to changes in charge over
5.5 s. The [climb filter](../../crates/sr20g6-core/src/eis/climb.rs)
requires a low-power ground observation followed by a powered roll.
An airborne load or static run-up alone cannot enable it.

The first climb trial used a fixed 108 s time constant. The
revised head response changes from 60 s at 330 °F and below to
150 s at 420 °F and above as the native bank warms. It cannot lower a steady temperature indefinitely or
raise a falling temperature above the underlying reading. The
lag is limited to 110 °F and eight times the margin of the hottest
channel to the caution range. A hot channel, abrupt change on
any head, unusual cylinder spread, invalid data or loss of engine
health releases the estimate. Raw temperature, engine damage and
operating limits remain separate. The time constants, transfer
weights and margins are simulator assumptions.

For the live trials, use the same recordings throughout. Match a
20 °C, 180 ft departure within 10 °C and 900 ft. From +23 to
+142 s require sustained high power, median flow within 1.4 US
gal/h of 20 and median airspeed within 12 kt of 100. This leaves
297 files (126 / 0 / 171). Restricting the mean head temperature
four seconds before the crossing to within 25 °F of 270 leaves
79 (64 / 0 / 15). A closer check at ±10 °F gives 29 files.
This last comparison was added after seeing the cooler initial
heads. It is a sensitivity check on the development sample.
Compare native and indicated bank means against the second-by-second
medians from +25 through +145 s. Also compare the
change relative to each flight's starting temperature. Keep the
recordings at 1 Hz.
The simulator check rejects a power interruption between samples
and any gap of half a second or more.

Before the departure filter the head indication rose about 171 °F from the
crossing to +145 s. The median increases in the two populations
were 59 and 75 °F. The simulated heads also started cooler. Read
the absolute errors, rates and peak native values together.

The first climb trial reduced mean bank error against all 297
departures from 130.22 to 10.77 °F on EGT and 53.79 to 24.28 °F
on CHT. Against the 79 closer departures the indicated CHT
error was 9.34 °F. The heads warmed a little too slowly at first
and then too quickly. This prompted the change in the time
constant. The caution guard is unchanged. At +145 seconds it
can already limit the available correction.

## Cooling during a longer stop

In 151 of the 218 sustained restart events the mean exhaust
temperature three seconds before the crossing was already below
the mean head temperature. A decay toward the heads alone cannot
reach that state after a hot stop. The exhaust system also loses
heat to its surroundings.

The [soak comparison](../../tools/sr20g6/reference_soak.py) uses a
downward 500 RPM crossing after ten continuous seconds of ground
running below 1,700 RPM. Require a warm engine, oil above 90 °F
and valid probes. End the stationary trace at missing data,
motion, invalid readings or a shaft speed of 150 RPM or more
after the initial three samples. This last condition matters.
One apparently continuous record of nearly 500 seconds contains
two bursts of rotation before the engine actually restarts.
Counting them as passive cooling would mix cranking and heat loss.

For an indication-only comparison, use the last running EGT, the
observed head at each interval and ambient temperature at the stop.
The timing resolution is one second. Count each file once per
interval. The formula already captures the first rapid drop.
Let u be the cube of elapsed seconds divided by 680, evaluated as
`(seconds / 680)³`. Subtract `0.44 × u / (1 + u)` times the
positive difference between head and ambient temperature. Use
the air temperature at the witnessed cutoff. A later weather
change cannot move the baseline. A cold load has no such history.
This correction adds no heat, changes no oil or head behavior,
and supplies no starting fuel.

| Seconds from last running reading | Files | Earlier EGT MAE °F | With air cooling °F |
| ---: | ---: | ---: | ---: |
| 60 | 30 | 21.86 | 21.92 |
| 120 | 10 | 19.12 | 19.34 |
| 135 | 6 | 9.26 | 9.24 |
| 180 | 5 | 8.34 | 8.57 |
| 270 | 3 | 10.61 | 8.38 |
| 300 | 2 | 4.97 | 1.20 |
| 360 | 2 | 9.16 | 2.61 |
| 420 | 2 | 13.85 | 3.75 |
| 460 | 2 | 16.88 | 4.48 |
| 500 | 1 | 18.61 | 5.63 |

These are development comparisons on recorded inputs. Eight
qualifying restarts have a continuous link to the previous stop,
with no evidence of an intervening crank. Their mean absolute
error at the pre-start reading changed from 66.13 to 65.42 °F.
This set contains faster cooling examples. The largest error
remains 113 °F. Short, repeated stops are still uncertain.

Separately, look for an earlier shutdown on the same recorder
within two hours. Reject intervening known starts, rotation into
the cranking range, an ambient difference of 15 °C or more, or
a pressure-altitude difference of 400 ft or more. Thirteen pairs
with a gap survived. Eleven had at least 500 seconds between
observations. All eleven had exhaust cooler than the heads.
The mean absolute difference fell from 49.72 to 11.75 °F on
those eleven. This informed the assumed long-term heat loss.
A gap can conceal another start, motion or a change in cooling
conditions. The result suggests a trend only. It cannot validate
the actual time parked, an unobserved fuel film, the native oil
temperature or the time the starter should take.

## One warm charge after parking

The [SR20 handbook, Section 4, pages 4-10 and 4-11](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf)
distinguishes the warm engine from a cold start. The simulation
checks both, including a warm restart with no new prime. The
handbook does not specify the residual fuel in an X-Plane port,
a usable time for it, or a guarantee of a successful start.

Of the 218 sustained warm restarts, 44 files have oil of at least
110 °F and 20 continuous stationary samples below 50 RPM from
−23 to −4 seconds before crossing 500 RPM. Screen out motion,
missing flow and implausible values. Take the first eligible
event per file. Flow stayed at zero in 27 files (11 / 3 / 13).
Seven showed more than 1 US gal/h. The last three seconds fall
outside this stopped comparison. A flow sensor cannot establish
mixture position, the use of a pump or the residual fuel mass.
The longest uninterrupted paired interval from shutdown to
the pre-start sample was 274 seconds. The longer simulator tests extrapolate.

In the first parking trial, a 270 s wait left 0.07885 of
normalized intake capacity for the crank. The simulated engine
fired at 154 RPM. After a separate 465 s wait the oil was still
134 °F but the remaining 0.03499 was spent by 170 RPM with no
firing. Key release, cleanup and restoration succeeded. The
failed attempt stays in the development results.

The earlier single 240-second exponential lost too much of the
charge to reproduce a warm start in that test. The new
[intake model](../../crates/sr20g6-core/src/engine_health.rs)
retains the same maximum of 0.25 and two-second build-up during
observed warm operation. The excess over 0.18 drains with a
45-second time constant. The film loses another 0.00016 per
second while stopped. These assumed rates preserve the ten-
and sixty-second checks and leave no usable transfer at twenty
minutes. The engine has to have run. Heat alone provides
nothing. An existing native charge, no fuel pressure, an
interrupted crank and a second attempt after spending the
film cannot receive another transfer. Native firing coincident
with engagement spends the reserve without adding any fuel.

The [parking comparison](../../tools/sr20g6/reference_soak.py)
checks that the film never increases while parked, the intake
is empty before cranking, no prime or wet reserve is present,
the transferred amount is bounded by the remaining film and
the engine keeps running after starter release. The final
analysis also requires a two-minute hold and a stable idle.
The observer never writes intake fuel or a running flag.

## Which warm restarts are comparable

The [restart reader](../../tools/sr20g6/reference_start_thermal.py)
uses the upward crossing through 500 RPM as second zero. It
matches mean EGT within 60 °F and mean CHT within 20 °F at
second −3. Oil at the crossing must be within 25 °F and outside
air within 10 °C. The median speed tolerance is 120 RPM, applied
over seconds 2–5 for the early check and 5–15 for the longer
check. Each file contributes its first eligible event to each
comparison. The two matches can come from different files.
The reported temperature error is the mean absolute difference
between the four-cylinder mean in the simulator and the median
of recorded four-cylinder means, at each whole second from the
crossing through the endpoint. The scores use no time shift.

Across the three recording sets there are 232 qualifying
five-second events from 226 files. Looking through second 15,
218 events from 214 files remained within the longer comparison.
Five reached at least 2,100 RPM. Six fell to 450 RPM or less,
including three below 50. Another three failed the other
coverage checks. These are categories of logged behavior.
They cannot distinguish a failed restart from an intentional
shutdown or a pilot's power change.

The two hottest starts had mean EGTs of 793 and 800 °F at
second −3. The first fell below 50 RPM after second five.
The second was already at 137 RPM at the reference point
and later reached at least 2,100 RPM. The highest value
with sustained coverage was 649 °F. An early match can
therefore support the initial rise while leaving sustained
heating unknown.

The main temperature match accepts a shaft below 200 RPM at
second −3. At least 100 RPM was already present in 164 of the
232 early events and 154 of the 218 longer events. The reader
also reports a separate subset below 50 RPM with flow between
zero and 0.1 US gal/h at that sample. Only 42 early and 40
longer events pass that screen before matching temperatures
and speed. A zero count after matching is a gap in evidence.
This one sample cannot establish what happened during the
rest of the stopped interval. The independent check of
[flow before the crank](#one-warm-charge-after-parking)
covers a longer history.

## Comparing holds in context

A recorded ten-second interval at nearly constant speed can
be part of a magneto check. The [run-up analysis](../../tools/sr20g6/reference_runup.py)
keeps the original comparison and looks to either side of
each qualifying block. Within 15 seconds on each side, find
the highest three-second median RPM with a span below 45 RPM,
a flow span below 0.45 US gal/h and median flow within
0.45 US gal/h of the block. Stay in the same continuous
stationary segment.

- A dip has both adjacent speeds 45 to just under 205 RPM higher.
  The adjacent speeds must agree within 40 RPM.
- A level comparison has both adjacent speeds less than 35 RPM
  away. A second level comparison tightens the original match to
  within 15 RPM of the simulator.
- Each group uses the median per file before pooling. One file
  can have separate intervals in more than one group. Missing
  adjacent samples do not count as level. The split uses neither
  the absolute pressure nor the temperature change to assign a
  group. Report the RPM increases on each side and the EGT of
  the central block minus each adjacent EGT.

The recordings give no direct indication of the ignition switch.
This is a test of sensitivity to the surrounding RPM and flow.
It cannot prove the pilot's action. The three groups keep the
same temperature, altitude and baseline stability checks.

For two-minute holds the [fuel comparison](../../tools/sr20g6/reference_start_thermal.py)
retains the difference between the first and last samples of
the steady minute. It also fits the slope of each cumulative
quantity against elapsed time over the same samples. It uses
trapezoidal integration for both fuel flow readings and the
original counters for fuel mass and fuel used. The additional
slope estimate reduces sensitivity to catching one counter
just before its next update. The largest disagreement between
the two cumulative counters is also expressed in seconds at
the mean flow. It measures the size of the gap, without assuming
either counter was delayed by that much time.

## Long waits before heating

The first full verification used a running ground load for the
preheat exercise. The aircraft took 74 seconds to settle at
braked idle. It stayed within the 0.5 m motion guard. During
that wait the pilot received telemetry on worker connections.
Windows reported 10053 on the pilot's first throttle write.
The observer stopped before heating, released the controls
and the harness verified a clean exit and restoration. This
attempt has no restart result.

The [test pilot](../../tools/sr20g6/start_card.py) now checks the
plugin version over its own connection every five simulated
seconds during waits with a limit of 15 seconds or more. This
includes initial settling, preheating, cooling, parking and
the two-minute hold. The API can retry a read. It never
automatically repeats a control write. A test with a simulated
74-second wait checks 14 reads, and separate cases cover a
wrong version and an interrupted control write. This affects
the observer only. The aircraft, plugin and starter model
remain identical to the initial verification.
