# Caldwell cold departure investigation · SR20 G6 1.36

17 December 2026. X-Plane 12.4.5-b1 build 124507, simulator development only. The installed main aircraft remains 1.27. The normal-speed comparisons used the same runway setup for each condition, control laws, two flight models per frame and acceptance criteria.

**Use r136k for new 1.36 trials.** It passed **40/40 normal-speed flights** and five separate accelerated screens in `SR20FE_C136k`. The normal flights covered all 28 required runway conditions. The only changes to the reference ACF were the two main damper coefficients, from 290 to 771 lbf s/ft. The plugin, pilot code, contact counters and pass limits were unchanged in this investigation. Keep the original A aircraft and all rejected flights for comparison.

## Normal-speed results for K

At Caldwell, runway 22, 3,150 lb and 5 °C, all **nine** departures had exactly one liftoff. Flights 0006, 0008, 0012, 0016, 0021, 0024, 0041, 0043 and 0045 sampled the 71 KIAS cue 1.19–22.52 ms after the interpolated crossing. The original D220 event was at 0.36 ms. The sample covers early and late cues but does not replicate that exact timing.

| Cold, heavy Caldwell | POH target | Mean | Range |
| --- | ---: | ---: | ---: |
| Ground roll, ft | 1,591.1 | 1,613.7 | 1,612.0–1,615.9 |
| Total through 50 ft, ft | 2,398.6 | 2,440.4 | 2,440.3–2,440.6 |
| Liftoff, KIAS | 75 | 74.99 | 74.94–75.03 |
| 50 ft, KIAS | 81 | 80.06 | 80.06–80.07 |

At the rotation cue the mass was 1,428.37–1,428.38 kg and CG offset was +0.1127 m. The first two stations held 181.44 and 104.33 kg. Each tank started with 76.20 kg. The placard mixture setting was 0.9505–0.9506. The engine produced 2,702.45 rpm, 28.79 inHg and 20.09 GPH at the cue. The tests used no wind and 50% flaps.

**Independent check on extension.** A larger damper can unload the wheels while the gear still has compression. At first unloading the recorded vertical speed was positive, +0.097 to +0.102 m/s. In the external samples, 197–234 ms separated the upper end of the liftoff bracket and the first sample after the last positive main deflection. At that later point the aircraft was at 75.40–75.50 KIAS and 1,640.2–1,644.6 ft (+3.09% to +3.37%). This check does not replace first liftoff or establish actual tire clearance above the simulator surface.

| Normal-speed flights | Count | Ground roll error | Total distance error |
| --- | ---: | ---: | ---: |
| 3,150 lb takeoffs | 20 | −0.27% to +2.47% | +0.38% to +2.04% |
| 2,600 lb takeoffs | 12 | +1.48% to +3.41% | +2.59% to +5.64% |
| 50% flap landings | 4 | +2.16% to +4.11% | +4.13% to +4.56% |
| 100% flap landings | 4 | −0.25% to +2.39% | −2.03% to −1.23% |

Caldwell used 5 °C, ISA, 22 °C and 30 °C. Newark, Morristown and Teterboro each used ISA and 30 °C at both takeoff weights. Newark's heavy ISA and light 30 °C points each passed three times. At Caldwell, every landing passed the onboard and external distance checks without a recorded bounce or skid. The largest onboard roll error was +4.33%.

**Tradeoff.** Sampled peak landing load reached 2.085 g at full flap and 5 °C, up from 1.793 g on J. Full flap at 22 °C reached 2.049 g on K. Both are below the 2.2 g test limit. Touchdown loads depend on sink rate and sampling, and the coefficient is an estimate. Check landing feel and measured strut response before drawing conclusions about the real G6. These finite tests cannot rule out a rare event on another runway, loading, frame rate or pilot input.

