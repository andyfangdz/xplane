# Full-flap landing card

Use only in a disposable, [dedicated simulation session](../flight-test-harness/README.md#sr20-g6-field-edition). A run replaces the current flight and pauses the session again at the end. Wait for the session readiness marker before issuing a request. Use a fresh output directory for each attempt.

```powershell
python tools/sr20g6/landing.py --port 8097 --out tmp/sr20g6/landing1 --version 118 --brake .13
```

The [POH reference](poh/README.md) is the full-flap 3,150 lb landing on a dry, level, paved runway in calm air. The simulator checks KCDW runway 22. The runway frame comes from the flight-test harness and uses the displaced threshold as zero. Simulator terrain, tire coefficients and the pilot's flare and braking technique can affect the result.

The optional `--fine-stop` (5–11 degrees) and `--rolling-co` (0.01–0.08) switches allow diagnostic trials of propeller minimum pitch and tire rolling resistance. The driver sets them once while paused, verifies them throughout the card, then restores and verifies the original settings. A diagnostic run cannot qualify an aircraft build.

## 1.24 maximum braking

```powershell
python tools/sr20g6/landing.py --port 8097 --out NEW_DIR --maximum [--oat 30] [--flaps 50]
```

The handbook landing table (POH 5-27 conditions) assumes a 3° power approach at 78 KIAS with full flaps and idle by touchdown; its braking advice (POH 4-22, maximum braking effectiveness) is flaps up, yoke full back and maximum braking. `--maximum` flies that: once the nose wheel is down it retracts the flaps, brings the yoke smoothly to full aft over 1.5 s and ramps both toe brakes to full at 1.5 per second, easing off only on a skid. `--flaps 50/0` uses the handbook approach speeds 82 and 87 KIAS; `--oat` sets field temperature. The calibrated 13% pedal used up to 1.23 remains available with `--brake`, but is no longer the reference technique.

With the 0.03 rolling coefficient, maximum braking at constant brake coefficients gave (`SR20FE_GA1`, ISA, 3,150 lb):

| Brake coefficient | Roll ft (error vs 857) | Total ft (error vs 2,644) | Mean decel 50–10 kt |
| ---: | ---: | ---: | ---: |
| 1.0 (donor) | 378 (−55.9%) | 2,102 (−20.5%) | 5.11 m/s² |
| 0.6 | 504 (−41.2%) | 2,228 (−15.7%) | 3.72 m/s² |
| 0.5 | 562 (−34.5%) | 2,287 (−13.5%) | 3.25 m/s² |

The coefficient that holds a cold full-power run-up (0.55) would stop the aircraft a third short of the handbook, hence the plugin schedule in [airframe](airframe.md#rolling-resistance-propeller-installation-loss-and-brakes-124): 0.55 at a standstill, a fitted rolling value above 3 m/s.

Acceptance: by the maximum-braking technique the **ground roll within 5%** and the **total within 7%** of the handbook (`LIMITS` in `landing.py`), with the same validity gates as before.

### Validation (a124d, session SR20FE_SQ1)

3,150 lb, full flaps, 78 KIAS at 50 ft, idle, maximum braking with flaps retracted and full back stick after touchdown. Field pressure altitude 167–185 ft, no wind.

| Card | OAT, °C | Roll, ft (handbook) | Total, ft (handbook) | Time to 95% brake, s |
|---|---|---|---|---|
| air-la-max-isa | 15 | 875 (857), +2.1% | 2,605 (2,644), −1.5% | 1.9 |
| air-la-max-isa-r (repeat) | 15 | 877 (857), +2.3% | 2,606 (2,644), −1.4% | 2.0 |
| air-la-max-30c | 30 | 930 (902), +3.1% | 2,691 (2,727), −1.3% | 1.9 |
| air-la-max-0c | 0 | 821 (815), +0.8% | 2,496 (2,567), −2.8% | 1.2 |

All four pass. The ISA point was in the fit (rolling brake coefficient 0.26); 0 and 30 °C are hold-outs, with a roll-error spread of 2.3 points. On the merged build with the 0.75 static hold (`r124b`, `r-air-e-la-max-isa`) the ISA card gave 866 ft (+1.0%) and 2,596 ft total (−1.8%). Before 1.24 the same technique stopped in 378 ft (−56%) at the old coefficient.

### 1.26 flap lift

With the corrected [flap lift](airframe.md#flap-lift) the approach needs about 3° more nose-up and the flare more back stick. The scripted pilot stopped at 0.62 of travel and arrived at 370 fpm (`SR20FE_FL2/43-la-isa-max`). It may now use 0.9 and hold 8° instead of 7°. Full flaps and maximum braking, 3,150 lb (`SR20FE_FL3`):

| Card | OAT, °C | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|
| 693-la-isa | 15 | 896 (857), +4.5% | 2,608 (2,644), −1.4% | pass |
| 81-la-isa-r (repeat) | 15 | 897, +4.6% | 2,607, −1.4% | pass |
| 698-la-30c | 30 | 945 (902), +4.8% | 2,690 (2,727), −1.4% | distances pass; card marked for a bounce |
| 66-la-f50, flaps 50%, 82 KIAS, before the 8° change | 15 | 1,000 (1,091), **−8.3%** | 2,846 (2,810), +1.3% | roll over the 5% |

The full-flap roll is about 20 ft longer than in 1.24 because the aircraft touches down about 1 kt faster. The flaps 50% landing had not been flown with maximum braking before, so there is no earlier figure to compare.

### 1.27 flap lift

Same technique and pilot settings as 1.26, maximum braking, 3,150 lb:

| Card | OAT, °C | Roll, ft (handbook) | Total, ft (handbook) | Status |
|---|---|---|---|---|
| `SR20FE_FR3/31-la-isa` | 15 | 875 (857), +2.1% | 2,631 (2,644), −0.5% | pass |
| `SR20FE_FR3/33-la-f50`, flaps 50% | 15 | 997 (1,091), **−8.6%** | 2,892 (2,810), +2.9% | roll over the 5% |
| `SR20FE_FR4/33-la-f50` (repeat) | 15 | 997, **−8.5%** | 2,894, +3.0% | the same |

With more lift at full flaps the roll is closer to the handbook than in 1.26. The flaps 50% roll is short by the same amount as before. The 30 °C landing was not repeated.

## Measured results before 1.24

**Version 1.17 stopped 2,572 ft beyond the 50 ft crossing, including 817 ft on the ground.** The following runs used a calibrated pedal setting of 0.13 at the default aircraft settings of each version. These individual flights do not establish repeatability on a single build.

| Build | Rolling coefficient | 50 ft KIAS | Touchdown KIAS | Roll, ft | Roll error | Total, ft | Total error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.12 | 0.060 | 78.09 | 62.65 | 879 | +2.49% | 2,661 | +0.65% |
| 1.13 | 0.074 | 78.09 | 62.41 | 821 | −4.27% | 2,589 | −2.08% |
| 1.16 | 0.074 | 78.09 | 62.59 | 826 | −3.70% | 2,585 | −2.24% |
| 1.17 | 0.074 | 78.09 | 62.48 | 817 | −4.71% | 2,572 | −2.71% |

The interpolated level-runway references were approximately 857.4 ft of roll and 2,644.1 ft total at about 175 ft pressure altitude and 14.65 °C. Errors use unrounded distances. The first contact interval covered 10.7 ft in 1.12, 10.8 ft in 1.13, 11.4 ft in 1.16 and 4.1 ft in 1.17.

The raw traces are in `Output/performance-tests/SR20FE_112/la1/landing.json` and `Output/performance-tests/SR20FE_113/la1/landing.json` under X-Plane. Both recorded zero measurement rejections and zero control restoration errors.

## Measurement quality

For the 1.17 landing repeat the recorder reads 24 datarefs concurrently
and groups the six independent control writes for each pilot decision.
All six must finish before sampling again. The control equations and
scoring gates remain unchanged. An interval over 0.18 s in the landing
window disqualifies the measurement.

## Comparing brake response

The 1.16 pair used the same KCDW approach and aircraft settings. Increasing the mean pedal limit from 0.13 to 0.26 shortened the measured roll by **288 ft** to 538 ft (−37.26%). Total distance fell to 2,307 ft (−12.75%). This run met the measurement gates and missed both distance limits. Touchdown groundspeeds differed by only 0.12 m/s. The 0.26 run reached 95% of the pedal command 1.21 s after contact, compared with 0.97 s for 0.13.

Each cell below gives mean deceleration in m/s² between the indicated **groundspeed** crossings in knots. The 50–10 kt column uses the entire interval.

| Version | Pedal | 50–40 | 40–30 | 30–20 | 20–10 | 10–5 | 50–10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.16 | 0.13 | 1.996 | 1.956 | 1.840 | 1.799 | 1.766 | 1.894 |
| 1.16 | 0.26 | 3.232 | 3.214 | 3.168 | 3.141 | 3.089 | 3.188 |
| 1.17 | 0.13 | 2.002 | 1.967 | 1.838 | 1.810 | 1.771 | 1.901 |

All three traces report zero main-wheel skid ratio from 50 to 5 kt. Wheel spin-up at first contact lies outside these intervals. The simulator's skid flag alone cannot establish zero physical slip. At 0.13, the 50–10 kt interval covered 542 ft in 1.16 and 540 ft in 1.17. At 0.26 in 1.16 it covered 326 ft. Deceleration includes rolling resistance, propeller and aerodynamic forces and local grade. The handbook gives no pedal-force curve. These measurements support retaining the current tire settings pending independent pedal-force, brake torque or stopping data.

Reproduce the comparison from saved files without connecting to X-Plane. Use a fresh output directory.

```powershell
$evidence = 'D:/X-Plane 12/Output/performance-tests'
python tools/sr20g6/landing.py --compare "$evidence/FE116_StudyAudit/landing13" "$evidence/FE116_StudyAudit/landing26" "$evidence/SR20FE_117c/landing" --out tmp/sr20g6/brake-history
```

The resulting `braking.json` records each trace hash, original status, distance scores and measurements. It pairs different pedal limits within a version and technique when rolling coefficient and propeller fine stop match and touchdown groundspeeds are within 0.5 m/s. Differences use higher input minus lower input. The report excludes rejected, diagnostic and incomplete measurements. Review configuration, weather and session logs before interpreting a pair.

The same measurements appear in new `landing.json` files under `braking.bands_kt`. Linear interpolation locates each descending speed crossing in simulator time and runway distance. The positive deceleration is speed lost divided by elapsed time. Means use trapezoidal integration over actual sample times. Bands with fewer than two interior observations remain blank. Command and pedal readback are left/right means. Peak skid is the larger main-wheel ratio across the interval.

Beginning with the 1.18 recorder, new traces include each wheel's final brake ratio, skid speed, angular speed and nominal tire radius. The report averages the two main-wheel brake ratios and records the time average of the higher main-wheel skid speed. Estimated longitudinal slip is one minus mean main-wheel peripheral speed divided by groundspeed. Tire compression, yaw and asynchronous samples can bias the estimate. Signed values are preserved. Earlier traces lack these wheel channels and report nulls.

## Braking technique

The test uses **ordinary braking with the flaps extended**. The [short-field procedure on 4-21–22](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=151) describes a separate maximum-effect technique with flap retraction, full aft yoke and braking limited by skid. The distance table gives no specific pedal pressure. This driver cannot establish maximum-effort stopping performance.

The `--brake` argument sets a fixed, dimensionless mean toe-pedal command. Pressure builds after all three wheels touch at 0.35 command units per second, starting at least 0.25 seconds after main-wheel contact. The pilot backs off at 1.8 units per second if either main tire's skid ratio exceeds 0.18. Steering uses a small differential between the two pedals. The pilot never uses distance remaining to set brake pressure. The trace includes both requested and measured inputs.

The optional `--progressive` pilot eases into both pedals over two seconds of simulator time once the nosewheel is down and at least 0.25 s have passed since main-wheel contact. The chosen duration models a gradual squeeze. At fraction `u` of the interval the demand is `limit × u² × (3 − 2u)`. Differential steering stays within available pedal demand. Loss of contact resets the squeeze. The same skid threshold and release rate apply, with reapplication limited to 0.7 units per second. The squeeze reads no speed, stopping distance or POH target. Keep the techniques separate when assessing repeatability.

```powershell
python tools/sr20g6/landing.py --port 8097 --progressive --brake .13 --out tmp/sr20g6/squeeze13
python tools/sr20g6/landing.py --port 8097 --progressive --brake .26 --out tmp/sr20g6/squeeze26
python tools/sr20g6/landing.py --compare tmp/sr20g6/squeeze13 tmp/sr20g6/squeeze26 --out tmp/sr20g6/squeeze
```

The first full-flap probe reached 78.12 KIAS at 50 ft but touched down with a nose-low attitude on a sloping section. The revised pilot starts the roundout earlier and compensates for loss of propwash. In the second probe, version 1.11 with 0.025 rolling resistance, it crossed at 78.10 KIAS on a −3.11° path and touched on both mains at 59.28 KIAS. Airborne distance was 1,835 ft versus 1,787 ft derived from the table. With a 0.52 pedal setting it stopped in 431 ft versus 857 ft, a 50% shortfall. The overall distance was 2,266 ft versus 2,644 ft.

While the pedals held 0.52, speed fell from 25.6 to 5.4 m/s over 4.4 s with no sustained skid. The mean deceleration, about 4.6 m/s², far exceeded the roughly 1.8 m/s² average needed to stop from that touchdown speed over the reference distance. These results informed the lighter 0.13 pedal input used for 1.12 and 1.13. **The calibration applies to that simulated pedal command only.** It does not measure hardware pedal force, establish maximum-effort braking or validate the tire model independently. The [Plane Maker manual, Fig. 3.33](https://developer.x-plane.com/manuals/planemaker/) explains why lowering the maximum tire friction to compensate would also affect steering and static holding capability.

## Pilot and measurements

The test requests an engine-running air start 8,900 ft before the threshold. It selects 400 lb in front, 230 lb aft and 168 lb in each tank. The simulator computes CG and consumes fuel normally. The assumed threshold elevation is 173.7 ft. With a 4 ft reference height this approximates the parked reading of 177.7 ft MSL at the runway start. Use `--offset` in feet only to correct a measured air-start elevation bias. Use `--runway-ft` to supply an independently measured runway elevation for the approach. Both values affect the start request. The actual crossing uses measured AGL.

The pilot disconnects servos, enables the pump, requests full flaps and controls yoke, pedals, power and toe brakes. It follows a 3° approach to 50 ft over the threshold at 78 KIAS. After the 50 ft gate the pilot reduces throttle, shallows the descent, then applies brakes after all three tires make contact. It adjusts brake pressure for skid and directional control. Nothing writes position, attitude, angular rates, velocities, surface angles or forces during the flight. After the attempt the driver pauses and restores the saved control inputs and joystick and toe-brake overrides.

The driver records the measured time and runway position at the interpolated 50 ft crossing, threshold height, first sampled wheel contact and sustained stop below 0.25 m/s. It reports measured distances along the centerline from the actual 50 ft crossing to stop and from first contact to stop. The latter is subject to a sampling interval, reported in feet. The reference uses [ground.csv](poh/ground.csv) at measured touchdown pressure altitude and outside air temperature, using the printed standard-day column as an additional temperature point. Distance error is 100 × (observed / reference − 1).

The path-angle estimate projects local velocity onto the vertical at the airplane using the first-order correction `vy + (x vx + z vz) / R` with R = 6,371,000 m. Local Y alone is vertical at the scenery origin. The difference is about 0.23° on this final.

The comparison includes a separate estimate for the average gradient between first contact and stop. For each percent of downslope, [POH 5-37](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=213) adds 27% of level ground roll to each distance. Each percent uphill subtracts 9% of level ground roll. The gradient uses aircraft elevation, so it includes small effects of aircraft pitch and gear compression. Local changes of grade can affect the result. This additional estimate leaves the dry, level test and its rejection criteria unchanged.

## In-flight recorder

Open **Plugins → SR20 G6 → Landing roll and brake inputs** or bind `sr20g6/field/braking`. No test script or pilot override is required. The instrument arms after three continuous seconds airborne above 50 kt groundspeed. Touchdown above 50 kt starts a ground-path integral at the first main-wheel contact, confirmed after 0.12 s. Once confirmed, a loss of main contact rejects the roll. A stop requires speed at or below 0.25 m/s for a second. A completed record remains visible during taxi. Re-arming or reloading clears it.

The instrument times interpolated 50 and 10 kt groundspeed crossings and uses their difference to calculate mean deceleration. Peak toe input is the larger left or right brake ratio. Skid is the larger main-tire skid ratio sampled under braking after a quarter second. These are simulator inputs and outputs. Neither pedal force nor tire friction on an actual surface can be inferred from them.

The landing script also measures distance independently along the runway. Add `--progressive` for a two-second ramp and select the plateau with `--brake`. Keep both traces. Run `python tools/sr20g6/landing.py --compare first-folder second-folder --out comparison-folder` for the matched speed intervals. Comparing applied inputs, tire response and the two distance measurements helps separate floating in the flare from braking after touchdown.

## Interpretation

Read `landing.json` even on a failed run. It retains the request, sample trace, pilot inputs, error or comparison, and cleanup checks. Web API reads are asynchronous across simulator frames. The score is provisional pending review of the simulator log, normal shutdown and an independent repeat. A single flight cannot establish landing calibration.

* Reject an unstable eight-second final, departures from 78 ± 3 KIAS, excessive bank or lateral displacement, a speed error over 2 KIAS at the 50 ft crossing, a path error over 0.55° there or a threshold height error over 8 ft.
* Reject a nose-only arrival, a bounce, a touchdown outside 1–9° pitch, a pre-contact sink faster than 300 ft/min, failure to reach idle, premature or missing braking, runway departure, measured rollout slope over 0.2% or missing stop.
* Reject mismatched controls, load, weather, version or engine state, excessive data gaps near landing, and failed cleanup. Out-of-tolerance results remain distinct from rejected flights. The engineering check requires both distances within 10% of the reference. These thresholds apply to this simulator test only.
## Progressive braking in 1.18

The two dry KCDW 22 tests in `SR20FE_118b` used 3,150 lb, full flaps and a two-second pedal ramp. Both met the measurement requirements. Only the lighter application met the 10% distance tolerance.

| Mean input | Runway roll | Recorder roll | Distance from 50 ft | 50–10 kt deceleration | Peak skid in interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 13% | 912.0 ft | 912.0 ft | 2,665 ft | 1.890 m/s² | 0% |
| 26% | 632.1 ft | 634.6 ft | 2,386 ft | 3.202 m/s² | 0% |

The recorder independently gave 1.892 and 3.198 m/s². The distances differed by less than the first-contact sampling uncertainty of 5.4 and 5.9 ft. Against the level reference of 857 ft of roll and 2,644 ft total, errors were +6.4% and +0.8% at 13%, and −26.3% and −9.8% at 26%. Tire brake ratios tracked commanded ratios in that speed window. A lower command cannot establish realistic maximum braking. Neither tire friction nor the physical controller profile was retuned from these two observations.
