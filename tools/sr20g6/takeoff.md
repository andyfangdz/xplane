# SR20 G6 takeoff calibration

This is a simulator test for the [Field Edition](README.md). It is unsuitable for planning or operating a real flight.

Use a [dedicated hidden session](../flight-test-harness/README.md#sr20-g6-field-edition). Run the test after the session publishes its readiness marker. Each invocation replaces the prior flight. Use a fresh output directory for each repeat.

```powershell
python tools/sr20g6/takeoff.py --port 8097 --out tmp/sr20g6/takeoff1 --version 113
python tools/sr20g6/tests/test_takeoff.py
```

## Version 113 results

Three fresh KCDW runway 22 starts in `SR20FE_113` used the installed 6.5° fine stop and 0.074 rolling coefficient with no temporary settings. At 177.8 ft pressure altitude and 14.65°C the interpolated POH targets were **1,710 ft ground roll** and **2,566 ft to 50 ft**. The measured runway slope was approximately −0.12%.

| Run | Liftoff KIAS | Roll (ft) | Roll error | KIAS at 50 ft | Total (ft) | Total error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| to1 | 75.67 | 1,569 | −8.24% | 80.16 | 2,383 | −7.16% |
| to2 | 75.69 | 1,570 | −8.17% | 80.16 | 2,383 | −7.16% |
| to3 | 75.61 | 1,566 | −8.46% | 80.15 | 2,382 | −7.19% |

All three runs met the speed and distance thresholds. Average ground roll was 8.29% short and average total distance was 7.17% short. Errors use unrounded measurements. This compares one loading, runway and atmosphere.

## Conditions

The request starts a running engine on KCDW runway 22 with dry pavement, standard pressure, calm air and nominal ISA temperature. The 3,150 lb configuration uses 400 lb in front, 230 lb in back, no baggage and 168 lb per tank. The simulated pilot sets takeoff trim, 50% flaps and the boost pump, then holds wheel brakes while applying full throttle. The pilot adjusts mixture against the [full-power ISA reference](poh/max_power.csv) and leaves it fixed during the roll. This is an approximation of the upper green arc. The script records any residual difference.

The driver disconnects the autopilot and acquires only a free joystick override. It uses rudder for direction and begins a gradual pitch input on reaching 71 KIAS. It commands no attitude, speed, position, forces or individual control surfaces. The steering and rotation gains approximate a test pilot. Their effects on the result need to be separated from aircraft performance. Every run finishes by pausing and restoring the initial pilot inputs, boost switch and brake controls, then verifying the override is released. Each trial uses a fresh flight for loading and weather.

## Measurement

The [Cirrus handbook](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=146) and [TC 21-01, pages 13–15](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=161) give an approximate 75 KIAS liftoff and 81 KIAS obstacle crossing. At sea level on a standard day the [table](poh/ground.csv) gives 1,685 ft on the ground and 2,530 ft total. The script uses the local pressure altitude and temperature recorded during setup. It interpolates the fixed temperatures plus each altitude's published ISA point, then interpolates between adjacent altitudes.

* Horizontal distance is the displacement along the initial runway heading from the stopped full-power position. The script also measures lateral displacement.
* Ground roll ends halfway between the final wheel-contact and first airborne samples. Recontact invalidates the result.
* The 50 ft event interpolates between readings of X-Plane's height above local terrain relative to the parked reading. Both event brackets are retained. Web API batches span multiple frames, so the crossing estimates have timing uncertainty.
* The measured slope derives from the elevation change over the ground roll. Comparisons use the level-runway reference and reject slopes exceeding 0.2% in magnitude.

The driver rejects speed errors over 3 kt at either event, more than 6 m track deviation or 5° bank, sampling gaps above 0.35 seconds, configuration or engine errors, weight errors above 1 kg and unsuitable weather. The engine checks require full throttle, 2,700 ±75 rpm, no significant wear penalty and flow within 1 US gal/h of the ISA target. Weather tolerances are 0.3 m/s wind and ±2°C from ISA. Both measured distances must be within 10% of the reference. These are engineering tolerances for the simulator.

Inspect `takeoff.json` for the setup, runup, full trajectory, signed percentage errors and restored inputs. A rejected run is diagnostic only. Review the shutdown log and recovery record and compare independent repeats before reporting performance. The offline tests use synthetic traces and do not measure aircraft behavior.

For development, `--fine-stop 7 --rolling-co .042` temporarily selects a 7° fine pitch limit and a 0.042 rolling resistance coefficient. The switches are independent. Without either flag, the script leaves both settings untouched. It verifies selected settings during the run, restores the original values on exit and records the readbacks. A trial using either override is ineligible for acceptance. Repeat on a build with the chosen defaults and omit both switches for validation.

## Pilot indication and rotation

Version 112 uses the pilot airspeed indication, calibrated from the [POH airspeed table](poh/airspeed.csv). The previous simulator airspeed signal lagged during acceleration, so its takeoff tests are separate development history. The first version 112 run lifted off at 74.52 KIAS and crossed at 78.10 KIAS with the nose pitched 10° up and airspeed decreasing. The ground roll and total distance of 1,437 and 2,162 ft were both outside the preset tolerance.

The second run reached 80.12 KIAS at 50 ft but wheel contact returned after one airborne sample, causing rejection. The contact signal changed pitch input from 0.29 to 0.16 and back to 0.28 in a quarter second. The revised pilot removes that dependency. Wheel contact still returned on `SR20FE_112/to3`, so its 1,533 ft roll and 2,354 ft total were also **rejected** and excluded from the version 113 results.

The revised pilot starts pulling at the handbook's 71 KIAS short-field cue. It builds back pressure over 0.65 seconds and increases its rotation reference by 1.3° per second. From 1.9 to 3.4 seconds after the cue, it blends smoothly into the climb reference independently of tire contact. The airborne reference is 5.15° with a speed correction of 0.48° per knot above or below 81 KIAS, limited to ±2°. These references feed the simulated stick input, with a rate limit of 0.54 normalized units per second. Actual pitch depends on aircraft response. Any return of wheel contact after liftoff still rejects the run.

Use `--rotate-kias 72.8` to check the effect of later rotation, or `--climb-pitch 6` to check a different airborne reference. A later cue falls within the normal takeoff range but departs from the short-field procedure. Either change makes the run diagnostic only. The 75 KIAS liftoff and 81 KIAS crossing references and the acceptance tolerances do not change.

## Initial diagnostics

The first version 110 trial stopped at the runway because the script required the brake valve to remain open. X-Plane closes the valve to trap pressure during a braked start. The corrected test verifies applied braking during runup, releases the valve before rolling, then restores valve position before brake pressure.

The repeat at 178 ft pressure altitude and 14.65°C recorded 1,550 ft ground roll and 2,190 ft to 50 ft against 1,710 and 2,566 ft. The aircraft left the ground at 75.09 KIAS and crossed at 79.89 KIAS. The trial was **rejected**. Static RPM was 2,393 and stayed below 2,625 through 73.1 KIAS. The measurements prompted investigation of the fine pitch stop.

## Stationary development probe

```powershell
python tools/sr20g6/static.py --port 8097 --out tmp/sr20g6/static1 --version 111
```

Use only with the instrumented build reporting `sr20g6/field/fine_stop_deg` and a disposable installation. The probe holds full throttle and full rich with brakes applied. It varies element 0 of the native `sim/aircraft/prop/acf_min_pitch` array through 10.36417°, 9°, 8°, 7°, 6° and 5°. The original array, pilot inputs and control ownership are restored on exit. Use `--stops` to select specific angles.

For each stop, the script verifies governor readback, allows three simulator seconds for settling and requires at least 12 samples over 1.5 seconds with an RPM range below 12. Inspect `static.json` for the actual blade angle, thrust, torque, shaft power, mass flow and stationary position checks. The probe aborts on movement, lost brakes or overspeed. Its data only inform tuning of the simulator propeller model.

One version 111 sweep at 178 ft pressure altitude and 14.65°C produced these means. The simulator's blade angle uses its own datum. It cannot be substituted for the manufacturer's blade-station measurement.

| Stop (°) | Actual pitch (°) | RPM | Thrust (N) | Torque (N·m) | Shaft hp | US gal/h |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10.364 | 10.36 | 2,394 | 4,070 | 565.9 | 190.3 | 19.45 |
| 9 | 9.00 | 2,497 | 4,188 | 553.2 | 194.0 | 19.86 |
| 8 | 8.00 | 2,583 | 4,261 | 542.1 | 196.7 | 20.15 |
| 7 | 7.00 | 2,679 | 4,318 | 529.3 | 199.1 | 20.43 |
| 6 | 6.80 | 2,700 | 4,328 | 526.4 | 199.6 | 20.48 |
| 5 | 6.80 | 2,700 | 4,328 | 526.4 | 199.6 | 20.48 |

At the last two stops, the governor settled near 6.80°. Reducing the limit increased static thrust, so the takeoff distances require a separate check. Brake application held throughout and the saved stop, pilot controls and joystick ownership matched their original values after the sweep.

## Ground-roll sensitivity

Two version 111 development runs used a 6.5° fine limit and different rolling resistance. The pilot used the same steering law and pitch ramp through rotation in both runs. On the second run the pilot reduced the pitch reference by 1.4° after the wheels left the ground to approach the 81 KIAS crossing more closely.

| Rolling coefficient | Liftoff KIAS | Ground roll, ft | KIAS at 50 ft | Total, ft |
| ---: | ---: | ---: | ---: | ---: |
| 0.042 | 74.97 | 1,563 | 79.96 | 2,202 |
| 0.060 | 74.87 | 1,645 | 80.77 | 2,360 |

At an equal groundspeed of 39.5 m/s the second aircraft had traveled 1,604 ft versus 1,514 ft. The 90 ft difference describes the model response to rolling resistance under these conditions. Only part of the total-distance change came from tire resistance because the pilot also changed the climb attitude. Both runs used temporary settings, so neither qualifies as a validation run.
