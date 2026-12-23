# SR20 G6 1.32 runway and flap verification

16 December 2026 · Field Edition trials 1.31 F and 1.32 · X-Plane 12.4.5-b1 · simulator development only

**Keep 1.32 in trials. With the revised pilot, 21 of 24 runway checks passed. The left main tire contacted the runway again after liftoff in all three ISA runs at 3,150 lb.** The [earlier 1.31 results](validation-1.31.md) used a different scripted pilot. Those failures remain in the record. Pilot changes only affect automated tests. The aircraft does not apply these inputs to manual flight.

## What changed

The takeoff recorder now keeps all three wheel contact flags, tire deflections, vertical tire readings and aircraft-axis aerodynamic and gear forces. The original aggregate contact count still controls the recontact rejection. In A02, the hot 3,150 lb repeat, the aircraft first unloaded the mains at 1,830 ft along the runway. They contacted again at about 1,870 ft. The gear load returned to 1.27 kN and right tire deflection reached 8.4 mm. This was a real load in the simulation. The test still rejects every return to contact after all three wheels first leave the ground.

**Pitch inputs.** At 2,600 lb the original pilot reached 13.4° of pitch at 50 ft while already losing speed. In A01, delaying rotation by 1 KIAS brought roll error to −0.12%, yet the crossing was still 71.43 KIAS. Raising the cue to 63 KIAS with an 8.2° climb reference caused recontact in the cool and hot cases (A32 and A34). At 3,150 lb reducing the temporary pull to zero helped on the hot run but caused recontact at ISA (A09–10). The revised pilot uses a stronger **initial** pull at this weight, then a lower climb reference for acceleration. The reference is an input to the pilot's feedback loop. Actual pitch can be higher.

| Weight | Rotation cue, KIAS | Base stick | Extra stick during rotation | Climb reference |
|---|---:|---:|---:|---:|
| 3,150 lb | 71 → 71 | 0.33 | 0.12 → 0.17 | 7.3° → 6.0° |
| 2,600 lb | 61 → 62 | 0.50 | 0.15 → 0.15 | 9.0° → 7.8° |

**Landing flare.** The original half-flap run spent 14.9 s from 50 ft to touchdown. A05 shortened that time to 14.4 s with a 42 ft pitch profile, but the roll was still 5.70% short. Applying the same profile to full flaps made that roll 7.51% long (A06). The revised maximum-braking pilot uses a 36 ft pitch profile at half flaps and retains 50 ft at full flaps. At height `h` in feet, the pitch controller's descent-angle target in degrees is `−clamp(0.05 + 0.056 × h × 50 / profile_height, 0.15, 3)`. The profile height scales the slope of this target. Throttle reduction still begins at 50 ft, reaching idle by touchdown. Brakes, skid response, flap retraction and the aft-stick schedule after nose contact are unchanged.

## Fresh runway verification

