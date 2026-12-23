# SR20 G6 systems comparison

The [pilot evaluation build](rhino-1.38v.md) stays on 1.38V. Compare systems on a separate aircraft. Preserve the legacy X1000 font, key caps, colors and page frame. Use the SR20 equipment fit in the [G6 handbook](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=298) and the sequence in the [Perspective+ guide, section 3.4](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=128). This is a simulator study project.

The [latest AP verification](verification-1.39-ap.md) covers fuel
flow, ignition, restarts, probe response and saved engine state.

## What the reference trainer did

I compared both displays in Cirrus SR2X Trainer 20.81 with **SR20** selected. I used the trainer to check page navigation and display dependencies. Its flight model was unstable with the attached inputs. Displayed speeds, voltages, currents, fuel flow and engine output in this exercise are unsuitable for calibrating the aircraft. The trainer also showed optional anti-ice and oxygen fields that the SR20 in [Figure 3-20](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=130) omits. The simulated aircraft has neither installation.

| Action on the reference displays | Observation |
| --- | --- |
| Switch the MFD to Reversionary 1, or operate the PFD by itself | A four-cylinder strip appears on the left. Engine is key 1. |
| Press Engine | The strip stays in place. Engine (1) is selected. System (2), Back (11) and the alert key (12) are available. The middle keys have no labels. |
| Select System | Percent power, RPM and manifold pressure stay at the top. Fuel calculations, battery and alternator currents, three bus voltages and engine hours follow. With no destination the first fuel field shows dashes. There is no range row on this strip. |
| Select Engine from System | The ordinary engine strip returns. The Engine submenu remains visible. |
| Press Back from System | The ordinary engine strip and top-level keys return together. |
| Interrupt ENGN using Simulate Failures | Both ENGN checkboxes clear together. After settling, amber crosses replace live engine and electrical measurements. At 1.3 gal used, 54.7 gal remaining and 0.3 engine hours are still readable. Endurance and economy have dashes. The ordinary strip keeps gallons used. |
| Restore ENGN after more than two minutes | The indicated total starts again at 1.3 gal used. The unobserved interval is missing from this estimate. The physical fuel supply and the estimate can therefore disagree. |
| Remove GDC1 with both ENGN and GRS inputs checked | Percent power is unavailable. RPM, manifold pressure, flow, oil, cylinder readings, current and voltage remain. Power returns after restoring GDC1. This exercise does not resolve source selection with every possible redundant installation. |
| Acknowledge Message, then open Alerts | The rightmost key changes to Alerts. The list opens at lower right with room for three entries. The FMS knob moves the selection. Cleared entries dim while the list is open. |

### Fuel and loading

The MFD started on Initial Usable Fuel. The inner knob legend gives 1 gal per step and the outer 10. Full (2) gave 56 gal and Tabs (3) gave 26, with −30 shown as fuel added. Undo was on 10 and W&B on 11. Fuel (7) from W&B reopened the editor at 26 with a zero change. Selecting Full then showed 30 added.

With 2,100 lb basic empty weight, no occupants, zero taxi fuel and 1.0 gal used, the trainer showed 2,256 lb ramp, 2,250 lb current and 150 lb fuel on board at Tabs. Selecting Full raised ramp and current by 180 lb each. Fuel used and the two tank gauges stayed unchanged. These are arithmetic checks with the trainer's example empty weight. The Field aircraft uses its own weight and moment.

The comparison used the trainer's own controls. Both displays were returned to the prior airframe. The 39 saved configuration and nonvolatile files matched their pre-test checksums after restoration. No trainer code, assets, flight data or display captures are part of the aircraft.

### Second fuel and loading comparison

With the engine running and 0.2 gal counted, selecting Tabs and then Undo restored 56 gal with zero added. The editor stayed open. After a second Tabs selection and W&B review, Confirm returned to NAV. ENGINE then showed 0.3 gal used, 25.7 gal remaining and 2 h 34 min at 10.0 gal/h. Reopening Fuel from ENGINE showed 26 gal initial with zero added. Confirm returned to NAV from this entry path as well.

The first press of FMS selected **Taxi Fuel**. The GCU accepted 9 lb and ENT selected **Fuel Reserves**. Entering 63 lb and ENT selected **Pilot**. Entering 185 lb and ENT selected **Copilot**. At 0.5 gal used the trainer's 2,100 lb example showed 2,285 lb zero fuel, 2,441 lb ramp, 2,432 lb takeoff and 2,438 lb current. It displayed a station of 141.2 in and 17.1% MAC. The [aircraft handbook, section 6](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=193) gives 133.1 in for the leading edge of the mean aerodynamic chord and 47.7 in for its length. Use the unrounded station for this calculation.

On both reversionary displays a GPS1 interruption produced Message. Selecting Message on the MFD acknowledged the indication on both displays. This exercise did not establish the text of every fault in the trainer. The [Perspective+ guide, Appendix A](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=520) describes four levels, including a message advisory without an upper CAS annunciation. The trainer was restored and all 39 original files were verified again.

## Systems trials

### Display backup

A comparison on 1.38U showed why testing the displayed labels alone was insufficient. On either reversionary display the native Engine key covered the attitude indicator with a six-cylinder page, System was unavailable and the key corresponding to Back reset fuel. The initial register went from 28 to 56 gal with no corresponding physical refuel.

In 1.39A the same ground sequence recorded 134 observations and 17 captures. Engine and System used independent PFD and MFD menus. Key 11 returned to the root row. All 16 presses of blank keys were inert. The initial register stayed at 28 gal and tank burn agreed with the native counter to within 0.00001 kg. During GEA loss indicated used and remaining held at 0.0569 and 27.9431 gal, then resumed without counting the 0.0040 gal burned during the loss. One healthy air data source kept power available. With both sources failed, power was unavailable while manifold pressure and oil pressure stayed live. A single surviving MFD supported acknowledgement and list scrolling. Both display overrides were observed again after startup.

These checks exercise this simulator and the installed equipment. No handling parameters are changed for these systems trials.

### Fuel and loading

The 1.39B W&B ground card checked the normal graph, zoom, field editing and cancellation against independent row moments. With 2,835 lb ramp weight, changing the taxi entry from 9 to 12 lb moved takeoff weight from 2,826 to 2,823 lb. The GCU accepted 63 lb of reserves as 10.5 US gal. ENT advanced to Pilot and entry of 185 lb advanced to Copilot. An oversized baggage entry was canceled. Undo restored the original load and plan. The display retains the aircraft's 2,184 lb empty weight and 141.68 in station.

The first fuel run stopped before the last ENT because brake application fell below the stationary test's 98% guard. A fresh idle run passed all 16 checkpoints without changing that guard. The aircraft began at 28 gal. Tabs showed 26 initial and −2 added. Undo stayed on the editor at 28. In W&B, Fuel reopened at the pending 26 with zero added. Full then showed +30 and Undo restored 26. At confirmation the indicated 0.05755 gal used plus 25.94245 remaining accounted for 26 gal. Both Confirm and ENT returned to NAV. The simulator measured 0.049892 kg tank burn against 0.049907 kg counted. Only the original initial register needed to be restored. The backup display regression passed again.

The first GPS interruption test on 1.39C exposed a timing assumption in the test. When ALT 2 reached its low-current delay during the transponder failure, the first acknowledgement took the [higher-priority caution](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=36). Message was still pending. The test now accounts for that specific priority transition and requires separate acknowledgement and close actions.

### Messages, route and ground checks on 1.39C

The repeated message card passed 74 observations with 11 captures, including the transponder and alternator priority change. Loss of each GPS, GIA and COM and of the transponder was introduced and restored. The alerts key acknowledged the pending message on both displays. Each combined display kept its own list position. With one list open a cleared message dimmed. Closing the last list removed the cleared entries. The chime counter stayed unchanged during the message checks. The [failure mapping](../../tools/sr20g6/cas.md) is a simulation choice where the trainer supplied no specific message text.

The separate backup card passed all 134 observations again. The CAS, cold and running electrical cards also passed. With both alternators operating, MAIN 1, MAIN 2 and ESS read about 27.66, 28.64 and 27.90 V. With only ALT 2 producing power, BAT 1 supplied about 6.9 A. With both alternators off the three buses read 25.09, 24.36 and 24.80 V and both batteries discharged. Restoring both alternators returned both batteries to charge. These are model responses at the test load.

The first cruise attempt stopped at the altitude guard. The harness had carried a 790 ft starting correction from a different location into the destination test. Removing that correction for this route gave a 6,001 ft mean pressure altitude at 2,500 RPM, 22.32 inHg and 11.02 GPH. The KLAX direct-to test passed 13 checkpoints. The first System prediction was 14.576 gal at destination versus an independent 14.578. Each receiver alone supported the prediction. With both lost, System suppressed destination fuel, economy and range. W&B withheld landing estimates and kept the 336 lb stress-test reserve. Predictions returned with the receiver. This is a check of the active direct leg. It does not establish fuel planning through a procedure or a hold.

The test loader put 36 gal into the tanks after engine-running initialization at 28 gal. W&B correctly reported 48 lb less than the aircraft. No change of initial register follows from changing the physical load on a running aircraft. A separate check below reconciles the two through the display.

The [graph check](../../tools/sr20g6/wb_pixels.py) covered the ordinary, enlarged, edited, overloaded, destination and insufficient reserve displays. All 390 samples found the expected color within 0.83 pixel of the calculated point. This measures coverage at those samples only.

The normal ground checklist passed from cold start through warmup, run-up and shutdown at Caldwell. In the separate pressure diagnostics the stopped EIS read 29.731 inHg against 29.731 ambient and 28.737 on the simulator's raw manifold channel. A transducer fault flagged the EIS reading. Repair restored ambient. At 727 RPM the display followed the running manifold reading of 9.231 inHg. After shutdown it again returned to ambient. No pressure value was written into the engine.

The cruise lean sweep gave four distinct peak temperatures from 1,405 to 1,433 °F. All four maxima occurred at the same sample, 10.76 GPH. The four cyan marks appeared and no unique first or last cylinder could be identified. The [detector](../../crates/sr20g6-core/src/eis/mod.rs) deliberately leaves out the order and delta in a tie.

### Fault isolation and W&B on 1.39D

The fuel editor used to retain a pending Tabs quantity even when the transducer fault canceled the write. Entering W&B with the fault already active could instead initialize a later fuel edit at zero. Both paths now keep the confirmed initial register. A flow failure discards the fuel proposal and keeps the load rows. A common GEA failure closes the editor. A blank ASSIST key leaves DCLTR unchanged.

The first [editor check](../../tools/sr20g6/sensor_card.py) expected a fractional weight after a knob detent. The imported 210.42 lb showed 210 and the next detent produced 211. The corrected check passed all 31 observations, including the proposed 26 gal, the 211 lb pilot still present during loss and recovery, and 28 initial with zero added upon reopening. Tank burn was 0.052990 kg against 0.052979 kg counted.

The [destination exercise](../../tools/sr20g6/wb_destination.py) ran again with `--systems --match-load`. All 17 observations passed. A reading of 2,550.42 lb with a 28 gal initial entry corresponded to 2,598.42 lb of actual aircraft mass. Tabs followed by an outer knob detent proposed 36. After confirmation W&B reported 2,597.9983 lb against 2,597.9981 lb measured. The difference between the two aircraft readings is fuel burn during the exercise. The plugin changed no tank or station mass. The first subsequent System estimate was 22.5764 gal against an independent 22.5776. Each GPS alone continued the estimate. With both unavailable it disappeared.

### What the actual instrument showed

A failed tachometer sent the cockpit RPM indication to zero while the shaft kept rotating. The first instrument test stopped on the idle check. It now requires a verified tachometer fault before applying the same limits to measured shaft rotation. The rerun passed 45 telemetry checkpoints for 17 combinations of faults. One display defect survived those checks.

In the 1.39D RPM failure capture, oil pressure read 51.73 psi in the plugin with a healthy transducer. An amber X covered the oil pressure dial and its numbers. The pressure was being marked invalid whenever the caution band could not be evaluated. The [handbook instrument markings, footnote b](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=35) condition the low caution on RPM. With RPM unavailable, 1.39E displays that pressure in white, inhibits the low caution and keeps both independent warnings. This is an implementation choice for missing RPM. The trainer exercise did not demonstrate this particular failure.

The instrument card passed again on 1.39E. At loss of RPM the modeled oil pressure was 51.74 psi, the pressure alert level was zero and only the tachometer and power dials were flagged. The independent [pixel check](../../tools/sr20g6/sensor_pixels.py) checks both strokes of each cross on the captured MFD, including the numeric readouts and the red tank flags. It failed on the D capture and passed all 364 locations across 13 E captures. Each capture was checked against its recorded digest. This tests location and color, without attempting to read the digits.

### Lean Assist on 1.39E

The old detector recorded a first cylinder as soon as a temperature had stayed low long enough. Another cylinder could have reached its high earlier but cooled more slowly. Its later confirmation could not update the first indication. The final result could even give the same cylinder both labels in a synthetic four-cylinder trace. The revised detector evaluates the times of all confirmed peaks after each new confirmation. The delta follows the resolved first cylinder. A tie suppresses just that label. A unique Last now has room below the bars even when the first peak was tied.

The [offline reader](../../tools/sr20g6/reference_lean.py) inspected 14,262,712 distinct usable seconds in 5,135 files across three recorders. It kept uninterrupted warm, near-level windows with RPM variation no greater than 50, manifold pressure variation no greater than 0.7 inHg, and flow falling at least 0.75 GPH. All four temperatures had to rise and fall at least 6 °F relative to their endpoint averages. The reader uses a three-sample mean only to select an interior high. It supplies the measured one-second data to the [Rust detector](../../crates/sr20g6-core/examples/lean.rs). The clock starts on the first sample. A simulated lever enables the mixture gate because the files contain no mixture position.

| Window, s | Samples of qualifying files | First-marker errors on D | First-marker errors on E | Tied first on E | Tied last on E |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 31 | 6 | 0 | 13 | 12 |
| 60 | 33 | 7 | 0 | 11 | 16 |
| 100 | 32 | 13 | 0 | 10 | 13 |

For each duration there is at most one window per file. Durations can include the same flight. A preliminary 100-second count of 33 fell to 32 when an exact 0.45 GPH reversal was excluded consistently despite decimal rounding. Each error compares the final indication with the detector's own times of highest temperature, including ties. All 96 final windows resolved four peaks. All last indications agreed with their timestamps. These results verify ordering and ambiguity handling. They do not establish the avionics manufacturer's detection thresholds, real injector spread or a fixed cylinder sequence. No aircraft recordings ship with the plugin.

### Reversionary key routing on 1.39E

The 1.39D pictures showed the PFD submenu still present after 15 seconds and after pressing CLR. The plugin had mistaken CLR for Back. Back from Wind or Alt Unit returned one level, where the first softkey was SYN VIS. Selecting Inset Off or finishing a four-digit transponder entry returned straight to the root, where the first softkey was ENGINE. Both screens retained their native PFD menus while DISPLAY BACKUP was toggled. Tracking only whether a submenu was open missed these distinctions.

The plugin now follows the native menu on each display separately. The native PFD row survives a role change. A custom Engine or System menu closes when its screen leaves backup. The viewer checks keys 1 through 11 using the actual popup labels. The rightmost key is tested separately for alerts, since a caution can appear at any time.

| [Backup card](../../tools/sr20g6/backup_card.py) on E | Observations | Captures | Label comparisons |
| --- | ---: | ---: | ---: |
| Ordinary menus, 15-second wait and CLR | 146 | 48 | 46 |
| Nested Wind, Alt Unit, Syn Vis and Code | 71 | 62 | 46 |
| Moving between normal and backup | 45 | 27 | 16 |
| Code timeout and Inset Off | 112 | 24 | 10 |
| Simulated code entry | 26 | 20 | 8 |

All 126 label comparisons passed. Each compares a pair of expected matching or distinct strips in the 1296 × 759 English popup. It does not identify labels by OCR. The simulated transponder began and ended at 1200 in ALT. No IDENT or mode command was sent. The fuel register stayed unchanged and counter growth agreed with tank burn. Other software versions, direct third-party key injections and localized menus have not been verified.

### Cruise acquisition, Lean Assist and native guidance on 1.39E

On the first attempt the initial unpause returned with the simulation clock, heading and IAS still at zero. HDG engaged against the wrong heading and the bank reached 20.41° at 4.68 seconds. The [route test](../../tools/sr20g6/trial.py) now waits for advancing simulation time, airspeed and engine speed before syncing HDG, then checks the heading error. The bank limit stays at 20°. On the repeat it synchronized at 0.159 seconds with 0.043° error. The result was 143.70 KTAS against the 144.06 KTAS target at 6,000 feet.

The [lean check](../../tools/sr20g6/lean_check.py) used 51 samples in the same flight. All four peaks were confirmed, then temperatures fell 29.1 to 29.6 °F below their peaks. The first and last indices both read zero for a tie. Restoring the mixture and leaving Lean Assist cleared the peak count. This verifies a tied case in flight. Distinct peaks were checked by replay.

