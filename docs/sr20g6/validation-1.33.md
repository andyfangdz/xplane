# SR20 G6 Field Edition 1.33 · contact, flap drag and control response

16 December 2026 · X-Plane 12.4.5-b1 · simulator development only

**Retain the separate trial.** The spring and damping changes, rolling resistance and flap drag brought all 24 revised-pilot KCDW runway cards inside the existing limits. The earlier 1.32 heavy ISA recontact did not recur there. At KMMU one heavy takeoff still recontacted. The original pilot passed 3 of 8 at KCDW. Both checks prevent a general release recommendation.

## What changed

[1.32](runway-1.32.md) had a repeatable return to wheel contact after initial liftoff in three heavy ISA takeoffs at KCDW. Delaying the rotation cue helped in diagnostics. In 1.33 the cue stays at 71 KIAS with the same feedback, slew limits and climb reference as in the 1.32 revised pilot. The original pilot remains the default.

* The [flap coefficients](../../crates/sr20g6-core/src/flaps.rs) now include drag. For actual deployment fraction f the native drag scale is `0.044 + 0.018 × clamp(2f − 1, 0, 1)`. X-Plane still supplies the flap deflection law. The [plugin](../../plugins/sr20g6-field/src/airframe/mod.rs) hands lift, drag and moment back as a group when another writer intervenes. It leaves the other writer’s value untouched.
* The [aircraft file](../../tools/sr20g6/airframe.py) sets rolling resistance to 0.036, up from 0.030. Brake authority, static thrust, installation loss, tire pressures, wing polars and elevator travel are unchanged. No control corrections are applied for runway, speed target, distance, load or temperature.
* The two main strut damping values change together from 354.12 to 456 in the aircraft file. Trial S also scales the preload and maximum-load forces of all three struts by 3,150/3,600. The original maximum-load points added to 3,600 lb, the donor's maximum mass. The scaled points add to 3,150 lb, preserving the modeled front/rear load split and both deflections. Nose damping is unchanged. These settings are empirical. There is no measured SR20 strut curve in the source data.
* The [landing recorder](../../tools/sr20g6/landing.py) keeps startup samples separately until simulator time advances and checks mass, aircraft and override ownership before accepting a flight. An incorrect weight on the first fresh frame stops the run.
* The [runway review](../../tools/sr20g6/runway_gate.py) replays the traces and checks the measured drag scale and rolling resistance on 1.33. It keeps both airports separate and retains every rejection. Runs with individual aircraft or pilot overrides are diagnostic only.

## Development flights on 1.32

Session A used three matched copies and the same 71 KIAS heavy rotation cue. The original, increased and reduced main damping settings (354.12, 530 and 240) all showed recontact on KCDW runway 22. Corresponding KMMU runway 23 runs stayed clear. Peak gear force after the first loss of contact at KCDW was 135, 402 and 237 N respectively. Changing damping alone did not solve the original case.

A07 and A08 tested the scales 0.044 at half and 0.067 at full flaps. The 2,600 lb climb errors near 6,000 ft changed from −41 and +60 ft/min to +14 and +13. A09–26 explored the runway effect. With the 0.044 half-flap scale the aircraft recontacted at ISA with 0.034 rolling resistance, and at 30°C with 0.037. At 0.036 all six tests A21–26 stayed in band, including all four temperatures at 3,150 lb.

A27–32 checked two weaker rolling brake coefficients. At 0.244 the original half-flap roll was 4.30% short, but the full-flap rolls exceeded the limit at ISA and 30°C. Hot full-flap flights A28 and A31 bounced before braking at 0.067 and 0.069 drag. A33 was labeled hot but actually measured 14.65°C, so it is an ISA repeat. The compiled trial retains 0.26 rolling brake authority and uses an intermediate full-flap drag scale of 0.062.

## Runway verification

