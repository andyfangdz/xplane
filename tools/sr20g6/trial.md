# Flight cards for X-Plane 12

These cards exercise the simulator model. The [validation matrix](matrix.md) flies 31 of them across the handbook tables. Use the [Field session harness](../flight-test-harness/README.md#sr20-g6-field-edition) and wait for its readiness marker. Run one card at a time from the repository root, using the same API port and a new output directory for each attempt. The adapter reuses the harness's Python Web API client and requires no additional dependencies.

```powershell
python tools/sr20g6/trial.py --port 8097 --out tmp/sr20g6/trim1 --case probe --alt 6000 --map 22.3
python tools/sr20g6/trial.py --port 8097 --out tmp/sr20g6/cruise1 --case cruise --alt 6000 --map 22.3
python tools/sr20g6/trial.py --port 8097 --out tmp/sr20g6/climb1 --case climb --alt 2000 --weight 3150
```

The X-Plane 12.4.5 beta 1 air start settled about 790 ft below the requested elevation over this stretch of ocean. The driver adds 790 ft to the initial request. Verify pressure altitude on each card and adjust `--offset` if the bias changes.

Use `--baseline` only for the ACF build without the Field plugin. The ordinary build verifies plugin activation, version and continued control of the engine throttle and propeller pitch. A probe permits a fixed `--throttle` or `--mixture` between 0 and 1. The default probe adjusts both levers to approach a cruise point. Add `--probe-climb` for a climb probe. The output remains diagnostic regardless of the match to the handbook.

Each invocation requests a fresh air start over the Pacific, daylight, calm winds, dry weather, ISA sea-level pressure and temperature. It pauses immediately, refreshes the API catalogs, verifies aircraft identity, resets references and selects balanced fuel and the following stations. All masses are pounds.

| Total | Front | Rear | Baggage | Fuel each side |
| ---: | ---: | ---: | ---: | ---: |
| 2,600 | 200 | 0 | 0 | 108 |
| 3,150 | 400 | 230 | 0 | 168 |

The simulator computes CG from the stations. The trace includes tank and station masses, total mass and CG offset. The driver tops up the front station for fuel burned during acquisition, bounded to a 4 kg correction. It never moves the CG manually.

## Acceptance

* Cruise uses HDG and ALT at 2,600 lb. Choose a [published ISA point](poh/cruise.csv). For example, 6,000 ft and 22.3 inHg at 2,500 RPM targets 11.0 GPH and 144 KTAS. At 2,700 RPM, use the published WOT row. The driver adjusts throttle only on the 2,500 RPM branch. Mixture follows the published row, preserving the difference in technique above 75% power. The KTAS comparison interpolates across sampled ISA deviation, pressure altitude and manifold pressure below WOT. The output flags checks that use the nearest table edge. The speed tolerance is 3 KTAS.
* Climb uses HDG and FLC at 2,600 or 3,150 lb, full throttle, flaps up. The driver sets the speed bug after FLC engagement and validates actual IAS. Mixture follows the [ISA max-power flow schedule](poh/max_power.csv) during acquisition. The FPM comparison interpolates the [climb table](poh/climb.csv) at sampled pressure altitude and temperature, retaining standard-day cells. The tolerance is 75 fpm. The initial altitude anticipates 55 seconds of climb. Adjust `--lead` in seconds or `--offset` in feet between runs when an earlier trace shows a systematic miss.
* At 2,500 RPM the initial throttle is 0.72, capped at the 0.875 cruise detent. During acquisition each throttle or mixture change is bounded to 0.045 of travel. After four consecutive acquisition checks, neither the levers nor AP targets change. Cruise gets 60 seconds and climb 30 seconds of simulator stabilization. Four consecutive steady power checks precede sampling. Each comparison uses 15 observations, with a 750 ms pause between batches. A sample is a batch of Web API reads spanning multiple frames. Gate actual mode engagement and monitor servos, engine, avionics, plugin, heading and vertical modes. Reject unstable samples, bank over 3°, an incorrect atmosphere, mismatched power, mass or airspeed and incomplete windows.

Each card writes its inputs, readbacks, traces and outcome to `trial.json` and leaves the simulator paused. A nonzero exit indicates a setup or measurement failure or a performance miss. Keep all records. Results remain provisional until the session owner checks the final simulator log, clean exit, source hashes and restoration evidence. End the session with the harness's `stop.request`.

## Visual evidence

After a paused trial with both windows closed, run this in the same session. Supply the simulator root in `$XPlaneRoot`.

```powershell
python tools/sr20g6/capture.py --port 8097 --xplane $XPlaneRoot --out tmp/sr20g6/visual1 --exterior
```

The script copies new X-Plane screenshots of the current cockpit view, plugin monitor and MFD popup into the specified folder. It toggles each window closed after capture. The optional exterior capture uses circle view from the 3D cockpit and restores cockpit view. The manifest records source names, hashes and readbacks while paused. Check the images yourself before accepting the layout. The command sequence alone cannot verify pixels or full and compact ENGINE page transitions.

## Enable and pause checks

The current cruise score requires agreement within 3 KTAS **and** 1.5 percentage points of rated shaft power. Shaft power comes from the simulator in watts divided by 215 hp at 745.7 W/hp. Both references are evaluated at the measured conditions. All current flight cards read the pilot's indicated speed. The [stall checks](stalls.md) also record pressure-derived CAS independently. See the [takeoff](takeoff.md) and [landing](landing.md) cards for distance tolerances.

After taking screenshots on a stable, paused AP card, use the same session for a separate lifecycle check.

```powershell
python tools/sr20g6/lifecycle.py --port 8097 --out tmp/sr20g6/lifecycle1
```

This check resumes the flight, switches the Field model off and on, then pauses again. It verifies the throttle and propeller pitch overrides in both directions, checks all four fuel coefficients against the original paused values and the active enrichment multiplier, reads back pilot lever positions, checks AP modes and preserves a trace in `lifecycle.json`. It only sends pause commands and writes the Field plugin's `enabled` dataref. A fresh flight load is required before measuring another performance point.

For the live engine page, use `python tools/sr20g6/live_panel.py --port 8097 --xplane $XPlaneRoot --out tmp/sr20g6/live1` during a separate unpaused observation with the map page selected. It restores the cockpit camera angle, closes the engine log and returns to the map. Run [control response](controls.md) as a separate fresh flight.

## Parked check

Run `python tools/sr20g6/parked.py --port 8097 --out tmp/sr20g6/park1` to load a fresh cold and dark runway start. The check requires all three wheels to be in contact, no engine-side override and a stopped propeller. It records the nominal uncompressed wheel locations and the loaded suspension deflections. On a disposable test copy, add `--top-up` to test persistent oil replenishment and check both engine clocks. This changes the test aircraft's saved oil quantity.

The optional `--switches` check powers the buses, checks the rocker and native pump through ON, OFF and repeated OFF commands, then compares physical flap angle and the three annunciators at each detent. It restores the pump, flaps and batteries before pausing.
## Glide and engine response

The separate `glide.py --port 8097 --out NEW_DIRECTORY` card starts a clean, still-air, near-ISA descent at 3,150 lb. The default keeps the engine running at idle. Add `--windmill` for the [POH Figure 3-1](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=72) condition. It cuts mixture after verifying the initial state and checks engine status, windmilling RPM, fuel flow and release of the plugin throttle and propeller overrides. The driver measures horizontal displacement and geometric height lost in a stable ten-second window. A point at 100 KIAS cannot establish the best speed or the entire glide envelope. End and reload that disposable flight after the test.

Use `engine_fault_card.py --port 8097 --out NEW_DIRECTORY` only at the end of a disposable session, from a paused, stable 6,000 ft HDG/ALT cruise near 2,500 RPM. It briefly requests a simulated coarse governor fault and clears it at the first response or abort threshold. It attempts to restore and verify the original fault and pause state. A lost API connection or interrupted process can prevent recovery. Keep the fault log and discard the aircraft's test state. The card omits sustained damage and overspeed scenarios.
## Engine-off glide in 1.18

The [handbook, Figure 3-1](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=72) specifies approximately 9:1 in still air with the propeller windmilling. The maximum-weight reference speed is 100 KIAS. The simulated airplane was clean at 3,150 lb and FS 146.87 in. The recorder confirmed combustion off, zero fuel flow, prop rotation, and release of propeller and throttle overrides. It used roughly ten seconds of stabilized motion per measurement.

X-Plane's local dataref catalog describes `sim/aircraft2/engine/engine_friction_ratio` as a multiplier for internal friction and pumping losses and identifies 1.0 as the Continental IO-550 baseline. The plugin uses 0.38 as a fitted loss coefficient only in flight when the engine has stopped firing, delivered flow is effectively zero, the starter is off and the engine still turns above 500 RPM. It restores the original value on exit from those conditions, pause, replay or disable. It yields to an outside change. The simulator determines propeller speed, thrust and flight path. The coefficient is a calibration of this simulator at one test condition. Measured IO-390 friction data remain unavailable.

| Run | Loss ratio | KIAS | Engine RPM | Geometric sink | Horizontal glide ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| 118b windmill | 1.000 | 99.76 | 1,754 | 1,531 ft/min | 7.03 |
| 118b friction71 | 0.709 | 99.76 | 1,912 | 1,446 ft/min | 7.47 |
| 118b friction30 | 0.300 | 99.59 | 2,000 | 1,162 ft/min | 9.38 |
| 118c release | 0.380 | 99.55 | 2,000 | 1,226 ft/min | **8.86** |

The first entry in `118b/glide` triggered the warning during a pitch transient and was rejected. The revised pilot uses instantaneous geometric vertical speed and a gradual descent entry. The recorder projects the velocity vector onto the horizontal plane and separately checks latitude and longitude displacement. Earlier `118b` scripts integrated the simulator's groundspeed field, which on this build tracked the full velocity magnitude in the descent. The ratios in this table have been recomputed from those original traces with the updated projection. The original logs remain unchanged.

The two temporary friction trials used `--windmill --friction VALUE` and verified restoration to 1.0. The final flight used the installed plugin with no test adjustment. This check at one speed cannot demonstrate a maximum or establish range, restart behavior, drag with the propeller stopped or performance at other loadings.

## Engine drag at flight idle (1.24)

The 0.38 above applies only to a dead engine. An idling one kept X-Plane's 1.0, so it held the propeller back harder than a dead one: 8.22:1 at 100 KIAS against 8.91:1 windmilling on the same build (`SR20FE_SQ2`). A power-off approach is flown at idle, so this is the case that matters.

X-Plane defines 1.0 as a Continental IO-550. The loss at a given engine speed goes with displacement, so at idle the plugin uses **390/552 = 0.707**. This is an estimate from engine size: no idle glide ratio or idle drag figure for this aircraft was found. A steady 100 KIAS descent was flown through six power lever settings at each ratio (`SR20FE_SQ3`, shaft power in kW, negative when the airflow drives the engine):

| Lever | Ratio 1.0 | 0.85 | 0.707 |
| ---: | ---: | ---: | ---: |
| 0 | −23.7 | −21.0 | −16.4 |
| 3% | −21.3 | −17.4 | −12.6 |
| 6% | −18.8 | −14.3 | −9.3 |
| 10% | −14.9 | −9.9 | −4.7 |
| 15% | −9.5 | −4.1 | 1.7 |
| 25% | 5.8 | 12.8 | 19.6 |

For comparison, the dead engine absorbed 18.9 kW at 2,000 rpm. The ratio returns to 1.0 between 10% and 40% lever, wide enough that opening the throttle always adds power, and comes in between advance ratios of 0.40 and 0.60, so ground idle, taxi and the run-up keep the simulator's own loss. `windmill_loss` publishes the ratio in force. The model is `losses.rs`.

## Glide by flap setting and acceptance (1.24)

`glide.py --kias K --flaps 0|50|100 --window 15|20 [--windmill]` holds the stated speed by pitch with the engine at idle (or windmilling) and scores a stable window of the given length. Reference points: POH Figure 3-1, about 9:1 windmilling at 100 KIAS clean (3,150 lb); the emergency and normal approach speeds 89 KIAS clean, 84 KIAS at 50% and 78 KIAS at full flaps (POH 3 and 4) for the idle points, which have no handbook ratio.

Acceptance (finding 30): the **windmilling glide at 100 KIAS within ±10% of 9:1** (8.1 to 9.9). The idle points are characterisation, checked for consistency: idle must not glide worse than windmilling at the same speed and flaps, and each flap step must lower the ratio (more drag), by roughly what the landing tables' 50 ft to touchdown air distances imply.

Results at 3,150 lb and about 5,200 to 5,400 ft. The first windmilling row and the rows marked "before" are from `SR20FE_SQ2`, the others from `SR20FE_SQ4` after the idle drag correction:

| Card | KIAS | Flaps | Engine | Glide ratio | Sink, fpm | Propeller rpm | Shaft power, kW |
|---|---|---|---|---|---|---|---|
| r-air-gl-wm-f0-100 | 99.9 | 0 | windmilling | **8.91** | 1,222 | 2,000 | −18.9 |
| r-air-gl-idle-f0-100, before | 99.9 | 0 | idle | 8.22 | 1,319 | 2,100 | −23.7 |
| r-air-gl-idle-f0-89, before | 88.9 | 0 | idle | 8.88 | 1,076 | 1,860 | −14.8 |
| r-air-gl-idle-f50-84, before | 84.3 | 50% | idle | 8.35 | 1,109 | 1,820 | −13.5 |
| gl-idle-100 | 99.9 | 0 | idle | **9.00** | 1,209 | 2,250 | −16.3 |
| gl-idle-89 | 88.9 | 0 | idle | 9.59 | 997 | 1,994 | −9.5 |
| gl-idle-84-f50 | 84.4 | 50% | idle | 8.99 | 1,033 | 1,952 | −8.5 |
| gl-idle-78-f100 (`SR20FE_SQ6`) | 78.5 | 100% | idle | 8.21 | 1,042 | 1,821 | −5.9 |
| gl-wm-100 | 99.8 | 0 | windmilling | **8.91** | 1,221 | 2,000 | −18.9 |
| 92-gl-84-f50 (1.26, `SR20FE_FL3`) | 83.9 | 50% | idle | 8.81 | 1,045 | 1,934 | −8.2 |
| 93-gl-78-f100 (1.26) | 77.9 | 100% | idle | 8.18 | 1,037 | 1,806 | −5.6 |

The windmilling glide is 1% under the handbook's 9:1, a pass. Before the idle drag correction the idle point at the same speed failed the consistency rule by 8%: the idling engine absorbed 23.7 kW against 18.9 kW for the dead one. It now absorbs 16.3 kW and glides 1% better than the dead engine. Each flap step lowers the ratio, 9.59 clean, 8.99 at 50% and 8.21 at full flaps, each at its own approach speed. The smaller [flap lift of 1.26](airframe.md#flap-lift-126) makes the last two 8.81 and 8.18. The margin over the dead engine rests on an estimate and no handbook figure checks it.
