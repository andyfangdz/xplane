# Archived flight checks for Field Edition 1.00

**Simulation only.** These results describe one local Windows x64 build in X-Plane 12.4.5-b1, build 124507. They cover selected standard-day points. They cannot establish equivalence to a production aircraft or certify a flight-training device.

## Performance in the simulator

The source is the [Cirrus SR20 Perspective+ POH, P/N 11934-005, Reissue A with TC 21-01](poh/README.md). The [flight cards](trial.md) use pressure altitude, measured outside temperature, calm air, a clean aircraft and the simulator's native aerodynamics. Each row uses 15 observations after power and autopilot stabilization. Numbers in the reference columns are interpolated at measured conditions. Acceptance limits were set at ±75 ft/min for climb and ±3 KTAS for cruise. The driver rejects unstable configurations separately.

| Test | PA, ft | KIAS | RPM | inHg | GPH measured / reference | Measured | POH | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Climb at 3,150 lb | 2,023 | 95.9 | 2,700 | 26.98 | 18.88 / 18.99 | 764 ft/min | 749 ft/min | +15 ft/min |
| Climb at 3,150 lb | 8,004 | 93.9 | 2,700 | 21.59 | 16.16 / 16.00 | 431 ft/min | 408 ft/min | +23 ft/min |
| Cruise at 2,600 lb | 6,001 | 131.6 | 2,500 | 22.31 | 11.02 / 11.00 | 143.73 KTAS | 144.05 KTAS | −0.32 KTAS |
| Cruise at 2,600 lb | 4,001 | 130.0 | 2,500 | 21.92 | 10.64 / 10.60 | 137.81 KTAS | 138.09 KTAS | −0.27 KTAS |

Differences use unrounded observations. Actual cruise shaft power was 63.46% and 60.24%, respectively, versus 66.06% and 63.08% in the table. Speed agreement does not imply matching shaft power. The native X1000's gallon conversion can also differ from the mass-based figures here.

The driver sets the mixture to approach the POH fuel flow before the observation window. Fuel flow is a setup condition. Only the achieved speed or climb rate is independently scored. Cruise is flown at 2,600 lb. Climb uses full throttle and flight level change with the published speed set on the autopilot. Heading and altitude hold are used for level flight. After the initial air start, neither the driver nor the aircraft writes position, velocity, attitude or forces. The plugin uses the handbook tables for reference readings only.

## Calibration history

* Setting the native idle and open governor speeds equal left the donor's effective throttle fixed at half. The aircraft now uses a mechanical lever schedule and an RPM-error propeller servo within the blade stops. At low power the propeller can fall below its setpoint.
* An early 6,000 ft probe with the original fuselage drag coefficient of 0.05 was already above 153 KTAS and accelerating at the 144 KTAS point. A 0.10 trial decelerated through approximately 144 KTAS. The selected 0.095 is an empirical simulator fit.
* Raising the native rich ratio caused a 2,000 ft climb setup and a 6,000 ft cruise setup to miss fuel targets. Neither was scored. A subsequent linear fuel correction reached the fuel target but climbed at 822 versus 743 ft/min near 2,115 ft. That 78 ft/min miss exceeded the preselected tolerance. Its higher-altitude result was 429 versus 404 ft/min. Both earlier cruise checks were within 0.6 KTAS.
* The final [engine fit](airframe.md) uses a quadratic rich-mixture correction and the measured intake-pressure ratio. The same tolerances apply. This calibration does not characterize nonstandard temperatures, altitude extremes, wide-open cruise or engine transients.

## Scope of the checks

After the 8,000 ft climb, the live lifecycle check verified release and reacquisition of the propeller and throttle overrides, restoration of all four fuel coefficients and stable pilot lever positions through a pause, resume, disable, re-enable and final pause. The autopilot remained engaged.

In a fresh 6,000 ft air start, six [manual control pulses](controls.md) with the servos disconnected produced the following movements. Both the starting pilot inputs and the control override state were restored. Rates are single observations at the end of each pulse, not a measure of full-throw performance.

