# SR20 G6 · Systems update 1.19

**Field Edition · 12 December 2026 · Windows x64 · X-Plane 12.4.5-b1 (124507)**

Use this build to explore electrical supply changes, engine indications, fuel calculations and selected cautions. The custom pages still use the legacy X1000 style. The alerts and standby controls are in **Plugins → SR20 G6 → Systems alerts, standby barometer and cabin air**. This is a simulator study aid. Use the applicable aircraft manuals and approved training equipment for real procedures.

## 1 · Display power and standby instruments

The reference is the normally aspirated G6 with MD302 standby equipment, [Cirrus POH 11934-005 Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=298) and [Garmin Perspective+ 190-02183-03 Rev A](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=521). X-Plane represents the [distribution system](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=273) with three rails. M1 feeds MAIN 3, M2 covers MAIN 1 and MAIN 2, and ESS covers the essential circuits. Their names in the table refer to those **simulator rails**.

| Test | What changed on screen |
| --- | --- |
| Cold BAT 2 only | After 71.4 s the PFD had attitude and heading with both main rails at zero. The earlier build showed ATTITUDE FAIL. |
| M1 off | Both displays remained lit. The MFD drew from M2. Primary attitude remained available. |
| M2 off | Both displays remained lit. The PFD had attitude and the flap lights went dark. |
| ESS off | The PFD remained powered from M2. The native horizon and primary air data flagged. The custom MFD strip flagged its engine readings. |
| M1 and M2 off | At ESS 23.5 V the MFD went dark. The PFD retained attitude, heading and the engine strip. |
| M2 and ESS off | At M1 23.4 V the PFD went dark. The MFD remained lit in reversion with attitude, air data and engine readings flagged. |

The PFD uses M2 or ESS and the MFD uses M1 or M2. The primary AHRS, magnetometer and primary air data share ESS. The custom page can read the second air data path on M2. The optional second integrated attitude system and automatic source selection have not been reproduced. Distinguish a lit display with failed data from a blank display. Screen observations above are from simulator pop-outs. The 3-D power and brightness bindings also changed.

The [standby display](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=247) now uses separate standby airspeed, altitude and pressure channels. On **Alerts**, use **−.01**, **+.01** or **SYNC**. A local change from 29.92 to 29.93 inHg left pilot BARO at 29.92. Changing pilot BARO to 29.96 then synchronized standby. Local settings persist between primary changes while powered. This check covered the datarefs. A dedicated 3-D knob, full independent standby fault flags, internal battery and separate alternate-static correction curves remain unverified.

## 2 · Battery, alternators and circuits

BAT 1 retains 240 Wh. BAT 2 now updates the simulator's charge fraction against **168 Wh**, derived from the [24 V, 7 Ah rating](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=272). Native raw charge still reads 240 at full scale on both batteries. The plugin integrates ESS voltage times BAT 2 discharge current over flight time, scales recharge from native increments and leaves voltage response and cutoff to X-Plane. Use `sr20g6/field/bat2_wh` for the model's actual reserve.

**Final short-run checks.** Over 8.91 simulated seconds the measured charge loss averaged 232.18 W against a 232.51 W indication. Over 64.11 s on BAT 2 alone, model energy fell from 166.503 to 162.379 Wh. That gives 231.56 W versus 231.57 W averaged from voltage and current. Earlier builds could count batched native discharge twice. The final code recognizes grouped updates and does not integrate duplicate timestamps. The close agreement measures internal consistency. It cannot predict real-world endurance.

| Near-ISA cruise at 6,000 ft | ALT 1 / ALT 2 (A) | M1 / M2 / ESS (V) | Observation |
| --- | --- | --- | --- |
| Both available | 2.29 / 40.11 | 28.00 / 28.75 / 28.05 | Both contributing, no low-output caution |
| ALT 1 failed | 0 / 40.11 | 23.99 / 28.75 / 28.05 | BAT 1 supplied 2.65 A |
| ALT 2 failed | 42.20 / 0 | 28.00 / 27.30 / 27.30 | ALT 1 carried both sides |

The respective caution was present after the 20 s hold and cleared after restoration. Opening **FLAPS** extinguished the UP lamp and kept deployment at zero through a 50% request. Closing the circuit restored the lamp with the selector up. Opening **PITOT HEAT** with heat selected produced a caution that cleared after restoration. **COM 2** set the individual radio fault to 6 and left combined NAV/COM 2 at 0. End-to-end radio reception was outside the test. See [circuit controls](electrics.md) and the [flap circuit description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=249).