Dry, calm, 50% flaps for takeoff and maximum braking from a 3° approach for landing. The [POH dataset](../../tools/sr20g6/poh/ground.csv) uses P/N 11934-005 Reissue A with TC 21-01. Interpolation uses measured pressure altitude and temperature. The thresholds remain 5% for ground roll, 7% for total distance and 3 KIAS for both takeoff speeds. Reference speeds are 75/81 KIAS at 3,150 lb and 69/75 at 2,600 lb. Any wheel recontact on takeoff or loss of both mains on landing rejects the run. Distances displayed for rejected flights are diagnostic.

| Session | Pilot | Main damping | Field | Passed | Misses |
| --- | --- | ---: | --- | ---: | --- |
| B | revised | 354.12 | KCDW | 21/24 | B04, B31, B32 |
| B | revised | 354.12 | KMMU | 2/6 | B23, B24, B27, B28 |
| C | revised | 456.00 | KCDW | 24/24 | — |
| C | revised | 456.00 | KMMU | 2/6 | C23, C24, C27, C28 |
| S | revised | 456.00 | KCDW | 24/24 | — |
| S | revised | 456.00 | KMMU | 5/6 | S27 |
| E | original | 456.00 | KCDW | 3/8 | E02, E03, E05, E06, E07 |

### What changed between builds

B and C share a plugin. C changes only main-wheel damping. In B all three full-flap ISA arrivals briefly lost the mains 0.27–0.36 s after touchdown, before braking. The first 0.55 s of the same three arrivals on C showed continuous contact. Peak acceleration rose from 1.84–1.86 g to 1.94–1.98 g. Heavy KMMU ISA takeoffs still put 356–454 N back on the gear, down from 507–611 N on B.

C33–38 and two further diagnostics in D tried four percentage points less back stick during rotation. The cues stayed at 71 and 62 KIAS. This cleared the two ISA cases at KMMU and moved the problem to the heavy hot and cold runs at KCDW. The light cold total ran 7.02% long. The comparison below keeps the same pilots as 1.32. Only the spring force settings differ between C and S.

With S the revised pilot passed all 24 KCDW checks. Three ISA and three 30°C heavy takeoffs stayed clear. The three cold light takeoffs were 6.53–6.56% long to 50 ft. Across both airports, light crossings were 72.37–72.78 KIAS, within the 3 KIAS tolerance but consistently low. At KCDW the four half-flap rolls were 1.91–2.68% short and all six full-flap rolls were 0.55–3.29% long. The three full-flap ISA landings retained main-wheel contact. Their first 0.55 s peaked at 1.88–1.94 g, with minimum gear force between 965 and 1,202 N.

At KMMU the same pilot passed five of six. S27 had one sample off the runway at 1,686 ft. Aerodynamic normal force was still 13.31 kN and pitch rate was +6.34°/s. The right main returned for four samples from +0.030 through +0.148 s, peaking at 165.49 N. S01 and S28 first cleared nearer 1,710 ft at +4.71 and +4.44°/s and stayed clear. A single early airborne sample counts. The 1.33 gate therefore still fails. The three repeats do not give a reliable failure probability.

### Matched flight cards on S

