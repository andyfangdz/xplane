# Idle-power stall measurements

This diagnostic uses an isolated [Field Edition test session](../flight-test-harness/README.md#sr20-g6-field-edition). It replaces the test flight on every run. The [reference](poh/README.md) is the SR20 G6 POH, P/N 11934-005 Reissue A, page 5-17. All cards are wings level at 3,150 lb. The handbook cautions about indicated airspeed at the stall.

```powershell
python tools/sr20g6/stalls.py --port 8097 --version 118 --out tmp/sr20g6/first --cg aft --flaps 0
python tools/sr20g6/stalls.py --port 8097 --version 118 --out tmp/sr20g6/matrix --cg aft --flaps all --repeat 3
python tools/sr20g6/stalls.py --port 8097 --version 118 --out tmp/sr20g6/loaded --cg loaded --flaps 0 --full-throw --repeat 3
```

Specify a new output directory. The options are `aft` (default), `loaded`, `fwd` and `both` (forward and aft limits) for CG, and `0`, `50`, `100` and `all` for flap percentage. Match `--version` to the installed plugin. Run one card first to inspect the measured wing areas, frame timing, loading and control response. The single-card result alone cannot establish repeatability.

| CG station | Clean KIAS / KCAS | Half KIAS / KCAS | Full KIAS / KCAS |
| --- | ---: | ---: | ---: |
| FS 141.1 | 71 / 69 | 67 / 64 | 62 / 60 |
| FS 148.1 | 71 / 69 | 64 / 61 | 60 / 57 |

## 1.24 stall cards and acceptance

`maneuvers.py stall` extends this card to power-on, turning and accelerated stalls and to the recovery. It flies only the pilot axes (yoke, pedals, throttle, flap handle) through the Web API:

```powershell
python tools/sr20g6/maneuvers.py stall --port 8097 --out NEW_DIR --flaps 0 [--power 0.75] [--bank 30] [--pull 0.15] [--aileron 0.5] [--weight 2600] [--cg fwd]
```

It stabilises level at the entry speed (flaps 0/50/100: 90/84/78 KIAS, +8 in a 30° bank, +10 for an accelerated entry) with throttle and coordinated rudder, then sets the stall power (idle, or 75% lever for the power-on case) and slows at 1 kt/s by pitch while holding the bank (accelerated: a steady pull of the stated stick travel per second). The break is 12% of the main-wing area separated plus a symptom: pitch rate below −4°/s, load 0.15 g under the turn's 1/cos(bank), a 12° bank departure or a roll rate over 20°/s; or full aft stick with 12% separated and more than 800 fpm sink. Controls are then held as at the break for 1.5 s (ailerons neutral, or `--aileron` held to measure roll authority through the stall), and the handbook recovery follows (POH 4-23: reduce back pressure, full power, level the wings with coordinated controls, pull out at up to 2 g until the descent stops). `maneuver.json` keeps the trace and a summary.

Rules used (14 CFR part 23 before amendment 23-64, the SR20's basis): **23.201(d)** wings-level stall: no more than 15° of roll or yaw, preventable with normal use of controls, power off and at 75% maximum continuous power (23.201(e)); **23.203(c)** turning and accelerated turning stalls: roll after the stall no more than 60° in the direction of the turn or 30° opposite, and 90° / 60° for the accelerated case; **23.207(c)** warning at least 5 kt before the stall. The cards measure with controls fixed during the hold, stricter than the rules' "normal use of the controls".

Acceptance (numeric, per card):

| Item | Limit |
| --- | --- |
| Wings-level, power-off break vs POH 5-17 KCAS (3,150 lb, by flap and CG) | within ±3 kt |
| Turning (30°) break vs POH bank column | within ±3 KIAS |
| Warning lead, power off | 5 to 10 KIAS (POH 4-23); never under 5 (23.207) |
| Roll or heading excursion in the 1.5 s hold, wings level | ≤ 15° |
| Roll after a turning / accelerated break | ≤ 60° / 90° into the turn, ≤ 30° / 60° away |
| Recovery | wings level and climbing within 15 s; no secondary stall |

Altitude lost in the recovery and the aileron roll rate through the stall are recorded as characterisation; the handbook gives no figure.

### 1.24 results (merged build r124b, sessions SR20FE_SQ2 and SQ3)

3,150 lb aft CG unless stated, 1 kt/s entry, controls fixed for 1.5 s at the break. POH references are the stall-speed table (power off, by flap and bank); the power-on, 2,600 lb and accelerated cards have no handbook figure.

| Card | Break KIAS / KCAS (POH) | Warning margin, kt | Roll / heading in hold, ° | Height lost, ft | Recovery, s | Verdict |
|---|---|---|---|---|---|---|
| air-s-st-f0 | 71.0 / 69.1 (71 / 69) | 7.4 | 21.7 / 1.8 | 131 | 7.6 | speed and warning pass; **roll 21.7° fails** the 15° (controls fixed); pull-out reached the stall angle again |
| air-s-st-f0-r (repeat) | 70.0 / 68.0 (71 / 69) | 8.3 | 3.1 / 0.3 | 133 | 7.3 | pass |
| air-s-st-f0-fwd | 70.2 / 68.3 (71 / 69) | 8.5 | 1.9 / 0.4 | 156 | 7.8 | pass |
| air-s-st-f50 | 63.9 / 60.3 (64 / 61) | 6.6 | 0.7 / 1.2 | 96 | 7.0 | pass |
| air-s-st-f100 | 62.1 / 59.4 (60 / 57) | 5.5 | 0.2 / 1.2 | 101 | 7.2 | pass (+2.4 KCAS) |
| air-s-st-f0-b30 | 75.8 / 74.6 (76 / 74) | 8.7 | 27.9 / 19.5; largest bank 73°, 43° beyond the turn | 384 | 8.5 | pass (≤ 60° into the turn) |
| air-s-st-f100-b30 | 65.8 / 64.7 (63 / 61) | 6.1 | 13.1 / 15.3 | 166 | 6.8 | pass (+2.8 KIAS, at the edge) |
| air-s-st-f0-acc (0.15 stick/s, 30°) | 73.9 / 72.6 at 0.96 g | warning from entry, 3.9 s lead | 16.9 / 9.3 | 184 | 9.9 | pass (≤ 90°) |
| air-u-st-f0-pwr (75%) | 66.1 / 63.6 | 6.9 | 4.0 / 0.7 | 95 | 9.0 | pass |
| air-s-st-f0-pwr-r (75%) | 65.3 / 62.8 | 7.7 | 12.1 / 3.2 | 102 | 8.5 | pass |
| air-s-st-f50-pwr (75%) | 58.9 / 54.9 | 7.2 | 1.2 / 0.3 | 109 | 8.6 | pass |
| air-s-st-2600-f0 | 64.7 / 62.1 | 7.6 | 4.7 / 0.8 | 132 | 7.2 | pass against the weight-scaled 62.7 KCAS (estimate, not a handbook figure) |
| air-s-st-f0-ail (0.5 aileron held) | 70.2 / 68.2 | 8.2 | 2.2 / 2.7 | 122 | 7.4 | roll rate with half aileron through the stall 2.3°/s |

Power-off wings-level breaks are within 1 KCAS of the handbook clean and at 50% flaps and 2.4 KCAS fast at full flaps; turning breaks are within 3 KIAS. The warning leads by 5.5 to 8.7 kt power off, inside the handbook's 5 to 10 kt and above the 5 kt of 23.207 everywhere. Power at 75% lowers the clean break by about 5 KCAS and the 50% break by 6. The only failure is the first clean power-off card: the left wing dropped 22° in the 1.5 s with ailerons neutral, while its repeat dropped 3° and the forward-CG card 2°. The break is asymmetric enough to vary from run to run; with normal use of the controls (the rule's wording) the bank stays inside 15°, but this card holds the controls fixed, so it is reported as a failure of the stricter card criterion. The first power-on card (`air-s-st-f0-pwr`) and the first full-flap and aileron cards were lost to the scripted recovery (it held too much back stick at full power and re-stalled); the recovery now releases to 0.6 below the break stick and eases off within 2° of the stall angle, and those cards were reflown above.

### 1.26 results with the corrected flap lift (sessions SR20FE_FL2 and FL3)

Flap lift, the stalling angle with flaps and the warning angles changed in 1.26, see [airframe](airframe.md#flap-lift). Same cards and limits as above, 3,150 lb. The clean card was flown just before the last two settings were final; neither acts with the flaps up.

| Card | Break KIAS / KCAS (POH) | Warning margin, kt | Roll / heading in hold, ° | Height lost, ft | Verdict |
|---|---|---|---|---|---|
| 04-st-f0 | 70.1 / 68.1 (71 / 69) | 8.0 | 0.4 / 0.5 | 121 | pass |
| 74-f50 | 65.1 / 61.8 (64 / 61) | 7.1 | 0.9 / 0.4 | 109 | pass |
| 75-f50-fwd | 65.5 / 62.3 (67 / 64) | 7.2 | 3.5 / 3.1 | 131 | pass |
| 70-f100-a | 61.9 / 59.1 (60 / 57) | 6.2 | 0.6 / 0.2 | 94 | pass (+2.1 KCAS) |
| 72-f100-b (repeat) | 62.0 / 59.3 (60 / 57) | 6.1 | 0.1 / 0.8 | 91 | pass (+2.3 KCAS) |
| 71-f100-fwd-a | 61.9 / 59.1 (62 / 60) | 6.5 | 7.4 / 1.3 | 130 | pass |
| 73-f100-fwd-b (repeat) | 62.1 / 59.3 (62 / 60) | 6.3 | 4.3 / 0.2 | 111 | pass |
| 77-f50-b30 | 69.9 / 67.8 (68 / 66) | 6.5 | 19.1 / 15.4; largest bank 58° | 222 | pass |
| 76-f100-b30 | 65.9 / 64.9 (63 / 61) | 7.3 | 23.7 / 17.3; largest bank 65° | 267 | pass (+2.9 KIAS, at the edge) |
| 78-f50-pwr (75%) | 60.3 / 56.3 | 7.4 | 7.4 / 1.2 | 103 | pass |

Break speeds are within 1.5 KCAS of the 1.24 results at each setting. The warning now leads by 6.1 to 8.0 kt with wings level and power off.

A stronger stalling-angle correction, 3.5° at full flaps instead of 2.8°, broke at 57.6 to 58.7 KCAS but was uneven: eight wings-level full-flap stalls rolled 1, 2, 3, 5, 13, 17, 17 and 20°. Eight with 2.8° rolled 0 to 7.4°.

### 1.27 results with flap lift by position (sessions SR20FE_FR3, FR4 and FR6)

1.27 gives full flaps more lift and 50% flaps slightly less, see [airframe](airframe.md#flap-lift). The stalling-angle correction and the warning angles stay as in 1.26. Same cards and limits, 3,150 lb. Nothing that acts with the flaps up has changed, so the clean card was not repeated.

| Card | Break KIAS / KCAS (POH) | Warning margin, kt | Roll / heading in hold, ° | Height lost, ft | Verdict |
|---|---|---|---|---|---|
| 10-st100-a | 60.7 / 57.7 (60 / 57) | 6.4 | 6.3 / 0.2 | 101 | pass |
| 11-st100-b (repeat) | 60.8 / 57.8 (60 / 57) | 6.2 | 0.8 / 0.4 | 101 | pass |
| 40-st100-c (repeat) | 61.0 / 58.0 (60 / 57) | 6.1 | 0.1 / 0.7 | 95 | pass |
| 12-st100-fwd | 61.1 / 58.2 (62 / 60) | 6.2 | 0.5 / 1.2 | 120 | pass |
| 13-st50-a | 65.5 / 62.4 (64 / 61) | 6.7 | 0.1 / 0.5 | 80 | pass |
| 14-st50-b (repeat) | 65.1 / 61.8 (64 / 61) | 7.1 | 0.5 / 0.6 | 96 | pass |
| 41-st50-c (repeat) | 65.4 / 62.2 (64 / 61) | 6.8 | 8.7 / 1.4; largest bank 17° | 107 | pass |
| 15-st50-fwd | 66.3 / 63.3 (67 / 64) | 6.4 | 1.3 / 0.1 | 88 | pass |
| 77-f50-b30 | 70.0 / 68.0 (68 / 66) | 6.5 | 15.1 / 16.2; largest bank 51° | 177 | pass |
| 76-f100-b30 | 65.4 / 64.1 (63 / 61) | 5.8 | 25.9 / 20.6; largest bank 68° | 307 | pass (+2.4 KIAS) |
| 78-f50-pwr (75%) | 60.6 / 56.6 | 7.1 | 1.4 / 1.1 | 124 | pass |

With full flaps the aft-CG break is now 0.7 to 1.0 KCAS above the handbook, against 2.1 to 2.3 in 1.26. At 50% it is 0.8 to 1.4 above, against 0.8. The banked full-flap stall is 0.5 KIAS closer than in 1.26. It rolls slightly further into the turn and loses 40 ft more.

## Loading and control

Each run requests a fresh calm, daylight air start at 107 KTAS near 6,000 ft pressure altitude. The air-start elevation accounts for the [observed simulator bias](trial.md). Both tanks start at 168 lb. CG readback in inches uses the model's 141.68 in reference plus the reported longitudinal offset in meters divided by 0.0254.

The aft card uses 230 lb in front and 400 lb in back, giving FS 148.089 in at full fuel. Older tests used 229 lb and 401 lb, or FS 148.10064 in. This was 0.00064 in aft of the limit despite the two-decimal readout of 148.10.

The `loaded` card puts 440 lb in front and 190 lb in back. This gives **FS 145.656 in**, the most forward position possible in the standard model at 3,150 lb. The front row and tanks are full. Replacing any of their weight with rear occupants or baggage moves the CG aft. The card requires at least 84 KIAS for entry and reports measured speeds without a handbook endpoint comparison.

The POH forward limit at gross weight is FS 141.1 in. Every modeled station lies aft of it, including the empty aircraft. The `fwd` card requires the isolated diagnostic fixture below. The driver reads the actual CG and rejects a mismatched setup after two seconds. It no longer requests an offset to the zero-fuel CG. Earlier attempts to write that offset had no effect in the tested simulator.

The driver disconnects servos and the yaw damper. It captures joystick authority when available, commands pilot roll and elevator, and holds the pedals centered. It never writes a surface angle, moment, vertical speed, position or attitude during the maneuver. The simulator supplies aerodynamic response. The driver restores saved pilot commands and releases its joystick override while paused. Start a new flight for another maneuver.

The pitch input `elevator` is a stick ratio. The simulator reports physical travel separately in `elevator_l_deg` and `elevator_r_deg`, with negative angles for trailing edge up. Travel beyond 25° up or 15° down by more than 0.05° aborts the test. The trace also records area-weighted `tail_alpha` and `tail_stalled` from the horizontal stabilizers. These fields help distinguish a stick limit, a surface limit and loss of tail effectiveness. Only main-wing separation counts toward the break detector.

The optional `--trim` sets fixed pitch trim before unpausing. The default is 0.16 and the accepted range is 0 to 0.50. To examine entry stick force, choose a value that minimizes stick displacement during the stable entry. Compare the resulting measured elevator travel and trim with a default run. Keep separate records for each setting. The pilot never adjusts trim in the approach to the stall.

### Optional forward-CG diagnostic

The [offline tool](forward_fixture.py) creates a separate, non-operational copy with virtual ballast. Use a complete Field Edition **scratch stage** containing `field-build.json` as input and a new output directory. The tool rejects paths under Aircraft. It never installs an aircraft or launches X-Plane.

```powershell
python tools/sr20g6/forward_fixture.py <staged build> <new trial folder>
```

The tool copies only the files listed in the original manifest and the manifest itself into `forward/stage`. It verifies the source hashes, changes only `P acf/_fixed_ref/0,2` in the new ACF and compares the files again from disk. The original manifest remains a record of the source build. Use the sibling `forward/forward-fixture.json` for diagnostic file hashes, the changed record, both sets of arms and moments, and the predicted loaded CG. Keep that report with any test evidence.

The calculation holds 2,184 lb empty, 400 lb front, 230 lb rear and 168 lb in each tank. The target moment is 444,465 lb·in at 3,150 lb. Subtracting all other moments gives a front arm of approximately FS 103.9737 instead of FS 143.5. With the current nine-decimal ACF coordinates, the saved arm is −2.960525002 ft from the FS 139.5 origin and the predicted loaded CG is FS 141.0999999993.

For an isolated hidden test session the duplicate must occupy the normal Field Edition relative path **within that isolated test installation**. Keep the operational package untouched. Use `--cg fwd --flaps all --full-throw` with the installed test version. Check the harness ACF hash against the diagnostic report, the unadjusted CG offset near −0.014732 m and normal mass, CG and maneuver gates. Keep these cards separate from the standard loading results.

The artificial arm moves a simulated point mass and can alter pitch inertia. It does not represent a usable seat, a load plan or an approved ballast location. The duplicate is unsuitable for normal flying or distribution. An offline moment check establishes the predicted CG only. A measured break in this copy would describe the diagnostic mass distribution and would not establish that the standard aircraft can attain the forward limit.

## Entry and event evidence

The entry gate must hold for two seconds before throttle idle. The aircraft must have an active plugin, a running engine, calm air, verified mass within 1.5 kg, CG within 0.15 inches and flaps within one percentage point. Require normal acceleration within 0.05 g of one, bank under 3°, vertical speed under 400 fpm in magnitude, pitch rate below 2°/s, at least 13 KIAS margin above the reference break, no warning and under 3% stalled wing area. Failed setup attempts have a separate `.setup-failure.json` suffix.

Element area, angle and stalled status come from X-Plane's wing datarefs. The driver checks the three pairs of main-wing trapezoid areas against live panel sums and rejects unrecognized mappings. Inactive elements at or below 0.0001 m² are excluded. Area-weighted angle of attack, maximum element angle, body angle and stalled fraction remain separate in the trace.

The first clean and full flap attempts with a level-flight aim decelerated too rapidly. The pilot now eases into a shallow descent over two seconds after selecting idle. The descent aim is 3.8% of TAS, about 2.2° below horizontal. Gravity contributes about 0.72 kt/s along that path, reducing deceleration toward 1 kt/s. The pilot adjusts the pitch stick to seek one g with bounded corrections for sink relative to this aim. The recorded vertical speed and measured rate of deceleration remain simulator outputs.

The detector marks onset at 3% stalled area. It marks the break at 12% stalled area accompanied by load below 0.88 g or sink exceeding the current descent aim by 500 fpm. The simulator's stall-warning annunciator identifies the warning separately. Warning lead is warning KIAS minus break KIAS. Missing warnings remain null. Audio playback requires separate verification.

## Airspeed evidence

The current driver uses the pilot's indicated airspeed (`cockpit_kias`, also saved as `kias`) for the entry gate, measured deceleration, warning lead and handbook IAS comparison. It retains `sim/flightmodel/position/indicated_airspeed` separately as `raw_kias`. The `cockpit_kcas` field records the simulator's calibrated-airspeed dataref for the pilot gauge.

For the aerodynamic comparison, `kcas` is calculated independently by converting local TAS to Mach using local sound speed, computing subsonic pitot impact pressure from local static pressure, then inverting that relation at standard sea-level pressure. It uses no handbook IAS-to-CAS correction and remains independent of gauge calibration. Beginning with version 112 the driver also checks the plugin's IAS ownership and X-Plane's IAS override throughout the measured run. Both the pilot indication and the calculated KCAS must agree with their corresponding plugin readbacks within 1 kt. The same air-data formula is used in both implementations, so this comparison checks readback consistency only.

### Version 111 baseline

The earlier `SR20FE_111a/st05` sweep used flight-model indicated airspeed in its `kias` column. Each aft-CG run met the maneuver gates once. At the break X-Plane reported identical pilot indicated and pilot calibrated values, while independent KCAS was higher. The largest discrepancy occurred clean at 16.49° body angle of attack. Preserve these distinctions when comparing the later instrument calibration. Repeated measurements are needed for calibration claims.

| Flaps | Raw KIAS | Pilot KIAS | Pilot KCAS | Calculated KCAS | Calculated minus POH KCAS | Deceleration, raw kt/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 62.05 | 62.03 | 62.03 | 66.35 | −2.65 | 1.08 |
| 50% | 57.23 | 57.20 | 57.20 | 59.85 | −1.15 | 1.08 |
| 100% | 56.38 | 56.35 | 56.35 | 58.55 | +1.55 | 1.19 |

## Review and retention

Measured cards are rejected for loss of configuration, excessive pre-break bank, a non-idle throttle, insufficient observations or an entry-to-break deceleration outside 0.10–1.50 kt/s. These are engineering gates for simulator comparisons. Keep all rejected traces. Review the measured event and post-break samples, repeat spread, simulator shutdown log and harness restoration record before using results for calibration.

The directory contains raw card JSON, a `cards.csv` index including failures and a `pending-review.json` file with the low, high and mean of each usable repeated metric. A missing warning has no lead measurement. The lead count can therefore be smaller than the break count.


### Forward test results on 1.13

The standard pilot limits pitch input to 92% of full travel. Use `--full-throw` to permit 100% without changing the slew limit, deceleration limits, event definition or safety guards. The 1.13 aft tests used the default. The original driver is archived in the forward session as `stalls-default.py` for trace verification.

Two forward runs reached the original pitch limit without a qualifying break. The full-travel pilot reached a break on both flap settings. The clean card reached full aft input and the lowest indicated speed was 72.26 kt, with no native main-wing separation. The clean card remains rejected. See [the flight report](validation.md) for the separate measured and inconclusive results.

On that clean run (`SR20FE_113f/clean`), the minimum-speed sample recorded 70.53 KCAS, 0.927 g, 751 ft/min descent and 0% stalled main-wing area. The warning was on. The sample describes the response with the artificial front arm, the test trim and this deceleration profile. It cannot establish the clean forward stall speed or justify changing the production elevator travel, lift curves or trim authority.

### Clean stall at the most forward standard loading

Session `SR20FE_118a` used the 1.17 aircraft with the updated measurement driver. Both initial `loaded-0-1.json` cards used full pilot travel and recorded FS 145.655 in at the break. Both satisfied the maneuver gates. The table compares two different trim settings, so repeated runs at a single setting remain a separate check.

| Session folder | Fixed trim | Entry stick | Break KIAS / KCAS | Load | Main wing stalled | Elevator up, both sides |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `loaded` | 0.16 | +0.073 | 71.45 / 69.63 | 0.870 g | 46.5% | 24.85° |
| `trimmed` | 0.40 | −0.069 | 71.21 / 69.35 | 0.861 g | 60.7% | 25.00° |

X-Plane reported no horizontal stabilizer separation at either break. The second run reached the physical elevator stop. Increasing trim further cannot extend that travel. These results cover the production loading at maximum gross weight. The clean break at the separate FS 141.1 in limit remains unverified.

### Isolated limit check

A disposable 1.17 airframe with the forward fixture reached FS 141.10 at 3,150 lb in session `SR20FE_118f`. Neither clean card achieved a break. At the slowest sample both elevators were 25° up. Neither the main wing nor the tail showed separated elements. Trim 0.16 yielded 72.26 KIAS and 70.53 KCAS at 0.927 g. Trim 0.40 yielded 72.39 KIAS and 70.68 KCAS at 0.930 g. Both cards are rejected. These minima cannot stand in for stall speeds. The normal aircraft keeps the original seat arms and elevator travel.
### 1.18 production repeat

The two clean, full-input-limit repeats in `SR20FE_118b/loaded` at trim 0.16 both passed the measurement gates. FS was 145.655 in. Warnings started at 78.24 and 78.31 KIAS. Measured breaks were 71.20 / 69.35 and 71.28 / 69.44 KIAS / KCAS. Load factors were 0.878 and 0.863 g, at 1.03 and 1.04 kt/s deceleration. The horizontal tail remained attached. The cockpit calibrated dataref read 65.10 and 65.47 kt, so the comparison uses independent pressure-derived CAS as in the earlier tests. The pilot IAS readback agreed with the simulated gauges.

## 1.28 clean stall recovery and flap checks

The first 1.10 m propeller-wash fit remained active in separated flow. In SR20FE_128a/26-stall-clean the break was at 68.4 KCAS. The same recovery input that had worked on the previous airframe left over half the wing separated through most of the 30 s recovery window. This card failed. The revised model retains the native aerodynamics at high angles of attack. [Airframe](airframe.md#power-and-flap-retraction-in-128) explains the fade. The scripted recovery, break criteria and acceptance limits were unchanged.

Wings level, idle, 3,150 lb, aft CG. The half- and full-flap tests ran before limiting the estimate by angle of attack. Neither applies the extra moment, which is zero at those flap settings. The three clean runs used the final build.

| Session and card | Break KIAS / KCAS | POH KCAS | Warning margin, kt | Roll / heading, ° | Height lost, ft | Recovery, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 128a / 27-stall-50 | 65.5 / 62.3 | 61 | 6.7 | 0.2 / 0.9 | 79 | 6.8 |
| 128a / 28-stall-100 | 60.8 / 57.9 | 57 | 6.2 | 1.1 / 0.3 | 100 | 7.0 |
| 128b / 01-clean-stall | 70.3 / 68.4 | 69 | 7.5 | 3.5 / 2.8 | 126 | 7.3 |
| 128b / 06-clean-stall | 70.3 / 68.4 | 69 | 7.5 | 6.3 / 1.5 | 121 | 7.3 |
| 128b / 07-clean-stall | 70.5 / 68.5 | 69 | 7.4 | 4.5 / 1.0 | 113 | 7.5 |

All five runs met the listed checks without a secondary stall. High-power entries, turning stalls and other loadings remain untested on the revised build.

## 1.29 stall regression

Session `SR20FE_W128b`, trial D, wings level, 3,150 lb, aft preset, +0.16 pitch trim. The [power-off criteria](#124-stall-cards-and-acceptance) use the same POH 5-17 targets and recovery logic as before. Roll and heading are absolute excursions during the 1.5 s hold at the break. Recovery time starts at the break.

| Card | Flaps | Break KIAS / KCAS | POH KCAS | Warning margin, kt | Roll / heading, ° | Height lost, ft | Recovery, s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0% | 69.77 / 67.76 | 69 | 8.08 | 7.36 / 0.25 | 124 | 7.46 |
| 11 | 0% | 69.92 / 67.92 | 69 | 7.91 | 3.96 / 0.72 | 120 | 7.32 |
| 12 | 0% | 69.85 / 67.85 | 69 | 7.99 | 5.26 / 0.07 | 120 | 7.49 |
| 20 | 50% | 65.06 / 61.76 | 61 | 7.12 | 5.57 / 0.94 | 103 | 6.91 |
| 21 | 100% | 60.87 / 57.92 | 57 | 6.21 | 0.31 / 0.05 | 98 | 6.84 |

All five idle runs met the speed, warning, roll, heading and recovery limits. None had a secondary stall. The extra pitching moment read zero at each break. The clean repeats spanned 0.16 KCAS. Each flapped condition has only a single observation on this build.

**Power-on observation.** On 24 the clean break at 0.75 lever was 66.34 KIAS / 63.88 KCAS, with 6.07 kt warning margin, 1.05° roll and 0.19° heading excursions, 68.5 ft lost and recovery in 9.76 s without a secondary stall. The added moment was zero at the break. Lever fraction alone does not establish shaft power. The saved card included a comparison to a power-off row. Disregard its −5.12 KCAS difference. Replaying all six traces with the corrected analysis left all measurements unchanged and cleared only the POH row and the two speed errors on 24.

## 1.30 stall regression

Trial C, no temporary settings, nominal 3,150 lb aft, wings level and pitch trim +0.16. Session letters refer to `SR20FE_T130b` and `SR20FE_T130c`. The same [stall checks](#124-stall-cards-and-acceptance) apply. The [reference](poh/README.md) is the power-off table on page 5-17.

| Card | Flaps | KIAS / KCAS | POH KCAS | Warning margin, kt | Roll / heading, ° | Height lost, ft | First climb, s |
|---|---:|---:|---:|---:|---:|---:|---:|
| b / 25 | 0% | 70.29 / 68.34 | 69 | 7.52 | 1.43 / 1.88 | 122 | 7.16 |
| b / 26 | 0% | 70.62 / 68.69 | 69 | 7.26 | 0.39 / 0.52 | 96 | 7.44 |
| b / 27 | 0% | 70.67 / 68.74 | 69 | 7.22 | 2.99 / 0.83 | 103 | 7.36 |
| b / 18 | 50% | 65.88 / 62.81 | 61 | 6.43 | 1.08 / 0.18 | 93 | 7.17 |
| b / 19 | 100% | 61.16 / 58.25 | 57 | 5.89 | 2.15 / 0.19 | 88 | 7.19 |
| c / 17 | 50% | 65.78 / 62.69 | 61 | 6.52 | 0.26 / 0.14 | 97 | 7.08 |
| c / 19 | 50% | 65.57 / 62.41 | 61 | 6.75 | 0.32 / 0.21 | 92 | 6.88 |
| c / 18 | 100% | 60.40 / 57.43 | 57 | 6.64 | 6.68 / 0.19 | 100 | 6.97 |
| c / 20 | 100% | 61.08 / 58.15 | 57 | 6.01 | 10.20 / 0.63 | 111 | 7.10 |

All nine idle cards passed the speed, warning, roll, heading and first-climb checks. The angle-based detector did not flag a secondary stall. The speed ranges were 68.34–68.74 KCAS clean, 62.41–62.81 at half and 57.43–58.25 at full flaps. The largest absolute error was 1.81 KCAS. Full-flap roll varied the most, from 2.15° to 10.20° during the hold. The fitted moment read zero at every break. The earlier single clean observation b / 05 was on trial B and is excluded.

Card c / 21 used 0.75 lever, clean. It broke at 66.30 KIAS / 63.85 KCAS, warning 6.11 KIAS before the break, with 1.75° roll and 0.61° heading excursion. It lost 65.7 ft and first climbed at 9.31 s. There is no matching power-on speed reference.

### Checking recovery beyond first climb

All ten runs above still had the warning on at the first positive vertical speed. On b / 25 the measured main-wing separation fell below 3% during unloading and rose to 45.4% in the pullout. At first climb it was still 45.4%. The original break was at 17.88° angle of attack. The subsequent maximum after unloading was 15.82°, below the 16.88° threshold for the secondary-stall flag. A positive climb sample alone gives insufficient evidence of recovery. The original run ended there.

Use `maneuvers.py stall --confirm-recovery` for future checks. The command preserves the original first-climb metric and then flies toward the entry speed plus 5 kt. The script requires two continuous seconds of positive vertical speed, warning clear, less than 3% separation and less than 5° absolute bank with the lever fully advanced, engine running and linkage active without conflict. It gives up at 30 seconds from the break. This is a simulator test criterion. `confirmed_s` measures from the break to the end of those two seconds. The measured height loss covers the whole trace. The original angle check remains in place.

The separate `separation_returned` flag reports a rise to at least 12% after the first sample below 3% at or after unloading. It stays null if no such low sample was observed. This identifies cases for review even if the aircraft later climbs with the warning clear. The flag was added in post-processing and checked by replay against the saved traces.

Session `SR20FE_T130c`, extended recoveries at the same weight, trim and CG as above. Times are from the break. Roll and heading are excursions during the hold. The last column shows vertical speed at confirmation.

| Card | Flaps % | Lever | KCAS | Warning margin, kt | Roll / heading, ° | Loss, ft | First climb, s | Confirmed, s | End fpm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 | 0 | 0 | 68.47 | 7.42 | 10.74 / 1.69 | 113 | 7.53 | 10.28 | 1,042 |
| 25 | 50 | 0 | 62.66 | 6.52 | 3.35 / 1.10 | 91 | 6.91 | 9.61 | 730 |
| 26 | 100 | 0 | 57.67 | 6.43 | 6.65 / 0.35 | 102 | 6.91 | 10.08 | 1,169 |
| 27 | 0 | 0.75 | 64.34 | 5.67 | **27.06** / 7.02 | 122 | 8.97 | 11.80 | 1,323 |
| 28 | 0 | 0 | 68.16 | 7.73 | 0.68 / 0.64 | 115 | 7.22 | 10.05 | 1,202 |
| 28b | 0 | 0.75 | 63.28 | 6.65 | 1.73 / 0.89 | 64 | 9.08 | 12.24 | 966 |
| 29 | 0 | 0 | 68.38 | 7.53 | 0.79 / 0.55 | 108 | 7.31 | 10.03 | 1,128 |

**Powered roll failure.** The 0.75-lever runs 21 and 27 were nearly identical at the first sample with at least 12% separation. Each was near 67.6 KIAS, −0.9° bank and −1.2° sideslip. At the detected break, 21 was at +0.17° bank and −1.30° sideslip. On 27 those values had diverged to +5.77° and −3.25°. It rolled a further 27.06° in the hold, exceeding the 15° criterion. Absolute bank peaked at 39.66° during recovery. Separation returned to 22.7% at the first positive vertical speed. The new pilot code starts after that sample, so it cannot explain the roll departure. The run remains a failure despite its subsequent climb.

Card 28b repeated 27 with the same settings. It rolled 1.73° during the hold and confirmed at 12.24 s. The original powered card 21 ended at first climb, before confirmation. All seven extended runs had a warning at first climb, then reached the two-second criterion. Only 27 showed renewed separation in this group. None tripped the angle flag. Retain all three powered runs and compare the lateral inputs and separation history around the break. The cause of the large variation remains open.

## 1.31 powered stall investigation

X-Plane 12.4.5-b1, Field Edition. The three 1.30 powered traces in the [previous test](#checking-recovery-beyond-first-climb) showed an intermittent departure. The fixed-input hold exposed it before any recovery logic ran. All comparisons below used fresh flights, calm air, 3,150 lb aft, clean, +0.16 pitch trim, 0.75 lever and a 1 kt/s target deceleration. The power setting is lever travel. There is no power-on POH speed target.

### Measuring the departure

The old logger divided the sorted list of active elements in half. The list is actually ordered in left/right panel pairs. That made the old `stalled_l`, `stalled_r` and `break_stalled` unreliable. Total area, break detection, warning, bank and heading were independent of that split. Earlier traces lack element flags, so the side histories cannot be reconstructed from them.

`wing_sample` now uses panel parity after the main-wing area check. On this aircraft panels 2, 4 and 6 are left, panels 3, 5 and 7 right. Each panel occupies ten slots. The trace saves local angle at each active index, area-weighted and maximum local angle, separated indices and area fractions for each wing. The ten aileron elements are 41–45 and 51–55. These are locations on the simulated wing. A flag indicates local separation in X-Plane and does not directly measure control effectiveness.

The 1.30 repeat on card 03 reproduced the problem. The first recorded separation covered elements 32–35 and 50 on the right. By 1.65 s before the break, 63% of the right side and 11% of the left had separated. Four right aileron elements were already involved. The aircraft banked 7.22° before the detected break and rolled another 29.29° in the hold. Peak bank in the hold was 36.51°. Separation recurred on recovery. On 01 a similar onset was followed one sample later by matching separation on both sides. That run rolled only 4.58°. The difference in timing matters.

### Comparing the wing changes

The first four configurations isolate two changes in the [airfoil generator](polars.py). The pilot, angle and load break detector, neutral lateral controls during the 1.5 s hold, and recovery inputs were unchanged. The plugin code change from 1.30 was limited to the version identifier.

| Trial | Standard section after peak | Midspan section on panels 4 and 5 |
|---|---|---|
| 1.30 copy | Original step | Standard |
| A | Continuous | Standard |
| B | Original step | Cuffed |
| C | Continuous | Cuffed |
| D | Continuous | Standard with longer transition to cuffed tip |
| E | Continuous | Delayed peak with standard maximum lift |

The standard section lost about 0.095 lift coefficient in 0.1° immediately past the peak. A and C move the 0.0925 step into the existing power curve from 14.2° to 20°, leaving the peak and the value at 20° unchanged. The cuffed polar was already continuous. B and C change only the middle of three section references on each aileron panel. The root remains standard and the tip cuffed. This tests the [reported role of the SR20 cuff over the ailerons](https://www.aopa.org/news-and-media/all-news/1999/october/pilot/fleet-first). Its exact aerodynamic extent on the G6 is an estimate.

D kept the standard middle section but changed the outer edge of the middle section from 80% to 25% of the panel, ending the blend at 90%. Eight aileron elements still reported simultaneous separation on some runs. E used a separate middle polar with the standard section's peak lift, the cuff's four-degree stall delay and its 5% lift decrease between the peak and 20°. From 20° to 30° a smoothstep rejoins the unchanged standard section. The angle delay and post-peak shape are empirical.

The table reports each run in `SR20FE_S131a`. Pre-bank is the largest absolute bank during deceleration through the break. Roll and heading are the largest absolute changes from the break during the hold. The aileron column counts the maximum number of separated aileron elements at once from approach through hold. Confirmation uses two seconds of sustained warning-clear climb. The last column records renewed separation after unloading.

| Card | Wing | Sleep, ms | KCAS | Warning margin, kt | Pre-bank | Roll | Heading | Aileron elements | Confirmed, s | Separation returned |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 01 | 1.30 | 20 | 64.26 | 5.68 | 1.06° | 4.58° | 0.92° | 4 | 12.11 | no |
| 02 | A | 20 | 64.01 | 5.93 | 1.18° | 10.66° | 2.47° | 8 | 12.45 | no |
| 03 | 1.30 | 20 | 63.18 | 6.69 | 7.22° | 29.29° | 5.71° | 8 | 11.47 | yes |
| 04 | A | 20 | 63.19 | 6.67 | 1.65° | 5.85° | 2.04° | 8 | 12.68 | no |
| 05 | 1.30 | 20 | 64.08 | 5.93 | 1.45° | 1.64° | 0.72° | 8 | 12.48 | no |
| 06 | A | 20 | 63.56 | 6.35 | 1.24° | 1.71° | 1.08° | 8 | 12.75 | no |
| 07 | B | 20 | 62.57 | 7.23 | 0.97° | 2.31° | 1.03° | 0 | 12.33 | yes |
| 08 | C | 20 | 61.86 | 7.84 | 1.18° | 3.06° | 1.10° | 0 | 12.73 | yes |
| 09 | B | 20 | 62.44 | 7.34 | 2.79° | 4.68° | 2.00° | 0 | 12.32 | yes |
| 10 | C | 20 | 62.07 | 7.71 | 2.46° | 7.60° | 2.65° | 0 | 12.33 | yes |
| 11 | B | 20 | 63.64 | 6.27 | 5.42° | 1.46° | 2.96° | 0 | 12.56 | no |
| 12 | C | 20 | 63.41 | 6.49 | 0.79° | 2.83° | 1.25° | 0 | 12.55 | no |
| 13 | D | 20 | 63.21 | 6.73 | 1.84° | 2.92° | 1.39° | 8 | 12.14 | no |
| 14 | D | 20 | 63.59 | 6.35 | 1.24° | 2.91° | 1.35° | 8 | 12.31 | no |
| 15 | D | 20 | 61.91 | 7.81 | 2.22° | 2.39° | 0.52° | 8 | 11.66 | yes |
| 16 | A | 5 | 63.31 | 6.60 | 1.98° | 13.06° | 2.79° | 9 | 12.66 | yes |
| 17 | A | 50 | 62.78 | 7.06 | 0.95° | 0.67° | 0.48° | 8 | 12.81 | yes |
| 18 | E | 20 | 62.56 | 7.24 | 1.56° | 2.95° | 0.87° | 0 | 12.30 | yes |
| 19 | E | 20 | 63.29 | 6.64 | 0.82° | 1.09° | 0.80° | 0 | 12.59 | yes |
| 20 | E | 20 | 63.69 | 6.24 | 1.23° | 1.91° | 1.06° | 0 | 12.69 | no |

### Pullout and renewed separation

The original scripted pilot relieved back pressure during pullout when body angle of attack exceeded the measured break angle minus 2°. The measured break can follow initial separation by several seconds. On 18 the break angle was 19.02°, giving a relief threshold of 17.02°. Initial separation occurred at 15.19°. The pilot reached 15.44° again on recovery and about 25% of the wing separated.

The optional `--onset-recovery` uses the lower of the original threshold and the body angle at the first 12% separated sample on approach minus 1°. It never raises the original limit. The margin is an empirical allowance for delay in the scripted pitch loop. The first change to pilot inputs can occur only in the pullout, after the fixed hold and the initial unload. The plugin and the aircraft do not run this logic. Neither the warning schedule nor the secondary stall detector changed.

The same E configuration with the revised pullout cleared the warning without renewed separation in three repeats. The faster pilot loop on 22 exceeded the pre-break bank limit. The three idle checks on E, cards 24–26, broke at 68.94 KCAS clean, 61.91 at half and 58.03 at full flaps.

| Card | Wing | Sleep, ms | KCAS | Warning margin, kt | Pre-bank | Roll | Heading | Aileron elements | Confirmed, s | Separation returned |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 21 | E | 20 | 62.64 | 7.16 | 1.24° | 3.44° | 1.27° | 0 | 12.23 | no |
| 22 | E | 5 | 63.10 | 6.73 | 3.81° | 7.08° | 2.16° | 0 | 11.80 | no |
| 23 | E | 50 | 64.38 | 5.68 | 0.81° | 1.74° | 0.88° | 0 | 12.70 | no |

### Progressive inboard separation

During card 22 five sections of the right wing changed state almost together. The left side took about 0.56 s to start separating. The 15° hold criterion passed, but bank reached 3.81° during the approach. Trial F retains E over the ailerons and adds [symmetric inboard twist](airframe.md#stall-and-warning-calibration). Its first powered run, 27, separated first at element 32. The next pair to join it were 22 and 33. About 0.6 s after onset, six inboard elements showed separation, distributed across both wings. The aileron sections remained attached through the hold.

### Powered repeats on trial F

A and B in the card column identify sessions `SR20FE_S131a` and `SR20FE_S131b`. The latter was a fresh X-Plane launch with a fresh install of the same aircraft and plugin. Cards A27–29 repeat the original technique. A30–32 and B04–06 use `--onset-recovery`. Actual median sample intervals were 93–99 ms at 5 ms loop delay, 102–107 ms at 20 ms, and 143–145 ms at 50 ms.

| Card | Wing | Sleep, ms | KCAS | Warning margin, kt | Pre-bank | Roll | Heading | Aileron elements | Confirmed, s | Separation returned |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A27 | F | 20 | 62.44 | 7.30 | 1.38° | 0.55° | 0.44° | 0 | 11.83 | yes |
| A28 | F | 20 | 63.31 | 6.52 | 1.01° | 2.79° | 1.34° | 0 | 12.94 | no |
| A29 | F | 20 | 62.57 | 7.12 | 0.98° | 1.23° | 0.43° | 0 | 12.65 | no |
| A30 | F | 20 | 62.79 | 6.98 | 0.87° | 1.01° | 0.66° | 0 | 12.26 | no |
| A31 | F | 5 | 63.05 | 6.74 | 1.29° | 3.00° | 1.47° | 0 | 12.19 | no |
| A32 | F | 50 | 63.05 | 6.78 | 1.18° | 2.33° | 1.20° | 0 | 12.51 | no |
| B04 | F | 20 | 62.84 | 6.93 | 1.49° | 3.36° | 1.54° | 0 | 12.11 | no |
| B05 | F | 5 | 62.70 | 7.06 | 1.51° | 0.47° | 0.24° | 0 | 12.13 | no |
| B06 | F | 50 | 62.21 | 7.49 | 1.24° | 0.63° | 0.51° | 0 | 11.79 | no |

All nine powered holds passed the roll and heading checks. Mean roll excursion was 1.71°, with a range of 0.47–3.36°. Maximum absolute bank through the approach was 1.51°. None of the ten aileron elements reported separation through the hold. Break speeds averaged 62.77 KCAS. Measured deceleration was 0.99–1.01 kt/s. At the break, weight was 3,149.1–3,149.2 lb, altitude 6,326–6,332 ft and engine speed 2,495–2,496 RPM. Across runs, body angle of attack spanned 16.75–19.57°, area-weighted local angle 17.47–20.06° and maximum local angle 18.97–21.80°.

**One recovery failure remains with the original pilot.** Card A27 showed renewed separation, even though roll during the hold was only 0.55°. All six runs with the earlier pitch relief met the full check, including the two-second climb confirmation at 11.79–12.51 s. These are distinct results for the same aircraft. Changing the test pilot has no effect on the controls when flown by hand. The trials cover the tested power, load and coordinated entry only.

### Idle regression on trial F

Session B, nominal 3,150 lb aft, 1 kt/s deceleration, wings level, 1.5 s hold, extended recovery using the separation onset limit. The speed comparison uses POH 5-17. All nine idle runs passed without renewed separation. The maximum absolute error was 1.29 KCAS. Mean break speeds were 68.31 KCAS clean, 61.97 at half flaps and 57.39 at full flaps.

| Card | Flaps | KCAS | POH | Δ KCAS | Warning margin, kt | Roll | Heading | Loss, ft | Confirmed, s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B01 | 0% | 69.04 | 69 | +0.04 | 7.02 | 0.64° | 0.14° | 98 | 10.18 |
| B07 | 0% | 67.71 | 69 | -1.29 | 8.18 | 0.15° | 0.69° | 111 | 10.24 |
| B10 | 0% | 68.18 | 69 | -0.82 | 7.77 | 0.21° | 0.17° | 99 | 10.31 |
| B02 | 50% | 61.67 | 61 | +0.67 | 7.28 | 0.59° | 0.61° | 87 | 9.73 |
| B08 | 50% | 62.13 | 61 | +1.13 | 6.93 | 1.47° | 0.94° | 106 | 9.74 |
| B11 | 50% | 62.11 | 61 | +1.11 | 7.01 | 0.25° | 0.58° | 97 | 9.70 |
| B03 | 100% | 57.64 | 57 | +0.64 | 6.49 | 0.25° | 0.24° | 102 | 9.83 |
| B09 | 100% | 57.06 | 57 | +0.06 | 7.00 | 1.07° | 0.42° | 111 | 9.94 |
| B12 | 100% | 57.47 | 57 | +0.47 | 6.62 | 1.21° | 0.46° | 106 | 9.94 |

**Performance checks on F.** Both autopilot runs used compiled defaults and 15 samples without rejection. At 3,150 lb the clean climb averaged 95.84 KIAS at 2,325 ft, giving 754 fpm against 731 interpolated (+3.1%, tolerance 75 fpm). At 2,600 lb cruise averaged 6,001 ft, 22.32 in Hg, 2,500 RPM, 66.32% power and 11.01 gph. The result was 143.60 KTAS against 144.07 at the 6,000 ft boundary (−0.33%, tolerance 3 kt). The [reference](poh/README.md) is P/N 11934-005 Reissue A with TC 21-01. These two checks cover the changed wing only at the sampled points.

### Repeating the powered check

Use a fresh output directory per run. Fly at least three default-delay repeats and keep all the runs together. Add shorter and longer loop delays with `--sample-delay .005` and `--sample-delay .05` to check sensitivity to the pilot's timing. The option controls the sleep between samples. Read actual sample intervals from the trace.

```powershell
python tools/sr20g6/maneuvers.py stall --port 8097 --acf "Aircraft/SR20 G6 Field Trials/s131f/SR20_G6.acf" --weight 3150 --cg aft --flaps 0 --power .75 --confirm-recovery --onset-recovery --out NEW_DIR
python tools/sr20g6/stall_gate.py RUN_1 RUN_2 RUN_3
```

Omit `--onset-recovery` for the original pullout. Score the two techniques separately. Keep the same input schedule through the hold in both.

The [powered stall checker](stall_gate.py) requires the same installation and version, checks configuration and pilot ownership, then measures roll and heading from the trace. It flags more than 3° bank before the break and a deceleration outside 0.1–1.5 kt/s. The limits for the hold remain 15° roll and 15° heading change. It requires at least 5 KIAS of warning, a sustained recovery within 15 s, no angle-based secondary stall and no renewed separation. One failure fails the series. This stricter development check deliberately retains departures that begin before the break. All results still require review of the simulator log. The neutral hold is a test input for the simulator only.

## Extended stall checks

Use `stall_gate.cases()` for the 92 configurations and repeats in flight order.
Give each run a separate directory. Keep the standard entry rate, fixed trim,
1.5 s hold, `--confirm-recovery` and `--onset-recovery`. The coordinated
30° entries start at the same speed in both directions. The eight deliberate
aileron holds use half travel. These inputs apply only to simulator tests.

Pass every completed directory to `stall_gate.py --envelope`. It rejects
mixed builds, mixed scripts, duplicate traces, gaps, loading errors and lost
control ownership. The report retains every miss. Turning checks measure
peak bank from level in each direction from the break through recovery. The
aileron check tests the sign of mean roll rate from 0.3 s into the hold.
Do not combine commanded roll with the uncommanded wing-drop statistic.

The original 3,150 lb POH comparison uses KCAS for straight and KIAS for
turning power-off entries. The forward-loading preset is about FS 146.12 in.
Its label preserves the comparison to the FS 141.1 in column. This airframe's
empty CG and permitted station arms prevent reaching that forward limit with
normal loading. Power-on and light-weight entries have no invented speed
target. Keep a failed or incomplete run with the release notes even if a
later repetition succeeds.

### Separating pilot tracking from roll at the break

Use `--turns` on the reader to require all 16 left and right turns. The
pilot's optional `--track-turn` setting applies stronger bank and sideslip
feedback only during deceleration. It uses bank rate derived from all three
body rates. It releases the lateral controls at the break and clears the
pilot's accumulated roll correction. Every hold sample must show neutral
pedals and aileron. The comparison keeps the same ±3° tracking screen through
the break and reports the maximum aileron demand. Score the two pilots in
separate groups.

The historical [turning stall rule, §23.203](https://www.govinfo.gov/content/pkg/CFR-2016-title14-vol1/pdf/CFR-2016-title14-vol1-sec23-203.pdf)
gives absolute bank limits of 60° into a normal turning stall and 30° in
the opposite direction. The 1.38 review records any further roll from the
break separately. Holding the controls for 1.5 seconds before adding power
is the project's stress test. The historical rule describes recovery using
normal control inputs without adding power. The simulator test cannot
establish compliance.

Use `turn_recovery.py` for the separate prompt response. It tests both
directions and both gross loading presets at all three flap positions
with idle or full lever, plus the clean 0.75 lever cases. The pilot
targets 0.9 kt/s deceleration. At the detected break it unloads immediately,
then rolls level after reattachment and maintains the same power lever
throughout. Report shaft power at the break. A lever fraction of 0.75
does not imply 75% of the engine's rated output.

The recovery clock ends after two consecutive seconds attached with
no warning, within 5° of level bank and with bounded rates, slip and
vertical speed. An idle descent can qualify. The separate 92-card stress
test still requires a climb. Keep these numbers separate.

Run `turn_recovery.py review` with all 28 recording directories. Include
repeats. The reader checks the first unload, power continuity, bank from
level, recovery and missing cases. The average speed decay is a screen
only and cannot prove a constant instantaneous rate.

The optional `--full-aileron` comparison changes the approach pilot's
aileron limit from ±0.8 to ±1.0. Feedback gains, trim, pedal feedback,
break condition and recovery are unchanged. Use separate reviews for
each limit. For timed recordings, the reader replays the roll command
from the preceding sample and checks against the following recorded
input to within 0.002 of full travel. A held limit can only explain an
excursion if it occurs early enough.

* `track_to_separation` measures maximum bank error through the first
  sample with simulated wing separation of at least 0.12. This is a
  diagnostic. The ±3° test still includes **every** approach sample
  through detection of the break.
* `separated_s`, `first_limit_s` and `first_excess_s` give the lead
  in seconds before the break at first separation, first input within
  0.001 of the limit and first error above 3°. A null value means the
  event did not occur. `saturated_s` sums intervals with limited input.
* This scripted pilot can respond far faster than a human. A successful
  run tests whether the simulated controls can hold the turn. It gives
  no estimate of the physical force or pilot workload required.

### Turning entries with a fixed rudder

[FAA report DOT/FAA/TC-21/12, Tables 17 and 19](https://rosap.ntl.bts.gov/view/dot/62680/dot_62680_DS1.pdf#page=66)
describes neutral-pedal and deliberately uncoordinated turning stalls.
These differ from an aileron pulse applied after a coordinated break.
The report's aircraft are anonymous. Its [Table 26](https://rosap.ntl.bts.gov/view/dot/62680/dot_62680_DS1.pdf#page=71)
counts pilot safety stops as well as measured excursions. Its scores
cannot set the target success rate for an SR20 G6 simulator.

Select `turn_recovery.py --pedal -1`, `0` or `1` for this separate
simulation. `cases(True)` lists 24 combinations at 3,150 lb aft, both turn
directions, clean or full flaps and idle or full lever. After entry the
pilot centers the rudder or increases it toward the chosen side at 15%
travel per second. The first observation at half travel or 3° of
indicated slip fixes that input through the break. The 3° threshold is
one ball diameter in the Field standby rendering. Its calibration to a
physical inclinometer is unknown. The test logs the actual indicator,
pedal position and aerodynamic sideslip separately.

Two more runs of the same matrix isolate different variables. Keep each
group of 24 separate in review. All comparisons use the same input ramp.

| Variation | Rudder input limit | Aileron limit during the bleed |
| --- | ---: | ---: |
| `--pedal` | 50% | 80% |
| Add `--small-offset` | 15% | 80% |
| Add `--full-aileron` | 50% | 100% |

The indicated slip threshold still ends the ramp early when reached.
Full aileron is only available **after** pedal acquisition. The replay
checks both the ramp and every subsequent aileron input. It reports
separately the largest error at or before initial separation and how
long before detection the peak approach error occurred. At zero pedal
the two rudder limits give identical commands. Keep those repeats to
estimate variability.

The 0.9 kt/s target, 6,000 ft setup and prompt recovery match the other
simulator turns. These are slow entries only. Review the recordings with
`turn_recovery.py pedals`. Report tracking and airspeed errors separately
from roll excursions, reattachment and height loss. A neutral-rudder
case can have sideslip, particularly at full power.

### Roll control at full aft travel

The [FAA type certificate data sheet A00009CH](https://drs.faa.gov/api/content/alf/0f0df675-6bb5-4f48-b9a4-357196605dcb#page=12)
lists ACE-96-5 for the SR20. The historical
[CRI B-2, pages 2–3 and 11](https://peter2000.co.uk/aviation/misc/3-105960-Cirrusstall-spinreport.pdf#page=11)
describes two distinct controllability demonstrations. These predate the
G6. The public copy names the test data in Appendix 2 but the page has
no measurements. It gives no usable G6 roll time, spring force or
deflection history.

Use [aft_control.py](aft_control.py) for a **simulator-only** comparison
after a straight approach. The 28 configurations are in `cases()`.
For each case run a fresh maneuver on a separate hidden trial. For example,

```powershell
python tools/sr20g6/aft_control.py --port 8097 --acf $acf --version 138 --weight 2600 --cg fwd --flaps 100 --power 0 --first -1 --out $new
python tools/sr20g6/aft_control.py review $directories
```

* In the seven light or forward loadings that previously reached
  a control stop, repeat each crossing in both directions. After five
  continuous seconds at the stop with a warning, use aileron and rudder
  to reach 15° of bank and then cross to 15° on the other side. Require
  both elevator hinges to stay at −25° within 0.05°. The 17° targets,
  50% lateral input cap, one unit of input per second and seven-second
  timeout per leg are test pilot settings.
  Repeat the 14 crossovers with `--full-roll` to allow aileron input
  up to one unit. Keep the same targets, rate limit and timeouts.
* At the 14 other entries (`--first 0`), command full aft at the detected
  break, hold for at least two seconds of measured full travel and keep
  within 15° of level bank. A simulated break can be triggered by
  separation and sink, load or roll. It need not be a spontaneous pitch
  down. Report pitch rate, wing separation and bank as well as the score.
  The recovery pilot retains 20% aft input after a full pull. It waits
  for wing reattachment before rolling level. Use `--neutral-unload`
  only for the seven full-power holds to test returning the pitch input
  to zero instead. This leaves the underlying trim and power unchanged.
  Review each pilot variant separately, including any unsuccessful cases.
* The pilot unloads early if it reaches a guard. That fails the test.
  The reader checks the actual sequence and replays the lateral commands
  from recorded states. An unexpected endpoint cannot change its test
  group. All exercises keep power fixed, verify reattachment and require
  two seconds of sustained recovery as in the prompt turns. Report height
  loss through this endpoint, even if the aircraft is still descending.

This diagnostic measures the available simulated control authority. The
pilot reacts quickly, with no human workload or force constraint. Keep
the results separate from the ordinary stall checks. These exercises
do not test spin recovery or give instructions for flying the aircraft.

### Distinguishing a control stop from separation

The default pilot rejects a run after 70 seconds without a qualifying
break. For a separate diagnostic use `--limit-study` with a straight idle
stall, `--confirm-recovery` and `--onset-recovery`. This records both
elevators and checks the area and separation of both tail panels. The pilot
also starts a hold after five continuous seconds of warning at full aft
input with both elevators at the 25° stop. It then recovers. A stop without
a break has a minimum observed speed only. All runs using this option are
excluded from the 92-card review.

Reaching a control stop is one of the events in [historical §23.201(b)](https://www.govinfo.gov/content/pkg/CFR-2016-title14-vol1/pdf/CFR-2016-title14-vol1-sec23-201.pdf).
The project's aerodynamic break requires separation and motion. Record
both observations when comparing results and keep the definitions distinct.

The original 2,600 lb forward case has a 200 lb front seat and 216 lb of
fuel. Its aft comparison moves all 200 lb to the rear row. To check the
limits with a pilot seated in front, use the additional `--limit-study`
loadings in [maneuvers.py](maneuvers.py). They put the following weights
on the actual front, rear and baggage stations. Both tanks receive half
of the total fuel.

| Weight (lb) | `--cg` | Front (lb) | Rear (lb) | Baggage (lb) | Fuel (lb) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 2,400 | solo | 144 | 0 | 0 | 72 |
| 2,500 | solo | 172 | 0 | 0 | 144 |
| 2,600 | pair | 340 | 0 | 0 | 76 |
| 2,600 | rear | 170 | 170 | 0 | 76 |
| 2,600 | bags | 170 | 0 | 130 | 116 |
| 2,850 | pair | 330 | 0 | 0 | 336 |
| 2,850 | bags | 195 | 205 | 120 | 146 |
| 3,150 | pair | 440 | 190 | 0 | 336 |
| 3,150 | bags | 350 | 150 | 130 | 336 |

Pass the resulting flight directories to
`python tools/sr20g6/limit_review.py`. Check the event, warning, actual
station, speed, tail separation, applied flap moment, altitude lost and
time to confirmed recovery together. Retain any attempts with temporary
coefficients as separate sensitivity tests. The package and the standard
cards use the original aircraft settings throughout this comparison.