Session A explored inputs. Session B selected `--pilot revised` before the first run, with fixed inputs for each weight and flap setting across all four temperatures. The [takeoff](../../tools/sr20g6/takeoff.py) and [landing](../../tools/sr20g6/landing.py) scripts retain `--pilot original` by default. No individual pilot overrides or tuning writes were used for verification. Session C repeated the revised pilot on the 1.32 aircraft. The wing, weight and balance, brakes and geometry are identical. Only the propeller loss taper changed. Use B and C to compare the two aircraft. Compare B to the [original 1.31 results](validation-1.31.md#kcdw-runway-22) to isolate the effect of the scripted pilot.

**On 1.31, 21 of 22 revised-pilot runs passed.** The 14 tests at ISA or 30°C passed. B10 at 2,600 lb and 5°C took 1,599 ft to clear 50 ft, against 1,485 ft (+7.65%). This was the only miss across the four temperatures. Seven additional tuning runs are separate. The tables below show the 1.32 verification runs.

Dry KCDW 22, calm, pressure altitude 166.6–181.1 ft. ISA and nominal 5, 22 and 30°C cases are shown at their measured temperatures. References come from the [POH interpolation tables](../../tools/sr20g6/poh/ground.csv), P/N 11934-005 Reissue A with TC 21-01. Signed errors use measured distance divided by the reference minus one. Acceptance requires a valid flight, ground roll within 5%, total distance within 7%, and both takeoff speeds within 3 KIAS. An exit code alone cannot establish a pass. Run IDs with a common configuration include every repeat. Values are rounded only for display.

### Takeoff

Both weights use 50% flaps. Targets are 75/81 KIAS at 3,150 lb and 69/75 KIAS at 2,600 lb, for liftoff and 50 ft respectively.

| Run | lb | °C | Lift KIAS | 50 ft KIAS | Roll / POH ft | Error | Total / POH ft | Error | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| C01 | 3,150 | 14.6 | 74.29 | 79.14 | 1,656 / 1,710 | -3.18% | 2,538 / 2,566 | -1.12% | **wheel recontact** |
| C02 | 2,600 | 14.6 | 67.47 | 72.52 | 1,034 / 1,038 | -0.44% | 1,674 / 1,589 | +5.37% | Pass |
| C05 | 3,150 | 29.9 | 74.19 | 78.73 | 1,818 / 1,909 | -4.79% | 2,764 / 2,845 | -2.83% | Pass |
| C06 | 2,600 | 29.9 | 67.39 | 72.40 | 1,136 / 1,159 | -2.03% | 1,815 / 1,760 | +3.12% | Pass |
| C09 | 3,150 | 5.0 | 74.65 | 79.34 | 1,571 / 1,591 | -1.26% | 2,385 / 2,399 | -0.55% | Pass |
| C10 | 2,600 | 5.0 | 67.49 | 72.59 | 967 / 966 | +0.06% | 1,582 / 1,485 | +6.51% | Pass |
| C13 | 3,150 | 22.0 | 74.10 | 78.91 | 1,723 / 1,804 | -4.51% | 2,641 / 2,698 | -2.12% | Pass |
| C14 | 2,600 | 22.0 | 67.29 | 72.40 | 1,075 / 1,095 | -1.83% | 1,739 / 1,670 | +4.10% | Pass |
| C17 | 3,150 | 29.9 | 74.19 | 78.73 | 1,817 / 1,909 | -4.80% | 2,762 / 2,845 | -2.89% | Pass |
| C18 | 2,600 | 5.0 | 67.39 | 72.58 | 963 / 966 | -0.39% | 1,582 / 1,485 | +6.50% | Pass |
| C26 | 2,600 | 14.6 | 67.46 | 72.52 | 1,033 / 1,038 | -0.47% | 1,674 / 1,589 | +5.38% | Pass |
| C27 | 3,150 | 14.6 | 74.24 | 79.14 | 1,653 / 1,710 | -3.32% | 2,538 / 2,566 | -1.12% | **wheel recontact** |
| C28 | 2,600 | 29.9 | 67.42 | 72.39 | 1,137 / 1,159 | -1.92% | 1,815 / 1,760 | +3.10% | Pass |
| C29 | 3,150 | 29.9 | 74.19 | 78.73 | 1,818 / 1,909 | -4.76% | 2,765 / 2,845 | -2.81% | Pass |
| C30 | 2,600 | 5.0 | 67.48 | 72.60 | 966 / 966 | -0.00% | 1,582 / 1,485 | +6.47% | Pass |
| C31 | 3,150 | 14.6 | 74.32 | 79.14 | 1,658 / 1,710 | -3.06% | 2,538 / 2,566 | -1.12% | **wheel recontact** |

**The 1.32 change improved the cold light takeoff and introduced a repeated ISA failure.** At 2,600 lb and 5°C, B10 and C10 both reached 60 KIAS in 673 ft. They reached 69 KIAS at 1,063 and 1,047 ft and cleared 50 ft at 1,599 and 1,582 ft respectively. All three cold runs on 1.32 passed. Across all eight light takeoffs the aircraft lifted at 67.29–67.49 KIAS, reached 69 KIAS another 80–100 ft later and crossed 50 ft at 72.39–72.60 KIAS. That leaves only 0.39 kt to the lower speed limit on the weakest run.

At 3,150 lb the three hot runs passed by only 0.20–0.24 percentage points on ground roll. At ISA, B01 and C01 both reached 60 KIAS in 902 ft. C01 reached 71 KIAS about 20 ft earlier. At the first sample with all wheels unloaded, pitch rate was +7.25°/s in C01 and +3.75°/s in B01. C01 briefly lost wheel contact with less aerodynamic support, then the left tire loaded again. The second contact in C01, C27 and C31 peaked at 90, 292 and 588 N near 1,677–1,682 ft. Each of these attempts failed, even though the distance and speed errors were inside the limits. There is no minimum load threshold.

### Maximum-braking landing

3,150 lb, 3° approach. The 50 ft targets are 78 KIAS full flaps and 82 KIAS half flaps.

| Run | Flaps | °C | 50 ft KIAS | Touchdown KIAS | Roll / POH ft | Error | Total / POH ft | Error | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| C03 | 50% | 14.7 | 81.91 | 69.60 | 1,059 / 1,091 | -2.89% | 2,851 / 2,810 | +1.47% | Pass |
| C04 | 100% | 14.7 | 78.05 | 62.81 | 880 / 857 | +2.67% | 2,634 / 2,644 | -0.39% | Pass |
| C07 | 50% | 29.9 | 81.96 | 70.00 | 1,124 / 1,148 | -2.09% | 2,946 / 2,911 | +1.20% | Pass |
| C08 | 100% | 29.9 | 78.08 | 63.03 | 929 / 902 | +2.96% | 2,712 / 2,727 | -0.55% | Pass |
| C11 | 50% | 5.0 | 81.95 | 69.47 | 1,027 / 1,055 | -2.63% | 2,798 / 2,748 | +1.80% | Pass |
| C12 | 100% | 5.0 | 78.08 | 62.60 | 849 / 829 | +2.46% | 2,578 / 2,593 | -0.60% | Pass |
| C15 | 50% | 22.0 | 81.91 | 69.72 | 1,088 / 1,118 | -2.75% | 2,898 / 2,858 | +1.41% | Pass |
| C16 | 100% | 22.0 | 78.09 | 62.96 | 911 / 879 | +3.59% | 2,678 / 2,684 | -0.22% | Pass |

The 1.32 half-flap runs took 13.7–13.9 s from 50 ft to touchdown and 1.50–1.54 s more to reach 95% pedal input. The roll was 2.09–2.89% short. Full flaps took 14.5–14.7 s and 1.63–1.87 s respectively, with rolls 2.46–3.59% long. The opposite signs argue against a global brake change.

## Original pilot and timing checks on 1.32

Session D used the original pilot on the same 1.32 binary after a full simulator restart. The earlier 1.31 measurements use this same pilot. D03 returned the previous light mass on 16 samples at the first, identical simulator timestamp (0.0034 s). It showed the correct mass before simulation time advanced. The replay check retains the weight failure alongside the bounce and short roll. D22 repeats that condition.

| Run | Configuration | °C | Roll / POH ft | Error | Total / POH ft | Error | 50 ft KIAS | Result |
|---|---|---:|---:|---:|---:|---:|---:|---|
| D01 | Takeoff 3,150 lb | 14.6 | 1,664 / 1,710 | -2.68% | 2,484 / 2,566 | -3.21% | 78.45 | **wheel recontact** |
| D02 | Takeoff 2,600 lb | 14.6 | 982 / 1,038 | -5.39% | 1,633 / 1,589 | +2.80% | 71.48 | **wheel recontact, speed, ground roll** |
| D03 | Landing 50% | 14.7 | 993 / 1,091 | -8.97% | 2,882 / 2,810 | +2.59% | 81.91 | **Bounce, ground roll, weight readback** |
| D04 | Landing 100% | 14.7 | 890 / 857 | +3.75% | 2,642 / 2,644 | -0.07% | 78.05 | Pass |
| D05 | Takeoff 3,150 lb | 29.9 | 1,820 / 1,909 | -4.66% | 2,703 / 2,845 | -4.97% | 78.10 | Pass |
| D06 | Takeoff 2,600 lb | 29.9 | 1,099 / 1,159 | -5.16% | 1,769 / 1,760 | +0.48% | 71.37 | **speed, ground roll** |
| D07 | Landing 50% | 29.9 | 1,047 / 1,148 | -8.77% | 2,979 / 2,911 | +2.34% | 81.96 | **ground roll** |
| D08 | Landing 100% | 29.9 | 931 / 902 | +3.15% | 2,711 / 2,727 | -0.59% | 78.08 | Pass |
| D22 | Landing 50% | 14.7 | 990 / 1,091 | -9.25% | 2,875 / 2,810 | +2.32% | 81.91 | **ground roll** |

Only three of nine original-pilot runs passed. D22 had the correct load throughout, with no bounce, but its roll was 9.25% short. The original pilot spent 14.86 s between the gate and touchdown, versus 13.87 s in C03. It touched down about 93 ft later and 1.68 kt slower. D01 recontacted at ISA with a peak gear load of 1.37 kN. Both original light runs missed the speed and ground roll limits. A pass with the revised pilot cannot establish that these discrepancies are resolved for other pilot inputs.

### Separate diagnostic flights

D09–D12 and D23–D24 delayed the heavy rotation cue by 0.5 KIAS with all other revised pilot inputs unchanged. D18–D21 used the revised pilot at its original cues and an alternative loss curve. This increased the static deduction from 21% to 24% and widened its taper from J = 0.33–0.48 to 0.29–0.48. The intent was to redistribute acceleration along the roll, reducing the peak slope of the correction. These are temporary settings, excluded from all pass counts.

| Run | Configuration | °C | Roll / POH ft | Error | Total / POH ft | Error | 50 ft KIAS | Missed checks |
|---|---|---:|---:|---:|---:|---:|---:|---|
| D09 | Takeoff 3,150 lb | 14.6 | 1,718 / 1,710 | +0.47% | 2,529 / 2,566 | -1.47% | 79.11 | None |
| D10 | Takeoff 3,150 lb | 29.9 | 1,824 / 1,909 | -4.46% | 2,760 / 2,845 | -2.97% | 78.75 | None |
| D11 | Takeoff 3,150 lb | 5.0 | 1,583 / 1,591 | -0.53% | 2,384 / 2,399 | -0.59% | 79.38 | None |
| D12 | Takeoff 3,150 lb | 22.0 | 1,764 / 1,804 | -2.24% | 2,640 / 2,698 | -2.16% | 78.97 | None |
| D18 | Takeoff 3,150 lb | 14.6 | 1,715 / 1,710 | +0.27% | 2,547 / 2,566 | -0.75% | 79.10 | None |
| D19 | Takeoff 2,600 lb | 5.0 | 980 / 966 | +1.37% | 1,592 / 1,485 | +7.18% | 72.82 | **total distance** |
| D20 | Takeoff 3,150 lb | 29.9 | 1,822 / 1,909 | -4.57% | 2,779 / 2,845 | -2.31% | 78.74 | None |
| D21 | Takeoff 2,600 lb | 14.6 | 1,052 / 1,038 | +1.32% | 1,681 / 1,589 | +5.84% | 72.68 | None |
| D23 | Takeoff 3,150 lb | 14.6 | 1,718 / 1,710 | +0.48% | 2,531 / 2,566 | -1.40% | 79.11 | None |
| D24 | Takeoff 3,150 lb | 14.6 | 1,717 / 1,710 | +0.36% | 2,529 / 2,566 | -1.45% | 79.11 | None |

All six 71.5 KIAS tests stayed inside the limits without recontact. The three ISA runs lifted at 75.26–75.29 KIAS after 1,717–1,718 ft. That makes the result sensitive to half a knot of timing. The published 71 KIAS cue and every original failure remain in the regression. The alternative loss curve also avoided the ISA recontact, but D19 missed total distance in the cold. Neither diagnostic change is part of the aircraft or the revised pilot.

**Next test.** Keep the 71 KIAS cue and record the time to first pitch input, the rate of rotation and both tire loads. Repeat on an independent runway at matched density with the same pilot. A change fitted to the position of a brief tire load on this runway may fail elsewhere.

## Retraction and go-around

### Staged recovery from a 3° descent

The standard and higher-damping pilots used identical three-second power ramps and an acceleration target of 0.8 kt/s after commanding flaps up. Damping changes only the scripted pilot’s feedback on the rate of speed change. Each new case was flown once. Earlier mid-load comparisons were repeated twice.

| Run | lb | Load | Damping | Initial loss ft | Dip after clean command ft | Minimum fpm after command |
|---|---:|---|---:|---:|---:|---:|
| A28 | 3,150 | Rear | 0.04 | 29.03 | 12.77 | −157 |
| A29 | 3,150 | Rear | 0.12 | 28.92 | 0 | +83 |
| A30 | 2,600 | Rear | 0.04 | 26.76 | 0.66 | −17 |
| A31 | 2,600 | Rear | 0.12 | 26.65 | 0 | +357 |

The 0.12 pilot kept climbing after the clean command at both loads. The initial height loss occurred before this controller change and remains visible in both cases. Retain the 0.04 default as a stress test.

On 1.32, C22 repeated A29. Initial loss was 28.99 ft, minimum vertical speed after the clean command was +83 fpm and the aircraft reached 96.30 KIAS after 40 seconds. There was no second dip.

### Last notch

The new `go --start-flaps 50 --hold-kias` card continues the entry pilot's airspeed feedback with the same gains. The comparison uses the [original fixed-input entries](validation-1.31.md#flap-changes), nominal 85 KIAS, full lever, +0.16 trim, 10 s after commanding flaps up. Pitch input is measured relative to the entry position as a percentage of full travel in one direction.

| Active / fixed | lb | Load | Fixed end fpm | Active min fpm | Active end fpm | Active gain ft | Max stick change | Max speed error kt |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| B17 / F22 | 3,150 | Mid | −494 | +477 | +754 | 107 | 6.7% | 1.60 |
| B18 / F24 | 3,150 | Front | −445 | +491 | +740 | 108 | 5.9% | 1.49 |
| B19 / F25 | 3,150 | Rear | −616 | +467 | +777 | 109 | 8.3% | 1.82 |
| B20 / F27 | 2,600 | Front | −29 | +613 | +1,095 | 147 | 5.8% | 2.30 |
| B21 / F26 | 2,600 | Rear | −343 | +692 | +1,044 | 148 | 7.8% | 1.53 |

F denotes the earlier session SR20FE_V131b. The original and active entries matched within 0.1 KIAS and 2 fpm. All five active cases stayed in a climb with no warning or recorded separation. The input changes quantify the simulated control demand. There is no matched G6 stick or force measurement for comparison.

The 1.32 mid-load repeat C23 stayed above +476 fpm, finished at +753 fpm and gained 108 ft. Maximum pitch input change was 6.7% and the maximum speed error was 1.58 kt. This repeats B17 at one loading only.

## Stall, climb and cruise checks on 1.32

C19–21 and D15–17 repeated the nominal 3,150 lb aft, clean, 75% lever stall using `--confirm-recovery --onset-recovery`. All six met the [powered stall checks](../../tools/sr20g6/stall_gate.py) across two simulator starts. Roll excursions in the 1.5 s hold were 6.48°, 2.42°, 2.67°, 2.82°, 1.24° and 1.32°. The largest exceeded the 4.64° maximum in the [broader 1.31 series](validation-1.31.md#coordinated-stalls) but stayed inside the 15° limit. Maximum heading excursion was 2.31°. Break speeds were 62.65–64.27 KCAS, warning lead 5.66–7.14 kt and longest confirmed recovery 12.63 s. No renewed separation was recorded. The other 1.31 stall conditions have not been repeated on 1.32.

[Climb and cruise](../../tools/sr20g6/trial.py) outputs below use 15 samples each. The comparisons use measured conditions. Pressure altitude is the mean over the 15 samples. All four passed the project limits of 75 ft/min or 3 KTAS as applicable. Cruise shaft power was 0.23 percentage points above target against a 1.5 point limit.

| Run | Condition | Pressure altitude ft | Observed | Reference | Difference |
|---|---|---:|---:|---:|---:|
| C24 | 3,150 lb clean climb | 2,337 | 753 fpm | 731 fpm | +22 fpm |
| C25 | 2,600 lb cruise, 22.32 inHg, 2,500 rpm | 6,000 | 143.60 KTAS | 144.07 KTAS | −0.47 kt |
| D13 | 2,600 lb climb, half flaps | 6,123 | 670 fpm | 711 fpm | −41 fpm |
| D14 | 2,600 lb climb, full flaps | 6,210 | 590 fpm | 530 fpm | +60 fpm |

The two light climbs reproduce opposite errors previously observed near this altitude. Full-flap climb is 11.34% high even though the absolute difference passes. Keep this open. These checks do not cover the full performance matrix.

## Propeller loss sensitivity

The [plugin change](../../crates/sr20g6-core/src/installation.rs) starts the smooth reduction of installation loss at advance ratio J = 0.33 instead of 0.35. At or below 0.33 it still removes 21% of the simulator's forward propeller thrust. At J = 0.48 and above the entire correction is zero. Maximum change is about 2.66% of the simulator's uncorrected thrust. J uses true airspeed, propeller speed and diameter.

The 1.31 diagnostic flights used temporary overrides. At 0.34, B29 still exceeded the total distance limit (+7.12%). At 0.33, B34 reduced that error to +6.50%, with B33 hot and heavy at −4.73% roll and −2.89% total. The 1.32 build uses 0.33 without overrides. This is an empirical fit to the project’s low-altitude tests. The [rise in net thrust during the taper](../../tools/sr20g6/airframe.md#rolling-resistance-propeller-installation-loss-and-brakes-124) remains a limitation.

## Reproduce the comparisons

Use a [dedicated Field test session](../../tools/flight-test-harness/README.md#sr20-g6-field-edition) and a new output directory for each run. These examples assume `$acf` selects the 1.32 test copy, `$port` matches the session and `$out` is empty.

```powershell
python tools/sr20g6/takeoff.py --port $port --acf $acf --version 132 --pilot revised --weight 2600 --oat 5 --out "$out/light"
python tools/sr20g6/landing.py --port $port --acf $acf --version 132 --pilot revised --maximum --flaps 50 --out "$out/half"
python tools/sr20g6/maneuvers.py go --port $port --acf $acf --version 132 --start-flaps 50 --kias 85 --seconds 10 --hold-kias --cg mid --out "$out/last"
```

Omit `--pilot revised` to repeat the original runway procedure. Omit `--hold-kias` for the fixed-input retraction. Keep pilot profiles separate when comparing distances. Run `python tools/sr20g6/runway_gate.py SESSION` after a complete set. It recalculates events, distances and limits from the recorded samples, requires a consistent pilot and driver for each test, and lists any missing or failed runs. It exits nonzero if the extended set is incomplete or fails. Review the simulator log separately. Diagnostic overrides remain excluded from acceptance.

## Evidence and scope

The four hidden sessions produced 123 runs, including diagnostics and rejected attempts. The totals by session were 34 for R131a, 34 for R131b, 31 for R132c and 24 for R132d. Run IDs use the session letter and queue number. In the local review, open `release-review.html` for linked traces or the adjacent CSV files for values. The climb and cruise table links to `performance.csv`. The full climb and cruise traces are in the four corresponding `trial.json` files.

All four sessions shut down cleanly. Harness restoration and the additional 34 saved-state checks passed. The simulator first loaded 1.27, then switched to the separate test aircraft. Temporary control ownership messages on the initial load cleared before testing. The logs also contain unrelated SAM and XJet startup messages. The 1.32 plugin SHA-256 is `9e4f908f49a02d5b4de56b678c8f2c132bc5aaeacc5a9b2e9129e3880a145576`. The aircraft file SHA-256 is `21ade225bb2ae9cbdccec2893ed9e5440238e7ad87168190d772716b2032c1f6`.

All handling results are from scripted controls. No physical control forces, pilot assessment or additional flight-test records were available. The installed main aircraft remains at 1.27.
