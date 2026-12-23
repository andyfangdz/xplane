# SR20 G6 Field Edition 1.36 · iteration, governor and wheel contact

17 December 2026. Simulator development only. The main installation remains on 1.27. The trial plugin SHA-256 is `3d507bc7fe8e4a3667c51ea20865976827c016e6b0a273e4844b8acc2f10f58d`.

**[Caldwell follow-up](caldwell-1.36.md).** The default K changes only the main damping coefficients in the ACF. It passed all 40 normal-speed runway tests, including nine cold heavy Caldwell takeoffs. The [touchdown investigation](touchdown-1.37.md) compares the load peaks, two additional spring trials and the 1.37 plugin using that same K aircraft file.

**Original reference A.** The [whole-knot and gradual braking comparison](#whole-knot-comparison) passed 35 of 36 normal-speed runway tests. A cold, heavy departure returned to the left main for 31 ms. Two repeats passed. Changes to the simulated pilot improved the measured results without changing aircraft forces. They do not establish a physical fix for intermittent wheel contact.

## Iteration benchmark

The [warm-session procedure](../../tools/sr20g6/iteration.md) delivered the next preinstalled build's scored Newark takeoff in **21.29 s median** across nine aircraft switches. The prior cold workflow took **124 s median**. That is **5.8×** for this operation. Both series used KEWR, ISA, 2,600 lb and the revised pilot. The comparison includes an aircraft change, setup, flight through 50 ft, contact scoring, control restoration and result output. It excludes packaging, the final simulator quit and the operator's decision time. The first simulator launch and first scenery load still take their usual time.

| Condition | Session and flights | Wall time in seconds |
| --- | --- | ---: |
| Fresh launch to first normal result | U136a 01, U136b 01 | 123, 125 |
| Fresh launch to first normal result in benchmark | F136a 01 | 119 |
| Warm normal repeat without switching | F136a 03 | 37.47 |
| Warm accelerated repeat without switching | F136a 04 | 20.36 |
| Switch C → B → A → C, three cycles | F136a 05–10, 0011–0013 | 21.17–21.81 |

The three-build queue took 0.018 s to verify and publish. Reviewing thirteen screens took 0.29 s, including three failed flights. A warm same-build repeat improved about 1.84×. The 5.8× figure applies specifically to the repeated build-switch workflow. It does not measure the speed of a full validation matrix.

The test uses the simulation clock, preserves the ground-distance multiplier and restores the 1× request before rotation. Handoff was 42.18–42.48 KIAS for the nine switches. Instantaneous speed varies even with a constant request. At KCDW the ratio of simulated to elapsed time from 50 KIAS through obstacle crossing was 1.1950 and 1.1930 for normal flights 15 and 16. The matching development screens 19 and 20 yielded 1.1925 and 1.1926. This timing comparison does not establish dynamic equivalence.

Accelerated flights are excluded from release scoring. F136a 07, 09 and 0013 caught wheel returns despite passing the speed and distance gates. The report returns exit code 2 and includes each failure in the timing distribution. Use the full session prefix `SR20FE_` in the performance-test folder.

## Governor

Starting the trial directly reproduced a simultaneous clearing of both flags after acquisition on the ground. The plugin reacquired the free pair in the same flight loop with a fresh RPM and pitch seed. U136a, U136b, U136c and F136a all logged this recovery without a suspension. U136c stopped after readiness when the queue was paused for benchmarking. It supplied startup evidence only. A held flag, a partial or repeated reset, a moving or airborne aircraft, or loss after the first two seconds still invokes the quiet period. See [ownership and spring curves](../../tools/sr20g6/airframe.md#main-gear-and-governor-in-136).

## Contact evidence

The [flight-loop trace](../../tools/sr20g6/takeoff.md#departure-trace-in-136) records contact flags, per-wheel load, deflection, deflection rate, local vertical speed and total reaction in the same loop. U136a 02 captured a right-main return for 27.89 ms at Newark with 28.42 N peak. The aircraft was climbing. The strut rate indicated extension while the sampled deflection rose from 5.69 to 6.29 mm. U136a 04 at Caldwell unloaded on the right and returned on the left for 30.38 ms at 24.45 N. This points to a simulator load crossing during extension. The available data do not establish the cause of the deflection changes or the real G6 rebound curve.

The original pilot flew Caldwell departures. The revised pilot flew Newark and Morristown departures and both maximum-braking landings. All six matched departure distances met ±5% ground roll and ±7% total on A and B. Every wheel return still fails, including a single frame. The speed limits remain ±3 KIAS.

| Normal speed | Newark light | Caldwell light | Caldwell heavy | Morristown heavy | Caldwell full flaps | Caldwell half flaps |
| --- | --- | --- | --- | --- | --- | --- |
| A, 1.35 gear | 2/3 | Return | Pass | Pass | Pass | — |
| B, softer spring | 2/3 | Pass | Pass | Pass | Bounce | — |
| C, B spring with more damping | 2/2 | Return | Pass | Pass | Bounce | Pass |
| D, intermediate breakpoint | 1/1 | Return | — | — | Bounce | — |

B returned briefly at Newark for 7.21 ms at 17.19 N. C returned at Caldwell for 13.06 ms at 38.57 N. The C half-flap landing measured +2.80% roll and +4.39% total. At full flaps B and C both lost main contact after touchdown. C went from positive gear load to zero for three flight loops while the struts extended. The network and onboard checks both rejected the landing. The onboard recorder's invalid-roll state now produces a scored rejection. Previously U136b 07 raised an exception in the reviewer. Replaying the preserved file confirms its failed landing and excludes the interrupted roll from distance acceptance.

| Package | Aircraft SHA-256 |
| --- | --- |
| r136a | `c2f0b571dbfd59493274313de25420894bd999884ca2a1140562b4d48aeada19` |
| r136b | `e4b365caa660f40917979bc96c739be53b227b7adb3d159e1dfc6f90158bdb51` |
| r136c | `2228f293683e5d409bc97007d57b06de1bfaf7db685f1f8a5a4edb4288b6ca63` |
| r136d | `4082f312a13e3f912a6454e35625a6ac20110918d5be1414d40b3044a1d9b54c` |

F136a 21 returned to the A curve in the same session as C. Its full-flap landing kept continuous contact with peak 1.74 g, roll −0.59% and total −1.83%. Both B and C are unsuitable for promotion. A remains the default when packaging. The named curves reproduce all three earlier ACF hashes.

U136d 01 reproduced the full-flap bounce on D. Network roll and total errors were −0.36% and −1.88%, but the recorder caught a loss of both mains between network samples. U136d 02 returned for 26.79 ms at 18.02 N on the light Caldwell departure. U136d 03 passed the light Newark departure at +0.94% roll and +6.48% total. D also stays experimental. The initial runway-to-approach reposition produced a spurious departure trace with nose contact, excluded from the comparison. The onboard counters were evaluated over the individual flight windows.

The fixed-motion replay narrowed the candidate settings quickly, but the flight results show why it cannot close the issue. A different spring curve changed the motion enough to produce a return absent from the replay. Further discrimination needs an independent constraint such as measured suspension travel or a controlled simulator comparison of surface and frame pacing. Keep the contact and distance limits unchanged.

## Solver and main-gear comparison

In `SR20FE_S136a`, A flew with six flight-model iterations per frame. One of two original-pilot light Caldwell departures returned for 7.11 ms at 2.47 N peak. The revised light Newark and original heavy Caldwell departures passed. All four passed distance and speed checks. Six iterations did not eliminate the contact event. The subsequent comparisons used the saved setting of two.

In `SR20FE_S136b` flights 0001–0006, E, F and G used [linear springs](../../tools/sr20g6/airframe.md#main-gear-and-governor-in-136). All three passed the original light Caldwell screen. They returned to the runway once, twice and twice respectively with the revised Newark pilot. These two cases differ in both field and pilot, so the contrast cannot isolate runway roughness. Keep A as the packaging default. The three alternatives use the same plugin as A.

| Package | Aircraft SHA-256 |
| --- | --- |
| r136e | `8937abc2c04432944109fdd2ba6c982c6a4c9f472cc9dfceaaceb1d20fe09835` |
| r136f | `3e6503b3e3dcd6d26fdeb405e49843034413004f8a2245158afbd0274efabe83` |
| r136g | `26b16081db9b6746d2e477bdffead14322adad8658a36f897d1c35ab9054e13a` |

## Light departure technique

The revised light pilot lifted off around 67.7 KIAS in the six-iteration Newark run. The 2,600 lb short-field table calls for about 69 KIAS. Flights 0007–0011 explored delaying the rotation cue by 1.25 kt. On E, holding the standard rotation pull and increasing the climb reference to 8.65° gave a clean departure. Raising the rotation input from 0.15 to 0.23 brought the wheels back down for 69 ms. On A at Newark, moving the cue alone left total distance 6.54% long. With the 8.65° reference it was 5.08% long. The same inputs gave +4.30% at Caldwell.

Freeze those two inputs as the [later pilot](../../tools/sr20g6/takeoff.md#later-rotation-at-2600-lb). All four follow-up screens on A passed (0012–0015, Caldwell 5 and 30 °C, Morristown and Teterboro ISA). Across all 15 screens the median runner time was 21.29 s. Four flights failed on wheel contact. The screens, including the successful ones, are excluded from normal-speed verification.

## Normal-speed runway comparison

The first 23 normal-speed flights in S136b (0016–0038) used A, the later pilot and standard braking. All 15 takeoffs passed, including three light ISA departures each at Newark and Caldwell. The seven other passes were landings. The full-flap hot case failed the onboard roll check. None of these flights lost and regained wheel contact. Both contact checks and the original ±5% roll, ±7% total and ±3 KIAS gates still apply.

### Full-flap braking

S136b 0031 at 30 °C had a 902.44 ft ground-roll reference. The external samples indicated 946.54 ft (+4.89%) over a touchdown bracket 6.18 ft wide. The flight-loop recorder measured 949.55 ft (+5.22%). Keep the rejection. Both mains skidded about 1.02 s after touchdown. Pedal demand fell from about 0.68 to 0.02 and needed 2.11 s from touchdown to reach 95%. At ISA the nose touched at almost the same time (0.58 versus 0.59 s), pressure reached 95% at 1.24 s and neither main skidded. Flight 0037 at 22 °C also registered skid, although roll passed at +3.54% on the recorder.

The [gradual pilot](../../tools/sr20g6/landing.md#maximum-braking-comparison-on-136) reduces the pedal rate from 1.5 to 0.8 full strokes per second on full-flap landings. The slower ramp spreads the demand over the initial wheel unloading and flap retraction. It senses no tire load or target stopping distance. The same release response to skid remains active. This is an input to the test pilot. The plugin and all aircraft coefficients remain unchanged.

| Temperature | Standard flight | Standard recorder roll | Gradual flight | Gradual recorder roll | Standard / gradual peak skid |
| --- | --- | ---: | --- | ---: | --- |
| 30 °C | B31 | +5.22% | C90 | +2.89% | 1 / 0 |
| 22 °C | B37 | +3.54% | C91 | +2.08% | 1 / 0 |
| 5 °C | B35 | +0.18% | C92 | +0.37% | 1 / 0 |
| ISA | B18 | −0.76% | C93 | +1.37% | 0 / 0 |

The paired flights show the tradeoff. Standard inputs already met the distance gates in the cooler cases, and slowing the pressure rise added about two percentage points at ISA. Three of four standard full-flap flights recorded skid. With gradual inputs all four initial flights reached 95% brake demand 1.72–1.82 s after touchdown. C118 at 30 °C and C119 at ISA repeated the result at +3.06% and +1.58% roll. All ten gradual-profile landings, including all four half-flap controls, kept continuous contact with no recorded skid. The largest half-flap recorder error was +4.11% (C94). The strut, tire and pedal-force calibration remains unverified against a real aircraft.

### Newark 11 at 30 °C

The later pilot reproduced a return on the right main twice at 2,600 lb. C103 passed the external wheel-sample check. The onboard counter caught both departures and the flight-loop trace preserved the return. C113 also failed the external check. The first-liftoff distances, not the final departure, are scored.

| Flight | First roll | First speed | Return | Peak reaction | Right deflection change | Integrated right rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C103 | 1,174.8 ft | 68.53 KIAS | 69.7 ms | 226.6 N | +8.10 mm | −5.87 mm |
| C113 | 1,171.7 ft | 68.47 KIAS | 71.5 ms | 220.1 N | +7.48 mm | −6.56 mm |

In both cases the aircraft was climbing at about 0.23 m/s at peak reaction. From the first unloaded frame to peak right-main deflection, the displacement and integrated rate disagree by 13.98 and 14.04 mm. See `main_travel` in [the log extractor](../../tools/sr20g6/takeoff.md#departure-trace-in-136), events 11 and 21 in S136c (one-based, including repositioning events). The evidence does not distinguish ground geometry, the tire contact model or different signal reference points. The repeatability makes this a useful case for validating any proposed gear change.

The four-airport comparison follows the [1.35 validation](validation-1.35.md#reproducing-the-comparison). Before S136c started, four Westchester jobs were set aside because that runway had already failed the level-runway criterion. No S136c Westchester flight was flown. All flown normal-speed cases count.

### Whole-knot comparison

C119b screened a 63 KIAS cue and an 8.5° climb reference. These are round values slightly below the earlier light inputs, chosen after the two hot Newark returns. The sensitivity check passed at +2.30% ground roll and +3.72% total. It remains an accelerated diagnostic. Session D then used the fixed inputs across all four fields at normal speed. There is no feedback from distance, wheel state, airport or temperature. The heavy control inputs are unchanged, with new flights for all ten heavy conditions. The same ten gradual landings are used so that only the departure pilot varies in this comparison.

| Whole-knot departures and gradual landings | Passed | Ground roll error | Total distance error |
| --- | ---: | ---: | ---: |
| Light takeoff | 14/14 | +1.45 to +3.68% | +2.58 to +5.58% |
| Heavy takeoff | 11/12 | −0.42 to +2.25% | +0.38 to +1.94% |
| Full-flap landing | 6/6 | +0.05 to +2.51% | −1.93 to −1.21% |
| Half-flap landing | 4/4 | +2.02 to +3.93% | +4.03 to +4.53% |

These are the external distance measurements. The onboard contact and landing roll checks also apply. D201, D211 and D224 passed the hot light Newark case. This was a case used to select inputs. Independent Morristown and Teterboro runs passed at both weights and temperatures. All light liftoffs were 68.17–68.50 KIAS against about 69. The 50 ft speeds were 72.61–73.20 KIAS against 75. The smallest margin was 0.61 kt at Morristown (D207). The distance at 69 KIAS remained 4.65–5.99% beyond the nominal roll. This is a separate diagnostic since the airplane had already lifted off. Heavy liftoffs were 74.27–75.00 KIAS, with 79.34–80.05 KIAS at 50 ft.

### Cold heavy Caldwell departure

Flight D220 at 3,150 lb and 5 °C returned to the left main for 31.5 ms with peak reaction 46.81 N. Both contact checks rejected it. The same inputs passed on B33, D225 and D226. All four used the 71 KIAS cue, 6° climb reference and original heavy settings of the revised pilot. The failed flight first lifted at 1,605.1 ft and 74.83 KIAS. The clean repeats first lifted at 1,613.6 and 1,614.1 ft. Keep all four. The D log has 26 departure windows and one return, at window 20.

The standard driver registered the cue 0.4 ms after the estimated speed crossing on D220, compared with 24.6 and 27.5 ms on D225 and D226. S136e tested [crossing interpolation](../../tools/sr20g6/takeoff.md#timing-sensitivity) without the 40 ms lead. Cold heavy screen E301 and hot light screen E302 passed. Cold heavy screen E303 recorded a 24.2 ms **right** main return at 44.49 N. Cold heavy E310 passed at normal speed. Timing alone does not explain the returns. This incomplete sensitivity series stays outside the 36-flight result.

Keep A and both original pilot controls. A physical change needs independent evidence of wheel load, strut displacement versus velocity and runway contact geometry. Varying spring settings or moving the cue until one departure misses the disturbance would not validate the model across surfaces.

### Review commands

B, C and D identify sessions `SR20FE_S136b`, `SR20FE_S136c` and `SR20FE_S136d` respectively. Flight numbers are the four-digit directory prefixes. Use the performance-test directory as `$runs`. The comparison command returns exit code 1 because earlier controls failed. Check `braking.standard`, `braking.gradual` and `braking.whole` separately. Shared flights count once in the flight total. The 16 screens, including four rejections, remain in `excluded_screens`.

~~~powershell
$b = Join-Path $runs SR20FE_S136b
$c = Join-Path $runs SR20FE_S136c
$d = Join-Path $runs SR20FE_S136d
python -B tools/sr20g6/iteration.py report "$b"
python -B tools/sr20g6/runway_gate.py "$b" --continuation "$c" --continuation "$d" --separate-screens --compare-brakes --require-independent --require-holdout --require-newark
~~~

The three sessions contain 73 unique normal-speed runway flights. Standard braking with the 63.25 KIAS light pilot passed 34/37. Gradual braking with those same departures passed 37/39. The whole-knot pilot and gradual braking passed 35/36. Do not add those denominators because they share flights. To review the timing experiment as well, append `--continuation "$runs/SR20FE_S136e"` to the runway command. That adds three screens and one normal-speed departure. The timed series is incomplete by design.

| Driver | SHA-256 |
| --- | --- |
| B and C normal-speed takeoffs | `de45a6d758bbc450c2197973f2d9b9e2c8210e89679264f9882e3d85263d3c8e` |
| D normal-speed takeoffs | `890cb0d5760543772e59024f55d06f512a26e1070fc27ad646c6989f0a8fa4d3` |
| E timing check | `8a4a8cf3005ab923a4904d9b75d87e7d37016d2ff1146937d9f258f1f5ee5c41` |
| Standard landings | `1bd1242a9b7003cf36177bc66d54bea68cd71831363f8313d1f5052190aba09c` |
| Gradual landings | `8eb1ee9ec9f60d33d464a8510c251086e28df7f04d5fd0c5d5902d223e736cc0` |

### Power-on stall regression

C120–C122 used the 3,150 lb aft CG, clean configuration and 0.75 power lever. The scripted pilot held the break inputs for 1.5 s with neutral aileron and rudder. All three passed the stall check. Roll changes were 1.88°, 2.17° and 2.97°, with confirmed recovery after 11.89–12.39 s. These checks cover one configuration of the reference aircraft. Use `python -B tools/sr20g6/stall_gate.py` with all three flight directories.

## Verification

For the follow-up, 252 tool tests, 10 force-response tests and the harness checks passed. The revised reviewer reproduced all four misses in the earlier 54-flight 1.35 dataset. Sessions S136a through S136e all quit cleanly and restored their snapshots. All 90 protected entries and 811 installed file hashes across A, E, F and G matched after compression. E, F and G occupied about 83 MiB less in total. The final timing session rechecked the 90 entries and all 202 files of A after shutdown.

### Earlier verification

253 Rust tests, the separate long electrical sweep, 241 tool tests, 10 force-response tests, 114 headless host scenarios and the compiled plugin contract passed. The harness tests covered preflight, process identity, shutdown and record replacement. In F136a all 69 saved-state checks and the three 202-file manifests matched after shutdown. U136d also recovered the paired startup reset. After clean shutdown and NTFS compression, all 74 saved-state checks and all 809 trial manifest entries matched. The full performance matrix, real control-force calibration and pilot evaluation remain open.
