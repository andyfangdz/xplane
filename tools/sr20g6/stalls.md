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
