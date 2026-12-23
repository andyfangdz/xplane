# SR20 G6 Field Edition · 1.38J, K, L, R, S, T, V, Y, Z and U verification

**Separate X-Plane trials.** Look for the trial path in the simulator log.
J uses `SR20 G6 Field Trials/r138j/SR20_G6.acf`. K uses `r138k`
in the same parent folder. L uses `r138l` for the
[alternate static follow-up](#alternate-static-calibration-on-the-separate-l-trial).
R uses `r138r` for the
[stopped manifold pressure check](#stopped-manifold-indication-on-the-separate-r-trial).
S uses `r138s` for [stopped pressure at elevation](#stopped-pressure-on-the-separate-s-trial).
T uses `r138t` for [cabin controls](#cabin-controls-on-t).
V uses `r138v` for the [flight director](#flight-director-on-v)
and [climb comparison](validation-1.38.md#testing-a-residual-installation-loss-in-climb).
Y uses `r138y` for the [rebound comparison](#right-main-return-at-newark-on-k).
Z uses `r138z` for the [rate correction](#further-returns-and-the-z-rate-correction).
U uses `r138u` for the [follow-up runway comparison](#complete-runway-comparison-on-u).
The main aircraft remains
on 1.27. The [build table](validation-1.38.md#reference-build)
identifies each by aircraft and plugin hashes. The simulator reports
the same version for several earlier builds. Use the hashes to
separate their results.

This record follows the [study audit](audit-1.38.md). The
[earlier results](results-1.38.md) include the rejected trials
and corrections that led to J. The [1.37G reference](validation-1.38.md)
provides the original tolerances, test pilots and timing checks.
Through V, the aircraft file, propeller limits and contact model match H.
The only executable change from H to J is the
[governor retry at stationary idle](results-1.38.md#governor-ownership-at-idle-on-j).
K also changes the [fuel map limit](../../tools/sr20g6/airframe.md#fuel-map-limit-in-138k)
in low-power descents. The following results through the first
mixture comparison apply to J.

The hidden simulator ran at normal speed with the physical stick
and audio disabled. A successful replay confirms the recorded
simulator response to the specified inputs. It cannot establish
airworthiness, instructor approval, control force or the behavior
of a particular airplane.

## Electrical faults and pitch trim in cruise

The first stationary start on J regained both overrides at
3.141 s, beyond the former limit. The simulator reported no
suspension. The initial session preceded the
[optional parked observation](../../tools/sr20g6/iteration.md#checking-the-first-flight-on-138).
It contributes log evidence only for startup.

All twelve electrical states matched the expected transitions.
The overvoltage fault disconnected ALT 1. Repair brought it back.
With both alternators off and BAT 1 isolated, applying the diode
fault fed Main 2 and increased the load on BAT 2 by 5.37 A.
Both main buses returned to zero when the fault cleared.

| State | Main 1, V | Main 2, V | Essential, V | BAT 2, A |
| --- | ---: | ---: | ---: | ---: |
| Before faults | 27.68 | 28.65 | 27.91 | +0.21 |
| Isolated | 0 | 0 | 24.79 | −3.57 |
| Diode fault | 0 | 24.09 | 24.11 | −8.94 |
| Isolated again | 0 | 0 | 24.77 | −3.57 |
| Both alternators restored | 27.67 | 28.64 | 27.89 | +1.97 |

Direct pitch trim steps started between 128.55 and 128.56 KIAS.
Both elevators moved together. The measured change in pitch rate
differed by at most 0.034°/s from the
[H trial](results-1.38.md#short-trim-steps-in-flight). Pulse durations
differed slightly. This test bypasses the motor and gives no force
measurement.

| Step | Pulse, s | Elevator change | Pitch rate change, °/s | Pitch change |
| ---: | ---: | ---: | ---: | ---: |
| +0.10 | 0.392 | −1.590° | +4.129 | +1.527° |
| −0.10 | 0.373 | +1.050° | −2.769 | −0.403° |

## Governor under power

The second J session experienced a paired reset at 2.940 s on
the ground. J reacquired and verified both flags immediately.
In the preceding [H comparison](results-1.38.md#lower-approach-checks-on-h)
a reset at 2.913 s led to an interruption. With J, 42 API samples
from 4.061 to 6.277 s showed the governor coupled and both
overrides held. Each plugin log retains the earlier event.

The [powered governor test](results-1.38.md#governor-response-under-power)
ran at two weights and two lever travel times. All four aircraft
clock checks and 24 power transitions passed. The four traces
contain 3,050 samples. A settling time starts at the scheduled
end of lever travel and ends at the first reading within 10 RPM
that remained in band for the rest of the hold.

| Measurement | J |
| --- | ---: |
| Lowest sample on reduction, RPM | 2,443.55 |
| Highest sample, RPM | 2,701.09 |
| Final medians at 2,500 RPM, 16 holds | 2,499.14–2,500.42 |
| Final medians at 2,700 RPM, 8 holds | 2,699.43–2,699.78 |
| Longest additional settling time | 1.53 s |

The [fine-stop experiment](results-1.38.md#lower-pressure-holds)
addresses a different operating condition. On those low-power
descents the blade angle was at its minimum and speed could fall
below the governor demand.

### Handing control back to the native governor

Both [handover tests](../../tools/sr20g6/handover_card.py)
reproduced the native lever schedule within 0.001 RPM of commanded
demand at every checked sample. The table shows shaft speed, which
takes time to respond. Transitions between modes took 0.061–0.086 s.

| Flaps | Entry KIAS | Field RPM | Native RPM | Field RPM on return |
| --- | ---: | ---: | ---: | ---: |
| Clean | 114.91 | 2,499.42 | 2,635.22 | 2,497.75 |
| Half | 89.94 | 2,498.28 | 2,626.53 | 2,497.67 |

The native model demands a higher speed at these lever positions.
Keep this intentional mode change separate from an override reset.

## Electric trim and grips

Both directions met the 17–23 s range in the
[rigging check](results-1.38.md#electric-trim-and-control-travel).
Each interval brackets the stop between consecutive samples.
Motion and current were zero when the corresponding breaker was
open. Both returned on reset.

| Power | Up, s | Down, s | Peak pitch motor, A | Peak roll motor, A |
| --- | ---: | ---: | ---: | ---: |
| Batteries | 19.873–20.011 | 19.898–20.031 | 0.880 | 0.704 |
| Engine running | 19.862–19.994 | 19.866–20.011 | 0.996 | 0.797 |

Holding interrupt prevented pitch trim movement. During each
interruption of moving trim, the motor current and trim motion both
ceased by the next sample. The upper time bounds were 68.8 and
83.2 ms on batteries and 76.2 and 80.0 ms with the engine running.
The remaining change in trim was less than 0.0012 of the unit
command range. The [residual current on G](results-1.38.md#trim-interrupt)
did not recur.

All 45 grip poses matched the surface-based prediction within
0.001 of full travel. All 21 camera captures matched their recorded
digests. In the two combined-input views the green trim and
disconnect targets aligned with the grip controls. An unrelated
notification in the upper right did not cover the grips. Physical
resistance and reach in a headset remain unmeasured.

## Ground protection, breakers and lighting

The [alternator tests](results-1.38.md#alternator-warning-with-and-without-the-engine)
passed all 11 stopped states. With the engine running at 739–743 RPM,
ALT 1 stayed offline and contributed zero current. External power
held Main 1 at 27.85 V for 22.02 s with no caution. Without external
power the bus fell to 25.43–25.44 V. The alert appeared between
19.616 and 20.030 s, allowing for the sample intervals.

A [separate parked trial](results-1.38.md#propeller-recoil)
recorded 503 samples in 21.02 simulated seconds. Four samples
showed reverse rotation of at least 30 RPM. Shaft speed reached
−53.55 RPM. The pulled pitch trim breaker retained its native failure
flag and the model recorded zero interruptions.

The [breaker card](../../tools/sr20g6/breaker_card.py) passed 105
observations across 47 breakers. Its reduced-capacity test reported
an empty standby battery 61.48 wall seconds after the KEEP ON sample.
The four wide cockpit captures matched their recorded hashes. They
do not show the standby glass.

The first J [night test](results-1.38.md#breakers-and-wing-lighting)
measured the following differences from the image control areas.
Values are medians of three images on the same 8-bit scale as H.

| Target | Off | On | After timeout |
| --- | ---: | ---: | ---: |
| Wing light strip | 2.27 | 87.48 | 2.37 |
| Pavement | 0.00 | 11.21 | 0.00 |

The strip and pavement went dark between 58.18 and 61.15 s.
One late frame caught a flash in both pavement patches. The
three-image median kept that flash separate from persistent light.

### Coarse propeller fault in cruise

The 15-sample cruise entry averaged 6,001 ft, 22.32 inHg,
2,499.96 RPM, 11.02 US gal/h and 143.73 KTAS. The short fault
test sampled the active fault twice and the recovery 23 times.
Blade pitch increased by up to 0.425° and RPM fell by up to 21.5.
The test confirmed the fault cleared and returned the aircraft to
pause at about 2,487 RPM. The trace ends before complete settling.
It establishes response direction and cleanup only.

## Mixture response in a full-flap descent on J

Both full-rich repeats of the H test agreed with H to within
0.25 RPM, 0.001 US gal/h and 0.01 KIAS across the eight pressure
holds. The four lever positions at each weight provided 32 steady
holds using the [lower entry](recorded-1.38.md#varying-mixture-at-the-same-effective-stop).
The medians spanned 77.48–78.39 KIAS, 455–938 ft pressure altitude
and 19.91–20.99 °C. All were against the 6.5° fine stop.

The table gives delivered fuel in US gal/h. Extra digits show the
direction of small changes within X-Plane.

| inHg | lb | Full rich | 90% | 80% | 70% |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | 2,600 | 7.828 | 7.263 | 6.698 | 6.246 |
| 15 | 3,150 | 7.834 | 7.279 | 6.719 | 6.265 |
| 13.5 | 2,600 | 6.168 | 5.689 | 5.245 | 4.819 |
| 13.5 | 3,150 | 6.170 | 5.690 | 5.247 | 4.819 |
| 12 | 2,600 | 5.187 | 4.703 | 4.198 | 3.714 |
| 12 | 3,150 | 5.195 | 4.684 | 4.188 | 3.712 |
| 10.5 | 2,600 | 3.250 | 3.445 | 3.461 | 2.670 |
| 10.5 | 3,150 | 3.258 | 3.451 | 3.464 | 2.680 |

At 10.5 inHg the first reduction **increased** consumption by
0.193–0.195 gal/h. The second increased it by 0.013–0.017.
Across all pressures the same reduction from full rich to 90%
raised RPM by 7–18, and the move from full rich to 80% raised it
by 16–55. Those changes cannot explain a high approach RPM by
assuming the recorded aircraft was flown leaner than the simulator.

The new [engine test](../../plugins/sr20g6-field/src/engine/tests.rs)
supplied native flow proportional to the last written fuel map
at each of the first three settings. On J it reproduced the
increase at 3.258, 3.452 and 3.468 gal/h. Three additional
[compiled plugin checks](../../tools/sr20g6/tests/headless_engine.py)
also stopped at the original 2× limit. The derated engine
correctly kept its original behavior.

A separate full-rich confirmation at 3,150 lb gave 2,112 RPM,
3.258 gal/h delivered and 4.076 estimated at 10.5 inHg.
The same comparison at 2,600 lb and 90% mixture gave 2,127 RPM,
3.445 delivered and 3.754 estimated. A separate read-only sampler
recorded 12 readings per final eight-second window. All 24 had
zero modeled power loss and a fuel map scale of exactly 2.0.
At 12 inHg the full-rich run gave 5.195 delivered, 5.203
estimated and a median scale of 1.941. The limit restricted fuel
delivery at low shaft power.
The target below governing speed is an estimate. It has no
handbook tolerance at this power.

### Seven-pressure sweep on J

I repeated the comparison with the
[shorter entry](recorded-1.38.md#checking-fuel-flow-at-smaller-throttle-openings)
to leave more height for seven holds from 12 to 9 inHg.
The same pilot flew all eight combinations of weight and mixture.
All 56 holds met the timing, flight and restoration checks.
The higher entry changes pressure altitude. Use the same profile
when comparing two builds.

| Change in lever | Reversals out of 14 | Pressures with a reversal at both weights | Largest increase, US gal/h |
| --- | ---: | --- | ---: |
| Full to 90% | 8 | 11, 10.5, 10 and 9.5 inHg | 0.311 |
| 90% to 80% | 6 | 10.5, 10 and 9.5 inHg | 0.225 |
| 80% to 70% | 0 | None | 0 |

In the 20 holds with feedback weight above 0.999 the largest
difference between delivered flow and the model estimate was
0.907 gal/h at 10 inHg. The simulator's fuel-flow gauge dataref tracked the delivered
flow to within 0.004 gal/h across all steady medians. Changing
the gauge would have obscured a real difference in simulated
consumption.

#### Tank timing

The [two tank calculations](recorded-1.38.md#comparing-tank-changes-and-continuous-flow)
gave different results. At 3,150 lb and 90% mixture, 1,018 readings
contained just 80 changes in total fuel. A whole-interval calculation
showed 2.06% less fuel leaving the tanks than the integrated flow.
With endpoints on observed changes, that difference fell to 1.15%.

| Comparison over the eight descents | Smallest | Largest |
| --- | ---: | ---: |
| Tank loss vs integrated flow over the whole sequence | −2.06% | +0.21% |
| Tank loss vs integrated flow between tank updates | −1.38% | −1.02% |
| Same comparison allowing both endpoint brackets | −1.49% | −0.91% |
| Gauge integral vs engine integral between updates | +0.47% | +0.97% |
| Tank loss vs one second of flow per debit | −0.002% | +0.053% |

The mean interval between changes ranged from 1.006 to 1.009 s.
The individual changes closely follow the flow around the update.
This observation explains part of the difference between the
integrals. It does not establish the simulator's internal update
algorithm. Keep the tank comparison independent of the fuel map.

## Repeating the mixture comparison on K

The [new limit](../../tools/sr20g6/airframe.md#fuel-map-limit-in-138k)
removed all four reversals in the original four-pressure comparison.
All 24 adjacent lever changes reduced delivered fuel on K.
The smallest reduction was 0.293 gal/h. Here are the results at
10.5 inHg, the one pressure affected in this series.

| lb | Build | Full rich | 90% | 80% | 70% |
| ---: | --- | ---: | ---: | ---: | ---: |
| 2,600 | J | 3.250 | 3.445 | 3.461 | 2.670 |
| 2,600 | K | 4.051 | 3.754 | 3.461 | 2.670 |
| 3,150 | J | 3.258 | 3.451 | 3.464 | 2.680 |
| 3,150 | K | 4.075 | 3.768 | 3.465 | 2.680 |

Full-rich fuel delivery increased by 0.801–0.817 gal/h at that
pressure. At 12, 13.5 and 15 inHg all 24 flow differences were
below 0.001 gal/h. Across all 32 holds the differences
in magnitude stayed below 0.13 RPM, 5.31 W at the shaft, 0.014 KIAS
and 1.73 ft/min. The median correction scale reached 2.500
at 3,150 lb. All 16 holds with feedback weight above 0.999
were within 0.008 gal/h of the model. Partial authority remains
at leaner settings and through the governor transition.

The largest absolute difference between the steady gauge dataref
and delivered flow was 0.005 gal/h or less. Between tank updates,
mass decreased by 0.83–1.50% less than the integrated flow.
The one-second debit comparison was within 0.068%.
These checks separate fuel delivery from changes in shaft power
and agree with the limited scope of the correction.

### Seven-pressure sweep on K

No reversal remained in the 42 comparisons that gave 14 reversals
on J. The smallest reductions were 0.219, 0.195 and 0.373 gal/h
for the three successive mixture changes. At the 20 steady points
with feedback weight above 0.999, the largest absolute difference
from the air-charge model fell from 0.9071 to 0.0014 gal/h.
This measures the response to a model target. It does not give
the accuracy of the target for an individual engine.

| Weight and mixture | 12 inHg | 11.5 | 11 | 10.5 | 10 | 9.5 | 9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,600 lb, full | 5.069 | 4.962 | 4.565 | 4.183 | 3.816 | 3.181 | 2.671 |
| 2,600 lb, 90% | 4.583 | 4.580 | 4.243 | 3.884 | 3.539 | 2.942 | 2.452 |
| 2,600 lb, 80% | 4.148 | 4.033 | 3.929 | 3.592 | 3.268 | 2.720 | 2.257 |
| 2,600 lb, 70% | 3.775 | 3.474 | 3.146 | 2.770 | 2.457 | 2.087 | 1.801 |
| 3,150 lb, full | 5.074 | 4.960 | 4.563 | 4.180 | 3.813 | 3.178 | 2.670 |
| 3,150 lb, 90% | 4.588 | 4.557 | 4.240 | 3.880 | 3.535 | 2.939 | 2.451 |
| 3,150 lb, 80% | 4.155 | 4.020 | 3.926 | 3.587 | 3.264 | 2.716 | 2.255 |
| 3,150 lb, 70% | 3.775 | 3.467 | 3.144 | 2.767 | 2.455 | 2.086 | 1.800 |

All 48 successive reductions in pressure reduced flow at fixed
mixture. The smallest step, 0.0033 gal/h at 2,600 lb and 90%,
is smaller than the instrument resolution and is weak evidence
of slope. The map scale reached a steady median of 2.624.
At the smallest pressures native delivery still contributes.

The largest difference in RPM between the two builds stayed
below 0.24 RPM. The gauge dataref agreed with the steady
flow medians to within 0.004 gal/h. The tank comparison over
the whole sequence ranged from −1.73% to +0.71%. Aligning it to
the updates gave −1.19% to −0.81%. One second of flow per debit
agreed within 0.024%.

## Returning to climb power after a 5° descent

The [low-power exit](recorded-1.38.md#leaving-the-low-power-range)
uses 81 KIAS, full flaps, zero trim and full rich. Each build flew
six complete sequences at normal speed. At the start of the power
change, pressure altitude was 762–770 ft. These are scripted stress
tests. The 3° and 4° comparisons use different entry conditions.

| lb and CG | Entry MP, inHg | J scale | K scale | J gal/h | K gal/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,600 forward | 10.59 | 2.000 | 2.461 | 3.42 | 4.21 |
| 3,150 middle | 10.44 | 2.000 | 2.503 | 3.28 | 4.10 |

Each entry value represents the last six seconds of the descent.
Across the matched flights, changing the fuel limit changed peak RPM
by at most 0.73, minimum speed by 0.035 KIAS and height loss by 0.17 ft.
The largest difference in peak fuel flow was below 0.012 gal/h.
The half-flap command, clean command and retraction completion
times each changed by less than 0.07 s. These small differences
are comparable to the sampling interval.

| Lever travel on K | Peak RPM | Time above 2,730 RPM | Height lost, ft | Minimum KIAS | Peak engine flow, gal/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 s | 2,764 | 0.54–0.63 s | 24.4–25.2 | 77.4–78.4 | 21.81–21.84 |
| 3 s | 2,703–2,704 | 0 | 27.0 | 78.4–79.1 | 20.18–20.19 |
| 5 s | 2,702 | 0 | 28.7–28.9 | 79.1–79.7 | 20.17 |

The abrupt advance on J also reached 2,764–2,765 RPM. Both builds
exceeded the staged comparison screen for a one-second advance.
K settled at about 2.06 s from the start of this advance. Report the
peak and duration even though the engine settled. This test cannot
define a real governor's subsecond tolerance or the movement of a
pilot's lever. In the one-second tests, the gauge dataref peaked
near 20.14 gal/h, below the peak engine flow.

Over the six K flights, mass removed between recorded tank updates
exceeded the corresponding integral by 0.15–0.61%. The gauge integral
was 0.89–0.94% below the engine integral. One second of flow per
debit agreed with the mass change within 0.052%.

One sample on K reported **2.004801 at 12.011965 inHg** during the
2,600 lb, three-second advance. The scale must return to at most
2 at 12 inHg. Retain this exception in the pilot data. The pilot
reads pressure and scale independently. The recorded frame period
there was 4.41 ms.

## Electrical transfer and governor checks on K

All twelve [electrical states](#electrical-faults-and-pitch-trim-in-cruise)
passed on K. Isolating BAT 2 on the essential bus kept the PFD
powered with both main buses at zero. The simulated diode fault
energized Main 2 at 24.09 V, powered the MFD and raised the discharge
from 3.57 to 8.94 A. Removing the fault restored isolation. The
test restored the original switches.

The two clean trim steps began at 128.54–128.55 KIAS. A +0.10 step
held for 0.361 s moved both elevators −1.59° and increased pitch
rate by 4.22°/s. A −0.10 step held for 0.357 s moved both elevators
+1.05° and reduced pitch rate by 2.82°/s. These direct steps bypass
the electric motor.

All 24 changes from governed flight passed at two weights and two
rates of lever travel. The four traces contained 3,019 samples.
All four clock and distance checks passed. Compared with J, the
largest absolute differences in steady RPM, flow and blade angle
were 0.029 RPM, 0.001 gal/h and 0.0013°. The largest difference in
time to settle was 0.071 s.

| Governed test | K |
| --- | ---: |
| Minimum on reduction | 2,443.98 RPM |
| Highest sample | 2,701.10 RPM |
| Medians at 2,500 RPM, 16 holds | 2,499.13–2,500.44 RPM |
| Medians at 2,700 RPM, 8 holds | 2,699.43–2,699.76 RPM |
| Longest additional settling time | 1.56 s |

Starting on the fine stop during a steep descent changes the initial
condition. Keep the one-second advances in the preceding test
separate from these 24 transitions.

## Governor handover and electric trim on K

At 114.90 KIAS clean and 89.94 KIAS with half flaps, K reproduced
the native governor schedule within 0.001 RPM of demand. Measured
shaft speed changed from 2,499 to 2,635 RPM clean and from 2,498
to 2,627 RPM at half flaps. Both returned to about 2,498 RPM
when Field regained control. The command transitions took
0.061–0.084 s.

The [electric trim](../../tools/sr20g6/airframe.md#electric-pitch-trim-in-138)
test bracketed full travel between samples. Interrupting a running
motor stopped motion and current together by the next sample.

| Power | Full up, s | Full down, s | Interrupt up, ms at most | Interrupt down, ms at most |
| --- | ---: | ---: | ---: | ---: |
| Battery | 19.884–20.026 | 19.849–19.991 | 79.0 | 69.7 |
| Engine running | 19.876–20.022 | 19.820–19.978 | 75.6 | 70.4 |

The held interrupt prevented pitch trim motion. No movement or
load persisted with the corresponding breaker open. Both motors
worked after reset. Peak currents were 0.880 A in pitch and 0.704 A
in roll on battery power, and 0.996 A and 0.797 A with the engine
running. Applying the virtual grip offsets left the surfaces within
0.000002° in pitch and 0.479° in roll of the original neutral angles.
The small roll offset also occurred on J and G.

All 45 simulated yoke poses matched the surface schedule and
both animations. All 21 captures matched their hashes. In the
combined-input views, each visible trim switch and disconnect
button remained inside its highlighted click target. An unrelated
notification covered part of the upper right of each image and
left both grips visible. Actual reach and force remain unmeasured.

## Parked protection, breakers and wing lighting on K

The eleven stopped-engine protection states passed. At 739–743 RPM,
ALT 1 remained offline with zero output. With external power,
Main 1 held at 27.85 V and the caution stayed off for 22.07 s.
Without it, Main 1 read 25.43–25.44 V and the caution appeared
between 19.65 and 20.07 s.

In a separate shutdown check the propeller reversed briefly, reaching
−52.87 RPM. All 491 samples, including four during recoil of at least
30 RPM, retained the pulled trim breaker's simulator failure. The
model reported no interruption.

The 47 breakers passed all 105 observations. With the internal standby
battery capacity reduced to one minute, the last live sample showed
1.59% charge. The first dark sample came 61.49 wall seconds after
KEEP ON. The test restored the 60-minute parameter. The camera in
this series had a wide field of view.

During the first night repeat both the external strip and the
pavement lighting switched off between 58.13 and 61.11 s. Against
control areas, median contrast on a 0–255 scale went from 2.30 to
87.12 and back to 2.36 for the strip, and from 0 to 11.14 and back
to 0 for the pavement. All three late images showed the pavement at
background level. The flash in one J image did not recur in these
three captures.

## Checking return from a coarse governor fault

In the original short K run, cruise averaged 6,001 ft, 2,499.98 RPM,
22.32 inHg, 143.73 KTAS and 11.02 US gal/h. The fault was present
in two samples. Blade pitch increased by up to 0.423° and shaft speed
fell by 21.49 RPM. The fault cleared, the test collected 22 recovery
samples and the final paused reading was 2,486.35 RPM. As on J,
the pilot ended the test before a sustained return to target.

To check the later response use the same paused cruise entry in
a disposable session. Run [engine_fault_card.py](../../tools/sr20g6/engine_fault_card.py)
as the final exercise, with `--observe-return`, the ordinary trial
path, version, API port and a fresh output directory. Keep the
original short run separate. The extended test retains the same
pulse, watchdog, clearance checks and four-second recovery deadline.
After that initial response it continues observing through six seconds
from the last sample before injection.

The extended comparison measures the first sample after which shaft
and indicated speed both remain within 10 RPM of 2,500, blade pitch
stays within 0.1° of the earlier baseline and the blade follows the
command within 0.1°. Require at least two seconds in band at the
end. A missing settled time means the test did not establish that
return. A recurrence, timing gap, guard violation or unverified
cleanup invalidates the observation. These bands are engineering
checks on a brief simulated pulse.

Three further K sessions used the extended observation. Each had
two samples during the brief fault. Clear and settled times below
start at the last normal sample before the injection. The final
RPM is the last recovery sample before pausing.

| Repeat | Recovery samples | Largest RPM drop | Peak blade change | First clear, s | Settled, s | Time in band, s | Final RPM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 188 | 21.84 | 0.432° | 0.087 | 0.966 | 5.063 | 2,500.01 |
| 2 | 186 | 21.31 | 0.417° | 0.089 | 0.953 | 5.056 | 2,500.02 |
| 3 | 185 | 21.95 | 0.432° | 0.091 | 0.985 | 5.023 | 2,500.04 |

All three met the sustained-return check. The fault did not recur.
The blade finished within 0.003° of baseline each time. The early
2,486 RPM reading in the short test was consistent with a recovery
still in progress. This test covers only the brief coarse command
near 2,500 RPM in cruise.

## Resolving the apparent late fuel correction on K

The [six instrumented repeats](recorded-1.38.md#checking-the-fuel-scale-on-the-same-frame)
recorded 134,335 complete before and after callback pairs. All
54,663 updates at or above 12 inHg had scale **at most 2**. Of
79,672 updates below that pressure, 75,447 used extra authority.
There were no missing pairs, invalid values or buffer overruns.
The longest interval was 41.31 ms. In the 7,074 saved crossing
frames the native coefficient divided by scale stayed within
0.095 parts per million of its per-flight median.

| lb | Ramp, s | Previous inHg | Previous scale | Crossing inHg | Crossing scale | Simulated time between readings, ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,600 | 1 | 11.81275 | 2.093266 | 12.08750 | 2.000000 | 5.16 |
| 3,150 | 1 | 11.96146 | 2.019188 | 12.02031 | 2.000000 | 5.11 |
| 2,600 | 3 | 11.99135 | 2.004219 | 12.00709 | 1.999861 | 4.64 |
| 3,150 | 3 | 11.93594 | 2.031603 | 12.03050 | 2.000000 | 4.58 |
| 2,600 | 5 | 11.97606 | 2.010741 | 12.03585 | 1.999720 | 5.17 |
| 3,150 | 5 | 11.97719 | 2.010333 | 12.04893 | 1.999817 | 4.52 |

The 3,150 lb one-second repeat caught the discrepancy through
both interfaces. The Web API pilot recorded 12.020312 inHg and
2.019188 in one sample. The scale matched only frame 18,848,
where pressure was 11.961461 inHg. The pressure matched only
frame 18,849, where scale was 2.000000. The two requests had
read adjacent frames. This directly explains that repeat and
provides a plausible explanation for the original uninstrumented
2,600 lb exception. Leave both pilot reports intact.

The one-second advances peaked at 2,763.62 and 2,763.92 RPM.
The observer bracketed the continuous time above 2,730 RPM
between 0.601 and 0.613 s at 2,600 lb and between 0.601 and
0.611 s at 3,150 lb. The bounds use the first and last samples
above the screen and the two samples just outside it. There was
one excursion per abrupt flight and none with slower advances
in the saved windows.

### Sampling brief RPM peaks

The [sampling check](recorded-1.38.md#how-often-a-one-second-sample-misses-a-brief-peak)
also ran on both one-second advances in the 5° instrumented series.
For an independent comparison, take the first available observer
frame at or after each one-second tick, with 25 possible clock
offsets at 40 ms intervals. Use the first eight seconds after the
lever command, which the saved frame window covers. The test pilot
found no further readings above 2,730 in the remaining 22 s.

| Weight, lb | Frame peak RPM | Lowest peak seen at 1 Hz | Highest peak seen at 1 Hz | Offsets above 2,730 |
| ---: | ---: | ---: | ---: | ---: |
| 2,600 | 2,763.62 | 2,705.07 | 2,763.62 | 15/25 |
| 3,150 | 2,763.92 | 2,704.65 | 2,763.85 | 15/25 |

Both the observer data and the slower pilot samples gave 15
detections per flight. The individual offsets disagreed four
times at 2,600 lb and twice at 3,150 lb. The largest delay from
a requested tick to an observer sample was 29 ms or less, compared
with up to 97 ms for the pilot. A one-second recording can miss
the entire excursion. The 25 offsets give timing sensitivity on
one trace, without implying 25 independent flights.

### Observer coverage

The first observer assumed a single cycle number per before and
after pair. The offline host behaved that way. Two initial
simulator runs flagged every interval. An independent
[startup recording](../../tools/sr20g6/tests/startup_probe.cpp)
contained 1,199 consecutive pairs with an increment between
phases. Exclude those first two fuel runs from the counts above.

The [revised observer](../../tools/sr20g6/tests/meter_probe.cpp)
records both phases, checks continuity and flags changes in the
numbering pattern. On the bench it detected exactly two deliberately
late updates and none in the clean control. The test copy used
the K manifest, all 203 package files and one additional read-only
plugin. Its SHA-256 was
`eaa01a19e73b03f6a74671b71989c1686581e2782d90b032a61f895f2bbe5cbd`.
The observer writes to the simulator log only after sampling
ends. Neither it nor its output belongs in a pilot installation.

## Standby display on K

The [depletion test](../../tools/sr20g6/breaker_card.py) with
`--standby-close` repeated the reduced-capacity exercise at a fixed
camera position. All seven images passed the hash and
[glass checks](../../tools/sr20g6/standby_card.py). Manual review
confirmed the following sequence.

| State | Visible result |
| --- | --- |
| Normal | Attitude, airspeed scale, altitude and 29.92 setting visible |
| Both panel feeds removed | Shutdown prompt with 53 seconds left on the left pane. The right pane continued displaying data |
| KEEP ON | Attitude returned with a green battery icon |
| Internal battery depleted | Both panes dark, with no attitude or tape graphics remaining |
| Feeds restored | Both panes and the original pressure setting returned after alignment |
| Standby failure | Red X across each pane |
| Failure cleared | Attitude and the right-hand instruments visible again |

The exercise measured 3.26% charge at 56.47 wall seconds after
KEEP ON and zero at 61.52 s. Both panes were visibly dark at zero.
The simulator showed the standby instrument still functioning
with the main air data and attitude failures set. Its own fault
produced the two red crosses. This verifies the display state
changes with a short test battery. The BAT 2 reserve test uses
a separate power source and load.

The separate airborne repeat captured 196 samples and three views
around 6,000 ft and 129.5 KIAS. Both panes stayed active with
either feed alone and with the internal battery selected. The
battery view showed the green symbol, attitude, heading, altitude
and airspeed. The symbol disappeared after the feeds returned.

## Guidance and GPS outage on K

The [autopilot exercise](../../tools/sr20g6/afcs_card.py)
recorded 207 samples. Both the disconnect command and the yoke
switch disengaged the servos and lit the disconnect indicator.
NAV capture was visible without a distinct NAV armed sample.

With one receiver failed, estimated fuel range was still available.
With both failed the simulator maintained NAV coupling for all
66 samples spanning 17.89 s. Yellow DR appeared on both the PFD
and MFD. The native route identifier, DME availability and flag
continued to report data. The Field Guidance window reported
both failures and correctly left the native DR state unknown.
The engine page blanked range and economy but kept 2 h 30 min of
calculated endurance. On repair, ENR returned, both DR indications
cleared and range and economy recovered. These results cover a
short en route failure only.

## Static sources and ownership on K

In the [level-flight exercise](../../tools/sr20g6/static_card.py)
at 6,000 ft, all three airspeed indications followed the selected
curve. Each row shows the last of seven readings. The largest difference
from a separate linear interpolation of the handbook tables was
0.041 kt over the 28 clear-port readings.

| Source | Field KCAS | Pilot KIAS | Right KIAS | Standby KIAS | IAS override |
| --- | ---: | ---: | ---: | ---: | --- |
| Primary | 131.48 | 129.49 | 129.49 | 129.49 | Held |
| Alternate | 131.49 | 140.49 | 140.49 | 140.49 | Held |
| Primary again | 131.52 | 129.52 | 129.52 | 129.52 | Held |
| Blockage | — | 131.58 | 131.52 | 131.52 | Released |
| Repaired | 131.64 | 129.64 | 129.65 | 129.65 | Held |

During the failure the Field KCAS output cleared. X-Plane took
over all three indications. A separate disable and re-enable test
released and recovered all three overrides for throttle, propeller
pitch and airspeed. Pause retained the established overrides.

On the engine page the ASSIST exercise captured the four cyan
peak markers. Before a peak order was available the display
showed `Δ PEAK ---`. Hash checks covered all 17 images in the
session, including the standby and navigation exercises above.

## Simulated parachute observation on K

At about 2,598 lb the exercise began at 123.92 KIAS with 0.59°
of bank. Release occurred at 121.48 KIAS and 2.70° of bank.
During the following 30.04 s the simulator lost 722 ft. The
steepest descent reached 2,266 ft/min, peak bank was 14.56°
and pitch ranged from −21.01° to +6.06°. The model restored
the opening area and attachment position after deployment.

The last five seconds averaged 1,456 ft/min down over 41 samples.
The final axial airspeed indication was zero while true speed
was 7.39 m/s. The test ended in the air. It measures a single
simulated deployment and gives no evidence of impact loads or
real-world deployment performance.

## Cockpit and weight and balance on K

The [cold electrical sequence](../../tools/sr20g6/electrical_card.py)
passed 20 states without an interruption. The eight pointer
checks passed, including the breaker pull and reset. The 56 images
in this session matched their logged hashes.

One of three initial night images showed extra light across
the aircraft and pavement. Both its pavement and control patches
were brighter. The existing [paired contrast test](../../tools/sr20g6/wing_lights.py)
uses the median of three frames per state. The pavement exceeded
the background by 0.00, 11.12 and 0.00 RGB levels before, during
and after wing lighting. Corresponding strip contrasts were
2.29, 87.37 and 2.37. The light remained on at 58.10 s and was
off at 61.08 s.

At about 6,000 ft the ENGINE popup displayed 66%, 2,500 RPM,
22.3 inHg and 11.0 US gal/h. Independently calculated flow was
11.016 US gal/h. The initial fuel register remained 76.203545 kg
through all 15 engine page, menu and comparison captures. The
ten display and view values read back after cleanup matched
their starting values.

### Checking the graph against the entered weights

The [new offline check](../../tools/sr20g6/weight-balance.md#checking-the-rendered-diagram)
independently reconstructed the standard, zoom, pilot edit,
overload and two destination plots. It found the expected color
within 0.74 px of all 390 probes on K and all 390 on the earlier H
captures. This measures the distance to visible ink at specific
points. It cannot resolve the separation of two nearly coincident
symbols to a fraction of a pixel.

| Proposed loading | Independently calculated | Rendered result |
| --- | --- | --- |
| 202 lb pilot | 2,551.22 lb at 142.680 in | Green at 2,551 lb and 142.7 in |
| 185 lb pilot and 350 lb baggage | 2,883.81 lb at 150.601 in | Amber at 2,884 lb and 150.6 in, beyond the white aft edge |
| Direct-To with a 20 US gal reserve | 2,471.40 lb at landing, 87.40 lb of fuel, 32.60 lb short | Green landing point, amber 87 lb and −33 lb |

The graph uses the fuel totalizer. In this airborne setup less
than 9 lb had been consumed, so the current weight exceeded the
projected takeoff weight after the fixed 9 lb taxi allowance.
Undo and keypad cancellation preserved initial fuel. In each
of the three W&B exercises the change in physical tank contents
agreed with totalized consumption within 0.001 kg. The abnormal
baggage entry was discarded.

## Climbing and descending with a blocked static source on K

The [moving test](../../tools/sr20g6/static_motion.py) uses pressure,
speed of sound and true airspeed to steer at 112 KCAS, with local
vertical velocity for pitch control. None of the affected indications
drives the pilot. All four flights began in calm conditions at
2,600 lb with the forward CG and flaps up. The commanded climb and
descent rates were 360 ft/min in magnitude.

Each blocked run has a control flight with the same selector timing
and clear ports. After settling, the pilot held the primary source
for 6 s, introduced the blockage or waited for 17 s, selected
alternate for 10 s, cleared the fault or waited for 8 s, then
restored primary for 9 s. The simulator supplied 2,521 samples
after settling. The [distance integral](validation-1.38.md#test-clock)
on both simulator clocks agreed with the flight path within 0.005%.
The simulation advanced 1.178–1.184 seconds per wall second.

| Recorded quantity | Climb | Descent |
| --- | ---: | ---: |
| Actual height change during the blocked comparison, ft | +92.01 | −88.26 |
| Pilot altimeter change, ft | +0.13 | −0.13 |
| Right and standby altimeter change, ft | +92.00 | −88.23 |
| Pilot VSI by the end, ft/min | 0 | 0 |
| Right VSI by the end, ft/min | +372 | −355 |
| Pilot KIAS by the end | 110.33 | 113.51 |
| Pilot KIAS with alternate selected and primary still blocked | 111.97 | 111.86 |
| Pilot KIAS with alternate selected on the clear control flight | 120.04 | 119.93 |
| Pilot KIAS after repair with alternate still selected | 119.99 | 119.99 |
| Pilot KIAS after restoring primary | 110.97 | 111.02 |

The change compares the first full second after a one-second
settling allowance with the last second. Indications are medians
of each window. The matched flights agreed within 0.61 ft and
0.004 KCAS at the ends of the phases. All four flights restored
the switch, failure, controls and pause. The blockage remained
active until the test requested repair.

### What the comparison isolates

The pilot altimeter stopped tracking the climb and descent. The
pilot VSI returned to the right VSI value when the alternate
source was selected. With alternate selected, the pilot altimeter
read about 51 ft above the right one on both the clear and blocked
flights. The plugin has no altimeter or VSI override. This
comparison cannot validate the handbook altitude correction.

The [static-source description](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=261)
identifies cabin pressure as the alternate source. The
[alternate calibration](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=158)
gives 120 KIAS at 112 KCAS with flaps up for its stated ventilation
and power conditions. Both clear controls reproduced that schedule.
In K the override remained released until repair, even with the
alternate source fully selected. This left all three gauges about
8 kt below the alternate schedule until repair. It also produced
a step in airspeed without a matching change in speed or source.

With the primary selected and blocked, X-Plane still controls the
instruments. A separate ideal sealed-line calculation used the
last static pressure before injection and the first with blockage
as a bracket. Adding the ambient pressure change to the measured
impact pressure gave 102.15–102.21 kt and 120.77–120.81 kt for the
last climb and descent samples. Native pilot readings were 110.30
and 113.54 kt. Those readings changed in the expected direction
but much less than in this simple calculation. The comparison
omits leaks, pneumatic dynamics, instrument lag and installation
error. It is a diagnostic, with no real aircraft reference for the
transient.

## Display cost, checklist and intake on K

The [timing exercise](../../tools/sr20g6/frame_cost_card.py)
repeated the [H setup](results-1.38.md#paired-frame-times-on-h).
The expected display was drawing before each run. All 32 blocks
passed the page and counter checks. The whole plugin switched
between enabled and disabled, eight pairs for each page.

| Display | Samples | Enabled, ms | Disabled, ms | Median paired increase, ms | Range across pairs, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| ENGINE | 603 | 8.691 | 7.407 | 1.283 | 1.198–1.704 |
| Compact strip | 593 | 8.551 | 7.594 | 0.969 | 0.896–0.974 |

The simulator GPU estimates were 2.632 and 2.612 ms on ENGINE
and 2.638 and 2.641 ms on the strip. These numbers apply to the
hidden test view on this machine. A paired difference includes
the aircraft logic and all its drawing. The smaller median than H
does not isolate a change in the cost of the plugin.

The [checklist](../../tools/sr20g6/checklist_card.py) passed.
The early idle window averaged 751.24 RPM. Readings remained
within the 700–750 band from 9.96 s after closing the lever.
The final 18 readings averaged 744.52 RPM, range 743.76–745.04,
with oil at 103.28 °F. The half-window means differed by 0.64 RPM.
Magneto drops were 67.13 and 78.95 RPM. Loaded readings on Main 1,
Main 2 and Essential were 27.62, 28.61 and 27.86 V. The shutdown
capture with batteries on showed zero RPM, zero oil pressure, red
OIL PRESS and amber PARK BRAKE.

The [cold start](../../tools/sr20g6/start_card.py) at 59.00 °F
oil temperature reached an indicated 25 psi 0.41 simulated seconds
after firing. Warm idle averaged 730.34 RPM over 19 samples with
oil at 88.92 °F. The range was 729.95–730.93 RPM. Magneto drops
were 67.41 and 79.90 RPM.

During the intake exercise the lever stayed at 54.35% and the
alternate **static** source remained closed. The alternate **induction**
control increased manifold pressure when the normal inlet was
restricted. A separate comparison with the restriction removed
showed the pressure cost of alternate induction.

| Condition | inHg | RPM |
| --- | ---: | ---: |
| Normal | 19.46 | 2,194 |
| Restricted | 16.13 | 1,924 |
| Restricted with alternate air | 17.76 | 2,105 |
| Unrestricted with alternate air | 17.29 | 2,057 |
| Unrestricted with normal inlet | 19.09 | 2,154 |

## Lever timing at takeoff power on K

The [H pairs](results-1.38.md#rolling-power-with-a-pause)
were repeated with the ordinary K trial. The pilot used
2,600 lb, half flaps and full mixture at 22 °C. The first input
moved continuously. The other added two seconds at 87.5% travel
while matching the rate of motion on either side. The eight
flights yielded 3,155 samples. Each trace supported all 25
[one-second alignments](recorded-1.38.md#rolling-power-and-sampling-rate).

| Moving time, s | Start, kt | Continuous dip at 5 Hz, RPM | Paused dip at 5 Hz, RPM | Continuous dip at 1 Hz, RPM | Paused dip at 1 Hz, RPM | From 24 inHg to 2,640 RPM at 1 Hz, s |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 6 | 0 | 37.85 | 137.27 | 7.20 | 118.23 | 3 → 5 |
| 6 | 9 | 41.07 | 139.07 | 13.61 | 120.34 | 3 → 5 |
| 10 | 0 | 48.16 | 92.18 | 35.81 | 85.27 | 4 → 6 |
| 10 | 9 | 46.55 | 90.38 | 34.17 | 84.36 | 4 → 6 |

The median 20–28 inHg rise at 1 Hz stayed at three seconds on the
six-second ramp and four on the ten-second ramp. The two-second
pause increased the 1 Hz dip by 49.46–111.03 RPM and delayed high
RPM by two seconds in every pair. Peak RPM ranged from 2,706.29
to 2,707.77. The different drops at 5 Hz and 1 Hz illustrate
the effect of sampling a short transient. Pressure rise time
alone did not distinguish the input histories.

## Alternate static calibration on the separate L trial

The [L change](../../tools/sr20g6/airspeed.md#primary-static-blockage-with-the-alternate-source-selected)
preserves calibration for a fully selected cabin source with
only the normal external source blocked. The simulated fault
remains set. The K schedule, flight model and native primary
failure behavior remain unchanged. The [compiled checks](validation-1.38.md#reference-build)
also exercised a second failure, partial travel, ice and an
occupied airspeed override.

The [four earlier flights](#climbing-and-descending-with-a-blocked-static-source-on-k)
were repeated on L. Two more flights repeated the same blocked
sequence, closing the alternate for 12 s and reopening it for
10 s before repair. All six completed the full profile. The
matched climb and descent agreed within 1.38 ft and 0.004 KCAS
at the ends of the corresponding phases. Both clock integrals
agreed with distance within 0.003% across all six flights.

| Flight | Pilot KIAS before repair | After repair | Change, kt | Change on K, kt |
| --- | ---: | ---: | ---: | ---: |
| Climb | 120.0407 | 120.0351 | −0.0056 | +8.0662 |
| Descent | 119.9311 | 119.9316 | +0.0005 | +8.0744 |
| Climb after cycling | 119.9813 | 119.9847 | +0.0034 | — |
| Descent after cycling | 120.0048 | 120.0005 | −0.0043 | — |

These medians use the 0.7 s immediately before repair and 1.0
to 1.7 s after the last pre-repair reading. The extra digits
show continuity in the simulator. They do not express instrument
accuracy. On the two ordinary runs, KCAS changed by −0.0050 and
+0.0003 kt over the same windows.

The replay checked every one of the 4,377 samples after settling.
The override remained released for all 1,172 samples with primary
selected and blocked. Of 3,205 readings under Field calibration,
766 had the alternate fully open with the blockage still present.
The pilot, right and standby airspeed gauges and Field readout
agreed with the separate linear chart lookup within 0.0023 kt
in that subset and 0.0038 kt overall. For all 24 switch and
failure changes the first new sample already reflected the expected
source and override, at most 0.102 s after the prior sample.

Closing the alternate with the failure still present returned
the pilot VSI to zero and stopped the pilot altimeter within 0.14 ft
through 58–62 ft of motion. Reopening it restored the alternate
airspeeds and both VSIs agreed again. The altitude correction and
blocked-primary limitations described above remain. L has these
focused tests. Keep the broader K scores attached to K.

### Level-flight setup rejected on L

The follow-up [level check](../../tools/sr20g6/static_card.py)
requires the specific W&B offshore flight. The first attempt
used the standard cruise location. Although it reached 6,001 ft
and 129.48 KIAS, the location guard stopped it on the first paused
sample. The selector and failure both read zero. No injection
was attempted and the following lifecycle check remained queued.
The six motion traces above had already been completed and saved.

For this follow-up use `trial.py --case cruise --alt 6000
--map 22.3 --rpm 2500 --wb-route --offset 0`, followed in the
same dedicated session by `static_card.py` and `lifecycle.py`.
Pass the actual trial path, version, output folder and port to
each exercise. Keep the two location types separate.

The fresh L session with the W&B location passed the five
level states and the lifecycle check. There were seven readings
per state. The three gauges and Field indication stayed within
0.037 kt of the chart interpolation over all 28 clear readings.
The final primary and alternate readings were 129.54 and
140.54 KIAS near 131.54 KCAS. The blockage on primary relinquished
the override, repair restored it and the pilot gauge returned to
129.69 KIAS. Disable released throttle, propeller and IAS. Re-enable
recovered them and pause held the established calibration.

Both L sessions closed normally and matched the installation
snapshot. Ten of eleven commands completed successfully, including
the replacement entry and both follow-ups. The original setup
rejection remains in the record. Both initial ground observations
confirmed stationary recovery of the engine overrides, at
1.545 and 1.608 s, with no logged ownership conflict.

## Continuous rolling starts on K

The [rolling exercise](../../tools/sr20g6/rolling_power.py)
repeated the eight continuous starts from
[1.37G](recorded-1.38.md#137g-rolling-starts). These complement
the four [paired inputs](#lever-timing-at-takeoff-power-on-k).
Each trace ended at the first 52 KIAS crossing. These are power
response tests. Use the longer runway runs to assess liftoff and
wheel returns.

The current reader reproduced the original scores for G and C
as well as K. The pilot script changed between series. Each of
the 24 traces passed the replay check on configuration, lever,
timing, path and restoration. K supplied 3,190 observations
and supported all 25 one-second sampling alignments in every
trial. The fourth column uses the first 5 Hz grid. The fifth
and sixth give the median and range over the 25 alignments.

| lb | Travel, s | Start, kt | Drop at 5 Hz, RPM | Drop at 1 Hz, RPM | 1 Hz range, RPM | 24 inHg to 2,640 RPM at 1 Hz, s | Peak RPM |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,600 | 6 | 0 | 38.78 | 7.91 | 0–31.66 | 3 | 2,707.71 |
| 2,600 | 6 | 9 | 40.30 | 11.93 | 0–33.31 | 3 | 2,707.68 |
| 2,600 | 10 | 0 | 47.86 | 35.74 | 23.09–44.26 | 4 | 2,706.79 |
| 2,600 | 10 | 9 | 47.06 | 34.57 | 23.12–40.71 | 4 | 2,706.71 |
| 2,600 | 14 | 0 | 41.65 | 35.35 | 17.52–42.48 | 6 | 2,705.42 |
| 2,600 | 14 | 9 | 39.25 | 33.36 | 18.62–39.59 | 6 | 2,705.60 |
| 3,150 | 10 | 0 | 46.25 | 35.39 | 20.96–42.92 | 4 | 2,706.30 |
| 3,150 | 10 | 9 | 45.88 | 33.77 | 22.91–41.58 | 4 | 2,706.22 |

At 5 Hz the median dips on G, C and K were 44.21, 43.65 and
43.76 RPM. At 1 Hz the respective medians were 34.37, 34.60
and 34.17 RPM. In the six-second K runs a one-second clock
could miss the dip altogether. At the four conditions repeated
on K without a pause, the greatest change in the 5 Hz result was
0.93 RPM or less. The 1 Hz medians changed by up to 1.68 RPM,
with identical median times to 2,640 RPM. Sampling and the lever
history both matter when interpreting an observed dip.

## Cold and warm starts, alerts and lights on K

The next session used the ordinary K package. Its repeat checklist
settled at 743.35 RPM. The two following start checks at the original
idle setting used the same pilot with and without a warm restart.

| Start | Prime, s | Cranking, s | From firing to 25 psi, s | Final idle, RPM | Oil at idle, °F |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold | 3.59 | 2.28 | 0.43 | 731.66 | 97.94 |
| Warm | 0 | 2.32 | 0.40 | 721.29 | 120.82 |

In the cold run the right and left magneto drops were 67.47 and
78.83 RPM. At the same power lever position, intake blockage reduced
MAP from 19.41 to 16.10 inHg. Opening the alternate brought it to
17.73 inHg and recovered 182 RPM. The static selector stayed closed
throughout. The last sample after returning to normal intake was
19.07 inHg and 2,151 RPM. This checks the response direction and
the separation of the selectors.

The running and engine-off electrical sequences passed 13 and
20 observations respectively with zero interruptions. With both
alternators off, BAT 1 supplied 16.03 A and BAT 2 supplied 3.57 A.
With BAT 2 alone in the engine-off series, both main buses read
zero and the essential bus read 24.80 V. Both generators resumed
supplying current in the running test.

* The standby test recorded 18 states. With both feeds lost, the
  captured countdown read 57 s. The two display regions went dark
  after the OFF selection and lit again on restoration. The local
  barometer adjustment showed 29.93 inHg in green.
* The PFD alert check recorded 29 states. With five cautions and
  one advisory the cursor moved from 0 to 3. The scrolled window
  showed both individual low-fuel messages and the explanation of
  STALL WARN FAIL. The stopped-engine sample included OIL PRESS
  and M BUS 2. The recorded chime count is a software counter.
* All nine audio states passed the [transfer review](../../tools/sr20g6/audio_card.py).
  Loss of panel power selected the COM 1 path. Clearing the COM 1
  breaker fault left that path selected. Restoring the panel returned
  COM 2 and NAV 2. The avionics switch produced the same selection
  changes. The exercise neither transmits nor verifies sound.
* All 22 lighting states passed. The courtesy light remained on
  at 58.29 s and went out by 61.14 s. The difference in average
  intensity between the pavement and control regions fell from
  10.9 to 0.0 on the 0–255 scale. On C the latter difference was
  11.0. A bright frame in the BAT 1 view affected both patches.
  Use the [three-exposure test](../../tools/sr20g6/wing_lights.py)
  for the repeated lighting comparison.

All 39 screenshots from this session decoded and matched their
recorded hashes. The simulator shut down cleanly and the protected
installation and settings matched the saved state.

## Idle and electrical load on K

The [three-temperature comparison](results-1.38.md#idle-under-changing-electrical-loads)
repeated the original NAV and LAND sequence on K. The original
ratios of 1.316 remained set. In the final five seconds of each
segment all 200 samples stayed in the 700–750 RPM project band.
The extremes were 714.37 and 740.67. All nine windows were stable
and no supply interruption occurred. The largest change in window
mean against H was 0.71 RPM.

| Condition | First window oil, °F | Lights on, RPM | Off, RPM | On again, RPM | Off minus average on, RPM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold | 90.5 | 723.22 | 739.98 | 722.95 | +16.90 |
| Warm | 122.9 | 715.92 | 732.71 | 715.05 | +17.22 |
| Hot | 172.6 | 714.88 | 732.57 | 715.39 | +17.44 |

In the hot test, turning the lights off reduced native generator 1
current by 4.00 A. The corresponding Field ALT 1 and ALT 2 changes
were 4.16 and 1.02 A. Cold, with lights off, native generator 1
varied from 2.52 to 9.67 A and Field ALT 1 from 4.19 to 4.27 A.
Retain that difference when comparing the two electrical models.
The light load change and repeatable idle response have separate
measurements.

## Stationary sweeps on K

The first [three sweeps](../../tools/sr20g6/static_power.py)
used two ascending series and a descending series after a warm hold.
The 42 steps passed the 35 RPM stability screen. The largest
observed range was 3.12 RPM. In the three 2% fuel checks tank
draw was 0.69–0.72% below integrated delivery. Indicated and
delivered fuel differed by less than 0.001 US gal/h in the
step summaries.

The [fleet comparison](recorded-1.38.md#stationary-power-by-rpm)
requires at least three recorded files and simulator oil at 140 °F
or above. In the ascending runs the eligible targets were 1,800,
1,900, 2,100 and 2,200 RPM. The descending run had twelve
eligible targets. Errors are mean absolute differences from
fleet medians in the same RPM bins.

| Series | Mixture | G flow, US gal/h | H flow | K flow | K inside flow range | K CHT error, °F | K EGT error, °F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ascending | 1.00 | 1.884 | 0.968 | 0.954 | 3/4 | 46.1 | 158.6 |
| Ascending | 0.80 | 3.117 | 2.648 | 2.657 | 0/4 | 47.8 | 23.0 |
| Descending after preheat | 0.80 | 1.821 | 1.245 | 1.248 | 1/12 | 49.2 | 39.9 |

At 80% mixture H had one in-range result on the way up. At
the same 1,900 RPM target K delivered 5.544 US gal/h at 1,888 RPM.
H delivered 5.593 at 1,896 RPM. The lowest recorded comparison was
5.58 and the median was 7.35. The in-range count therefore changed
despite a difference of only 0.05 US gal/h between trials.
The simulated oil was about 149 °F against a recorded median
of 196 °F for that bin.

No eligible ascending CHT value fell in the fleet range.
For EGT, three of the four 80% readings and none of the
full-rich readings fell in range. The fleet does not give
mixture settings. These observations constrain the comparison
without determining a new setting or a per-cylinder temperature
model. The 410 °F diagnostic stops in the
[earlier ascending tests after preheat](results-1.38.md#stationary-power-and-mixture)
remain separate.

### Ascending with full mixture after preheat

All fourteen speed targets met the same stability check. Peak CHT
was 401.4 °F. The twelve reference bins retained after temperature
and file-count checks gave the following mean absolute differences.

| Version | Flow, US gal/h | Within recorded range | CHT, °F | EGT, °F |
| --- | ---: | ---: | ---: | ---: |
| 1.37G | 1.199 | 3/12 | 39.1 | 197.8 |
| 1.38H | 0.435 | 10/12 | 39.5 | 198.4 |
| 1.38K | 0.437 | 10/12 | 39.5 | 198.5 |

Six of the twelve K cylinder head temperature averages fell in
range. Every exhaust temperature average fell below the recorded
range. The warm full-rich exercise reproduced H's results. The
largest H to K difference in any of the fourteen flow medians
was 0.0192 US gal/h or less.

### Transition with three mixture settings

Each of the six short runs began at 1,000 RPM and tested a further
three targets. The table gives the delivered US gal/h at the last
three lower and upper targets. Each entry is a median over the last
six seconds. Use the same [test conditions as H](stationary-1.38.md#upper-range).

| Mixture travel | 2,200 | 2,250 | 2,300 | 2,350 | 2,400 | 2,450 | Peak CHT, °F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100% | 10.17 | 10.75 | 11.61 | 12.53 | 13.43 | 14.30 | 386.7 |
| 80% | 8.04 | 8.45 | 9.23 | 10.14 | 11.04 | 11.76 | 404.2 |
| 66% | 7.35 | 7.90 | 8.49 | 9.20 | 9.99 | 10.69 | 402.1 |

All twelve adjacent mixture comparisons decreased at matched target
RPM. The change from full to 80% was 2.13–2.54 US gal/h and the
next reduction was 0.55–1.07. The five points in range of the
[approximate C-3 comparison](recorded-1.38.md#comparing-a-stationary-sweep)
were −0.01 to +0.78 US gal/h from the best-power line at 80%
and −0.55 to −0.30 at 66%. The line supplies no full-rich
target. The largest CHT left less than 6 °F to the diagnostic stop.

Across the same ten schedules as H, **80 of 80** K holds passed
the RPM stability check. At matched targets the largest absolute
differences from H were 10.11 RPM, 0.100 inHg, 1.06 shaft hp or
less and 0.074 US gal/h or less. The maximum difference in the
four-cylinder averages was 2.10 °F for CHT and 2.72 °F for EGT,
rounded up. The maximum difference between indicated and delivered
flow medians on K was 0.0021 US gal/h.

### Repeatability and fuel accounting at rest

A second descending sweep on K at 80% mixture gave 14 stable holds.
It changed the 12-bin flow error from 1.248 to 1.244 US gal/h.
Both runs put one reading inside the recorded range. Comparing the
two runs at all 14 targets, the largest absolute differences were
7.6 RPM and 0.076 US gal/h. The flow difference is comparable to
the largest observed change between H and K.

The **94 holds** count that repeat once. The original fuel check
passed in all eleven sweeps. For each, the [parked calculation](recorded-1.38.md#parked-sweeps)
then used the changes in left tank contents as endpoints. The right
tank remained fixed. Across 1,512 observed changes, the mean
spacing per sweep ranged from 1.0042 to 1.0085 s.

| Fuel comparison across eleven K runs | Minimum | Maximum |
| --- | ---: | ---: |
| Tank decrease vs engine integral over the whole sweep | −1.212% | +0.048% |
| Same comparison between observed updates | −0.656% | +0.769% |
| Range allowing for both endpoint brackets | −0.706% | +1.117% |
| Gauge integral vs engine integral between updates | −0.873% | −0.009% |
| Tank decrease vs one second of flow per update | −0.083% | +0.194% |

Some short sequences changed sign when aligned to the tank
updates. For example, at 66% in the lower range the difference
went from −1.212% to +0.504%. One-second debits were consistently
close to observed changes. This supports a timing contribution
without establishing the simulator's internal rule. Leave the
original 2% check and engine calibration alone. The in-flight
calculation reproduced all 36 earlier instrumented results on J
and K exactly after sharing the integration code.

## Manifold pressure on K

The [pressure readback](../../tools/sr20g6/pressure_readback.py)
replays the cold `idle_load.py --thermal cold --pressure` trial.
It compares the engine, native gauge, Field input and pressure at
the aircraft. The seven steady windows gave these medians.

| State | RPM | Engine MAP, inHg | MAP minus ambient, inHg |
| --- | ---: | ---: | ---: |
| Before cranking | 0 | 28.737 | −0.994 |
| Both magnetos | 2,192 | 19.562 | −10.169 |
| Both after check | 2,192 | 19.564 | −10.167 |
| Idle | 726 | 9.234 | −20.497 |
| Lights on | 722 | 9.330 | −20.401 |
| Lights off | 739 | 9.203 | −20.528 |
| Lights on again | 722 | 9.323 | −20.408 |

Local absolute pressure was 29.731 inHg. An independent estimate
from the pressure altitude of 178 ft differed by 0.0015 inHg.
The absolute median differences against the engine stayed within
0.00021 inHg for Field and 0.00514 inHg for the native instrument.

The [FAA system description, chapter 7, p. 7-6](https://www.faa.gov/sites/faa.gov/files/09_phak_ch7.pdf#page=6)
gives ambient pressure as the stopped indication. All three paths
read low on K. The [28.92 inHg pressure scale](../../tools/sr20g6/airframe.md)
was chosen for the 4,000 ft full-throttle comparison. Applying
28.92 / 29.92 to local pressure gives 28.737 inHg even before
cranking. This accounts for the observed stopped discrepancy at
this location. It does not explain the much larger difference in
running idle MAP against the [recordings](recorded-1.38.md).
Avoid applying a fixed 1 inHg offset to running data.

## Stopped manifold indication on the separate R trial

The [Field EIS](../../tools/sr20g6/eis.md#manifold-pressure-with-the-engine-stopped)
now reads local absolute pressure when the underlying simulator
reading matches the stopped discrepancy on K. R builds on L. The
correction uses the existing station pressure input and the service
interlock's raw shaft motion test. It leaves the original
`map_inhg` dataref, engine, performance tables, force model,
propeller, governor and native gauges alone. The read-only
`eis_map_inhg` channel reports the custom EIS value or −1 when
unavailable.

The unmodified L code failed the two new engine tests. One saw
the scaled pressure on the dial and the other could not read the
new channel. On R both passed. A third checked the compact page,
PFD and MFD backup strips, dial and failed channels. The tests
cover a backwards rock on compression, starter engagement, ground
motion, loss of ground contact, windmilling, unexpected manifold
values and invalid local pressure. The gate recognizes the 28.92
to 29.92 ratio within 0.02 inHg. It cannot identify another input
source that replicates that ratio exactly.

The compiled R plugin passed all 302 regular Rust tests, Clippy
with warnings denied, 11 contract cases and 156 host scenarios.
[Three new host scenarios](../../tools/sr20g6/tests/headless_pressure.py)
used an independent native gauge value of 25.12 inHg and checked
that it never changed. One moved local pressure before the MAP
input caught up, one applied and cleared the MAP and GEA failures,
and one moved from a stopped engine through recoil, cranking,
running and shutdown. The 40 seeds of the long electrical sweep
covered ten million steps. No sample failed to solve or produced
an invalid voltage. The maximum was 41 solver passes.

## Hot-engine comparison and lean assist on K

All four starts showed a starter pulse. Indicated oil pressure
reached 25 psi within 0.41–0.43 s after the engine fired. After
30 seconds at idle, the final four-second means were 726.61,
715.23, 715.12 and 716.17 RPM. All four passed the stability
test. Mean oil temperatures in those windows were 89.5, 145.4,
174.0 and 182.4 °F respectively.

The two extended holds reached 175.14 and 175.15 °F oil temperature.
The first lasted 345.97 s and the second 345.15 s. The second
run continued with six approximately 20 s mixture steps. Each
row uses the final eight seconds of its segment. The CHT
and EGT columns show the median of each sample’s highest reading
across the four cylinders.

| Segment | Mixture | RPM | MAP, inHg | US gal/h | Oil, °F | CHT, °F | EGT, °F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First hold | 1.00 | 1,614 | 13.48 | 4.89 | 174.8 | 344.8 | 1,017 |
| Second hold | 1.00 | 1,615 | 13.48 | 4.89 | 174.8 | 344.9 | 1,017 |
| Initial | 1.00 | 1,615 | 13.48 | 4.89 | 176.5 | 348.2 | 1,017 |
| 2 | 0.90 | 1,611 | 13.24 | 4.38 | 178.2 | 351.8 | 1,118 |
| 3 | 0.80 | 1,612 | 12.92 | 3.89 | 180.0 | 355.8 | 1,196 |
| 4 | 0.70 | 1,618 | 12.85 | 3.21 | 181.8 | 360.5 | 1,256 |
| 5 | 0.60 | 1,598 | 12.94 | 2.50 | 183.3 | 363.8 | 1,298 |
| Rich again | 1.00 | 1,586 | 13.25 | 4.58 | 184.2 | 364.3 | 1,013 |

Maximum absolute changes from H across the eight matched windows
were 2.90 RPM, 0.026 inHg, 0.034 US gal/h, 0.15 °F peak CHT and
0.43 °F peak EGT, rounded up. The lever position changed from
27.16% at the initial full-rich step to 25.95% at the final one. On return to full rich both RPM and MAP were lower
than at entry. These are repeated simulator inputs with changing
thermal histories.

### Cylinder response and the ASSIST display on K

The independent [channel comparison](recorded-1.38.md#cylinder-channel-comparison)
uses the first full-rich CHT hold to fit four ratios to
cylinder 1 in °F. The ascending order was 1, 3, 4, 2. It held
for all 1,123 readings of both CHT and EGT in the first run,
all 1,528 of each in the second run and all 51 EGT samples
in the airborne sweep. The largest prediction errors were
0.0077 °F on the ground and 0.00022 °F in the airborne EGT.
The factors are only a test for channel independence.

The 6,000 ft trial reached its cruise target. With ASSIST on,
peak readings before the final hold were 1,405, 1,433, 1,418 and
1,429 °F in cylinder order. The final observation covered 2.29 s
and the reported drops were 29–30 °F. The MFD capture showed all
four cyan markers, 2,500 RPM, 22.3 inHg and 10.6 US gal/h.
The delta field showed dashes. All 25 one-second alignments met
the flow and peak conditions. Each placed the four maxima in one
bin. The largest sampling delay was 0.711 s. These are 25 views of
one sweep, with [the same outcome as H](results-1.38.md#why-assist-did-not-pick-a-first-cylinder).
The data cannot establish a first cylinder. The fixed relationships
between channels limit use for studying mixture distribution.

### Recorder comparison and simulator scope

K's fitted pattern is one of four predictions in the new
[held-out recorder check](recorded-1.38.md#transferring-cylinder-patterns-between-recorders).
The fitting and test sets are separate. An earlier segment of the
same recorder gave smaller median errors than the fixed simulator
ratios for both CHT and EGT in all three phases on all three
recorders. A prediction fitted on the other two recorders gave
smaller errors in 12 of those 18 comparisons. These scores
compare the shape at a given mean temperature. They cannot
validate absolute temperatures.

Of 1,224 recorded intervals with a 30 s reduction in flow, 892
also had a sufficiently similar steady interval. The range of the
four residual changes was larger in the falling-flow interval
in 810 pairs. The three within-recorder medians of the excess
ranged from 6.25 to 9.33 °F. The sign of the differences by
cylinder did not carry across all three groups. In the largest
group, using a common change per unit of flow fitted to the
other two increased the test median error from 1.66 to 2.40 °F
per US gal/h over 440 held-out files. The same comparison on
the 300 files held back in the matched subset gave 1.66 and 2.44.

Retain ties on ASSIST. A fixed fleet offset or fixed order of
peaks cannot reproduce these observations. The files do not
resolve each cylinder's fuel flow or probe dynamics. The
comparison tools keep private identifiers and per-file data
out of the source tree.

## Continuous BAT 2 discharge on K

With the engine stopped and BAT 2 supplying the essential load,
K started at 24.799 V, 3.565 A discharge, 99.96% estimated charge
and 30.31 minutes indicated. The PFD was still on at 1,828.87 s
and off at 1,829.99 s. The simulator's running clock showed
1,830.01 s at the latter sample. This cutoff interval overlaps
the [H discharge](results-1.38.md#bat-2-endurance-in-x-plane). The time origin is the
first sample on BAT 2 alone.

| Elapsed s | Essential V | Discharge A | Indicated charge % | Estimated minutes |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 24.80 | 3.56 | 99.96 | 30.31 |
| 600 | 23.95 | 3.67 | 69.16 | 20.44 |
| 1,200 | 22.85 | 3.81 | 36.88 | 10.57 |
| 1,800 | 19.55 | 4.35 | 1.97 | 0.48 |
| 1,820 | 19.14 | 4.43 | 0.62 | 0.15 |

All 1,568 K samples were replayed. Interpolating H and K to the
same 365 five-second points through 1,820 s gave maximum differences
of 0.00024 V, 0.00009 A, 0.0011 percentage points of charge and
0.00035 minutes, rounded up. Integrating current from the left
edge of each interval through the first dark sample gives 1.918 Ah
on K and 1.917 Ah on H. Sample gaps reached 2.22 s on K. Small
differences are within the sampling resolution of this comparison.

The last powered sample on K had 18.95 V at 4.47 A. On the next
sample the relay was open, the essential bus unpowered and the
unloaded battery at 22.8 V. The PFD stayed dark for the next nine
seconds of observation. The restored feed supplied 24.36 V and
BAT 2 drew 1.75 A of charge current. All three hashed captures
were checked visually. They show the PFD and red ESS BUS alert
at 20.3 V, a black screen at dropout and the restarted PFD in AHRS
alignment. This repeats one [simulated load and discharge model](../../tools/sr20g6/electrics.md#bat-2-calibration-in-138).
It cannot establish endurance for another load or battery condition.

## Comparing all three altimeters on R

A 6,000 ft cruise setup reached the required speed and altitude.
The static exercise then checked five states with seven readings
each. All 35 checks agreed with the expected source, including
handover on primary blockage and regaining calibrated airspeed
after repair. The largest difference from the linear airspeed
table while calibrated was 0.038 kt, rounded up. Disable released
the propeller, throttle and IAS overrides. They returned on
re-enable and stayed in place across the next pause.

The [additional pilot](../../tools/sr20g6/airspeed.md#level-altitude-comparison)
flew two primary–alternate–primary sequences on each of three
loads, without a blockage. The middle primary hold is shared.
Independent airspeed and vertical motion drove the pilot. Among
the 1,945 readings in the holds, speed stayed within 0.44 kt of
112 KCAS and actual vertical speed stayed below 16 ft/min in
magnitude. All three flights passed the path length check to
within 0.011% on both simulator clocks. The selected speed
multipliers were one. The 51.02–51.15 simulated seconds of
observations occupied 43.44–43.65 wall seconds per flight.

The table gives the change in indicated altitude in feet, with
the change in pressure altitude subtracted. The final four
seconds of each alternate hold are compared with the primary
holds on both sides. The largest change between the two primary
baselines was 0.042 ft. No control wrote to a gauge or barometer.

| Nominal load | PFD, first / second | Right, first / second | Standby, first / second | Conditional PFD reference | Conditional standby reference |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 lb forward | +50.80 / +50.70 | +0.02 / −0.01 | +0.02 / −0.01 | +103.03 / +102.79 | +97.30 / +97.18 |
| 3,150 lb aft | +50.83 / +50.71 | +0.04 / −0.01 | +0.04 / −0.01 | +103.05 / +102.80 | +97.32 / +97.19 |
| 2,600 lb forward | +50.78 / +50.78 | −0.01 / 0.00 | −0.01 / 0.00 | Outside normal chart weight | Outside normal chart weight |

The PFD, right and standby barometers stayed at 29.920, 29.921
and 29.920 inHg respectively. The peak VSI magnitude was 78.3
ft/min on the pilot side and 10.8 on the right, rounded up.
Neither the right gauge nor the native standby altitude input
followed the pilot-side step. The Field standby reads its own
native pressure instrument.

The [four POH charts, 5-13 through 5-16](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=159)
use indicated airspeed. All 24 entries used in the interpolator
were independently matched to the original PDF column positions.
The first clean entry falls under 70 KIAS. The phase medians
ranged from 110.90 to 111.02 KIAS on the normal source and
119.99 to 120.12 on alternate, at 3,593–3,601 ft density altitude.
The chart directions give the indicated correction for each
source. Their difference is the comparison above.

**Open limitation.** The blower, hot air and A/C read zero and
the outlet control was at the panel setting throughout. The
alternate chart presumes heat, defrost and vents on. The cabin
model does not establish a matching pressure differential. The
measured step is reproducible. Its difference from the chart
cannot be attributed to the airframe alone. Do not use R to
practice reading a specific alternate altitude correction.

## How the stopped-pressure correction on R fails at elevation

The stopped test measured local absolute pressure independently
of the engine and display. Each row gives medians of the final four
seconds. The pilot kept the brakes set, all three tires on the
ground, engine and starter off, shaft speed below 1 RPM and both
batteries on. Pressure altitude had to be within 100 ft of the
requested field condition. That limit was unchanged on every retry.

| Field | QNH hPa | Pressure altitude ft | Samples | Local inHg | Engine inHg | Field display inHg | Display minus local inHg |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| KCDW | 983 | 998 | 18 | 28.841 | 27.877 | 28.841 | 0.000 |
| KCDW | 1013.25 | 178 | 18 | 29.731 | 28.737 | 29.731 | 0.000 |
| KCDW | 1040 | −538 | 18 | 30.508 | 29.488 | 30.508 | 0.000 |
| KSLC | 983 | 5,037 | 19 | 24.869 | 23.745 | 23.745 | −1.124 |
| KSLC | 1013.25 | 4,229 | 18 | 25.625 | 24.651 | 24.651 | −0.974 |
| KSLC | 1040 | 3,498 | 19 | 26.309 | 25.430 | 26.309 | 0.000 |

**Four of six** conditions met the display tolerance of 0.005 inHg.
The 4,229 ft run failed the original check for the assumed scale.
Its original rejection is preserved. A [separate comparison](../../tools/sr20g6/pressure_envelope.py)
verified its setup and directly compared the display with local
pressure. It counts as a failed indication. The second valid failure
was at 5,037 ft. The native instrument and Field engine input agreed
with the raw engine reading in all six windows.

### Rejected setups and repeat procedure

* On the first 983 hPa request at Caldwell, pressure altitude stayed
  at 178 ft. Reapplying the region settings after the cold start
  fixture settled brought the reading to 998 ft.
* The first Salt Lake requests at 983 and 1040 hPa reached 4,851 and
  3,347 ft. Both were more than 170 ft from target. The simulator
  distinguished sea-level pressure from regional QNH. Compensating
  the sea-level input by the observed difference, bounded to 12 hPa,
  produced regional readbacks of 983.15 and 1040.13 hPa. The table
  uses only the new runs. The pilot returned both regional controls
  to their captured initial values within 2 Pa.
* The first MFD capture timed out while waiting for a new compact
  strip. The engine page counter advanced 499 times with the map
  selected and the compact counter stayed fixed. The new test checks
  the fuel initialization prompt explicitly. It cancelled the
  prompt, confirmed the totalizer stayed at 76.204 kg initial and
  zero used, and required a fresh draw of each view.
* The four images in the repeat were verified against their capture
  hashes and inspected. At Caldwell the compact and full views read
  29.7 inHg. During the injected MAP failure both MAP and percent
  power carried yellow crosses and no number. RPM, fuel and oil
  readings remained. Restoring the sender brought back 29.7 inHg
  and zero percent power.

### One start and shutdown on R

At Caldwell, 29.731 inHg returned after shutdown. The first starter
sample was at 22.4 RPM, with both Field readings at 28.737 inHg.
The run-up readings on the two magnetos dropped by 67.2 and
79.3 RPM. At the final idle hold the display and raw input were
9.235 inHg at 725 RPM. Across the run-up, recovery and idle windows,
the greatest change of a raw MAP median from K was 0.050 inHg.
The five-second idle comparison differed by 0.00031 inHg.

Two reads during recoil showed a stopped correction near a moving
shaft sample. Web API requests can span frames. An independent
[compiled host exercise](../../tools/sr20g6/tests/headless_pressure.py)
alternated the shaft direction with short near-zero intervals.
R accepted the 80 and 120 ms intervals as a stop. The first
elevated-pressure host case also reproduced the 0.974 inHg miss.
Both tests failed on R with the other three MAP cases still passing.

## Stopped pressure on the separate S trial

The new [indication logic](../../plugins/sr20g6-field/src/flight.rs)
requires 0.25 simulated seconds of continuous agreement. A frame
contributes at most 0.05 s. Loss of the stationary conditions,
an invalid input or starter engagement releases the correction.
This interval filters simulated propeller recoil. The interval is an
engineering choice. The actual sensor time constant is unknown.

The original scaled-input check remains. Between 24.75 and
26.30 inHg local pressure, a second check recognizes the lower of
the original prediction and `1.20 × local − 6.10`, with the same
0.02 inHg limit. The second expression tests for a characteristic
native input. The value displayed on an accepted stop is the
independently measured local pressure. Neither expression writes
to a simulator pressure channel. Other senders that reproduce a
recognized reading cannot be distinguished by this test.

Two native pressure pairs suggested the lower-pressure fit. One
came from the 4,229 ft run and one from the rejected 4,851 ft
weather setup, using its actual local reading. The 5,037 ft pair
was held out of that fit. The prediction there missed the raw
engine reading by 0.00252 inHg. This is a simulator-specific rule
with limited altitude coverage.

The compiled S plugin passed 305 regular Rust tests, Clippy with
warnings denied, all 11 contract checks and 158 host scenarios.
The pressure suite passed all five cases including both failures
on R. Tests at 20, 30, 60, 144 and 240 simulated frames per second
verified the delay. A missing pressure sample immediately returned
the display to the raw reading. The long electrical run again
completed 40 seeds and ten million steps, with a maximum of
41 solver passes.

### Simulator results at two fields

S passed **eight of eight** stopped-pressure checks, including
both misses on R. The maximum absolute error over 149 samples in
the final four-second windows was less than 0.000002 inHg. This
measures agreement with the simulated pressure source. The panel
rounds to tenths. Neither the numerical precision nor the number
of samples establishes real sender accuracy.

| Field | QNH, hPa | Pressure altitude, ft | Samples | Local, inHg | Engine, inHg | Field display, inHg |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| KCDW | 983 | 993 | 18 | 28.846 | 27.882 | 28.846 |
| KCDW | 1013.25 | 178 | 18 | 29.731 | 28.737 | 29.731 |
| KCDW | 1040 | −538 | 18 | 30.508 | 29.488 | 30.508 |
| KSLC | 983 | 5,037 | 19 | 24.869 | 23.745 | 24.869 |
| KSLC | 996 | 4,686 | 19 | 25.197 | 24.138 | 25.197 |
| KSLC | 1013.25 | 4,229 | 19 | 25.625 | 24.651 | 25.625 |
| KSLC | 1026 | 3,876 | 19 | 25.955 | 25.049 | 25.955 |
| KSLC | 1040 | 3,498 | 19 | 26.309 | 25.430 | 26.309 |

The 996 and 1026 hPa settings were new. The lower-pressure
prediction was within 0.0011 and 0.0025 inHg respectively of
the stopped engine input there. The original scaled estimate
missed by 0.217 and 0.039 inHg. The two controls used for
nonstandard pressure returned exactly to their earlier readings.
Across the six repeats the largest change in the pressure altitude
median from R was 5.1 ft. Raw MAP changed by at most 0.0054 inHg.

### Crank, shutdown and sender failure on S

Before start at Caldwell the Field display showed 29.731 inHg.
Both batteries were still off during two initial detections
of rest, separated by shaft movement during cold setup. The display
was unavailable then. From the powered rest through cranking,
magneto checks and idle, the counter did not increment. All sampled
starter readings matched the Field engine input. At the first,
shaft speed was 20.5 RPM and MAP was 28.737 inHg.

The magneto drops were 67.2 and 79.3 RPM. The final four seconds of
idle gave 9.235 inHg at 725 RPM. The largest change from K in the
three matched running medians was 0.052 inHg. The five-second idle
medians differed by less than 0.0004 inHg. The correction therefore
leaves the [running comparison](#manifold-pressure-on-k) open.

The shaft reversed several times during coast-down. At −0.96 and
+0.50 RPM the indication still followed raw MAP. There was exactly
one new transition to stopped pressure, 4.46 s after the first
coast sample. The display stayed at 29.731 inHg for the final
stopped window.

All four image hashes matched their captures. Both the compact
strip and full dial showed 29.7 inHg with the engine off. The
injected sensor fault replaced the MAP and percent-power readings
with yellow crosses. RPM, fuel and oil indications remained visible.
Repair restored 29.7 inHg and zero percent power. All nine commands
completed, with a clean shutdown and verified restoration.

## Warm go-arounds on K with two distinct flap movements

The same K binary flew all 12 cases in `Ramp138J` and `Ramp138K`.
Each rate combines 2,600 lb forward CG and 3,150 lb mid CG on
3° and 4° paths. The pilot approached at 81 KIAS with full flap,
fixed neutral trim and full-rich mixture. It commanded half flap
at full lever. Clean required at least 81 KIAS in a climb, half
flap and clearance of a synthetic obstacle 50 ft above the starting
height. Each weight used one CG and both paths.
These are scripted transitions over water.

| Lever travel | Peak RPM | Minimum KIAS | Initial loss, ft | Full to half dip, ft | Half to clean dip, ft | After clean dip, ft |
|---|---:|---:|---:|---:|---:|---:|
| 1 s | 2,735.09–2,757.49 | 77.79–78.85 | 11.37–17.99 | 3.08–6.71 | 0 | 0–1.441 |
| 3 s | 2,702.68–2,703.34 | 78.56–79.40 | 12.01–19.01 | 0 | 0 | 0–0.012 |
| 5 s | 2,702.03–2,702.30 | 79.22–79.78 | 12.39–20.06 | 0 | 0 | 0 |

[Stage replay](../../tools/sr20g6/reversal_stages.py) takes all 12
`reversal.json` files. It independently replays the pilot, checks the
stored scores, then measures each actual movement between the 0.5%
detent boundaries. A dip is the largest fall from a prior high within
that window. The initial loss runs from the start of power application
to the minimum height. These windows overlap. Do not add their losses.

For the one-second runs, full to half began about 1.20 s after power
started. The aircraft was still descending. The initial low point
occurred 2.30–2.93 s after power started. For the three-second runs
the low point arrived in 2.56–3.02 s, before measured flap motion at
3.19–3.21 s. The indicated vertical speed still read −83 to −80 ft/min
on the shallower path and about −224 on the steeper one at first
motion. The height measurements distinguish this lag. The comparisons
do not isolate the aerodynamic effect of flap movement.

The small subsequent losses followed the end of half-to-clean travel.
The two largest were 1.235 and 1.441 ft on the heavier one-second runs.
All 12 finished 229–414 ft above the entry height at 93.2–95.0 KIAS.
The largest absolute bank was 1.26°. None stalled. Elevator commands
used at most 17.6% of the normalized axis.

All four one-second runs crossed the project's 2,730 RPM screen for
0.314–0.571 s by the sampled return rule. They settled within 10 RPM
of 2,700 after 1.82–1.99 s and stayed there. The command at each
peak was 2,700 RPM. In a 1 Hz replay with the 25 offsets described
[here](recorded-1.38.md#how-often-a-one-second-sample-misses-a-brief-peak),
8, 13, 14 and 15 offsets per flight detected the excursion. The worst
delay to the next test sample was 108 ms across all 12 traces. The
denser 5° observer series above provides a separate timing check.
The rapid-power response remains open. The tests establish repeatability
and sensitivity to the lever schedule. A matched aircraft lever trace
and faster shaft-speed observations are still needed for calibration.

### Recorded power changes compared with the twelve flights

The original requirement to match all three lever advances returned
zero pairs. The [window check](recorded-1.38.md#checking-whether-the-earlier-window-is-already-under-power)
shows why. At each weight and angle the three prior pressure windows
had no common interval. A match was impossible even in principle.

A second analysis preserved all original observations and matching
limits. Of 135 low events, 108 qualified with five more seconds of
descent. Seven events in seven files matched a complete set of
three rates. All came from the same recorder. The four groups
overlap. The figures below give the median difference, simulated
minus recorded. The earlier pressure window was chosen after the
original mismatch, so this is an exploratory comparison.

| Simulator load and angle | Files | Peak RPM difference at 1 / 3 / 5 s | Later RPM difference at 1 / 3 / 5 s |
| --- | ---: | ---: | ---: |
| 2,600 lb, 3° | 5 | +59.4 / +31.0 / +30.2 | +29.1 / +30.1 / +32.1 |
| 2,600 lb, 4° | 3 | +61.4 / +30.3 / +29.7 | +29.2 / +30.4 / +31.8 |
| 3,150 lb, 3° | 4 | +45.6 / +25.2 / +24.8 | +30.7 / +31.4 / +32.2 |
| 3,150 lb, 4° | 3 | +65.6 / +30.1 / +29.6 | +30.6 / +31.3 / +32.1 |

Acceleration accounts for part of the difference in vertical speed.
At 3,150 lb and 4° the three-second advance gained 30 ft more pressure
altitude but 47 ft less speed expressed as height. The median of the
combined differences was −24 ft, changing to +32 ft at five seconds.
The time of the RPM crossing relative to lever motion changes too.
Keep the 2,700 RPM command and the open rapid-power finding. The
seven observations leave flap, mass, CG, pilot inputs and maneuver
unidentified.

## Warm idle reductions on K

The [parked pilot](../../tools/sr20g6/idle_response.py) made four
reductions during a single hot run in `Ramp138K`. The simulator
used the 1.316 idle settings with both alternators, avionics and
the specified lights on. The pilot reset the high speed near
1,600 RPM after each mixture change and closed the throttle for
30 seconds. Oil temperature was 174.1–176.9 °F across the eight
endpoint medians. Mixture is a simulator input fraction. The
readings below use the last six seconds at each setting.

| Mixture | High RPM | High MAP | Idle RPM | Idle MAP | Idle US gal/h | MAP fall | Early fall, 1 Hz | Later fall, 1 Hz |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.00 | 1,615.6 | 13.480 | 715.9 | 9.513 | 1.977 | 3.967 | 4.260 | 3.950 |
| 0.80 | 1,609.9 | 12.902 | 743.4 | 9.193 | 1.625 | 3.710 | 3.741 | 3.713 |
| 0.66 | 1,615.3 | 12.887 | 772.2 | 9.124 | 1.520 | 3.763 | 3.783 | 3.762 |
| 1.00 | 1,610.2 | 13.438 | 715.1 | 9.539 | 1.977 | 3.899 | 4.213 | 3.946 |

All pressures are inHg. The last two columns use median changes
over 25 clock offsets in the [recorder selection](../../tools/sr20g6/reference_idle.py).
The early low group is the first eligible stable group after the
high hold. The later one requires ten more seconds at low speed.
All offsets qualified for the broad comparison. The tighter
comparison excluded all 25 at 0.66 because the early low speed
exceeded 770 RPM. This diagnostic deliberately varies mixture.
Keep the higher idle reading separate from the full-rich
[load checks](#idle-and-electrical-load-on-k).

The repeat at full rich returned within 0.8 RPM and 0.026 inHg.
Leaning alone did not account for the running pressure difference.
The aircraft recordings do not establish which low readings were
made at the throttle stop. These data cannot justify a fixed display
offset. The original stopped correction on S is inactive during
normal running. The simulator pilot restored its controls, and
the harness verified shutdown and installation after all seven
commands in the second session.

## Static source checks repeated on S

The hidden `Cabin138S` session repeated the three level flights from
R and six climbing or descending flights from L. All ten commands
including the camera check finished cleanly. The protected installation,
simulator settings and original aircraft were verified after shutdown.

* The three level flights had 1,963 samples after settling. The
  six alternate selections raised the pilot reading by 50.702–50.829 ft.
  The other two readings changed by −0.008 to +0.035 ft. The largest
  difference in a matched step from R was 0.007 ft. The maximum return
  difference was 0.042 ft. All three barometers stayed at 29.921 inHg.
  The pilot's indicated vertical speed peaked at 74.7 ft/min in absolute
  value. Independent vertical motion remained within 15.5 ft/min.
* In the six moving tests 3,220 of 4,392 samples used Field airspeed
  calibration, including 768 with the normal port blocked and alternate
  selected. All 1,172 samples on the blocked primary source handed
  airspeed back to X-Plane. The largest absolute change in indicated
  speed on repairing the blockage with alternate selected was 0.0044 kt.
  The pilot altimeter still nearly froze with the blocked primary
  selected while the copilot and standby continued to move.

These results reproduce the earlier source behavior with the
[stopped pressure correction](#stopped-pressure-on-the-separate-s-trial).
The blower and heat were still off for the level comparison.

## Cabin controls on T

The parked front and oblique captures of S confirmed the original
panel had six pushbutton faces. The native click overlay highlighted
only the fan and temperature knobs and the A/C button. T adds four
vent commands and recirculation, connects all six indicator lenses
and uses the same state for the panel and the Systems window.

The first geometry test found that an oversized invisible fan target
intercepted rays near the upper left of the recirculation button.
The [conversion](../../tools/sr20g6/climate.py) brings both knob
targets in line with the visible shafts. The
[installed cockpit test](../../tools/sr20g6/tests/test_climate.py)
checks six button centres and four inset points on each button,
at four fan positions from the desktop and VR pilot references.
All 240 rays struck the intended control first. The two knob centres
also remained accessible at all four positions. The completed cockpit
audit found 277 manipulators and all 44 control checks passed.
These are geometric and command checks. They cannot measure the
user's reach or real knob resistance.

### What lit in the cockpit

The T static front view and oblique view preserved the button faces.
The native click overlay now covers all six buttons separately and
both knobs at their visible positions. The camera and click overlay
returned to their starting settings. The second, powered test had
21 [control states](../../tools/sr20g6/climate_card.py) and eight
more captures. Replay checked the physical control positions, both
simulated valve positions, blower demand, controller, A/C and
recirculation indications and the currents through four breakers.

The [lens reader](../../tools/sr20g6/climate_lamps.py) samples the
centre 7 × 7 pixels of each lens in six forward captures at
1,296 × 759. The brightest of the 29 dark readings was 33.90 and
the dimmest of the seven lit readings was 162.05 on a 0–255
mean RGB scale, rounded outwards. The test requires separation
greater than 60, chosen after looking at T. This is a regression
check at the tested exposure and full brightness. It does not
establish the real lamp colour or performance at night.

* Panel, feet, split and defrost lit their respective lenses.
  Maximum cooling with recirculation showed the split, A/C and
  recirculation lights together in both the front and oblique views.
* Opening the compressor or condenser breaker removed both cooling
  loads. Opening the blower or controller breaker removed the blower
  current as well. With the controller out all six lenses went dark.
  Restoration recovered A/C without reselecting recirculation.
* The first three powered blower settings drew 3.16, 6.30 and
  9.43 A at their simulated bus voltages. Leaving full cool rejected
  recirculation. Selecting blower off stopped cooling. The final
  control readings matched the starting readings.

### Heat and alternate static on T

Six [level flights](../../tools/sr20g6/altitude_cabin.py) paired
ram air with full heat and the blower at 3, routing air to the
panel, feet and windshield. Each setting was checked at 3,150 lb
forward and aft and 2,600 lb forward. A/C and recirculation were
off. Of 4,109 records, 3,284 fell in the comparison phases.
Their phase medians cover 111.63–112.43 KCAS at 3,577–3,610 ft
density altitude. Each run selected the alternate twice between
three primary holds. The three barometers stayed at 29.921 inHg. The analysis
uses indicated altitude less pressure altitude, with the adjacent
primary holds averaged for each step.

| Change in feet | Pilot | Copilot | Standby |
| --- | ---: | ---: | ---: |
| Alternate minus primary, all 12 | +50.61 to +50.93 | −0.03 to +0.04 | −0.03 to +0.04 |
| Heated minus ram step, six pairs | −0.17 to +0.06 | −0.04 to +0.02 | −0.04 to +0.02 |
| Conditional reference, four heated heavy steps | +102.39 to +102.94 | No comparison | +97.03 to +97.28 |

The [POH tables on 5-13 through 5-16](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=159)
specify 3,150 lb on the normal source. Exclude the light flights
from this chart comparison. The heat setting meets the control
condition but cannot establish the cabin pressure or actual air
distribution. The change of less than 0.18 ft between settings
does not explain the indication error in this simulation.

The [standby description on 7-21](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=215)
explains the difference in position error. To test the effect of
changing only Field's standby display, subtract the standby chart
entry from the measured pilot-minus-standby difference in each
settled hold. This is a calculation on saved samples.

| Heated heavy holds | Current pilot minus standby | Chart difference | With only the standby entry added |
| --- | ---: | ---: | ---: |
| Six normal | 0.00 ft | +6.80 to +7.11 ft | +6.80 to +7.11 ft |
| Four alternate | +50.64 to +50.75 ft | +12.32 to +12.48 ft | −39.71 to −39.44 ft |

A standby-only change would reverse the ordering on alternate
and increase the absolute disagreement from about 38 to 52 ft.
Keep both instruments on their native pressure inputs. The
[SDK writability check](https://developer.x-plane.com/sdk/XPLMCanWriteDataRef/)
does not establish control of a simulator-updated instrument.
The installed interface provided an airspeed override, but a
corresponding shared static-pressure calibration was not found.
Do not drive the barometers to compensate. The alternate altitude
and VSI response remain outside the study scope.

### Blockage and restoration on T

The six additional climb and descent runs compared two controls,
two primary blockages and two returns to the blocked source before
repair. Among 4,400 retained readings, Field held IAS on 3,226
and yielded on 1,174. The largest difference from the airspeed
lookup while held was 0.0032 kt, rounded up. There were 766
readings with alternate selected and the primary still blocked.
At the four repairs on alternate, the difference between the
before and after median IAS was under 0.005 kt.

The matched final bands differed by at most 1.15 ft and 0.004 KCAS
in the control and single-blockage comparison. With primary
reselected during a blockage, altitude moved +61.8 and −58.6 ft
but the pilot altimeter moved only +0.12 and −0.13 ft. The pilot
VSI read zero while the right side showed +373 and −352 ft/min.
On the next selection of alternate the VSIs agreed at +375 and
−351 ft/min. This verifies the direction of recovery. The
indication during the switch and the steady source offsets still
require separate calibration.

All 14 commands on the T package returned zero. Eleven cockpit
capture hashes matched. The startup observation covered 65 readings
through 6.30 s with no conflict. The simulator exited cleanly,
restoration passed and both protected installations matched their
preflight inventories. Minimum commit headroom was 31.17 GiB and
minimum free physical memory was 25.85 GiB. The local session
index SHA-256 was
`d4e27912d463e8e90ab3897f7c27c5be050659819216ef64735049b56ce6c1e1`.

## Measuring native takeoff and go-around guidance on K

The [selection test](validation-1.38.md#testing-the-power-lever-toga-switch)
was repeated with seven extra seconds before scoring. The two
original three-second ground records and the failed airborne
connection remain in the earlier session. The replacement session
completed 13 commands including four cruise setups. Six observations
used the aircraft as installed and three tested deliberate inputs at
rest. In each observation the director was active with the servos off
and the roll command at zero. The two airborne cases starting with
servos engaged both disconnected. A NOSE adjustment left vertical
TO/GA for pitch hold in all six unmodified cases.

| K, no test input after selection | Runs | Pitch setting | End-window bar pitch | PFD estimate | ALTS |
| --- | ---: | ---: | ---: | ---: | --- |
| Ground, 2,822 ft below selection | 2 | 13° | 9.37° | 9.44° | Neither |
| Air, 1,000 ft below selection | 2 | 10° | 9.66–9.78° | 9.73–9.79° | Both |
| Air, 200 ft below selection | 2 | 10° | 9.69–9.77° | 9.73–9.79° | Both |

The pitch setting and the displayed command can differ. The
[native PFD check](../../tools/sr20g6/director_pixels.py) fits
the magenta wings to six to eight white pitch marks in each
1,296 × 759 capture. It uses aircraft attitude to identify the
ladder region. It does not derive the measured pitch from the
simulator's bar value. The largest difference from the simultaneous
director reading in all nine images was 0.091°. The ground screen
read GA on each side of FD. The [Perspective+ ground example](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=432)
shows TO.

| Separate K ground experiment | Pitch setting | Bar pitch | PFD estimate | ALTS |
| --- | ---: | ---: | ---: | --- |
| Pitch only | 7° | 7.00° | 7.05° | No |
| Altitude arm only | 13° | 8.98° | 9.03° | Yes |
| Both | 7° | 7.00° | 7.05° | Yes |

The experiments restored the original 13° setting after disconnect.
These are feasibility checks. Only the last row showed both the
reference pitch and altitude arm. No parked test establishes the
effect on a moving aircraft.

## Compiled checks for V

From T, six Rust files changed, including the new
[director module](../../plugins/sr20g6-field/src/instruments/toga.rs)
and the [installation curve](../../crates/sr20g6-core/src/installation.rs).
The frozen takeoff, landing, maneuver, performance and matrix review
scripts were unchanged. Formatting and Clippy passed. The release
build passed 319 routine tests, the separate ten-million-step electrical
sweep and 169 compiled host scenarios. The sweep needed at most
41 iterations. The host cases include pause, replay, aircraft change,
disable, re-enable and another writer taking over the target.

The first dependency check incorrectly looked for the altitude-arm
command among datarefs and stopped before testing. The corrected
[contract runner](../../tools/sr20g6/tests/contract.py) now checks
each exact identifier against the two installed catalogs. It found
216 datarefs and seven commands. All 12 contract scripts passed on
the same binary and again after the reproducible build. The original
failure remains recorded. See the [hash table](validation-1.38.md#reference-build)
for the V binary. No simulator result is inferred from a host pass.

## Moving flight-director observations on K

Both [test flights](validation-1.38.md#moving-flight-director-checks-on-k-and-v)
finished on K with a normal clock, the director uncoupled, no
servo engagement, both TO/GA axes active and a zero roll command.
The pilot followed its airspeed and attitude program independently.
The mode review excluded the first 0.65 s after preselection. The
altitude selector and pilot controls were restored and the flight
was paused after each exercise.

| Observation | Caldwell departure | Go-around |
| --- | ---: | ---: |
| Selected altitude | 3,000 ft | 9,000 ft |
| TO/GA samples after initial interval | 534 | 331 |
| Selected pitch | 13° | 10° |
| ALTS | Off | Armed |
| Median pitch bar after liftoff or clean command | 13° | 10° |
| Pitch setting after FD off | 13° | 10° |

At Caldwell, first wheel clearance came at 26.16 s and the 50 ft
crossing at 32.81 s. The pitch indication, which could reach only
about 9.4° while parked, reached 13° after rotation. The continuation
lasted 42.05 s. The pilot commanded retraction at about 110 ft,
kept at least 79.6 KIAS and stayed within 0.74° of wings level.
Near 353, 401 and 501 ft above the local terrain the aircraft was
at 95.7–96.1 KIAS and the airspeed bug still indicated 78 kt.
The mode remained TO/GA through the end of the climb. Neither
FLC nor a lateral mode had been armed. This flight cannot test
[the transition to armed modes](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=432).

The go-around began at 80.85 KIAS and 458 ft/min down. The
full-to-half command preceded the cleanup command at 8.95 s,
82.1 KIAS and 1,015 ft/min up. From eight seconds until the
32 s endpoint the bar stayed at 10°. The pilot ended at
97.2 KIAS and 909 ft/min up, flaps fully retracted. This result
checks the native indication during power and configuration
changes. It does not score this pilot against a missed approach.

## Complete handbook comparison on K

K completed the 31 original and 51 additional comparisons at normal
speed. Independent review of all 82 point files and 1,230 steady
readings found no missing points, unrequested settings or tolerance
misses. The table uses simulated minus reference and gives every
point equal weight. Power is compared in percentage points.

| Quantity | Points | Lowest | Mean | Mean absolute | RMS | Highest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cruise speed, KTAS | 51 | −1.403 | −0.006 | 0.644 | 0.769 | +1.808 |
| Cruise power, pp | 51 | −0.831 | +0.009 | 0.321 | 0.391 | +0.863 |
| Climb, ft/min | 31 | −1.03 | +25.41 | 25.54 | 31.36 | +65.73 |

On standard days the climb indication was high on 27 of 28 points,
by 25.64 ft/min on average. Fitting the recorded height instead
showed 26 high and a mean of +24.96. The largest change from using
height was 1.40 ft/min. At 2,600 lb clean the mean indication was
+45.76. At 3,150 lb clean it was +14.99. A satisfactory count of
individual points therefore coexists with a repeatable bias.

The largest overall climb error came at 10,000 ft, 2,600 lb clean
and ISA −15. In that case the fitted geometric rate was 65.11 ft/min
above the reference and the pressure-altitude slope was 92.75 above.
Keep the [two altitude measures](validation-1.38.md#testing-a-residual-installation-loss-in-climb)
separate outside standard conditions.

Reading the 82 tank changes directly gave a combined decrease
of 10.52084 kg. Accounting for individual quantity updates gave
10.52074 kg, while a continuous integration over the sample
timestamps gave 10.61503 kg. The largest absolute difference per
point after allowing for the discrete updates was 0.060%. The 51
cruise traces were also compared with independently selected recorder
windows. Treat logged indicated power and simulator shaft power as
different measurements.

## Installation and display checks on V

The uninstrumented V trial and its separate wheel-observer copy
share the [aircraft and plugin hashes](validation-1.38.md#reference-build).
The package check validated 203 payload files against 461 source
inputs. The only change to T's non-document payload is the compiled
plugin. The independent comparison against G required the specific
pair of installation curves and unchanged damper, airframe adapter,
brake and flap sources. The observer adds only the existing touchdown
probe. No probe is present on the ordinary V trial.

The cockpit audit read 277 manipulators. The installed package passed
733 project tests and 12 force-profile tests. The shared G1000
library passed 18 routine tests, three documentation examples and
four installed-font rendering tests. All 26 shared reference frames
were identical to the previous baseline including alpha.

Five optional Field rendering tests generated 42 raw BGRA frames.
All had the expected byte dimensions. The off standby was entirely
opaque black, as required. The compact strip and both backup strips
had identical pixels on the same engine inputs. The other 39 frames
were distinct. Visual checks included engine instruments, the
weight-and-balance graph and the standby in a bank. These synthetic
inputs do not verify a physical display or every screen transition.

## V engine sweep and small control inputs

At 6,000 ft the pilot ran five mixture positions at each of
five lever settings. The [engine sweep](../../tools/sr20g6/enginemap.py)
used the same order on K and V. Independent replay of each 251-row
trace reproduced all 25 four-reading averages from 3.5 seconds
after each change. These short holds measure the engine. The
aeroplane has too little time to reach a steady cruise speed.

On V the five full-lever readings ranged from 2,700.30 to
2,700.74 RPM and all others from 2,498.18 to 2,500.02 RPM.
The largest absolute differences from K were 0.07 RPM, 0.001
percentage points of power and 0.0002 US gal/h to the precision
shown. The two sweeps agree even where the simulated engine
has known [manifold-pressure limitations](#manifold-pressure-on-k).

The pilot then applied positive and negative inputs of 10% on
each axis. The six measured changes in surface angle matched K
exactly. Each input lasted between 0.24 and 0.30 s on V.
The tests restored the previous control settings. They measure
simulated deflections and cannot verify force or breakout on a
physical stick.

## Flight director on V

Two parked selections and four selections from level flight
repeated the [K comparison](#measuring-native-takeoff-and-go-around-guidance-on-k).
The test used the installed response to
TO/GA. All six selections reached the 7° pitch setting and indicated wings
level with the servos off. The autopilot disconnected in both
cases that began with it engaged.

| Condition at selection | Trials | Pitch from PFD | Time to stay within 0.25° of 7° | ALTS |
| --- | ---: | ---: | ---: | --- |
| Parked, 2,823 ft below selection | 2 | 7.05–7.06° | 3.92 s | Both |
| Airborne, 1,000 ft below selection | 2 | 7.09–7.11° | 3.36–3.41 s | Both |
| Airborne, 200 ft below selection | 2 | 7.06–7.08° | 3.35–3.39 s | Both |

Timing starts at the first sample with both TO/GA axes active.
The endpoint
uses the first sample *inside* the band that stays there through
the end of the selection. The longest gap was 0.078 s or less.
Each NOSE adjustment left vertical TO/GA for pitch hold and moved
the command to 7.5° for up or 6.5° for down. After release the
native target read 13° on the ground and 10° in flight.

The bar readback reached exactly 7° in all six settled windows.
Fitting the magenta wings against seven or eight ladder marks
gave a maximum absolute difference of 0.113°. The
[separate horizon fit](validation-1.38.md#checking-the-roll-cue-on-the-pfd)
used all 100 columns in every frame. The magenta wings were
within 0.15° of level relative to the visible horizon on V.
On K the largest difference across nine frames was 0.28°.
The aircraft was free to bank during the uncoupled checks.
Body bank at the four airborne V captures ranged from 7.13°
to 8.17°, while the drawn horizon indicated 5.80–6.72°.
Do not substitute body bank for the visible horizon.

The four annunciator regions matched across all six captures.
The parked indication now includes ALTS and still reads GA on
both sides of FD. The two airborne selections at a 200 ft margin
also showed ALTS, as on K. The [Garmin description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431)
specifies at least 400 ft at selection for automatic arming.
The trial leaves native airborne arming in place. Neither
the ground label nor the short-margin indication can be used
to verify that part of the Perspective+ sequence.

### Moving takeoff and go-around on V

The [moving checks](validation-1.38.md#moving-flight-director-checks-on-k-and-v)
used the same two independent pilots as K. They kept the servos
off. The pilot flew its own profile, with pitch often above the
indicated 7°. The measurements describe the cue. The flights do not
predict the performance of an aircraft flown exactly on the bars.

| Observation | Takeoff | Go-around |
| --- | ---: | ---: |
| Active samples | 968 | 332 |
| Target throughout | 7° | 7° |
| Time for bar to remain within 0.25° | 3.77 s | 4.33 s |
| Altitude arm | On | On |
| Roll command | 0° | 0° |
| Pitch target after director off | 13° | 10° |

At 3,150 lb, the departure pilot commanded flap retraction at
106 ft and climbed through 526 ft. At 350, 402 and 501 ft the
speed was 95.8–96.0 KIAS. The speed bug held its original
93 kt throughout, just as the other session retained its initial
78 kt. Both TO/GA axes stayed active. No lateral or vertical
climb mode had been armed for a transition.

The full-flap approach began the go-around at 80.86 KIAS
and 457 ft/min down. With half flaps indicated the pilot
requested the rest of the retraction at 9.09 s, 81.94 KIAS
and 998 ft/min up. It finished at 32.02 s, 97.24 KIAS
and 868 ft/min up with the flaps retracted. Both flights
showed a 7° pitch bar at every sample from eight seconds
after selection until release.

## Ground mode keys on K and V

Both [parked key tests](validation-1.38.md#separate-ground-flc-and-hdg-tests)
started with the director on, the servos off and both TO/GA axes
active. The parked pitch reference was 13° on K and 7° on V.
The first attempt on K produced a capture but failed its metadata
check. The scene loader had replaced the list of observation
channels with its own channels. The corrected pilot stores both
lists. The original rejection remains separate. The following
results use two new sessions, one per build.

| Key following TO/GA | Lateral indication | Vertical indication | Altitude capture |
| --- | --- | --- | --- |
| FLC, either build | Green GA | Green FLC, 62 kt | ALTS |
| HDG, K | Green HDG | Green GA, 13° target | Blank |
| HDG, V | Green HDG | Green GA, 7° target | ALTS |

In every case the selected mode became active immediately.
The heading or speed status on that axis changed from off to
captured and its TO/GA status changed from active to off. Neither
display showed an armed intermediate mode in the settled window.
In the FLC cases the speed bug changed from 128.67 kt on K
and 93 kt on V to 62 kt on both. This is an observed simulator
selection at rest. It persisted into the next parked scene.
Neither press engaged the servos. Both releases returned the
native ground pitch target to 13°.

The [Garmin example](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=432)
presupposes armed modes. The simulated keys did not produce that
state. Do not rely on an automatic FLC or HDG transition at
400 ft AGL in this installation. The aircraft plugin does not
queue a hidden later keypress.

## Approach and climb with electric trim on K

Six flights repeated the [G trim exercise](validation-1.38.md#go-arounds-using-the-trim-switch)
without hardware. The trim switch pilot file matched G exactly.
The supporting maneuver module had changed. Reconstructing the
original file and matching its recorded SHA-256 isolated the
differences to a separate low-altitude diagnostic and bank-reversal
options. The electric tests use the original rate inputs and fly
well above that altitude floor.

The first 2,600 lb aft recording had a 0.282 s simulator-time gap
during the last six seconds on final. The limit is 0.210 s.
Trim was unchanged at the gap. That observation remains rejected.
An unchanged repeat had a maximum gap of 0.106 s and passed.
The table counts the repeat once. The 2,600 lb mid and forward
presets duplicate a loading. The light aft preset uses ballast
and does not represent a typical occupied aircraft.

| Load | Approach / climb presses | Total command time, wall s | First settled climb, sim s | Initial loss, ft | Lowest rate after clean command, ft/min |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 aft | 9 / 2 | 2.12 | 3.51 | 12.88 | +54 |
| 3,150 mid | 11 / 2 | 1.63 | 3.51 | 13.12 | +55 |
| 3,150 forward | 7 / 3 | 1.28 | 4.44 | 13.21 | +51 |
| 2,600 aft | 9 / 2 | 2.16 | 3.69 | 13.06 | +323 |
| 2,600 mid | 9 / 3 | 2.04 | 5.04 | 13.37 | +334 |
| 2,600 forward | 9 / 3 | 2.03 | 5.19 | 13.37 | +334 |

All six passed the path checks and showed no secondary dip. The
climb times begin after the 40 s maneuver and identify the start
of six stable seconds. The pilot finished within 0.62% of the
center of the pitch axis. Aggregate commanded switch time fell
from 21.93 to 11.26 s. The median of the measurable rates went
from 0.05043 to 0.10310 trim units per simulator second. The
direction, power and travel checks apply to all 69 K presses.
Only six gave long enough samples to calculate a rate through
the Web API. They ranged from 0.09999 to 0.10691.

The rate check passed on **five of six** K flights. The heavy
mid-CG flight had no sustained pulse in the pilot trace. Keep
that score and the [separate frame measurement](validation-1.38.md#measuring-brief-trim-taps)
together. These measurements do not assess the force needed to
hold the stick or the feel of the rocker.

### Short trim taps observed every frame on K

The separate K copy repeated the 3,150 lb mid-CG flight. Its
remote trace again passed the go-around and reported no measurable
sustained press. The [frame observer](validation-1.38.md#measuring-brief-trim-taps)
recorded 18,078 callback pairs over 144.25 simulator seconds,
with no lost pairs or clock breaks. The maximum interval was
0.037 s. The observer recorded one loaded sample at initialization
with trim at the pilot's starting setting of +0.16. Current was
zero on the next frame.

All nine approach presses and three climb presses matched the
direction, time and endpoints of one continuous movement each.
The 224 moving frames had current throughout. The shortest
movement spanned 12 frames. Removing the first and last moving
samples on each pulse gave rates of 0.099989–0.100003 trim
units per simulator second, with a median of 0.099999. That
corresponds to 20.00 s for the full two units if held at the
same rate. This is a slope measurement. The [parked
test](#governor-handover-and-electric-trim-on-k) measured the
stops directly.

A sustained-pulse requirement on the slower pilot trace misses
the rate even on a flight where all the movements are long
enough to measure frame by frame. The observer resolves that
ambiguity for this repeat. It cannot recreate the missing
measurements on the first flight.

## Right main return at Newark on K

Flight 06 in `Runway138A` failed. On runway 11 at 3,150 lb and
standard temperature the first liftoff bracket was 1,717.57–1,722.00 ft,
at 74.80 KIAS. The distance errors of +1.97% and +2.03% cannot clear
the failure. The counter advanced twice. The external trace also
recorded a wheel back on the ground. Both following flights at the same
point had a single departure.

The [frame trace](../../tools/sr20g6/departure_log.py) showed the
right main loaded again at +78.87 and +86.04 ms. The flagged frames
covered 21.38 ms. Peak upward gear reaction was 7.98 N. The reference
point was still moving up. From first liftoff to peak deflection, the
right tire deflection increased 2.14 mm while the integrated strut
rate indicated 1.86 mm of extension. The channels describe different
motion. Their difference cannot establish a change in runway height.

### Reproducing the return before changing the damper

The [compiled replay](../../plugins/sr20g6-field/src/airframe/tests.rs)
starts with a right-leg speed of 45.04 mm/s from the preceding
external sample, above the 40 mm/s knee. Then it uses the six
loaded frames before first departure and the subsequent motion.
The coefficient from the previous callback acts on each frame. The
unchanged plugin code failed at row 15, the first returning frame.
On Y the same replay shows a single departure at the same row 7.
The earlier Caldwell and Newark tests also passed.

With the speed history initialized at the knee, the
[separate reader](../../tools/sr20g6/rebound_replay.py) estimates
the following on the recorded motion using the two-slope spring.

| Time after first clear, ms | Measured N | G ratio | G estimate N | Y ratio | Y estimate N |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 78.87 | 1.49 | 1.552 | 1.42 | 1.629 | 0 |
| 86.04 | 7.98 | 1.409 | 7.84 | 1.528 | 0 |

The [change](../../tools/sr20g6/airframe.md#slow-extension-in-138y)
keeps the tire travel limit at the knee during slow extension.
Higher speeds and compression retain the original expressions.
The Rust packages passed 321 tests, including the new return and
limit cases. The long electrical sweep passed separately. The
compiled binary passed 169 host scenarios and the 12 original
contract scripts. A thirteenth [contract](../../tools/sr20g6/tests/contract.py)
tests the installed coefficient and reversal independently on each
leg. With both tire deflections increasing by 2 mm, after 0.10 s
at 50 mm/s extension both V and Y gave 1.1158 times base damping.
At 20 mm/s V gave 1.0000 and Y gave 1.1448. The slower leg returned
to base on compression while the other still gave 1.0772. All 13
checks passed on each binary. Use `--prior-rebound` for V.

The histories matter. Starting this same window with zero stored speed
predicts two returns on G and one on Y. The earlier external sample
and the observed forces support the higher starting value on this
flight. On the 49 earlier 1.37G takeoffs, both starting values
predicted zero returns for both laws. The first predicted clearance
differed from the recorded frame on three flights with zero initial
speed and four with the higher value. The first predicted frame was
identical between G and Y at either setting on those 49 flights.
Keep all actual flags and counts. A fixed-motion estimate cannot show
how changing the coefficient would change the motion itself.

## Closing speed over surveyed pavement

Two surveys in `Survey138A` each sampled 1,449 locations. They agreed
within 2.2 mm. The centerline range over the first 4,000 ft measured
3.37 ft at Caldwell 22, 29.91 ft at Westchester 16 and 0.14 ft at
Newark 11. The overall grade at Westchester was −0.780%. A single
grade over the entire runway misses local changes in slope.

The [surface reader](../../tools/sr20g6/arrival_surface.py) uses
the frame observer’s first main contact, the corresponding external
position and local velocity. It applies the envelope check’s curvature
correction, projects velocity along and across the runway and adjusts
the sampled station by the clock offset. It estimates a centered
50 ft grade on each lane and interpolates to the aircraft’s lateral
position. The two outside lanes give the cross slope. Each slope times
its signed velocity adds to positive downward speed. The report also
shows the three lane estimates at 50 and 100 ft and the difference
using the unadjusted station. It leaves flights outside the survey
unestimated.

This estimates vertical closing speed at the airplane reference
point. Pitch and roll rates, wheel geometry and strut motion can give
a wheel a different speed. The surface estimate leaves the original
handling and load checks unchanged.

As a historical comparison only, the ten G landings on the same
Caldwell scenery give 140.4–228.4 ft/min after the curvature
correction. The pavement adjustment is −26.8 to −1.0 ft/min.
The three hot full-flap estimates give 178.5–182.4 ft/min toward
the surface. Over all ten flights, varying lane and window changes
the estimate by up to 16.5 ft/min and using the original sample
station by up to 2.4 ft/min. Those ranges describe sensitivity to the selected inputs.

## Further returns and the Z rate correction

K recorded three more failures in the alternating Newark and
Caldwell group. In total, **four of nine** normal-speed heavy
Newark ISA departures had a returning right main. All **15 of 15**
heavy Caldwell departures at 5 °C had a single departure. Keep
the separate Newark screen outside both totals.

| Flight on K | Return duration, ms | Peak vertical reaction on each return, N | Predicted returns on Y with the higher initial rate | Predicted on Z |
| --- | ---: | ---: | ---: | ---: |
| 06 | 21.38 | 7.98 | 0 | 0 |
| 47 | 6.84 and 36.71 | 26.82 and 34.97 | 2 | 0 |
| 53 | 7.14 | 7.96 | 0 | 0 |
| 55 | 21.91 and 43.27 | 11.80 and 20.78 | 2 | 0 |
| 60, accelerated screen | 6.84 and 22.09 | 12.86 and 20.97 | 2 | 0 |

On 47 the sampled tire compression still fell in the interval
immediately before the first return. Y relies on a rise in tire
compression for its extra response. The damper can only affect
the next frame. The compiled Y code failed both the 47 and 55
replays at frame 8 and passed 53. Consequently the planned Y flights
were superseded before launch. No runway result is claimed for Y.

[Z](../../tools/sr20g6/airframe.md#rebound-rate-history-in-138z)
retains more of the slowing rate when the relaxed compression is
small. It uses the two existing histories and the same timing and
coefficient limits. The four recorded normal cases now pass the
compiled tests at their original first clearance. The simulator
record for 60 arrived after Z compiled. Its fixed-motion check
also predicted zero returns. Replaying all five failed takeoffs
with the lower initial history gave the same Z return counts.
This selection of a simulator adjustment used the failed normal
cases. They are development data. Hold the pilot, flight-model
steps and aircraft file constant in the new flights.

The compiled Z package passed 325 Rust tests and the separate
long electrical run. All 169 host scenarios passed. The fourteenth
contract slowed both mains from 40 to 30 mm/s at fixed 5 and 20 mm
tire deflections. At 0.10 s V and Y gave a coefficient ratio of
1.2221 on both legs. Z gave 1.4441 and 1.2221, respectively. At
40 mm/s both legs returned to base. All 14 contracts passed on each
plugin. Use `--prior-rebound` for V, `--rebound-y` for Y and
`--rebound-z` for Z with the current contract reader. The
observer is unnecessary for these compiled tests.

## Complete runway comparison on K

`Runway138A` and `Runway138B` used the K aircraft with its separate
observer. [Pair the runs](../../tools/sr20g6/runway_repeat.py) by
the flight number, start, run order, pilot and exact trial files.
All 58 normal flights met the ground roll and 50 ft distance limits
of ±5% and ±7%. **51 of 58** passed the complete checks. Four of the
five separate 4× screens passed. The fifth, Newark flight 60, had
two right main returns. Screens do not enter the following counts.

| Runway and test | Passed | Roll error, % | Total error, % |
| --- | ---: | ---: | ---: |
| Caldwell 22 takeoff | 22/22 | −0.27 to +2.77 | +0.37 to +5.35 |
| Newark 11 takeoff | 10/14 | −0.21 to +2.79 | +0.93 to +5.38 |
| Morristown 23 takeoff | 4/4 | +0.50 to +3.49 | +0.74 to +5.08 |
| Teterboro 24 takeoff | 4/4 | +1.06 to +3.23 | +1.23 to +5.64 |
| Salt Lake City 16L takeoff | 1/4 | +2.17 to +3.73 | +1.43 to +3.33 |
| Caldwell 22 landing | 10/10 | −0.23 to +3.82 | −2.17 to +4.43 |

The range includes rejected flights. The four failed Newark
departures were 06, 47, 53 and 55. All 15 cold heavy Caldwell
departures passed. The ten landings yielded 1,081 frames with
peak loads of 1.4793–1.7873 g and no recorded bounce or skid.
The three 30 °C full-flap peaks were 1.70979, 1.68092 and 1.68661 g.
The mean rose from 1.6750 g on G to 1.6924 g on K. Mean peak
vertical gear reaction rose from 11,243 to 11,521 N. Mean downward
speed at contact in the observer frame rose from 181.6 to 182.8
ft/min. These three trials per build leave uncertainty about the
tails of the distribution.

### Extended wheel return at Salt Lake City

Flight 81 at 3,150 lb and standard temperature passed. The
2,600 lb departures 82 and 83 crossed 50 ft at 71.938 and
71.694 KIAS against the 75 KIAS target. Both missed the 3 kt
limit. The existing roll grade check returned +0.2412% and
+0.2056%, both above its 0.20% limit. Flight 83 also put the
left main back on the surface for 21.00 ms at 18.75 N.

On flight 84 at 3,150 lb, the selected 30 °C gave 29.31 °C and
4,233 ft pressure altitude. The first clear bracket at
2,864.0–2,869.5 ft gave 74.12 KIAS and a +2.17% roll error.
The first return lasted 0.135 s and reached 1,966 N. During
the next clear interval the highest sampled change in height
above ground from the release point was just 0.585 ft. Pitch
dropped from 5.24° to about 3.94° before contact. The second
return lasted 1.082 s and reached 3,258 N. Final departure was
at 3,255.0–3,260.8 ft and 77.46 KIAS. Using the middle of that
bracket would give +16.1% over the published roll. The official
comparison retains the failed first departure. The aircraft
crossed 50 ft at 4,248.7 ft and 78.74 KIAS.

The second return triggered the full one-second touchdown
observer at simulator time 52.506859 s. The 111 recorded frames
give 1.20390 g at +47.234 ms. The [impact reader](../../tools/sr20g6/touchdown_frames.py)
normally rejects impacts outside an approach. The runway and
surface reviews now keep a separate departure record only on
an identified runway start with a matching rejected flight,
agreement between the onboard counter and the trace, a loaded
main at the measured time, a subsequent departure and consistent
frame detail. The [departure review](../../tools/sr20g6/rebound_replay.py)
counts both windows and reports which one supplied the replay.
This extra event does not enter the ten landing results.

### Rotation and vertical motion

[Replay the rotation](../../tools/sr20g6/rotation_review.py) with
the original `takeoff.py` from the 1.38 flights. On K, the command
triples from all 46,945 updates on 48 normal departures agreed
with the later pilot and whole-knot cue. All three subsequent
stick readings agreed within 0.000001 after the 0.004 write
threshold. The replay separately reconstructs the original
flight score and recorder checks. It rejects a different script,
accelerated clock, missing controls or unlabelled pilot change.

The simulator reports velocity on a local tangent plane. During
the Salt Lake return, the aircraft was moving toward the origin
from roughly 33 km north. For each interval take the change in
`(x² + z²) / (2 × 6,371,000)` in metres divided by elapsed seconds
and add it to mean endpoint local vertical velocity. A separate
estimate uses the change in elevation. Use endpoints at least
0.10 s on either side of the first loaded network sample. Web
batch timing and differing velocity and position samples limit
agreement. Positive separation means moving away from the ground.

| Sample on K | Local m/s | Correction m/s | Sum m/s | From elevation m/s | Separation m/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Newark 06 return | +0.200 | −0.100 | +0.100 | +0.077 | +0.012 |
| Salt Lake 84 first return | +0.169 | −0.216 | −0.046 | −0.058 | +0.078 |
| Salt Lake 84 second return | +0.131 | −0.229 | −0.098 | −0.132 | −0.102 |

The inferred surface grade from the change in elevation minus
height above ground is about −0.33% over the first Salt Lake
interval and −0.07% over the second. Both vertical estimates
show descent at the second contact. Airplane motion, leg motion
and wheel loads must be kept distinct. The short interval
estimates at the reference point do not resolve individual bumps.

At Salt Lake the first clear sample on 84 was 2.47 seconds after
the cue against 1.96 seconds for Newark 06. The pilot blends
rotation into climb from 1.9 to 3.4 seconds after the cue. The
measured pitch fell from 5.24° at 2.76 seconds to 3.50° at 4.68
seconds at Salt Lake. The largest dip after first liftoff through
5.5 seconds on Newark 06 was 0.21°. Treat the time-based blend
as a hypothesis to test, with the original failures preserved.

## Newark return on Z and recovery time on U

Flight 08 in `Rebound138Z` failed after two clean flights at
the same point. The right main returned three times. The elapsed
intervals were 7.45, 7.00 and 14.89 ms. The measured peaks were
4.80, 16.70 and 0.85 N. The right tire went from 8.266 mm of
compression at the first zero to 10.144 mm at the second return.
The total deflection rate still indicated extension. The first
two flights cannot establish repeatability.

The [compiled test](../../plugins/sr20g6-field/src/airframe/tests.rs)
uses six loaded frames and checks 20 successive rows. The original
Z code reloaded the leg on row 8 with row numbering starting at
zero. [U](../../tools/sr20g6/airframe.md#recovery-time-on-each-main-in-138u)
uses the coefficient already applied on each leg when it computes
that leg's relaxation time. The same test then cleared on row 6
and stayed clear. A second test varied the interval from 6 to 50
ms with different histories on the two legs, then released both.
All 31 airframe tests passed.

With the same two strut motions as the Z contract test, the
compiled coefficients divided by their original settings were

| Trial | 5 mm at 0.10 s | 20 mm at 0.10 s | 5 mm at 0.40 s | 20 mm at 0.40 s |
| --- | ---: | ---: | ---: | ---: |
| V | 1.2221 | 1.2221 | 1.0656 | 1.0656 |
| Y | 1.2221 | 1.2221 | 1.0656 | 1.0656 |
| Z | 1.4441 | 1.2221 | 1.1313 | 1.0656 |
| U | 1.5024 | 1.2392 | 1.2021 | 1.0830 |

All 14 contract scenarios passed on each compiled plugin. U
also passed 327 Rust tests, the separate electrical sweep
and 169 host scenarios. The aircraft and pilots are unchanged.
The original failure was used in development.

### Historical replay before flying U

For a check across earlier models, [replay](../../tools/sr20g6/rebound_replay.py)
the 197 departures in `T137a` through `T137g`, `Impact137e`,
`Impact137eB` and `Impact137g`. Keep all recorded returns and
check the effect of initializing the rate history at zero and
at the knee. The recorded total was 12 returns. Under either
initial condition Z and U estimate three returns in three
windows. The first zero differs from the measurement in 18
windows with the lower seed and 22 with the higher one.
These windows sample different historical models. Their motion
is fixed for this calculation.

On the 49 K takeoffs away from Salt Lake City, including the five
screens, the recorder counted eight returns. With the higher seed
the G calculation reproduced eight returns on the same five
flights. Z and U estimated none. Both moved the first zero on
four of the 49 flights. Both still predicted a return in the
first window of Salt Lake 84. They missed the one on 83.
The second return on 84 occurred outside the replay window.
Do not infer a flight score from the replay.

## Complete runway comparison on Z

`Rebound138Z` and `Recheck138Z` completed the same 63 commands as
K. Both starts passed the parked governor check. All 46,497
command triples on the 48 normal takeoffs and the corresponding
stick readings passed the pilot replay. Z passed **54 of 58**
normal cases and all five separate screens. Again all 58 distance
pairs were inside ±5% and ±7% using the first departure. Keep
the Newark and elevated-field failures.

| Airport and exercise | Passed | Roll error, % | Total error, % |
| --- | ---: | ---: | ---: |
| Caldwell takeoff | 22/22 | −0.26 to +3.00 | +0.72 to +5.34 |
| Newark takeoff | 13/14 | −0.12 to +2.81 | +1.26 to +5.37 |
| Morristown takeoff | 4/4 | +0.67 to +3.36 | +1.08 to +5.07 |
| Teterboro takeoff | 4/4 | +0.84 to +2.96 | +1.54 to +5.62 |
| Salt Lake City takeoff | 1/4 | +2.21 to +3.68 | +1.56 to +3.78 |
| Caldwell landing | 10/10 | −0.04 to +3.75 | −2.20 to +4.45 |

* All 15 cold heavy Caldwell departures stayed clear. Of nine
  heavy standard-temperature Newark departures, flight 08 alone
  failed. The corresponding K flights failed on 06, 47, 53 and
  55. Neither group is large enough to estimate reliability.
* The ten arrivals supplied 1,083 frames, with peaks of
  1.4977–1.7765 g. The 30 °C full-flap peaks were 1.6852, 1.7056
  and 1.6964 g. The mean of 1.6957 g was 0.0207 g above G. Mean
  peak vertical reaction was 11,393 N and mean downward speed
  in the observer frame was 182.8 ft/min. There were no bounces
  or recorded skids. The mean difference in peak load over all
  ten paired arrivals against K was +0.0004 g, with individual
  differences from −0.0246 to +0.0247 g.
* Salt Lake 82 and 83 missed the same two checks as on K.
  Crossing speeds were 71.917 and 71.611 KIAS with grades
  of +0.2411% and +0.2054%. Neither flight had a wheel return.
* On 84, at 3,150 lb and a requested 30 °C, the first departure
  came at 2,867.7 ft and 74.05 KIAS. Returns lasted 0.133,
  0.014 and 1.273 seconds. The last one triggered 111 impact
  frames at 1.13277 g and 2,500 N. The maximum sampled height
  gain before this return was 0.555 ft. Estimated vertical
  motion was −0.133 m/s from corrected local velocity and
  −0.143 m/s from elevation. Final departure came at
  3,258.4–3,262.4 ft and 77.32 KIAS. Both K and Z had
  substantial settling here. A change on the scale of the
  last millimetres of strut extension is insufficient.

Compared with K, Z also changes the propeller installation loss.
Integrating the extra loss over the measured Z path of flight 84
gives the energy equivalent of 0.68 ft of height to first
departure and another 3.14 ft to 50 ft. On the low fields the
largest corresponding values were 0.05 ft and 2.35 ft. This
calculation does not predict the path on the original curve.
Compare V with Z to hold the installation model constant.

## Runway distance policy

The simulator's current acceptance limit is **±10% on each distance**.
Use the magnitude of the unrounded error relative to the interpolated
handbook value. Include the endpoints. Each of the following must
pass independently.

| Measurement | Takeoff | Maximum-braking landing |
| --- | --- | --- |
| Ground roll | First departure, ±10% | Touchdown to stop, ±10% on the external and onboard measurements |
| Total | Start to 50 ft, ±10% | From 50 ft to stop, ±10% |

These are project tolerances. They do not change the POH tables or
provide real-world margins. The
[shared limits](../../tools/sr20g6/runway_limits.py) apply during
capture and to [replay](../../tools/sr20g6/runway_gate.py). Replay
checks the original external score and recorder result against the
limits saved at capture, then records the current score separately.
Only the two verified scoring edits are equivalent for pilot identity.
They preserve every control command. The [tests](../../tools/sr20g6/tests/test_runway_limits.py)
reverse those edits and compare the original file hashes.

Rescoring retained the old 5% roll and 7% total results for comparison.
These are maximum absolute errors in percent. All 170 ordinary flights
were inside both sets of distance limits. Every independent rejection
remains. Screens and pilot variations are excluded.

| Build | Takeoffs | Worst roll / total | Landings | Worst external roll / onboard roll / total | Complete passes, old and new |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.37G | 44 | 3.37 / 5.62 | 10 | 3.67 / 4.14 / 4.60 | 54/54 |
| 1.38K | 48 | 3.73 / 5.64 | 10 | 3.82 / 4.02 / 4.43 | 51/58 |
| 1.38Z | 48 | 3.68 / 5.62 | 10 | 3.75 / 3.75 / 4.45 | 54/58 |

G did not include the four elevated departures. Retain the measured
error, first and final liftoff, speed checks, all wheel returns,
slope, touchdown loads, braking, configuration and sampling gates.
A different pilot, surface, load or speed remains a separate trial.
Earlier sections give the limits in effect at capture.

Four earlier landing records illustrate how the verdicts split. This
check replays the individual traces with the ordinary brake schedule.
It cannot certify an older aircraft or supply missing impact evidence.

* The half-flap ISA arrival in P134d was 5.08% short. The onboard
  roll in the 30 °C full-flap arrival in S136b was 5.22% long. Both
  now pass the individual checks available in those records.
* The full-flap hot arrival in P134b still fails the brake coefficient
  check. The cold half-flap arrival in C136h still fails the skid
  check even though its +6.59% onboard roll is within the new limit.

## Pilot sensitivity on Z

Twenty separate departures on the Z observer included four controls
and sixteen pilot changes. Offline review reproduced 25,019 pilot
commands and each flight-loop departure count. Six of the twenty
distance pairs fell outside the previous criteria. All twenty fit
±10%. None add to the normal series.

At 3,150 lb and 30 °C on the original Salt Lake 16L pavement the
direct comparison was as follows. A return is any new wheel support
after the first departure, including a short return missed by the
network samples. The pitch column gives the pilot's initial climb
reference.

| Cue, KIAS | Pitch, deg | Rolls, ft | Wheel returns per run | Speed at 50 ft, KIAS |
| ---: | ---: | ---: | ---: | ---: |
| 71 | 6.0 | 2,870 / 2,867 | 2 / 2 | 78.58 / 78.59 |
| 71 | 7.3 | 2,866 / 2,867 | 1 / 1 | 77.32 / 77.33 |
| 72 | 6.0 | 2,948 / 2,946 | 0 / 0 | 78.21 / 78.22 |
| 71.5 | 6.0 | 2,924 / 2,920 | 0 / 0 | 78.48 / 78.50 |
| 71 | 6.5 | 2,868 | 5 | 78.22 |
| 71.5 | 6.5 | 2,925 | 0 | 77.93 |

The last returns with the unchanged pilot lasted 1.269 and 1.286 s.
Increasing the climb reference to 7.3° reduced them to 0.140 and
0.125 s and missed the 78 KIAS lower bound twice. The 71.5 KIAS
cue alone avoided returns on both attempts. It left less than
0.51 kt to that bound. These trials isolate a sensitivity of the
simulated rotation. They do not establish an appropriate cue for
a real aircraft or a universal correction to the flight model.

At 2,600 lb on 16L, a 7.8° reference gave 72.18 KIAS hot and
72.43 KIAS at ISA. Both slopes exceeded 0.2%. The hot departure also
had a 27 ms return. On Caldwell 22 at 22 °C, the eight combinations
of weight, a two-knot cue delay and a two-degree lower reference
each gave one departure. With the original reference the delay cut
the 3,150 lb median pitch rise at two seconds from 6.65° to 3.60°.
At five seconds it rose slightly from 8.61° to 8.82°. At 2,600 lb
the same delay changed it from 6.52° to 2.78° at two seconds and
from 12.41° to 12.25° at five seconds. These values use the same
sampling offsets and reference as the [rotation comparison](recorded-1.38.md).
Moving a single cue does not explain the later pitch difference.

## Elevated pavement survey

The parked U test used a dedicated surface probe and two sweeps
of 1,449 points each. The largest repeat difference was 0.0026 m.
At each runway, combine three lanes with starts at 0, 50, 100,
150 and 200 ft and possible rolls of 1,200 to 3,300 ft every
25 ft. That gives 1,275 intervals per runway. Compare the largest
absolute mean grade with 0.2%, then rank by the worst local
100 ft grade. These measurements use the loaded simulator scenery.

| Runway | Mean grade range, % | Local grade range, % |
| --- | ---: | ---: |
| 16L | −0.0291 to +0.2753 | −0.6355 to +0.1145 |
| 16R | −0.0020 to +0.1407 | −0.5312 to +0.6480 |
| 17 | −0.0073 to +0.0063 | −0.1070 to +0.1594 |

Runway 17 ranked first before any test departure there. The
[alternate comparison](../../tools/sr20g6/elevated_runway.py)
uses four standard pilot inputs in the same order and at the same
requested weights, weather and pressure as the 16L departures. It
gets a separate session. Ordinary replay rejects an alternate start.
Preserve all 16L results.

## Separating aircraft rise from pavement grade

The takeoff check uses the change in simulator aircraft elevation
from release to the last sample on the ground side of the first
departure bracket. The airplane can already be rising at that point.
For a separate [offline check](../../tools/sr20g6/departure_surface.py),
subtract the simultaneous change in height above ground, then divide
by the same distance. Constant offsets cancel. Compare with the
centerline probe. Retain the airplane-based 0.2% criterion for
compatibility with the entire captured series.

Use the measured parked offset of 76.39 ft from the 16L threshold.
Project the release-relative displacement onto the runway axes.
Estimate the change in the mesh from the same station in each
of the three lanes. Repeat with the assumed start shifted 25 ft
each way. This tests sensitivity to alignment. It cannot establish
the exact contact position of either main wheel. Across 20 flights
on K and Z, the projected positions were inside the surveyed
width and the largest absolute difference between the surface
estimates at the nominal station was 0.00214 percentage points.

| 16L on Z | Captured grade | Surface from flight | Probe center | Probe range |
| --- | ---: | ---: | ---: | ---: |
| 3,150 lb ISA | +0.1009% | +0.0857% | +0.0860% | +0.0803 to +0.0942% |
| 2,600 lb ISA | +0.2411% | +0.2211% | +0.2193% | +0.2167 to +0.2214% |
| 2,600 lb hot | +0.2054% | +0.1858% | +0.1862% | +0.1832 to +0.1898% |
| 3,150 lb hot | +0.0144% | +0.0022% | +0.0041% | +0.0000 to +0.0110% |

The light ISA roll crossed a genuine uphill section. The light
hot run exceeded the captured limit because the airplane rose
during rotation. Its low speed at 50 ft remains a separate miss.
On the heavy hot departure, the centerline grade fell downhill
at 0.468% over the 100 ft before the roll endpoint and 0.152%
over the next 100 ft. On the two 71.5 KIAS pilot trials, the latter
section descended at 0.019% and 0.012%. The cue moved liftoff to
a different part of the grade transition as well as changing the
airplane's speed and attitude. Compare the same pilot on runway 17
before assigning a cause.

## Complete runway comparison on U

The observed U trial used the unchanged aircraft file, the V
installation loss and Z rebound history with [per-leg recovery](../../tools/sr20g6/airframe.md#recovery-time-on-each-main-in-138u).
The two runway sessions verified both overrides at rest before
dispatch. All 47,082 pilot command triples on 48 ordinary
departures reproduced. The two sides of the comparison used the
same requests and pilot settings. The new [10% policy](#runway-distance-policy)
changed no individual distance verdict on U.

**55 of 58 normal flights passed.** Five separate accelerated checks
passed. The full normal results include every repeat. None of the
44 lower-elevation departures had a return in the onboard counters
or in the independent departure windows.

| Field | Normal passes | Worst absolute roll error | Worst absolute total error |
| --- | ---: | ---: | ---: |
| Caldwell, departures | 22/22 | 2.84% | 5.31% |
| Caldwell, arrivals | 10/10 | 3.85% | 4.47% |
| Newark | 14/14 | 2.86% | 5.38% |
| Morristown | 4/4 | 3.47% | 5.08% |
| Teterboro | 4/4 | 3.02% | 5.63% |
| Salt Lake 16L | 1/4 | 3.56% | 3.73% |

The 15 cold 3,150 lb Caldwell runs lifted off in 1,611.4–1,616.7 ft.
The nine 3,150 lb ISA Newark runs lifted off in 1,712.1–1,731.7 ft.
At Newark, four of the nine flights on K had wheel returns,
compared with one on Z and none on U. The full U set includes no skipped or replaced
Newark departure. These nine repetitions cannot rule out a rare
failure. Keep the independent replay and observation separate.

The light 16L trials crossed 50 ft at 71.909 and 71.606 KIAS.
The lower bound was 72 KIAS. The measured slopes were +0.2410%
and +0.2055%, including rotation. The independent centerline
estimates were +0.2193% and +0.1862%. Both flights remain rejected.

On the heavy hot 16L departure the first lift came at 2,868.2 ft
and 74.07 KIAS. Four returns lasted 133, 14, 1,254 and 7 ms. The
long one triggered 113 touchdown frames at 1.14229 g and 2,614 N.
The maximum sampled height gain before it was 0.548 ft. Motion
from corrected local velocity was −0.110 m/s and from elevation
−0.136 m/s. The final 3,257.4–3,261.3 ft bracket would be +16.16%
at its midpoint. The first departure and the contact failure both
remain visible. The aircraft crossed 50 ft at 4,276.8 ft and
78.59 KIAS.

### Hot landing load on U

None of the ten arrivals lost support on both main wheels at once
after first contact. They supplied 1,079 frames. The
largest independent peak was 1.7717 g and the largest onboard roll
error was 4.074%. No braking skid was recorded. At 30 °C and full
flap the three arrivals peaked at 1.70843, 1.69804 and 1.68643 g.
The table averages three flights per build. Time-weighted quantities
start on the first observed main contact. Compare [the same time
windows](../../tools/sr20g6/landing.md#contact-load-over-time) on every build.

| Build | Peak, g | Pre-contact descent, ft/min | Peak gear reaction, N | Mean to 100 ms, g | Mean to 250 ms, g | Gear impulse to 250 ms, N·s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G | 1.6750 | 181.60 | 11,243 | 1.5663 | 1.3603 | 1,638 |
| K | 1.6924 | 182.78 | 11,521 | 1.5760 | 1.3594 | 1,634 |
| Z | 1.6957 | 182.76 | 11,393 | 1.5661 | 1.3590 | 1,630 |
| U | 1.6976 | 182.97 | 11,345 | 1.5830 | 1.3635 | 1,650 |

Compared with G, the U mean peak rose by 0.0226 g. The difference
in mean load through 250 ms was +0.0032 g. Holding each sample
at either adjacent reading changed individual 250 ms means by
up to 0.0121 g across these twelve arrivals. Their sink rates
also varied. The smaller sustained difference cannot resolve a
damper effect. The independent peak limit stays at 2.2 g.

## Matching the original pilot on runway 17

All four takeoffs repeated the standard schedule on the same
monitored U build. The only request changes were the runway and
its weather coordinates. The independent review reproduced 5,180
command triples, matched all four simulator starts and verified
every counter increment. All eight distance errors were inside
the original and current limits. Keep the four flights outside
the normal report.

| Load and day | Lift, KIAS | 50 ft, KIAS | Grade in capture | Roll error | Total error | Returns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 lb ISA | 74.17 | 78.69 | +0.0148% | +2.28% | +4.15% | 0 |
| 2,600 lb ISA | 68.04 | 71.92 | +0.0206% | +2.28% | +2.50% | 0 |
| 2,600 lb hot | 67.85 | 71.56 | +0.0169% | +1.00% | +1.22% | 0 |
| 3,150 lb hot | 73.90 | 78.72 | +0.0124% | +1.82% | +5.29% | 3 |

The probe estimates of mean grade were all within ±0.004%.
The two light departures still missed the 72 KIAS lower bound.
The heavy hot departure lost 2.18° of pitch from an earlier
peak, compared with 1.80° on 16L. The first lift at 2,856.6 ft
was followed by 57, 963 and 320 ms of contact. The long return
triggered 111 observer frames at 1.22853 g and 3,582 N. Final
departure came between 3,325.4 and 3,329.3 ft. Thus the grade
change on 16L is unnecessary for either the hot return or the
light speed miss to occur.

For a diagnostic follow-up retain the same pitch controller,
force model and loading. [Preselect the inputs](../../tools/sr20g6/rotation_trial.py)
by weight. Use a 72 KIAS cue and 6° reference at 3,150 lb, and
64 KIAS and 7.6° at 2,600 lb. Use those settings on both Salt
Lake runways and in the lower-elevation checks. Include two
heavy hot attempts per Salt Lake runway. Reproduce the full
ordered set before interpreting it. The standard pilot stays
unchanged.

## Full-flap handling and approach height on K

Keep these 15 sensitivity landings separate from the ten scheduled
distance flights. The [handling review](../../tools/sr20g6/landing_envelope.py)
reproduced the controls, loading and weather checks and found
**zero of 15 clear of all flags**. Fourteen failed only the
all-contact tire check. Westchester also failed the approach,
touchdown and independent load and sink checks. Neither main
wheel left the surface again after its own first contact.

All 43 flagged tire readings came from a loaded wheel, from
14 ms before to 104 ms after the first main contact timestamp.
The network read can straddle the independent frame. Groundspeed
ranged from 28.95 to 33.61 m/s and tire tread speeds from 3.53
to 29.42 m/s. Forty-one flags occurred with at most 1% pedal.
The two exceptions were in crosswinds, at 58 and 63 ms, with
2.80% and 2.63% peak pedal respectively. The automatic pilot
can command differential steering immediately. Both the sampled
and onboard skid peaks under braking were zero on all 15 arrivals.
The timing is consistent with wheel spin-up. It does not justify
discarding those readings.

| Calm setup, ISA, 3,150 lb mid CG | Initial reference, ft | Surveyed threshold, ft | Height at threshold, ft | Station at 50 ft, ft | Path at 50 ft | Descent, ft/min | Peak, g |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Caldwell 22 | 173.70 | 173.89 | 49.73 | −5.08 | −3.08° | 210.07 | 1.70 |
| Newark 11 | 6.40 | 6.59 | 49.59 | −7.65 | −3.08° | 167.88 | 1.68 |
| Westchester 16 | 437.00 | 419.91 | 65.59 | +211.00 | −4.34° | 354.89 | 2.25 |

At Westchester, 397 ft before the threshold the pilot targeted
−3.00°. Its height estimate was 70.78 ft and the simulator read
89.43 ft above the surface. It began blending in the latter value
350 ft before the runway and commanded −4.01° just before the
threshold. At the first main contact the independent load reached
2.253 g. The local downhill pavement reduced the estimated
closing rate by 47.77 ft/min to 307.11 ft/min. This estimate does
not replace the sink-rate test. Repeat twice using the surveyed
419.91 ft as the reference on each build. Change only the approach
seed and corresponding initial altitude. Leave the weather, timing,
alignment, contact gates and original attempts intact.

Across the other fourteen flights the independent peaks ranged
from 1.483 to 1.872 g and corrected descent from 105.25 to
242.34 ft/min. The two 8 kt crosswind requests produced +5.47 and
−5.47 kt at contact. Drift was −2.03 and +3.33 ft/s respectively.
Both contacts were outside the lateral survey coverage, so there
is no local pavement estimate for either one.

At 22 °C, the normal gross-weight full-flap flight lost 9.37°
of pitch from 64 to 56 KIAS. Both additional 3,150 lb positions
lost 9.08–9.32°. All three 2,600 lb positions lost 6.16–6.58°.
These are medians over 25 one-second sampling alignments per flight.
The extra five landings remain flagged. The intervals can span
both flare and rollout. Their sensitivity to weight and smaller
variation with CG motivate a separate post-contact stick test.

## Reconstructing the damper state before liftoff

The raw wheel log starts six frames before liftoff. The U model
retains an extension rate and compression history. Initializing
these at the first logged frame loses information about the roll.
The [offline comparison](../../tools/sr20g6/rebound_history.py)
joins both main wheels' deflections and rates to the slower
takeoff trace at the observer's printed precision. It uses up to
2.2 s of prior motion. No observed load enters the damping law.
Count a prediction only if the recorded interval brackets a
loaded start and an unloaded finish. An open interval gives no
pass or failure prediction.

The first set used 246 departures. These comprise 49 from G,
53 each from K, Z and U, the 20 additional Z departures,
the four original U departures on 17 and the first 14 changed-pilot
departures on U. The set includes screens and rejected attempts.
Each window had seven to nine matching samples. The largest
within-flight spread of clock offsets was 28.864 ms.

On the 71 U flights, reconstructing history at the median offset
reduced the average of the per-flight mean absolute wheel-load errors
from 2.54 N to 0.31 N. The worst single error fell from 281 to
135 N. First unloading matched the recorded frame on 66 flights,
up from 60. The replay identified all five flights with at least
one return in the first window. It also predicted a return on the
light ISA 16L flight when the aircraft recorded none. Keep the
observer and full-run counter authoritative. A half-second window
cannot capture the complete extended returns.

Two alternative curves were evaluated offline. One doubled the
travel increment during extension. The second also retained speed
above 40 mm/s up to 120 mm/s, with the nominal relaxation time.
It added 1.5 times the retained excess over the current rate,
divided by the larger of extension speed and 40 mm/s. Both kept
the existing coefficient cap. These are sensitivity tests without
measured gear data.

| Curve | Prior motion | Open windows | Bracketed windows with returns | New returns on previously clear windows |
| --- | --- | ---: | ---: | ---: |
| U | None | 0 | 13 | 1 |
| U | Median alignment | 0 | 15 | 1 |
| Double travel term | None | 0 | 11 | 0 |
| Double travel term | Median alignment | 4 | 12 | 0 |
| Travel and higher rates | None | 0 | 8 | 0 |
| Travel and higher rates | Median alignment | 97 | 11 | 2 |

An empty history made both alternatives look better. With history,
the second alternative lost a bracket on 97–101 flights across the
three clock alignments. The first lost four at every alignment.
Neither qualifies for installation. Keep the raw U damper and
all of its original failures for the next comparison.

### Checking the second session independently

No captured takeoff was shared between the 246 earlier runs and
the next 14. Both groups used the same review code. In the new
session the reconstructed U law placed the first zero-load frame
correctly in all 14 windows at all three alignments. It reproduced
the single 6.38 ms return on the right wheel. The worst single
error fell from 153.92 to 18.11 N and mean error from 0.27
to 0.06 N at the median alignment. Both alternate curves missed
that return. The raw observer measured 2.126 N for one frame.
A fitted wheel-load estimate cannot resolve that event reliably.

## Two repeated rotation series on U

Each [diagnostic series](../../tools/sr20g6/takeoff.md#repeated-rotation-sensitivity-tests)
used the same order and the preselected inputs by weight. The
independent review reproduced 35,141 control command triples from
28 distinct traces. Each attempt had its own runway start, wheel
counter check and replay. There were no changes to the aircraft,
propeller settings, normal pilot or handbook targets.

All 28 takeoffs met both distance and both speed criteria. The
complete checks cleared **10/14 and 12/14**. Each series contained
three departures outside the former distance limits. In total,
two heavy hot 16L departures and two light cold Caldwell departures
now clear all checks. The other two, at light weight on 16L at ISA,
still fail the grade limit. None of these attempts can replace a
flight in the normal 55/58 result.

| Field and runway | lb | Day | Clear | Returns | 50 ft, KIAS | Roll error | Total error |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Salt Lake 16L | 3,150 | Hot | 3/4 | 1 | 78.22–78.23 | +4.95 to +5.07% | +3.11 to +3.19% |
| Salt Lake 17 | 3,150 | Hot | 3/4 | 1 | 78.21–78.24 | +3.86 to +4.04% | +4.52 to +4.59% |
| Salt Lake 16L | 3,150 | ISA | 2/2 | 0 | 78.44 | +4.64 to +4.71% | +2.33 to +2.36% |
| Salt Lake 17 | 3,150 | ISA | 2/2 | 0 | 78.48 | +4.74 to +4.75% | +3.45 to +3.48% |
| Salt Lake 16L | 2,600 | ISA | 0/2 | 0 | 72.59 | +5.24 to +5.26% | +5.28% |
| Salt Lake 17 | 2,600 | ISA | 2/2 | 0 | 72.56 | +3.18 to +3.24% | +4.42 to +4.44% |
| Salt Lake 16L | 2,600 | Hot | 0/2 | 2 | 72.22 | +3.75 to +3.92% | +3.32% |
| Salt Lake 17 | 2,600 | Hot | 2/2 | 0 | 72.20–72.21 | +3.86 to +4.03% | +3.30 to +3.32% |
| Newark 11 | 3,150 | ISA | 2/2 | 0 | 79.64–79.65 | +3.98 to +4.15% | +1.68 to +1.70% |
| Caldwell 22 | 3,150 | 5 °C | 2/2 | 0 | 79.94 | +3.53 to +3.61% | +1.65% |
| Caldwell 22 | 2,600 | 5 °C | 2/2 | 0 | 73.96 | +6.23 to +6.36% | +7.37 to +7.39% |
| Caldwell 22 | 2,600 | Hot | 2/2 | 0 | 73.45 | +3.89 to +4.22% | +4.38 to +4.39% |

Hot means a 30 °C request. Results use unrounded values. The
heavy hot departures had pitch drops of 0.96–1.04° with this cue.
They still included a 151.70 ms return on 17 and a 12.88 ms
return on 16L. Both occurred in the first session. The two
light hot departures on 16L included right-main returns lasting
39.28 and 6.38 ms. Only one of the four returns appeared as a full
loss and resumption of support in the network samples.

All four light 16L starts exceeded the recorded 0.2% grade
criterion. The ISA surface estimates were +0.2163 to +0.2165%.
Hot surface estimates were +0.1846 to +0.1851%, with additional
aircraft rise bringing the recorded grade to +0.2025 to +0.2027%.
Keep the recorded failures. The light departures on 17 had no
returns and passed the speed checks, with as little as 0.20 kt
margin. The different pitch and timing inputs do not establish
a general remedy or an operating technique.

## Repeating Westchester and changing the rollout pilot on K

### Surveyed threshold at Westchester

The only change in the two Westchester starts was the initial
altitude corresponding to 419.91 ft instead of 437 ft. The
threshold heights were 49.802 and 49.801 ft, with a 50 ft
flight path of −3.115° and −3.116°. Both stabilized finals
cleared the original crossing criteria. Main contact occurred
1,888.6 and 1,887.7 ft down the runway, about 237 ft earlier
than on the original approach.

| Westchester 16 | Independent descent, ft/min | Estimated closing rate, ft/min | Peak g |
| --- | ---: | ---: | ---: |
| Original | 354.89 | 307.1 | 2.253 |
| Surveyed height, first | 348.28 | 291.8 | 2.173 |
| Surveyed height, second | 347.89 | 291.6 | 2.192 |

Both new trials remained above the 300 ft/min descent limit even
though the local downhill grade reduced the estimated closing
rate. Both flagged touchdown energy and main tire skid. Neither
repeated the load failure or showed a wheel return. Keep these
as rejected handling tests. The height correction removed the
late path error but left most of the sink rate.

### Stick release after main contact

Fly the same 3,150 lb full-flap 22 °C approach at Caldwell in
four independent trials. The [changed pilot](../../tools/sr20g6/landing.md#nose-lowering-after-touchdown)
affects only the minimum aft command after contact. The input
immediately before contact was 0.90 on a scale with full aft at
1.00. The normal first request was 0.45. The other three pilots
eased from 0.90 at 0.4/s, held 0.90 or requested full aft. Both
holds began tapering after four seconds. Braking and flap logic
remained the same and depended on nosewheel timing.

| Profile | Minimum pitch rate before nose contact, °/s | Nose contact, s | Pedal above 5%, s | Main peak g | Onboard roll, ft | Pitch change from 64 to 56 KIAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | −19.80 | 0.572 | 0.656 | 1.738 | 893.5 | −9.39° |
| Ease | −15.88 | 0.719 | 0.803 | 1.717 | 902.5 | −9.41° |
| Hold | −12.78 | 0.779 | 0.887 | 1.733 | 906.8 | −9.42° |
| Full | −11.45 | 0.968 | 1.058 | 1.710 | 917.4 | −9.44° |

Nose and pedal times are relative to the first sampled main
contact. Each pilot had one nosewheel arrival. All four met the
capture, braking, contact, load and ±10% distance checks. The
largest absolute roll errors were 4.18% externally and 4.34%
onboard. The largest total error was 1.37%. All four are
diagnostics.

Peak pitch was 8.68° at 64.09–64.12 KIAS, 1.42–1.45 s
before the independent main contact. The first downward 64 KIAS
crossing after 50 ft preceded contact by 1.32–1.33 s on all four
runs. The changed inputs reduced the downward rate and delayed
the nose by up to 0.40 s. They could not change the earlier peak.
The speed-based change still varied by only 0.05° using the
25 recorder-clock alignments. Keep this separate from a claim
about gear stiffness or a real pilot's actions.

### Pitch change over one and two seconds

The [transition reader](../../tools/sr20g6/reference_transition.py)
samples the same simulator traces at one-second intervals with
25 clock offsets. The window starts below 72 KIAS and ends at or
below 40 kt groundspeed. Measure the largest pitch decrease over
one second and over two seconds independently. The table gives
medians across offsets for each flight. The sampled peak is
relative to that flight's rollout attitude.

| 3,150 lb forward loading, 22 °C | Peak above rollout | Largest 1 s decrease | Largest 2 s decrease |
| --- | ---: | ---: | ---: |
| 1.37G standard | 9.85° | 8.56° | 9.47° |
| 1.38K standard | 9.84° | 8.41° | 9.50° |
| 1.38K original after contact | 9.85° | 8.42° | 9.48° |
| 1.38K ease | 9.85° | 7.33° | 9.33° |
| 1.38K hold | 9.85° | 7.15° | 9.01° |
| 1.38K full aft | 9.85° | 6.38° | 8.81° |

With full aft stick the largest single-second change fell by 2.04°
and the two-second change fell by 0.67°. The sampled peak remained
the same. The peak preceded the first reading below 52 KIAS by
five or six seconds. The largest one-second change ended three
seconds before that reading. The 2,600 lb forward case gave 5.87°
over one second but also reduced the peak above rollout to 6.99°.
Keep the loading and pilot effects separate. The 25 offsets measure
sampling sensitivity within a flight and do not count as repeats.

## Parked NAV and altitude capture

[Two altitude settings](validation-1.38.md#ground-nav-and-the-altitude-threshold)
bracket the 400 ft climb criterion at Caldwell. The empty GPS
tests had GPS selected on the CDI but no valid course guidance.
The altitude column records the height left to climb at TO/GA
selection. The last three columns describe the settled indications
after the NAV key.

| Build and GPS input | Selected ft | Climb ft | Lateral | Vertical target | ALTS |
| --- | ---: | ---: | --- | ---: | --- |
| K, empty | 500 | 322.47 | Yellow ROL | GA 13° | Blank |
| K, empty | 600 | 422.47 | Yellow ROL | GA 13° | Blank |
| K, direct KMMU | 600 | 422.47 | Green GPS | GA 13° | Blank |
| V, empty | 500 | 323.36 | Yellow ROL | GA 7° | Blank |
| V, empty | 600 | 423.36 | Yellow ROL | GA 7° | Armed |
| V, direct KMMU | 600 | 423.36 | Green GPS | GA 7° | Armed |

In all six runs the director was on with the servos off. The
altitude indication matched its state immediately before NAV.
With no leg the lateral TO/GA indication dropped out and no NAV
status indicated armed or active. With a valid leg both displays
showed KMMU, 7.8 NM and 245°. GPS was active at the first settled
observation on both K and V. The same direct leg left K at 13°
without ALTS, while V retained 7° and ALTS. Neither trial
retained the TO/GA roll mode with NAV
armed. Turning off the director restored a 13° ground target.
The recorded commands and PFD captures agreed with the status
channels. The test session discarded the temporary flight. This leaves
lateral prearming and an automatic transition after liftoff open.

## Complete handbook comparison on V

V completed all 31 original and 51 additional tests at normal speed.
Independent replay reproduced every point from 1,230 samples, with
no missing targets, unrequested settings or misses. The sign is
simulator minus reference. Each point has equal weight.

| Quantity | Points | Lowest | Mean | Mean absolute | RMS | Highest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cruise speed, KTAS | 51 | −1.405 | −0.007 | 0.643 | 0.768 | +1.809 |
| Cruise power, percentage points | 51 | −0.832 | +0.0085 | 0.320 | 0.391 | +0.863 |
| Climb, ft/min | 31 | −20.85 | +3.62 | 14.35 | 17.76 | +43.75 |

At matched cruise targets the largest changes from K were 0.0093
KTAS and 0.0036 percentage points of power. Climb decreased by
15.90–28.47 ft/min. The [1.5% loss forecast](validation-1.38.md#forecast-before-simulator-testing)
used five G climb points and estimated an overall absolute error
of 14.30 ft/min. The simulated change agreed with that projection
to 0.53 ft/min mean absolute and 4.92 ft/min worst. Including the
change in geometric height rate and rate of kinetic energy change
in the diagnostic reduced the worst discrepancy to 1.20 ft/min.
The original climb indicator remains the scored quantity.

| Subset | Count | K mean absolute, ft/min | V mean absolute, ft/min | Closer on V |
| --- | ---: | ---: | ---: | ---: |
| Original fit | 5 | 22.41 | 10.48 | 4 |
| Other original | 9 | 28.13 | 19.11 | 6 |
| Additional | 17 | 25.08 | 12.97 | 13 |
| All outside the fit | 26 | 26.14 | 15.10 | 19 |
| All points | 31 | 25.54 | 14.35 | 23 |
| 2,600 lb | 15 | 38.05 | 19.32 | 13 |
| 3,150 lb | 16 | 13.81 | 9.69 | 10 |
| Clean | 15 | 29.08 | 16.87 | 12 |
| Half flaps | 8 | 17.42 | 12.61 | 4 |
| Full flaps | 8 | 27.01 | 11.38 | 7 |

The weight and flap groups overlap the groups above them. The
standard-day bias fell to +3.83 ft/min across 28 points. It
remains positive at 2,600 lb (+12.19) and negative at 3,150 lb
(−4.54). Fitting height to time changed the individual scores by
at most 1.31 ft/min. Six standard-day points worsened, including
four of eight half-flap climbs.

Outside standard conditions the mean absolute error rose from
23.89 to 27.50 ft/min. At 3,150 lb clean, ISA +20 °C, the
2,000 ft error changed from +4.92 to −17.93 ft/min and the
6,000 ft error from −1.03 to −20.84. At 2,600 lb clean,
10,000 ft and ISA −15 °C, the error fell from +65.73 to +43.75.
The three off-standard points are too few to justify a new
temperature correction.

The tank decrease over the 82 windows was 10.67249 kg.
Summing the 1,098 quantity updates accounted for 10.67241 kg.
Continuous integration over the actual sample times gave
10.65863 kg. With the individual updates aligned, the largest
point discrepancy was 0.061% and no update was unresolved.

## Complete runway comparison on V

The two monitored sessions used the original whole-knot takeoff
pilot and gradual full-brake arrival pilot. Review matched the V
plugin, unchanged touchdown observer, aircraft and scenario hashes.
All 44,636 command triples replayed on the 48 normal-speed
takeoffs. The independent departure counts and 1,020 main-contact
frames agreed with the corresponding recorder checks. Keep the
five accelerated passes separate.

All 58 flights met the [distance limits](#runway-distance-policy).
**55 passed every check.** All 54 lower-elevation flights passed.
Across these five builds, all 286 normal flights were within the
current and earlier distance limits. The table uses the largest
absolute error for each distance. G has no Salt Lake City tests.

| Build | Normal passes | Takeoff roll | Takeoff total | Landing roll | Onboard landing roll | Landing total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G | 54/54 | 3.37% | 5.62% | 3.67% | 4.14% | 4.60% |
| K | 51/58 | 3.73% | 5.64% | 3.82% | 4.02% | 4.43% |
| V | 55/58 | 3.58% | 5.63% | 3.60% | 3.82% | 4.46% |
| Z | 54/58 | 3.68% | 5.62% | 3.75% | 3.75% | 4.45% |
| U | 55/58 | 3.56% | 5.63% | 3.85% | 4.07% | 4.47% |

On V the 15 cold, 3,150 lb Caldwell departures and nine 3,150 lb
ISA Newark departures each had a single liftoff. Their ground rolls
ranged from 1,611.5 to 1,616.2 ft and 1,712.6 to 1,732.1 ft
respectively. V retains the earlier damping. The nine Newark passes
cannot by themselves identify a damping fix for the intermittent
returns on K and Z.

At 30 °C with full flaps, three arrivals averaged 1.6995 g at
the raw peak, 0.0245 g above G. The first 250 ms averaged
1.3667 g, 0.0064 g above G. First-second averages were 1.1064 g
on V and 1.1045 g on G. Initial vertical speed on V averaged
182.67 ft/min down against 181.60 on G. The largest peak among
all ten V arrivals was 1.7611 g. No return or braking skid was
observed in the ten.

### V departures on Salt Lake City 16L

| Weight, lb | Temperature | First roll, ft | Lift, KIAS | 50 ft, KIAS | Reported grade | Survey grade | Wheel returns |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 | ISA | 2,442.5 | 74.18 | 78.654 | +0.1012% | +0.0862% | 0 |
| 2,600 | ISA | 1,493.3 | 68.00 | 71.911 | +0.2408% | +0.2193% | 0 |
| 2,600 | 30 °C | 1,746.5 | 67.89 | 71.607 | +0.2057% | +0.1863% | 1 |
| 3,150 | 30 °C | 2,867.4 | 74.06 | 78.589 | +0.0144% | +0.0041% | 2 |

Only the heavy ISA flight passed. Both light departures missed
72 KIAS and the original 0.2% grade check. The surveyed surface
on the light hot departure was under that limit. The flight
recorder caught 20.26 ms of renewed support at up to 11.92 N.
The heavy hot case returned for 138.43 ms at up to 2,363 N and
again for 1.298 s at up to 2,985 N. The final release bracket
was 3,255.9–3,259.7 ft. Its midpoint exceeded the roll target
by 16.11%. Scoring from the first release gave +2.19%. Keep
the failure even when the scored distance is close.

The heavy hot trace first lost 1.82° of pitch during the
transition from rotation to climb. A separate timing comparison
will test whether the pilot's easing of the stick contributes.

## Full-flap handling and wheel spin on V

The 15 extra V flights reproduced the [K pattern](#full-flap-handling-and-approach-height-on-k).
All 15 failed the all-contact tire skid criterion. Fourteen failed
only that check. No main wheel left the ground again. Among those
fourteen the independent peaks were 1.467–1.874 g and the corrected
descent rates were 104.76–241.04 ft/min. The two 8 kt crosswind
requests produced +5.48 and −5.44 kt at contact. Both touchdowns
were outside the surveyed lateral coverage.

Westchester again had a poor crossing, an unstable final, excessive
touchdown energy, load and sink rate. The independent peak was
2.241 g and the descent rate was 356.17 ft/min. The surveyed downhill
surface gave a closing rate of 308.31 ft/min. The initial height
reference was 437 ft, 17.09 ft above the surveyed threshold. Keep
this flight alongside the changed-height tests below.

### Did braking coincide with the tire flags?

The [wheel review](../../tools/sr20g6/landing.md#wheel-spin-and-brake-demand-at-touchdown)
matched each network flag to the actual brake and pedal on that
side. These counts are per wheel. A sequence extends from the
first flagged observation up to the first clear observation.

| Handling series | Flagged samples | Sequences | Start tread speed / groundspeed, median | Next clear, median | Last flag after contact | Last first-clear time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| K | 43 | 29 | 0.393 | 0.935 | 104 ms | 157 ms |
| V | 39 | 30 | 0.471 | 0.969 | 134 ms | 192 ms |

The ratio increased in every sequence. It ranged from 0.119 to
0.845 at onset on K and 0.143 to 0.899 on V. At the next clear
observation these ranges were 0.898–0.981 and 0.911–0.985.
Every flagged wheel had a contact indication. A clock sample
preceded the matching frame by up to 14 ms on K and 20 ms on V.
The network samples the clock separately from the gear.

Neither the brake nor the pedal on the affected side exceeded
0.61% in any of the 82 samples. The two K readings and one V
reading with pedal demand above 1% were on the opposite side.
Both the sampled and onboard braking skid peaks were zero. This
supports a wheel spin-up explanation. Keep **0/15 on K and 0/15
on V** for the original handling test. These diagnostic flights
are separate from the ten regular landing distances on each build.

In the five extra loading trials on V, pitch decreased by
6.15–6.55° at 2,600 lb and 9.11–9.35° at 3,150 lb from 64 to
56 KIAS. These are medians across 25 sampling alignments, with
the same measurement caveats as K.

## Contact timing and pitch moments on V

The four post-contact pilots repeated the [earlier K experiment](#stick-release-after-main-contact).
The six-flight session also repeated the Westchester approach
twice at the surveyed height. An additional [read-only observer](../../tools/sr20g6/landing.md#frame-level-pitch-moments-in-diagnostic-landings)
ran only on this disposable copy. It produced 3,509 frames.
All 647 overlapping frames agreed with the original impact
observer at its printed precision. The longest interval was
36.62 ms. The observer was removed and the base trial files
verified after shutdown.

### Where did the nose-down rotation begin?

Each Caldwell flight reached 8.68° pitch 1.41–1.44 s before
first main contact. At contact the measured pitch was 7.75–7.76°.
Pitch rate was already about −1.66°/s one frame before contact.
The biggest downward rate came just before the nose reached the
runway. Brake pressure above 1% came later in every case. The
table uses the after-flight-model clock for both times.

| Aft command | Main peak, g | Minimum pitch rate, °/s | Nose contact, s | Brake above 1%, s | Onboard roll, ft | Largest 1 s pitch loss | Largest 2 s pitch loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1.738 | −20.33 | 0.571 | 0.634 | 895.6 | 8.43° | 9.51° |
| Ease | 1.739 | −16.42 | 0.741 | 0.793 | 905.6 | 7.32° | 9.31° |
| Hold | 1.731 | −13.35 | 0.807 | 0.840 | 907.3 | 7.02° | 9.06° |
| Full | 1.712 | −11.35 | 0.970 | 1.016 | 918.5 | 6.55° | 8.83° |

The last two columns use the medians of 25 one-second sampling
alignments. The peak remained 9.84–9.89° above rollout. Full aft
cut the largest one-second drop by 1.88° but delayed the nose by
0.399 s and increased roll by 22.8 ft. The four pilots passed
all diagnostic checks, including ±10% on all distances. The
largest absolute errors were 4.47% on external roll, 4.46% on
onboard roll and 1.37% on total distance. The reader replayed
8,749 control decisions. None count toward the normal matrix.

### First quarter second after main contact

The intervals include the step ending at first contact through
the last frame within 250 ms. Duration varies slightly with frame
phase. The table gives the change in pitch rate in °/s and the
time integrals of the simulator pitch moments in N·m·s. Positive
moment is nose up. The total includes the propeller and plugin.

| Aft command | Interval, ms | Mean left elevator, ° | Pitch rate change | Gear | Aerodynamic | Mass | Total | Trapezoidal total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 246 | −12.94 | −13.80 | −829 | −479 | +552 | −752 | −755 |
| Ease | 253 | −21.74 | −9.48 | −899 | −204 | +563 | −537 | −541 |
| Hold | 253 | −22.50 | −8.73 | −883 | −180 | +563 | −496 | −491 |
| Full | 256 | −24.74 | −7.44 | −863 | −111 | +570 | −401 | −420 |

Holding full aft reduced the initial nose-down aerodynamic
contribution by 368 N·m·s. The gear contribution was 34 N·m·s
more nose down. After the first quarter second the aerodynamic
term became positive on the full-aft run, but the net moment
stayed negative through the last interval before nose contact
when integrated over that period. Across the entire mains-only
interval the full-aft run accumulated −534 N·m·s over 0.970 s.
The original accumulated −1,029 N·m·s over 0.571 s. The different
durations make the first quarter second the better comparison.

Across all five windows on each of the six flights, the largest
difference between integrated pitch acceleration and measured
pitch-rate change was 0.435°/s. The largest difference between
total and summed component integrals was under 0.00003 N·m·s.
The recorded moments therefore account for the simulated response
to the precision of these samples. They do not establish a
real-aircraft value for gear stiffness or elevator authority.

The frame observer also saw 82 wheel-specific skid samples across
the six flights, a different sample from the network counts above.
All occurred within 85 ms of the first main contact. None coincided
with more than 1% brake on the affected side. The aircraft never
lost support from both mains at once.

### Westchester on the surveyed reference

The two V repeats with the 419.91 ft seed crossed the threshold
at 49.803 and 49.802 ft. The flight path at 50 ft was −3.117°
on both. Contact occurred 1,887.7 and 1,891.7 ft from the threshold.
Peak load fell to 2.166 and 2.172 g, under the 2.2 g limit.
The independent descent rates remained high at 346.53 and
346.61 ft/min. Estimated closing rates were 290.7 and 290.8 ft/min.
Keep both energy, sink and tire rejections. The original height
error explains the crossing failure but only part of the rapid descent.

## Initial fixed-input stall comparison on K

The first 20 straight-ahead flights used the established 1.5 s
hold and onset recovery. All 20 passed. Every weight and loading
combination below had one trial per power setting. These are
preliminary results pending the full series with repeats.

| Clean lever | Flights | Break range, KIAS | Largest roll change | Smallest warning margin, kt |
| --- | ---: | ---: | ---: | ---: |
| Idle | 4 | 65.48–70.65 | 1.05° | 6.62 |
| 0.50 | 4 | 61.24–67.54 | 2.71° | 7.24 |
| 0.75 | 4 | 59.36–65.54 | 2.69° | 6.79 |
| 1.00 | 4 | 58.53–65.39 | 3.19° | 5.87 |

These 16 cases used 2,600 and 3,150 lb, each at the forward
and aft loadings. The remaining four used 3,150 lb with the
same loading choices, idle power and half or full flaps. Across
all 20 the largest heading change was 1.67°, the largest recorded
height loss was 126.24 ft and the latest recovery confirmation
was 13.04 s after the break. No secondary stall was detected.

## First and final release distances

The [return review](../../tools/sr20g6/takeoff.md#counting-every-return-and-measuring-final-release)
rechecked every one of the 192 normal departures on K, Z, U and
V. Eleven flights had 22 returns. The onboard duration and peak
could be read while airborne for 21 of the 22. The short wheel
logs enclosed 18 full intervals, including 17 with both sources.
All 17 agreed within printed precision. The remaining interval
came from the right main on Z at Newark. It lasted 6.996 ms
and peaked at 16.695 N. The second and fourth departures had
airborne samples, so the network missed the third.

On all four builds the only normal flight with its final release
bracket wholly outside the ±10% limit was the same hot, heavy
Salt Lake City 16L departure. All were already rejected.

| Build | Scored first roll error | Last counter change, roll error range |
| --- | ---: | ---: |
| K | +2.17% | +16.01 to +16.22% |
| Z | +2.21% | +16.13 to +16.27% |
| U | +2.23% | +16.09 to +16.23% |
| V | +2.19% | +16.04 to +16.18% |

For a separate higher-pitch diagnostic on Z, the fourth departure
ended a return spanning the gap between two wheel windows. The
independent impact observer measured seven consecutive left-main
samples, 59.238 ms from the first loaded sample to the first clear
sample and a peak of 509.27 N. The complete onboard time sum
remains unknown. The earlier network interval had ended before
contact and the next usable reading belonged to a later return.

## Timing the transition to climb on U

Both [rotation pilots](../../tools/sr20g6/takeoff.md#matched-rotation-handover-experiment)
began at the same indicated airspeeds, used the same pitch and
stick limits and reduced the extra rotation input by the same
amount. The transition followed elapsed time for one and indicated
airspeed for the other. Each flew the 14 preselected conditions
twice. Within-pair order alternated and reversed in the second
session. Review reproduced 68,446 control command triples and
matched all 56 distinct traces and wheel counts.

| Diagnostic pilot | Complete passes | Distance passes at ±10% | Worst roll / total | Flights with returns | Returns | Final roll bracket beyond 10% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clock | 16/28 | 28/28 | 7.33 / 8.18% | 11 | 34 | 8 |
| Airspeed | 21/28 | 28/28 | 7.44 / 8.34% | 3 | 5 | 0 |

All speed checks passed. Each pilot missed four old distance
limits. Two on each side now cleared all checks. All four light
16L flights for each pilot still failed grade. In 16 pairs both
pilots cleared every check. Only the airspeed pilot passed in five
pairs, and neither passed in seven.

### What changed on the hot 3,150 lb departures?

| Runway | Timing | Passes | Median pitch drop | KIAS at 50 ft | Returns | Longest, ms | Largest peak, N |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 17 | Clock | 0/4 | 1.57° | 79.13–79.14 | 18 | 756.5 | 2,700 |
| 17 | Airspeed | 4/4 | 0.49° | 78.31–78.33 | 0 | — | — |
| 16L | Clock | 0/4 | 1.23° | 78.95 | 13 | 1,608.6 | 1,457 |
| 16L | Airspeed | 1/4 | 0.61° | 78.48–78.49 | 5 | 40.9 | 56 |

Four of the five airspeed returns involved only the left main.
One involved both. The first pair on 16L had a 6.317 ms left
contact at 4.122 N and another for 33.127 ms at 48.341 N.
Neither produced a loaded network sample between airborne readings.
Both appeared in the raw frames and cumulative departure count.
Keep all three affected flights rejected.

The airspeed pilot reduced the median pitch drop by 0.454° at
3,150 lb across all pairs at that weight. Median 50 ft airspeed
decreased by 0.36 kt and total distance by 24.0 ft. At 2,600 lb
the corresponding changes were −0.005°, −0.20 kt and −13.0 ft.
The slowest light crossing was 72.16 KIAS. The gain against
recontact therefore came with less margin above the speed limit.

These tests isolate a contribution from the test pilot to the
long returns. They leave the brief returns unresolved. Keep the
initial 58 U scores and test the same pair on V to separate the
effect of changing the damper.

## Repeating the rotation timing on V

The original damper on V produced the same direction of change.
Review matched 68,376 control command triples, all 56 distinct
takeoff traces and the departure counts. The pilots and reversed
orders were the same as on U.

| Pilot | Complete passes | Distance passes | Worst roll / total | Flights with returns | Returns | Final roll bracket beyond 10% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clock | 16/28 | 28/28 | 7.14 / 8.11% | 11 | 44 | 8 |
| Airspeed | 19/28 | 28/28 | 7.03 / 8.25% | 5 | 5 | 0 |

The old distance limits rejected four flights per pilot. Two
per pilot now cleared all checks. Each pilot still had four light
16L grade failures. In the 28 pairs, both cleared every check in
15, only the airspeed pilot cleared in four, only the clock pilot
cleared in one and neither cleared in eight.

On hot 3,150 lb departures the clock pilot returned in every
case on both runways. The longest return on 17 was 766.3 ms,
and on 16L it was 1,607.4 ms. With airspeed timing all four
17 flights cleared. Each 16L departure had one left-main
return lasting 38.94–47.03 ms at 60.81–62.67 N. The median
pitch drop on 17 fell from 1.57° to 0.49° and on 16L from
1.21° to 0.61°. One light ISA takeoff on 17 with the airspeed
pilot had 6.256 ms of left-main support at 15.499 N. This was
the one pair in which only the clock pilot passed.

Across both builds, timing the transition by airspeed eliminated
all 16 prolonged hot heavy failures in which the final roll
bracket fell outside 10%. Seven of the 16 airspeed departures
still returned briefly. The tests suggest a pilot contribution
to prolonged recontact. They do not establish a preferred damper.
The two hot 16L series together show how a passing first roll
can conceal loss of sustained flight.

### Independent low-elevation check

The [recorder comparison](recorded-1.38.md#rotation-timing-on-a-common-set-of-recorder-files)
uses only four low-elevation conditions per build. It keeps the
same observed departure for both pilots and both repeats at each
clock offset within a recorder group. There were no comparable
high-elevation recordings. The five-second pitch rise remained
higher in the simulator in the RPM-matched groups, particularly
against the 2,600 lb simulations. A short first roll or fewer
returns does not by itself demonstrate correct rotation handling.
Keep the actual load, flap position and stick input unknown.

## Aft stick rate on U

The [rate experiment](../../tools/sr20g6/takeoff.md#aft-stick-rate-during-rotation)
kept the airspeed handover, rotation cues, climb reference and
forward rate fixed. It limited aft input to 0.32 or 0.28 of the
travel from neutral to the aft stop per second. The earlier
airspeed pilot allowed 0.38. Each new rate flew the same 14 cases
in two sessions. The second reversed every pair. All 68,645 command
triples reproduced. All 56 traces were distinct and the recorder
accounted for every wheel return. The 0.38 comparison uses earlier
sessions and is not a randomized third arm.

| Limit per second | Weight, lb | All checks | Flights with returns | Returns | Worst roll / total error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.38 | 3,150 | 13/16 | 3 | 5 | 4.20 / 5.60% |
| 0.32 | 3,150 | 16/16 | 0 | 0 | 4.57 / 5.72% |
| 0.28 | 3,150 | 14/16 | 2 | 3 | 6.08 / 5.96% |
| 0.38 | 2,600 | 8/12 | 0 | 0 | 7.44 / 8.34% |
| 0.32 | 2,600 | 9/12 | 2 | 3 | 10.08 / 8.95% |
| 0.28 | 2,600 | 8/12 | 0 | 0 | 11.49 / 9.41% |

At 3,150 lb all eight hot departures with the 0.32 pilot stayed
airborne, four on 17 and four on 16L. Relative to 0.38, the
median paired roll at this weight increased 14.9 ft, total
distance increased 4.7 ft and the crossing was 0.06 kt faster.
With 0.28, one ISA departure on 16L and one hot departure on
17 returned. The longest of these contacts lasted 26.2 ms.

At 2,600 lb, both ISA flights on 16L at 0.32 returned. One
return loaded both mains for a combined contact interval of
129.9 ms with a peak of 431 N. This pilot reduced the number
of grade misses across the light cases from four to two.
That score is sensitive to the release position and change in
height of the aircraft reference point above the runway.

The cold light Caldwell runs identify the cost in distance.
At 0.32 they scored +9.39% and +10.08%. The latter bracket
was +9.885% to +10.268%. Keep the midpoint failure. The two
0.28 rolls were +11.49% and +11.29% with both brackets wholly
over 10%. All 56 speeds and total distances passed. With the
new distance policy the number of misses on either distance
fell from nine to one at 0.32 and from 16 to two at 0.28.
Six and twelve additional flights respectively cleared all
checks. These are experimental pilot results only.

## Repeating the rate experiment on V

The moderate pull at 3,150 lb again cleared all 16 flights
without a return. All four hot flights on each Salt Lake runway
passed. Slowing the pull further produced one 6.8 ms contact
on 16L. At 2,600 lb the moderate pull still allowed two flights
to settle back onto 16L. Neither slower input gave a clean
solution at both weights.

| Limit per second | Weight, lb | All checks | Flights with returns | Returns | Worst roll / total error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.38 | 3,150 | 12/16 | 4 | 4 | 4.09 / 5.62% |
| 0.32 | 3,150 | 16/16 | 0 | 0 | 4.68 / 5.70% |
| 0.28 | 3,150 | 15/16 | 1 | 1 | 6.10 / 5.89% |
| 0.38 | 2,600 | 7/12 | 1 | 1 | 7.03 / 8.25% |
| 0.32 | 2,600 | 9/12 | 2 | 2 | 9.85 / 8.91% |
| 0.28 | 2,600 | 7/12 | 1 | 1 | 11.54 / 9.43% |

The 0.32 light ISA return lasted 133.2 ms with 365 N peak
reaction. The hot right-main return lasted 18.7 ms at 12 N.
At 0.28 the light ISA departure on 17 had 6.2 ms on the right
main at 17 N. At 3,150 lb, changing from 0.38 to 0.32 added
a median 14.7 ft to the roll and 3.2 ft to the total over the
16 matched cases and raised the 50 ft airspeed by 0.05 kt.

The cold light Caldwell rolls at 0.32 scored +9.85% and
+9.37%. The first bracket spanned +9.585% to +10.124%.
Keep the pass and the overlap. The two 0.28 rolls scored
+11.31% and +11.54%. Both brackets were entirely outside
10%. These were the only distance misses among the 56 new
trials. Eight flights at 0.32 and 18 at 0.28 would have
missed at the old limits. Five and twelve respectively
gained complete passes under the new limits.

### How interruptions were handled

Memory pressure ended three reverse-order attempts after four,
17 and two completed flights. The
[split comparison](../../tools/sr20g6/takeoff.md#reviewing-a-stopped-rate-comparison)
kept all 28 first-order flights, the first eight complete pairs
from the 17-flight session and the last six pairs from a new
session. No pair crosses a session boundary. The seven extra
completed departures passed, with no return. They stay outside
the table. The review reproduced 65,576 command triples in
the 56 selected flights and 10,787 more in the extras. The
reverse block did not run uninterrupted as it did on U.

One more attempted restart ended during the ground roll.
At 6.4 GiB of remaining commit the emergency stop shut down
the simulator. The last sample showed 8.7 KIAS, 26.6 ft and
three wheels down. The client could no longer check the
controls. Keep that capture as a runner failure without a
distance score. The independent harness verified shutdown,
restoration and the protected aircraft files on every stop.

## Partial airspeed-cue comparison on U

The [48-departure comparison](../../tools/sr20g6/takeoff.md#repeating-the-48-departures-with-an-airspeed-cue)
stopped for the pilot freeze after 22 flights in the first session and six
in the second. The controls matched the requested schedule in 25,221
recorded command triples. All 28 completed flights met the ±10% roll and
50 ft limits. The largest absolute roll and total differences were
7.35% and 8.55%. One 3,150 lb Caldwell departure at 30°C returned to the
runway for about 105 ms with a peak of 299 N. Keep the return even though
both distances passed. Both sessions shut down and restored successfully.
The remaining 20 cases have no result, so these figures cannot establish
a full comparison or replace the original U score.

The [pilot evaluation copy](rhino-1.38v.md) uses V with the ordinary
flight model and no observer. The selection freezes a configuration for
feedback. It does not close the Salt Lake results or validate grip forces.