**Load assumptions matter.** The simulation starts with a **36 W portable device connected** to the [12 V outlet](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=318). Select **12V device** on Alerts to unplug it. The ground test reduced supplemental M1 load from 2.62 to 1.08 A. Very light loading can trigger the low-current indication even with healthy voltage. The modeled MFD draws from one live input at a time, preferring M1. Its 25.2 W and cold 53.2 W estimates use 28 V maxima from [Garmin 190-02450-01, Table 2-1](https://manualzz.com/doc/51603258/garmin-g1000-nxi--cessna-citation-mustang-g1000-nxi-syste...). This is a different installation. [Other Garmin installations](https://static.garmin.com/pumac/190-00716-N1_01.pdf#page=43) specify lower currents. Neither figure measures this SR20. The plugin uses unoccupied [supplemental load slots](https://www.x-plane.com/kb/x-plane-10-30-release-notes/) and releases its own loads on pause or disable.

## 3 · Fuel, W&B and failed sensors

Choose **ENGINE** on the MFD. The [fuel totalizer and tank senders](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=269) are independent. The [engine display](eis.md), [W&B calculator](weight-balance.md) and fuel alerts now reject the same unavailable inputs.

| Simulator fault | Observed behavior |
| --- | --- |
| FLOW SENSOR | ENGINE crossed out flow, used and remaining fuel, endurance, range and economy. The tank bars remained available. W&B showed **Fuel data unavailable**. |
| FUEL QTY | Tank bars crossed out. Measured flow and estimated fuel remained available. |
| ENGINE INSTR or both GIA units | Readings routed through the engine data path crossed out. A GPS position fault by itself does not remove engine data. |
| Both temperature channels | Custom OAT crossed out and density altitude went blank. X-Plane's native PFD continued to show its own temperature. |

The W&B chart retains the **planned** ramp-to-zero-fuel line and takeoff marker when flow is invalid. The live diamond, current weight, station and landing estimates disappear. Native fuel used still rose from 1.756 to 1.865 kg while the W&B page was open with the fault. The plugin suppresses the dependent estimates until the channel returns. Endurance returned to 2.47 h after recovery. This is a conservative display policy for the simulator's indication failure. Exact Perspective+ transducer fallback remains unverified. The test used a totalizer initialized to 28 gal with 36 gal in the physical tanks. Always review that difference in the simulator.

A changed fuel entry now requires initial, used and engine-used registers to agree on readback. If a write fails, the plugin attempts to restore the old registers and shows **Fuel change failed**. A failed flow channel during an edit discards the fuel proposal. Reviewing a load alone leaves the fuel registers untouched. Mismatched active waypoint references suppress the landing estimate, including a one-sided unresolved reference. The code still accepts coordinate legs with neither identifier set.

The first power-up in a cold flight showed the fuel prompt after the database acknowledgement. Cancel preserved the registers. W&B keypad entry, reserve entry, undo and review passed in flight. In a separate ground test a flow failure during confirmation left 28 gal unchanged. With flow restored, confirming the 26 gal proposal set initial fuel to 70.760 kg. Both used registers stayed at zero. Each tank still held 38.102 kg. The test then restored the initial register. An actual partial write failure during the setter calls has not been induced in X-Plane.

## 4 · Starting, oil and alerts

The simulated cooldown is advisory. The [start interval](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=141) now covers short failed attempts and the [prolonged engagement warning](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=91) extends cooling. In a 60 Hz plugin host, 9 and 10 s failed cranks each showed 29.9 s remaining 0.1 s after release. A 31 s crank showed 59.9 s. At 14°F, neither a 5 s nor a 10 s prime added a roughness penalty. The [cold weather reference](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=155) informed this change. Oil temperature approximates cold soak. The host forced the running flag, so ignition success and physical starter heating remain unmeasured.

Oil starvation now reduces coarse propeller authority even with a simulated coarse command. A pressure indication failure alone does not create oil loss. See the [condition model](condition.md) for wear and service behavior. Native simulator oil pressure and the plugin's pickup-adjusted indication can diverge.

**Alerts** adds a separate monitor. With the simulator running and engine data available, it checks starter engagement, oil pressure, pitot heat, flap overspeed, parking brake, brake temperature and simulated CO. The [alert descriptions](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=114) and [CO warning](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=85) informed the following logic.

- Engagement above 15 s gives a caution and above 30 s a warning. The running-engine oil warning monitors values below 25 or above 115 psi with a valid channel.
- Pitot heat failure is inferred from switch position, bus and breaker. The cold alert requires heat off and indicated OAT below 5°C for 15 s. Flap overspeed timing uses 5 s above 115 KIAS at full flaps or above 155 KIAS at half flaps.
- Click **Brake** to cycle the estimated input through tests at 280°F and 300°F, then back to the estimate. At 270°F and above the caution takes 5 s. Above 293°F the warning is immediate. The approximate thermal model combines both wheels, subtracts 180 N of rolling resistance from braking drag, limits effective drag to 14 kN, uses 9 kJ/K and a 600 s cooling time. These constants are assumptions.
- Click **CO** to inject 60 ppm, then again to clear. The threshold is above 50 ppm. CO has no simulated leak source. **Electrical → Reset local faults** also clears both test inputs.

For 1.38T see the [current cabin panel](avionics.md#cabin-panel-in-138t). The following describes 1.19. Use the cockpit fan selector for speeds 1–3. In the test the supplemental load increased by about 2 A at each step above low. The first two positions share the native low fan command. **Panel**, **Floor**, **Split** and **Defrost** distribute normalized airflow. The heat valve follows the temperature selector with powered airflow and A/C off. Cabin temperature, recirculation, actual defogging and exact compressor loads are outside this model. The [cabin system reference](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=291) describes the installed equipment options.

To bind a control, use the prefix `sr20g6/field/` with `alerts`, `co_test`, `brake_test` or `accessory`. Monitor `accessory_connected`, `m1_extra_a`, `m2_extra_a` and `cabin_blower`. Alert outputs include `pitot_fail`, `pitot_required`, `flaps_overspeed`, `start_engaged`, `oil_pressure_alert`, `park_brake_alert`, `brake_temp_alert` and `co_alert`. Values 2 and 3 mean caution and warning. Zero also occurs when the monitor is unavailable.

## 5 · Verification and remaining limits

The source and release were checked against the original Laminar SR22 package. The plugin passed 14 native test executables, 96 Python tests, 231 compiled-plugin checks and 65 additional starter and priming checks. The simulated host supplies inputs and verifies outputs. It has no combustion model or cockpit renderer.

The hidden sessions used disposable aircraft and disabled physical input and simulator sound. Records are under `Output/performance-tests` in the local installation.

- **SR20FE_119b** contains the individual feed, alert, accessory, sensor, alternator and W&B tests. The cruise point at 2,600 lb, 6,001 ft, 22.32 inHg and 2,500 RPM averaged 144.50 KTAS and 11.03 GPH. The interpolated [POH check](book.md) was 144.07 KTAS with an 11.0 GPH target. This is one regression point. The ground systems card ran after the single-use prompt had already appeared. Its prompt result was excluded.
- **SR20FE_119c** ran the systems card on a fresh cold flight and passed. It also covered the interrupted and successful fuel entries and paired feed failures. A guard in `systems_card.py` now identifies a consumed prompt before exercising the controls. Run that card before powering the avionics.
- **SR20FE_119d** covers the final BAT 2 change. The final BAT 2-only PFD and dual GIA checks also ran here. The earlier builds had the same ACF and cockpit assets. Only the plugin's battery integration changed between these simulator builds. Use the final battery results in section 2. The broader flight and fault matrix used the earlier 1.19 binaries.
- **Reproduction** uses `electrical_card.py` after the parked setup, with a separate 8 s BAT 2 sample and 3% relative tolerance. The extended check compares the change in modeled Wh over elapsed simulator time against mean ESS voltage times measured BAT 2 current. The tests cover short periods under load. Full discharge, brownout, charging taper and long-duration endurance have not been qualified.

The most important remaining boundaries are native PFD temperature and source behavior, independent standby faults, crew alert priority, acknowledgement and audio. This monitor has no automatic Perspective+ alert stack. Full tank-by-tank starvation and relight, coupled approach and missed-approach failures, sustained propeller governor failure, actual control forces and parachute descent are outside these tests. Preflight water sampling still uses a shared fault. See [guidance and prior checks](study-1.18.md) and [CAPS scope](caps.md).

**Release identity** is recorded in `field-build.json` alongside the aircraft. The SHA-256 values below identify the files used in the final battery session.

- `SR20_G6.acf` — `804fde9009bc900ae6cdbe7f33be04fc3dd32cec836c4d7eed829eb66a62a9cc`
- `plugins/SR20Field/64/win.xpl` — `d72b9f82b55e1eefe801fe60fb3f8950c5b1961ac8b24f208e96664abfd6f200`