| Pilot input | Surface change from neutral | Body rate at end |
| --- | --- | ---: |
| Pitch +10% / −10% | Both elevators −2.41° / +1.48° | +6.29 / −5.93 °/s |
| Roll +10% / −10% | Left aileron +1.24° / −1.26°, right opposite | +4.46 / −3.39 °/s |
| Yaw +10% / −10% | Rudder +2.00° / −2.00° | +3.35 / −2.09 °/s |

The live cockpit, ENGINE page, separate monitor, pop-out MFD and exterior were inspected through the simulator's own screenshots. The live engine page showed four active CHT and EGT bars with the remaining two positions empty. A paused capture can show all six. The stock exterior paint and tail number remain visible.

The C++ reference tests exercise 144 cruise, 240 climb and five maximum-power cells, interpolation and envelope limits. Separate C++ tests cover oil use, cold and hot operation, fouling, recovery and servicing. The installed plugin passed 68 xphost assertions, including rejection of the donor aircraft, persistence, an invalid save, shared-dataref conflicts, override release, display restoration, stopped propeller noise and governor settings. The 30 Python tests include the installed donor mesh and ACF, XLua 5.1 fixtures and simulated test-driver failures. The existing flight-test harness checks also passed.

The native X1000 and FMOD bank are inherited. The monitor and two unused gauge columns are described in [avionics](avionics.md). No test here establishes Garmin software parity, a dynamic fuel-flow arc, calibrated sound or exact thermal response. The [exterior](geometry.md) retains donor contours and a shorter wheelbase. Device forces, trim rates, ground roll, takeoff distance, stall breaks, landing, adverse conditions and long-term wear have not been calibrated by these flights.

## Build and session records

| File | SHA-256 |
| --- | --- |
| SR20_G6.acf | `0c04f20ab28151d71c004d52e770ad2863f4cc3f358f606e1e095360bd028cad` |
| Flight matrix plugin | `9f9422ca9cb336668eb8f1ce976412b259fbe00bf38dbb25fae312465eebe823` |
| Installed plugins/SR20Field/64/win.xpl | `39c6860abf8205653ad10e0d058e257cdb412c98d1ef0aed9e67a8d86af396eb` |

The four flights and screenshots are in `Output/performance-tests/SR20FE_test05`. A subsequent ground test found that X-Plane can report a tiny negative RPM with the propeller at rest. This could interrupt service availability after a top-up. The only subsequent native change treats readings smaller than 0.01 RPM in magnitude as zero when the engine is off. The installed build was tested in `SR20FE_test06` with the same ACF. Both directories retain per-test JSON traces and the simulator logs. The aircraft's `field-build.json` records local file hashes. X-Plane ran hidden without sound, attached joystick inputs or saved preferences. Existing global plugins remained installed.

On the installed binary, the repeated low-altitude climb averaged 763.7 ft/min at 2,025 ft, 95.85 KIAS and 18.87 GPH against 748.6 ft/min at those conditions. Its lifecycle check passed as well. The cruise and upper climb measurements in the table used the preceding binary.

The first parked trials sampled too soon while the unloaded engine and propeller were still settling. One run replenished the oil from 6.999 to 7 qt but lost the parked flag during the subsequent check. Another completed the oil check, then stopped when the prop moved during an electrical test. The final run, `park3`, required two seconds at zero RPM after scenery initialization before service. It checked the switches with the engine stopped and wheels stationary. All three tires contacted the runway. The top-up left both engine clocks unchanged. The pump and rocker agreed through ON, OFF and a repeated OFF command. Flaps and corresponding lights followed 0°, 16°, 32°, 16° and 0°. Both batteries, pump and flaps returned to their initial states.

An earlier development session stalled after a flight request during initialization. The runner forcibly stopped that dedicated simulator process after a quit timeout during plugin unload. Recovery verified the original preferences and scenery. The runner now selects the new aircraft at startup and waits for the simulator clock as well as the Web API before allowing a flight request.

Both test05 and test06 exited cleanly, verified source hashes and restored 125 preference files and 235 scenery entries including 79 links. Logs contained no aircraft load error or Field plugin fault. The simulator logged run-loop backlog warnings during scenery loads and separate errors from existing global plugins, including SAM and XJet. No global plugins were changed. Each accepted flight had advancing time throughout the measurement window.
