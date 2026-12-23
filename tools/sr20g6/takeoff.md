# SR20 G6 takeoff calibration

This is a simulator test for the [Field Edition](README.md). It is unsuitable for planning or operating a real flight.

The [current distance policy](../../docs/sr20g6/verification-1.38.md#runway-distance-policy) allows **±10% each** for the roll to first liftoff and the total to 50 ft. Both must pass independently. Retain every return to the runway, including one between network samples. Earlier results below use the limits recorded at the time.

Use a [dedicated hidden session](../flight-test-harness/README.md#sr20-g6-field-edition). Run the test after the session publishes its readiness marker. Each invocation replaces the prior flight. Use a fresh output directory for each repeat.

```powershell
python tools/sr20g6/takeoff.py --port 8097 --out tmp/sr20g6/takeoff1 --version 113
python tools/sr20g6/tests/test_takeoff.py
```

## Repeated rotation sensitivity tests

The [elevated-field comparison](rotation_trial.py) has 14 departures in
a fixed order. Fly the entire order in each session. The rotation cue
is one knot later at both weights. Only the light case also changes
the climb pitch target. These remain diagnostic flights, even when
all measurements are inside the limits.

Run [the comparison](rotation_repeat.py) offline against two or more
restored sessions. Use the simulator output directories as arguments.

```powershell
python tools/sr20g6/rotation_repeat.py $firstSession $repeatSession
```

The report retains individual attempts and groups repeats by runway,
load and temperature. It rejects duplicated logs or traces and mixed
aircraft. A flight counts as `newly_clear` only if it previously missed
a distance and the entire current diagnostic review finds no issues.
A slope, speed or contact failure prevents that count. Exit status 2
means at least one diagnostic failed. Keep the report with the
original attempts. The normal release score stays unchanged.

### Checking extension before departure

Run [the history replay](rebound_history.py) on the same captured
motion before interpreting a change in damping. Supply the reference
aircraft file and one or more original session folders.

```powershell
python tools/sr20g6/rebound_history.py --acf $aircraft --out motion.json $firstSession $repeatSession
```

Compare the cold start with the three clock alignments. The history
comes from earlier, less frequent samples. Report unbracketed windows
separately and retain all observed returns, including those outside
the first window. See the [246-flight comparison](../../docs/sr20g6/verification-1.38.md#reconstructing-the-damper-state-before-liftoff).
These curves run offline only.

## Repeatable pilots for 1.31 and 1.32

Use `--acf` with the simulator-relative path to the trial and `--version 131` or `--version 132` as appropriate. The original pilot remains the default. For `--pilot revised` at 3,150 lb, rotation starts at 71 KIAS with an extra 0.17 of stick travel and a 6° climb reference. At 2,600 lb the revised pilot starts at 62 KIAS, uses 0.15 of extra travel and a 7.8° reference. Both follow a smooth pitch schedule. Neither reacts to ground contact or distance. These settings affect the test driver only.

Keep each pilot in a separate session. `runway_gate.py SESSION` checks the saved takeoff and maximum-braking landing traces. The original conditions are ISA and 30°C at both weights and both landing flap settings. The extended check adds 5°C and 22°C. A missing condition or a single failed repeat keeps that group open. Changes to individual pilot settings and aircraft parameters are for diagnosis only. Always review the simulator log and restoration status separately.

## Independent takeoff checks in 1.33

Use the same two pilot profiles with `--version 133` and the trial's `--acf`. The default field remains KCDW runway 22. Add `--field KMMU` to start on runway 23 at Morristown. The KMMU direction and starting point come from the simulator's Global Airports runway endpoints. The pressure check uses 187 ft as the nominal field elevation. Each reference distance uses the measured pressure altitude and temperature at brake hold.

Collect 3,150 and 2,600 lb takeoffs at ISA and 30°C at KMMU. Run `python tools/sr20g6/runway_gate.py SESSION --require-independent` for the combined review. KMMU runs cannot fill a missing KCDW condition. With either field a single failed repeat keeps that set open. The report includes the first airborne pitch rate, wheel names, peak returning normal force and times of the first and last observed return relative to first loss of contact. Times refer to samples. There is no persistence or minimum force filter.

The spring trial passed all 14 KCDW takeoffs with the revised pilot. At KMMU two of three heavy ISA takeoffs stayed clear. The right main returned on the other one, peaking at 165 N. The light ISA and both hot KMMU cases passed. Light crossings at both airports were 72.37–72.78 KIAS against 75. With the original pilot at KCDW, the light crossings fell to 71.58–71.69 KIAS and the hot heavy case recontacted. Keep the two pilots separate.

## Cross-session checks in 1.34

Use `--version 134` with the exact aircraft path. Both pilot profiles retain the same rotation and climb settings. The recorder adds the native brake and flap moment coefficients, true airspeed, propeller thrust and opposing installation force. The gate checks half-flap pitching moment and replays the loss fraction between 20 and 35 m/s. It allows 0.01 absolute difference in the instantaneous fraction to account for sampling across simulator frames. Contact, speed and distance limits are unchanged.

If the tests span two simulator starts, use `python tools/sr20g6/runway_gate.py FIRST --continuation SECOND --require-independent`. Supply unique run names. Empty folders, duplicate names, mixed pilots, different aircraft paths and changing driver hashes fail review. Verify matching build hashes independently before combining flights. A single failed repeat still fails the group. Keep diagnostics and the original pilot separate from the revised flight series.

For a takeoff with recontact followed by final liftoff, the contact report includes `final_departure_bracket_ft` and `final_departure_kias`. These identify the last loaded and first clear samples of the final departure and the midpoint of their speeds. Scoring still uses first liftoff. Compare the same rotation against the other repeats to distinguish early unloading from changes in the final climb.

## 1.24 runway fit

### Why the roll was short

The card flies the handbook short-field technique (POH 5-25 conditions and TC 21-01): 50% flaps, brakes held while full power and the placard mixture are set, rotation from 71 KIAS, lift-off near 75 and 81 KIAS at 50 ft (69 and 75 at 2,600 lb). On 1.23 physics (`SR20FE_GA1/to-base`) it lifted off at 75.6 and crossed at 80.0 KIAS, so the shortfall was not technique: roll 1,567 ft against 1,710 (−8.4%), total 2,387 against 2,566 (−7.0%).

A force balance on that trace (thrust minus mass times acceleration, binned by ground speed) left a residual of 0.069 to 0.074 times the weight all the way to rotation, which is the 0.074 rolling coefficient: the propeller produced 4,240 N static at 202 shaft hp, falling to 2,860 N at 36 m/s. With a paved 0.03 the roll shrank to 1,375 ft (−19.6%, `to-rc30`). The handbook distances therefore imply roughly a fifth less thrust at low speed than X-Plane's propeller gives. The fix (see [airframe](airframe.md#rolling-resistance-propeller-installation-loss-and-brakes-124)) is a 0.03 rolling coefficient plus a plugin propeller installation loss that is gone by the climb speeds.

### Fit

All on KCDW runway 22, 178 ft pressure altitude, 3,150 lb, ISA unless noted; diagnostic variants via `--set sr20g6/field/tune/prop_loss...`.

| Card | Rolling | Loss share, fade J | Lift-off KIAS | Roll ft (error) | Total ft (error) |
| --- | ---: | --- | ---: | ---: | ---: |
| GA1 to-base (1.23) | 0.074 | none | 75.6 | 1,567 (−8.4%) | 2,387 (−7.0%) |
| GA1 to-rc30 | 0.03 | none | 75.6 | 1,375 (−19.6%) | 2,181 (−15.0%) |
| GA1 b-to-l10 | 0.03 | 0.10, 0.42–0.55 | 75.5 | 1,562 (−8.7%) | 2,423 (−5.6%) |
| GA1 b-to-base | 0.03 | 0.14, 0.42–0.55 | 74.5 | 1,584 (−7.4%) | 2,533 (−1.3%) |
| GA1 b-to-l18 | 0.03 | 0.18, 0.42–0.55 | 74.2 | 1,663 (−2.8%) | 2,660 (+3.6%) |
| GA1 b-to-l20-f30 | 0.03 | 0.20, 0.30–0.46 | 75.6 | 1,641 (−4.0%) | 2,463 (−4.0%) |
| GA1 b-to-l18-f35 | 0.03 | 0.18, 0.35–0.48 | 75.2 | 1,646 (−3.8%) | 2,493 (−2.9%) |

A late fade (0.42–0.55) also slowed the climb to 50 ft; ending it by J = 0.48 keeps the air segment near the handbook's 856 ft. The chosen 0.21 with 0.35–0.48 was then flown without overrides on a124c (`c-to-base` −2.7% / −0.4%, `c-to-cold` at 0 °C +2.1% / +1.0%) and validated below.

The 2,600 lb card lifted off late (71.8 KIAS against 69) because the scripted pilot's nose lift lags at the forward pilot-only CG; from 1.24 its rotation cue is 61 KIAS, which only moves the pilot, not the aircraft.

### Acceptance

A take-off card passes when both speeds are within 3 kt of the handbook, the run is otherwise valid, the **ground roll is within 10%** and the **total to 50 ft within 10%** of their respective interpolated handbook values. `takeoff.py` uses [the shared limits](runway_limits.py). Anything flown with `--set`, `--rolling-co` or `--fine-stop` is diagnostic only. The initial trials at this airport could only vary temperature. X-Plane 12.4 ignored both the flight request's altimeter setting and live writes of the regional sea-level pressure (`to-q880-base`, `to-q900-base` stayed at 178 ft pressure altitude), so density is varied with temperature only. `--qnh` is kept but the card refuses to run unless the pressure altitude actually moves.

### Validation (a124d, session SR20FE_SQ1)

Field pressure altitude 178 ft, no wind, flaps 50%, full power, POH technique. Handbook values are interpolated in temperature; the ISA row was in the fit, the others are hold-outs.

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| air-to-isa | 3,150 | 15 | 74.5 / 80.0 | 1,667 (1,710), −2.6% | 2,557 (2,566), −0.4% | distances pass; card marked for wheel recontact |
| air-to-isa-r (repeat) | 3,150 | 15 | 74.5 / 80.0 | 1,665, −2.7% | 2,557, −0.4% | as above |
| air-to-20c | 3,150 | 20 | 74.5 / 80.0 | 1,727 (1,778), −2.9% | 2,638 (2,662), −0.9% | as above |
| air-to-40c | 3,150 | 40 | 75.4 / 79.5 | 2,019 (2,044), −1.2% | 2,949 (3,034), −2.8% | pass |
| air-to-2600-isa | 2,600 | 15 | 73.1 / 78.5 | 1,471 (1,038), +41.6% | 2,115 (1,589), +33.1% | invalid: no rotation |
| air-to-2600-30c | 2,600 | 30 | 73.1 / 78.0 | 1,420 (1,159), +22.5% | 2,094 (1,760), +19.0% | invalid: no rotation |
| air-to-2600-0c | 2,600 | 0 | — | — | — | setup failed: brakes crept at full power |

At 3,150 lb every roll is within the 5% and every total within the 7% acceptance; the spread of the roll error over 15 to 40 °C is 1.7 points (−1.2 to −2.9%), and the repeat agrees within 2 ft. The "wheel recontact" mark comes from the scripted pilot's slow rotation (the mains touch once more just after lift-off), not from the distances. The 2,600 lb cards do not measure the aircraft: the scripted pilot holds about 0.35 of back stick with neutral trim from 61 KIAS, and the nose does not rise until 73 KIAS at the forward pilot-only centre of gravity, 4 kt beyond the handbook lift-off speed. Fixing the scripted rotation is left out (pilot tuning); the 2,600 lb rows stay unvalidated. The 0 °C, 2,600 lb run-up crept at 0.55 static brake coefficient, so 1.24 holds at 0.75 (see [airframe](airframe.md)); its re-check follows.

Re-check on the merged 1.24 build (`r124b`, static hold 0.75): `r-air-e-to-0c`, 3,150 lb at 0 °C, held the run-up and rolled 1,561 ft (+2.0% against 1,530) with 2,336 ft total (+1.0%), a pass; `r-air-e-to-isa` repeated the ISA result exactly (−2.7%, −0.4%); `r-air-e-to-2600-0c` now held at full power (the 0.55 failure is gone) but still lifted off late with the old pilot (+22.5% roll), so it does not count.

**Acceleration measured without the rotation.** Because the scripted rotation decides where the wheels leave, the cards also report the ground distance at which the indicated airspeed reaches the handbook lift-off speed, against the handbook roll (`ft_at_book_liftoff_kias`, `accel_error_pct` in `takeoff.py`, not scored). On the merged build (`SR20FE_SQ1/SQ2`, `air-p-to-*`): 3,150 lb to 75 KIAS, 1,696 ft against 1,710 (−0.8%); 2,600 lb to 69 KIAS, 1,099 ft against 1,038 at ISA (+5.9%, repeat +5.8%), +6.5% at 0 °C and +4.5% at 30 °C. **Light-weight acceleration is about 4.5 to 6.5% long, at or just past the 5% limit.** The propeller loss is not retuned for it: the full-weight fit would move. The 3,150 lb repeat on the same build (`air-p-to-isa`) passed cleanly at +0.9% roll and −0.4% total.

The 2,600 lb rotation is a scripted-pilot limit (proportional only: 0.145 of back stick plus 0.045 per degree of pitch error, settling at 0.32 to 0.39 with the nose at −1° for 5 s at the forward pilot-only centre of gravity). The light-weight pilot uses 0.35 instead of 0.145 for the fixed share; the 3,150 lb pilot is unchanged. One retry was flown with it; no further pilot tuning. Results (`SR20FE_SQ3`): `air-q-to-2600-30c` lifted off at 67.2 KIAS, roll 1,124 ft against 1,159 (−3.0%) and total 1,862 against 1,760 (+5.7%), a pass, with 69 KIAS reached at 1,223 ft (+5.5%); `air-q-to-2600-isa` roll 1,002 ft against 1,038 (−3.5%) but total 1,717 against 1,589 (+8.1%, over the 7%) with a wheel recontact, 69 KIAS at 1,111 ft (+7.0%). The early, flat lift-off with the stronger pull shortens the roll and lengthens the air segment; the 2,600 lb rows stay at the limit, as the acceleration figures say.

## 1.26 flap lift

The corrected [flap lift](airframe.md#flap-lift) means the wing needs about 2° more nose-up for the same lift at 50% flaps, and the flaps no longer raise the nose by themselves. The scripted pilot had been set up for the old wing. It held the nose down until 80 KIAS and lifted off at 82 (`SR20FE_FL2/40-to-isa`), although the aircraft reached 75 KIAS within 1% of the handbook roll. Its back stick and climb attitude were raised once for each weight (`SPEEDS` in `takeoff.py`). The climb attitude there is only what the pilot aims at. From 10 to 50 ft the nose averaged 9.8° at full weight, against 7.7° in 1.24 and the [7.5° Cirrus recommends](airframe.md#outside-evidence). The aircraft was not changed for these results (`SR20FE_FL3`):

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| 695-to-isa | 3,150 | 15 | 75.0 / 79.5 | 1,723 (1,710), +0.8% | 2,593 (2,566), +1.0% | pass |
| 80-to-isa-r (repeat) | 3,150 | 15 | 75.0 / 79.5 | 1,723, +0.7% | 2,590, +0.9% | pass |
| 696-to-30c | 3,150 | 30 | 75.1 / 79.2 | 1,908 (1,909), 0.0% | 2,825 (2,845), −0.7% | distances pass; card marked for wheel recontact |
| 697-to26-30c | 2,600 | 30 | 67.1 / 72.4 | 1,137 (1,159), −1.9% | 1,857 (1,760), +5.5% | pass |
| 694-to26-isa | 2,600 | 15 | 67.0 / 72.5 | 1,026 (1,038), −1.2% | 1,712 (1,589), **+7.7%** | over the 7% and wheel recontact |

The light ISA total was +8.1% in 1.24 and stays just over the limit. Light-weight acceleration is a little slower than before, 8.2% and 9.6% long to 69 KIAS against 5.5% and 7.0%. Less flap lift leaves more weight on the wheels during the roll, and the nose now comes up sooner.

## 1.27 flap lift

The slightly smaller lift at 50% flaps changes little. Same cards and pilot settings as 1.26:

| Card | Weight, lb | OAT, °C | Lift-off / 50 ft, KIAS | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|---|---|
| `SR20FE_FR3/30-to-isa` | 3,150 | 15 | 74.9 / 78.3 | 1,721 (1,710), +0.6% | 2,502 (2,566), −2.5% | pass |
| `SR20FE_FR3/32-to26-isa` | 2,600 | 15 | 66.5 / 71.1 | 998 (1,038), −3.9% | 1,649 (1,589), +3.8% | distances pass; card rejected for speed |
| `SR20FE_FR4/32-to26-isa` (repeat) | 2,600 | 15 | 66.5 / 71.1 | 998, −3.9% | 1,648, +3.7% | the same |

The light takeoff now meets both distances, but it crosses 50 ft at 71.1 KIAS, 3.9 kt under the handbook's 75. The card allows 3 kt. A shorter distance at a lower speed is not a better match, so this card still counts as a miss. The 30 °C takeoffs were not repeated.

### Light takeoff speed in the 1.27 traces

The two light runs above reached 69 KIAS at 1,156 ft, 11.3–11.4% beyond the reference roll of 1,038 ft. Both were already about 3 ft airborne by then. At the sample closest to the reference total distance of 1,589 ft, both were only 41 ft high at 71.2 KIAS and 13.0° pitch. The corresponding full-weight run reached its 75 KIAS liftoff target at 1,727 ft, 1.0% beyond the reference roll. The light distance result benefits from early liftoff. On the new build compare speed against distance before rotation, then repeat with altered pitch inputs to separate acceleration from rotation technique.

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

The driver rejects speed errors over 3 kt at either event, more than 6 m track deviation or 5° bank, sampling gaps above 0.35 seconds, configuration or engine errors, weight errors above 1 kg and unsuitable weather. The engine checks require full throttle, 2,700 ±75 rpm, no significant wear penalty and flow within 1 US gal/h of the ISA target. Weather tolerances are 0.3 m/s wind and ±2°C from ISA. Allow ±10% for ground roll and ±10% for total distance. Earlier tests from 1.24 through the first 1.38 trials used 5% and 7% respectively. These are engineering tolerances for the simulator.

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

## 1.28 governor and pitch response

The 3,150 lb ISA check (`SR20FE_128a/25-takeoff`) reached 2,700 RPM at brake release. Liftoff was at 74.9 KIAS, crossing 50 ft at 78.3 KIAS against targets of 75 and 81. The ground roll measured 1,722 ft against 1,710 (+0.7%). The total distance was 2,504 ft against 2,566 (−2.4%). All four measurements passed the existing limits. The flaps were at 50% and the estimated clean-flight pitching moment is zero at that detent. No light or hot-day result is implied.

## Wheel contact in 1.35

The simulator pilot, speed and distance limits are unchanged. A plugin counter increments on every flight-loop transition from any tire on the ground to all three clear. Each takeoff must have exactly one transition across the logged run. This catches short returns even if both surrounding network samples show clear wheels. The counter does not resolve events inside a physics substep. The external trace still rejects any return. The review retains first and final brackets, and always uses the first departure to score.

`--field KTEB` selects runway 24 as a third field. Check 2,600 and 3,150 lb at ISA and 30°C before reviewing with `runway_gate.py --require-independent --require-holdout`. Use `--field KHPN` for Westchester County runway 16 at a nominal 437 ft. Add `--require-westchester` to require both weights and both temperatures there. At KHPN, the initial 1.35 checks exceeded the slope limit. Retain their results as slope rejections. Use `--field KEWR` for a separate check on Newark 11 with `--require-newark`. Keep the KMMU, KTEB, KHPN and KEWR checks separate from KCDW and use separate directories for each pilot and aircraft build. Changing a field's status after seeing its results would invalidate the independent check.

### Reviewing brief returns

Each increase in `wheels_off` defines a departure interval between two samples. The network can miss the entire airborne part of a brief liftoff. Score roll, speed and slope from the earliest interval indicated by either the counter or the sampled wheels. Preserve the two network brackets as `sampled_first_ft` and `sampled_final_ft`. The `counter_windows` record gives the first and last count represented by each interval, including multiple departures within one sample gap. It cannot recover an exact airborne time between samples. Use `first_roll_ft` and `first_liftoff_kias` in the reconstructed review when comparing older flights. Their raw JSON retains the original measurement.

The 1.35 follow-up also reads local vertical velocity in m/s, simulator frame period in seconds and the deflection rate of each wheel in m/s. A positive deflection rate means compression. These are observations only. A rate on either side of an unsampled return cannot establish the rate at contact.

Under `sr20g6/field/`, `gear_contact_s` and `gear_contact_peak_n` record the elapsed time and peak vertical gear reaction of the current continuous contact. They hold the completed values in the air. A new touchdown starts a new measurement. A negative peak means unavailable. The count reveals missed intervals, even when both network samples show clear wheels. The review reports each observed return in `recorded_returns` and counts unresolved intervals in `unresolved_returns`. Never use the peak as an impulse or filter a return by its size.

For a comparison across restarts, supply each additional folder with `--continuation`. With `--both-pilots`, the reviewer checks the eight original cases and the extended revised matrix separately and retains every repeat. Additional required fields apply to the revised pilot. Any field flown by either pilot must also be complete for that pilot. A duplicate name, a different aircraft or version, or a different driver for the same test invalidates the comparison. Use `--replay` only for the named earlier 1.35 coefficients. The default uses the final schedule. Check the aircraft and binary hashes separately.

## Later rotation at 2,600 lb

Use `--pilot later` for a separate simulator comparison. At 2,600 lb the revised pilot begins the pull at 62 KIAS and blends into a 7.8° climb reference. The later pilot begins at 63.25 KIAS and blends into 8.65°. The 3,150 lb pilot and both maximum-braking landing profiles are identical to the revised inputs. The original pilot remains the default.

The light reference speeds are about 69 KIAS at liftoff and 75 KIAS at 50 ft (POH 11934-005, page 5-21). The cue and pitch are estimates for the scripted pilot in this simulator. They are neither POH instructions nor recommended pilot technique. The controller does not use wheel contact to decide when to pull. Scoring retains the first liftoff, including a single airborne frame. Compare all three pilots separately.

The separate `--pilot later --light-rotation whole` comparison uses a whole-knot cue of 63 KIAS and 8.5° at 2,600 lb. These inputs were first screened at Newark after the two 30 °C returns. A small change in the point where the mains unload can alter which part of the runway they traverse at low load. Use the same settings on every field and temperature. Fly a new set of 3,150 lb controls under the same flag. They use the unchanged heavy inputs. The reviewer keeps this whole-knot series separate and never fills incomplete cases with earlier departures.

### Timing sensitivity

The optional `--interpolate-cue` experiment measures the trigger time between the first samples straddling the cue. It uses the observed elapsed time for the pull, removing the standard driver's fixed 40 ms lead. It never sends a command before the crossing is observed. Session S136e still recorded a wheel return with this option. Retain the sample-triggered driver for reproducing S136d. Compare the timing experiment separately.

## Departure trace in 1.36

The simulator log contains a short read-only trace starting up to six flight loops before a departure at 20 m/s or faster. The plugin collects another half second, with a 160-frame limit for the complete trace. It buffers the samples until the window closes. A load or missing wheel sample discards pending history. Each row gives signed time relative to the first airborne frame, the plugin step, the three contact flags, total upward gear reaction, local vertical velocity, wheel loads, deflections and rates. Arrays use nose, left main, right main order. Positive rates mean compression.

Run `python tools/sr20g6/departure_log.py <saved-Log.txt>` to extract the events in order. Each return points to its first, peak and last frame using zero-based indices. A return at the end of the trace may continue beyond the window. The extractor rejects incomplete records or missing measurements. Match the events to the individual flights before interpreting the trace. A runway start or reposition can produce extra events. The full-flight counters still decide the contact check, including any later return and every single-frame touch.

For a trace with a return, `main_travel` compares each main's reported deflection change with the integral of its rate. The interval starts at first liftoff and ends at the greatest deflection through the last return. Each side can peak at a different time. The calculation uses a trapezoid per recorded step and reports millimeters. Differences may include filtering or reference-point motion. They cannot establish runway height or cancel a contact.

## Elevated departures in 1.38

Use `takeoff.py --field KSLC --pilot later --light-rotation whole`
with **16L** for the regular high-field checks. Run 3,150 lb at
ISA, 2,600 lb at ISA, 2,600 lb at 30 °C, then 3,150 lb at 30 °C.
Include `--require-elevated` in the main review. Keep rate, slope
and wheel-contact checks active.

For a separate [pavement comparison](../../docs/sr20g6/verification-1.38.md#elevated-pavement-survey),
add `--field KSLC` to both the [probe header build and the parked survey](landing.md#surveying-the-loaded-pavement).
Runway 17 had the smallest worst local grade among the runways
whose mean grades stayed within 0.2%. In its own monitored session
use `elevated_runway.py` at normal speed with the same version and
observer aircraft. Supply `--port`, `--acf`, `--version 138` and a
fresh numbered `--out` directory per run. Use `--weight 3150 --day ISA`,
`--weight 2600 --day ISA`, `--weight 2600 --day 30` and
`--weight 3150 --day 30`, in that order.

After the simulator exits, use `elevated_runway.py --review` with the
session directory. It checks the plugin, observer, recorded pilot
commands and departure counts against the simulator log. This series
cannot count toward 16L acceptance.

Run `departure_surface.py --session` with the completed session
directory and `--survey` with the parked Salt Lake survey JSON.
It reports the aircraft elevation grade, the contribution from
rotation height, the ground grade inferred from simultaneous
readings and a separate pavement estimate. Compare the
[flight and survey estimates](../../docs/sr20g6/verification-1.38.md#separating-aircraft-rise-from-pavement-grade)
before attributing a slope rejection to the scenery. Existing
acceptance results use the original aircraft elevation check.

### Matched rotation handover experiment

[rotation_transition.py](rotation_transition.py) compares two
test pilots under each of the 14 [earlier conditions](rotation_trial.py).
Use only the instrumented V or U copy at normal speed. Do not use
these variants in the ordinary matrix. Keep the standard rotation
cues of 71 KIAS at 3,150 lb and 63 KIAS at 2,600 lb.

Both variants limit the stick rate to 0.38 of travel per second.
The early pitch reference starts at 1.55°, increases by 1.3°/s
and stops increasing at 4.5°. The climb references are 5.4° at
3,150 lb and 7.2° at 2,600 lb. Their airspeed corrections remain
0.48°/kt with limits of 1.25° and 1.5° respectively. The goals
and extra rotation input use the same smooth transition. These
are simulator control settings chosen to test early unloading
and acceleration.

* The clock variant blends from 1.9 to 3.4 seconds after the cue.
* The speed variant blends from 1.5 kt below to 1.5 kt above
  the approximate handbook liftoff speed for that test weight.

The two pilots use the same yaw and roll controller. Neither
takes wheel status, runway, temperature or distance as a control
input. Compare the variants directly to isolate the timing change.
Both differ from the normal pilot in other respects.

Issue `fly <case> <profile>` with the harness port, output folder,
trial path and version. Use `schedule()` for the first session and
`schedule(True)` for the second. Within each pair the starting
order alternates, then reverses in the other session.
After shutdown run `review <session>` on each and
`compare <first-session> <second-session>` on the pair.
Check every control decision and response, first departure,
airborne interval, reported grade, handbook speed and distance.
A changed pilot cannot establish a fix to the aircraft itself.

### Aft stick rate during rotation

[rotation_rate.py](rotation_rate.py) retains the airspeed transition
above and changes only the rate limit in the aft direction. Test
0.32 and 0.28 of travel per second against the earlier 0.38 rate.
For a sustained request, these limits add about 0.30 and 0.56 s
respectively to reach 0.60 aft from center. The commands still
follow the same pitch feedback and the easing limit stays at
0.38 per second. The actual maximum input depends on the motion
of the airplane. The experiment tests whether slowing the initial
pull reduces early rebound without sacrificing performance on
other surfaces or at the other weight.

Retain the same 14 cases and the same cue for each weight. Use
`fly <case> moderate` and `fly <case> slow` in the order from
`schedule()`. Reverse each pair in the second session with
`schedule(True)`. Validate each with `review <session>` and
the pair with `compare <first> <second>`. Keep the 0.38 runs
separate when comparing pilot settings across sessions. Check
both distance errors, speed, grade, all wheel returns, rotation
rate and stick histories. No trial changes the installed pilot,
aircraft or release scores.

### Counting every return and measuring final release

Use [departure_returns.py](departure_returns.py) with a closed,
monitored 1.38 session directory. A return is named by the
departure that ends it. The first release has no preceding
return. The full-run counter includes releases with no airborne
network sample. Each new half-second log starts at a release.
Each contact interval contained entirely inside that log ends
at another release. Never add an unfinished interval at the end
of the log to the count from the next log.

Where a complete interval is visible, compare the sum of loaded
frame times and the peak reaction with the onboard values read
while airborne. Use the printed precision. Keep missing readings
explicit. The independent impact observer can also measure the
time from first main contact to the next clear sample. This span
has a different clock and excludes any later contact within
the same one-second record.

The report keeps the originally scored ground roll and gives
a second distance bracket around the last change in the departure
counter. Flag the whole bracket only when both ends fall beyond
the same ±10% boundary. Exit status 2 means there was a return.
Ordinary acceptance always rejects a wheel return.

### Repeating the 48 departures with an airspeed cue

[rotation_matrix.py](rotation_matrix.py) tests one combination
selected from the rate and timing experiments. It retains the 71
and 63 KIAS cues, 5.4° and 7.2° climb references, and airspeed
handover described above. Use 0.32 per second aft at 3,150 lb
and 0.38 at 2,600 lb. Both use 0.38 for easing forward. At the
nominal extra rotation command this gives similar times to reach
0.50 and 0.65 aft, about 1.56 and 1.71 s respectively. The
actual motion depends on feedback. The rule is the same for
all temperatures, fields and repeats. There is no interpolation
between loads. It is a diagnostic test pilot.

Use the closed ordinary runway sessions for the same monitored
build. Include the 22 normal takeoffs in the first session and
26 in the second. Retain their case numbers, directory names and
order. Omit the landings and accelerated screens. For each
takeoff invoke `rotation_matrix.py fly <reference-takeoff.json>`
with the harness port, new output folder, aircraft path and version.
The new request is built from the schedule. Its identity, pilot
settings and input hashes are checked against the originals.

After clean shutdown run `rotation_matrix.py review --reference
<first-original> <second-original> --sessions <first-repeat>
<second-repeat>`. Compare reference and trial by case. Review
the counts, roll and total errors, speeds, grade, and final release
bracket on every flight. Leave a midpoint just beyond the allowed
error as a failure even if the roll bracket overlaps the limit.
The check also verifies the original 63-card distribution, the
build, observer, control commands, full departure record and
restoration. Retain both series. No outcome changes the underlying
acceptance decision.

### Reviewing a stopped rate comparison

A memory stop can leave an incomplete opposite-order run. Keep
the full first session and every saved restart. Resume the reverse
order only at the beginning of a pair. Keep an interrupted roll
that lacks a 50 ft crossing or restoration record as a failed
capture. Its file is outside the pilot comparison. Never use
partial samples to fill out another trace.

For closed sessions with intact flights use
[rotation_segments.py](rotation_segments.py). Supply the full
first session followed by the reverse sessions in launch order.
It validates the trial, startup, observer, quit, restoration,
control sequence, raw frame counts and unique traces for each.
At each restart use the longest contiguous series of complete
pairs beginning at the next required case, choosing the earliest
if lengths tie. Selection uses case number and pilot order only.
All repeated prefixes and unmatched flights remain in
`additional` with individual scores and session identifiers.
The result identifies the source of each flight and is a split
comparison. It cannot qualify as an uninterrupted run.
