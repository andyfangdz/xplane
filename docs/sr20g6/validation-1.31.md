# SR20 G6 Field Edition 1.31 handling and runway validation

16 December 2026 · Simulator development results for trial F. The main installation remains on 1.27.

**Keep the trial separate.** The coordinated stall checks passed across the tested loads. Three [runway issues](#kcdw-runway-22) remain open. The light takeoff crossed 50 ft too slowly, both hot heavy takeoffs showed wheel recontact and half-flap landing rolls were about 9% short. The [go-around](#go-around) still depends on pilot timing and feedback.

## Coordinated stalls

**The previous wing drop did not recur in 54 trials.** All 48 clean stalls and six flap-down stalls met the [development checks](../../tools/sr20g6/stalls.md#repeating-the-powered-check). The largest change in roll during a neutral hold was 4.64° (A21). The largest absolute bank during recovery was 7.86° on the same run. No aileron element separated through the hold. There were no secondary stalls or returns to 12% separation after reattachment.

Each row below covers three independent flight loads. The [stall pilot](../../tools/sr20g6/maneuvers.py) used `stall --confirm-recovery --onset-recovery` with default timing, 1 kt/s target, wings level and 1.5 seconds of fixed elevator and neutral lateral controls at the break. Lever values are input percentages. At the break, the 50%, 75% and full-lever runs produced 66.6–68.0, 126.3–127.2 and 159.1–160.6 shaft hp respectively. The test started at 6,000 ft. Break pressure altitudes ranged from 5,777 to 6,617 ft.

| lb | Load | Lever | Flaps | Mean KCAS | Range KCAS | Warning lead, kt | Max hold roll | Max hold heading | Longest recovery, s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3,150 | Front | 0% | 0% | 68.85 | 68.69–69.12 | 7.37–7.78 | 0.46° | 0.94° | 10.39 |
| 3,150 | Front | 50% | 0% | 65.09 | 64.88–65.35 | 7.59–8.00 | 2.25° | 1.00° | 11.57 |
| 3,150 | Front | 75% | 0% | 64.11 | 63.79–64.39 | 6.01–6.52 | 4.64° | 2.14° | 12.48 |
| 3,150 | Front | 100% | 0% | 62.58 | 62.06–63.31 | 5.82–6.95 | 3.46° | 1.46° | 12.78 |
| 3,150 | Rear | 0% | 0% | 67.80 | 67.75–67.87 | 8.05–8.21 | 0.23° | 0.72° | 10.33 |
| 3,150 | Rear | 50% | 0% | 65.04 | 64.70–65.70 | 6.92–7.78 | 3.12° | 1.42° | 11.40 |
| 3,150 | Rear | 75% | 0% | 63.05 | 62.48–64.16 | 5.78–7.27 | 2.68° | 1.06° | 12.69 |
| 3,150 | Rear | 100% | 0% | 61.94 | 61.45–62.58 | 6.07–7.05 | 1.87° | 1.56° | 12.97 |
| 2,600 | Front | 0% | 0% | 63.12 | 63.10–63.16 | 7.09–7.14 | 0.79° | 0.49° | 9.87 |
| 2,600 | Front | 50% | 0% | 59.69 | 59.42–59.85 | 6.93–7.31 | 2.38° | 1.28° | 11.38 |
| 2,600 | Front | 75% | 0% | 56.84 | 56.31–57.13 | 7.64–8.42 | 3.40° | 1.87° | 12.45 |
| 2,600 | Front | 100% | 0% | 56.23 | 55.77–56.95 | 6.27–7.48 | 2.43° | 1.65° | 12.80 |
| 2,600 | Rear | 0% | 0% | 62.37 | 62.30–62.41 | 7.08–7.18 | 0.99° | 0.44° | 10.04 |
| 2,600 | Rear | 50% | 0% | 59.24 | 58.94–59.78 | 6.46–7.23 | 3.03° | 1.43° | 11.21 |
| 2,600 | Rear | 75% | 0% | 56.74 | 55.75–58.16 | 6.06–8.45 | 1.43° | 1.30° | 12.36 |
| 2,600 | Rear | 100% | 0% | 56.24 | 55.51–56.67 | 5.99–7.15 | 3.40° | 1.59° | 12.53 |
| 3,150 | Rear | 0% | 50% | 61.92 | 61.76–62.07 | 6.96–7.26 | 0.74° | 0.47° | 9.67 |
| 3,150 | Rear | 0% | 100% | 57.68 | 57.34–58.04 | 6.09–6.76 | 0.25° | 0.16° | 10.30 |

CG is the measured station in inches using the model's empty datum of 141.68. The `fwd` and `aft` arguments select seat loading. At 3,150 lb the front and rear cases measured FS 146.12 and 148.09. At 2,600 lb they measured FS 142.91–142.92 and 145.72. **The forward envelope limit was not tested.** The 3,150 lb loads used 400/230 or 230/400 lb front/rear with 168 lb per tank. The light loads used 200/0 or 0/200 lb with 108 lb per tank.

* The [POH table](../../tools/sr20g6/poh/stall.csv) on 5-17 gives 69 KCAS clean at both CG limits and 61/57 KCAS at half/full flaps aft. The largest absolute error among the twelve applicable 3,150 lb idle runs was 1.25 KCAS (−1.82%) against a ±3 KCAS limit. The powered and light entries are handling measurements only.
* Deceleration was 0.73–1.05 kt/s. The largest approach bank was 2.72° (B02, limit 3°). Warning margin was 5.78–8.45 KIAS, meeting the 5 kt minimum and the idle upper limit of 10. Hold roll and heading changes are measured from the break with separate 15° limits. Height loss was 43–128 ft. Recovery took 9.57–12.97 s from the break through two seconds of sustained warning-free climb, against a 15 s limit.
* The [nominal checker](../../tools/sr20g6/stall_gate.py) passed A12, A24 and A36 at 3,150 lb rear and 75% lever. The other cases used the same trace checks with the actual station loads, flap setting and power for that row. The [earlier pullout failure](../../tools/sr20g6/stalls.md#repeating-the-powered-check) remains part of the record. Only the revised pilot was flown here. Turning, crossed-control and deliberate aileron inputs in the stall remain untested on F.

## Flap changes

The [1.30 procedure](../../tools/sr20g6/airframe.md#half-flap-moment-and-retraction-in-130) was repeated at fixed pitch input and +0.16 trim. Extension results are changes from entry. No warning or separation occurred in the measured windows.

| Run | Extension | Load | Entry KIAS | Δ pitch 2 s | 6 s | 7 s | Peak g |
|---|---|---|---:|---:|---:|---:|---:|
| B19 | 0 → 50% | 3,150 rear | 95.28 | +3.60° | +12.82° | +13.04° | 1.37 |
| B20 | 50 → 100% | 3,150 mid | 95.82 | −0.05° | +0.98° | +0.48° | 1.11 |
| B21 | 0 → 100% | 3,150 mid | 100.77 | +4.63° | +17.29° | +17.84° | 1.55 |

The first notch rose 0.70° less by seven seconds than on 1.30. The direct full extension rose 0.19° more at six seconds. The later pitch decrease is a simulator observation. The reference pilot intervened, so it does not establish a real aircraft target for that part of the response.

**Last notch at full lever.** These six tests start in a climb with half flaps. Each uses its own stabilized input, held through 10 seconds of retraction. A positive final height can conceal a descent. All five nominal 85 KIAS entries ended descending, with the steepest descent at 3,150 lb rear. The mid-load 81 KIAS case was still climbing. The same direction of change appeared on 1.30.

| Run | lb | Load | Entry KIAS | Entry fpm | Stick | Δ pitch | Δ ft | End fpm |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| B22 | 3,150 | Mid | 84.72 | +559 | −0.125 | −5.08° | −3.6 | −494 |
| B23 | 3,150 | Mid | 80.33 | +603 | −0.079 | −0.71° | +28.4 | +74 |
| B24 | 3,150 | Front | 84.72 | +565 | −0.095 | −4.68° | +0.2 | −445 |
| B25 | 3,150 | Rear | 84.96 | +546 | −0.179 | −6.10° | −11.9 | −616 |
| B26 | 2,600 | Rear | 84.37 | +805 | −0.178 | −5.64° | +30.6 | −343 |
| B27 | 2,600 | Front | 84.84 | +631 | −0.081 | −2.25° | +45.0 | −29 |

## Go-around

At 3,150 lb mid (FS 146.87), B28 repeated the abrupt power change with fixed pitch input on a 3° descent. It lost 32.9 ft and reached 2,757 RPM. The longest interval above 2,730 was 0.66 s, settling around 2,700 by 1.44 s. The corresponding 1.30 peak was 2,757 RPM. A measured aircraft governor trace is still needed.

The four staged runs used `go --cg mid --path-deg 3 --ramp 3 --staged --seconds 40`, alternating the default pilot with `--damping .12`. All started near 79.85 KIAS. Damping changes the scripted pilot's airspeed-rate feedback after commanding flaps up. The target acceleration stayed at 0.8 kt/s. Minimum vertical speed below is measured after the clean command.

| Run | Damping | Initial loss, ft | Dip during travel, ft | Later dip, ft | Min fpm | End KIAS | Δ ft at 40 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| B29 | 0.04 | 28.93 | 0 | 11.31 | −147 | 96.42 | +185.4 |
| B30 | 0.12 | 28.93 | 0 | 0 | +95 | 96.29 | +189.1 |
| B31 | 0.04 | 28.89 | 0 | 11.18 | −146 | 96.41 | +186.1 |
| B32 | 0.12 | 28.87 | 0 | 0 | +95 | 96.29 | +188.4 |

The final retraction took 2.08–2.09 s. The two descents began 6.79–6.80 s **after** travel ended. This repeats the pilot sensitivity seen on 1.30. Both pilots still lost about 29 ft at the start. Staged RPM peaked below 2,704. B23 and B28–32 briefly triggered the warning during clean setup. It cleared before the measured entries with no recorded separation. The warning was absent throughout the measured flap and go-around windows.

## KCDW runway 22

Dry runway, calm wind, ISA and 30°C requested. Actual pressure altitude was 166–178 ft and measured OAT was 14.65°C or 29.91–29.92°C. The [takeoff](../../tools/sr20g6/takeoff.md) and [landing](../../tools/sr20g6/landing.md) drivers interpolate the [ground table](../../tools/sr20g6/poh/ground.csv) at the measured conditions. Roll and total tolerances are ±5% and ±7%. Errors are relative to the table, using measured distances without slope correction. Each pair below gives **measured / target**. Rejections are shown for diagnosis and excluded from passing performance evidence.

### Takeoff with 50% flaps

The two speed checks each allow ±3 KIAS. C01 passed. The light aircraft lifted off within the speed limit but reached 50 ft too slowly on every run. Both hot heavy runs touched the runway again after initial liftoff.

| Run | lb | Day | Lift KIAS | 50 ft KIAS | Roll ft | Error | Total ft | Error | Result |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| C01 | 3,150 | ISA | 74.92 / 75 | 78.41 / 81 | 1,720 / 1,710 | +0.58% | 2,507 / 2,566 | −2.33% | Pass |
| C05 | 3,150 | Hot | 74.02 / 75 | 78.12 / 81 | 1,830 / 1,909 | −4.15% | 2,730 / 2,845 | −4.01% | Recontact |
| C10b | 3,150 | Hot | 74.01 / 75 | 78.12 / 81 | 1,829 / 1,909 | −4.18% | 2,730 / 2,845 | −4.02% | Recontact |
| C03 | 2,600 | ISA | 66.47 / 69 | 71.19 / 75 | 998 / 1,038 | −3.92% | 1,650 / 1,589 | +3.82% | 50 ft speed |
| C09 | 2,600 | ISA | 66.45 / 69 | 71.18 / 75 | 997 / 1,038 | −4.01% | 1,651 / 1,589 | +3.92% | 50 ft speed |
| C07 | 2,600 | Hot | 66.42 / 69 | 71.15 / 75 | 1,100 / 1,159 | −5.07% | 1,791 / 1,760 | +1.71% | 50 ft speed and roll |

* C05 and C10b both showed renewed wheel contact about 0.26 s after the first airborne sample. At least one wheel remained in contact until the next airborne sample 0.19 and 0.27 s later respectively. The first liftoff on each run is unsuitable for distance acceptance.
* At 2,600 lb the model reached the book liftoff speed of 69 KIAS 9.56–11.09% beyond the target roll distance, despite first liftoff at roughly 66.4 KIAS. This remains a reason to compare rotation timing, acceleration and pitch trajectories before adjusting thrust or rolling resistance. C07 missed the roll limit by only 0.07 percentage point, within the resolution of the liftoff bracket. The speed failure is independent.

### Landing at 3,150 lb with maximum braking

All five passed arrival and measurement validity checks. Only the two full-flap landings passed both distance checks.

| Run | Flaps | Day | 50 ft KIAS | Roll ft | Error | Total ft | Error | Result |
|---|---:|---|---:|---:|---:|---:|---:|---|
| C02 | 100% | ISA | 78.05 / 78 | 882 / 857 | +2.88% | 2,639 / 2,644 | −0.21% | Pass |
| C06 | 100% | Hot | 78.08 / 78 | 925 / 902 | +2.49% | 2,711 / 2,727 | −0.58% | Pass |
| C04 | 50% | ISA | 81.91 / 82 | 992 / 1,091 | −9.01% | 2,880 / 2,810 | +2.50% | Short roll |
| C10 | 50% | ISA | 81.91 / 82 | 992 / 1,091 | −9.08% | 2,880 / 2,810 | +2.48% | Short roll |
| C08 | 50% | Hot | 81.96 / 82 | 1,045 / 1,148 | −8.97% | 2,975 / 2,911 | +2.19% | Short roll |

**Where the difference appears.** New read-only channels in the landing recorder capture aircraft-axis aerodynamic and ground forces plus the three tire readings. At the samples nearest 60 kt groundspeed on the ISA runs, C02 had zero toe brake with about 4.16 kN upward gear force. C04 and C10 were already at full brake with 10.96 and 11.05 kN on the gear. At 50 kt, the remaining distances were 551 ft full versus 558 and 559 ft half. The hot pair also differed by less than 4 ft from 50 kt to rest. These measurements focus the next comparison on touchdown speed, wheel loading and brake onset above 50 kt. They do not isolate the cause of the book error.

## Clean pitch and roll

[Pitch checks](../../tools/sr20g6/controls.md#before-tuning-the-go-around) passed in both directions with +0.16 trim. The table reports the initial four-second power step and fixed-trim stick readback by indicated speed, with positive input aft. The 3,150 lb mid and 2,600 lb rear sets were each scored with `pitch_gate.py` using both sweeps and both pulse directions. C24 and C25 are additional forward and rear ascending sweeps.

| Run | lb | Load | Order | Δ pitch | Peak g | 85 | 95 | 105 | 115 |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| C14 | 3,150 | Mid | Up | 5.27° | 1.132 | −0.0704 | −0.0950 | −0.1166 | −0.1469 |
| C15 | 3,150 | Mid | Down | 5.86° | 1.142 | −0.0703 | −0.0828 | −0.1083 | −0.1442 |
| C18 | 2,600 | Rear | Up | 7.51° | 1.192 | −0.1117 | −0.1396 | −0.1569 | −0.1818 |
| C19 | 2,600 | Rear | Down | 7.62° | 1.194 | −0.1036 | −0.1193 | −0.1500 | −0.1804 |
| C24 | 3,150 | Front | Up | 5.53° | 1.133 | −0.0501 | −0.0783 | −0.0978 | −0.1275 |
| C25 | 3,150 | Rear | Up | 6.54° | 1.155 | −0.1065 | −0.1416 | −0.1542 | −0.1790 |

The 4% forward and aft pulses stayed within 97.60–104.59 KIAS at mid load (C16–17) and 98.35–104.20 at light rear (C20–21), inside the 95–105 band. The light step margins were narrow, reaching 7.62° and 1.194 g against 8° and 1.20 g. The pulse windows do not establish damping over a complete oscillation.

**Roll reversals.** 3,150 lb rear, full aileron, neutral rudder, timed from the start of the reversal to the first sample at or beyond 30° opposite bank. The roll driver stabilizes speed by varying throttle. Measured lever ranges below matter when comparing these tests. The configuration names describe speed and flaps, without guaranteeing takeoff or approach power.

| Run | Flaps | Target KIAS | Lever % | Right, s | Left, s | Limit, s |
|---|---:|---:|---:|---:|---:|---:|
| C11 | 0% | 120 | 80–89 | 2.259 | 2.215 | — |
| C12 | 50% | 81 | 59–60 | 3.877 | 3.866 | 5 |
| C13 | 100% | 78 | 63 | 3.953 | 3.829 | 4 |
| C22 | 100% | 78 | 63 | 3.900 | 3.853 | 4 |
| C23 | 100% | 78 | 63 | 3.956 | 3.825 | 4 |

All timed cases with a limit passed. C23's 0.044 s margin was smaller than the final 0.098 s sampling interval. Retain the short margin as a reason for further checks at controlled power. Roll traces include override readbacks and pilot inputs but lack the separate governor conflict channels recorded on the other maneuver cards.

## Evidence and limits

X-Plane 12.4.5-b1, build 124507, trial F version 131. The hidden sessions used fresh aircraft copies verified against all 202 manifest files, no tuning writes, joystick and sound disabled, calm conditions and fresh flight loads. The original 1.27 aircraft loaded at simulator startup before the 1.31 test copy. The startup log showed the governor suspending and resuming before the 1.31 load, along with the existing SAM and XJet messages. Audio calls reported an unavailable FMOD bus with sound disabled.

* A and B hold the stall matrix, with each 12-run cycle in A covering idle, 50% and 75% lever in that order. Each lever group flies 3,150 front, 2,600 rear, 2,600 front, 3,150 rear. B01–12 repeat that load order at full lever, B13–18 alternate half and full flaps at idle. B19–32 cover flap and go-around behavior. C holds runway, roll and pitch tests.
* All three sessions exited cleanly and passed restoration and protected-state checks. The original aircraft, donor, earlier trials, saved engine state and shared airfoils matched the 34 saved checks after each session. No pilot, physical controls, sound or real-aircraft validation is implied.