| Run | Field | Card | lb | Flaps | °C | Roll / ref ft | Error | Total / ref ft | Error | Lift or touch / 50 ft KIAS | Misses |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| S01 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1707 / 1712 | -0.26% | 2548 / 2568 | -0.78% | 74.46 / 79.08 | — |
| S02 | KMMU | Takeoff | 2,600 | 50% | 14.6 | 1052 / 1039 | +1.21% | 1687 / 1590 | +6.11% | 67.58 / 72.58 | — |
| S03 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1714 / 1710 | +0.21% | 2539 / 2566 | -1.07% | 74.91 / 79.31 | — |
| S04 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1827 / 1909 | -4.26% | 2770 / 2845 | -2.64% | 74.02 / 78.96 | — |
| S05 | KCDW | Landing | 3,150 | 100% | 14.7 | 871 / 857 | +1.59% | 2610 / 2644 | -1.29% | 62.81 / 78.07 | — |
| S06 | KCDW | Takeoff | 2,600 | 50% | 14.6 | 1040 / 1038 | +0.14% | 1676 / 1589 | +5.50% | 67.40 / 72.73 | — |
| S07 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 971 / 966 | +0.48% | 1582 / 1485 | +6.53% | 67.40 / 72.77 | — |
| S08 | KMMU | Takeoff | 3,150 | 50% | 29.9 | 1872 / 1911 | -2.01% | 2785 / 2847 | -2.19% | 74.25 / 78.77 | — |
| S09 | KMMU | Takeoff | 2,600 | 50% | 29.9 | 1142 / 1160 | -1.55% | 1830 / 1762 | +3.88% | 67.20 / 72.37 | — |
| S10 | KCDW | Landing | 3,150 | 100% | 29.9 | 932 / 902 | +3.29% | 2697 / 2727 | -1.10% | 63.00 / 78.07 | — |
| S11 | KCDW | Landing | 3,150 | 50% | 14.7 | 1070 / 1091 | -1.91% | 2890 / 2810 | +2.85% | 69.89 / 81.92 | — |
| S12 | KCDW | Takeoff | 2,600 | 50% | 29.9 | 1141 / 1159 | -1.56% | 1818 / 1760 | +3.26% | 67.29 / 72.59 | — |
| S13 | KCDW | Landing | 3,150 | 50% | 29.9 | 1123 / 1148 | -2.19% | 2969 / 2911 | +1.98% | 70.19 / 81.93 | — |
| S14 | KCDW | Takeoff | 3,150 | 50% | 5.0 | 1582 / 1591 | -0.59% | 2390 / 2399 | -0.35% | 74.55 / 79.55 | — |
| S15 | KCDW | Landing | 3,150 | 50% | 5.0 | 1026 / 1055 | -2.68% | 2838 / 2748 | +3.26% | 69.60 / 81.96 | — |
| S16 | KCDW | Landing | 3,150 | 100% | 5.0 | 834 / 829 | +0.55% | 2547 / 2593 | -1.77% | 62.52 / 78.07 | — |
| S17 | KCDW | Takeoff | 3,150 | 50% | 22.0 | 1759 / 1804 | -2.52% | 2648 / 2698 | -1.87% | 74.34 / 79.14 | — |
| S18 | KCDW | Takeoff | 2,600 | 50% | 22.0 | 1090 / 1095 | -0.49% | 1741 / 1670 | +4.21% | 67.39 / 72.62 | — |
| S19 | KCDW | Landing | 3,150 | 50% | 22.0 | 1091 / 1118 | -2.41% | 2925 / 2858 | +2.35% | 69.98 / 81.91 | — |
| S20 | KCDW | Landing | 3,150 | 100% | 22.0 | 899 / 879 | +2.29% | 2655 / 2684 | -1.06% | 62.86 / 78.08 | — |
| S21 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1717 / 1710 | +0.37% | 2539 / 2566 | -1.08% | 74.95 / 79.30 | — |
| S22 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1824 / 1909 | -4.44% | 2770 / 2845 | -2.63% | 73.96 / 78.95 | — |
| S23 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1717 / 1710 | +0.38% | 2539 / 2566 | -1.09% | 74.94 / 79.30 | — |
| S24 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1824 / 1909 | -4.46% | 2770 / 2845 | -2.64% | 73.96 / 78.95 | — |
| S25 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 974 / 966 | +0.74% | 1583 / 1485 | +6.54% | 67.46 / 72.77 | — |
| S26 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 975 / 966 | +0.91% | 1583 / 1485 | +6.56% | 67.49 / 72.78 | — |
| S27 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1684 / 1712 | -1.64% | 2548 / 2568 | -0.80% | 74.09 / 79.07 | wheel recontact |
| S28 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1708 / 1712 | -0.22% | 2548 / 2568 | -0.79% | 74.46 / 79.08 | — |
| S29 | KCDW | Landing | 3,150 | 100% | 14.7 | 871 / 857 | +1.63% | 2612 / 2644 | -1.22% | 62.81 / 78.07 | — |
| S30 | KCDW | Landing | 3,150 | 100% | 14.7 | 872 / 857 | +1.66% | 2616 / 2644 | -1.07% | 62.75 / 78.07 | — |

### Original pilot