The [flight guidance check](../../tools/sr20g6/afcs_card.py) captured VS, ALT, GPS tracking, CDI selection and both disconnect commands, then recovered in HDG/ALT. It sampled GPS already captured, without an intervening armed sample. Both receiver failures registered. The native route, TO flag and distance remained available. The PFD showed amber DR beside the HSI and amber distance and bearing. The MFD showed DR near the aircraft, with amber groundspeed, track and ETE. The indications cleared after repair. The plugin suppressed ground range and economy and kept about 2.50 h endurance. No guidance, CDI or GPS override was used.

The [flight instrument description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=111) describes removing the CDI in DR, while the [flight management chapter](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292) describes retaining an amber deviation bar. The simulator showed the latter. These observations apply to this enroute leg. They do not establish terminal, approach or integrity-monitoring behavior. The simulator's autopilot dead-reckoning dataref describes VOR passage, so it cannot confirm GPS dead reckoning.

### Independent ADAHRS paths on 1.39F

The [SR20 systems description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=299) puts the first GSU 75 on ESS BUS 1 and the optional second on MAIN BUS 2. Each unit contains an ADC and an AHRS. The trial models both. The [Garmin sensor menu](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=112) allows independent selection. The legacy X1000 places these choices under SENSOR on the top row.

In E, selecting ADC2 and AHRS2 restored airspeed, altitude and attitude with both breakers open. Only the primary failure flags were connected to the electrical simulation. F connects four separate native failures. If only one distribution bus is live, the lost unit cannot be selected as a healthy source. All four requests release at total shutdown. The plugin leaves instructor-set failures and schedules alone.

The [stationary test](../../tools/sr20g6/adahrs_card.py) exercised both pull orders, each individual native failure, combined and overlapping faults, and mixed source selection. F passed 50 observations. The independent [picture check](../../tools/sr20g6/adahrs_pixels.py) counted 24 discrepancies across six of 33 E captures. On F it passed all 280 checks across 35 captures, including the two additional mixed selections. It compares the four key highlights and the airspeed, altitude, vertical speed and attitude failure panels. It does not judge heading alignment time or confirm automatic switching. Selecting a valid channel was manual in the X1000. Standby pitch, bank, airspeed and altitude have separate failure inputs. The heading ribbon uses the primary avionics.

The [breaker drill](../../tools/sr20g6/breaker_card.py) passed all 47 pulls and resets with the engine off. ADAHRS 1 changed the primary flags alone. ADAHRS 2 changed the two secondary flags alone. With both standby feeds off, the MD302 entered ground countdown, stayed on after Keep On, exhausted its deliberately shortened battery and started again on aircraft power. The repeat passed all seven close-up comparisons, including a separate instrument failure and repair. The roughly 57 seconds between Keep On and the dark display reflects the one-minute test input and sampling interval. It is not a rated reserve time.

The [power-source card](../../tools/sr20g6/electrical_card.py) also checked the effect of interrupting an upstream supply. On BAT 2 alone, 24.80 V remained on the essential bus. The first ADAHRS drew 0.421 A and the second drew zero. With the first essential feed interrupted, BAT 2 off and BAT 1 supplying the main buses, only the second unit drew current (0.427 A). All 20 observations passed with no interruption of the electrical solver.

### Receiver faults and dead reckoning on 1.39G

On the SR20 in the installed Perspective+ trainer, removing GPS 1 alone left a magenta en route HSI. Removing both gave amber DR, GPS LOI and TAWS N/A. Restoring GPS 1 cleared DR before GPS 2 was available. This was a qualitative check on the PFD in reversion. The other trainer window had stalled on startup and the trainer was in an unusual attitude. These observations do not establish a detection delay, satellite integrity threshold, terrain logic or autopilot response. After shutdown the 39 saved files matched their original digests.

On the 1.39F KLAX leg, a native primary GPS failure put **both** X1000 screens in DR. The navigator kept the active leg, TO indication and changing distance. Field still used them for fuel calculations because GPS 2 had power. Switching the HSI to the simulator's second GPS selected a different course with no usable distance. The separate [path test](../../tools/sr20g6/afcs_card.py) also found that interrupting GIA 1 alone could show DR on the PFD while the MFD retained its ordinary guidance colors. A GIA interruption affects more equipment than a GPS receiver failure.

In G the two receiver practice commands affect the model's sources independently. One surviving receiver keeps the native shared GPS solution. The last path dropping out requests the native failure only if the selector is free. The plugin never writes a route, selects a CDI source or clears another operator's scheduled failure. Pilot load entries, fuel counters and endurance survive loss of position. The calculator checks the [receiver paths](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=36) separately from the known status of the native solution.

| Offshore test at 6,000 ft | Receiver mask | Estimate mask | DR on both screens | Range and economy |
| --- | ---: | ---: | --- | --- |
| Both available | 3 | 3 | No | Present |
| GPS 1 practice fault | 2 | 2 | No | Present |
| GPS 2 practice fault | 1 | 1 | No | Present |
| Both practice faults | 0 | 0 | Yes | Blank |
| Native primary failure alone | 2 | 0 | Yes | Blank |
| Restored | 3 | 3 | No | Present |

The [popup reader](../../tools/sr20g6/gps_pixels.py) passed 20 checks in two independent runs, 208 samples for the practice controls and 207 for the native failures. Each run produced 12 images including the Guidance tab and ENGINE page. During dual loss the first run retained 2.50 h endurance. The native GPS mode and servos stayed engaged in this test. The simulator owns those modes. The [Garmin description of DR](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292) distinguishes en route or oceanic operation from other phases. This test covers only the en route example.

The [loading and destination card](../../tools/sr20g6/wb_destination.py) passed with 25 images. The sheet retained its 336 lb test reserve through dual loss and native primary loss. The restored 1.19 h estimate and 14.56 gal arrival forecast returned with just the second practice receiver operating. In reversion the independently calculated fuel at destination agreed within 0.005 gal. The test also repeated the 28 to 36 gal initial fuel correction. The displayed weight difference fell from 48.019 lb to less than 0.001 lb without resetting fuel used. The 74-observation backup message sequence passed.

The [native selector check](../../tools/sr20g6/reversion_card.py) on G found that neither generic instrument reversion command moved the X1000 source highlight, including during a fault. SENSOR softkeys did. In display backup each GDU remembered a separate selection. The PFD still highlighted ADC2 and AHRS2 after selecting ADC2 and AHRS1 on the MFD.

### Sensor selection and failure indications on 1.39H

On a further SR20 trainer run, taking GRS1 offline left the horizon and heading available with **USING AHRS2** above the bank scale. Airspeed, altitude and percent power were flagged. With both GRS inputs removed the attitude display failed. Restoring GRS1 first brought back the tapes and power, with AHRS2 still selected and flagged. Restoring GRS2 then cleared that fault. The trainer did not reproduce automatic selection on every later interruption. These observations establish a possible transfer and independent ADC selection. They do not establish all trigger conditions or alignment times.

In the trial, a manual **SENSOR** selection now determines which ADC supplies percent power and temperature-dependent estimates. The normal MFD follows the pilot selection. In backup, the two combined displays can use different sources. On the [35-image exercise](../../tools/sr20g6/adahrs_card.py), the [native instrument checks](../../tools/sr20g6/adahrs_pixels.py) passed 280 comparisons. Combining those with the 28 images from the [key exercise](../../tools/sr20g6/reversion_card.py), the [source reader](../../tools/sr20g6/sensor_labels.py) with `--early` passed 504 checks of comparator labels, selected source legends and highlighted native keys.

With ADC2 on the pilot side and ADC1 on the other side, a failure of ADC1 crossed out percent power on the MFD only. A failure of ADC2 reversed that result. Both the power arc and the digital field were checked in all four captures. Read `eis_power_pct` as the pilot value. Each backup display renders its own value.

The next card stopped before injecting any faults. The brake request after both drills had fallen to 0.944, below the parked minimum of 0.98. A new idle session passed the [ENGINE check](../../tools/sr20g6/sensor_pixels.py) with 53 crossed and 423 live fields over 17 images. The backup and message exercises passed with 133 and 71 observations. The cruise point measured 143.71 KTAS against 144.09 expected, then ten receiver checks passed on the two screens.

Image review also found that the first IAS and ALT comparator positions hid part of the failure lettering. The PFD showed plausible OAT and ISA numbers through loss of the selected ADC. These displays are specifically called out in the [SR20 POH, 3-30](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=86). Treat this trial as diagnostic.

### Primary loss, manual recovery and source memory on 1.39I

The [automatic transfer card](../../tools/sr20g6/automatic_card.py) passed with 209 observations and 21 images. It waits for both units to align. A primary breaker pull on the top PFD row produced exactly one AHRS2 request. The native highlight showed ADC1 and AHRS2. The horizon and heading were present. Airspeed, altitude, vertical speed, power, OAT and ISA were flagged. Losing both units removed attitude. AHRS2 stayed selected through repair. The script also covered an interruption inside SENSOR, manual override, secondary loss first, failed temperature probes on each side and return to both primaries. The transponder code and mode, CDI source, barometer and servo state stayed unchanged.

With the manual source and reversion cards, [sensor_labels.py](../../tools/sr20g6/sensor_labels.py) checked 84 captures and 988 field groups without a discrepancy. The manual selection card also passed 280 native tape, attitude and highlight checks. IAS and ALT now sit just inside the tapes, clear of the native failure lettering. The normal pilot temperature boxes follow the selected input. On the two receiver exercises the PFD showed GPS LOI to the lower left of the HSI while the solution was lost. INTEG OK appeared during the five-second recovery and cleared. [GPS checks](../../tools/sr20g6/gps_pixels.py) passed for 22 display captures including the two recoveries.

The [additional interruption probe](../../tools/sr20g6/sensor_memory.py) found five source discrepancies in ten pictures. X1000 kept ADC2 and AHRS2 across a temporary Field disable, but the plugin returned to both primaries. It also missed selection of ADC1 while the custom instruments were off. Reloading the actual plugin binary is a separate case. Neither this probe nor the transfer test covers a third-party softkey interceptor.

### Coupled GPS loss in a turn

During a coupled offshore leg the native X1000 kept the GPS lateral mode when both practice receivers failed. The [Perspective+ AFCS guide](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412) calls for the default mode on the affected axis. [Roll Hold](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=418) distinguishes a failure reversion from deliberately selecting ROL in a bank.

On 1.39I the [manual command probe](../../tools/sr20g6/gps_roll.py) found the X-Plane wing leveler alone captured −10.81° and the aircraft settled at −10.53°. On a second run a single zero-degree write to the roll-hold reference after confirming ROL took the simulated bank from −10.93° to +0.50°. ALT, the selected altitude, the heading bug, the KLAX leg, the CDI and servo engagement were unchanged. A second interruption with HDG already selected left HDG active. These were interventions by the test harness.

### Restored source memory and automatic Roll Hold on 1.39J

The [source memory test](../../tools/sr20g6/sensor_memory.py) repeated the ten pictures from I with no discrepancies. Native selections persist through a temporary Field disable. Field still watches the native keys while disabled. If it loses track of the current menu, automatic transfer stays inhibited until a fresh display start or new flight. A plugin binary reload or third-party softkey interception can still invalidate source tracking.

The [message exercise](../../tools/sr20g6/backup_card.py) passed 83 observations. A native primary GPS failure now produces **GPS NAV LOST** as well as the receiver message when the shared solution is unavailable. The status window suppresses the stale destination readout. The [in-flight receiver checks](../../tools/sr20g6/gps_pixels.py) passed on 22 display images across a practice run and a native-fault run. A practice GPS 1 outage alone left GPS 2 supplying the route. The native GPS 1 failure alone caused DR on both displays. The hardware mask still reported GPS 2. Range and economy were unavailable in DR, with endurance retained.

Two [banked interruptions](../../tools/sr20g6/gps_roll.py) ran without the manual intervention used on I. Both were at 6,000 ft with a KLAX direct leg in en route sensitivity. GPS 1 failed first. GPS 2 then failed during the turn. Each loss caused a single transition to ROL. The normal green AP and ALT indications remained visible beside the flashing amber GPS label. After ten seconds the PFD showed green ROL.

| Run | Logged samples | Last bank before loss | First loss sample | Bank after about 15 s | Pressure altitude range |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 242 | −17.20° | −16.73° | +0.56° | 5,998.05–6,002.02 ft |
| Repeat | 218 | −17.35° | −17.13° | +0.57° | 5,997.54–6,001.91 ft |

Restoring reception retained ROL. Selecting HDG and losing both receivers again left HDG and ALT engaged. Neither run changed the heading bug, altitude preselect, leg or CDI. Tests cover this coupled en route case. Approach guidance, other lateral modes, prolonged dead reckoning and a separate flight director without servos need separate evidence.

The [destination and fuel run](../../tools/sr20g6/wb_destination.py) passed 25 captures. With the reserve deliberately set to 336 lb, the W&B forecast dropped out in native DR and on loss of both practice receivers. The reserve survived both interruptions. Correcting the fuel initialization from 28 to 36 gallons reduced the mass difference from 48.0003 to 0.0005 lb. This edits the estimate without changing either tank.

### Airborne sensor comparison on 1.39J

The [sensor flight test](../../tools/sr20g6/air_sensors.py) used fresh 6,000 ft HDG/ALT runs, with no attempts to fly a control axis or re-engage after a disconnect. Each row describes a different interruption. The standby instrument stayed powered. Sensor highlights were read from the native PFD keys.

| Interruption | What remained available | Native AP and director |
| --- | --- | --- |
| ADAHRS 1 breaker | Automatic AHRS2. ADC1 flagged. Choosing ADC2 restored the tapes, temperatures and power percentage. | Both disengaged |
| Only ADC1 | Primary attitude. ADC2 restored the air data. | HDG remained, ALT changed to PIT |
| Only AHRS1 | Primary air data. The attitude display recovered on manual AHRS2 selection. | Both disengaged |
| ADAHRS 2 breaker | Primary instruments | HDG and ALT held |
| ADAHRS 1 with both alternate sources already selected | Both instruments on source 2 | Both disengaged |

These five exercises recorded 768 observations and 33 images. Another run interrupted unit 1 and then unit 2. Attitude and both tapes failed as expected. Waiting for each gyro to spin up in sequence was too long without a pilot. The test exceeded its 28° bank guard during recovery. It reset both breakers and paused at 28.4°. This is an incomplete run. The next test closes both circuits before it waits for alignment and retains the original bank limit.

Two discrepancies were visible. Even when only the unused secondary ADC was lost, the healthy IAS and standby readings jumped from about 129.5 to 131.5 kt. The plugin surrendered all three airspeed gauges on any ADC failure. Also, the native AP label was amber on an automatic disconnect and vanished after about five seconds. [Garmin figures 7-29 and 7-30](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=435) distinguish a manual disconnect from an automatic warning that needs acknowledgement.

### Standby airspeed and disconnects on 1.39K

The [updated instrument logic](../../plugins/sr20g6-field/src/instruments/mod.rs) keeps the calibrated IAS on the remaining healthy instruments during a failed ADC. It leaves the failed side alone. An obstruction, ice, a conflicting override or an uncertain static source can still return the gauges to the simulator.

With a primary breaker failure, the change in standby IAS between the healthy and failed captures was −0.013 kt. With the secondary breaker open it was +0.013 kt. With only ADC1 failed it was +0.005 kt. Each test compared two nearby instants in the same stabilized flight. This measures short-term continuity. Absolute airspeed calibration requires a separate reference.

On loss of unit 1, both independent warning colors were still visible at about 10.0 and 11.5 seconds after the automatic disconnect. **AP DISC** cleared the warning without reconnecting the servos. During a separate failure of both units the test closed both breakers before waiting for alignment. The maximum bank was 24.66° with the same 28° stop limit used on J. Both attitude references and both air data sources were restored.

A manual AP disconnect showed an amber AP, followed by green FD. Two test errors affected the first attempts. The first color reader treated any green letters in the AP cell as AP. A fixed delay could also miss a flash phase while X-Plane saved an image. The [airborne check](../../tools/sr20g6/air_sensors.py) now distinguishes AP from FD by their letter shapes and requires both red and white frames after the native disconnect signal has ended. The muted tests count requests for audio continuation. They cannot establish the sound heard at the pilot seat.

Across seven completed cases the test retained 843 observations and 55 frames. A separate AHRS1 failure showed both warning colors at 7.94 and 9.45 seconds. With ADC2 and AHRS2 selected before losing unit 1 the pilot still had both tapes and attitude. The AP disconnected anyway. The two captures at 7.91 and 9.41 seconds showed the warning still flashing. The source selection keys, guidance settings and transponder were checked through restoration.

### Autopilot faults on 1.39K

The [power and servo card](../../tools/sr20g6/afcs_power.py) starts each case on a new 6,000 ft HDG/ALT flight. It checks the panel switch states and currents as well as servo, mode, warning and image readbacks. The setup checks stopped two early attempts for incorrect dataref names before any failure was introduced. A fresh set of observations used the corrected names.

