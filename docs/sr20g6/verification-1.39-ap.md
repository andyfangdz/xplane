# SR20 G6 Field 1.39 AP verification

**Use AP for systems development. Keep the [Rhino aircraft](rhino-1.38v.md)
on 1.38V.** AP closes the fuel-flow discontinuity, improves the
135-second restart and carries engine state through three complete
circuits. Oil heating and higher-power ground pressure need more
work. The short and long ends of the restart tests have little
recorded support.

The separate installation is `Aircraft/SR20 G6 Field Trials/u139p/SR20_G6.acf`.
The aircraft name is still `Cirrus SR20 G6 Field Edition`. Use the
`u139p` folder and the [build hashes](#regression-checks-and-build-identity)
to distinguish it from the other trials.
The [development notes](engine-1.39-ap.md) explain the model,
selection criteria, earlier failures and reference manuals.
Numbers below refer to the final installation unless marked
otherwise. The 5,135 distinct recordings come from three systems.
File counts are specific to each comparison. They do not measure
the number of independent aircraft. All deliberate faults, lever
variations and timing tests are simulator experiments.

## 1. Fuel flow through the onset of fouling

On [AO](ground-1.39.md#verification-on-ao) fuel flow fell from
3.20 to 1.89 US gal/h around a deposit index of 0.40. AP
recognizes the exact loss attributed to deposits when calculating
ground fuel flow. Actual power loss and roughness remain. Separate
tests keep fuel loss, engine faults, additional wear and weak
starting pulses outside that exception.

In `Carbon139P`, rich ground running raised the index from 0.0257
to 0.3823. With the throttle fixed near 1,200 RPM it went from
0.3846 to 0.4160. Flow averaged **3.0546 before and 3.0468 US gal/h
after** the threshold. The largest adjacent change was 0.000313.
Tank loss and the engine page totalizer each tracked integrated
flow to within 0.74% in all three measured intervals.

## 2. Plug clearing and ignition

At fixed throttle the mixture sweep reduced flow from 2.85 to
2.20 US gal/h and restored 2.85 on return to rich. A separate
125-second hold near 1,703 RPM lowered deposits from 0.2790 to
0.0842. No test injected a deposit value.

| Magneto check | Right drop, RPM | Left drop, RPM |
| --- | ---: | ---: |
| With deposits | 80.4 | 88.5 |
| After clearing | 67.1 | 79.2 |
| Independent clean start | 67.0 | 79.1 |

All four EGTs rose on each single magneto in the paired checks.
The smallest rise was 30.7 °F and flow changed by less than
0.94%. The first check itself burned off some deposits.
The [threshold test](engine-1.39-ap.md#metering-during-plug-fouling)
isolates the effect of crossing 0.40. The indices and burn rates
remain simulation assumptions.

## 3. Starting fuel and hot restarts

All four `Recover139P` scenarios demonstrated failure to sustain
combustion, a cooling advisory, successful recovery and stable idle.
They covered cold dry and flooded cranks, hot flooding and a missed
mixture input while hot. In the last case the next dry crank got
zero extra fuel after spending the residual charge. The advisory
does not disable the starter.

A cold flooded crank raised the mean indicated EGT by 7.0–7.5 °F
across four sampling phases. During development a weak pulse had
raised it nearly 300 °F. The [crank screen](engine-1.39-ap.md#recorded-crank-and-stop-events)
found 51 recorded events. The 16 files near the cold flooded
conditions had a median rise of 13.25 °F. No file matched the
hot flooded conditions. The recordings do not identify the cause
of a stopped crank.

All **15 stationary heated restarts and three post-flight restarts**
sustained operation without fresh prime. Each had one bounded
transfer from fuel left by prior running. Transfer fell from
0.226 after 10 seconds to 0.122 at 465 seconds, 0.094 at 640
and 0.081 at 720, in normalized units. The earlier 465-second
failure had only 0.035 left. These quantities are internal to
the model.

| Stationary wait and target | 0–5 s EGT error °F (files) | 0–15 s EGT error °F (files) |
| --- | ---: | ---: |
| 10 s, 1,600 RPM | 30.7 (1) | — |
| 13 s, 1,600 RPM, standard / earlier throttle | — / 71.6 (1) | — / — |
| 90 s, 1,000 RPM | 31.8 (1) | 19.0 (1) |
| 90 s, 1,200 RPM | 7.2 (1) | 27.3 (2) |
| 90 s, 1,600 RPM | 119.7 (1) | 25.9 (1) |
| 135 s, 1,200 RPM | 35.1 (1) | 23.2 (1) |
| 135 s, 1,600 RPM, standard | — | **24.7 (3)** |
| 135 s, 1,600 RPM, earlier throttle | — | 21.2 (2) |
| 135 s, 1,600 RPM, hotter initial run | — | 30.1 (3) |
| 270, 465 and two 640 s waits | — | — |
| 720 s, 1,000 RPM | — | 53.3 (1) |

A dash means no match. Each column independently selects by
[prior temperatures and RPM](engine-1.39-ap.md#which-warm-restarts-are-comparable).
Errors use the mean absolute difference in bank mean at one-second
intervals with no time shift. At 90 seconds the early 1,600 RPM
file already had 169 RPM at second −3. The longer match was a
different flight. The 720-second match also had a turning shaft.
Only eight recorded restarts had uninterrupted histories back
to shutdown, the longest 274 seconds. No post-flight restart
matched both the thermal and speed criteria.

The standard 135-second test improved from **45.94 °F on AO to
24.66 °F on AP** against the same three starts. All three came
from one recorder group and passed the stricter stopped check at
second −3. Keeping that group fixed, earlier throttle lowered the
first six readings' RPM error from 385 to 120 and the 16-reading
EGT error to 9.35 °F. This isolates the effect of the pilot.
The earlier input's own two-file error remains 21.15 °F.

![Engine speed and exhaust temperature after a 135-second stop, followed by cold and departure oil temperatures in one AP circuit](thermal-1.39-ap.svg)

Top panels use the same three recordings throughout. Bottom
panels use separate groups for the two phases of `Cycle139P`.
The [oil comparison](#why-oil-heating-comes-next) explains the selection.

## 4. Cold holds, mixture and run-up

At 992 RPM the last minute averaged 2.64 US gal/h and 13.01
inHg. At 1,214 RPM it averaged 3.22 and 12.94. Per-cylinder
EGT mean absolute errors were 7.85 °F against 85 recordings
and 3.79 °F against 152.

At 1,600 RPM the two independent full-rich sessions gave the
following errors in °F. The first error column uses
seconds 0–15. The other columns use seconds 61–120.

| Throttle | First 16, eight files | Last 60, eight files | Current pair | Original AO pair | AO against eight / original pair |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 78.6 / 74.9 | 14.20 / 14.11 | 13.88 / 13.76 | 25.30 / 25.41 | 13.41 / 25.67 |
| Direct | 20.6 / 18.2 | 16.21 / 15.81 | 16.09 / 15.62 | 26.22 / 26.69 | 17.24 / 24.98 |

The standard result against eight files worsened slightly.
Direct acquisition improved against eight and worsened on its
original pair. The [recorded medians disagree](engine-1.39-ap.md#what-a-1600-rpm-match-means)
by 39.05 and 42.22 °F respectively. Two additional runs at
0.92 simulated mixture yielded 13.81 and 13.68 °F against
eight but exceeded 51 °F against the original pairs. Mixture
position is unavailable in the recordings. On six warm mixture
changes the simulated EGT slope was −86 °F per US gal/h,
compared with a median −109 in seven files.

Across 25 two-minute holds, no indicated EGT channel rose in
2,203 shutdown samples. The largest sampling gap was 0.159 s.
Over the final minute the worst differences against integrated
flow were 1.46% by tank and 1.48% by totalizer. Using the
[slope over the whole minute](engine-1.39-ap.md#comparing-holds-in-context)
gave 0.72% and 0.77% or less.

### Manifold pressure remains low at higher RPM

`Range139P` used seven fixed-throttle holds. Differences below
are simulator minus the recorded median. Matching excludes the
two quantities being measured.

| RPM | Files | Pressure, inHg | Difference, inHg | Flow, US gal/h | Difference, US gal/h |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,598 | 130 | 15.00 | +0.14 | 4.83 | +0.10 |
| 1,703 | 41 | 15.95 | −0.46 | 5.58 | +0.15 |
| 1,807 | 13 | 17.03 | −1.17 | 6.41 | +0.16 |
| 1,910 | 14 | 18.10 | −1.24 | 7.35 | +0.09 |
| 2,010 | 36 | 19.02 | −1.20 | 8.29 | +0.08 |
| 2,115 | 264 | 19.90 | −1.82 | 9.27 | −0.33 |
| 2,192 | 476 | 20.52 | −0.94 | 10.18 | +0.28 |

At 2,115 RPM, 57 files had a speed dip consistent with a
magneto check. Limiting the comparison to level intervals
within 15 RPM left 24 files. Pressure still read **1.37 inHg
low** and flow was 0.09 US gal/h high. The recorders cannot
confirm ignition position. Check [shaft power and propeller load](engine-1.39-ap.md#stationary-pressure-at-run-up)
before adding more induction correction.

## 5. Full circuits and saved condition

Each flight started cold at Caldwell at 3,150 lb and 20 °C.
The pilot taxied about 111 ft, completed a run-up, departed,
flew a circuit, landed without a bounce, shut down and restarted.
All 15 checks passed on each. Independent analysis then verified
the saved record, parked switches, plugin unloads and reloads.

| Trial | Downwind | Stop, s | Peak landing g | Integrated flow, US gal | Tank loss | Totalizer |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Cycle | Gradual | 40 | 1.345 | 2.4250 | 2.4046 | 2.4045 |
| Brisk | Rapid reduction | 135 | 1.396 | 2.4315 | 2.4106 | 2.4105 |
| Meter | Fixed throttle | 90 | 1.481 | 2.4277 | 2.4108 | 2.4108 |

Hours, service time, oil quantity, deposits and wear matched the
saved values on all six readbacks, first on a new cold flight
and then with a full reload. Recorded engine time was about 1.1 s
shorter than the independent estimate over roughly 1,262 s.
AP also corrects a [cold initialization problem](engine-1.39-ap.md#post-flight-condition-and-controls)
that could leave the selector, avionics switch and parachute
safety pin in their running configuration.

- Ground CHT error through 330 seconds was below 1 °F against
  118 files. The run-up reduction gave 28–30 °F bank EGT error
  against 37–41 files with similar pressure and flow. The native
  indication missed by about 275 °F.
- On climb the mean EGT and CHT errors were about 11 and 24 °F
  against 297 departures. Matching initial CHT as well gave about
  8 °F CHT error against 79. The hottest native head reached
  about 429 °F while the indicated peak was about 381 °F.
  The [lag guard](engine-1.39-ap.md#departure-probes) limits the
  correction. Engine health still uses the native temperature.
- The fixed-throttle downwind stayed in the comparison window
  for 12.5 seconds. At 2,494 RPM and 11.47 inHg it burned
  6.05 US gal/h against 6.28 in 490 files.
- The final approach bank averages were about 1,334 °F EGT
  and 313 °F CHT against 1,320 and 319 in 799 files. The
  largest fast EGT step during reduction was 4.48 °F or less.
  The previous transition had dropped 92 °F in about 0.1 s.
  Separate file holdouts for the steady EGT calculations gave
  10.32 °F error in climb and 20.43 °F on arrival. Those tests
  use recorded inputs and do not exercise aircraft dynamics.

## Why oil heating comes next

AP reads X-Plane's native oil temperature. The mismatch changes
direction between ground running and climb.

- In `Cycle139P` the first 330 seconds took oil from 59.3 to
  96.8 °F. The [broader comparison](engine-1.39-ap.md#a-longer-warm-up)
  gave a median rise of 52.5 °F in 118 files. Requiring mean RPM,
  fuel flow and pressure within 60 RPM, 0.30 US gal/h and 0.75
  inHg left 45. Their median rise was 55.6 °F. The first sample
  at 100 °F came at 237 seconds at the median, with the middle
  80% between 205 and 283. The simulator took **358–361 seconds** across the three runs. This is a timing marker for the test pilot.
- Of the [departure group](engine-1.39-ap.md#departure-probes)
  with heads within 25 °F of 270 four seconds before the
  1,800 RPM crossing, 14 files from one recorder also had
  oil within 15 °F of 120 at the crossing. The median recorded
  rise in the next 145 seconds was 49.0 °F, with the middle
  80% between 42.3 and 61.8. AP rose **87.0 °F**, from 120.1
  to 207.1. By final approach AP was down to about 173 °F
  against a median of 191 among the 799 approach matches.
- These comparisons use different phases and different flights.
  Only nine uninterrupted records in the additional search
  linked a qualifying stationary start, departure and arrival.
  All took longer than the short circuit. Taxi movement,
  throttle history and cooling conditions remain confounders.

A separate core test varied each of the 18 measured pre-crank
oil values (134.0–164.6 °F) by ±20 °F. With the same simulated
running history and a common 135-second stop, the one-time
film transfer, prime bounds and oil gallery fill time did not
change. At the seven warm ground holds, adding 20 °F with
the observed RPM, pressure and lever position fixed changed
the scheduled flow target by at most 0.007 US gal/h. The
three cold holds changed by up to 0.050. This isolates direct
dependencies. It cannot predict how the simulator, pilot or
power train would respond to altered oil heating over a flight.

Next, compare heat input and oil cooling at matched power,
airspeed and time since start. Retest pressure, governor,
mixture, wear, start and shutdown together before changing
the temperature used by those systems.

## Regression checks and build identity

- `Cruise139P` repeated six mixture sweeps and both Lean Assist
  sequences. Across 4,100 AP samples, the largest indicated EGT
  difference from replay of the same inputs was 0.76 °F. The
  ending drop from peak agreed to 0.02 °F with both that replay
  and the earlier live runs. This is an internal check. The
  deliberate sweep showed all four peaks. During the rapid
  sweep cylinder 1 was still rising and three peaks were shown.
- `Reversal139P` covered forward and aft go-arounds. First climb
  came after 3.79–3.82 s. There was no altitude loss on final
  flap retraction. Peak RPM was below 2,704. Both governor
  sequences completed all six phases.
- Two cold heavy Caldwell takeoffs each had one liftoff and
  zero recontacts. Ground rolls were 1,610 and 1,612 ft.
  Hot full-flap landing rolls were 924 and 923 ft with peaks
  of 1.677 and 1.647 g. The partial-flap roll was 1,193 ft with
  a peak of 1.612 g. Maximum absolute primary distance error
  was **4.01%**. The independent frame calculation reached
  4.14%. Both are within the [10% tolerance](verification-1.38.md#runway-distance-policy).
  The full handling matrix and physical stick evaluation remain
  separate.

The 18 hidden sessions completed **100 steps**, including 36
idle checks and eight setup steps. Every session used the same
observer set, exited normally, removed the helpers and verified
restoration and the protected files. Log review found unrelated
SAM, XJet and airport warnings. The [earlier interrupted run](engine-1.39-ap.md#long-waits-before-heating)
and other development trials are excluded. The eight recording
comparisons were rebuilt from the original files.

Formatting and strict Clippy passed, along with 564 Rust tests,
the separate long sweep, six circuit tests, 311 headless
scenarios, 1,140 aircraft Python tests, 12 force tests and the
harness checks. No physical control test was performed.

The 203 aircraft files and 688 source digests are listed in
`field-build.json`. The ACF is unchanged from AO. Use the hashes
to distinguish trials that all report plugin version 1.39.

| File | SHA-256 |
| --- | --- |
| `SR20_G6.acf` | `165d9fccadf925be28f5ef49076e7aae8872b1283f34585796b37043a0829bbf` |
| `plugins/SR20Field/64/win.xpl` | `4105ad5ca86f8e0b2a4e0d51302faf076e5a8ccabb93a4374d2d85ab8f3e7a7d` |
| `SR22.systems.lua` | `2b2469a0859fb2a62c797433cc83b49e80c2997c5c748f5ea162021690110c96` |
| `field-build.json` | `35bcb757216fd6b4c0ac9a0c7807b738592b0f2401f302f980f60bfcff8c757f` |
| Local `flight-evidence-139p.json` | `51c474e91e6043798ae47fe514351db5f53658c03d5d9ff1b95c5514072361a1` |