E used the same S aircraft data at KCDW with the original test pilot. It passed three of eight. The hot heavy takeoff returned to the wheels with a 1,347 N peak. Both light takeoffs missed speed at 50 ft by more than 3 KIAS. Both half-flap ground rolls were short. The half-flap 50 ft to touchdown intervals were 15.15 and 14.95 s, versus 14.06 and 13.87 s in S11 and S13. The original pilot touched down at 68.01 and 68.35 KIAS, about 1.9 knots slower than the revised pilot. Both full-flap landing controls passed. Keep the original profiles as regression cases.

| Run | Field | Card | lb | Flaps | °C | Roll / ref ft | Error | Total / ref ft | Error | Lift or touch / 50 ft KIAS | Misses |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| E01 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1722 / 1710 | +0.69% | 2490 / 2566 | -3.00% | 75.04 / 78.64 | — |
| E02 | KCDW | Takeoff | 2,600 | 50% | 14.6 | 998 / 1038 | -3.85% | 1635 / 1589 | +2.91% | 66.49 / 71.69 | liftoff or obstacle speed |
| E03 | KCDW | Landing | 3,150 | 50% | 14.7 | 995 / 1091 | -8.80% | 2919 / 2810 | +3.89% | 68.01 / 81.92 | roll |
| E04 | KCDW | Landing | 3,150 | 100% | 14.7 | 871 / 857 | +1.60% | 2610 / 2644 | -1.27% | 62.81 / 78.07 | — |
| E05 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1833 / 1909 | -3.96% | 2713 / 2845 | -4.63% | 74.12 / 78.32 | wheel recontact |
| E06 | KCDW | Takeoff | 2,600 | 50% | 29.9 | 1116 / 1159 | -3.71% | 1774 / 1760 | +0.76% | 66.74 / 71.58 | liftoff or obstacle speed |
| E07 | KCDW | Landing | 3,150 | 50% | 29.9 | 1052 / 1148 | -8.38% | 3006 / 2911 | +3.25% | 68.35 / 81.93 | roll |
| E08 | KCDW | Landing | 3,150 | 100% | 29.9 | 922 / 902 | +2.16% | 2688 / 2727 | -1.43% | 63.02 / 78.07 | — |

### Contacts on the verification flights

Times of observed faults are relative to the first sample with no wheel contact on takeoff or the first wheel contact on landing. First and last observations can belong to different wheels or distinct events. Peak force is the vertical contribution from all landing gear during returning contact. The table counts samples. Several samples can describe a single bounce.

| Run | Contact change | First s | Last s | Samples | Peak return N | Initial pitch rate °/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| B04 | both mains off | 0.275 | 0.330 | 2 | — | -6.32 |
| B23 | right | 0.038 | 0.187 | 5 | 507 | +6.86 |
| B24 | right | 0.045 | 0.092 | 2 | 79 | +6.34 |
| B27 | left, right | 0.096 | 0.254 | 4 | 604 | +7.15 |
| B28 | left, right | 0.106 | 0.275 | 5 | 611 | +7.09 |
| B31 | both mains off | 0.306 | 0.361 | 2 | — | -2.77 |
| B32 | both mains off | 0.296 | 0.333 | 2 | — | -2.84 |
| C23 | right | 0.050 | 0.168 | 5 | 454 | +6.62 |
| C24 | right | 0.055 | 0.176 | 4 | 199 | +6.49 |
| C27 | right | 0.094 | 0.155 | 3 | 356 | +6.45 |
| C28 | right | 0.062 | 0.179 | 4 | 389 | +6.47 |
| S27 | right | 0.030 | 0.148 | 4 | 165 | +6.34 |
| E05 | left, right | 0.032 | 0.336 | 5 | 1347 | +4.71 |

## Handling and performance

### Aft-CG stalls

All nine E stalls used 3,150 lb, aft CG, wings level, a 1.5 s hold, onset recovery and recovery confirmation. The clean cases used 0.75 lever travel. They passed the [powered regression](../../tools/sr20g6/stall_gate.py) with a maximum roll excursion of 2.22°. The six idle stalls are separate observations. No recovery showed renewed separation or a secondary stall. The POH speed errors in this table apply only to the idle cases.

