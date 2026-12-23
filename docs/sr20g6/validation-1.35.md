# SR20 G6 Field Edition 1.35 · runway and handling validation

16–17 December 2026 · X-Plane 12.4.5-b1 · simulator development only

**Keep 1.35 in Field Trials.** The selected build passed 50 of 54 runway tests. Every run met the project’s tolerances for distance and speed relative to the POH. All 15 landings passed with continuous main-wheel contact. Four departures recorded brief wheel returns. The no-return criterion remains in force. Leave the main installation on 1.27.

## Results

| Series | 1.34 | 1.35 |
| --- | ---: | ---: |
| Revised pilot, Caldwell, matched cases | 20/24 | 24/24 |
| Revised pilot, Morristown | 6/6 | 5/6 |
| Original pilot, Caldwell, matched cases | 5/8 | 7/8 |
| Teterboro and Newark | — | 7/8 |
| Additional Caldwell repeats | — | 7/8 |

The same 38 cases used for the [1.34 comparison](validation-1.34.md) improved from 31 to 36 passes. The 1.35 checks add flight-loop contact counts and a second landing distance measurement. The eight additional Caldwell flights count toward the overall result, including the failed original-pilot repeat. The 1.35 reviewed pilot totals are 40/42 revised and 10/12 original. The two pilot totals include every flight in the table. Earlier diagnostic runs are separate.

The [local POH tables](../../tools/sr20g6/poh/ground.csv) use P/N 11934-005 Reissue A with TC 21-01. The review interpolates at the measured pressure altitude and OAT. Limits remain ±5% for ground roll, ±7% for distance over 50 ft, ±3 KIAS at both takeoff speed points and maximum absolute slope 0.2%. Any wheel return on departure or loss of both mains after landing fails the card. Each landing must pass on both the network samples and the simulator recorder. Both use the same simulated motion.

| Takeoff weight | Runs | Liftoff KIAS | 50 ft KIAS | Roll error | Total error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,600 lb | 19 | 66.98–67.93 | 72.22–73.49 | −3.37 to +1.27% | +1.21 to +6.70% |
| 3,150 lb | 20 | 74.17–75.00 | 78.83–80.05 | −0.82 to +2.30% | −1.99 to +1.94% |

The light aircraft still leaves the runway below the 69 KIAS reference. Its slowest crossing was 0.22 kt above the lower bound. P45 used almost all the total-distance allowance. On landing, the largest external roll error was −4.45% at P10. The largest recorder error was +4.61% at Q31. These results apply to dry, calm scripted runs near sea level. They do not establish performance in crosswind, on grass or at high density altitude.

## Brief returns during rotation

| Run | Field | Pilot | Weight | Duration, ms | Peak gear reaction, N |
| --- | --- | --- | ---: | ---: | ---: |
| P12 | Caldwell | Original | 2,600 | 13.29 | 19.82 |
| P49 | Newark | Revised | 2,600 | 6.87 | 11.78 |
| Q34 | Caldwell | Original | 3,150 | 5.86 | 0.45 |
| Q43 | Morristown | Revised | 3,150 | 6.10 and 5.74 | 8.98 and 15.89 |

All four were at standard temperature. In Q43 the network saw only the second return. The first liftoff bracket was 1,732–1,737 ft and the last was 1,749–1,752 ft. The three other flights looked clean at network sample rates. The plugin now records each continuous contact's time and peak vertical gear reaction and keeps the values until the next contact. Durations are estimates at flight-loop resolution. A gap in network coverage can hide a return's load, even when the count is known. The reviewer lists unresolved intervals explicitly. Neither duration nor load can turn a rejection into a pass.

With only main damping changed from 320 to 290, the longest return in this series fell from 104 to 13 ms and the highest peak from 58.5 to 19.8 N. The affected cases changed too. There is no measured G6 force versus travel or rebound curve to distinguish residual simulator contact switching from physical tire behavior. More fitting to specific runway positions could move the problem between cases. Preserve the counters and compare the timing to an independent gear response measurement before claiming a fix.

### Timing correction after the initial review

The first network reading with three unloaded tires can follow a complete liftoff and return. P12's counter advanced during the 1,008.01–1,012.31 ft interval. At the end of that interval the sampled gear state already showed one wheel back on the ground. Using the earlier interval changes its roll from 1,015.53 to 1,010.16 ft and liftoff speed from 67.20 to 67.08 KIAS. The appendix uses the corrected figures. Q34's last departure is one sample later than the first. P49's two departures fit in one interval. The readings cannot resolve their individual times.

