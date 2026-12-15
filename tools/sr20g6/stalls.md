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