| Card | Flaps | Lever | Break KIAS | Error KIAS | Warning margin kt | Roll ° | Heading ° | Recovery confirmed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E09 | 0% | 0.75 | 65.28 | — | 7.07 | 2.22 | 1.09 | 12.39 |
| E10 | 0% | 0.75 | 65.14 | — | 7.22 | 1.47 | 0.62 | 12.02 |
| E11 | 0% | 0.75 | 66.30 | — | 6.03 | 1.35 | 1.40 | 12.19 |
| E12 | 50% | 0.0 | 65.70 | +1.70 | 6.54 | 0.40 | 0.18 | 9.95 |
| E13 | 50% | 0.0 | 65.24 | +1.24 | 6.98 | 0.94 | 0.60 | 9.62 |
| E14 | 50% | 0.0 | 65.35 | +1.35 | 6.92 | 0.25 | 0.40 | 9.57 |
| E15 | 100% | 0.0 | 60.51 | +0.51 | 6.60 | 1.85 | 0.96 | 9.78 |
| E16 | 100% | 0.0 | 60.56 | +0.56 | 6.52 | 0.31 | 0.30 | 9.82 |
| E17 | 100% | 0.0 | 60.05 | +0.05 | 7.03 | 0.83 | 0.58 | 9.96 |

### Go-around and last-notch retraction

E18–19 start on a 3° descent at aft CG with a three-second power ramp. Both lost about 29.2 ft initially. At 0.04 pilot pitch-rate damping, E18 dipped another 17.2 ft from the local high after the clean command and reached −203 fpm. At 0.12 E19 stayed at or above +84 fpm after the command. Both finished over 140 ft above the height at the clean command. The table gives the end height relative to the start. Damping here is a scripted pilot control gain, distinct from landing gear damping.

E20–21 start with 50% flaps at mid CG and 85 KIAS. The ten-second fixed-stick retraction ended essentially level with its starting height but descending. The speed-controlled retraction needed up to 6.7% pitch input change and ended climbing. Keep all four cases. The governor stayed below 2,710 RPM on these cards. There is no matching G6 response trace to validate the pitch transient.

| Card | Input | Peak RPM | Initial low ft | Dip after clean ft | Height at end ft | Final speed KIAS | Final fpm |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| E18 | Staged 0.04 | 2704 | -29.2 | 17.2 | 192.1 | 96.3 | +710 |
| E19 | Staged 0.12 | 2704 | -29.2 | 0.0 | 193.9 | 96.3 | +572 |
| E20 | 85 fixed | 2703 | — | — | 0.1 | 96.3 | -492 |
| E21 | 85 held | 2700 | — | — | 108.2 | 84.3 | +730 |

### Climb and cruise

C29–30 used build C. E uses build S. S changes only the ground spring force points from C. Flap drag and power data are identical. Each comparison below uses the measured pressure altitude. The existing limits are 75 fpm for climb, 3 KTAS and 1.5 percentage points of rated power for cruise.

| Card | lb | PA ft | Flaps | Metric | Observed | Reference | Error | Difference | Status |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| C29 | 2,600 | 6211 | 50% | fpm | 719.50 | 705.76 | +13.74 | +1.95% | Pass |
| C30 | 2,600 | 6188 | 100% | fpm | 572.10 | 531.59 | +40.50 | +7.62% | Pass |
| E22 | 3,150 | 2351 | 0% | fpm | 752.23 | 730.02 | +22.21 | +3.04% | Pass |
| E23 | 2,600 | 6000 | 0% | ktas | 143.59 | 144.07 | -0.47 | -0.33% | Pass |
| E23a | 3,150 | 2342 | 50% | fpm | 692.72 | 662.57 | +30.15 | +4.55% | Pass |
| E23b | 3,150 | 2221 | 100% | fpm | 578.88 | 570.63 | +8.24 | +1.44% | Pass |
| E23c | 2,600 | 2339 | 50% | fpm | 975.12 | 932.19 | +42.93 | +4.61% | Pass |
| E23d | 2,600 | 2335 | 100% | fpm | 833.68 | 807.04 | +26.64 | +3.30% | Pass |
| E23e | 3,150 | 6099 | 50% | fpm | 479.38 | 471.99 | +7.39 | +1.57% | Pass |
| E23f | 3,150 | 6102 | 100% | fpm | 353.49 | 335.87 | +17.62 | +5.24% | Pass |

