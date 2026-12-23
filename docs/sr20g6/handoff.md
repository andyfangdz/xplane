# SR20 G6 Field Edition · handoff and open issues

Start with the [1.39 AP handoff](handoff-1.39-ap.md) for the current
aircraft, reproduction steps and next experiments. The sections below
retain the history of earlier trials, including superseded results.

The [1.38 study audit](audit-1.38.md) separates reproducible issues, simulator results and missing real aircraft data. See the [validation record](validation-1.38.md) and [independent engine comparison](recorded-1.38.md). The [1.37 investigation](touchdown-1.37.md) covers main-gear compression and rebound. The [1.36 comparison](validation-1.36.md) covers faster iteration, startup governor recovery and individual wheel loads. Version 1.35 is the [wheel contact, braking and handling trial](validation-1.35.md). Version 1.34 is the earlier [retraction and runway trial](validation-1.34.md). It uses the same aircraft file as the 1.33 [spring, damping and flap drag trial](validation-1.33.md). See the [1.32 propulsion trial](runway-1.32.md) and the [1.31 handling and runway validation](validation-1.31.md) for the previous builds. The main installation remains on 1.27. Change this file whenever an item is closed or a new one is found.

The [audit](audit-1.19.md) has the history, one addendum per version. The guides in [`tools/sr20g6`](../../tools/sr20g6/README.md) explain each model and hold the measured results.

## Current trial

