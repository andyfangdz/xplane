# Landing distance tests

For the normal dry runway test, require **±10% on both landing roll and total distance from 50 ft**. Check the onboard roll against the same limit. See the [current distance policy](../../docs/sr20g6/verification-1.38.md#runway-distance-policy). Results below retain their original criteria.

The [landing sensitivity tests](#landing-sensitivity-tests) assess handling
away from the handbook setup. They cannot supply a POH distance result.

Use only in a disposable, [dedicated simulation session](../flight-test-harness/README.md#sr20-g6-field-edition). A run replaces the current flight and pauses the session again at the end. Wait for the session readiness marker before issuing a request. Use a fresh output directory for each attempt.

```powershell
python tools/sr20g6/landing.py --port 8097 --out tmp/sr20g6/landing1 --version 118 --brake .13
```

For the 1.31 through 1.33 comparisons, specify the trial's `--acf` and `--version`. Use `--maximum --flaps 50 --pilot revised` for the shorter half-flap roundout and `--maximum --flaps 100 --pilot revised` for the control. The 36 ft and 50 ft settings scale the descent-angle target during the flare. Both pilots start reducing power at 50 ft. The brake, flap and nose-lowering schedules remain the same. The original pilot is the default and uses 50 ft for both flap settings. A different `--roundout-ft` is diagnostic only.

The [POH reference](poh/README.md) for the default card is the full-flap 3,150 lb landing on a dry, level, paved runway in calm air. The simulator checks KCDW runway 22. The runway frame comes from the flight-test harness and uses the displaced threshold as zero. Simulator terrain, tire coefficients and the pilot's flare and braking technique can affect the result.

The optional `--fine-stop` (5–11 degrees) and `--rolling-co` (0.01–0.08) switches allow diagnostic trials of propeller minimum pitch and tire rolling resistance. The driver sets them once while paused, verifies them throughout the card, then restores and verifies the original settings. A diagnostic run cannot qualify an aircraft build.

## Checking brief touchdown loads

For [paired damping trials](../../docs/sr20g6/touchdown-1.37.md#checking-brief-peaks), put the same [test observer](tests/touchdown_probe.cpp) in both disposable aircraft. Keep the test pilot and aircraft plugin unchanged. Use numbered directories in flight order and retain each session's `Log.txt` beside the flight directories. Wait for the harness to close and verify restoration before scoring. Keep takeoff screens separate from the normal-speed flights.

```powershell
python -B tools/sr20g6/tests/touchdown_loads.py "$first" --continuation "$second" --pair-against 136
python -B tools/sr20g6/runway_gate.py "$matrix" --separate-screens --require-impacts --require-independent --require-holdout --require-newark
```

The first command compares adjacent landing cards in either order. It checks the two aircraft identities, reference version, pilot script and profile, brake profile, technique, flap setting, field and day. A failed flight remains in the JSON and causes exit code 2. The second command evaluates one build. A frame peak above 2.2 g fails the landing even when the external trace passed. The existing external checks still apply to the full approach and rollout. Historical sessions without an observer can still be reviewed without `--require-impacts`. If a log contains the observer, the gate checks it automatically.

The [reader](touchdown_frames.py) matches one observer record per approach and checks first contact against the external samples. Each web batch reads the clock, contact flags and forces in separate requests. A positive main-wheel reaction can arrive in the same batch as a clock value just before contact. The reader marks this as `split_batch`, requires the next clock to bound contact within the existing 180 ms cadence and preserves the signed offset in `first_sample_ms`. The recorded pressure, sink rate, brakes, wheel counters and distance checks are unchanged.

For detailed records, `impact.trace` contains elapsed seconds, normal acceleration in g, combined vertical gear force in newtons, vertical velocity in m/s and a main-wheel contact mask (left 1, right 2). The reader verifies the frame count, spacing, coverage and peaks. The first second starts on first main contact. Peak force and peak g can occur on different frames. The observer cannot see physics substeps between callbacks.

## Landing sensitivity tests

Use a disposable, instrumented Field trial and retain its complete log.
The example assumes an installed test copy with the flight-loop observer
described above. The pilot controls the aircraft through the normal axes,
throttle, flap handle and brakes. The new card accepts full flaps only.

```powershell
$acf = 'Aircraft/SR20 G6 Field Trials/q138a/SR20_G6.acf'
python tools/sr20g6/landing.py --port 8097 --acf $acf --version 138 --envelope --pilot later --maximum --brake-profile gradual --weight 3150 --cg fwd --field KCDW --crosswind-kt 8 --out "$run/0001-right"
python tools/sr20g6/landing_envelope.py $run --out review.json
```

Run the second command after the session has closed. Use numbered
approaches in flight order, with a separate session for the normal
distance review. The observer must record a full second from the first
main-wheel contact. A missing approach, duplicate impact, incomplete
trace or mismatched frame peak invalidates the review.

* **Wind.** The sign is the side the wind comes from. Positive means
  from the right. The requested direction is 90° to the true runway
  heading. Record the actual component both from the local wind vector
  and from wind speed and direction. X-Plane can reduce it near the
  ground. Report the approach and contact readings separately. A signed
  fraction outside 0.55–1.25 on final or 0.25–1.25 in the flare fails
  the wind check. [POH 4-22](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=152)
  motivates full flaps and a short slip. The crab, alignment and aileron
  gains are simulator pilot choices.
* **Loading.** Select 2,600 or 3,150 lb and `fwd`, `mid` or `aft`.
  The two sets of stations are 142.61, 144.02, 145.59 in and 146.12,
  146.87, 148.09 in, respectively. These are attainable relative
  positions, with a front occupant in every case. Use 78 KIAS as a
  common test condition. The light case has no corresponding distance
  target here.
* **Flare.** Compare the standard 50 ft cue to smaller
  `--roundout-ft` settings. Measure vertical speed at contact using the
  observer's previous-frame velocity and the local tangent correction.
  A lower cue alone does not establish a firmer arrival. Report the
  observed sink and peak g, including rejected flights.
* **Surface.** Use KCDW 22, KEWR 11 or KHPN 16. Report the average
  touchdown-to-stop slope and the elevation trend after nose lowering.
  Aircraft pitch and strut travel influence both estimates. Use the
  independent survey below for pavement grade. These are dry paved
  runways. A slope test says nothing about gravel, grass or wet braking.

Keep all the approach, attitude, speed, alignment, load, bounce and stop
criteria. The handling screen also rejects more than 4° heading error,
4 ft/s lateral drift or 8° bank on arrival, more than 300 fpm corrected
sink, a frame above 2.2 g, any complete loss of both mains, or any
main tire skid reading above 0.18 from first contact. The onboard
recorder separately checks skid under braking. A separate count
records individual wheel returns. Keep
the raw distance measurements for diagnosis. The regular 10% ground-roll,
10% total-distance and 0.2% slope tests remain exclusive to the normal
distance review.

`skid_history` in the offline [handling review](landing_envelope.py)
preserves each flagged wheel, the time from the independent first
contact, the larger toe input, ground and tire circumferential
speeds, and whether the affected wheel was loaded. A slightly
negative time is possible when a telemetry request straddles contact.
The sampled braking peak uses the onboard conditions of at least
0.25 seconds since main contact and more than 1% toe input. Compare
it with the independently accumulated onboard peak. Early spin-up
and differential pedal inputs should remain visible even if both
braking peaks are zero. No flag is waived.

With a survey, `approach_reference` also compares the initial approach
height reference to the centerline at the threshold. Verify the
requested start altitude and the two crossing heights against the trace.
The pilot flies relative to the supplied elevation until 350 ft before
the threshold, then blends in actual height above the surface. A
difference between airport elevation and runway elevation can cause a
late path correction. Use `--runway-ft` with the measured threshold
elevation to test this separately. Preserve the original approach,
the captured weather, the landing checks and both sets of results.
Use a fresh survey when the scenery changes.

### Surveying the loaded pavement

Keep the survey sensor in a separate disposable trial. It has no role
on the aircraft used to measure impacts. In a fresh scratch directory
generate `runway_points.inc` using `runway_survey.py --header` followed
by the desired path. Copy [surface_probe.cpp](tests/surface_probe.cpp)
beside it. Build an x64 C++17 XPLM plugin against the SDK headers
and XPLM_64.lib with the IBM and XPLM200 through XPLM400 defines.
Put only the resulting binary in the survey trial's
`plugins/SurfaceProbe/64/win.xpl`. Match the base aircraft,
simulator version, scenery, runway and rendering settings used in the
flight tests.

Run the first command below in a dedicated session. Use its output
with the second command after the landing session has closed.

```powershell
$sensor = 'Aircraft/SR20 G6 Field Trials/s138a/SR20_G6.acf'
python tools/sr20g6/runway_survey.py --port 8097 --version 138 --acf $sensor --out $survey
python tools/sr20g6/landing_envelope.py $run --survey "$survey/survey.json" --out review.json
```

With the aircraft cold and paused at KCDW 22, the sensor uses
[XPLMProbeTerrainXYZ](https://developer.x-plane.com/sdk/XPLMProbeTerrainXYZ/)
on the loaded mesh. It probes each point twice to refine the location
after converting the first hit to MSL. Two sweeps in opposite order
must agree to 1 cm. Missing or wet hits, implausible elevations,
mismatched grids and movement at the start or end invalidate the survey.

Each sweep samples three runways every 25 ft for the first 4,000 ft
from the landing threshold, along the centerline and 10 ft to either
side. The report fits a straight line to the centerline heights,
records the range of residuals about that line and finds the highest
and lowest 100 ft grades. It repeats the calculation over the part
between the recorded touchdown and stop. This resolution cannot
describe individual bumps shorter than the grid spacing. Measurements
describe the current simulator scenery only.

### Nose lowering after touchdown

The [stick comparison](rollout_response.py) keeps the same 22 °C,
full-flap, 3,150 lb approach. Only after a main wheel contacts the
runway does the pilot vary the minimum aft input. Each landing uses
a fresh request. The nosewheel can touch at a different time,
which can also change flap retraction and the start of braking.

Use `diagnostic_rollout(name, card, impact)` in the
[runway review](runway_gate.py) for each matching flight-loop impact.
It verifies the pilot commands, original setup, capture quality,
flight-loop load, braking and all three landing distance checks.
Keep the results separate from the normal series, including the
case that uses the original input.

## Startup and touchdown checks in 1.33

After loading, the recorder saves the initial readings under `startup` and rejects an unexpected pause. It waits for simulator time to advance before checking the new mass. A stale weight on a fresh frame fails setup. Ownership, aircraft identity, approach stability, touchdown and braking checks remain in force.

For 1.33 the offline runway report also records the pitch rate at first contact, the lowest and highest aggregate gear force in the first 0.55 s, and every sampled loss of both mains across the entire rollout. A single loss of the mains fails the run even when both distances pass. See the repository report in `docs/sr20g6/validation-1.33.md` for the matched runs.

With the 1.33 spring trial the four revised half-flap rolls at KCDW were 1.91–2.68% short. All six full-flap rolls were 0.55–3.29% long. The original half-flap rolls remained 8.38–8.80% short, with touchdown about 1.9 KIAS slower. The original full-flap rolls passed. These results use the same brake authority for all conditions.

## Brake response in 1.34

The plugin uses absolute ground speed. It blends the simulator's brake friction coefficient from 0.75 to 0.283 between 0.5 and 3 m/s, stays at 0.283 to 20 m/s and falls to 0.177 at 34 m/s. The interpolation in each interval uses 3u² − 2u³ for fractional speed u. The static and fast values hold outside those intervals. This is a fit to simulated ground rolls with a dry surface. There are no measured brake or tire curves to support extrapolation to other surfaces or braking techniques.

The flight recorder logs native brake and flap moment coefficients throughout the maneuver. The ground-roll checks compare braking against the recorded speed above 4 m/s with a 0.006 allowance for sample timing. Keep the pedal and skid traces. A skid can prompt the scripted pilot to release pressure and change the stopping distance, even with the same brake coefficient.

For 1.33 and 1.34, `runway_gate.py` splits the measured roll at the first downward crossing of 50 kt ground speed. The signed margin is the remaining distance inside the nearest roll limit, negative outside it. `spans_limit` flags cases where moving touchdown from the first loaded sample back toward the preceding airborne sample could cross a limit with the stop held fixed. The flag only describes touchdown resolution. It leaves the original score intact.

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

These maximum-braking trials used ±5% for roll and ±7% for total. Under the [current policy](../../docs/sr20g6/verification-1.38.md#runway-distance-policy), **roll and total from 50 ft each have a ±10% limit** relative to the corresponding handbook value. [The shared limits](runway_limits.py) apply to new captures and replay. All validity checks still apply.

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

### Where the 1.27 landing rolls differ

Replaying the three traces above, interpolate along-runway distance at common groundspeeds, then subtract it from the stopping position. The last two columns are distances remaining. The brake column gives distance from touchdown to 95% brake.

| Card | Touchdown KIAS | Groundspeed, m/s | Pitch | Brake, ft | At 60 kt, ft | At 50 kt, ft |
|---|---:|---:|---:|---:|---:|---:|
| FR3 full | 62.71 | 31.02 | 7.64° | 121 | 866 | 556 |
| FR3 half | 67.82 | 33.65 | 8.92° | 156 | 779 | 561 |
| FR4 half | 67.70 | 33.58 | 8.84° | 157 | 779 | 561 |

At the first sample at or below 60 kt the full-flap case had just touched down, with the nose still up and the brakes off. Both half-flap cases already had the nose down, about 20% flap travel remaining and full brake input. By 50 kt only about 6 ft separated the three stopping distances. This localizes the difference between the simulated rolls. It cannot establish the real touchdown speed or wheel loads. On the new build, record wheel loads and lift through the flare, nose lowering and initial braking before changing the common brake curve.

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

## 1.31 wheel loads and rollout

The KCDW repeat in the repository's `docs/sr20g6/validation-1.31.md` uses the existing maximum-braking pilot. The landing trace now includes `aero_y_n` and `gear_y_n` in newtons along the aircraft's upward axis and `tire_vertical` in nose, left main, right main order from the simulator's `tire_vertical_force_n_mtr` array. They are read-only diagnostics. Use the aggregate channel for total ground force. A sum of tire samples need not equal the aircraft-axis force sample. Earlier traces omit these fields.

Both full-flap controls passed. The three half-flap landing rolls were 8.97–9.08% short. In the ISA pair the half-flap rollout already had full brake input at 60 kt groundspeed while the full-flap run still had zero. From 50 kt to a stop they differed by less than 9 ft. Retain both flap settings when investigating the touchdown and braking sequence.

## Maximum-braking comparison on 1.36

Use `--pilot later --maximum --brake-profile gradual` on the landing driver to test a slower initial pedal application after a full-flap landing. The standard pilot builds pressure at 1.5 full strokes per second. The gradual pilot uses 0.8 at full flaps and 1.5 at half flaps. Both begin after all three wheels have made contact and at least 0.25 s have elapsed since main touchdown. The pilot releases pressure at 1.8 strokes per second when either main's skid signal exceeds 0.18. The pitch, flap, power and directional inputs use the same rules. These are simulated pedal inputs. They do not describe hydraulic response or real pedal forces.

For the [runway series](iteration.md#verify-at-normal-speed), include the brake profile when scheduling Caldwell. Use `runway_gate.py --compare-brakes` across both series. Each needs the full landing matrix and its own consistent landing driver. The assessments share all unchanged later-pilot takeoffs. The report keeps both sets of results. A failed control stays failed even when the new inputs pass. The gradual series additionally fails if the flight-loop recorder reports peak braking skid above 0.18.

## Brake load and recording in 1.35

The static coefficient remains 0.75. It falls to 0.269 between 0.5 and 3 m/s, then to 0.215 between 20 and 34 m/s. Both speed transitions use cubic smoothsteps. A separate factor approximates the effect of wheel load on available braking torque and makes the initial squeeze more progressive. It uses the smaller of the two brake demands p, absolute ground speed v and filtered sum N of the two main-wheel reactions. The 0.16 s filter resets on loss of load or invalid samples.

```text
u = clamp((v − 3) / 7, 0, 1)
r = clamp(2 × 1115.26 × 4.44822 / N − 1, −0.25, 0.50)
factor = 1 + p × u² × (3 − 2u) × (r − 1.25 × (1 − p))
```

The factor stays between 0.55 and 1.5. It is one at taxi speeds up to 3 m/s, with an unpressed pedal, or when the load data are unavailable. The plugin never drives the pedals or responds to a skid signal. The scripted maximum-braking pilot still releases pressure if either main skids. The 1.35 fit is empirical. Independent measurements of tire loads, brake torque and pedal response would help separate the effects.

The plugin publishes `brake_main_n`, `brake_factor`, `mains_off` and `wheels_off` under `sr20g6/field/`. The first two describe the load correction. The last two count contact transitions per flight loop. The review takes differences within each card. Both the external roll and the completed onboard roll must be within 10% of the reference. Any loss of both mains after touchdown fails the contact check. See `frame_review` in the flight JSON alongside the external status. A failed recorder review returns exit 2 even if the external score alone was inside limits. The two measurements share the same simulated aircraft and are subject to different sampling errors.

### Contact load over time

For each detailed stream, [the independent review](tests/touchdown_loads.py)
reports `response` over the first 50, 100, 250, 500 and 1,000 ms.
Start at the first frame with main-wheel contact. The arrival
speed in the impact header comes from the **previous** airborne
frame. The detail stream begins on the contact frame itself.

Integrate each pair of samples using its measured time interval.
Linearly interpolate the last interval at the exact end of each
window. Divide the integral of normal g by window duration for
time-averaged load. The integral of the simulator's normal gear
reaction is in N·s. It includes support after contact and omits
forces between the physical onset and the first observed frame.
It cannot establish strut energy or impact speed.

For sensitivity, repeat the integration holding each interval at
its earlier and then its later reading. Those estimates show how
much the sampling convention matters. They cannot bound an
unobserved peak. Missing detail gives a null response. Keep the
raw peak, 2.2 g check, first contact, wheel history and individual
run verdicts independent of these summaries.

### Frame-level pitch moments in diagnostic landings

For the four post-contact pilots and the two threshold-height
checks only, build [the moment observer](tests/moment_probe.cpp)
as a separate aircraft plugin. Install it beside the unchanged
touchdown observer in a disposable test copy. Record both binary
hashes. Do not add the plugin to a normal runway series or a
distributed aircraft.

The callback samples after each flight model frame and buffers
readings in memory. It records three seconds before the first main
wheel and 2.5 seconds after. The final write to the simulator log
waits for a pause or release of the test controls. No flight
control, force, dataref or simulator command is written.

Run `python tools/sr20g6/landing_moments.py <session-folder>`
after clean shutdown and restoration. [The reader](landing_moments.py)
requires matching startup and aircraft records. It matches the
previous vertical velocity, first contact clock, wheel mask,
vertical velocity, gear reaction and g on each overlapping frame
against the original impact stream at its printed precision.
Incomplete, duplicated and incorrectly ordered frames invalidate
the comparison. The two plugins sample the same simulator.

Use the interval ending in each sample for the primary N·m·s
sum, including the interval ending at first main contact exactly
once. Split at the last sample through 250 ms and immediately
before the first nosewheel frame. Compare trapezoidal sums using
the same intervals. Report the measured change in pitch rate,
the integral of angular acceleration and the difference between
total moment and the five logged components separately. The
integrals estimate the contribution of each reported moment
to the simulated response. They cannot reconstruct unobserved
physics substeps or establish a real airplane's gear stiffness.
Braking in this stream means measured tire brake fraction.
The onboard and pilot pedal checks remain separate.

### Wheel spin and brake demand at touchdown

Run `python tools/sr20g6/wheel_spin.py <session-folder>` on a
full-flap handling series with independent impact frames. The
[wheel review](wheel_spin.py) reruns the original approach and
contact checks and reports every sample above 0.18 from first
main contact. Exit status 2 preserves a rejected series. The
review pairs each main wheel with its own tire brake reading and
pedal. A command on the opposite side can coincide with a flag
during differential steering.

Group consecutive samples above the limit on each wheel. Compare
the magnitude of tread speed divided by groundspeed at the start
and the next clear observation. Leave the end unknown if recording
stops first. Omit ratios at or below 1 m/s. These samples can
straddle a frame. Keep the signed time from the independent
contact clock, including any slightly negative value. Neither
a quick recovery in wheel speed nor a clean onboard braking
record changes a failed all-contact check.

### Changing the roundout and aft command together

[flare_transition.py](flare_transition.py) isolates the height scale
of the full-flap roundout and the minimum aft input after the first
main contact. It uses the instrumented V trial at Caldwell with the
ordinary 3,150 lb forward load and the same approach, seven-second
power reduction from 50 ft, flap logic and gradual brake schedule.
The scale changes the pilot's flight-path cue below 50 ft. It does
not change the start of the power reduction or the approach speed.

Pair the original and full-aft rollout pilots at 35, 40, 45 and
50 ft scales at both 22 and 30 °C. Fly the initial 16 in
`schedule()` order with `fly <height> <temperature> <profile>`
and the harness parameters. Repeat in `schedule(True)` order.
Use `review <session>` after each shutdown. This replays the
control commands and distance, approach, brake and contact checks.
Keep both records for every condition. Compare peak pitch and
its timing, touchdown speed, frame peak, nosewheel timing,
one-second pitch change and stopping distances.

The controls differ from the normal pilot in some conditions.
Exclude all of these flights from the ordinary series, including
the matched 50 ft original controls.

### Using a measured threshold on handling flights

Create the calm 3,150 lb mid-CG [roundout series](surveyed_roundout.py)
with `python tools/sr20g6/surveyed_roundout.py <survey.json> --plan`.
Repeat with `--reverse` for the other order. The plan requires
both terrain sweeps and uses the centerline at station zero on
each runway. It emits ordinary `landing.py --envelope` arguments
including an explicit `--runway-ft`. Supply the standard harness
parameters for the instrumented V trial. Use the same scenery for
the survey and the landings.

On this installation the surveyed heights are 173.89 ft at
Caldwell, 6.59 ft at Newark and 419.91 ft at Westchester. The
older 437 ft Westchester airport reference placed the approach
too high. Preserve it for reproducing the original tests only.
The survey plan leaves airport data, the departure weather setup
and the original pilot intact.

Run `surveyed_roundout.py <survey.json> --session <session-folder>`
after each shutdown. Require all four roundout heights at each of
the three fields. Review every control decision and both the
descent rate and local pavement closing rate, and keep each
rejection. This comparison has no handbook distance score.