All nine climb checks ran high. At 2,600 lb near 6,000 ft the half-flap error fell from −41 fpm to +14 and full flaps from +60 fpm to +41. The largest absolute error in the new set was +43 fpm. E23 measured 66.31% power against 66.08%. All ten checks passed. The positive climb bias and the remaining [matrix](../../tools/sr20g6/matrix.md) still warrant review.

### Simulated control response

E24 applied ±10% commands in pitch, roll and yaw in the simulator. The [offline replay](../../tools/sr20g6/forces.md#replay-pilot-response-offline) checked 51 samples from 126.00 to 128.77 KIAS. All six rate changes had the expected sign and maximum surface error was below 0.000001° relative to the software mixing model. This is a software consistency check. It does not measure stick forces or validate the hardware profile.

## Reproduce and inspect

Use a [dedicated hidden session](../../tools/flight-test-harness/README.md#sr20-g6-field-edition), a separate output folder per card and a fresh session for each pilot. The examples use the separately installed trial. `$port` must match the active test session.

```powershell
$acf = 'Aircraft/SR20 G6 Field Trials/r133a/SR20_G6.acf'
python tools/sr20g6/takeoff.py --acf $acf --version 133 --port $port --weight 3150 --pilot revised --field KMMU --out "$out/mmu"
python tools/sr20g6/landing.py --acf $acf --version 133 --port $port --maximum --flaps 100 --pilot revised --out "$out/full"
python tools/sr20g6/runway_gate.py $out --require-independent
```

The gate expects both weights and both landing flap configurations at KCDW in ISA, 5°C, 22°C and 30°C. The independent set uses both weights at ISA and 30°C at KMMU. The two examples alone will return an incomplete result. On this trial evaluate the `spring` subfolder of session D directly for the full S set. Review standalone legacy results at `original_conditions`. A missing extended set keeps the overall exit code nonzero.

The session prefix is `Output/performance-tests/SR20FE_G133` under the simulator root. Add the lowercase session letter. The interactive report labels the spring runs S01–S30 and rotation diagnostics X33–X40. X33–38 are in C. X39–40 are in D under `rotation` with the same aircraft file, pilot and script hashes as C.

* A contains the 33 development flights on 1.32 including two climbs. B contains 30 revised runway tests and two climbs. C completed the same 32, then six diagnostic runs. The independent harness limit of 40 minutes ended C during a seventh diagnostic. C39 recorded a connection failure and could not release overrides through the disconnected simulator. C40 never started. C39 remains in the evidence. It provides no score. The whole-session gate fails for C. The earlier comparisons in the tables use all 30 standard runway cards C01–28 and C31–32 only.
* D includes the two repeated cold diagnostics and the spring comparison. E contains eight original-pilot runway cases, nine stalls, four retractions or go-arounds, seven climbs, one cruise and one control-response check. There are 165 completed runs including diagnostics and rejected measurements, plus the interrupted diagnostic.
* All five X-Plane processes exited cleanly without a forced stop. The C harness reported the timeout described above. Each harness verified restoration and protected state. The 39 additional saved-state comparisons matched after each session. The logs show unrelated SAM and XJet messages and a transient conflict during initial aircraft load. The controller released the overrides before the test copy loaded.

The plugin SHA-256 is `910e55d153795b7eef3b6a0ea64ba36e96715ca83b8b54a926653a7af3d4a33c`. The S aircraft file SHA-256 is `12e8fb63f24e8acc57ca3c0054ba3c56344a9b4055145370aca803ea876dc606`. The packaged trial uses the same executable and aircraft data as the flight tests. The main aircraft remains 1.27.

**Scope.** Scripted simulator results only. Neither physical grip forces nor the strut response have independent aircraft measurements. These cards do not establish equivalence to an aircraft, suitability for flight training, or coverage of other surfaces, weather, installations and pilot inputs.