The [current systems trial is 1.39 AP](verification-1.39-ap.md) in
`Aircraft/SR20 G6 Field Trials/u139p`. Start with the
[temperature traces](thermal-1.39-ap.svg) and the
[remaining ground pressure error](verification-1.39-ap.md#manifold-pressure-remains-low-at-higher-rpm).

The [Rhino pilot build](rhino-1.38v.md) is frozen on V. Search for
`RHINO138V` in Flight Configuration. Leave that folder, the original
V trial, the main installation and the existing force profile alone.
Use a separate trial for [systems work](systems-1.39.md). Physical
feedback is deferred until the pilot is ready.

Apply [±10% to each takeoff and landing distance](verification-1.38.md#runway-distance-policy). Keep all contact, speed, load and validity checks. The 170 saved G, K and Z flights met both the old and new distance criteria.

With [V and U included](verification-1.38.md#complete-runway-comparison-on-v),
286 of 286 normal flights met the distance criteria. On V, 55 of
58 passed every check. Both hot Salt Lake takeoffs returned to
the runway, and both light ones missed speed and grade. No return
occurred on the 15 cold heavy Caldwell or nine heavy ISA Newark
departures. These samples do not resolve the intermittent returns
on the earlier builds.

[U passed 55 of 58](verification-1.38.md#complete-runway-comparison-on-u). The 15 cold heavy Caldwell departures and nine heavy ISA Newark departures had one liftoff each. All ten arrivals passed with a 0.0226 g increase in mean hot full-flap peak over G. The two light speed misses and the extended heavy hot wheel return on Salt Lake 16L remain open. Read the [aircraft and pavement grades](verification-1.38.md#separating-aircraft-rise-from-pavement-grade) separately.

Both [14-flight U pilot series](verification-1.38.md#two-repeated-rotation-series-on-u) met the ±10% distance limits. Only 22/28 cleared all checks. Four flights regained every diagnostic check under the new limits. Keep the 16L grade failures and all wheel returns. The [replay with earlier strut motion](verification-1.38.md#reconstructing-the-damper-state-before-liftoff) rules out relying on an empty damper history.

Changing [rotation timing on U](verification-1.38.md#timing-the-transition-to-climb-on-u)
reduced returns from 34 to five in two reversed series of 14 pairs.
All 56 met both distance limits. Keep the brief main wheel returns,
the light grade misses and the [final release brackets](verification-1.38.md#first-and-final-release-distances)
in the record. An altered test pilot does not resolve the original
aircraft score.

Keep the [15 K handling trials](verification-1.38.md#full-flap-handling-and-approach-height-on-k) separate. They all flagged tire skid at contact. Westchester also showed a 17.09 ft approach height reference error and a 2.25 g arrival. The [surveyed-height repeats](verification-1.38.md#surveyed-threshold-at-westchester) corrected the crossing while retaining the sink failure. The [post-contact pilot comparison](verification-1.38.md#stick-release-after-main-contact) moved nose contact by 0.40 s. Peak pitch came before the inputs changed.

The extra V [full-flap trials](verification-1.38.md#full-flap-handling-and-wheel-spin-on-v)
repeated the 15/15 skid rejections. All 82 flagged network samples
on K and V occurred during wheel spin-up with less than 1% brake
on the flagged side. Both [surveyed-height V arrivals](verification-1.38.md#westchester-on-the-surveyed-reference)
fixed the crossing and load failures but exceeded the descent limit.
During the [four V rollout flights](verification-1.38.md#contact-timing-and-pitch-moments-on-v)
full aft reduced the initial nose-down aerodynamic moment, delayed
nose contact by 0.399 s and reduced the largest one-second pitch loss
from 8.43° to 6.55°. Peak pitch came before main contact.

Keep 1.37G frozen. K passed 51 of 58 [normal runway flights](verification-1.38.md#complete-runway-comparison-on-k).
The [extended return at Salt Lake City](verification-1.38.md#extended-wheel-return-at-salt-lake-city)
is distinct from the brief Newark events. Takeoffs that trigger the
landing recorder must stay in the takeoff failures. All ten
scheduled Caldwell arrivals passed.

A heavy Newark takeoff on K had a [two-frame right-main return](verification-1.38.md#right-main-return-at-newark-on-k).
Keep that failure. The separate Y trial, `r138y`, adds a
[slow extension change](../../tools/sr20g6/airframe.md#slow-extension-in-138y)
to V. K recorded three further failed takeoffs under the same
conditions. Two also failed in the Y replay. The runway series
therefore uses Z, `r138z`, with an additional [rate correction](verification-1.38.md#further-returns-and-the-z-rate-correction).
The third heavy Newark trial on Z returned three times. The
[U follow-up](verification-1.38.md#newark-return-on-z-and-recovery-time-on-u)
uses the previous damping coefficient on each main. The
fixed-motion result cannot clear that failure.
G, K and V retain the original damper. Use the
[build table](validation-1.38.md#reference-build) to separate them.
The aircraft in the main folder stays on 1.27.

The additional V trial, `r138v`, combines T with the
[flight director setting](../../tools/sr20g6/avionics.md#takeoff-and-go-around-in-138v)
and [residual installation loss](../../tools/sr20g6/airframe.md#climb-installation-loss-in-the-138v-trial).
The [compiled checks](verification-1.38.md#compiled-checks-for-v) cover
the optional director intervention and the new loss curve. Keep the
K results separate from V. The [baseline director test](verification-1.38.md#measuring-native-takeoff-and-go-around-guidance-on-k)
found the wrong pitch setting on both sides of liftoff and no altitude
capture arm at rest. A parked test with both inputs corrected the pitch
and arm. The [six V selections](verification-1.38.md#flight-director-on-v)
and [two flights](verification-1.38.md#moving-takeoff-and-go-around-on-v)
confirmed the 7° reference. Native limitations include GA on the
ground and a short-margin ALTS indication. The ground FLC and HDG
keys became active immediately in separate parked V tests.
[Parked NAV](verification-1.38.md#parked-nav-and-altitude-capture)
selected GPS with valid direct guidance and reverted to ROL without
a leg. V armed ALTS for a 423 ft climb and left it off for 323 ft.
Keep prearming and automatic mode transitions outside the supported uses.

V passed [all 82 handbook points](verification-1.38.md#complete-handbook-comparison-on-v).
Mean absolute climb error fell from 25.54 to 14.35 ft/min, with
23 improvements and eight regressions. Both hot 3,150 lb climbs
underpredicted rate by 18–21 ft/min, within tolerance but farther
from the handbook than K. Cruise RMS error was 0.768 KTAS.

Use `r138k` for the matched flight comparisons. `r138s` combines the
indicated airspeed and stopped manifold pressure changes. `r138t`
retains both and adds the [cabin controls](verification-1.38.md#cabin-controls-on-t).
The airframe, trim timing and wheel model are the same on all three.
Record the package name and [hash](validation-1.38.md#reference-build)
with each result. The [K verification record](verification-1.38.md) includes
electrical and pressure-source failures, pitch trim, metering,
cockpit checks and an [independent measurement of the W&B graph](verification-1.38.md#checking-the-graph-against-the-entered-weights).
Keep those scores with K. A separate trial, `r138l`, changes
the response of the [airspeed indicators on alternate static](../../tools/sr20g6/airspeed.md#primary-static-blockage-with-the-alternate-source-selected).
[Six flights on L](verification-1.38.md#alternate-static-calibration-on-the-separate-l-trial) verified calibration through a primary
blockage with the alternate fully selected. X-Plane still supplies the
altimeter and VSI. The pilot recorded a much smaller change in IAS
with primary selected and blocked than an ideal sealed line would
produce. Neither the primary blockage transient nor the alternate
altitude error has been calibrated to a measured G6. On R,
[six changes of pressure source](verification-1.38.md#comparing-all-three-altimeters-on-r)
moved the PFD about 51 ft while the standby scarcely changed.
On T, [six paired ventilation flights](verification-1.38.md#heat-and-alternate-static-on-t)
put the controls at ram air and at full heat with defrost and
vents on. The pilot step changed by less than 0.18 ft between
settings. A change to the standby display alone would reverse
the expected ordering on alternate. Keep the alternate altitude
and VSI response outside the calibrated scope. The [switch and
breaker checks](verification-1.38.md#what-lit-in-the-cockpit)
and [six more blockage and recovery runs](verification-1.38.md#blockage-and-restoration-on-t)
are complete on that build.

R (`r138r`) inherits L and changes the [stopped manifold
indication](verification-1.38.md#stopped-manifold-indication-on-the-separate-r-trial).
It missed two of the six stopped checks at Salt Lake. S keeps
the airspeed change, recognizes the lower stopped pressure at
elevation and requires a quarter second at rest. It passed
[eight stopped checks and the start and shutdown cycle](verification-1.38.md#simulator-results-at-two-fields).
It leaves raw MAP and running pressure alone. Ground idle still
needs a matched comparison. Neither display change affects
the contact model.

The [hot holds
and ASSIST sweep on K](verification-1.38.md#hot-engine-comparison-and-lean-assist-on-k)
reproduced H's simultaneous peaks. The [independent recorder
check](verification-1.38.md#recorder-comparison-and-simulator-scope)
found variation that the simulator lacks. A fixed adjustment for
all installations worsened part of the held-out sample. Preserve
the observed ties and keep injector-balancing practice outside
the supported uses.

Check the [1.38 trial results](results-1.38.md) alongside the [study audit](audit-1.38.md). The numeric version 138 alone does not identify the build. K’s [fuel correction](../../tools/sr20g6/airframe.md#fuel-map-limit-in-138k) addresses a [mixture reversal on J](verification-1.38.md#mixture-response-in-a-full-flap-descent-on-j). Check the [build table](validation-1.38.md#reference-build) and the recorded trial path before using a result. J retains H's aircraft file and objects. Its plugin changes [ownership at startup](results-1.38.md#governor-ownership-at-idle-on-j). H keeps the C aircraft file and plugin. Its [night lighting repeat](results-1.38.md#breakers-and-wing-lighting) verified that the illuminated pavement under the wings goes dark with the exterior strips. The earlier trial left light on the ground.

* Keep the main 1.27 installation and the ordinary 1.37G trial unchanged. Run 1.38 in a separate trial. The candidate retains the G contact model. The [eight aircraft changes](validation-1.38.md#checking-a-local-trial) in 1.38H, J, K, L, R, S, T and V cover pitch trim motor time, three exterior light loads, two idle ratios and two native governor settings.
* The 1.37G baseline found slow pitch trim, residual trim current, excess BAT 2 reserve, a brief loss of failure state at shutdown and retained audio selection after panel power loss. The [study audit](audit-1.38.md) lists the checks for each change.
* Keep the original turn misses, pilot variants and light forward elevator stops separate. At full power the [half-flap holds](validation-1.38.md#releasing-pitch-input-at-full-power) showed a strong dependence on the recovery input. The worst light, full-flap departure began before release. The powered turns are sensitive to aileron authority, rudder position and the timing of the break. The held-rudder tests do not justify changing the airframe.
* The powered plugin still requests 2,500 RPM through cruise and 2,700 RPM at full lever. In [native operation](validation-1.38.md#separating-engine-losses-and-governor-demand) demand now rises linearly between those endpoints. The lower RPM in the recorded departures warrants an independent speed reference with lever position. A [two-second lever pause](results-1.38.md#rolling-power-with-a-pause) changed the measured dip by 49–113 RPM at 1 Hz without changing the pressure rise time. Check the timing as well as the size of any dip. The stationary engine comparison is separate from the POH cruise and climb tests.
* Use the [GIFD comparison procedure](recorded-1.38.md#comparing-private-garmin-recordings) for local recorder data. Compare power changes at the original sampling rate. Check pitch against an early roll reference and an approach with similar speed, bank and vertical speed. No pilot weight, actual flap setting, gear contact or lever position is recorded by that reader.
* [ASSIST on H](results-1.38.md#why-assist-did-not-pick-a-first-cylinder) displayed all four markers after the hold. The four native EGT channels peaked simultaneously. Do not infer an injector spread or force an order label from a channel number. Check realistic cylinder variation independently of the EIS logic and preserve sensor and plug faults.

## Prior trial references

* **Use 1.37G as the runway baseline.** Select `-FieldTrial r137g` and `--acf "Aircraft/SR20 G6 Field Trials/r137g/SR20_G6.acf" --version 137`. Use `--pilot later --light-rotation whole` for takeoffs and `--pilot later --maximum --brake-profile gradual` for landings. All seven 1.37 builds have the same version and K aircraft file. Check the [G plugin hash and validation record](touchdown-1.37.md#137g-results).
* G kept E’s compression damping and changed [how the mains respond to increasing tire deflection during extension](touchdown-1.37.md#tire-deflection-and-total-extension). E had one right-main return at Caldwell in the second 40-flight series. F had two at Newark. G passed 40/40 normal matrix flights, 14/14 additional normal-speed flights and 5/5 separate screens. No wheel returned, including 15 normal cold heavy Caldwell and nine heavy Newark ISA departures. The ordinary G trial remains installed. Instrumented copies are archived.
* The [frame comparison](touchdown-1.37.md#checking-brief-peaks) resolved the apparent hot full-flap increase. Average frame peaks across three hot full-flap landings per build were 2.189 g on K, 1.686 g on E and 1.675 g on G. The external trace missed four K loads exceeding 2.2 g. For [instrumented trials](../../tools/sr20g6/landing.md#checking-brief-touchdown-loads), use `--require-impacts` in the runway review. The separate observer belongs only on disposable copies. Real strut forces, physical feel, rough surfaces and larger sink rates remain unverified.
* On E, 259 Rust tests, 261 tool tests, 10 response tests, 114 headless scenarios and the compiled plugin contract passed. The separate long electrical sweep passed on the unchanged core during A.
* **1.36K is the earlier landing-load reference.** The [Caldwell investigation](caldwell-1.36.md) passed 40/40 normal runway flights and 5/5 separate screens. Use `-FieldTrial r136k` and `--acf "Aircraft/SR20 G6 Field Trials/r136k/SR20_G6.acf" --version 136`. Nine cold heavy Caldwell takeoffs and three heavy Newark ISA repeats passed. The cold full-flap landing reached 2.085 g. Retain the [35/36 comparison](validation-1.36.md#whole-knot-comparison) and the failed H, I, J, L and M trials. Both L and M reloaded the left main at 2,600 lb and 30 °C at Caldwell. The earlier powered stalls were flown on A.

* Use `--acf "Aircraft/SR20 G6 Field Trials/r136a/SR20_G6.acf" --version 136` for the 1.36 reference. Its ACF matches 1.35. Use `-FieldTrial r136a` with the Field harness to exercise direct startup. The governor recovered immediately after the simultaneous flag reset. Occupied or partially cleared overrides still require a quiet period.
* The [iteration guide](../../tools/sr20g6/iteration.md) covers preinstalled build switches, the screen queue, rejection report and fixed-motion replay. Warm switches were 5.8× faster than starting a fresh session for each Newark result. Repeat without acceleration for release scoring.

* Use `--acf "Aircraft/SR20 G6 Field Trials/r135a/SR20_G6.acf" --version 135` for 1.35. The final comparison used the same aircraft and plugin under the development name `v135j`.
* Use `--acf "Aircraft/SR20 G6 Field Trials/r134a/SR20_G6.acf" --version 134` for 1.34. Use `--acf "Aircraft/SR20 G6 Field Trials/r133a/SR20_G6.acf" --version 133` for 1.33. Use `--acf "Aircraft/SR20 G6 Field Trials/r132a/SR20_G6.acf" --version 132` for 1.32. Trial F is in `s131f` and requires `--version 131`. The 1.30 trial in `t130c` requires `--version 130`. The 1.29 trial in `w129d` requires `--version 129`. The 1.28 trial is in `r128f` beside it and requires `--version 128`. For the main installation use `--version 127`.
* Offline on 1.35, 252 Rust tests, 228 tool tests including the follow-up, ten response tests, 114 host scenarios and the compiled contract passed. The separate long electrical sweep also passed.
* Offline on 1.34, 122 model tests, 120 plugin tests, 6 window tests, 210 tool tests, 10 response tests, 113 scripted scenarios and the compiled contract passed. One model test is ignored.
* Before 1.28, cruise, climb, full-weight takeoff, full-flap landing and wings-level stalls were inside their limits. See the [audit](audit-1.19.md) for the subset repeated on this build.
* Every handling result comes from scripted cards. No pilot or physical control-force validation has been done.

## Open issues

The [current audit](audit-1.38.md) takes precedence over earlier
trial-specific recommendations below. Historical test names and
failures are retained to make the comparisons repeatable.

**Keep 1.36 separate.** The [normal-speed comparison](validation-1.36.md#normal-speed-runway-comparison) used A. B, C and D bounced on the full-flap landing. E, F and G returned to the runway during Newark screens. Six flight-model iterations per frame did not eliminate the return on A. Build with `--gear-trial A` to reproduce the reference. Keep the first-liftoff rule. K remains a simulator fit. The reference points for strut travel and rate, real G6 wheel-load curves and independent pilot evaluation remain open.

**Braking and departure technique.** With the [gradual test pilot](../../tools/sr20g6/landing.md#maximum-braking-comparison-on-136), ten normal-speed landings passed without skid, including the 30 °C full-flap repeat. The standard hot control failed on recorder distance (+5.22%). The later pilot at 63.25 KIAS had two right-main returns on [Newark 11 at 30 °C](validation-1.36.md#newark-11-at-30-c). Keep both failures. The [whole-knot comparison](../../tools/sr20g6/takeoff.md#later-rotation-at-2600-lb) uses fixed pilot inputs at every field. These are simulator tests. None changes the aircraft's physical controls or forces.

**1.35 follow-up.** [All five early-pitch trials](validation-1.35.md#initial-height-loss) met the simulator targets. At heavy aft loading the two runs lost 12.9 ft initially, down from 29.9 ft with the original test pilot. Both maintained positive climb after the clean command. Use `--staged --smooth-climb --arrest-sink` for the comparison. Keep the original and smooth controls. This is a pilot input change and needs a real G6 reference for validation.

The [four targeted departure repeats](validation-1.35.md#departure-repeats) produced three passes and a 27.34 ms return at Newark. The 1.35 installation remains on trial. The [corrected review](validation-1.35.md#timing-correction-after-the-initial-review) now uses the earliest liftoff evidence. Record per-wheel force and extension rates on the same flight loop as the next observed return. Keep the existing limits.

**Keep 1.35 separate.** The [runway results](validation-1.35.md#results) improved from 31/38 to 36/38 on matched cases. All 54 flights met speed and distance tolerances and all 15 landings passed the onboard and external checks. Four of 39 takeoffs still registered [wheel returns](validation-1.35.md#brief-returns-during-rotation), including one extra Caldwell repeat and one at Newark. Use the [combined review](validation-1.35.md#reproducing-the-comparison) so extra flights remain in the result. Keep the first departure rule. The remaining events last 5.7–13.3 ms. Obtain independent tire and strut load data before changing damping again.

**Handling on 1.35.** The [original go-around pilot](validation-1.35.md#staged-go-around) still lost 20.1 ft during acceleration. The higher damping pilot and all three smooth profiles avoided a second descent. All five initially lost height. The [clean powered stall triplet](validation-1.35.md#power-on-stalls-and-control-response) confirmed recovery, with a maximum 2.66° roll change. These are scripted tests. Keep the original comparisons and seek G6 recordings of pitch, trim, airspeed, flap timing and control forces.

**Previous comparison on 1.34.** The [runway comparison](validation-1.34.md#runway-review) used the same pilots, references and thresholds as 1.33. KMMU improved to 6/6, while KCDW fell from 24/24 to 20/24 on the revised pilot. Two of three targeted repeats also failed. The original pilot improved to 5/8. Keep both profiles. Reserve an additional independent field, record the first and final liftoff brackets and compare wheel histories with the same rotation input. The [longer struts](validation-1.34.md#diagnostic-comparisons) did not remove the hot heavy contact.

**Handling on 1.34.** The [85 KIAS fixed-input test](validation-1.34.md#last-notch-retraction) ended at +102 fpm at 3,150 lb mid CG, up from −492 on 1.33. With speed held, the maximum input correction fell from 6.71 to 4.23 percentage points. On the [staged go-around](validation-1.34.md#staged-go-around) the original pilot lost 19.6 ft after the clean command compared with 17.2 ft on 1.33. At gain 0.12 the later dip was zero. At the original gain with the slower 0.6 kt/s ramp it was 2.3 ft. All twelve [stall checks](validation-1.34.md#stall-checks) on the two compiled 1.34 builds confirmed recovery. Keep both pilots and compare against measured pitch and stick histories.

### 1. Clean power response and the last notch of flaps

The [1.30 trial](../../tools/sr20g6/airframe.md#power-and-trim-in-130) retains the 1.28 governor and revises the pressure taper and [half-flap pitching moment](../../tools/sr20g6/airframe.md#half-flap-moment-and-retraction-in-130). Both sweep orders at 3,150 lb mid passed, as did the ascending sweeps at the forward and aft limits. At 2,600 lb the three steps gave 7.12–7.30° and 1.187–1.188 g, within the test limits with little margin. [Both pulse pairs](../../tools/sr20g6/controls.md#130-trial-c-handling) stayed in band. The light forward pulse was still gaining speed at 18 seconds. The slow end of the reverse sweep remains the weakest interval.

1. Compare the [measured trim curves](../../tools/sr20g6/controls.md#130-trial-c-trim) to G6 records. At half flaps near 95 KIAS the simulated pitch input at +0.16 trim fell from 40.2% to 27.6% forward. Centered trim moved from −0.485 to −0.268. These changes require independent calibration. Compare with normal circuit records that include flap times, load and trim where available.
2. Retain both pilots in the go-around regression. On the standard 0.8 kt/s target, the original pilot lost 11.2 ft during acceleration, starting 6.7 s after retraction ended. With `--damping .12` at the same target, two runs maintained at least +92 fpm after the clean command and reached 96.3 KIAS. Both pilots lost 29 ft initially. Keep the 0.04 default for comparison. With the pitch input fixed through the last notch, the 81 KIAS card ended climbing at 95 fpm while the 85 KIAS card ended descending at 528 fpm. [On 1.31](validation-1.31.md#flap-changes), all five nominal 85 KIAS fixed-input cases ended descending, from −29 to −616 fpm. The mid-load 81 KIAS run ended at +74 fpm. The [two pilots](validation-1.31.md#go-around) reproduced the later dip of about 11 ft with default damping and no later dip at 0.12. Both lost 29 ft initially. The [follow-up](runway-1.32.md#retraction-and-go-around) adds two aft loadings. With speed feedback, all five 85 KIAS retractions on 1.31 and the mid-load repeat on 1.32 stayed in a climb. The pitch input required to do this still needs a measured reference.
3. Both loads passed the [1.31 pitch checks](validation-1.31.md#clean-pitch-and-roll) including reverse sweeps and pulse pairs. Light rear peak load was 1.194 g against 1.20 g. The slowest full-flap roll reversal took 3.956 s against 4 s with roughly 0.10 s sample spacing. Extend the pulse releases to check damping over a full oscillation. The [governor](../../tools/sr20g6/airframe.md#governor-response-in-128) still needs a measured RPM trace.

### 2. Full flaps, hands off: what happens after six seconds

In the real flight test the pilot took over at 25° nose up to prevent a stall. The 1.28 trial peaked at +22.7° by itself. On 1.29 the rise at six seconds fell from +21.0° to +18.2° and +19.0° on two runs, and pitch was falling by seven seconds. On 1.30 trial C the rise at 6 s was +17.10°, with peak 1.54 g. The older test aircraft had a different wing. No data was found for what the real aircraft does from there. Do not present the model's recovery as real behaviour. Closing this needs new data, see [below](#data-that-would-settle-the-most).

### 3. The first notch by itself

The trim card at 95 KIAS gave 1.45 g and 4.8° up in two seconds on 1.27, then 1.50 g and 6.4° on the 1.28 trial. The latter started with the nose already rising at 1.85°/s. Repeating both with `free --cg aft --flaps 50 --kias 95` gave 5.97° and 6.06° respectively. With the stick still, both rose about 23.6° in seven seconds. On 1.29 at 95.02 KIAS, peak load was 1.48 g, pitch rose 5.19° in two seconds and 14.20° in seven. At 95.76 KIAS on 1.30 trial C the corresponding figures were 1.39 g, 3.97° and 13.74°. The change later in the response is substantial. There is no matched G6 reference for the first notch alone.

### 4. Half-flap roll depends on flare technique

The roll limit was 5% for this trial. The [1.27 traces](../../tools/sr20g6/landing.md#where-the-127-landing-rolls-differ) show both half-flap runs already at full braking at 60 kt groundspeed, while the full-flap run was still lowering the nose. From 50 kt to a stop the distances differed by about 6 ft. The [1.31 measurements](validation-1.31.md#landing-at-3150-lb-with-maximum-braking) include tire and aerodynamic forces. All three half-flap rolls were 8.97–9.08% short. Both full-flap controls passed. On 1.32 the [revised half-flap pitch profile](runway-1.32.md#maximum-braking-landing) shortened the flare. The four half-flap rolls were 2.09–2.89% short and the four full-flap rolls 2.46–3.59% long. The original pilot still landed short. Keep both pilots and compare the approach, touchdown attitude and brake onset against independent traces before tuning the brakes.

On [1.35](validation-1.35.md#results), the maximum absolute roll error was 4.45% externally and 4.61% onboard. No touchdown interval spanned the acceptance limit. Verify the empirical brake load correction with independent pedal and load measurements.

On [1.34](validation-1.34.md#landing-distances-and-sampling) the original ISA half-flap repeats straddled the cutoff. The entire 2.35 ft difference is smaller than either touchdown interval. The hot full-flap miss followed skid and delayed brake input. Use the 50 kt ground-speed split and improve first-contact resolution before fitting another friction curve.

### 5. Light takeoff speed and wheel returns

At 2,600 lb on 1.27 both distances passed, but the speed at 50 ft was 71.1 KIAS against 75. The limit is 3 kt. On both [1.27 traces](../../tools/sr20g6/takeoff.md#light-takeoff-speed-in-the-127-traces), it took 1,156 ft to reach 69 KIAS versus a 1,038 ft reference roll. The aircraft was 3 ft up by then. [On 1.31](validation-1.31.md#takeoff-with-50-flaps), the two ISA runs both reached 69 KIAS at 1,154 ft. All three crossings were 71.15–71.19 KIAS. The hot light takeoff roll was 5.07% short. With the revised pilot, 1.32 crossed at [72.39–72.60 KIAS](runway-1.32.md#takeoff), within the existing tolerance. It still reached 69 KIAS only after liftoff. The original pilot missed the 50 ft speed on both light takeoffs. Retain both tests.

Both 1.34 pilots now cross within tolerance. Revised light runs reached 73.01–73.48 KIAS. The three cold totals were 6.90–6.91% long against the original 7% limit. Both light ISA pilots briefly returned to the left main. Review [wheel contact](validation-1.34.md#wheel-contact) before calling the speed improvement a solution.

### 6. Performance checks to repeat

* All four departure conditions were repeated on 1.35. The remaining misses were at ISA. Include light and heavy ISA repeats at multiple fields in any follow-up. On 1.34 R19 became airborne briefly at 1,668 ft, then returned to both mains. Final liftoff was within 4 ft of the two clean runs. D05 and S01 both recontacted. Keep first liftoff for scoring. On [1.33](validation-1.33.md) one KMMU and one original KCDW departure recontacted.
* The [1.35 spot checks](validation-1.35.md#performance-spot-checks) passed at +22.1 fpm in climb and −0.47 kt in cruise. The [fixed-input retractions](validation-1.35.md#final-flap-retraction-at-85-kias) ended at +101 and +610 fpm.
* The [full 31-point matrix](validation-1.38.md#climb-cruise-and-engine) passed on 1.37G. The [1.34 subset](validation-1.34.md#performance-and-controls) passed the clean climb and cruise twice and the 2,600 lb flapped climb points once. All nine 1.33 climb checks were high by 7–43 fpm. The light 6,000 ft half and full errors fell from −41 and +60 fpm on 1.32 to +14 and +41 fpm. The single cruise result was 0.47 KTAS low. Keep the light-climb points out of a future independent set since these two points informed this fit.

### 7. Stalls vary from run to run

The [1.31 F wing](../../tools/sr20g6/stalls.md#powered-repeats-on-trial-f) passed the fixed-input roll and heading checks in nine clean 0.75-lever runs across two simulator starts. Peak roll was 3.36°, down from a reproduced 29.29° on 1.30. The change corrects a tendency for groups of wing sections to separate together. The first 1.30 diagnostic divided element telemetry incorrectly between sides. Use the current paired-panel mapping for any new analysis.

One of three original pullouts still showed renewed separation. The [revised scripted recovery](../../tools/sr20g6/stalls.md#pullout-and-renewed-separation) passed all six runs including altered pilot update rates. Keep the original pilot as a separate stress test. Use `stall --confirm-recovery --onset-recovery` for the revised pilot and [stall_gate.py](../../tools/sr20g6/stall_gate.py) for the nominal 3,150 lb rear, clean 0.75-lever check. Keep the hold fixed at 1.5 s. The plugin does not assist the pilot in recovery. The [expanded series](validation-1.31.md#coordinated-stalls) passed at four station loads, idle through full lever, with a maximum 4.64° roll excursion. Six [1.32 powered repeats](runway-1.32.md#stall-climb-and-cruise-checks-on-132) passed with up to 6.48° change in roll. See the [1.37G results](validation-1.38.md#stalls) for the extended 92-case series, forward loading, held and prompt recoveries, turning stalls and roll control at the elevator stop. The first pilot missed the bank tolerance in all 16 turns. Keep the improved pilot's results separate.

One clean stall in 1.24 dropped a wing 22° and its repeat 3°. The banked full-flap stall passes but reaches 68° of bank and loses 307 ft. Fly each stall at least three times before judging a wing change ([stalls](../../tools/sr20g6/stalls.md)).

The [1.37G fixed-rudder simulator trials](validation-1.38.md#fixed-rudder-in-the-turn) include centered pedals and deflections of 15% and 50% in both directions. All 72 recoveries completed, but bank tracking failed in 22. Pedal input, sideslip and coordination are different measures. These trials do not reproduce a specific certification test. The FAA report has results to compare with: its aircraft C passed all 20 coordinated stalls but only 7 of 32 entries with rudder held against the turn or too much into it. The pilots broke some of those off early for safety, so read that score as a trend and not as a limit.

### 8. Values still inherited from the SR22

Flap travel time (4 s, inside the 3 to 5 s seen on video) and roll and yaw trim times still lack measured SR20 figures. The [1.33 suspension](validation-1.33.md) changed the main spring loads and damping empirically. Its geometry and the 1.35 tire friction curve still need independent measurements.

### 9. Additional flight conditions

* The two 1.37G [in-flight handovers](validation-1.38.md#climb-cruise-and-engine) confirmed control and coefficient restoration with the model switched off. Performance and handling with it disabled remain uncalibrated.
* Takeoff at altitude. The simulator ignored the pressure setting, so only temperature was varied.
* Icing, crosswind, unpaved runways and turbulence.

## Systems and cockpit

* **Throttle override at startup.** Direct startup on 1.37G can clear both flags. The log confirms paired reacquisition. The source of the reset remains unidentified. The [host tests](validation-1.38.md#compiled-plugin-comparison) cover individual flags, movement and airborne ownership.
* **Standby altimeter knob.** The [cockpit geometry](../../tools/sr20g6/geometry.md) now separates the push and rotation targets. Check actual reach and wheel direction at the installed seat. The Systems window remains an alternative.
* **Estimates.** See the [electrical model](../../tools/sr20g6/electrics.md#estimates-and-known-differences) for measured, published and estimated loads. In the host, 1.37G supplied the PFD for 78 min 3 s. The [1.38 calibration](../../tools/sr20g6/electrics.md#bat-2-calibration-in-138) uses the approximate 30-minute POH figure as its reference. Installed capacity under load and [engine wear rates](../../tools/sr20g6/condition.md) still need independent data.
* **Electrical interruptions.** Cross-check timed discharge, display state, fuse failures and airborne faults against the [current audit](audit-1.38.md).
* **Frame cost.** In the [paired parked measurements on K](verification-1.38.md#display-cost-checklist-and-intake-on-k), enabling the whole plugin added a median 1.283 ms on ENGINE and 0.969 ms on the compact strip. The result depends on view, scenery and hardware.

## Needs a person

The chime, mouse reach of the 3-D controls, VR, stick forces, and how the flaps, trim and flare feel by hand. The test sessions run hidden, without sound or joystick.

## Active systems work

The owner resumed avionics work with the installed Cirrus Perspective+
trainer. Keep the [1.38V pilot copy](rhino-1.38v.md) frozen. Use a separate
aircraft for the [1.39 systems work](systems-1.39.md). Keep existing X1000
styling and verify navigation, fuel indications, annunciations and failure
dependencies in the simulator. The underlying X1000 still provides navigation
and the native page tree. The tested subset of the GFC 700 is listed
below. Keep the trainer's optional equipment and the simulated SR20's
non-ice configuration separate.

Start with the [systems results](systems-1.39.md#systems-trials). The
separate trial supports the Engine and System strips on both backup
displays, local message windows with shared acknowledgement, independent
ADC and AHRS selection, and [receiver interruptions](../../tools/sr20g6/eis.md#gps-failures).
The [GPS loss exercise](../../tools/sr20g6/avionics.md#gps-and-roll-hold-in-the-139-trial)
confirmed Roll Hold in two en route turns. A practice receiver failure
and a native X-Plane GPS failure have different effects on navigation.

The [systems results from 1.39K onward](systems-1.39.md#standby-airspeed-and-disconnects-on-139k)
cover standby airspeed, power and trim interruptions, annunciations,
ground self-test, airspeed limits and the option for a coupled go-around.
See the [AFCS guide](../../tools/sr20g6/avionics.md#afcs-power-up-in-the-139-trial)
for the controls and datarefs. The systems trial uses the two aircraft
settings for stall-warning-based ESP and retaining coupling during GA.
Neither change belongs in the frozen V aircraft.

The [blue button](../../tools/sr20g6/avionics.md#blue-lvl-button-in-139t)
uses the host AP and monitors both LVL references. Keep the [full command
and sensor tests](../../tools/sr20g6/avionics.md#attitude-and-altitude-checks-in-139u)
separate from the airborne response. A requested release, the actual
servo indication, the director selector and the surface displacement
are four different observations. A clean controller trace cannot confirm
physical forces or audio playback. The owner has deferred the hands-on
Rhino pass.

The [indicated-power model](systems-1.39.md#engine-power-indication-on-139-ab)
uses logged indications and the POH chart. Keep indicated and shaft
percentages separate. [Six cruises and two climbs](systems-1.39.md#simulator-power-readouts-on-139-ab)
matched across four display captures at each point. The worst cruise
speed error was 0.93% and the largest climb rate error was 2.33%.
The same source recordings support a separate [post-start current
check](systems-1.39.md#bat-1-current-after-starting).

The [LOC and GS interruption tests](systems-1.39.md#ils-signal-loss-on-139-ac)
check both the selected radio and guidance. [One LVL axis can end
first](systems-1.39.md#separate-lvl-axes-on-139-aa). Test a VS press
during pitch LVL with particular care. The native VS channel is
already on at zero so passing the key through can select PIT.
[Departure arming](systems-1.39.md#takeoff-selections-and-the-400-ft-transition)
models the later software option. Keep the 400 ft altitude difference
for ALTS at selection separate from the 400 ft height above terrain
for HDG, NAV and FLC after liftoff. The [AG selection
tests](systems-1.39.md#replacing-a-departure-selection-on-139-ag)
cover changing lateral mode and later cancelling it. The second
selection replaces the first. [AH](systems-1.39.md#full-departure-repeat-on-139-ah)
repeated all 12 departures and kept each requested transition
within half a foot of 400 ft in the scripted positive climb.
Keep the light-entry margin and the stopped earlier flights in
the record. [NAV without a course](systems-1.39.md#empty-gps-course-on-139-ah)
keeps a valid HDG selection. Losing guidance on an active route
has different consequences. Use a fresh runway session for CDI
checks after moving the aircraft from a distant Direct-To exercise.
[The desktop trainer](systems-1.39.md#controller-comparison-in-the-desktop-trainer)
cannot establish a physical lamp or control force.

[1.39 AI](systems-1.39.md#cruise-egt-and-lean-assist-on-139-ai)
uses the same aircraft file as AH. The [cruise comparison](egt-1.39.md)
covers six pairs of mixture changes plus a four-mark and a
three-mark Lean Assist check on AI. Keep detector confirmation
separate from the [recorded cylinder order](egt-1.39.md#peak-timing).

[1.39 AL](ground-1.39.md) introduced the ground EGT model. Cold
EGT error at 1,200 RPM fell from 281 to 8 °F over seconds
0–15 and from 144 to 4 °F over seconds 61–120. All five
cutoffs retained heat across shaft reversal. The 1,207 RPM
hold averaged 12.92 inHg and 3.20 US gal/h. The second
ground run corrected the single-magneto fuel discrepancy.
All six cruise mixture tests and both Assist checks ran again.

[1.39 AO](ground-1.39.md#cold-egt-and-heated-restarts-on-139-ao)
preceded AP. At 1,600 RPM last-minute cylinder
EGT error against eight starts fell from 23.5 to 13.4 °F with
the standard pilot and from 25.1 to 17.2 °F with direct
acquisition. The two-file standard comparison with tighter RPM,
flow and MAP matching got worse. Keep both results visible.

The 135-second heated restart improved against three recordings
from one group. The 10-second test has only five seconds of
support. The immediate restart still lacks a match. See the
[ground verification](ground-1.39.md#verification-on-ao) for the
fuel trim release when deposits exceed 0.40 and the separate
lower-fouling repeat. Keep Rhino 1.38V frozen.

[1.39 AP](verification-1.39-ap.md) removed the fuel step across 0.40,
verified rich fouling, clearing, single-magneto response and four
failed-start recoveries, then completed 15 heated restarts and
three cold-to-restart circuits. All five saved fields survived
both cold loads and full reloads. At 135 seconds the standard
EGT error fell from 45.94 to 24.66 °F on the same three starts.
The extremes of the restart range have little recorded support.
At 1,600 RPM keep both throttle sequences and the original pairs.

Prioritize [oil heating and cooling](verification-1.39-ap.md#why-oil-heating-comes-next)
and the stationary manifold pressure shortfall near 2,100 RPM.
Retain the [pilot and probe comparisons](engine-1.39-ap.md),
including the earlier failed attempts. The five runway checks
on AP leave the handling concerns on V open.

## Data that would settle the most

The reader now covers a large set of recordings from three systems.
The [low power changes](verification-1.38.md#recorded-power-changes-compared-with-the-twelve-flights)
matched seven distinct events on a single recorder. In each of four
overlapping groups, later RPM read about 29–32 higher in the simulator.
When comparing an approach, retain the timing of the 2,600 RPM crossing
and both the original and extended windows. The results leave control
inputs, flap selection, weight, balance and gear contact unknown.

The most useful additional evidence would be existing synchronized
control positions, flap indications and loading records from ordinary
circuits. Assess short RPM excursions with a faster shaft-speed signal.
A 1 Hz recorder misses some simulator peaks. The scripted limit tests
are for the simulator only.

## How to work on it

**Where things are**

| Part | Place |
| --- | --- |
| Models, no simulator needed | [`crates/sr20g6-core`](../../crates/sr20g6-core) |
| X-Plane plugin | [`plugins/sr20g6-field`](../../plugins/sr20g6-field) |
| Plugin windows | [`crates/sr20g6-ui`](../../crates/sr20g6-ui) |
| Aircraft file conversion | [`airframe.py`](../../tools/sr20g6/airframe.py), [`package.py`](../../tools/sr20g6/package.py) |
| Flight cards | `tools/sr20g6/*.py`, described in [trial](../../tools/sr20g6/trial.md), [controls](../../tools/sr20g6/controls.md), [takeoff](../../tools/sr20g6/takeoff.md), [landing](../../tools/sr20g6/landing.md), [stalls](../../tools/sr20g6/stalls.md) |
| Flap model | `crates/sr20g6-core/src/flaps.rs`, plugin module `airframe` |

**A change, start to finish**

1. Edit the model and its tests. Run the offline checks in the [README](../../tools/sr20g6/README.md#reproduce-the-checks).
2. For a new numbered release, update the version in `plugins/sr20g6-field/src/flight.rs`, `tools/sr20g6/release.py` and the plugin test expectations together. Lettered trials within 1.39 share version 139. Record the folder and hashes for each build.
3. Package a trial copy beside the installed aircraft, under a new folder name for each build. A loaded plugin file is locked.
4. Start [`session.ps1`](../../tools/sr20g6/session.ps1) with `-FieldTrial` set to the trial identifier. Match the client's `--acf` and version to that aircraft. Omitting `-FieldTrial` starts the main installation before the first client request and can advance its engine. Save the condition file or record its absence before the session, then check it after restoration. [`standby.py`](../../tools/sr20g6/standby.py) runs queued cards during the hidden session.
5. Record the results in the guide for that card, including misses, and add an addendum to the audit.
6. Installing, committing and pushing each need the owner's go-ahead. Keep the engine condition file and `TDSGTN.ini` from the old folder when installing.

**Tuning without a rebuild.** The flap numbers are writable while the simulator runs, as `sr20g6/field/tune/flap_lift_half`, `flap_lift_full`, `flap_moment_half` and `flap_moment_full`. Change those, not X-Plane's own flap values, or the plugin sees a conflict and stands down.

## Lessons that cost time

* **Let the flight settle first.** Early flap tests started before speed and throttle were steady, and gave the wrong verdict on 1.26. `maneuvers.py free` and `go` now wait.
* **Compare at equal speed.** Differences in angle of attack change with speed.
* **Suspect the scripted pilot before the aircraft.** It is tuned to the wing. After a wing change, look at its stick and attitude before calling a card a miss.
* **Offline tests prove what the plugin writes.** Verify flight dynamics separately in X-Plane.
* **X-Plane's flap lift** rises in proportion to 20° of flap and then at about a quarter of that rate. One number in the aircraft file scales the whole curve, which is why the plugin now sets it by position.
* **A session ends at 40 minutes** whatever the job file says. A card takes about two.
* **A large result with no reference is a finding.** The 1.74 g on the first notch was first recorded as normal behaviour. It was a fault.