| Action | During the interruption | After repair |
| --- | --- | --- |
| Open AP SERVOS | Servo current fell from 1.37 A to zero. The servos stopped. HDG and ALT remained. AP DISC cleared the warning, leaving green FD. The native selector still requested AP. | The servos engaged again without a press of AP. |
| Open KEYPADS / AP CTRL | Current fell from 0.24 A to zero. The controller, flight director and servos went off. | The director and servos stayed off. |
| Fail the roll servo | The AP and HDG/ALT stayed green as bank drifted from 0.03° to 5.10°. | The AP remained engaged. |
| Fail the pitch servo | AP, HDG and ALT all remained green. | The AP remained engaged. |
| Press the AP key | The AP disengaged. Amber AP changed to green FD. | The servos remained off. |

The [native command comparison](../../tools/sr20g6/servo_interlock.py) started two further flights. With AP SERVOS open, `servos_off_any` left the selector at 2 and the AP came back on when the breaker closed. From that same selector position the pilot command `fdir_servos_down_one` changed 2 to 1. The AP stayed off during repair. HDG and ALT remained on the director. The automatic warning remained until AP DISC.

These observations isolate two separate problems. The host could retain the demand after losing power and it could leave an inoperative axis coupled. [Garmin table 7-6](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437) also calls for the failed component to be identified separately. None of the four equipment faults produced its own label on K.

### Trim, power restoration and standby airspeed on 1.39L

On K a left trim command moved roll trim by −0.0164 with AP still engaged. Electric pitch trim already produced the native manual disconnect. In the L [trim test](../../tools/sr20g6/afcs_trim.py) both roll directions released the pilot AP. Both cases retained the red and white warning until the grip switch was pressed. Both pitch directions gave amber AP followed by green FD. The four cases retained HDG and ALT. These are simulated commands. The test restored the changed trim channel with X-Plane paused.

The [axis and breaker tests](../../tools/sr20g6/afcs_power.py) confirmed the distinction between lost servo power and a controller shutdown. Two AP SERVOS tests reversed the order of repair and acknowledgement. Both left the servos off. With repair first, the AP warning continued until AP DISC even though the equipment label had cleared. Both axis failures now disconnected the AP and displayed ROLL or PTCH. A pitch trim interruption showed PTRM with the AP still engaged. A panel AP press left the director on with no automatic warning.

KEYPADS / AP CTRL also shut down the director. All five pictures showed the expected result, but the release counter check failed. When controller power went away the simulator could still report an AP selection for one more frame. The updated interlock leaves that shutdown to the host. This test remains a failure on L.

The [static-source comparison](../../tools/sr20g6/sensor_split.py) on K showed a 2 kt jump on healthy instruments during a secondary static error. The native calibrated speed on the affected channel still carried the pressure error. L applied the airspeed correction to that channel independently. The same test recorded 145 samples and seven images. The pilot and standby both went from 129.493 to 129.498 kt. The second instrument read 117.28 kt and 5,120 ft against 6,000 ft on the pilot side. IAS and ALT appeared in amber, then cleared. The warm check also included a stuck secondary ASI and a stuck secondary altimeter in level flight.

### Parked observations on 1.39L

The [parked switch and fault test](../../tools/sr20g6/afcs_ground.py) found four overlapping samples for each direction of pitch trim with AP DISC held. There was no change in trim. The combined MFD showed PTCH, ROLL, PTRM and AFCS in succession as faults were added and then revealed the lower priority labels in reverse order as they cleared.