The final log has 37 takeoff traces, 32 normal and five screens. Each has zero returns and matches one departure in the full-flight recorder. Windows 19, 21 and 22 are repositioning into air starts for landings 0023, 0026 and 0027. They begin with all three wheels loaded. The largest absolute individual wheel-load error from replaying the K formula over its own takeoff traces was 0.55 N. No return was filtered out for being brief or small.

## Why a wheel unloaded twice

On [D220 and E303](validation-1.36.md#cold-heavy-caldwell-departure), both mains became unloaded during extension while at least one strut still had positive deflection. The vertical wheel reaction in the recorded frames is closely reproduced by the [two-segment spring and damper](../../tools/sr20g6/airframe.md#main-gear-under-light-load-in-trial-h). On extension the damping term opposes the spring. When both calculated reactions fall to zero the first liftoff is recorded. A subsequent positive load can occur during a climb if the deflection grows again or support transfers to the other main.

The reference spring and damping reproduced the two returns in the 30 S136d and S136e trace windows. The largest absolute error across individual main loads was 0.51 N or less. D220 briefly unloaded the left main at 3.362 mm of compression and 36.44 mm/s extension. Its measured load then rose to 46.81 N. E303 unloaded the left main and transferred to the right, peaking at 44.49 N. These recordings identify a force cancellation. They cannot establish why the deflection and integrated rate diverge, or establish a real aircraft spring curve.

## Candidate settings

| Configuration | Main damping (lbf s/ft) | Initial rate (lbf/ft) | Predicted support at D220 first liftoff | At E303 first liftoff |
| --- | ---: | ---: | ---: | ---: |
| A, reference | 290 | 3,131.84 | 0 N | 0 N |
| H, reduced damping | 275 | 3,131.84 | 7.42 N | 0.14 N |
| I, steeper initial spring | 290 | 3,302.67 | 7.82 N | 0.14 N |
| J, increased damping | 466 | 3,131.84 | 0 N | 0 N |
| K, critical damping at the full-travel slope | 771 | 3,131.84 | Unbracketed | Unbracketed |

H and I predicted a single departure on each of those 30 frozen trajectories, moving first unloading 37.3 ms later on D220 and 30.2 ms later on E303. The 0.14 N margin on E303 is small enough that rounding deflection to 0.01 mm changes the result. The regression test uses the original 0.001 mm precision. The live review checks native wheel flags and counter changes at their original precision with no minimum force or duration.

The [J calculation](../../tools/sr20g6/airframe.md#main-gear-in-trial-j) predicts first unloading 6.7 ms earlier on D220 and 57.3 ms earlier on E303. Of 30 windows, only 18 capture a loaded start and unloaded end with J. Those 18 include D220 and E303 and predict no return. The other 12 are inconclusive.

The [I calculation](../../tools/sr20g6/airframe.md#main-gear-in-trial-i) holds the ratio of damping to initial spring rate at the H value and restores A damping. Only the two main spring breakpoints change in the ACF compared with A. This preserves the original loaded line above 0.188561739 ft. It does change partial-load response in all regimes. No changes were made to the wing, nose gear, tire pressure, brakes, powerplant, pilot timing or contact recorder.

## Trial H

In SR20FE_C136h the four cold heavy screens and six normal-speed cold heavy departures passed. Fast hot light Newark flight 0003 returned to the right main for 34.1 ms at 26.52 N. Normal-speed flights 0009 and 0013 passed. Cold half-flap landing 0023 skidded on the left, taking 2.43 s after touchdown to reach 95% brake pressure. Its roll errors were +6.08% external and +6.59% onboard. The trial stopped after 0025 with 19/20 normal flights passing. The remaining queued flights were never flown. Keep H experimental.

## Trial I

In SR20FE_C136i all three screens and 18/19 normal flights passed. All five normal cold heavy departures passed with 74.96–75.04 KIAS at liftoff and 80.04–80.05 KIAS at 50 ft. Both cold half-flap landings passed with no recorded skid. On 0021 at Caldwell, 2,600 lb and 30 °C, the left main returned for 52.2 ms at 30.13 N. The flight-loop recorder caught a return between the external samples. The session ended after landing 0022. Keep I experimental.

## Trial J

The ACF comparison against A shows only `_gear/1/_damp` and `_gear/2/_damp` changed from 290 to 466. The remaining package differences are guides. This coefficient applies at every airspeed, location, weight and temperature. In SR20FE_C136j the four screens passed, two cold heavy Caldwell departures with different cue timing and one hot light departure each at Newark and Caldwell.

Flight J0007 (window 6) repeated the hot light Caldwell condition that failed on I. The left strut compressed from 3.20 to 5.73 mm during the first 55 ms after liftoff. Both mains stayed unloaded. Applying the A formula to this motion predicts a return peaking at 27.06 N on the left. That comparison illustrates the contribution of damping even when the reported deflection increases. It cannot predict the motion the original gear would have produced. J0009 (window 7) was a normal cold heavy departure whose rotation cue arrived 3.0 ms after the interpolated crossing.

J0024 (window 20) gives a second example at the requested cold, heavy condition. At +54.9 ms the right strut had 7.004 mm of compression and an extension rate of 72.27 mm/s. The A curve predicts a 14.26 N return after one zero-load frame. The actual J wheel reactions remained zero.

At Newark, 3,150 lb and ISA, J0030 (window 25) failed. The right main carried 14.525 N during a 13.67 ms return. In that frame vertical speed was +0.154 m/s, deflection was 2.984 mm and extension rate was 17.94 mm/s. The external samples missed this event. The recorder and the replay of the J curve both caught it. J0044 passed. J0045 (window 40) had two right-main returns of 54.44 and 6.84 ms with peaks of 36.68 N and 0.065 N. Both count.

**J passed 39/41 normal flights** with complete field and temperature coverage. At cold heavy Caldwell, 10/10 passed with ground roll 1,611.3–1,616.4 ft (mean 1,613.3) and total 2,439.2–2,439.8 ft (mean 2,439.5). The rotation cue was sampled 3.0–31.9 ms after the estimated crossing. Liftoff was 74.93–75.01 KIAS and speed at 50 ft was 80.04–80.06 KIAS. All eight landings passed with no recorded skid. J is unsuitable for promotion given the two Newark failures.

The 40 J log windows match 37 takeoffs and three transitions from a stopped runway aircraft to an airborne approach. The latter start with all wheels loaded and follow the air-start log messages for 0023, 0026 and 0027. No takeoff was removed. The maximum individual load error over the 37 takeoff windows was 0.54 N with the J curve.

## Trial K

At the J0030 peak, cancellation requires about 521 lbf s/ft. An intermediate 545 lbf s/ft predicts a single unloading on D220, E303, H0003, I0021 and J0030, but still predicts one return on J0045. That option was only evaluated on saved motion.

The [full-travel calculation](../../tools/sr20g6/airframe.md#main-gear-in-trial-k) gives 771 lbf s/ft. Of 104 main-wheel windows from S136d, S136e and trials H, I and J, only 26 capture a loaded start and unloaded end at this setting. These include H0003, I0021, J0030 and J0045. All 26 predict one unloading. The other 78 include **both original Caldwell failures**. They give no reliable prediction of the number of departures. Live trials are essential.

## Lineage

All trials used the reference [1.36 plugin](validation-1.36.md). Each normal-speed takeoff used `--pilot later --light-rotation whole`. Each landing used `--pilot later --maximum --brake-profile gradual`. Screens requested accelerated time only before the handoff at 42 KIAS. The second screen included the interpolated cue previously used in E303. All normal flights used the original sample clock. The 5 °C case uses KCDW 22, 3,150 lb, 50% flaps, the 71 KIAS cue and the heavy POH targets of 75 KIAS at liftoff and 81 KIAS at 50 ft. Acceptance remains ±3 KIAS, ±5% ground roll, ±7% total distance and no wheel return.

The software uses [POH 11934-005, Reissue A with TC 21-01](../../tools/sr20g6/poh/README.md), [takeoff distances](../../tools/sr20g6/poh/ground.csv) and the [test technique](../../tools/sr20g6/takeoff.md). For the cold run the bracketing temperatures are 0 and 10 °C. The ground roll and total pairs in feet are 1,503/2,273 and 1,623/2,443 at sea level, 1,653/2,491 and 1,784/2,675 at 1,000 ft. Linear interpolation first by temperature, then by pressure altitude at 5.034 °C and 177.78 ft gives 1,591.1 ft and 2,398.6 ft. Errors use `100 × (measured − target) / target`.

| Trial | Aircraft SHA-256 |
| --- | --- |
| r136a | `c2f0b571dbfd59493274313de25420894bd999884ca2a1140562b4d48aeada19` |
| r136h | `100ea65b891d16f03b5822769fad60c38993f12943253e3b9afb25dea22da7e1` |
| r136i | `88dfd40a3dd00e6283e7f2ee0efcd5000d70e325a0ebc09948484de792394e40` |
| r136j | `243e9f763ad5a6935fd987199107f37f7dc2b29c73938d1c7f532083d226bc7f` |
| r136k | `ed83e41e7de0c38b9374dbf49555da75bcfdf03272539dbf2a9df5c8de04aa54` |

The SR22 donor ACF SHA-256 is `31093ea62ab7276135b71bc2c539a55da9f814401b89752ee7b1f9f1667e08c1`. The 1.36 plugin SHA-256 is `3d507bc7fe8e4a3667c51ea20865976827c016e6b0a273e4844b8acc2f10f58d`. The takeoff and landing scripts match the [E driver and gradual landing hashes](validation-1.36.md#review-commands). The normal takeoffs leave interpolation off.

## Verification

The hidden harness checks passed before the simulator sessions. Each session quit cleanly and passed protected-state verification. After NTFS compression, 812 files across H, I, J and K matched their manifests and all 110 protected entries matched their preflight state. The main 1.27 ACF SHA-256 remains `0c5094709b6c863cae9d2fa07a66ed7a4f2dca8df33801ac8cc60711efd16990`.

The default package rebuild reproduced K, including the exact ACF and plugin. Of 203 files only the two updated guides differed. The 257 tool tests and 10 force-response tests passed. The final review found no pending flight cards. The C136k session retains the flight evidence. Its separate review includes the calculated wheel plots, screen report, frozen-motion comparison and normal-flight review.

## Reproduce the review

Set `$trials` to the installed Field Trials directory and `$runs` to the performance-test directory. The original logs contain two returns. Computed loads from other aircraft are predictions on the same samples. Review each new session separately to keep the aircraft and pilot identities intact. Substitute the suffix h, i or j to see the rejected trials.

~~~powershell
$aircraft = 'a','h','i','j','k' | ForEach-Object { "$trials/r136$_/SR20_G6.acf" }
python -B tools/sr20g6/gear_screen.py --log "$runs/SR20FE_S136d/Log.txt" "$runs/SR20FE_S136e/Log.txt" --acf @aircraft
$run = Join-Path $runs SR20FE_C136k
python -B tools/sr20g6/iteration.py report "$run"
python -B tools/sr20g6/runway_gate.py "$run" --separate-screens --require-independent --require-holdout --require-newark
python -B tools/sr20g6/departure_log.py "$run/Log.txt"
~~~

To repeat the primary case through the [hidden Field session](../../tools/sr20g6/iteration.md), use `-FieldTrial r136k -FlightModelsPerFrame 2 -TextureResolution 1 -CheckMemory`. A normal-speed queue entry for that session follows. Give every repeat a unique output directory.

~~~json
["takeoff.py", "--weight", "3150", "--field", "KCDW", "--oat", "5", "--pilot", "later", "--light-rotation", "whole", "--port", "8097", "--out", "{run}/cold-heavy-01", "--acf", "Aircraft/SR20 G6 Field Trials/r136k/SR20_G6.acf", "--version", "136"]
~~~