The scorer now uses the earliest evidence for the first departure and retains the last departure separately. The new review keeps both the network and flight-loop brackets. Replaying both 54-flight sets also moved first liftoff earlier in O39 and O45. All nine rejected flights across N/O and P/Q still failed the wheel check. No raw trace was edited.

## What changed

* The main [spring and damping settings](../../tools/sr20g6/airframe.md#main-gear-and-installation-loss-in-135) use 0.18 and 0.26 ft reference deflections and damping 290. Unloaded track, wheelbase, tire pressures and nose gear are unchanged.
* The effective rolling coefficient is 0.052. The propeller installation removes 17% of positive thrust at low advance ratio and tapers to zero between 0.302 and 0.495. The [brake model](../../tools/sr20g6/landing.md#brake-load-and-recording-in-135) blends from static hold to 0.269 rolling and 0.215 fast. A bounded correction uses main-wheel reaction and common pedal demand. All are empirical simulator parameters.
* The [onboard counters](../../tools/sr20g6/takeoff.md#wheel-contact-in-135) are read-only. The plugin never commands a pilot input to achieve a runway score. The starter, engine map, governor, wing polars, flap timing and 1.34 flap moment are unchanged. Silent sessions skip the crew-alert chime call when X-Plane has no sound system.
* The [new staged go-around pilot](../../tools/sr20g6/controls.md#staged-go-around-in-135) waits for measured retraction and ramps acceleration smoothly. It runs only in the simulator test tool. The original and higher-gain controls remain available.

## Handling

### Staged go-around

Q56–60 started on a 3° descent and used a three-second power ramp. Low point is height relative to the entry. Later dip measures descent from any intervening high point after the clean command. The minimum rate uses that same later interval. Stick change is the largest absolute movement from entry as a percentage of one side of the normalized axis. Final figures use the 40-second sample.

| Flight | Pilot | Weight / CG | Low point ft | Later dip ft | Min fpm | Stick change | End KIAS | End fpm | Net height ft |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Q56 | Original 0.04 | 3,150 aft | −29.8 | 20.1 | −232 | 5.5% | 96.2 | +705 | +193.6 |
| Q57 | Damped 0.12 | 3,150 aft | −29.9 | 0 | +86 | 5.6% | 96.3 | +571 | +194.3 |
| Q58 | Smooth | 3,150 aft | −29.8 | 0 | +48 | 5.5% | 96.8 | +515 | +187.7 |
| Q59 | Smooth | 3,150 mid | −29.7 | 0 | +44 | 3.8% | 96.8 | +507 | +187.5 |
| Q60 | Smooth | 2,600 mid | −25.7 | 0 | +323 | 6.0% | 96.5 | +886 | +367.1 |

Peak RPM was 2,703.7–2,704.0. None of the five reached 2,710 RPM or showed simulated wing separation. Full retraction followed the clean command by 2.08–2.14 s. The descent in Q56 began another 6.42 s after travel ended. Q57 and Q58 removed this later descent with different pitch inputs. Q57 had the larger minimum climb margin at the same loading. Q58 reached a slightly higher speed at 40 seconds and had gained 6.6 ft less height. The smooth profile adds useful comparisons at two more loadings. It does not establish which pitch input, loading or trim history represents an actual aircraft.

### Power-on stalls and control response

Q53–55 used the clean 3,150 lb aft CG case at 0.75 lever, a 1 kt/s target, a 1.5 s hold and the onset-based recovery. All three passed the [stall review](../../tools/sr20g6/stall_gate.py). Breaks occurred at 65.16–65.32 KIAS. Warning led the break by 6.95–7.16 kt. Roll excursions were 1.52°, 1.41° and 2.66°. Recovery was confirmed at 11.91–12.27 s with no secondary stall. These are repeatability observations. There is no matching POH powered-stall target, and the [1.31 expanded series](validation-1.31.md#coordinated-stalls) remains the broader test of this wing.

The Q52 simulated doublets passed the input-to-surface check over 46 samples at 126.12–128.79 KIAS. Peak surface error against the software response model was 0.00000030°. No physical controller was driven. The check cannot validate real forces, pilot feel, cockpit reach or a force-feedback calibration.

### Final flap retraction at 85 KIAS

Each ten-second climb began at the 50% detent at mid CG and trim +0.16. Minimum rate uses all samples from the command. The fixed-input tests keep elevator input within 0.2 percentage points of entry.

| Flight | Weight lb | Pitch input | Entry KIAS | End KIAS | Pitch change | Height gained ft | Minimum fpm | End fpm |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Q61 | 3,150 | Fixed | 84.48 | 91.2 | -0.71° | 49.6 | +101 | +101 |
| Q62 | 3,150 | Speed feedback | 84.48 | 84.1 | +4.70° | 109.2 | +538 | +706 |
| Q63 | 2,600 | Fixed | 84.93 | 90.2 | +2.49° | 104.1 | +608 | +610 |

At full weight the fixed input ended close to the +102 fpm result on 1.34. Speed feedback required a maximum change of 4.23 percentage points from entry. Its largest deviation from 85 KIAS was 1.12 kt. Peak RPM stayed below 2,710 on all three cards. The other main damping setting in O61–63 gave +102, +707 and +612 fpm respectively. O56–60 also reproduced the original pilot dip (19.75 ft) and continuous climb after the clean command for the other four cases.

### Performance spot checks

The Q68 clean 3,150 lb climb at a measured mean 2,357 ft pressure altitude yielded 751.8 fpm against 729.7 fpm (+22.1 fpm). Q69 cruise at 2,600 lb, 6,000 ft, 22.32 inHg and 2,500 RPM yielded 143.60 KTAS against 144.07 KTAS (-0.47 kt). Both were within tolerance. The remaining [cruise and climb matrix](../../tools/sr20g6/matrix.md) has not been repeated on 1.35.

## Earlier experiments

Session names below use the suffix of `SR20FE_U135`. A number identifies the flight folder, with A01 meaning flight 01 of session a. The same label can occur in different series. When comparing the trials, use the manifest hash and the script snapshots alongside the version. A through C ran development airframes with the 1.34 plugin. The others used experimental builds of 1.35. Changes made with dataref overrides are diagnostics only. No earlier flight counts toward the final result.

| Sessions | What the comparison showed |
| --- | --- |
| A, B | A01 and B11 encountered memory errors. A02 completed. B01–10 are diagnostic only because that session ended abnormally. |
| C | Softer initial mains with 0.16 and 0.24 ft travel and damping 305 reduced some returns. C05 and C19 still returned. C04 passed externally at +4.84% but the onboard roll was +5.03%. |
| D | The 0.18 and 0.26 ft curve and damping 320 passed 9/12 initial cases. D05 returned, D07 and D08 rolled long. D28 hit the book roll within a foot but counted two liftoffs between adjacent samples. |
| E | The flight-loop counter caught five returns in five light ISA runs, four invisible to the network scorer. The new brake comparisons included a hot full-flap run 5.24% long on the recorder. |
| F, G | Build C passed all 37 revised-pilot cases and seven of eight original cases. G37 returned. Both extra attempts at that condition stayed clear. The independent four at Teterboro all passed. |
| H, I | H10 stopped 0.47 ft beyond the short limit on the recorder while the external sample passed. I07 registered a cold light return. I09 rolled 5.04% long externally while the recorder gave +4.998%. Three more cold light departures stayed clear. |
| J | Reducing main damping to 260 and making the initial squeeze more progressive did not eliminate wheel returns. A cold light repeat failed. The full-flap 22°C landing missed both roll checks. |
| K, L | Build G passed all 15 landings. Cold heavy departures and departures at Morristown and Teterboro registered returns. L48–51 at Westchester 16 had −0.44 to −0.66% slope, beyond the ±0.2% level-runway limit. All four remain rejected. L49 also registered a wheel return. Newark 11 was added as a separate field. |
| M | Configuration error. The intended earlier 17% static loss was combined with 0.049 rolling resistance and 0.308–0.488 taper instead of 0.052 and 0.302–0.495. Two hot departures returned. The heavy return lasted 160 ms and peaked at 726 N. This build was withdrawn. |
| N, O | Restored the exact C aircraft file, propeller installation correction and main damping 320 with the G brake schedule. All 54 runway cards met speed and distance limits. Five light ISA departures failed the wheel check. N12, N64, O39, O45 and O49 lasted 6–104 ms with peak vertical gear reactions of 3.4–58.5 N. The original pilot passed the first eight matched cases. The extra repetitions still count. |

The raw traces distinguish a brief switch transition from a long, loaded return. Neither is deleted or reclassified. Changing thrust or rolling resistance moved where a wheel unloaded and sometimes moved the problem to a different field or weight. The suspension comparison therefore keeps the engine, propeller, brakes and rotation inputs fixed.

## Session integrity

The flights were hidden with sound and joystick input disabled. A01 failed on the host while recording. A shut down normally. During B11, after aircraft changes, Windows reported low available commit and both X-Plane and the harness exited without a normal quit record. Other applications may also have been affected. The recovery script restored preferences, scenery and protected state after process exit. The saved 49-file comparison passed. B has no clean-exit claim.

Subsequent sessions used one trial aircraft per launch, reduced texture resolution and a host memory reserve check. The harness preflight ran before each launch. The original aircraft condition file was captured before the work and checked independently after restoration. The installed 1.27 aircraft and prior comparison builds remain separate.

In both P and Q the host logged one temporary loss and resumption of throttle and propeller control while the main 1.27 aircraft was loading, before loading the 1.35 trial. This reproduces the startup issue on the main copy. The scored runway traces retained both overrides. The logs also carried separate XJet and SAM startup messages. These sessions do not test a cold simulator launch directly into 1.35.

The final P and Q sessions exited cleanly and passed restoration and protected-state verification. All 49 saved checks matched after Q and again after installation of `r135a`. The installed package matched all 202 manifest entries. Only `matrix.md` and `takeoff.md` differ from the flown package. The TelemFFB profile verified against the installed aircraft path. No stick movement or profile edits were requested by the checks.

## Offline checks

The release build passed 124 model tests, 122 plugin tests, six UI tests, the compiled dataref contract and 114 headless scenarios. The normal suite skips the ten-million-step electrical sweep. It passed when run separately. The Python suites passed 222 tool tests and ten control-response tests. These include injected recorder gaps, missing fields, crossed pilot identities, an extra failed run and low-memory queue preservation.

The [optional memory check](../../tools/sr20g6/matrix.md#host-memory-during-long-trials) and passing a custom simulator root through the session driver were tested offline with an isolated harness stub. The live trials used a separate host monitor. The driver checks cannot guarantee the host will remain above its memory reserve through an entire flight.

## Reproducing the comparison

Use the local simulator output folder as `$runs`. The two sessions used the same `v135j` installation path and build. P contains 38 runway flights, Q the other 16. Include the three extra flights in P's mixed-pilot directory. The command below scores each profile separately and returns 1 because four flights failed. A malformed or inconsistent set returns 2. Inspect the flight log and session restoration records in addition to the automated review.

~~~powershell
$p = Join-Path $runs SR20FE_U135p
$q = Join-Path $runs SR20FE_U135q
python -B tools/sr20g6/runway_gate.py "$p/revised" --continuation "$q/revised" `
    --continuation "$p/original" --continuation "$q/original" --continuation "$p/additional" `
    --both-pilots --require-independent --require-holdout --require-newark
~~~

The review reconstructs the flight events, compares expected and recorded coefficients and checks for changes in aircraft path, reported version and per-test script hash. Verify package identity against the build manifest as well. The table identifies the tested files.

| File | SHA-256 |
| --- | --- |
| `SR20_G6.acf` | `c2f0b571dbfd59493274313de25420894bd999884ca2a1140562b4d48aeada19` |
| `plugins/SR20Field/64/win.xpl` | `97c3e9438b6cac4f21c2b2590dbe36b644db95108be73698125713449514b300` |

## Pilot response and departure follow-up

17 December 2026 · installed `r135a` · session `SR20FE_G135a` · simulation only

The aircraft and plugin are the same as P and Q. The follow-up changes the external pilot and the way the reviewer locates wheel transitions. No pitch correction was added to the aircraft.

### Initial height loss

On G02 the speed pilot entered at 79.86 KIAS, saw an 81 KIAS target and initially moved the stick forward during a 3° descent. The smooth acceleration profile on G03 addressed the later descent but left the initial response unchanged. On G01 and G07 the [early pitch input](../../tools/sr20g6/controls.md#early-pitch-comparison) ended at the first nonnegative climb rate and never reactivated. At the same weight and loading the mean initial loss fell 56.8% from G02. The largest absolute pitch-axis change increased from 5.56% to 8.82% of one-sided travel.

The minimum rate is measured from the clean command. The first climb time starts at power application. Initial loss uses the lowest geometric altitude through the clean command. All pilots used the same three-second ramp, normal control inputs and two flap commands. “Aft” and “mid” refer to station presets. The four measured entry arms were 148.09 and 146.87 in at 3,150 lb, 145.72 and 142.91 in at 2,600 lb. The light aft preset puts all 200 lb of payload in the rear station. It is a simulator loading experiment.

| Run | Pilot | lb / CG | Initial loss ft | First climb s | Later dip ft | Min fpm | End KIAS | Stick change |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| G01 | Early pitch | 3,150 aft | 12.92 | 3.84 | 0.00 | +57 | 96.83 | 8.79% |
| G02 | Original | 3,150 aft | 29.88 | 6.37 | 19.66 | -228 | 96.26 | 5.56% |
| G03 | Smooth | 3,150 aft | 30.00 | 6.35 | 0.00 | +47 | 96.82 | 5.59% |
| G04 | Early pitch | 3,150 mid | 12.92 | 3.80 | 0.00 | +56 | 96.76 | 8.27% |
| G05 | Early pitch | 2,600 mid | 13.41 | 3.74 | 0.00 | +336 | 96.43 | 8.80% |
| G06 | Early pitch | 2,600 aft | 12.85 | 3.72 | 0.00 | +335 | 96.47 | 8.24% |
| G07 | Early pitch | 3,150 aft | 12.90 | 3.85 | 0.00 | +57 | 96.83 | 8.82% |

The [review](../../tools/sr20g6/go_gate.py) checked a maximum 15 ft initial loss, a minimum 77 KIAS through the clean command, positive climb and no subsequent dip, 94–98 KIAS at 40 seconds, no stall or warning, peak RPM below 2,710 and peak load at most 1.3 g. These are simulator pilot comparison targets. All five early pitch flights passed. G02 missed the initial and later height criteria. G03 missed the initial one. The new technique is available with `--staged --arrest-sink --smooth-climb`. Preserve both original controls for regression. No real-world control history supports selecting any one technique as the real G6 response.

### Departure repeats

G08–11 repeated the four earlier failures at the same fields, weights, temperatures and pilot settings. This is a targeted comparison. Keep it separate from P/Q because the installation path and script changed. All four met speed, roll and total distance tolerances. Three passed the contact check.

| Repeat | Earlier run | Field | lb | Pilot | Liftoff / 50 ft KIAS | Roll % | Total % | Returns | Result |
| --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| G08 | P12 | KCDW | 2,600 | original | 66.96 / 72.44 | -3.23 | +2.97 | 0 | Pass |
| G09 | Q34 | KCDW | 3,150 | original | 74.95 / 79.10 | +1.31 | -0.85 | 0 | Pass |
| G10 | P49 | KEWR | 2,600 | revised | 67.60 / 73.31 | -0.35 | +6.47 | 1 | frame wheel recontact |
| G11 | Q43 | KMMU | 3,150 | revised | 74.67 / 79.63 | +1.45 | +1.76 | 0 | Pass |

G10 reproduced the light ISA return at Newark. The recorder registered 27.34 ms of contact at a peak of 9.50 N, about 0.08% of the loaded aircraft's static weight. The event occurred inside a 41.12 ms network interval. Both endpoint samples showed clear wheels, zero gear reaction, positive vertical velocity (+0.192 to +0.201 m/s) and extension of both mains. The reported frame period changed from 6.88 to 20.23 ms across those readings. G11 also showed a frame period increase through rotation without a return. There is no evidence that frame period alone explains the problem. The two endpoint samples cannot determine velocity or strut motion inside the return.

Keep release on hold. Retain first liftoff and all returns. The next useful observation is the simultaneous per-wheel force, deflection rate, contact state and local vertical velocity on each simulator flight loop around the first departure. Do not infer an actual gear defect or tune damping to a particular runway location from these observations alone.

### Reproduction and integrity

Use the installed 1.35 aircraft with the same hidden Field setup. The version and file hashes above still apply. Only the test drivers and review changed. The following commands assume `$runs` points at the simulator performance-test directory. The go-around command reports the five early-pitch outcomes and both controls. The departure review below scores the four trials individually because they cover only the four specific failure conditions.

~~~powershell
$g = Join-Path $runs SR20FE_G135a
$flights = @(Get-ChildItem "$g/*/maneuver.json" -File | Sort-Object FullName | Select-Object -ExpandProperty FullName)
python -B tools/sr20g6/go_gate.py @flights
~~~

For the departures, use `runway_gate.load_session` on G and call `runway_gate.evaluate([card])` for each returned tuple. Check the first result in `runs` and inspect the contact windows. A single flight never establishes full-matrix coverage.

The 228 tool tests and ten force-response tests passed. The memory-guarded session exited cleanly. The harness verified restoration and protected installation state. All 54 saved checks and all 202 installed manifest entries matched afterward. The temporary throttle and propeller override interruption again occurred on 1.27 before the trial loaded. The scored 1.35 flights retained control ownership.

## Flight-by-flight runway results

The roll and total columns give measured / reference distances in ft. Percentages use unrounded values. The second roll error is the onboard landing measurement. Speeds in KIAS are liftoff / 50 ft or touchdown alone. All landings used 3,150 lb. Matched includes Morristown. Independent here identifies the two fields added since 1.34. Each row links to the session by its letter and two-digit folder number.

| Run | Field | Pilot | Series | Weight or flaps | °C | Roll ft | Roll % | Recorder % | Total ft | Total % | KIAS | Result |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| P01 | KCDW | Original | Matched | 2,600 lb | 14.6 | 1008.5 / 1038.4 | -2.88 | — | 1636.2 / 1588.8 | +2.98 | 67.05 / 72.45 | Pass |
| P02 | KCDW | Revised | Matched | 2,600 lb | 14.6 | 1042.7 / 1038.4 | +0.42 | — | 1677.1 / 1588.8 | +5.56 | 67.83 / 73.36 | Pass |
| P03 | KCDW | Original | Matched | 2,600 lb | 29.9 | 1120.1 / 1159.2 | -3.37 | — | 1781.6 / 1760.3 | +1.21 | 67.11 / 72.22 | Pass |
| P04 | KCDW | Original | Matched | 3,150 lb | 29.9 | 1926.4 / 1908.9 | +0.92 | — | 2787.9 / 2844.6 | -1.99 | 75.00 / 78.83 | Pass |
| P05 | KCDW | Revised | Matched | 3,150 lb | 14.6 | 1727.4 / 1710.3 | +1.00 | — | 2598.3 / 2566.5 | +1.24 | 74.87 / 79.81 | Pass |
| P06 | KCDW | Revised | Matched | 3,150 lb | 22.0 | 1816.7 / 1804.4 | +0.69 | — | 2719.4 / 2698.1 | +0.79 | 74.89 / 79.72 | Pass |
| P07 | KCDW | Revised | Matched | 2,600 lb | 5.0 | 973.2 / 966.5 | +0.70 | — | 1579.9 / 1485.5 | +6.36 | 67.86 / 73.49 | Pass |
| P08 | KCDW | Revised | Matched | 3,150 lb | 29.9 | 1910.0 / 1908.9 | +0.06 | — | 2855.7 / 2844.6 | +0.39 | 74.75 / 79.57 | Pass |
| P09 | KCDW | Revised | Matched | 100% flaps | 29.9 | 940.5 / 902.4 | +4.22 | +4.12 | 2703.8 / 2726.9 | -0.85 | 63.03 | Pass |
| P10 | KCDW | Original | Matched | 50% flaps | 14.7 | 1042.1 / 1090.6 | -4.45 | -4.16 | 2958.1 / 2809.8 | +5.28 | 68.04 | Pass |
| P11 | KCDW | Revised | Matched | 50% flaps | 29.9 | 1192.9 / 1147.9 | +3.93 | +3.89 | 3027.6 / 2911.0 | +4.01 | 70.30 | Pass |
| P12 | KCDW | Original | Repeat | 2,600 lb | 14.6 | 1010.2 / 1038.4 | -2.72 | — | 1636.5 / 1588.8 | +3.00 | 67.08 / 72.46 | **Wheel return** |
| P13 | KCDW | Revised | Repeat | 2,600 lb | 14.6 | 1041.8 / 1038.4 | +0.33 | — | 1677.3 / 1588.8 | +5.57 | 67.80 / 73.36 | Pass |
| P14 | KCDW | Revised | Matched | 3,150 lb | 14.6 | 1726.2 / 1710.3 | +0.93 | — | 2598.0 / 2566.5 | +1.23 | 74.84 / 79.81 | Pass |
| P15 | KCDW | Revised | Matched | 3,150 lb | 29.9 | 1903.7 / 1908.9 | -0.27 | — | 2855.1 / 2844.6 | +0.37 | 74.67 / 79.56 | Pass |
| P16 | KCDW | Revised | Matched | 2,600 lb | 5.0 | 975.6 / 966.5 | +0.95 | — | 1579.9 / 1485.5 | +6.36 | 67.91 / 73.49 | Pass |
| P17 | KCDW | Revised | Matched | 50% flaps | 14.7 | 1121.4 / 1090.6 | +2.82 | +3.01 | 2935.1 / 2809.8 | +4.46 | 69.92 | Pass |
| P18 | KCDW | Revised | Matched | 50% flaps | 22.0 | 1152.4 / 1118.3 | +3.05 | +3.28 | 2976.3 / 2858.2 | +4.13 | 70.08 | Pass |
| P19 | KCDW | Revised | Matched | 100% flaps | 22.0 | 912.5 / 879.2 | +3.79 | +4.03 | 2667.0 / 2683.8 | -0.63 | 62.92 | Pass |
| P20 | KCDW | Revised | Matched | 3,150 lb | 5.0 | 1614.2 / 1591.1 | +1.45 | — | 2439.2 / 2398.6 | +1.69 | 75.00 / 80.05 | Pass |
| P21 | KCDW | Revised | Matched | 2,600 lb | 22.0 | 1096.2 / 1095.3 | +0.08 | — | 1746.9 / 1670.4 | +4.58 | 67.84 / 73.23 | Pass |
| P22 | KCDW | Revised | Matched | 50% flaps | 5.0 | 1076.3 / 1054.7 | +2.04 | +2.61 | 2875.5 / 2748.2 | +4.63 | 69.68 | Pass |
| P23 | KCDW | Revised | Matched | 100% flaps | 5.0 | 814.2 / 829.1 | -1.79 | -1.54 | 2527.6 / 2593.1 | -2.53 | 62.65 | Pass |
| P24 | KCDW | Revised | Matched | 2,600 lb | 29.9 | 1144.0 / 1159.2 | -1.31 | — | 1827.6 / 1760.3 | +3.82 | 67.61 / 73.15 | Pass |
| P25 | KCDW | Revised | Matched | 3,150 lb | 14.6 | 1727.5 / 1710.3 | +1.01 | — | 2598.9 / 2566.5 | +1.26 | 74.85 / 79.81 | Pass |
| P26 | KCDW | Revised | Matched | 3,150 lb | 29.9 | 1908.2 / 1908.9 | -0.04 | — | 2855.7 / 2844.6 | +0.39 | 74.74 / 79.57 | Pass |
| P27 | KCDW | Revised | Matched | 2,600 lb | 5.0 | 973.1 / 966.5 | +0.69 | — | 1580.0 / 1485.5 | +6.36 | 67.86 / 73.49 | Pass |
| P28 | KCDW | Revised | Matched | 100% flaps | 14.7 | 848.6 / 857.4 | -1.02 | -0.77 | 2590.3 / 2644.1 | -2.03 | 62.79 | Pass |
| P29 | KCDW | Revised | Matched | 100% flaps | 14.7 | 850.1 / 857.4 | -0.85 | -0.52 | 2594.3 / 2644.1 | -1.88 | 62.76 | Pass |
| P30 | KCDW | Revised | Matched | 100% flaps | 14.7 | 847.8 / 857.4 | -1.11 | -0.48 | 2591.8 / 2644.1 | -1.98 | 62.73 | Pass |
| P33 | KCDW | Original | Repeat | 2,600 lb | 14.6 | 1005.0 / 1038.4 | -3.21 | — | 1635.8 / 1588.8 | +2.96 | 66.98 / 72.44 | Pass |
| P38 | KMMU | Revised | Matched | 3,150 lb | 14.6 | 1734.7 / 1711.7 | +1.35 | — | 2613.6 / 2568.5 | +1.76 | 74.63 / 79.63 | Pass |
| P39 | KMMU | Revised | Matched | 2,600 lb | 14.6 | 1052.5 / 1039.2 | +1.27 | — | 1689.0 / 1590.0 | +6.23 | 67.93 / 73.23 | Pass |
| P45 | KTEB | Revised | Independent | 2,600 lb | 15.0 | 1032.2 / 1023.6 | +0.84 | — | 1671.9 / 1566.9 | +6.70 | 67.85 / 73.38 | Pass |
| P49 | KEWR | Revised | Independent | 2,600 lb | 15.0 | 1022.9 / 1023.9 | -0.10 | — | 1668.9 / 1567.4 | +6.48 | 67.67 / 73.31 | **Wheel return** |
| P64 | KCDW | Original | Repeat | 2,600 lb | 14.6 | 1011.5 / 1038.4 | -2.59 | — | 1636.4 / 1588.8 | +3.00 | 67.12 / 72.46 | Pass |
| P65 | KCDW | Revised | Repeat | 3,150 lb | 5.0 | 1615.8 / 1591.1 | +1.55 | — | 2439.2 / 2398.6 | +1.69 | 75.00 / 80.04 | Pass |
| P66 | KCDW | Original | Repeat | 2,600 lb | 14.6 | 1007.7 / 1038.4 | -2.95 | — | 1636.0 / 1588.8 | +2.97 | 67.02 / 72.44 | Pass |
| Q31 | KCDW | Revised | Repeat | 100% flaps | 29.9 | 941.7 / 902.4 | +4.35 | +4.61 | 2706.6 / 2726.9 | -0.75 | 63.01 | Pass |
| Q32 | KCDW | Revised | Repeat | 3,150 lb | 22.0 | 1819.9 / 1804.4 | +0.86 | — | 2720.9 / 2698.1 | +0.84 | 74.92 / 79.72 | Pass |
| Q34 | KCDW | Original | Matched | 3,150 lb | 14.6 | 1728.3 / 1710.3 | +1.05 | — | 2544.5 / 2566.5 | -0.86 | 74.89 / 79.10 | **Wheel return** |
| Q35 | KCDW | Original | Matched | 50% flaps | 29.9 | 1107.9 / 1147.9 | -3.49 | -3.45 | 3056.4 / 2911.0 | +5.00 | 68.38 | Pass |
| Q36 | KCDW | Original | Matched | 100% flaps | 14.7 | 853.0 / 857.4 | -0.51 | -0.57 | 2595.7 / 2644.1 | -1.83 | 62.83 | Pass |
| Q37 | KCDW | Original | Matched | 100% flaps | 29.9 | 931.6 / 902.4 | +3.23 | +3.57 | 2700.3 / 2726.9 | -0.98 | 62.99 | Pass |
| Q40 | KMMU | Revised | Matched | 3,150 lb | 29.9 | 1929.9 / 1910.9 | +1.00 | — | 2869.4 / 2847.5 | +0.77 | 74.64 / 79.34 | Pass |
| Q41 | KMMU | Revised | Matched | 2,600 lb | 29.9 | 1144.0 / 1160.4 | -1.41 | — | 1840.3 / 1762.1 | +4.44 | 67.48 / 72.95 | Pass |
| Q42 | KMMU | Revised | Matched | 3,150 lb | 14.6 | 1751.0 / 1711.7 | +2.30 | — | 2614.5 / 2568.5 | +1.79 | 74.88 / 79.64 | Pass |
| Q43 | KMMU | Revised | Matched | 3,150 lb | 14.6 | 1734.5 / 1711.7 | +1.34 | — | 2614.2 / 2568.5 | +1.78 | 74.62 / 79.63 | **Wheel return** |
| Q44 | KTEB | Revised | Independent | 3,150 lb | 15.0 | 1716.2 / 1686.0 | +1.79 | — | 2576.9 / 2531.5 | +1.79 | 74.75 / 79.81 | Pass |
| Q46 | KTEB | Revised | Independent | 3,150 lb | 30.0 | 1900.6 / 1878.2 | +1.19 | — | 2836.0 / 2800.7 | +1.26 | 74.69 / 79.56 | Pass |
| Q47 | KTEB | Revised | Independent | 2,600 lb | 30.0 | 1143.0 / 1140.7 | +0.20 | — | 1820.8 / 1733.1 | +5.06 | 67.84 / 73.14 | Pass |
| Q48 | KEWR | Revised | Independent | 3,150 lb | 15.0 | 1714.4 / 1686.5 | +1.66 | — | 2581.2 / 2532.2 | +1.94 | 74.71 / 79.84 | Pass |
| Q50 | KEWR | Revised | Independent | 3,150 lb | 30.0 | 1863.7 / 1879.1 | -0.82 | — | 2827.1 / 2802.1 | +0.89 | 74.17 / 79.43 | Pass |
| Q51 | KEWR | Revised | Independent | 2,600 lb | 30.0 | 1135.4 / 1141.3 | -0.52 | — | 1820.8 / 1733.9 | +5.01 | 67.67 / 73.13 | Pass |
