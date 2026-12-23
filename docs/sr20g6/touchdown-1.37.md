# SR20 G6 1.37 · Touchdown loads and wheel contact

17–18 December 2026. X-Plane 12.4.5-b1 build 124507. Simulator development only. The [Caldwell comparison](caldwell-1.36.md) establishes the 1.36K baseline, POH references, pilot inputs, flight model settings and acceptance criteria.

**Use [1.37G](#137g-results) for further trials.** The [frame comparison](#checking-brief-peaks) found lower landing peaks on E than K in all ten pairs, including three hot full-flap repetitions. The [new runway series](#rebound-after-the-instrumented-rerun) caught a wheel return at Caldwell on E. G preserved E’s touchdown response and passed 54 normal-speed flights and five separate screens. The pilot scripts and scoring thresholds stayed fixed. Real aircraft gear loads and pilot control forces remain unverified.

## Diagnosis

The [K spring](../../tools/sr20g6/airframe.md#main-gear-in-trial-k) is unchanged from A. Its damper is much stronger. On extension the damping term subtracts from the spring force, which helped prevent intermittent returns to wheel contact. On compression that same term adds to the force. At 1 m/s compression the K damper alone contributes roughly 11.25 kN per main. The peaks were at the initial main-wheel impact, well before nose-wheel contact.

On the cold 100% flap landing J and K arrived at roughly 226 and 229 ft/min down in the last external sample before touchdown. The observed peaks were 1.793 and 2.085 g. On K the latter sample had 16.34 kN of vertical gear force and 12.83 kN of aerodynamic force. At 22 °C K reached 2.049 g. The first few tens of milliseconds contain much of the impact. External samples can miss that pulse.

## Spring and damping trials

Each setting is fixed on both mains. Only the two breakpoints and two damper coefficients may change. In the table the breakpoint specifies the deflection and spring force at the transition to the loaded portion of the spring curve. See the [model derivation](../../tools/sr20g6/airframe.md#touchdown-loads-in-136).

| Configuration | Breakpoint, ft | Force, lbf | Initial rate, lbf/ft | Damping, lbf s/ft | Damping / initial rate, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| K | 0.180000 | 563.73 | 3,131.84 | 771 | 246.18 |
| L | 0.135409 | 256.32 | 1,892.92 | 466 | 246.18 |
| M | 0.135000 | 253.50 | 1,877.75 | 510 | 271.60 |

L preserved the predicted unloading time and number of returns wherever K and L could be compared on the original motion. The 148 historical windows from S136d, S136e and C136h–k had identical comparison results, including inconclusive windows. Motion changed in the simulator. On hot light Caldwell screen L0005 the left main returned for 6.13 ms at 19.38 N. The complete onboard counter caught it. At maximum renewed load the deflection was 16.450 mm and extension rate 64.01 mm/s. The ratio was about 257 ms, above L's cancellation threshold. Replaying this window at the M setting predicts zero renewed load. This is only a diagnostic.

L passed four of five screens and the first four normal flights. Its ISA full-flap peak was 1.765 g. Testing stopped after that landing. The remaining queued jobs were never flown. The failed screen rules out L.

M passed five screens and nine of ten completed normal flights. The cold full-flap peak was still 2.015 g. On the normal-speed hot light Caldwell departure M0013 the left main reloaded for 6.10 ms at 14.07 N. Testing stopped after the next landing. Both spring changes are rejected. Both returns count at the original first liftoff, regardless of duration or load.

## Version 1.37A

The [compression model](../../tools/sr20g6/airframe.md#compression-damping-in-137) varies each main's damping at runtime. K's springs and native damping remain in the aircraft file. Rapid compression follows a shallower force curve. Slow travel and rebound retain full damping. The plugin reads descent rate for initial closure, then each strut's deflection rate. It leaves the nose gear and X-Plane's force calculation, gear flags and instrument outputs alone.

| Component | SHA-256 |
| --- | --- |
| 1.36K and all 1.37 ACF files | `ed83e41e7de0c38b9374dbf49555da75bcfdf03272539dbf2a9df5c8de04aa54` |
| 1.37A plugin | `f642e9b3bf5c2e3373de492e771e57dacd174a5dfe9f19465c2fb0068e52faf2` |
| 1.37B plugin | `66014ef82fdf7a52fb3dee960e464206dcd8d6602ae38c0ed2b67eab106ed851` |
| 1.37C plugin | `2a34b24934f7532e1fd1b2619aa796b890ace016723d5a67f70451ba1b43fdb4` |
| 1.37D plugin | `f8c2ae66dc760626cc79264668b617333b8d6566c6d7d9610b5aa5c2b5c06e7c` |
| 1.37E plugin | `82d4f03ea1e6917c875f0e474d7d4d1bd7acaac5683e990741fd61471191d627` |

On the first cold landing the read-only live samples showed both main coefficients at 5.05 kN s/m near contact, returning to 11.24 kN s/m on rollout. The nose stayed at 4.10 kN s/m. Vertical speed and ground height are approximations to contact geometry on a sloping runway. A change of direction within one flight-loop interval can delay the response until the next update.

## 1.37A normal landing cards

The regular recorder samples the first second after the first observed main-wheel contact. These are the maxima of the recorded normal load factor, in g. Sink is the last airborne sample in ft/min down. All eight landings used 3,150 lb, maximum braking, the same approach and the same gradual brake profile as K. Both landing scripts have SHA-256 `8eb1ee9ec9f60d33d464a8510c251086e28df7f04d5fd0c5d5902d223e736cc0`.

| Flaps | Air | K sink | 1.37A sink | K peak | 1.37A peak |
| --- | --- | ---: | ---: | ---: | ---: |
| 100% | 5 °C | 229 | 227 | 2.085 | 1.710 |
| 100% | ISA | 213 | 216 | 1.786 | 1.749 |
| 100% | 22 °C | 209 | 211 | 2.049 | 1.737 |
| 100% | 30 °C | 205 | 207 | 1.593 | 1.681 |
| 50% | 5 °C | 141 | 140 | 1.676 | 1.466 |
| 50% | ISA | 143 | 143 | 1.658 | 1.556 |
| 50% | 22 °C | 145 | 144 | 1.614 | 1.538 |
| 50% | 30 °C | 145 | 146 | 1.951 | 1.578 |

The mean peak dropped from 1.801 to 1.627 g. The largest absolute difference in arrival rate was under 4 ft/min. All eight 1.37A landings passed the runway checks without a bounce or skid. At 30 °C and full flaps the first K contact sample shows only the left main, followed by a gap of 62 ms until the next sample with both wheels loaded. The first 1.37A contact sample already shows both mains. The higher external reading on 1.37A needs a finer time comparison.

## Newark repetition and 1.37B

1.37A passed 5/5 screens and **39/40 normal runway flights**. All nine cold heavy Caldwell takeoffs passed. The third normal-speed Newark 11 repeat at 3,150 lb, ISA, failed on right-main recontact. On flight 0044 the simulator still showed positive vertical speed throughout the 22.22 ms return. The right main was the only leg supporting the aircraft. These are consecutive frames around the first zero.

| Relative time, ms | Compression, mm | Extension rate, mm/s | Right main, N |
| ---: | ---: | ---: | ---: |
| −6.59 | 7.082 | 27.79 | 11.12 |
| 0 | 7.030 | 29.12 | 0 |
| 14.89 | 7.794 | 30.35 | 14.94 |
| 22.22 | 8.416 | 32.88 | 14.86 |
| 29.05 | 8.154 | 36.03 | 0 |

Measured compression rose while the reported extension rate was still positive. At the first zero, the rebound term just cancelled the spring. It left no margin for that small change of travel. The [B taper](../../tools/sr20g6/airframe.md#compression-damping-in-137) reduces the opposing damping force only during slow extension below the spring breakpoint. It keeps the compression law and approaches full K damping as extension speed increases. The transition at 40 mm/s is an empirical choice informed by the historical traces. There is no wheel flag, force threshold, minimum contact time or airport selection in this model.

The [regression test](../../plugins/sr20g6-field/src/airframe/tests.rs) predicts one continuous unloading on this recorded motion, using the previous frame's damper coefficient. There were 198 historical main-only windows in the development comparison. B eliminated the predicted return on the 1.37A Newark motion. One return remained on motion from the rejected L spring. On 78 windows the first point already lacked support with the candidate curve. Those windows cannot establish a clean departure. Only new simulator flights qualify the change.

## Further rebound trials

All trials used the original first-liftoff rule. A returned load on either main counts regardless of size or duration. The table counts only completed runs. Unflown queue entries contribute nothing.

| Trial | Screens | Normal flights | Rejections |
| --- | ---: | ---: | --- |
| B | 5/5 | 9/10 | Heavy Newark ISA 0014, 34.49 ms on the right main at up to 44.72 N |
| C | 4/5 | 0/1 | Heavy Newark ISA 0003 and 0006, 33.43 and 6.91 ms on the right |
| D | 3/5 | 0/2 | Cold heavy Caldwell 0001 and 0002, 24.48 and 6.03 ms. Heavy Newark ISA 0006 and 0007, one return on the former and two on the latter |

In B the extension rate was falling as the spring load declined. [C](../../tools/sr20g6/airframe.md#rebound-in-137c) let some of the viscous force decay gradually, using recent extension speed per leg. Both Newark returns reached its transient damping limit. [D](../../tools/sr20g6/airframe.md#rebound-in-137d) increased that limit and extended relaxation to the entire rebound curve. It changed the approach to liftoff at both airports. Its strongest return was 80.51 N.

[E](../../tools/sr20g6/airframe.md#rebound-in-137e) restores K's steady extension response and limits relaxation to speeds below 40 mm/s. The plugin has no information about field, weight or rotation cue. Its relaxation state resets at free travel and direction change. This model requires earlier motion history. For A0044 the test seeds it with two earlier measured deflections and rates inferred from the normal load under K's fixed coefficient. The short trace alone does not establish the state before the first sample.

## 1.37E normal landing cards

The average of the eight recorded peaks fell from 1.801 to 1.619 g. The largest fell from 2.085 to 1.746 g. Seven recorded peaks fell. The 30 °C full-flap reading increased by 0.085 g. The same pilot, target speeds and brake profile were used throughout. The last external airborne readings differed by less than 4 ft/min within each pair.

| Flaps | Air | K sink, ft/min | E sink, ft/min | K peak, g | E peak, g | E ground roll error | E total error |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100% | 5 °C | 229 | 225 | 2.085 | 1.744 | +0.32% | −1.89% |
| 100% | ISA | 213 | 213 | 1.786 | 1.746 | +1.63% | −1.24% |
| 100% | 22 °C | 209 | 210 | 2.049 | 1.726 | +1.50% | −1.44% |
| 100% | 30 °C | 205 | 206 | 1.593 | 1.678 | +2.51% | −1.30% |
| 50% | 5 °C | 141 | 140 | 1.676 | 1.482 | +2.27% | +4.58% |
| 50% | ISA | 143 | 143 | 1.658 | 1.552 | +2.68% | +4.34% |
| 50% | 22 °C | 145 | 144 | 1.614 | 1.462 | +3.04% | +4.29% |
| 50% | 30 °C | 145 | 146 | 1.951 | 1.563 | +3.86% | +3.98% |

Both the external and aircraft recorders passed all eight landing cards. The onboard roll error range was +0.26% to +3.83%. No bounce or brake skid was recorded. In the cold full-flap case the sampled peak vertical reaction from the gear fell from 16.34 to 10.91 kN.

## 1.37E departure and contact checks

The primary run `SR20FE_T137e` passed **40/40 normal-speed flights** plus **5/5 development screens**. It used the same cases as K. The heavy Newark repeats were moved forward after the earlier returns. The five screens accelerated only the early takeoff sequence. The normal-speed series retained the original pilot scripts, wheel counters and tolerances. The [Caldwell reference](caldwell-1.36.md) gives the POH interpolation, including the bracketing rows and measured atmospheric conditions.

| Normal-speed takeoffs | Count | Ground roll error | 50 ft distance error | Liftoff KIAS | 50 ft KIAS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 lb | 20 | −0.28 to +2.06% | +0.37 to +2.00% | 74.36–75.01 | 79.34–80.06 |
| 2,600 lb | 12 | +1.35 to +3.49% | +2.57 to +5.58% | 68.16–68.47 | 72.62–73.22 |

At Caldwell 22 and 5 °C, nine 3,150 lb runs averaged 1,613.1 ft of roll and 2,440.3 ft to 50 ft. The POH targets were 1,591.1 and 2,398.6 ft. Liftoff ranged from 74.93 to 75.01 KIAS. Full strut extension followed the first unloading by 26.4–29.6 ft versus 26.0–30.8 ft on K. At Newark 11 and ISA, the three heavy runs rolled 1,711.7–1,714.4 ft. Full extension occurred at 1,753.3–1,755.4 ft versus 1,755.8–1,756.3 ft on K. Full extension is a diagnostic. The scored measurement starts at the original first liftoff.

All 37 takeoffs including the screens had one recorded liftoff and no wheel return. The 40 logged departure windows were aligned to the simulator's flight initializations. Three extra windows at 0024, 0027 and 0028 began with all wheels loaded during repositioning for approaches. The landing counters independently reported zero departures on rollout.

The simulator quit normally. The harness verified restoration and removal of its helpers. All 203 installed E files matched their manifest, and 145 protected entries matched the preflight record. A new package using the tested plugin matched all 203 files and 241 source entries. After verification the six rejected trial copies from this investigation were archived outside the simulator. The 30 inventory entries belonging to those copies matched at their new locations. The remaining 115 matched in place. The main 1.27 aircraft was unchanged. For reproduction follow the [iteration guide](../../tools/sr20g6/iteration.md) with two flight models per frame. Run the reviews against the completed session directory.

| Verification record | SHA-256 |
| --- | --- |
| E build manifest | `ea1d8d053f251b39ab1e0e21c1873bdfe2f80aac092ba3412674922189877ef6` |
| E preflight inventory | `f39820b5d5eccf55d9737a86f895125ba90eb55046aaab0d1647d7e79e66a2a9` |
| E simulator log | `45f8512e572854d3f5280f4adada06220454c8f9af88fa064efa1c983ff06d4f` |
| Harness restoration | `724e31b2c18157e3e62e12292d58b1cc86da9d91287c23dceef706ca91845939` |
| Protected state verification | `111b91bcb46f6929d3e89e0cab1e9e82bee6b10027f141e54f2c0aa8f49373f9` |

~~~powershell
python -B tools/sr20g6/runway_gate.py "$run" --separate-screens --require-independent --require-holdout --require-newark
python -B tools/sr20g6/iteration.py report "$run"
python -B tools/sr20g6/departure_log.py "$run/Log.txt"
~~~

## Checking brief peaks

**The 30 °C full-flap increase was a sampling effect in the repeat comparison.** The standard trace originally showed 1.593 g on K and 1.678 g on E. In the reverse-order repeat it showed 1.493 g on K and 1.672 g on E. The independent observer measured 2.059 g on K and 1.672 g on E in those same two flights. The first two grounded K records carried clock readings at +5.9 and +76.6 ms. The actual frame peak was at +32.1 ms. Each external row combines separate web requests, so its channels need not be simultaneous. The original flights did not have the observer and their precise peaks cannot be reconstructed.

The normal load and the vertical gear reaction both fell in the repeated hot full-flap comparisons. The arrival rate in this section is the downward component of local velocity on the last frame before contact. The earlier tables use the last external airborne sample. Both the measurement and the instant can differ. Peak g and peak vertical reaction are measured independently. They need not occur at the same time.

The aircraft file, plugin binaries, pilot scripts, wheel counters and scoring limits stayed fixed. The change is in [runway scoring](../../tools/sr20g6/landing.md#checking-brief-touchdown-loads). It now checks frame peaks whenever the session has an observer. The original external load, runway distance, bounce, skid and wheel-return checks still apply. The same 2.2 g threshold applies independently to both load measurements. This is a simulator regression limit.

### Matched approaches on Caldwell runway 22

Each approach used 3,150 lb, calm air, the later pilot and maximum braking with the gradual profile. The first hot comparison ran K then E. The second ran E then K. The other seven pairs alternated order. All 18 completed landings passed the original distance and approach checks with no bounce or brake skid. The new frame check flagged three reference landings, all full flap. K's first hot peak was 2.19678 g, below the limit before rounding.

| Flaps | Temperature | K / E runs | K / E down, ft/min | K / E external, g | K / E frame peak, g | K / E gear, kN |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 100% | 30 °C | 01 / 02 | 182.3 / 181.4 | 1.900 / 1.622 | 2.197 / 1.679 | 17.46 / 11.08 |
| 100% | 30 °C | 04 / 03 | 181.9 / 182.2 | 1.493 / 1.672 | 2.059 / 1.672 | 15.64 / 11.11 |
| 100% | 22 °C | 08 / 07 | 187.8 / 187.5 | 1.931 / 1.733 | **2.387** / 1.741 | 19.98 / 12.31 |
| 100% | ISA | 13 / 14 | 193.5 / 192.7 | 1.909 / 1.761 | **2.333** / 1.761 | 19.39 / 12.13 |
| 100% | 5 °C | 05 / 06 | 202.1 / 205.9 | 2.090 / 1.764 | **2.470** / 1.764 | 21.32 / 11.31 |
| 50% | 30 °C | 09 / 10 | 118.0 / 117.4 | 1.998 / 1.609 | 2.156 / 1.609 | 16.22 / 11.26 |
| 50% | 22 °C | 17 / 18 | 117.0 / 117.2 | 1.586 / 1.530 | 1.922 / 1.563 | 13.05 / 10.66 |
| 50% | ISA | 16 / 15 | 115.8 / 115.4 | 1.724 / 1.511 | 1.902 / 1.567 | 12.80 / 10.82 |
| 50% | 5 °C | 12 / 11 | 114.1 / 114.5 | 1.619 / 1.438 | 1.619 / 1.490 | 12.25 / 11.74 |

The first two hot pairs averaged 2.128 g on K and 1.675 g on E. Average peak vertical gear force fell from 16.55 to 11.09 kN. The short pulse on K explains how the slower trace can reverse the comparison. Changing damping again on that evidence would risk losing the departure behavior.

### Hot pair with individual frames

Flights 25–26 in `SR20FE_DETAIL137e` retained each callback, including the first frame at or beyond one second. Both normal-load peaks occurred on the first frame with both mains loaded. The traces start on the left main. Neither lost main contact.

| Full flaps, 30 °C | 1.36K | 1.37E |
| --- | ---: | ---: |
| Downward speed before first main, ft/min | 182.12 | 181.91 |
| External peak, g | 2.014 | 1.685 |
| First main, g | 1.707 | 1.322 |
| Both mains, ms from first contact | 20.287 | 25.696 |
| Peak normal load, g | **2.310** | 1.706 |
| Peak vertical gear reaction, kN | 18.90 | 11.31 |
| Time of peak reaction, ms | 20.287 | 575.653 |
| Frames / largest gap, ms | 106 / 21.69 | 110 / 19.93 |

K rose from 1.636 to 2.310 g in 14.077 ms. E rose from 1.317 to 1.706 g in 5.776 ms. K failed the additional peak check. E passed. Across **three** hot full-flap pairs the mean frame peak fell from 2.189 to 1.686 g (23.0%) and the mean peak vertical gear reaction from 17.33 to 11.17 kN (35.6%). The arrival rates within each hot pair differed by less than 1 ft/min. This small scripted comparison supports retaining E's compression damping.

The detailed observer SHA-256 was `c03fd5b9f238d3bf09409678bc79de326f6d4f815c48423934067209d9e84584`. The test copies retained all 203 files of the corresponding ordinary build. The observer was the only added plugin.

### Heavy Newark repeats and session boundaries

Flights 19–24 used the ordinary `r137e` trial at KEWR 11, 3,150 lb, ISA. All six passed with a single departure per flight in both the raw wheel windows and the cumulative counters. Ground rolls ranged from 1,712 to 1,717 ft (+1.53% to +1.84%). The 50 ft distance errors were +1.99% to +2.04%. No wheel returned to the runway.

* `SR20FE_PAIR137e` completed 01–05 and `SR20FE_PAIR137eB` completed 06–11. Both stopped between flights on low host memory. The summary observer SHA-256 was `dabee9e2227958a504317e585bc46ed784826612936de244a22f10f8bd60d308`.
* `SR20FE_PAIR137eC` recorded a 1.692 g impact on K at 5 °C and half flap. The memory guard ended the session during rollout. The driver lost the connection. This is a rejected flight with no proven stop. `SR20FE_PAIR137eD` never reached readiness. The harness forced shutdown after plugin unload and its 60-second timeout. Restoration, source hashes, protected files and exact name sets verified in both sessions.
* `SR20FE_PAIR137eE` resumed at 12 with a fresh cold half-flap K landing and completed through 24. Memory checks before earlier launch attempts did not start any flights. The comparison uses only completed pairs and retains the three K load failures. Approach repositions that started with all wheels loaded were kept separate from runway departures.

### Reproduce the review

Build [touchdown_probe.cpp](../../tools/sr20g6/tests/touchdown_probe.cpp) as an x64 XPLM plugin. Add the same observer to the two disposable test aircraft under `plugins/TouchdownProbe/64/win.xpl`. Record its hash and all aircraft hashes in each test manifest. Keep it out of the normal trial and the user installation.

After a second airborne, the observer waits for first main-wheel contact. It samples normal g, vertical gear reaction and vertical velocity at the end of each flight-model frame. It buffers a second of readings and then writes the result to the simulator log. Replay, pauses and invalid data reset the measurement. A synthetic plugin test at 100 Hz recovered a one-frame 2.307 g impulse at +30 ms. There are two physics steps per simulator frame, so these readings cannot resolve peaks between callbacks or establish real strut forces.

Use numbered directories in chronological order. Keep every original run and log. The [reader](../../tools/sr20g6/touchdown_frames.py) checks approach starts, contact alignment, coverage and any detailed frame stream. The [comparison](../../tools/sr20g6/tests/touchdown_loads.py) matches adjacent landings in either order, preserves repeat cases and returns code 2 if a flight fails. Review the individual rows for the reference and the candidate.

~~~powershell
python -B tools/sr20g6/tests/touchdown_loads.py "$first" --continuation "$second" --continuation "$resumed" --pair-against 136
python -B tools/sr20g6/tests/touchdown_loads.py "$detailed" --pair-against 136
~~~

## Rebound after the instrumented rerun

E's new result was **39/40 normal-speed flights and 5/5 separate screens**. The eight normal landings produced 789 frames, peak loads of 1.476–1.775 g and no bounce or skid. The full-flap 30 °C case measured 1.677 g at 182.4 ft/min down. The return was on a takeoff. The result remains a failure regardless of its duration, force or the distance score.

* `SR20FE_Impact137e` completed 01–41. `SR20FE_Impact137eB` ran 42–44 before the memory guard stopped the queue. Flight 44, the eighth cold heavy Caldwell departure, returned to the right main for 21.385 ms at 29.28 N. The external trace missed it. The last scheduled E departure, 45 in `SR20FE_T137f`, passed. Score flight 45 with the E aircraft identity, separately from the F tests that followed it.
* `SR20FE_T137f` flights 46–57 used ordinary F and alternated heavy Caldwell 5 °C and Newark ISA. All six Caldwell flights passed. F failed at Newark on 53 (8.209 ms, 10.08 N) and 55 (7.050 ms, 39.25 N). The latter also appeared in the external samples. The remaining F screens and landings were cancelled. F is rejected.

At Caldwell the right tire deflection increased from 10.25 to 12.34 to 13.95 mm while the simulator's total extension rate also increased from 44.47 to 50.46 to 54.11 mm/s. These two channels do not measure the same motion. At the last sample, the first spring segment contributes about 637 N against about 608 N of damping. E leaves damping at K's value above 40 mm/s. Its slow-extension relaxation could not absorb this increase.

### Tire deflection and total extension

The [damper](../../plugins/sr20g6-field/src/airframe/damper.rs) keeps the same compression law, nominal rebound, time constant and maximum coefficient as E. Each main has its own relaxed speed `h` from E and a reference tire deflection `p`. It initializes `p` to the first positive deflection `x` during extension. The value follows decreases immediately and rises more slowly. With extension speed `s`, `u = min(s, 0.04)` and `τ = 771 / 3131.84` seconds, G uses the following steps.

1. Update `h` as in E. Compute the equivalent spring travel `a = τ × max(s, h)`.
2. Limit the extra deflection to `d = max(0, min(x, a) − p)`. Then update `p ← x − max(0, x − p) × exp(−dt / τ)`.
3. Set the coefficient ratio to `min(2, h/u + d / (τ × max(s, 0.04)))`. This limits the extra damping near zero speed. The speed and travel histories reset on reversal, zero travel or controller release.

F used `a = τ × s` and the larger of the speed correction and half the travel correction. Flight 53 exposed a slowing extension with rising deflection. Flight 55 exposed a faster rebound for which half the increment was insufficient. G includes both terms under the same cap. It uses no airport, weight, temperature, contact flag or elapsed time since liftoff. X-Plane still computes all wheel forces and contact flags.

The [recorded-motion tests](../../plugins/sr20g6-field/src/airframe/tests.rs) use the previous frame's coefficient, so a change computed after a return cannot erase it. Flight 44 reproduced the return in E. Both Newark traces failed against F. All three passed against G. The tests also check independent legs, reversal, release and compression. These checks hold motion fixed. The simulator results follow.

## 1.37G results

**54/54 normal-speed flights and 5/5 separate screens passed.** All 49 departures had a single liftoff in the cumulative counters and in the corresponding raw wheel windows. Four additional windows began with all wheels on the ground during repositioning for approaches. The ten landings had no bounce or brake skid. The pilot, atmospheric cases, K aircraft file and thresholds were unchanged. The acceptance limits were ±5% for ground roll, ±7% for total distance and 2.2 g for landing load.

| Normal-speed case | Flights | Ground roll error | Total distance error |
| --- | ---: | ---: | ---: |
| Caldwell takeoff | 22 | −0.08% to +2.82% | +0.39% to +5.35% |
| Newark takeoff | 14 | −0.16% to +2.76% | +0.97% to +5.38% |
| Morristown takeoff | 4 | +0.47% to +3.37% | +0.77% to +5.09% |
| Teterboro takeoff | 4 | +1.08% to +3.02% | +1.22% to +5.62% |
| Caldwell landing | 10 | +0.07% to +3.67% | −2.01% to +4.60% |

Those counts include 15 departures at 3,150 lb and 5 °C at Caldwell and nine at 3,150 lb and ISA at Newark. These runs cover the two observed return conditions. An intermittent return outside the tested runs remains possible.

The ten landings produced 1,097 measured frames and peaks of 1.488–1.774 g. At 30 °C and full flap the three peaks were 1.676, 1.666 and 1.683 g. Mean peak vertical reaction was 11.24 kN. The average frame peak was 1.675 g versus 1.686 on E and 2.189 on K. The small difference between G and E is within the spread of these runs. There is no evidence here to justify another change to landing compression.

### Flight records

* `SR20FE_T137g` ran 46–57 on ordinary `r137g` in alternating Caldwell and Newark order. The governor briefly suspended at zero speed on startup and resumed before the first runway request. Flight data confirmed active ownership throughout the measured runs. The disposable `q137g` copy then ran 58–62 as separate accelerated screens and 63–64 as normal hot full-flap landings.
* `SR20FE_Impact137g` completed the full 40 normal-speed cases, 06–45, on `q137g`. The observer checked every landing. Both G sessions shut down cleanly. The harness verified exact restoration and the installed trial matched all 203 files. The instrumented copy added only the detailed observer. It was archived after verification. The main installation remains at 1.27.
* The [standalone review](../../tools/sr20g6/tests/touchdown_loads.py) scores the two supplemental landings. For the twelve ordinary departures, select the `r137g` cards from `runway_gate.load_session` with a separate screens list and inspect each result from `evaluate`. They are supplemental trials and cannot fill missing cells in the main matrix.

~~~powershell
python -B tools/sr20g6/runway_gate.py "$matrix" --require-impacts --require-independent --require-holdout --require-newark
python -B tools/sr20g6/iteration.py report "$supplement"
python -B tools/sr20g6/tests/touchdown_loads.py "$supplement"
python -B tools/sr20g6/departure_log.py "$matrix/Log.txt"
python -B tools/sr20g6/departure_log.py "$supplement/Log.txt"
~~~

| Record | SHA-256 |
| --- | --- |
| G field plugin | `9b966886e4a166a11d56b9054f32829845a88209f2e50c724a0dbf01bd84fbe6` |
| G trial manifest | `6d863572850cf9e70a527c24df7815408c94573ff0b9cfd484e2f475335d9ac7` |
| Supplemental log | `d7489ff2bf4a5e4b665befb0a50f68d7afcf232721f00d11a9f641a10919151e` |
| Matrix log | `c45ed3f23087cf48a0190d75ced6439463b9803f051fb0544292480d47490f55` |