In a separate servo power cycle there were no PFT indications and no simultaneous illumination of all ten controller lamps across the five pictures and 127 observations before shutdown. The [SR20 supplement, section 4](https://www.manualzz.com/doc/24576729/cirrus-sr20-g6-airplane-pilot-s-operating-handbook) calls for the test and two seconds of controller lights.

With a failed stall detector and the breaker closed, the [detector test](../../tools/sr20g6/stall_detector.py) saw only PARK BRAKE. Opening the breaker produced STALL WARN FAIL. Closing the breaker removed the caution although the native fault still read 6. A compiled test also showed that an old high signal could produce red STALL with the detector inoperative. The [aircraft handbook, 7-66](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=292) treats loss of the detector itself as a failure.

### Self-test and stall detector on 1.39M

The [SR20 GFC 700 supplement](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=13) and SR20 AMM 22-10 (16 Jan 2020), pages 7–8 and 28, describe the power-up check. M adds the AFCS and PFT indications, monitors the interrupt switch and drives the ten existing controller lamps for two seconds. It never commands a servo sweep. The [avionics guide](../../tools/sr20g6/avionics.md#afcs-power-up-in-the-139-trial) lists the assumptions and input guards.

The simulator captured three independent starts. Times below are spans of sampled outputs. A span can be shorter than the interval between switching on and off.

| Start | Observations | Pictures | Last white PFT age | Span with ten lamps on |
| --- | ---: | ---: | ---: | ---: |
| [Servo power cycle](../../tools/sr20g6/pft_card.py), pilot display | 155 | 5 | 11.93 s | 1.97 s |
| Interrupted test and retry, combined MFD | 252 | 8 | 11.97 s on retry | 1.84 s |
| [Cold and dark](../../tools/sr20g6/pft_power.py), pilot display | 465 | 3 | 11.94 s | 1.95 s |

The first warm test exposed a reader error. Antialiasing turned the fine black strokes gray. The revised reader checks the surrounding field and contrast in each letter position. It recognized the earlier image and passed on a fresh run. On the combined MFD, AP DISC interrupted the white PFT and the red PFT persisted for more than 14 seconds after release. Cycling AP SERVOS allowed a successful retry. In the cold run the engine remained stopped. BAT 2 alone produced 24.79 V on ESS, zero on MAIN 1 and no controller power. Both batteries with avionics off left the test inactive. The red AFCS, white PFT and subsequent clear state were visible with avionics on. Both buses returned below 1 V on shutdown.

The [stall detector check](../../tools/sr20g6/stall_detector.py) now keeps STALL WARN FAIL while the external detector fault is active even with a powered breaker. The caution cleared after repair. A separate breaker-only interruption and recovery also passed. A failed detector blocks the use of a stale warning signal in both CAS and the AP disconnect monitor.

### Pilot AP and comparison checks on 1.39M

All eight [airborne fault and switch checks](../../tools/sr20g6/afcs_power.py) passed. These included both orders of repair and acknowledgement for AP SERVOS and KEYPADS / AP CTRL. M no longer counts a controller shutdown as a refused release. Neither order caused automatic re-engagement. Pitch and roll servo failures left HDG and ALT on the director. The pitch trim failure left the AP on. The panel AP key gave a manual disconnect. The [four simulated trim directions](../../tools/sr20g6/afcs_trim.py) produced the same distinction as L. The parked pitch trim interrupt and the MFD fault-priority sequence passed.

The [secondary static test](../../tools/sr20g6/sensor_split.py) on M left the pilot and standby at 129.49 kt while the other instrument showed 117.24 kt. The two altitudes differed by 882 ft. The amber IAS and ALT comparison labels appeared and then cleared. These checks used 144 observations and seven frames.

All simulator runs here used disabled sound and joystick input. The log distinguishes alert requests from audio playback. These runs do not verify the sound or control forces.

### Parked AP and flight director baseline on 1.39M

Two [parked checks](../../tools/sr20g6/afcs_parked.py) reproduced a retained AP selection. The first opened AP SERVOS and both GIA breakers. The second opened AP SERVOS alone. In both cases, the servos dropped out but the selector stayed at AP, the persistent warning was absent and the servos re-engaged on power restoration during the new self-test. These checks cover a separate ground path from the successful airborne tests above. An earlier attempt exceeded the manual trim restoration limit. The repeat allowed restoration of measured, bounded AP autotrim only after isolating and pausing the parked aircraft.

On M the [flight director](../../tools/sr20g6/afcs_director.py) selected VS at zero and ALT at 180 ft for a 177.5 ft indication. FLC synchronized at 62 kt on the ground. The [reference test](../../tools/sr20g6/afcs_limits.py) used the actual NOSE keys after seeding each reference. All six outward requests exceeded the [Perspective+ stops](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=413) by one step. All twelve inward and midrange changes had the expected direction and size.

Both [airborne TO/GA selections](../../tools/sr20g6/afcs_goaround.py) reached a 7° pitch command. The coupled entry dropped the AP. The test now records a longer transition so the last 0.75 s measures the settled bars. An idle-power [HDG/ALT deceleration](../../tools/sr20g6/afcs_stall.py) left the native AP uncoupled 0.055 s after the stall warning at 72.36 kt. The red AP and STALL indications were visible. This is a record of X-Plane's release behavior. The equipped SR20 supplement 11934-S57, section 7, describes coupled go-around and underspeed protection.

The [short setup](../../tools/sr20g6/systems_entry.py) is restricted to systems comparisons. Three paired KEYPADS, roll and trim checks took a median 14.82 s to set up, down from 78.10 s with the full cruise setup. All three checks passed. The 5.27× ratio excludes launch and the tests themselves. The full performance setup is unchanged.

### Coupled go-around and parked checks on 1.39N

The trial models the optional non-ice installation in [SR20 supplement 11934-S57, revision 2, pp. 22 and 28–29](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=28). Its coupled go-around keeps an already engaged AP connected. This is a different exercise from the manual balked landing in section 4 of the base handbook. The systems aircraft changes two native settings relative to the pilot copy. It retains the servos on TO/GA and selects the discrete stall warning input for ESP. Neither change establishes that the simulator provides all the functions in the supplement.

Two [parked tests](../../tools/sr20g6/afcs_parked.py) opened AP SERVOS alone and in the three-breaker group. Both dropped the selector from AP to FD. The AFCS equipment indication remained only with the controller still powered. The disconnect warning cleared on acknowledgement. Neither repair caused a restart of the AP, including an attempted selection during self-test. Both cases passed again on O. A separate cold start on N measured a last white PFT age of 11.94 seconds and 1.94 seconds with ten lamps on.

In the two [airborne TO/GA cases](../../tools/sr20g6/afcs_goaround.py) the pitch command settled at 7° with the wings level. The coupled aircraft climbed at 963 ft/min. The other entry kept only the flight director on. NOSE DN and NOSE UP changed the respective commands to 6.5° and 7.5° in PIT. Neither exercise loaded an instrument approach.

The [airspeed comparisons](../../tools/sr20g6/afcs_minimum.py) measured one speech request followed by a separate yellow MINSPD indication in each case. The tests verified the label between two paused samples, its absence before crossing and its removal on acceleration. The sound device was disabled.

| Selected flaps | Single request | MINSPD |
| --- | ---: | ---: |
| 0% | 85 kt | 80 kt |
| 50% | 80 kt | 76 kt |
| 100% | 80 kt | 70 kt |

### Why continued coupling was insufficient

On N the AP remained engaged through stall warning in HDG/ALT at 72.28 kt. On a longer [idle-power test](../../tools/sr20g6/afcs_usp.py) it slowed to 69.06 kt and lost about 111 ft. The native bars called for 14° nose up as the aircraft reached about 4°. On power restoration the recovery exceeded the 17° test bound. The VS trial on O reached 78.7 kt. Seven seconds after MINSPD the aircraft was at 79.02 kt and descending at 935 ft/min. The pitch bar indicated 7.27° with actual pitch 1.36°. These tests did not demonstrate a reliable reference to follow.

Two short [director response checks](../../tools/sr20g6/afcs_bars.py) on O tested the independent X-Plane command channels over water with the AP already engaged. A 1.8° pitch command produced 1.63° pitch and a climb of 229 ft/min. A 4° roll command produced 4.40° bank. The host resumed command on each axis. The checks did not write a servo, trim, joystick, flight control surface or AP mode.

### Go-around from a configured descent on 1.39O

The [configured cases](../../tools/sr20g6/afcs_approach.py) use HDG and VS at altitude. They measure the response to a simulated lever movement and a TO/GA press. They cannot validate guidance to a missed approach fix. With an abrupt lever change lasting only 0.15 s, both entries recovered to a climb and remained coupled. Both exceeded the test RPM limit.

| Entry | Decision speed | Descent | Loss | Time to climb | Peak RPM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full flaps | 87.09 kt | 460 ft/min | 38.08 ft | 5.84 s | 2,768 |
| Half flaps | 90.97 kt | 463 ft/min | 19.57 ft | 4.22 s | 2,800 |

Keep the abrupt input separate from the three-second advance used in the manual comparison. A successful test of a slower lever movement does not clear the abrupt case.

### Reference selection and power advance on 1.39P

The first [parked sequence](../../tools/sr20g6/afcs_director.py) on O could get 62 kt on selecting FLC immediately after VS. The host sometimes changed the mode before publishing the speed. P waits through the prior speed or a parked zero within the existing 0.2 s input window. A conflicting value ends the correction. The repeated sequence showed 80, 80 and 81 kt for FLC, NOSE UP and NOSE DOWN. ALT held 180 ft with 177.54 ft indicated. The 7° parked TO indication used the same two positions as GA in flight. The [three input paths](../../tools/sr20g6/afcs_keys.py) passed all 18 cases with short and longer presses. The [reference check](../../tools/sr20g6/afcs_limits.py) passed 18 changes in PIT, VS and FLC.

The two configured descents on P used a nominal three-second advance in the same lever schedule as the manual tests. The timer includes the TO/GA press and the first sample at full power. Both remained coupled during flap retraction.

| Entry | Time to full power | Lowest speed | Loss | Time to climb | Peak RPM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full flaps | 3.13 s | 86.88 kt | 24.03 ft | 4.96 s | 2,704 |
| Half flaps | 3.14 s | 90.64 kt | 23.80 ft | 4.61 s | 2,703 |

The [POH, 2-9](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=33) specifies separate clocks for 2,710–2,730 RPM and for speeds above 2,730. On O, including one adjacent sample on each side gave upper bounds of 0.764 and 0.850 seconds above 2,730. The RPM message did not appear in the 780 samples on O or 795 samples on P. A [compiled display check](../../tools/sr20g6/tests/headless_rpm.py) held 2,800 RPM for 0.85 s, 2,740 for 5.24 s and 2,720 for 10.27 s. Both backup strips and the crew alert list distinguished the short exposure, the two sustained warnings and recovery. This checks warning logic with scripted tachometer readings. The transient shape of the governor response still lacks matched aircraft measurements.

### First underspeed recoveries on P and Q

The test starts with the AP already engaged. It records both native references, the independent director channels, actual pitch and bank, servo and trim behavior, pressure altitude, airspeed and warning state. It checks the two-line red annunciation and the color of each mode separately from the AP cell. The pilot has not flown these tests. Only the simulator's servos move the flight controls.

* In HDG/ALT on P a second stall warning occurred after 6.4 s. During recovery the aircraft reached 16.6° pitch against an 11° bar with almost full nose-up trim. It passed through the assigned altitude and the director remained in protection at the end of the observation. In VS the speed was 82.20 kt against an 80 kt target after seven seconds at idle.
* On Q the first ALT event at 72.31 kt led to 73.48 kt against 74.16 kt after seven seconds at idle. The maximum recovery pitch was 10.54°. It recovered to 6,017 ft on a 6,000 ft selection. The warning continued for 25.6 seconds, including much of the climb back to altitude. This left the two modes white for too long. In VS the speed at seven seconds was 78.59 kt and the final rate was +134 ft/min. The aircraft briefly climbed at over 1,000 ft/min on a zero selection. A check of only the final altitude and climb rate missed both problems.
* On Q a simulated AP DISC during ALT protection released both channels. The AP remained off when the stall warning sounded again. The breaker case stopped on a switch still held for the last 0.03 s of a scripted press. It recorded the release but did not finish the return check.

### Underspeed and interrupted guidance on 1.39R

In [the idle-power test](../../tools/sr20g6/afcs_usp.py) both modes stayed coupled. The simulated engine was restored to a 96% lever setting after seven seconds in protection. These are software comparison criteria from an offshore test at 6,000 ft. They do not prescribe a pilot technique.

| R measurement | HDG and ALT | HDG and VS |
| --- | ---: | ---: |
| First intervention | 72.35 kt | 80.00 kt |
| Minimum | 70.36 kt | 79.51 kt |
| Speed after seven seconds at idle | 73.44 kt | 80.79 kt |
| Speed reference at that point | 74.15 kt | 80.00 kt |
| Original mode shown active again | 7.88 s | 8.10 s |
| Last pitch intervention ended | 25.70 s | 16.91 s |
| Largest positive reference error during recovery | 14.63 ft | 498 ft/min |

The ALT response lost 139.59 ft, reached 10.52° pitch and ended at 6,014.63 ft. When the reference became active again, the red legend and white mode indications cleared and the aircraft could follow the original heading. In VS, the recovery exceeded the 350 ft/min comparison limit. The limit applies to the entire recovery, even if it finishes near the selected rate. The three separate interruptions passed the same checks on the stored observations and images. They were AP SERVOS loss in VS, pilot selection of VS from ALT, and AP DISC in ALT.

The standard three-second power advances from a configured descent passed again. The full-flap run lost 24.12 ft, climbed after 4.9 s and peaked at 2,704 RPM. Half flaps gave 23.70 ft, 4.6 s and 2,703 RPM.

The [delayed-power exercise](../../tools/sr20g6/afcs_limited.py) kept the half-flap approach power until 2.5 s after stall warning. The protection lowered the pitch command from 7° to 1.05° but called for 9° during recovery. That pitch increment belongs to altitude recovery. The original go-around reference was only 7°. The test then timed out at 79.21 kt and +735 ft/min. Remaining in GA did not yield the test's required 85 kt for clean-up. The revised test records the established climb first, selects FLC separately and retains the 85 kt condition before retraction.

The first [post-disconnect measurement](../../tools/sr20g6/afcs_coast.py) failed an assumption about `autopilot_on`. This status remained set with the director alone. The AP SERVOS breaker was open, `servos_on` was zero and no current was indicated. Even after 2.13 s the pitch servo dataref read −0.11. Throughout the interruption the elevator stayed at −7.04°, identical to the value with the same trim and both AP and FD off. This is why the next tests compare the elevator and pitch input against the fully released state.

### Holding the reference on 1.39S

The S build takes the measured rate of change of climb into account during VS recapture. It limits the GA protection command to 7°. It leaves the handling and engine models from the frozen pilot build intact.

The 34 jobs in the S session include entries, resets, observations and verification flights. A completed job is not by itself a pass. The tests used the flight model and the installation's native servos with joysticks, feedback software and simulator audio off.

* Each of two VS runs met the stored-data checks. Peak rates were +263 and +206 ft/min against zero. IAS after seven seconds at idle was 80.96 and 80.93 kt. Both trials released the final pitch intervention after about 14 seconds. The idle descent had already begun before reaching MINSPD. The lowest pressure altitudes were 5,574 and 5,575 ft from a 6,000 ft start.
* In ALT the stall warning triggered at 72.36 kt. The low point was 5,806 ft, 140 ft below the first intervention and 194 ft below the selected altitude. The aircraft reached 10.53° pitch and finished 14.52 ft high. The red annunciation cleared when recapture began after 7.84 s. The last protective input ended after 25.74 s.
* Three separate runs verified AP SERVOS interruption during VS, selection of VS from ALT, and manual AP DISC in ALT. During the additional breaker measurement the elevator, pitch input and trim did not change from their fully released values. The grip also released the elevator immediately. The panel AP key left a decaying servo signal and 0.52° of measured elevator travel over the observation period. The comparison with a grip release requires additional tests.

| Configured go-around | Peak RPM | Lowest IAS after selection | Loss before climbing | Time to climb |
| --- | ---: | ---: | ---: | ---: |
| Full flaps, 3.16 s advance | 2,704 | 86.85 kt | 24.08 ft | 4.95 s |
| Half flaps, 3.09 s advance | 2,703 | 90.66 kt | 23.80 ft | 4.58 s |

A separate delayed-power test kept GA engaged until the simulated stall warning. The lever was advanced over two seconds and the flaps set to half. Only after establishing a climb did the test select FLC and command 90 kt. The two delays differ because of the 61 kt lower test boundary. The loss in this table starts at the first warning, unlike the normal test.

| Starting flaps | Power delay | Trigger | Minimum | Loss | GA climb | Before flaps up | Clean climb |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Half | 2.80 s | 66.17 kt | 65.85 kt | 47.91 ft | 610 ft/min | 85.10 kt | 452 ft/min |
| Full | 0.66 s | 61.15 kt | 60.82 kt | 14.35 ft | 605 ft/min | 85.10 kt | 441 ft/min |

The observed GA command never rose above 7° during recovery. Actual pitch reached 8.99° and 9.38°. In the half-flap test the RPM peaked at 2,712. Including one extra sample on each side of the four high samples gave an upper bound of 0.514 s at or above 2,710. In the full-flap test the peak was 2,706 RPM.

### Blue button baseline on 1.39S

[SR20 11934-S57, p. 18](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=18) and [Garmin figure 7-32](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=436) describe LVL on both axes with wings level and zero vertical speed. It does not aim for a fixed pitch or the previous altitude.

From two banked descents, one coupled and one with the pilot AP disengaged before pressing LVL, X-Plane selected ROL and PIT with a 1° pitch reference. Both ended within 1° of wings level, still climbing at +247 and +245 ft/min. The old altitude selection remained armed, and the controller lamp stayed dark. Both initial turns were to the left, despite opposite bug changes. The [follow-up](../../tools/sr20g6/afcs_level_response.py) selected VS, set zero after sync and canceled altitude capture. After settling, the bank was 0.77° and the vertical speed +4.5 ft/min. This establishes a comparison using the native servos. It did not correct the annunciation on S.

### Blue button and coupled recovery on 1.39T

The [LVL exercise](../../tools/sr20g6/afcs_level.py) now steps the HDG knob and checks which way the aircraft actually banks. Each run started with a 500 ft/min descent selected. The first attempt on T did not register all the heading detents. The repeat used a readback after each step and recorded the intended turn in each direction.

| At the LVL press | Initial bank | Initial vertical speed | Settled bank | Settled vertical speed | Altitude lost to settled frame |
| --- | ---: | ---: | ---: | ---: | ---: |
| AP engaged | −13.83° | −492 ft/min | +0.90° | +4.7 ft/min | 23.85 ft |
| After grip disconnect | +14.68° | −495 ft/min | −0.002° | +6.7 ft/min | 21.85 ft |

The native LVL input engaged the AP in the second case. Both flights showed LVL in green on both axes, the LVL lamp lit, zero selected VS, wings level and altitude capture disarmed. Selecting HDG restored the native modes and the correct lamps. The first transition frame had 122 yellow pixels from the old native annunciation above and below LVL. Later checks measure the glyphs, both rules and the absence of underlying VS digits.

The [underspeed cases](../../tools/sr20g6/afcs_usp.py) included two turns. In ALT, the left bank changed from −14.51° to +1.75° during protection. As the AP regained altitude the roll channel went back to HDG and the bank returned to −15.89°. Peak overshoot was 16.87 ft. In VS, right bank remained between +13.68° and +14.08° at the same two observations and the roll channel stayed with the host. The straight ALT and VS minimum speeds were 70.34 and 79.53 kt. Both [configured go-arounds](../../tools/sr20g6/afcs_limited.py) passed on T. Minimum speeds were 65.83 kt at half flap and 60.81 kt at full flap.

The [disconnect traces](../../tools/sr20g6/afcs_coast.py) measure control-surface angle and trim independently of the servo request. Both kinds of disconnect at 129 kt left the elevator steady. Near 80 kt, grip disconnect and servo power interruption also left it steady. With the panel AP key at low speed the surface differed by up to 1.03° from the same-trim baseline after grip disconnect. With the servo breaker open, the pitch request decayed but the actual elevator did not move and indicated servo current was zero. A residual dataref alone cannot establish that a servo is moving the aircraft.

The [copilot indication probe](../../tools/sr20g6/afcs_comparator.py) made a single instrument-only write while paused. X-Plane replaced both offsets by the next live observation. All 13 pitch samples and 17 bank samples showed identical indications and no miscompare. These are unexcited probes, excluded from passing disagreement tests.

### Pitch, roll and altitude comparison on 1.39U

A temporary pitch or bank disagreement between two powered, aligned channels uses the limits in [11934-S57 pp. 7–9](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=7) and [Garmin table 2-4](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=112). The amber comparison mark, pilot AP availability and CAS text now depend on the same indications. A sustained disagreement requests one native release of both flight director and AP. The simulator must confirm the change. Clearing the disagreement or isolating the failed source does not re-engage either unit.

[Five compiled cases](../../tools/sr20g6/tests/headless_comparison.py) passed. They provided separate instrument channels at and just beyond each limit, a gyro alignment interruption, a two-step AP and FD readback, acknowledgement, ADAHRS 2 isolation and repair, practice without a release, and both directions of ALTITUDE SEL. The compiled host supplies the director and servo readbacks. It cannot establish what the native servo would do in a real disagreement.

The live [altitude selection check](../../tools/sr20g6/afcs_altitude.py) passed in both directions. The first climb trial was interrupted when the ordinary cold-air PITOT HEAT REQD caution came on 15 seconds after entry. The observer now waits in HDG/ALT for that check and acknowledges it before selecting VS. On the repeat, moving the bug behind a +500 ft/min command added the white advisory at +414 ft/min. Moving it behind a −500 ft/min command added it at −413 ft/min. The Alerts window distinguished climbing and descending. Each correction cleared the line. Neither test changed the chime counter or the selected rate.

The two [LVL checks](../../tools/sr20g6/afcs_level.py) passed again on U. The measured bank and vertical speed settled at +0.92° and +5.0 ft/min from the left and within 0.01° of level and +6.7 ft/min from the right. The response and settled frames each contained both green LVL glyphs with zero yellow spill and no underlying VS digits. HDG restored the normal display.

The panel release near 80 kt repeated the elevator change seen on T. On a separate hidden run with FD alone, the [isolation probe](../../tools/sr20g6/afcs_coast.py) briefly set the [native ESP override](https://www.x-plane.com/kb/x-plane-12-1-0-release-notes/) after release. It held the last request at −0.0276 and the elevator at −6.764° until restored. The ordinary panel case instead let the demand decay from −0.0335 to −0.0120 over about two seconds. A grip interrupt cleared both. The aircraft does not set this override to release servos. The probe did not measure control force.

### Separating recovery from loss of ADC 1 on 1.39U

With ADC 1 failed, X-Plane kept HDG and the servos, went from ALT to PIT and left ALTS armed. A first trace stopped at the check after repair. A fresh [stabilized flight](../../tools/sr20g6/air_sensors.py) retained PIT through repair. A [moving entry](../../tools/sr20g6/systems_entry.py) was descending through 6,002.4 ft when ADC 1 failed. The pilot selected ADC 2. In the first sample after repair the AP had recaptured ALT at 6,000.26 ft and −17.44 ft/min. Another repair near zero vertical speed captured within 0.01 ft of the target before a planned key test. Neither demonstrated ALT while the failure was present.

The [mode test](../../tools/sr20g6/afcs_adc.py) now preselects 7,000 ft with the AP still holding 6,000 ft, then restores the selector on the paused aircraft. Keep a separate crossing test with 6,000 ft armed. The original two failed-input ALT key runs still used 6,000 ft. The following results are **observations** from the nine completed key probes on U. Each key had 11 response samples. All 252 samples with the failure present showed PIT with altitude capture armed.

| Key | Failed ADC 1 displayed | ADC 2 displayed with ADC 1 failed | ADC 1 restored |
| --- | --- | --- | --- |
| ALT | PIT | PIT | ALT |
| VS | PIT | PIT | VS |
| FLC | PIT | PIT | FLC |

A [separate sensor exercise](../../tools/sr20g6/afcs_sources.py) kept both ADCs powered and the pilot AP coupled. After selecting ADC 2, a secondary static error produced 117.38 kt and 5,119.69 ft on that channel. The PFD showed 117 and 5,120. The first channel was at 129.57 kt and 6,000.08 ft. HDG and ALT 6000 remained green with vertical speed −0.97 ft/min. Returning to ADC 1 removed the source label while both amber comparison flags remained. [Removing only AHRS 1](../../tools/sr20g6/afcs_preselected.py) with both alternate sources already displayed disconnected AP and FD with cause 2. Both ADCs and AHRS 2 remained live. Source labels and numerical comparisons alone did not provide the three [AFCS cautions](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=523).

### Native ESP response on 1.39U

The [manual-flight exercise](../../tools/sr20g6/afcs_esp.py) uses an isolated, paused offshore simulation. Each observation starts from a fresh flight. After disengaging both AP and FD, it sets the [initial attitude](https://developer.x-plane.com/article/movingtheplane/) once. Pitch cases rotate the initial velocity through the same angle. No control axes, angular rates, servo ratios, overrides or force devices are commanded. The speed and load limits on this observation are simulator guards. This is not a hand-flown maneuver.

| Initial bank | Response during the next 3.2 s with AP and FD off |
| --- | --- |
| Near level or 39° right | No change in roll-servo ratio |
| 44° right | The indicated bank reached 44.8°. No change in roll-servo ratio. |
| 46° right | The indication crossed 45°. The roll-servo ratio reached −0.298. The horizon ended at 29.8°. |
| 49° right or left | The maximum corrective ratios were −0.319 and +0.315. The horizon ended at 29.7° right and 28.1° left. |
| 49° right or left with AP DISC held | The ratio stayed at zero. The horizon ended at 49.4° right and 45.7° left. |

The roll-servo dataref can retain a nonzero value after the bank stops decreasing. It cannot alone determine active ESP or stick force. U had no double roll marks. The [SR20 limits](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=23) and [Perspective+ figures 8-73 and 8-74](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=511) place both marks at 45° and move only the engaged side to 30° until release.

The +19° pitch probe reached its early stop at 0.40 g. The −18° probe stopped on its first sample at 1.87 g and +24.7°/s. Retain both as limited observations. They do not demonstrate the SR20 pitch thresholds or establish an acceptable load.

The separate coupled turning recovery checks passed on U. During ALT protection, bank went from −14.4° to +1.7° and the resumed turn reached −15.9°. The altitude peak was 17 ft above the bug. During VS protection the minimum was 79.56 kt. The rate peaked 5 ft/min above the selected VS.

### Matched altitude settings and pitch checks on 1.39U

Both [ADC 1 repair cases](../../tools/sr20g6/air_sensors.py) passed. With 6,000 ft selected, the first repair sample showed ALT at 6,000.61 ft and −7.2 ft/min. With 7,000 selected, the first sample showed PIT at 6,000.26 ft and −16.8 ft/min. PIT remained through the crossing of 6,000. Both cases kept HDG and PIT while ADC 1 was failed. The selector in the second case was restored on the paused aircraft.

The [delayed-power GA tests](../../tools/sr20g6/afcs_limited.py) passed with both flap settings. At full flaps the minimum was 60.82 kt and the altitude loss was 14.7 ft. At half flaps the minimum was 65.85 kt and the loss was 47.8 ft. Both returned to 7° guidance with the AP engaged and reached 85.1 kt before final retraction. At +400 ft/min the [VS test](../../tools/sr20g6/afcs_usp.py) peaked 85 ft/min above the selection during power recovery. Reapplying the same checks to the −200 and −100 ft/min observations gave peak deviations of +41 and −4 ft/min. The earlier overrun on T calls for a range of initial trim states.

With the simulated grip interrupt held, pitch-servo demand stayed at zero for both +19° and −18° entries. It also stayed at zero at +14° and −12° with the grip released. Starting at +17.9° produced a −0.248 servo demand and reached the early stop at 0.46 g in three samples. Starting at −15.9° produced +0.084 demand and 1.84 g. The first sample exceeded the 21°/s pitch-rate guard at +21.07°/s and the session stopped. The guard was retained. Applying an instantaneous attitude change at cruise speed does not establish the response to gradual entry or the force a pilot would experience.

### Roll marks and source cautions on 1.39V

The live [roll-scale check](../../tools/sr20g6/afcs_scale.py) passed neutral and both 49° entries. At +46.34° the right double mark moved to 30°. At −46.41° the left did. Each engagement frame had 12 white stroke samples at the new position and zero at the old one. At +29.70° and −28.15° both 45° marks were back. The opposite mark passes behind a wing symbol at high bank. These tests measure the PFD and X-Plane's native roll correction.

With the AP engaged, selecting ADC 2 and then applying a static error gave 116.9 kt and 5,122.8 ft on that source. The pilot AP stayed in HDG and ALT 6000. Returning to ADC 1 removed AP/PFD DIF ADC before the measurement discrepancy cleared. Separate tests compared the two attitude references and removed AHRS 1 with AHRS 2 already displayed. Both source exercises passed. The repeat −200 ft/min test reached 79.57 kt and peaked 12 ft/min above the selection.

The first ADC 1 key test stopped on acknowledgement. The first press correctly opened Alerts. The observer expected the list to stay shut. After moving the window check, the next test collected all the captures but its new expanded frame lacked a screen-check record. That frame passed the same sensor checks offline. Neither run counts as a pass.

Both failures also exposed a real duplicate tone request. In the second flight the acknowledged NO ADC MODES caution was present at 68.96 s. The first short read after ALT found no line at 69.023 s. The next read at 69.028 s found a new, unacknowledged caution and the chime counter had advanced again. ADC 1 remained failed. The clock and mode samples are separate reads and cannot establish the exact interval. All six [scripted transitions](../../tools/sr20g6/tests/headless_adc.py) reproduced the duplicate on the compiled V plugin when the reported mode changed briefly before PIT resumed. All six passed on the W development binary with one alert per continuous loss and a new alert on a second failure after repair.

### Mode keys during an air data failure on 1.39W

[The ADC test](../../tools/sr20g6/afcs_adc.py) passed all twelve combinations across two hidden X-Plane sessions. Each cell uses a fresh air start and one native mode key. Acknowledgement, indications and the resulting vertical mode are checked independently.

| State at the key press | ALT | VS | FLC |
| --- | --- | --- | --- |
| ADC 1 failed, PFD on 1 | PIT | PIT | PIT |
| ADC 1 failed, caution acknowledged | PIT | PIT | PIT |
| ADC 1 failed, PFD on 2 | PIT | PIT | PIT |
| Input repaired and PFD back on 1 | ALT | VS | FLC |

Changing the PFD source did not give the coupled AP a working ADC. During the acknowledged ALT attempt the caution was still present and acknowledged, and the chime count stayed at two. Repair with the PFD still on 2 changed the caution to AP/PFD DIF ADC. Returning to 1 cleared that difference. The AP stayed in PIT until a new mode was selected. The same sequence held for VS and FLC.

The [source comparison](../../tools/sr20g6/afcs_sources.py) recorded 6,000 ft on ADC 1 and 5,120 ft on ADC 2 during the disagreement. It measured +0.2 ft/min and AP/PFD DIF ADC with the secondary indication selected. Changing only the PFD back to 1 cleared the message while the two values were still about 900 ft apart. [Preselecting both secondary inputs](../../tools/sr20g6/afcs_preselected.py) before the primary attitude loss did not keep the AP engaged. AP and FD both released, cause 2 persisted until acknowledgement, and neither re-engaged upon repair.

### Vertical speed and roll recovery on 1.39W

The zero and +400 ft/min entries passed with minima of 79.53 and 79.52 kt. Left-turn ALT and right-turn VS passed at 71.40 and 79.65 kt. Half and full flap go-arounds passed at 65.85 and 60.82 kt. The [native ESP check](../../tools/sr20g6/afcs_esp.py) passed neutral and both directions. The marks moved inward at samples of +46.85° and −47.14° and returned at +29.71° and −28.13°.

[Selected descents](../../tools/sr20g6/afcs_usp.py) exposed a different result. Each of these observations was scored after the flight using the existing recovery checks. The last column is the largest measured vertical speed minus selected rate during the recovery window. At −200, an excess of 451 means a climb at +251 ft/min.

| Selected ft/min | Wait before selection, s | Established before idle, s | Minimum kt | Peak excess ft/min |
| ---: | ---: | ---: | ---: | ---: |
| −200 | 0 | 0 | 79.58 | 47 |
| −200 | 15 | 0 | 79.52 | 451 |
| −200 | 30 | 0 | 77.70 | 513 |
| −200 | 0 | 10 | 79.58 | 40 |
| −200 | 15 | 10 | 79.57 | 26 |
| −100 | 0 | 0 | 79.50 | −2 |
| −100 | 15 | 0 | 79.10 | 451 |

A second immediate −200 entry reached 79.59 kt with 34 ft/min of excess. Three flights exceeded 350 ft/min. The 30-second entry also missed the speed band. In those three flights the trim indication stayed fixed for roughly seven to ten seconds after power returned. The recorder saw the native pitch servo already demanding nose down. These runs do not establish that a real servo or trim motor would behave this way.

The last W descent selected −300 ft/min. The minimum was 78.80 kt. The aircraft climbed at up to +443 ft/min after power returned, 743 ft/min above the selection. Trim remained at 0.554 for another 9.5 seconds while the nose-down servo command grew. The elevator moved from roughly −10.5° to −1°. The pilot's input stayed centered and no trim fault was reported. This is another failed recovery under the same criteria.

All 37 jobs in the second W session completed. The simulator quit normally. A concurrent disk usage check kept the scenery directory open on the first restore attempt and the harness exited with an error. After stopping that check the standard recovery script verified the scenery inventory, links, saved state, helpers and protected files. The failed restore is retained in the session record. Limit any live disk measurements to individual output cards.

### Course selection and CAS position on 1.39W

[The GPS test](../../tools/sr20g6/afcs_course.py) started a native Direct-To, then used HDG to fly away from the leg. At 2.26 NM cross-track the PFD indicated full left deflection, with a ground track of 114° and a course of 36°. From ROL, NAV went straight to capture. The aircraft banked left. The test never sustained ROL with NAV armed, so it cannot demonstrate the [COURSE SEL advisory](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=10).

The [descent display test](../../tools/sr20g6/afcs_stack.py) reproduced a hidden digit. At about −1,060 ft/min a ten-line practice stack covered all 13 sampled points on the right edge of the vertical speed pointer. White pixels in the last zero fell from 71 to 37 and then 36. Removing the stack brought the edge back to 13 and the digit to 75. This exercises the pilot display. No system failures are necessary to reproduce the overlap.

### Lateral reminders on 1.39W

The [timer check](../../tools/sr20g6/afcs_lateral.py) measured the first ROL MODE sample at 30.10 s and the first HDG MODE sample at 600.17 s. These are readback times from separate flights. The plugin timers stopped at the [30-second](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=418) and [ten-minute](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=419) thresholds. Both messages were white. Acknowledging opened Alerts and left the advisory visible without an extra chime. Selecting HDG cleared ROL MODE. In HDG the heading bug changed from 49.69° to 50.69°, clearing the advisory and starting a new interval. The AP stayed coupled throughout each exercise.

### System Status and the vertical speed pointer on 1.39X

[The parked trial](../../tools/sr20g6/annunciators.py) used the FMS knobs to bring up **AUX → System Status** and the ninth MFD softkey to enter [ANN TEST](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=34). The original System Status screen printed the long conversion name over the AIRFRAME label. The trial shows **Cirrus SR20 G6** on the right of the existing row. The white label remains separate, with zero cyan pixels over it. The native unit list and software field remain in place.

From COM selected, all ten autopilot lamps and all four keypad indicators read full brightness. The white count at key 9 changed from 221 to 1,046 and back to 221. The key cancelled the test after three double-chime requests. A second activation made one more request. Leaving System Status cancelled it, and returning did not restart it. The two NAV lights were measured separately. AP state, flight director, GCU selection, both active and standby frequencies on four radios, transponder code and mode, and the real CAS counters remained unchanged. The repeat passed the live checks. Sound was disabled, so this test cannot verify audible playback.

The [descent comparison](../../tools/sr20g6/afcs_stack.py) kept all 13 samples of the right pointer edge visible. The window started at screen x 970 in place of 960 in the 1,296 × 759 pilot frame. The last digit measured 71, 72, 75 and 74 white pixels before, during both message selections and after the ten-message stack. A second flight passed the same conditions. In the host test the two spaces of STALL WARN FAIL now measure 15 and 14 texels between adjacent origins. The test reader originally required more than 15. It now distinguishes fitted word spaces from 9–10 texel character steps in the status area. All 245 compiled cases passed on the same binary after that reader change.

The standard binary build passed 457 tests with the long electrical sweep run separately. That sweep passed 40 seeds. The Python and force-profile suites passed 947 and 12 checks respectively. These are software checks. The force-feedback software and joystick inputs were disabled during the flights.

### Coupled checks on 1.39X

Starting in a 13.5° left bank and a 14.7° right bank, [LVL](../../tools/sr20g6/afcs_level.py) arrested descents of 489 and 494 ft/min with further losses of 23 and 22 ft. Both checks passed on review. The [full and half flap delayed-power go-arounds](../../tools/sr20g6/afcs_limited.py) passed live. The minima were 60.81 and 65.85 kt. With 50% flap at the recovery check, the 7° command was back and the aircraft showed +603 and +608 ft/min.

The [VOR exercise](../../tools/sr20g6/afcs_vor.py) produced the missing armed interval. The pilot display had SXC, a TO flag, roughly 22 NM DME and a magnetic ground track near 050°. With 030° selected, the needle pegged left and the track was opening to the right. With 355° selected the needle pegged right and the track was closing. Both flights held ROL with NAV armed for over six seconds. X lacked COURSE SEL in the opening case. It also lacked the [elevator mistrim indication](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437) in several VS photographs with an active native request.

### Vertical speed on 1.39X

The VS model now preloads a decaying correction during fast MINSPD crossings. During recovery it includes two seconds of filtered acceleration in the integral term. These are simulation choices. They affect the pitch bar. The simulator still flies its own servo and trim.

The original checks ended after two seconds of stable recovery. The observer preserved failed flights and scored their saved data, including photographs. The table shows selected −200 ft/min flights with a 30 s setup. The trim column is the time to a decrease of 0.003 in the simulator trim ratio after starting to advance power. A peak on the final sample is only a lower bound for a longer flight.

| Power advance | Minimum kt at idle | Trim, s | Peak error, ft/min | Time to peak, s | Last sample, s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Step | 79.31 | 7.75 | +161 | 9.47 | 9.47 |
| Step, repeat | 79.57 | 1.12 | −78 | 7.51 | 7.51 |
| 2 s | 77.92 | 10.45 | +649 | 15.90 | 23.43 |
| 4 s | 78.64 | 8.71 | +144 | 11.19 | 11.19 |

The 2 s case missed both the speed and peak rate criteria. At 9.73 s, the director handed back because the aircraft was 13 kt above the floor. The bar was still about seven degrees below the nose. The nose rose during the subsequent trim change. The aircraft reached +449 ft/min, more than six seconds after handback. Power advance time alone cannot explain the result. A second 2 s case with a 15 s setup peaked about 2 ft/min above the selected rate during the measurement window.

On the original window, 16 of 17 VS flights passed. The −300 run reached 79.67 kt and peaked 11 ft/min above selection. **Twelve of the 17 peaks occurred at the end of observation.** Keep the shorter records separate from the extended ones. The longer test uses the same speed, rate, mode, pilot input and override checks. It requires at least 20 s after the start of recovery power and 8 s after handback, with a stable final interval.

All 17 VS records and both configured go-arounds were closed before the simulator harness reached its independent 40-minute limit in the final parked check. This session returned an error. X-Plane quit normally. The harness verified restoration, helper removal, source hashes and all protected files. A fresh session with the same X binary completed the missing parked diagnostic. Split future sessions so that startup, aircraft changes, screen captures and the final parked load all fit inside the limit.

### Longer VS observation on 1.39X

The first −300 ft/min repeat hit the absolute test floor of 5,370 ft
at 19.04 s after power was added, 0.04 ft beyond the boundary on the
last unpaused sample. The AP, selected rate and controls remained
available. The initial recovery had met the old two-second stability
check at 8.26 s. Keep this incomplete test in the record.

For extended observations only, after the first stable recovery in
coupled VS, the lower observation boundary descends at the selected
rate, by at most 120 ft. The selected rate must still match the dial,
the AP vertical mode must still be VS and protection must have released.
If any of those checks fail, the original floor applies. Without
`--follow`, or before recovery, the original envelope is unchanged.
The limits on speed, VS error, load, aircraft controls and the required
final stable interval remain the same. The repeat must still pass on
its own. The [offline report](../../tools/sr20g6/afcs_recovery.py)
keeps the peak even when a test ends in an error.

The two completed repeats in the first set and six in a second set passed the extended checks. The last set included a new −300 ft/min flight at each of two setup durations. At −200 ft/min the set included step power, a two-second ramp and a four-second ramp. The shallowest descent used −100 ft/min. Across the eight complete records, minimum speed was 79.50–79.66 kt and peak climb above the selected rate was 246–277 ft/min. Recording lasted 20.05–22.91 s after adding power.

A trim reduction of 0.003 in the simulator's normalized units took 1.01–4.44 s on these eight flights. Even the longest delay was well short of the one on the earlier two-second ramp that exceeded the climb limit. These flights verify the longer observation and a repeatable response with prompt trim. The late trim case remains a separate question.

### Course selection and trim indications on 1.39Y

The [VOR exercise](../../tools/sr20g6/afcs_vor.py) started two fresh flights with a valid station identifier, ROL and ALT active, and NAV armed. With course 030° and a track near 049°, the CDI read −2.50 dots and the track diverged. The [COURSE SEL advisory](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=10) appeared in white. Acknowledging it brought up Alerts. Closing the list left the white line visible. Selecting HDG removed the advisory while NAV remained armed. No extra chime was requested.

With course 355°, a similar track and +2.50 dots, the airplane was on the intercept side. COURSE SEL stayed off in ROL and after the change to HDG. Both checks restored GPS, the prior NAV1 frequency, course and keypad selection. Neither case was a GPS approach. The original GPS test on W captured the leg too quickly to exercise the advisory.

The [elevator indication](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=437) uses the [simulator's signed trim demand](https://developer.x-plane.com/article/preconfigured-autopilots-and-other-autopilot-changes-in-11-30/#Electric_trim). In the first level VS exercise the pilot display showed an up arrow and ELE above MINSPD. The cue agreed with the positive request in 47 samples. During the longer period of stationary trim, all three live native buses stayed at or above 28.0 V, the modeled essential bus was near 27.90 V, the electric trim switch was on and the trim breaker was closed. Elevator servo input varied from −0.173 to +0.188. The measured trim began reducing 4.63 s after power was added. Battery reserve, motor torque and the cause of the delay cannot be inferred from the advisory.

### VS response and altitude hold on 1.39Y

The [extended report](../../tools/sr20g6/afcs_recovery.py) checks the saved traces through the final photograph. This session includes nine VS flights and a separate ALT flight. Seven of the nine VS flights passed. The two failures were different.

| Selected VS, ft/min | Minimum kt | Trim decrease after power, s | Return to native guidance, s | Highest excess over selection, ft/min | Time of highest excess, s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| +400 | 77.61 | 9.67 | 13.68 | 123 | 10.12 |
| −100 | 77.97 | 9.75 | 9.19 | 544 | 15.18 |

In the climb, the speed measured 77.96 kt at the seven-second check. This missed the lower 78 kt boundary. In the descent, the largest error came about six seconds after the autopilot resumed its normal guidance. Trim on these two flights stayed at about +0.50 and +0.56 while the servo demanded nose down. The three powered bus voltages stayed at 28.0, 28.75 and 28.05 V. The recorded trim switch, breaker and override flags showed no interruption. The traces establish the timing of trim movement, not the reason for the delay.

On the ALT flight the aircraft was already about 55 ft below the 6,000 ft reference when protection intervened. It lost another 140.37 ft. The lowest observation was 5,804.82 ft, 195.18 ft below the reference. The highest altitude in recovery was 6,014.49 ft. This passed the [separate ALT comparison](../../tools/sr20g6/afcs_usp.py).

### Raw localizer and glideslope on 1.39Y

The [intercept test](../../tools/sr20g6/afcs_ils.py) used two separate air starts over water, with the simulated localizer and glideslope for KLAX 06R. It paired the station identifier, frequency and bearing from the [installed navigation data](https://developer.x-plane.com/wp-content/uploads/2016/10/XP-NAV1200-Spec.pdf#page=6). No needle, flight director, steering or path override was used during the observation. This tests raw NAV1 tracking with clean flaps. The simulator had no loaded approach or missed approach procedure. It cannot demonstrate automatic CDI switching, approach loading, sequencing of waypoints, or clearance of obstacles.

In both flights the [approach key](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=429) armed white LOC and GS on the PFD while HDG and ALT stayed green. LOC turned green first, with the [glideslope still armed](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=430) and 2,000 ft active. GS became active about 99 seconds after LOC. The pilot then selected 3,000 ft. Before TO/GA both flights showed about 1,907 ft, 128 kt, −637 ft/min, −0.01 dot laterally and −0.27 dot vertically.

| Measurement from the TO/GA command | First flight | Second flight |
| --- | ---: | ---: |
| Altitude lost, ft | 21.89 | 21.98 |
| First positive climb, s | 4.17 | 4.23 |
| Pitch bar within 0.05° of 7°, s | 4.80 | 4.78 |
| Climb in the second capture after TO/GA, ft/min | 1,420 | 1,421 |
| Highest observed RPM after TO/GA | 2,664 | 2,664 |

The [go-around indication](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=433) showed green GA, AP and GA, and white ALTS. Both radio modes released. At the first photograph, the target had already changed to 7° and the director bar was still moving up from a descent. Both flights remained coupled. The second continued to altitude capture. The vertical cell changed to green ALT and 3,000 FT. The lateral cell stayed GA. The final sample was 3,008.55 ft and +90 ft/min. The first flight ended during the climb. Both restored the radio, course, altitude dial, power lever and original display source with the director and AP off. The two observations passed the subsequent offline checks.

### Rechecking stored EGT peaks before 1.39Z

The [earlier ordering check](#lean-assist-on-139e) compared labels with the times stored by the detector. It could pass even when an early drop froze the peak, then exhaust temperature climbed much higher. On the same 96 windows, five ended with at least one stored peak 5 °F or more below that channel's highest sample. In one case the gap reached 214.72 °F.

The change in [Lean Assist](../../crates/sr20g6-core/src/eis/mod.rs) monitors a marked cylinder while leaning continues. A reading at or below the old peak discards the challenge. Higher readings count only while at least 5 °F above it. After two accumulated seconds the old mark is removed, retaining the time and value of the new maximum. A fresh two-second fall is needed to confirm it. First and Last are recomputed when a mark is added **or removed**, even when the total stays the same. Last requires four peaks and a unique latest one. A deliberate mixture increase of at least 0.005 above the leanest setting inhibits replacement. These are simulator filtering choices. The [Garmin description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=127) explains the indications without specifying the detector.

| Recorded window | Four confirmed peaks | Old gaps ≥5 °F | New gaps ≥5 °F | Largest new gap | Tied first | Tied last |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 s | 31 / 31 | 0 | 0 | 0.00 °F | 13 | 12 |
| 60 s | 33 / 33 | 2 | 0 | 2.28 °F | 12 | 17 |
| 100 s | 32 / 32 | 3 | 0 | 2.83 °F | 9 | 13 |

The [replay reader](../../tools/sr20g6/reference_lean.py) now accepts `--peaks` with the [updated lean example](../../crates/sr20g6-core/examples/lean.rs). This compares completed sweeps against the raw maximum of each of the four temperatures over the entire window. There were no final order errors, no conflicting labels and no early Last in the revised replay. The windows were used during development and can overlap between durations. At one-second resolution, [another selection of windows](recorded-1.38.md#can-the-peak-order-be-resolved) resolved all 27 complete sweeps, with one original gap of at least 5 °F and none after the change. That selection can include the same flights.

For sensitivity, linearly interpolating the 96 sets of temperatures and flows to 10 Hz and 30 Hz confirmed all four peaks on 95 windows at each rate on both versions. On the remaining window three of the four channels did not stay 5 °F down long enough before the record stopped. The largest mismatch among completed sweeps was still 214.72 °F before and 2.83 °F after. The extra samples are interpolations, with no new physical measurements.

The compiled display test used one 60-second case with recorded flow and four EGT channels. A two-position test lever enabled the detector. At 15 s both MFDs showed cylinder 2 at −5 °F. On Y the same marker led to +163 °F at 30 s and +210 °F at 47 s, ending at +184 °F. The revised MFD withdrew that marker and showed dashes at 30 and 47 s. At 55 s it showed cylinder 1 at −28 °F, ending at −36 °F. Two later maxima were tied, so there was no Last label. A [separate synthetic test](../../tools/sr20g6/tests/headless_lean.py) checked each cyan marker's horizontal position, the replacement height and label locations with a controlled four-channel input.

This change affects the display's interpretation of its inputs. It adds no injector offsets, does not change fuel burn and cannot infer actual mixture-lever position from a flight recording. X-Plane's native cylinder temperatures may still peak simultaneously. The original recorder files and temporary test inputs stay outside the aircraft and source tree.

A fresh scan of the three local collections with `--peaks` read 7,334 CSV entries. The reader retained 5,135 files with time data and counted 14,262,712 seconds. All three group reports matched the cached replay exactly, including their peak error, order, tie and completion counts.

### Repeating the guidance cases on 1.39Y

The first repeat passed the left turn in ALT, with 16.85 ft peak overshoot, and a −200 ft/min descent, with peak excess of 276.56 ft/min. In the longer −300 ft/min case, with 30 seconds to settle and a two-second increase in power, the altitude reached 5,369.86 ft at 8.72 seconds after power. The observer stopped at the 5,370 ft floor before establishing a steady recovery. The peak to that point is insufficient evidence of the later response. The second attempt uses [an extra 200 ft at the start](../../tools/sr20g6/avionics.md#recovery-and-approach-tests-in-139z) and retains the floor.

The subsequent eight VS flights all passed reanalysis through the final capture. The last case started at 6,203.72 ft and reached 5,538.39 ft. It tracked the recovery for 22.27 seconds after power was added. The two four-second trials are separate early-power observations.

| Selected ft/min | Settle in ALT, s | Establish VS, s | Wait, s | Lever travel, s | Trim at power | Min before power, kt | Trim decrease, s | Return to native VS, s | Peak excess, ft/min |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| +200 | 0 | 0 | 7 | 0 | 0.40 | 79.47 | 5.36 | 7.15 | 188.50 |
| −200 | 0 | 10 | 7 | 0 | 0.49 | 79.58 | 1.14 | 5.70 | 271.85 |
| −200 | 30 | 0 | 7 | 4 | 0.48 | 79.59 | 4.42 | 9.29 | 242.91 |
| −200 | 30 | 0 | 7 | 0 | 0.49 | 79.59 | 1.18 | 5.77 | 270.60 |
| −100 | 15 | 0 | 4 | 0 | 0.44 | 79.51 | 3.09 | 7.13 | 231.33 |
| +400 | 0 | 0 | 7 | 0 | 0.34 | 79.69 | 4.88 | 7.13 | 168.54 |
| −200 | 30 | 0 | 4 | 2 | 0.46 | 79.58 | 2.84 | 7.35 | 259.25 |
| −300 | 30 | 0 | 7 | 2 | 0.54 | 79.66 | 2.63 | 7.60 | 259.62 |

In the +400 repeat, trim at the start of the power increase was +0.34. In the earlier failure it was +0.50. In the −300 descent, trim at power was higher, +0.54, but it began decreasing within 2.63 s. A large initial displacement alone does not establish that the earlier late response has been reproduced. Zero travel time in the table means the pilot made a single lever change.

Both LVL exercises passed. Starting in a coupled left turn at −14.11° and about −490 ft/min, the airplane lost 22.92 ft. From a right turn with the autopilot initially off, at +14.86° and about −496 ft/min, it lost 22.10 ft. Both ended within one degree of level and 8 ft/min of zero.

The delayed-power go-arounds passed the separate [guidance checks](../../tools/sr20g6/afcs_limited.py). Full flap reached 60.82 kt, with 14.74 ft lost after intervention. Half flap reached 65.85 kt and lost 48.48 ft. At half flap three tachometer samples read above 2,710, peaking at 2,710.72 RPM. The samples immediately outside this interval were 0.408 s apart. This duration is short of the [lower warning timer](../../tools/sr20g6/cas.md). The brief excursion still belongs in the record. The delayed-power exercise does not impose the tighter target of the separate three-second lever test.

### VS recoveries on 1.39Z

All eleven flights passed the extended [recovery checks](../../tools/sr20g6/afcs_recovery.py) on replay of their logs and captures. Each used a new offshore entry, 2600 lb, clean, at idle through the indicated wait after protection began. The last entry used 6200 ft to retain the original altitude stop. Ground and runway data do not enter this comparison. The earlier [late-return cases](#vs-response-and-altitude-hold-on-139y) prompted a correction during sustained fast deceleration and a check for a stable reference before returning pitch control.

Times use simulator seconds. Settle is the delay before bringing the power back to idle. Ramp of zero means one lever movement at recovery. Trim is the simulator's normalized value at power application. Trim delay ends at the first decrease exceeding 0.003. Return ends when the active intervention clears. Peak is the largest vertical speed above the selected rate from power application through the last recovery observation.

| VS ft/min | Start ft | Settle s | Wait s | Ramp s | Trim | Low kt | Trim delay s | Return s | Peak ft/min |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| +400 | 6000 | 0 | 7 | 0 | 0.35 | 79.55 | 5.19 | 8.32 | 146.39 |
| −100 | 6000 | 15 | 7 | 0 | 0.44 | 79.52 | 1.28 | 6.27 | 260.70 |
| −200 | 6000 | 30 | 7 | 2 | 0.48 | 79.58 | 3.01 | 7.71 | 251.57 |
| 0 | 6000 | 0 | 7 | 0 | 0.41 | 79.54 | 4.68 | 9.13 | 190.02 |
| +200 | 6000 | 0 | 7 | 0 | 0.38 | 79.57 | 5.11 | 9.03 | 163.16 |
| −300 | 6000 | 0 | 7 | 0 | 0.54 | 79.66 | 1.05 | 6.39 | 268.18 |
| −200 | 6000 | 30 | 7 | 0 | 0.48 | 79.58 | 1.10 | 5.61 | 273.47 |
| −200 | 6000 | 15 | 7 | 0 | 0.49 | 79.58 | 0.84 | 5.51 | 276.21 |
| −100 | 6000 | 15 | 4 | 0 | 0.44 | 79.52 | 3.08 | 7.37 | 230.34 |
| +400 | 6000 | 0 | 7 | 0 | 0.35 | 79.63 | 5.00 | 7.75 | 156.93 |
| −300 | 6200 | 30 | 7 | 2 | 0.54 | 79.66 | 2.63 | 8.02 | 256.50 |

The last images were at least 20 seconds after adding power and eight seconds after release. Peak excess stayed below the project's 350 ft/min check in every flight. The two +400 trials had minimum speeds of 79.55 and 79.63 kt. The highest observed rebound was 276.21 ft/min. These passes include the previous command schedules. They do not rule out every episode of slow native trim response. The simulator trim channel and the cockpit's ELE indication are separate measurements.

### Independent LVL modes in the recordings

The [private recorder analysis](../../tools/sr20g6/reference_guidance.py) uses the [Garmin recording fields](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=503) and the same deduplication, clock and fix rules as the engine comparison. A fresh analysis covered 14,262,712 one-second samples from 5,135 files on three systems. Run it with one `--recordings` argument per collection and a fresh `--out` file. The report omits locations, times of day, file names, identifiers and unfamiliar labels.

An event requires at least four consecutive seconds of coupled LVL/LVL followed by at least five seconds of the same new mode pair, still coupled. At the transition the airspeed must be 60–180 kt. The test accepts simultaneous replacements. In the 190 observed transitions from 156 files, one LVL mode always remained. Counts are events and may include repeated exercises on one flight. Time under observation stops at the end of a continuous recording or a further change.

| Active lateral/vertical modes | Events | Files | Systems | Median observed seconds |
| --- | ---: | ---: | ---: | ---: |
| HDG/LVL | 121 | 104 | 2 | 37 |
| GPS/LVL | 21 | 20 | 2 | 35 |
| LVL/FLCIAS | 20 | 20 | 2 | 24.5 |
| LVL/VS | 16 | 15 | 2 | 23.5 |
| LVL/ALT | 10 | 9 | 1 | 24.5 |
| VOR/LVL | 2 | 2 | 1 | 175.0 |

The HDG/LVL intervals had a median of their within-interval vertical speeds of +0.74 ft/min. The LVL/ALT, LVL/VS and LVL/FLCIAS groups each had a median roll command of zero. The [Garmin mode description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=436) shows coupled entry and allows subsequent mode selection. These recordings distinguish what happens to the remaining axis. They do not establish a keypad lamp pattern, what the pilot pressed, or a subsecond transition order.

### Coupled GA reference

The same scan required six seconds before an observed transition to GA/GA, a preceding median descent faster than 200 ft/min, and eleven GA/GA samples beginning at the change. Airspeed at onset had to be at least 62 and below 145 kt. Absolute bank had to stay below 80° in the window and below 16° from two seconds before through three seconds after onset. This selects sustained, nearly wings-level go-arounds. It omits interrupted or shorter selections.

Of 124 qualifying transitions, the recorder's AP field was zero in 78, one in 40 and unclassified in six. The 40 coupled events came from 38 files. All showed AP engaged at the prior sample and through +10 s. Earlier guidance included 26 GPSa/GP and 11 LOCa/GS pairs. The recorder pitch command reached 7° at the first GA sample in 37 cases and at every sample from +1 s onward in all 40. The field does not measure the on-screen motion of the bars. The [coupled GA supplement](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=29) describes continued AP coupling.

Medians are over transitions, aligned at the first GA sample. Power is the fraction reported by the recorder. The pitch command and aircraft attitude are separate.

| s | Pitch cmd ° | Pitch ° | VS ft/min | GPS ft/min | KIAS | RPM | MAP inHg | GPH | Power fraction |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| -1 | −3.40 | −3.23 | −510.42 | −521.65 | 98.80 | 2473.20 | 12.69 | 7.11 | 0.20 |
| 0 | 7.00 | −3.05 | −499.21 | −515.70 | 99.58 | 2471.25 | 14.24 | 7.33 | 0.24 |
| 1 | 7.00 | −1.67 | −495.67 | −460.65 | 99.97 | 2494.55 | 24.25 | 10.37 | 0.56 |
| 2 | 7.00 | −0.24 | −412.12 | −194.90 | 100.86 | 2494.65 | 27.68 | 14.10 | 0.80 |
| 3 | 7.00 | 1.63 | −263.29 | 139.75 | 101.31 | 2504.85 | 28.54 | 16.28 | 0.86 |
| 4 | 7.00 | 3.40 | −106.52 | 442.90 | 101.94 | 2641.45 | 28.62 | 18.23 | 0.92 |
| 5 | 7.00 | 5.21 | 124.13 | 742.15 | 101.90 | 2646.25 | 28.60 | 18.96 | 0.92 |
| 6 | 7.00 | 6.46 | 397.87 | 1003.90 | 101.44 | 2665.30 | 28.59 | 19.45 | 0.93 |
| 8 | 7.00 | 7.18 | 891.23 | 1313.00 | 99.39 | 2663.20 | 28.56 | 19.92 | 0.93 |
| 10 | 7.00 | 6.86 | 1212.92 | 1301.20 | 97.22 | 2663.30 | 28.49 | 19.93 | 0.93 |

The median first positive GPS rate came at +3 s, the recorded vertical speed at +5 s. Median pressure altitude loss was 12 ft with quartiles 6 and 16.5 ft. Power timing, mass, flap selection, winds, altitude and recording lag limit direct comparisons. The first clean simulated ILS runs entered GA near 128 kt, well above the recorded interquartile range of 96.46–105.84 kt. Their capture and annunciation results do not test the same energy state.

### Raw ILS and loss of signals on 1.39Z

Two [instrumented approaches](../../tools/sr20g6/afcs_ils.py) used
the simulator's NAV1 localizer and glideslope. The first two setup
attempts had armed APR too early. During a frequency change the CDI
passed through center en route to full deflection and LOC captured
before the observer saw the armed state. The observer now requires
both CDI indications, the station identifier, heading hold and altitude
hold to agree continuously off the beam before arming. The two completed
flights showed the complete HDG ALT, LOC ALT, LOC GS and coupled GA
sequence, with the armed modes checked in the images. The longer run
captured 3,000 ft with 8.5 ft of overshoot.

On each of four fresh approaches the observer interrupted a stable descent
near 1,900 ft. In each case X-Plane retained AP and reverted to ROL PIT.
The station ID, both GS flags, the selected CDI and the autopilot modes
distinguish the cases.

| Interruption | Identifier | Selected source | Remaining lateral signal | ALTS |
| --- | --- | --- | --- | --- |
| GS alone | Retained | NAV1 | Localizer within 0.03 dot | Armed |
| Localizer | Lost | NAV1 | Invalid | Off |
| NAV1 receiver | Lost | NAV1 | Invalid | Off |
| Change to GPS | Retained | GPS | Localizer deselected | Off |

The first case failed the surviving-axis check. The other three
returned to wings level. The three repaired signals did not cause an
uncommanded recapture in the observation window. The PFD highlighted
ROL PIT in yellow in all four cases. Compare the
[affected axis and lost mode indication](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412),
[PIT altitude arm](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=413)
and [manual source change](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431).
The guide documents roll reversion for the manual change. It does not
specify the same signal-failure annunciation in that case.

### Engine power indication on 1.39 AB

[POH 7-36](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=262)
names five inputs to indicated power. The
[display model](../../crates/sr20g6-core/src/eis/indication.rs) uses MAP,
OAT, pressure altitude, RPM and fuel flow. Shaft power, thrust, propeller,
fuel consumption and condition logic are unchanged. The fitted coefficients,
lag and fallback limits are simulation choices. See
[the instrument description](../../tools/sr20g6/eis.md#percent-power).

[Reference analysis](../../tools/sr20g6/reference_indication.py) processed
14,262,712 seconds from 5,135 usable recording files. Disjoint nine-sample
windows within continuous segments needed a spread below 50 RPM, 0.35 inHg
and 0.45 GPH. Of 1,141,065 such windows, 1,083,574 in 3,152 files were in
range. The fit excluded the zero floor, and the scoring included it. With
each of three systems withheld in turn, the predictions from the other
two were within one displayed point 99.812%, 99.656% and 99.165% of the
time. Mean absolute errors on those groups were 0.481, 0.338 and 0.447
percentage points. The recordings are unequally distributed.

The following numbers come from replay through the
[compiled estimator](../../crates/sr20g6-core/examples/indication.rs)
using all three systems in calibration. The first three error columns
use unrounded estimates in percentage points. The last checks the
rounded number against the recorded integer.

| Sample | Count | Mean absolute | 95th absolute | Worst | Within one |
| --- | ---: | ---: | ---: | ---: | ---: |
| Steady windows | 1,083,533 | 0.327 | 0.792 | 3.306 | 1,082,077 |
| Steps over 6 points, before lag | 216,277 | 3.290 | 10.495 | 59.108 | 86,458 |
| Same steps, with lag | 216,277 | 2.280 | 7.167 | 49.036 | 109,719 |
| Three quieter seconds later | 47,322 | 0.412 | 1.134 | 6.273 | 46,069 |

The fuel plausibility guard rejected another 41 steady observations.
The maximum absolute error in the steady sample occurred above 2,600
RPM. The step selection uses the difference between successive estimates.
Each of the three quieter steps must be under two points. At 1 Hz the
actual lever motion between observations and the timing of individual
channels are unknown. Abrupt changes remain less reliable. This analysis
checks an indication given recorded inputs. It cannot measure the
airplane's delivered power or validate the simulator's engine inputs.

### Using NAV before APR on 1.39Z

With NAV alone the PFD showed white LOC, then green LOC and green ALT.
The [two independent mode checks](../../tools/sr20g6/afcs_ils.py)
verified the actual photos and the intervening flight. In the first,
ALT held for 116.76 s after capture with a maximum difference of 2.19 ft
from 2,000 ft. Both needles continued moving. At the end the lateral
deviation was −0.006 dot and the glideslope had passed center to +0.79
dot. GS never armed. In the second, pressing APR after LOC capture
retained LOC, armed GS and captured it 98.85 s after LOC. The ensuing
coupled GA lost 22.1 ft from a 128 kt entry.

On the same build, protection triggered in a 14.4° left bank in ALT and
a 14.0° right bank in VS. ALT leveled the wings, lost 140 ft from the
trigger and returned to the turn with 16.9 ft of overshoot. In VS the
turn continued, with 149 ft of loss and a 217 ft/min overshoot. The minimum
speeds were 71.35 and 79.66 kt respectively. These independent trials
exercise the distinction between critical and noncritical modes.

The six interruptions in this session also passed. Both ALT and VS
were tested separately with a pilot disconnect, a simulated loss of
servo power and a deliberate change of mode. These checks read the
actual director, servo and protection state after each interruption.

### Separate LVL axes on 1.39 AA

Eight turning descents used the blue button. Each pair used a coupled
entry to the left and a manual entry to the right. The simulator acquired
both axes and held them for the observation. The first new active mode
then replaced one reference. The [observer](../../tools/sr20g6/afcs_level.py)
checked the AP, controller lamps, bugs, both PFD mode cells, the steady
interval and the second selection on the saved flights.

| First selection | Remaining LVL | Second selection | Result |
| --- | --- | --- | --- |
| HDG | pitch | ALT | 2 of 2 |
| ALT | roll | HDG | 2 of 2 |
| FLC | roll | HDG | 2 of 2 |
| VS | roll | HDG | 0 of 2 |

Both VS selections fell back to PIT with ALTS armed. X-Plane was
already using VS at zero for pitch LVL. Another VS press switched that
channel off. The observed PIT indications were correct for the resulting
native state but the selected mode was wrong. Keep the failures with the
six successful checks.

The [guide's VS description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=416)
and [16 recorded LVL/VS selections](#independent-lvl-modes-in-the-recordings)
support synchronizing the existing channel to current vertical speed.
Traces and screenshots can establish this in the simulation. The
one-second recording does not establish the pilot's key sequence.

### BAT 1 current after starting

The [post-start reader](../../tools/sr20g6/reference_charge.py) examined 5,135
files on three systems, with 14,262,712 recorded seconds. The same
deduplication and clock rules apply as for [flight guidance](#independent-lvl-modes-in-the-recordings).
Pass `--recordings` once per collection and `--out` with a new file.
The report contains aggregates only. The current samples are engine
monitor readings. There is no crank-current probe or measured capacity.

The search found 588 candidate starts. It requires stable discharge at
rest before firing and a subsequent regulated Main 1 supply. Time zero
follows the last sampled discharge below −0.5 A with Main 1 below 26.5 V.
The regulated reading arrives 6–13 seconds later. For the comparison,
keep only starts with 10–30 °C outside air, oil at 45–90 °F, 600–1,750 RPM
just before charging and at least two minutes of coverage, including a
sustained return to positive current. Use three-second medians starting
at +3 s. The 190 events include repeated use of the same batteries.
The broader set and hot restarts are different populations.

| Seconds | Events | 10th / median / 90th percentile, A | Prior model, A | Revised estimate, A |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 190 | 5.59 / 9.65 / 16.52 | 11.31 | 9.96 |
| 15 | 190 | 4.70 / 7.10 / 10.12 | 8.57 | 7.09 |
| 60 | 190 | 1.90 / 3.15 / 5.33 | 3.02 | 3.27 |
| 120 | 190 | 1.40 / 2.40 / 4.73 | 0.75 | 2.48 |
| 300 | 181 | 1.10 / 2.00 / 3.70 | 0.53 | 1.94 |
| 1,200 | 140 | 0.70 / 1.20 / 1.91 | 0.33 | 1.18 |
| 2,700 | 105 | 0.40 / 0.70 / 1.26 | 0.33 | 0.62 |

Both curves use the same approximate starting point from the earlier
stationary simulator test, 97.85% remaining and 0.14 Ah of recent draw.
They assume ample charge current. The revised estimate uses two decays
with time constants of 24 and 1,400 seconds and initial amplitudes of
8 and 2 A. See [the circuit implementation](../../tools/sr20g6/electrics.md#starter-recovery-in-139-ae).
The constants and the starting point are model choices. They are not
specified battery characteristics.

| Data used for scoring | Starts | Windows | Mean absolute error before / after, A | 95th percentile before / after, A |
| --- | ---: | ---: | ---: | ---: |
| All systems, fitted | 190 | 3,293 | 1.80 / 1.27 | 5.05 / 4.35 |
| First system held out | 63 | 1,097 | 2.04 / 1.72 | 5.75 / 6.21 |
| Second held out | 4 | 75 | 1.36 / 0.93 | 3.08 / 2.20 |
| Third held out | 123 | 2,121 | 1.69 / 1.33 | 4.71 / 4.08 |

Each held-out row refits both terms on the other two systems. Longer
records contribute more windows. Mean error declined in all three
comparisons, but the 95th percentile increased on the first system, and the second group has only four starts. Timing differences
between channels, recent use, temperature, charging capacity and battery
condition can all affect individual readings. This comparison cannot
establish an endurance rating or an individual aircraft's health.

### ILS signal loss on 1.39 AC

The [approach monitor](../../plugins/sr20g6-field/src/instruments/approach.rs)
observes an established LOC and GS capture. If a GS failure causes X-Plane to
drop a still valid LOC, the monitor can request native NAV once.
This requires the original receiver, tuning, identifier and course, with
a live, centered localizer. Pilot inputs, uncertain signals and conflicting
guidance inhibit that request. The monitor can also restore the selected
altitude arm for PIT. It never switches on the servos.

All six [simulator approaches](../../tools/sr20g6/afcs_ils.py) passed
offline checks of the captures and traces. AP stayed engaged and ALTS
armed in each recovery. Each row represents a fresh intercept and descent.

| Change | Active lateral | Active vertical | Yellow lost mode indications |
| --- | --- | --- | --- |
| GS failed | LOC | PIT | GS |
| Localizer failed | ROL | PIT | LOC and GS |
| Receiver failed | ROL | PIT | LOC and GS |
| Pilot selected GPS | ROL | PIT | None from the monitor |
| GS failed, pilot selected VS | LOC | VS −600 ft/min | GS until VS |
| Receiver failed, pilot selected VS | ROL | VS −600 ft/min | GS until VS, LOC continues |

On both GS failures the monitor made one NAV request. The first
samples confirming the active LOC selectors, valid deviation and NAV
lamp arrived by 0.311 and 0.294 s after the last pre-failure sample.
There is a brief interruption while the simulator changes modes. The
other four runs made no NAV request. Lost mode timers run for ten
seconds unless a new mode is selected on the affected axis. The images
include both phases of the flash and the settled state after expiry. Repairing a
signal did not reselect the lost mode during observation. These checks
cover one NAV1 approach geometry and a limited number of failures.
See [Garmin's mode reversion rules](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=412).

### Coupled go-around at about 102 kt

The [raw ILS test](../../tools/sr20g6/afcs_ils.py) now has two slower
entry profiles. Each starts a coupled approach with 2,600 lb nominal
weight. After selecting GA, the pilot advances the lever to 96% over
about two seconds. Reported pitch
is aircraft attitude. The FD column measures time until the displayed
pitch command first reaches 6.95°, distinct from the 7° mode target.

| Trial | Flaps | Initial KIAS | Initial ft/min | Altitude lost, ft | Positive vertical motion, s | Positive pilot VSI, s | FD, s | Pitch at 6 / 8 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AA | 0% | 101.42 | −478 | 15.78 | 3.17 | 3.78 | 3.53 | 5.65° / 6.26° |
| AB | 0% | 101.84 | −480 | 16.04 | 3.10 | 3.86 | 3.59 | 5.64° / 6.25° |
| AA | 50% | 101.69 | −488 | 17.08 | 3.35 | 3.99 | 5.64 | 3.46° / 5.43° |
| AB | 50% | 101.74 | −488 | 17.02 | 3.33 | 3.99 | 5.65 | 3.49° / 5.40° |

All four passed the mode, display and recovery checks, the first two
on replay and the next two during the flight sessions. The recorded
[40 coupled entries](#coupled-ga-reference) had a median 12 ft of
loss, first positive GPS rate at 3 s and recorded VSI at 5 s. Their
median pitch at 6 and 8 s was 6.46° and 7.18°. In the simulations
the first positive vertical motion is from local velocity. Their
VSI turned positive sooner, and the 50% profiles reached less pitch
and lost slightly more altitude than the recorded upper quartile.
Initial attitudes were about −0.3° and −4.6° respectively. The recordings
lack the flaps and weight needed for a closer match. The recorded
pitch command channel and the simulator's moving director bars may
also have different response times. These differences remain open.

### Takeoff selections and the 400 ft transition

The [SR20 AFMS 11934-S57 p. 22](https://static1.squarespace.com/static/61e8689eb4140c0b7f6bdf89/t/68fba6e7a1b1472faa340d81/1761322727855/GFC%2B700%2BPerspective%2B%2BAFMS.pdf#page=22)
describes the ground arming option for software 2647.N1 and later.
The [Perspective+ guide pp. 431–433](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431)
distinguishes two uses of 400 ft. The selected altitude must be at least
400 ft above the aircraft at TO selection for automatic ALTS. Ground
selections of HDG or NAV and FLC become active at 400 ft AGL. FLC
uses the current airspeed at that transition.

The [recording reader](../../tools/sr20g6/reference_guidance.py) found
333 initial mode changes in a climb following at least ten seconds of
TO on both axes and a recent ground roll. Of those, 38 went directly to
HDG and FLC in 33 files across all three systems. AP was off in both
adjacent samples on every one. Median previous pitch command was 7°,
airspeed 86.84 kt and pressure height gain 391.75 ft. The middle half
of gains spanned 383.5 to 396.4 ft. Of the 38, 35 gained 350–450 ft
and 37 retained the new modes for at least five samples. Only three
went directly from TO to GPS and FLC. A one-second log does not show
exact button timing. Pressure gain above the last slow roll samples
is only a proxy for AGL.

With [the parked controls](../../tools/sr20g6/afcs_director.py) on
1.39 AB, HDG appeared in white while both TO cells stayed green. FLC
replaced vertical TO immediately and set 80 kt. Selecting NAV with no
GPS leg reverted the lateral channel to ROL. The
[flight observer](../../tools/sr20g6/afcs_departure.py) then used
KCDW, a 3,000 ft selection, the existing 3,150 lb takeoff pilot and
independent pitch, roll and yaw input axes. The FD did not drive the
aircraft. Servos stayed off. Global joystick and AFCS overrides stayed clear.

With HDG alone on AE, the last lateral TO sample was at 397.02 ft
AGL and the first HDG at 400.18 ft. TO pitch stayed at 7°. With HDG
and FLC the lateral handoff occurred at 401.01 ft. The 80 kt reference
was already active on the ground and stayed there at 95.82 kt actual
airspeed. With no pilot selection both axes remained in TO past 525 ft.
With a
valid GPS Direct-To leg, NAV instead captured on the runway. The
heading mode, GPS source, NAV status and lamp confirmed capture
before brake release. The host therefore handles the HDG transition but needs
help deferring FLC and valid GPS selections.

### Simulator power readouts on 1.39 AB

The first cruise setup after an ILS session exceeded the 20° bank
guard at 5.56 s. The pre-load compass showed 0° with the previous
airspeed still present. Heading hold then turned away from the first
live heading. [The trial setup](../../tools/sr20g6/trial.py) now waits
for a moving flight sample on 1.39, issues HDG SYNC and checks the
pilot dial against that sample before selecting heading hold. It uses
the existing destination-test check and leaves the cruise site,
weather corrections, engine model and acceptance limits alone.

The [power observer](../../tools/sr20g6/power_card.py) measured
indicated power and shaft power separately. I read the PFD with the
flight paused and running, the MFD strip and the full Engine page.
The four displayed numbers agreed in each case. The column headed
EIS shows the unrounded value from the paused PFD capture. Shaft %
is the plugin estimate at that instant. The first six rows use
2,600 lb and show true airspeed in knots. The last two use 3,150 lb
and show climb rate in ft/min. The error column compares that flight
result with the interpolated POH expectation. ISA deviation, MAP,
RPM and flow are measured averages over the preceding flight window.

| PA, ft | ISA Δ, °C | MAP, inHg | RPM | GPH | KTAS or ft/min | Error % | Shaft % | EIS % | All four displays |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6,000 | 0 | 22.31 | 2,500 | 10.97 | 143.77 | −0.18 | 66.28 | 68.01 | 68 |
| 6,000 | 0 | 17.86 | 2,500 | 8.35 | 123.84 | +0.90 | 48.10 | 49.20 | 49 |
| 2,000 | 0 | 24.93 | 2,500 | 12.26 | 143.62 | −0.33 | 73.11 | 74.49 | 74 |
| 6,000 | 0 | 23.41 | 2,700 | 14.06 | 152.59 | −0.91 | 77.89 | 79.76 | 80 |
| 6,000 | +23.24 | 22.33 | 2,500 | 10.51 | 145.08 | +0.13 | 63.72 | 65.49 | 65 |
| 6,000 | −24.30 | 22.30 | 2,500 | 11.60 | 141.06 | −0.93 | 68.41 | 70.66 | 71 |
| 2,000 | 0 | 26.66 | 2,700 | 18.97 | 728.00 | −0.31 | 86.31 | 89.76 | 90 |
| 8,000 | 0 | 21.46 | 2,700 | 16.09 | 389.93 | −2.33 | 68.56 | 73.14 | 73 |

All eight runs met their existing performance criteria. The greatest
observed setup bank was 0.68°. The checks establish agreement between
display paths and the plugin. Only the recorded aircraft comparisons
above independently test whether the indication resembles the real
instrument. These eight readings do not establish transient accuracy.

### Controller comparison in the desktop trainer

With SR20 selected on both displays and no active GPS leg, the
GMC 707-20 FD button produced green ROL and PIT. Pressing HDG resulted
in green HDG and PIT. Pressing NAV left those indications in place,
with no GPS arm. AP stayed off. This is consistent with the need for
a valid course in the [Perspective+ navigation
modes](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=420).
This was an airborne selection. It does not demonstrate a ground TO
transition.

The controller triangles remained white both before and after FD and
HDG became active. They cannot resolve how real button lamps should
behave during arming. Retain the existing cockpit indication of
active modes. The trainer was in an unusual attitude with unusable
altitude in this run. Exclude it from airspeed, bank, altitude and
FLC capture comparisons. The two displays were returned to the original
airframe, the three changed files were backed up and restored, and the
same 39 files matched their original checksums.

### Ground modes and the first takeoffs on 1.39 AF

Ten parked selections passed the [capture checks](../../tools/sr20g6/afcs_director.py)
when scored offline. White HDG, GPS and VOR appeared to the left
of the green lateral TO. White FLC followed ALTS. A second FLC
press cleared the arm. A direct ALT selection released FLC. Tuning
the simulator's TEB VOR, selecting NAV and FLC and pressing NAV
again removed the VOR arm and retained FLC. The receiver, source and
OBS were restored. The initial series stopped in the sixth test
when the older parking-brake dataref fell from 0.97008 to 0.96967.
The GPS check was repeated on a fresh idle entry. Keep the 0.97
requirement and take a fresh parked entry after three sequences.

Ten of twelve takeoff recordings passed the independent [mode and
reference checks](../../tools/sr20g6/afcs_departure.py). The
unchanged, canceled and single-axis cases retained vertical or
lateral TO where no replacement had been requested. In the paired
test the plugin requested FLC at 400.07 ft and sampled 95.82 kt,
also read back from the speed selector. Both HDG and FLC showed
active at 401.66 ft. With GPS and FLC, both requests occurred at
400.06 ft. The GPS-only request occurred at 400.14 ft. A network
read spanned that frame and reported 399.96 ft and active GPS
together. Use the captured request height for that comparison.

Two exceptions matter.

- The empty-course flight inherited the previous Direct-To after
  an aircraft reload. The active course was real in the simulator.
  This cannot count as an invalid NAV check. Require a blank
  identifier, no active destination, GPS selected and both course
  flags absent before an empty-course test.
- With HDG followed by NAV and FLC the PFD correctly showed GPS.
  At 397.99 ft GPS was pending. At 401.33 ft HDG was active and
  one cancellation had been counted without a GPS request. HDG
  remained active beyond 525 ft. The reverse order passed. This is
  a mode-selection failure even though the ground display looked
  correct.

### Voltage changes in the recordings

The [comparison](../../tools/sr20g6/reference_bus.py) uses the two
recorded voltages V1 and V2 and the recorded current. Those channels
move consistently with M1, M2 and BAT 1 in the [SR20 power distribution
diagram](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=273).
The [published regulator settings](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=272)
are 27.7 and 28.7 V. Neither switch positions nor failure causes can
be identified from these voltages alone.

As in the engine and guidance comparisons, the analysis covers 5,135
files on three systems. The 33,226 uninterrupted sections contain
14,262,712 seconds. Reduce each eligible run to medians, each file
to a median within its group, and report the median across files.
A file can supply more than one type of observation. All classes
use consecutive samples. The row called cruise requires 60 seconds
above 105 kt indicated and 150 °F oil, at 2,300–2,600 RPM. It has
no regulator setpoint requirement.

| Observed condition | Files | V1, V | V2, V | V1 − V2, V | Current, A |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stopped, oil at or below 90 °F | 1,700 | 24.60 | 23.90 | +0.70 | −5.8 |
| Stopped, oil at or above 140 °F | 727 | 25.30 | 24.70 | +0.60 | −6.7 |
| Cruise | 2,734 | 27.70 | 28.70 | −1.00 | +0.6 |
| Airborne, both channels near regulation | 2,772 | 27.70 | 28.70 | −1.00 | +0.6 |
| Airborne, V1 regulated and V2 lower | 31 | 27.70 | 27.00 | +0.70 | +0.9 |
| Airborne, V2 regulated, V1 below 26.8 V and discharging | 6 | 25.55 | 28.65 | −3.15 | −2.3 |

Each airborne voltage group requires 30 seconds above 80 KIAS,
55 kt groundspeed and 1,800 RPM. Grouping by whether V2 is below
a regulated V1 imposes no particular diode drop. The 10th–90th
percentile separation in those 31 files was 0.65–0.80 V. Each
system's median was 0.70 V. The six files in the last row came
from only two systems. Keep that evidence separate from a commanded
switch failure. The flight data cannot confirm individual breaker
states, relay operation or CAS timing.

For stopped-engine samples, require at least 15 seconds below 20 RPM,
1–30 A of discharge and below 3 kt when speed is available. The
[full battery benchmark](../../crates/sr20g6-core/src/elec/model.rs)
is 25.7 V plus signed current times 0.038 Ω, including the two short
links to M1. Its median overestimate was 0.795 V in the cooler group
and 0.060 V in the warmer group. Oil temperature is a grouping variable.
The recorder does not establish battery temperature, recent charging
history, state of charge or remaining capacity.

The reader also compares five seconds on either side of a switched
load, excluding five seconds around the change. It requires quiet
current and voltage on each side, at least 2 A of net change and no
large intervening pulse. No window can contribute twice. Voltage
polarity is not used for selection.

| Current change | Files | Events | Median ΔA | ΔV1/ΔA, mV/A | ΔV2/ΔA, mV/A | Median absolute V1 error at 38 mV/A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Load applied | 121 | 125 | −5.3 | 43.48 | 51.72 | 0.039 V |
| Load removed | 171 | 174 | +5.3 | 42.55 | 52.08 | 0.054 V |

The simulator's 38 mV/A lies inside the 10th–90th percentile range
for V1 in both directions. The load changes alone are too small to
explain the cooler group offset. Keep the full-battery reference
for reproducible performance and reserve tests.

### Preserving departure test conditions

The paused simulator can show 1.00 on both brake commands and
zero on applied wheel pressure after idle restores the original
valve. The first additional pressure check stopped there. The
[parked observer](../../tools/sr20g6/afcs_ground.py) still requires
both commands at least 0.97. A separate run stopped at 0.044 m/s
while the pressure was building. The revised test requires less
than 0.02 m/s both at entry and before touching the avionics.
During hydraulic fill only, allow less than 0.10 m/s with
the throttle at idle and the valve open. Require 0.97 applied
pressure within one second. Lower pressure later on stops
the exercise.

The aircraft used the normal runway script until the need to
control the three axes separately with an active flight director.
That test option on AF changed the takeoff script digest, which
the previous [runway history test](../../tools/sr20g6/tests/test_runway_limits.py)
correctly rejected. AF and the first AG build failed this test.
Keep the new script identity separate even for normal runway runs.
Verify the source for the earlier 10% pair by reversing only the
optional control changes, checking the old digest, then checking
the original 5% and 7% source as before. All three digests are
pinned. No original records or scores are rewritten.

### Selector, source and airspeed checks on 1.39 AF

At the test runway the indicated altitude was 178 ft. Check the
[selector and course probes](../../tools/sr20g6/afcs_director.py)
using both the captured white labels and the native armed modes.

- A setting of 500 ft before TO did not arm ALTS. Turning it one
  click higher to 600 ft armed it. Starting at 600 ft armed ALTS
  immediately. A subsequent change back to 500 ft retained that arm.
  These are the native selector results. The threshold check applies
  at entry. The guide does not describe every subsequent detent.
- Changing the source from GPS to VLOC with GPS and FLC pending
  cleared GPS only. Returning to GPS left FLC alone. A new selection
  was needed. With HDG then NAV then NAV, white HDG came back on AF
  after canceling GPS. This confirms a latent second selection.
- A blank GPS on the first takeoff produced one invalid selection.
  Both modes stayed in TO to 525 ft with no request. Without TO,
  FD then HDG then NAV switched from green HDG to yellow ROL with
  PIT still active. That last result differs from the
  [desktop trainer](#controller-comparison-in-the-desktop-trainer).
- At 3,150 lb, targeting 87 kt in the HDG/FLC test gave a request
  at 400.11 ft at 87.03 kt. With GPS/FLC and a 92 kt target the
  requests were at 400.36 ft at 91.95 kt. Each indicated reference
  matched its selection. The [departure script](../../tools/sr20g6/afcs_departure.py)
  controls the aircraft independently of both bars.
- At 2,600 lb and forward CG the standard runway profile crossed
  50 ft near 72.9 kt. The initial climb test stopped at 53.08 ft,
  72.90 kt and 14.0° pitch. Retain that stop, the 74 kt guard and
  the original runway technique. A separate `--light-entry`
  option for these systems exercises alone sets the pilot's cue
  to 64.5 kt, initial pitch input coefficient to 0.45 and climb
  target to 7.8°. Do not use the result for distance scoring.

### Replacing a departure selection on 1.39 AG

The [pilot mode monitor](../../plugins/sr20g6-field/src/instruments/departure.rs)
now accepts one ground lateral selection at a time. It issues
only the last eligible one. With valid GPS, pressing HDG, NAV,
then NAV left lateral TO alone. In the preceding test the second
NAV press re-exposed the old HDG arm. The new HDG label matched
the earlier native label exactly in all 53 × 18 RGB pixels in the
same pilot popup. These are pixels on the screen. They cannot
establish the behavior of the physical pushbutton or lamp.

Six parked sequences passed the independent checks. The first
attempt to start the fourth sequence stopped on brake fill. It
was repeated on a new idle entry. On the coupled empty GPS test
at 6,000 ft, all 15 observations over 6.5 seconds showed ROL,
ALT and servos engaged. The capture shows yellow ROL. The script
restored HDG, entered a temporary KLAX Direct-To and confirmed
native GPS capture. The receiver exercise subsequently observed a roll
reversion on loss of both receivers. An empty NAV press and
loss of a previously tracked leg are different cases.

All ten [takeoff sequences](../../tools/sr20g6/afcs_departure.py)
passed on replay of their telemetry. They covered both orders
of HDG and NAV, both orders of HDG and FLC, HDG alone, canceling
both selections, target airspeeds of 87, 92 and 96 kt, and 2,600 lb
forward and 3,150 lb aft cases. The decisive examples follow.

| Before liftoff | Weight, lb | Selection height, ft AGL | Active through 525 ft | FLC reference, kt |
| --- | ---: | ---: | --- | ---: |
| HDG, NAV, FLC | 3,150 | 400.09 | GPS, FLC | 95.82 |
| NAV, HDG, FLC | 3,150 | 400.21 | HDG, FLC | 95.82 |
| HDG only | 3,150 | 400.31 | HDG, TO | — |
| Cancel both | 3,150 | — | TO, TO | — |
| HDG, NAV, FLC | 3,150 | 400.08 | GPS, FLC | 87.04 |
| HDG, FLC | 2,600 | 400.14 | HDG, FLC | 96.83 |
| NAV, FLC | 2,600 | 400.08 | GPS, FLC | 86.59 |

The plugin recorded six HDG, three GPS and eight FLC commands,
all at 400.027–400.357 ft. The first HDG-only batch read 399.93 ft
and active HDG together. Its command was recorded at 400.31 ft.
The longest sampling gap in the ten flights was 0.153 s. The
two light entries reached a minimum of 74.21 and 74.20 kt
respectively during handoff. Keep the prior stopped case and
that narrow margin visible when repeating the exercise.

After the separate script identity check, the full Python suite
passed against both AF and AG, including 12 additional profile
checks. AG passed 502 Rust tests, the long electrical sweep and
292 compiled plugin scenarios. No physical force or sound was
assessed.

### Empty GPS course on 1.39 AH

The [NAV guard](../../tools/sr20g6/avionics.md#hdg-with-no-active-gps-course-in-139-ah)
changes one case seen in the installed trainer. With GPS as
the selected source and no leg, pressing NAV while the director
is in HDG should leave the heading mode alone. The pilot PFD
showed ROL FD PIT, then HDG FD PIT and still HDG FD PIT after
NAV. The counter increased once. With no leg on a separate
3,150 lb departure, lateral and vertical TO continued through
525 ft. No GPS request was sent.

On the [coupled check](../../tools/sr20g6/afcs_card.py), AG
left HDG for ROL on an empty NAV press. All 15 samples over
6.501 s showed the change. AH held HDG and ALT for 15 samples
over 6.581 s. The PFD read HDG AP ALT 6000 FT. The pilot bugs
were unchanged. The counter increased once.

On the same flight the simulator accepted a Direct-To, then
tracked the GPS leg. The source mask went from 3 to 1 to 3
to 2 to 0 to 3. Either working receiver kept GPS guidance.
With both practice faults active the autopilot continued in
ROL and ALT. Restoring both inputs left these modes alone.
Reselecting HDG brought back HDG and ALT. The host still
reported a valid destination, DME and TO flag under the
practice faults. This exercise does not establish how the
native flight plan behaves in a real signal outage.

On the ground at an indicated 178 ft, an altitude selection
of 500 ft before TO did not arm ALTS. Turning the selector
to 600 ft did. Starting at 600 ft and turning down to 500 ft
after TO left ALTS armed. This is distinct from the height
where lateral or speed selections take effect in a climb.

The next parked test stopped before its first button press.
Relocating from the offshore flight to the runway preserved the
destination with both course flags at FROM. The source-change
test requires TO. Keep this as an invalid setup. Re-enter from
a new runway session and do the airborne receiver test last.

### Full departure repeat on 1.39 AH

On a fresh runway load all 12 departures at 3,150 lb passed.
The [flight review](../../tools/sr20g6/afcs_departure.py)
checks the requested controls, preserved TO guidance, command
height, speed synchronization, mode changes and continuous
flight through 525 ft. The greatest sample interval was 0.147 s.
Use the plugin's command heights for the transition. The API
reads are batched and can span that frame.

| Keys before liftoff | Lateral after transition | Vertical after transition |
| --- | --- | --- |
| None, both cancelled or NAV without a leg | TO | TO |
| HDG | HDG | TO |
| FLC | TO | FLC |
| HDG and FLC in either order | HDG | FLC |
| NAV with a valid leg | GPS | TO |
| NAV and FLC, also HDG then NAV then FLC | GPS | FLC |
| NAV then HDG then FLC | HDG | FLC |
| FLC then NAV then NAV | TO | FLC |

The plugin issued four HDG commands at 400.053–400.204 ft, three
GPS commands at 400.284–400.489 ft and seven FLC commands at
400.035–400.489 ft. All seven FLC references were between 95.815
and 95.823 KIAS. The narrow speed range reflects the identical
standard-day entry and scripted pilot.

On the repeated source-change test the avionics indicated TO
on the runway and accepted NAV and FLC. Selecting the radio
instead of GPS cancelled the lateral request while the speed
request remained. Selecting GPS again left lateral TO intact.
The pilot had to request GPS again. These results use the
later software option for arming before departure, with the
original X1000 leg and guidance calculations.

The same session passed all nine parked mode checks. The NAV 1
receiver identified TEB at 108.40 MHz. The PFD showed the VOR
arm, then VOR and FLC. Pressing NAV again cleared only VOR.
The simulated receiver tuning, course and selector were
restored. This is a parked indication check. It does not
establish capture on a climbing VOR radial.

## Cruise EGT and Lean Assist on 1.39 AI

The [engine comparison](egt-1.39.md) separates recorded aircraft
data, replay of the display code and observations in X-Plane.
Use the trainer to check the page and its controls. Its running
engine was unsuitable as a temperature reference.

The systems plugin on AI starts with `81aa4d32e205` in SHA-256.
The aircraft file remains `165d9fccadf9`. The change affects
the indicated EGT on the Field displays and the temperatures
read by ASSIST. It leaves CHT, combustion, the governor and the
flight controls alone. The [six paired flights](egt-1.39.md#installed-cruise-indications-on-139-ai)
compared the same control schedules across AH and AI. The
largest observed airspeed difference was 0.017 KIAS.

The [slow and rapid sweeps](egt-1.39.md#lean-assist-at-two-sweep-rates)
start from separately stabilized flights. The slow sweep showed
a first cylinder and a last one. During the rapid sweep only
three peaks were confirmed. The Last label stayed blank.
Both captures use the existing legacy X1000 presentation.
A unique first is not reliable in the one-second aircraft
recordings. Do not use the observed simulator order as a check
on a particular engine.

### Ground checks and restoration on AI

The [stationary comparison](egt-1.39.md#stationary-starts-on-139-ai)
found a fast initial EGT rise, a low two-minute indication
and a rebound of more than 550 °F in all three stops. The
rebound was already present in the raw input. Check prior heat,
low-power MAP and fuel flow before changing the thermal model.
No cruise correction was active on the ground. The two
diagnostic starts completed with stable idle at 725.9 and
716.1 RPM, followed by shutdown and restoration.

The AI session completed 21 steps. Eight cruise setups supplied
the six temperature sweeps and two Assist checks. Two starts
and three separate stationary idle diagnostics completed the
session. The latter temporarily selected an idle ratio of 1.200
and restored 1.316. Their lower speeds do not represent idle
on the installed aircraft. These observations add no points to
the performance score.

X-Plane shut down normally. The harness restored the original
simulator files and verified the protected set. The separate
pilot build, its archive, the force profile and the bridge
matched the frozen copies. Physical feedback remains deferred.

## Ground engine changes on 1.39 AL

See the [ground measurements and comparison method](ground-1.39.md).
AL adds heat storage in the four EGT probes, maintains it through
shaft recoil at cutoff, adjusts low-power manifold pressure and
fuel consumption and preserves normal fuel metering on both
sides of the magneto check. At 1,207 RPM the cold trial averaged
12.92 inHg and 3.20 US gal/h. Five shutdowns had no indicated
EGT rise. The six cruise sweeps and both Lean Assist checks ran
again with the same aircraft file and systems script as AI.

Keep the first seconds of throttle response, prior heat for
the restart, the 1,600 RPM sample size and CHT separate when
evaluating the result. Both AL sessions exited normally.
The isolated pilot build stays on 1.38V.

## Ground probe heating on 1.39 AM

The [ground report](ground-1.39.md#head-temperature-and-hot-starts-on-139-am)
compares the CHT rise at three speeds, separates two throttle
sequences at 1,600 RPM and checks two warm starts with an
additional 28 seconds stopped. The simulator retains residual
heat and no longer scores a hot restart solely on oil temperature.
No immediate restart matched both probe banks. Review the
[session notes](ground-1.39.md#verification-and-recovery-on-am)
for the separate clean and fouled magneto runs, the interrupted
reload and the verified restoration.

## Cold and heated ground starts on 1.39 AO

The [ground tests](ground-1.39.md#cold-egt-and-heated-restarts-on-139-ao)
repeat both cold 1,600 RPM throttle sequences, the 1,000 and
1,200 RPM checks, a clean magneto run and four restart conditions.
The heated 135-second test now has three sustained matches with
a 46 °F mean EGT error over seconds 0–15. The hotter 10-second
test has one match through second five. Keep the immediate test
as a continuity check. The [verification notes](ground-1.39.md#verification-on-ao)
include the 1,200 RPM fuel trim issue after repeated full-rich
holds. The trial leaves fuel metering and the flight model
unchanged.

## Engine operation through shutdown and restart on 1.39 AP

The [final measurements](verification-1.39-ap.md) cover 18
sessions on the isolated AP aircraft. Deposits still affect power.
Ground metering now remains continuous when the index passes
0.40. Failed cranks no longer replenish their own starting fuel.
Four intentional failures recovered and 18 heated or post-flight
restarts sustained operation without fresh prime. The standard
135-second restart matched three recordings with 24.66 °F mean
absolute EGT error. The two shortest waits lack a sustained match.

Three complete circuits exercised the transitions between ground,
departure, cruise, descent and rollout. Each preserved engine hours,
service time, oil, deposits and wear through a cold load and full
plugin reload. See [how the model changed](engine-1.39-ap.md)
and the [restart and oil temperature traces](thermal-1.39-ap.svg).
The next measurements should target native oil heating and
higher-power stationary manifold pressure. Keep the separate
Rhino aircraft on 1.38V.
