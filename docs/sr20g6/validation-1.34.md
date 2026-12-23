# SR20 G6 Field Edition 1.34 · retraction and runway response

16 December 2026 · X-Plane 12.4.5-b1 · simulation only

**Hold release.** The separate 1.34 trial improved the 85 KIAS fixed-input flap retraction and brought both light takeoff profiles inside the speed limits. The original pilot passed five of eight matched runway tests, up from three. The revised pilot fell from 29 to 26 passes on the same 30 tests. Wheel returns persisted and the original go-around still had a second dip. Keep the main aircraft at 1.27 and retain 1.33 for comparison.

## What changed from 1.33

The [earlier trial](validation-1.33.md) passed 24/24 revised-pilot flights at KCDW, 5/6 at KMMU and 3/8 original-pilot flights. The 1.34 test uses the same scripted pilots, controls, loading and POH references. The original pilot remains the default. The new model uses three continuous changes.

* The [flap moment coefficient](../../crates/sr20g6-core/src/flaps.rs) is −0.25 instead of −0.22 up to the first detent. From there it interpolates to −0.40 at full deployment. X-Plane applies its native deflection law. Adding nose-down moment with half flaps reduces the forward input needed to establish the initial climb. That moment disappears on retraction. The change leaves the lift and drag curves alone.
* The [installation loss](../../crates/sr20g6-core/src/installation.rs) starts tapering at advance ratio 0.308 instead of 0.33. It still subtracts 21% of static thrust and reaches zero loss at 0.48. For true airspeed V in m/s, J is V divided by propeller rev/s and 1.8796 m diameter. The share of forward thrust removed is 0.21 × (1 − S((J − 0.308) / 0.172)), with S(x) = u²(3 − 2u) and u = clamp(x, 0, 1).
* The [braking model](../../crates/sr20g6-core/src/braking.rs) retains the 0.75 static hold. It blends to 0.283 from 0.5 to 3 m/s and then to 0.177 between 20 and 34 m/s, using S on normalized absolute ground speed in each transition. This effective friction curve is an empirical fit to the simulator. Real tire and brake torque data remain unavailable. The model never selects coefficients from the pilot, field, temperature, distance or test result.

The [aircraft file](../../tools/sr20g6/airframe.py) is identical to the installed 1.33 trial. Wing polars, loading, 0.036 rolling resistance, main damping, power linkage and governor remain unchanged. No flight controller was added to the aircraft.

## Diagnostic comparisons

Run labels identify flights, including rejected ones. A used temporary settings on an isolated 1.33 aircraft. No A flight qualifies the compiled model.

| Run | Change | Result |
| --- | --- | --- |
| A01 / A02 / A15 | Half-flap moment −0.24 / −0.26 / −0.25 | Fixed 85 KIAS retraction ended at −109 / +328 / +104 fpm versus −492 on 1.33 |
| A09 / A21 | Original staged pilot, −0.26 / −0.25 | The second dip grew to 20.7 / 19.9 ft from 17.2 ft on 1.33 |
| A16–20 | −0.25, previous propeller taper | Both hot heavy departures recontacted. Cold light total was 8.12% long |
| A22–25 | Half lift 0.68 instead of 0.65 | Cold total came inside the limit. Original hot light crossing fell to 71.73 KIAS. Rejected |
| A26–31 | Start taper at 0.31 | Cold light total came within 0.004 percentage points of the limit. Original hot heavy recontacted |
| A32–38 | 0.305 then 0.308 | 0.305 helped both hot heavy cases but recontacted on a heavy ISA departure. The single 0.308 ISA flight stayed clear. Keep the compiled repeats below |

B used the compiled moment and 0.308 taper with rolling brake coefficients of 0.28 and 0.17. The original half-flap ISA roll improved from −8.80% to −3.51%. The hot full-flap roll was +6.00%, with full brake application delayed by skid and release. B passed 6/8. T01–03 increased the lower-speed coefficient to 0.286. The original ISA half-flap roll was −4.39%, the revised hot full-flap roll +3.97% and revised hot half-flap +5.47%. The final intermediate settings aim to limit the opposing errors. They need independent verification.

C compared the 1.33 spring travel with 50 and 100 mm at the same preload and maximum-weight forces. The larger deflection was an experiment. In matched original hot takeoffs, peak returning gear force fell from 612 to 500 N. Both departures failed. The longer-travel revised pilot missed one of seven, the heavy KCDW ISA takeoff. The standard travel missed two of those seven, one light ISA takeoff and one full-flap landing. This comparison did not establish a robust advantage for the new spring curve. The trial retains the 1.33 geometry and spring settings.

## Runway review

Dry, calm, half flaps on takeoff. The landing checks use a three-degree approach and maximum braking. The [project references](../../tools/sr20g6/poh/ground.csv) use P/N 11934-005 Reissue A with TC 21-01, interpolated for measured pressure altitude and temperature. The targets for liftoff and crossing 50 ft are 75 and 81 KIAS at 3,150 lb, 69 and 75 KIAS at 2,600 lb. The existing limits are ±3 KIAS, ±5% on ground roll and ±7% on total distance. A wheel returning after liftoff or both mains clearing after touchdown rejects the run. Distances in those rows are diagnostic.

| Same profiles and conditions | 1.33 | 1.34 | Additional 1.34 repeats |
| --- | ---: | ---: | ---: |
| Revised KCDW | 24/24 | 20/24 | 1/3 |
| Revised KMMU | 5/6 | 6/6 | — |
| Original KCDW | 3/8 | 5/8 | 1/2 |

All 33 revised flights together gave 27 passes. Original flights D01–08 and S01–02 gave 6/10. S01–02 preceded D. Keep every repeat. KMMU serves as a second profile with different terrain, but the same fields have now been used for multiple iterations. For a fresh independent check, reserve another runway before selecting any more coefficients.

### Revised pilot

All takeoff speeds fell within tolerance. At 2,600 lb, the speed at 50 ft increased from 72.37–72.78 KIAS on 1.33 to 73.01–73.48. The three cold light totals were 6.90–6.91% long, leaving about a tenth of a percentage point. R07 and R15 both repeated their wheel returns after restart. R19 returned while the other two matched heavy ISA flights stayed clear. All three hot heavy departures at KCDW and all six KMMU takeoffs passed. The hot full-flap landing R06 ran long. R33 passed on repeat.

| Run | Field | Card | lb | Flaps | °C | Roll / ref ft | Error | Total / ref ft | Error | Lift or touch / 50 ft KIAS | Misses |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| R01 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1822 / 1909 | -4.55% | 2792 / 2845 | -1.84% | 74.31 / 79.50 | — |
| R02 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1668 / 1712 | -2.56% | 2562 / 2568 | -0.24% | 74.23 / 79.56 | — |
| R03 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1714 / 1710 | +0.23% | 2556 / 2566 | -0.40% | 75.30 / 79.85 | — |
| R04 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 974 / 966 | +0.82% | 1588 / 1485 | +6.91% | 67.73 / 73.48 | — |
| R05 | KCDW | Landing | 3,150 | 100% | 14.7 | 876 / 857 | +2.21% | 2617 / 2644 | -1.02% | 62.80 / 78.07 | — |
| R06 | KCDW | Landing | 3,150 | 100% | 29.9 | 951 / 902 | +5.33% | 2717 / 2727 | -0.36% | 63.02 / 78.07 | roll |
| R07 | KCDW | Takeoff | 2,600 | 50% | 14.6 | 1043 / 1038 | +0.42% | 1682 / 1589 | +5.88% | 67.76 / 73.40 | wheel recontact |
| R08 | KMMU | Takeoff | 2,600 | 50% | 14.6 | 1058 / 1039 | +1.80% | 1694 / 1590 | +6.53% | 67.97 / 73.26 | — |
| R09 | KCDW | Takeoff | 2,600 | 50% | 29.9 | 1141 / 1159 | -1.61% | 1826 / 1760 | +3.72% | 67.59 / 73.21 | — |
| R10 | KCDW | Landing | 3,150 | 50% | 14.7 | 1123 / 1091 | +2.99% | 2937 / 2810 | +4.54% | 69.91 / 81.92 | — |
| R11 | KCDW | Landing | 3,150 | 50% | 29.9 | 1205 / 1148 | +4.97% | 3041 / 2911 | +4.47% | 70.29 / 81.93 | — |
| R12 | KCDW | Takeoff | 3,150 | 50% | 5.0 | 1574 / 1591 | -1.06% | 2405 / 2399 | +0.25% | 74.80 / 80.08 | — |
| R13 | KCDW | Landing | 3,150 | 50% | 5.0 | 1071 / 1055 | +1.54% | 2869 / 2748 | +4.38% | 69.69 / 81.95 | — |
| R14 | KCDW | Landing | 3,150 | 100% | 5.0 | 834 / 829 | +0.62% | 2543 / 2593 | -1.92% | 62.65 / 78.08 | — |
| R15 | KCDW | Takeoff | 3,150 | 50% | 22.0 | 1740 / 1804 | -3.59% | 2668 / 2698 | -1.12% | 74.42 / 79.67 | wheel recontact |
| R16 | KCDW | Takeoff | 2,600 | 50% | 22.0 | 1093 / 1095 | -0.18% | 1748 / 1670 | +4.64% | 67.75 / 73.26 | — |
| R17 | KCDW | Landing | 3,150 | 50% | 22.0 | 1163 / 1118 | +3.99% | 2985 / 2858 | +4.43% | 70.09 / 81.91 | — |
| R18 | KCDW | Landing | 3,150 | 100% | 22.0 | 910 / 879 | +3.54% | 2664 / 2684 | -0.73% | 62.92 / 78.09 | — |
| R19 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1668 / 1710 | -2.49% | 2556 / 2566 | -0.40% | 74.56 / 79.85 | wheel recontact |
| R20 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1824 / 1909 | -4.43% | 2792 / 2845 | -1.84% | 74.33 / 79.50 | — |
| R21 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1714 / 1710 | +0.23% | 2557 / 2566 | -0.38% | 75.29 / 79.85 | — |
| R22 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1823 / 1909 | -4.48% | 2793 / 2845 | -1.82% | 74.32 / 79.50 | — |
| R23 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 974 / 966 | +0.79% | 1588 / 1485 | +6.90% | 67.74 / 73.48 | — |
| R24 | KCDW | Takeoff | 2,600 | 50% | 5.0 | 977 / 966 | +1.04% | 1588 / 1485 | +6.91% | 67.77 / 73.48 | — |
| R25 | KMMU | Takeoff | 3,150 | 50% | 29.9 | 1865 / 1911 | -2.38% | 2807 / 2847 | -1.42% | 74.54 / 79.31 | — |
| R26 | KMMU | Takeoff | 2,600 | 50% | 29.9 | 1145 / 1160 | -1.31% | 1839 / 1762 | +4.35% | 67.55 / 73.01 | — |
| R27 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1665 / 1712 | -2.71% | 2562 / 2568 | -0.24% | 74.18 / 79.56 | — |
| R28 | KMMU | Takeoff | 3,150 | 50% | 14.6 | 1668 / 1712 | -2.57% | 2561 / 2568 | -0.29% | 74.23 / 79.55 | — |
| R29 | KCDW | Landing | 3,150 | 100% | 14.7 | 873 / 857 | +1.82% | 2619 / 2644 | -0.95% | 62.74 / 78.07 | — |
| R30 | KCDW | Landing | 3,150 | 100% | 14.7 | 872 / 857 | +1.72% | 2615 / 2644 | -1.09% | 62.78 / 78.07 | — |
| R31 | KCDW | Takeoff | 3,150 | 50% | 22.0 | 1738 / 1804 | -3.68% | 2668 / 2698 | -1.12% | 74.39 / 79.68 | wheel recontact |
| R32 | KCDW | Takeoff | 2,600 | 50% | 14.6 | 1042 / 1038 | +0.40% | 1682 / 1589 | +5.87% | 67.74 / 73.40 | wheel recontact |
| R33 | KCDW | Landing | 3,150 | 100% | 29.9 | 936 / 902 | +3.74% | 2701 / 2727 | -0.96% | 63.03 / 78.07 | — |

### Original pilot

D01, D04 and all three of D06–08 passed. Both light takeoffs reached the 50 ft speed band, including D02 which recontacted. Both hot heavy attempts recontacted. D03 and S02 straddled the short-roll cutoff at half flaps. Neither the slightly shorter D03 nor the longer S02 should be taken alone as evidence for a new brake setting.

| Run | Field | Card | lb | Flaps | °C | Roll / ref ft | Error | Total / ref ft | Error | Lift or touch / 50 ft KIAS | Misses |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| D01 | KCDW | Takeoff | 3,150 | 50% | 14.6 | 1720 / 1710 | +0.57% | 2502 / 2566 | -2.53% | 75.41 / 79.12 | — |
| D02 | KCDW | Takeoff | 2,600 | 50% | 14.6 | 1004 / 1038 | -3.30% | 1643 / 1589 | +3.39% | 66.86 / 72.45 | wheel recontact |
| D03 | KCDW | Landing | 3,150 | 50% | 14.7 | 1035 / 1091 | -5.08% | 2952 / 2810 | +5.07% | 67.99 / 81.92 | roll |
| D04 | KCDW | Landing | 3,150 | 100% | 14.7 | 876 / 857 | +2.21% | 2616 / 2644 | -1.07% | 62.81 / 78.07 | — |
| D05 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1828 / 1909 | -4.22% | 2731 / 2845 | -3.98% | 74.40 / 78.83 | wheel recontact |
| D06 | KCDW | Takeoff | 2,600 | 50% | 29.9 | 1118 / 1159 | -3.52% | 1781 / 1760 | +1.16% | 67.09 / 72.24 | — |
| D07 | KCDW | Landing | 3,150 | 50% | 29.9 | 1110 / 1148 | -3.34% | 3060 / 2911 | +5.11% | 68.35 / 81.93 | — |
| D08 | KCDW | Landing | 3,150 | 100% | 29.9 | 936 / 902 | +3.75% | 2700 / 2727 | -1.00% | 63.02 / 78.07 | — |
| S01 | KCDW | Takeoff | 3,150 | 50% | 29.9 | 1831 / 1909 | -4.07% | 2731 / 2845 | -4.01% | 74.45 / 78.82 | wheel recontact |
| S02 | KCDW | Landing | 3,150 | 50% | 14.7 | 1037 / 1091 | -4.87% | 2951 / 2810 | +5.03% | 68.05 / 81.92 | — |

### Wheel contact

The contact table covers both pilots on the final 1.34 aircraft. Times start at the first recorded loss of all contact on takeoff. Peak force is the body-axis contribution of the whole gear during the returning samples. Multiple samples may describe a single event. Even the single 7.2 N reading counts.

| Run | Gear returning | First s | Last s | Samples | Peak N | Initial pitch rate °/s | Final departure ft | KIAS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D02 | left | 0.037 | 0.037 | 1 | 135.3 | +5.29 | 1,013.1 | 67.04 |
| D05 | right | 0.394 | 0.426 | 2 | 229.5 | +3.84 | 1,887.7 | 75.27 |
| R07 | left | 0.038 | 0.038 | 1 | 7.2 | +5.39 | 1,051.2 | 67.91 |
| R15 | left | 0.034 | 0.060 | 2 | 45.5 | +6.07 | 1,753.0 | 74.62 |
| R19 | left, right | 0.031 | 0.304 | 9 | 906.3 | +6.66 | 1,710.4 | 75.24 |
| R31 | left | 0.071 | 0.105 | 2 | 48.1 | +6.10 | 1,757.1 | 74.68 |
| R32 | left | 0.047 | 0.047 | 1 | 116.6 | +5.40 | 1,051.6 | 67.94 |
| S01 | left, right | 0.248 | 0.382 | 4 | 611.7 | +3.96 | 1,884.4 | 75.22 |

R19 lost contact at about 1,668 ft, around 46 ft earlier than R03 and R21. Nine samples over the next 0.31 s recorded one or both mains loaded, peaking at 906 N. The final departure midpoint was 1,710 ft at 75.24 KIAS, within 4 ft of the two clean liftoffs. Final departure is a diagnostic and never replaces the first liftoff for scoring. This is a different event from a single low-force return. Neither the independent field nor the increased spring travel reproduced a consistent remedy for the earlier contacts. Compare the transition into rotation, runway profile and individual tire loads before another gear change.

### Landing distances and sampling

The [runway review tool](../../tools/sr20g6/runway_gate.py) now reports the first downward crossing of 50 kt **ground speed** after touchdown, interpolated from the two surrounding samples. The margin in feet is 5% of reference roll less the absolute error. The interval is travel between the last airborne sample and the first loaded sample. If the actual contact was earlier, the roll to the same stop can be longer by up to that interval. An asterisk marks cases where the interval spans a limit. The scored event remains the first loaded sample.

| Run | Touchdown kt | 95% brake s | To 50 kt ft | After 50 kt ft | Margin ft | Interval ft |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D03 | 65.67 | 1.42 | 510.5 | 524.6 | -0.92 | 6.24∗ |
| D04 | 60.45 | 1.29 | 355.6 | 520.7 | +23.95 | 5.79 |
| D07 | 67.83 | 1.39 | 586.9 | 522.6 | +19.09 | 6.40 |
| D08 | 62.31 | 1.29 | 414.8 | 521.5 | +11.24 | 6.39 |
| R05 | 60.43 | 1.31 | 356.0 | 520.4 | +23.91 | 6.24 |
| R06 | 62.29 | 2.44 | 427.2 | 523.4 | -3.00 | 5.94 |
| R10 | 68.06 | 1.49 | 598.0 | 525.1 | +21.97 | 7.03 |
| R11 | 70.30 | 1.51 | 681.3 | 523.6 | +0.37 | 6.06∗ |
| R13 | 66.64 | 1.48 | 544.9 | 526.1 | +36.52 | 3.60 |
| R14 | 59.21 | 1.26 | 312.7 | 521.5 | +36.28 | 4.99 |
| R17 | 69.09 | 1.54 | 638.2 | 524.8 | +11.31 | 4.11 |
| R18 | 61.36 | 1.84 | 387.8 | 522.5 | +12.85 | 5.31 |
| R29 | 60.29 | 1.26 | 352.4 | 520.6 | +27.28 | 5.73 |
| R30 | 60.38 | 1.23 | 351.2 | 521.0 | +28.09 | 5.75 |
| R33 | 62.30 | 1.24 | 414.0 | 522.1 | +11.39 | 3.75 |
| S02 | 65.70 | 1.45 | 512.7 | 524.8 | +1.43 | 4.08 |

* **ISA half flaps.** D03 missed by 0.92 ft and S02 passed by 1.43 ft. The 2.35 ft difference between runs is smaller than either contact interval. D03 remains a miss. R10 reached the runway at 68.06 kt ground speed versus 65.67 on D03. It used 87.5 ft more to slow to 50 kt and 0.5 ft more after that.
* **Hot full flaps.** R06 and R33 touched down within 0.02 kt of one another. R06 recorded skid while braking and reached 95% brake input after 2.44 s versus 1.24 s on R33. Its roll was 14.4 ft longer, 13.1 ft of which occurred above 50 kt. R06 was 3.0 ft beyond the upper limit. An earlier contact would increase the miss.
* **Hot half flaps.** R11 passed by only 0.37 ft. Near these boundaries the sampling interval matters for passes as well as failures. Keep the limits and improve event resolution before inferring a brake calibration from sub-frame differences.

## Handling and performance

### Last-notch retraction

Each flight begins at its own stabilized pitch input with half flaps and a nominal target of 85 KIAS. D20 and D21 entered at 84.50 and 84.48 KIAS. The fixed pilot holds that value for ten seconds. The speed controller changes input instead. Negative input is forward. Changes are percentage points of axis travel. Each 1.34 row is an observation, with P marking the earlier 1.33 trial.

| Run | Profile | CG | lb | Entry input % | Max change pp | Height ft | End KIAS | End fpm | Peak RPM | Pitch change ° |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P20 | Fixed input | mid | 3,150 | -12.57 | 0.01 | +0.1 | 96.3 | -492 | 2,703 | -5.37 |
| B20 | Fixed input | mid | 3,150 | -9.60 | 0.01 | +49.8 | 91.3 | +100 | 2,701 | -0.73 |
| D20 | Fixed input | mid | 3,150 | -9.60 | 0.01 | +49.7 | 91.2 | +102 | 2,701 | -0.71 |
| B26 | Fixed input | fwd | 3,150 | -7.40 | 0.01 | +59.5 | 90.0 | +222 | 2,701 | +0.44 |
| B27 | Fixed input | aft | 3,150 | -14.72 | 0.02 | +49.8 | 91.3 | +103 | 2,701 | -0.69 |
| D24 | Fixed input | mid | 2,600 | -6.15 | 0.01 | +103.7 | 90.2 | +609 | 2,701 | +2.49 |
| P21 | Speed held | mid | 3,150 | -12.58 | 6.71 | +108.2 | 84.3 | +730 | 2,700 | +4.97 |
| B21 | Speed held | mid | 3,150 | -9.59 | 4.28 | +109.2 | 84.1 | +705 | 2,700 | +4.69 |
| D21 | Speed held | mid | 3,150 | -9.59 | 4.23 | +109.4 | 84.1 | +706 | 2,700 | +4.70 |

At 3,150 lb mid CG the change reduced the forward input at entry from 12.57% to 9.60%. With that pitch input fixed, D20 gained 49.7 ft and ended at +102 fpm compared with 0.1 ft and −492 on P20. D20 still slowed its climb considerably from the initial +616 fpm, and reached 91.2 KIAS. The speed controller in D21 needed up to 4.23 percentage points of correction versus 6.71 in P21. B26 and B27, with the earlier brake curve, cover the forward and aft loadings. The forward and aft preset stations were 146.12 and 148.09 inches, respectively. The front preset falls short of the forward limit. D24 gained 103.7 ft and ended at +609 fpm. The mid preset changed from station 146.87 at 3,150 lb to 142.91 at 2,600 lb. Weight and CG both changed.

### Staged go-around

These 40 s runs start at 3,150 lb aft CG with full flaps on a three-degree descent. Power rises over three seconds. The scripted pilot commands half flaps, then clean, and accelerates toward 96 KIAS. The profile column gives pitch damping gain and acceleration target. Damping changes only after the clean command. The initial low point is relative to the starting altitude. The later dip is the largest peak-to-trough loss after the clean command.

| Run | Profile | CG | lb | Entry input % | Max change pp | Height ft | End KIAS | End fpm | Peak RPM | Initial low ft | Dip after clean ft | Min after clean fpm |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P18 | 0.04, 0.8 kt/s | aft | 3,150 | -12.37 | 3.20 | +192.1 | 96.3 | +710 | 2,704 | -29.2 | 17.2 | -203 |
| B18 | 0.04, 0.8 kt/s | aft | 3,150 | -12.38 | 5.48 | +192.2 | 96.3 | +697 | 2,704 | -29.7 | 19.6 | -227 |
| D18 | 0.04, 0.8 kt/s | aft | 3,150 | -12.38 | 5.44 | +193.0 | 96.2 | +699 | 2,704 | -29.6 | 19.6 | -227 |
| P19 | 0.12, 0.8 kt/s | aft | 3,150 | -12.38 | 4.08 | +193.9 | 96.3 | +572 | 2,704 | -29.2 | 0.0 | +84 |
| B19 | 0.12, 0.8 kt/s | aft | 3,150 | -12.37 | 5.52 | +193.5 | 96.3 | +569 | 2,704 | -29.8 | 0.0 | +86 |
| D19 | 0.12, 0.8 kt/s | aft | 3,150 | -12.37 | 5.49 | +193.7 | 96.3 | +568 | 2,704 | -29.7 | 0.0 | +86 |
| D26 | 0.04, 0.6 kt/s | aft | 3,150 | -12.37 | 5.44 | +199.7 | 96.1 | +146 | 2,704 | -29.6 | 2.3 | -49 |

D18 reached the top of the later rise 7.37 seconds after the clean command. At 11.96 s it was descending at 227 fpm, with the trough at 14.81 s. The 19.6 ft loss in this interval exceeded P18 by 2.3 ft. D19 had no later dip and a minimum of +86 fpm after the command. Both had already lost about 30 ft on the initial transition. D26 kept the original gain and reduced the speed ramp to 0.6 kt/s. The dip shrank to 2.3 ft with a minimum of −49 fpm. It reached 96.1 KIAS and was climbing at only 146 fpm at 40 seconds versus 699 fpm in D18. The aircraft has no gain switch. Keep the original and higher gain cases because the outcome is sensitive to the simulated pilot.

### Stall checks

All twelve stalls used 3,150 lb aft CG, a nominal 1 kt/s entry, the 1.5 s fixed-input hold and the revised scripted recovery. The [stall gate](../../tools/sr20g6/stall_gate.py) passed the two groups of three clean 0.75-lever runs. Peak roll change during the hold was 2.35° in B and 3.00° in D. The speed error column compares the six idle checks to their POH references. No such value is assigned to a powered break. The idle checks had warning margins of at least 6.13 KIAS. All twelve recovered with no secondary stall or renewed separation. The full loading, CG and power series from [1.31](validation-1.31.md) has not been repeated here.

| Run | Flaps | Lever | Break KIAS | Error kt | Roll ° | Heading ° | Warning kt | Confirmed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B09 | 0% | 0.75 | 65.16 | — | 0.73 | 0.83 | 7.18 | 11.83 |
| B10 | 0% | 0.75 | 65.62 | — | 2.35 | 0.95 | 6.75 | 12.51 |
| B11 | 0% | 0.75 | 65.34 | — | 0.82 | 0.57 | 7.02 | 12.16 |
| B12 | 50% | 0.00 | 64.86 | +0.86 | 0.84 | 0.58 | 7.50 | 9.93 |
| B13 | 50% | 0.00 | 65.73 | +1.73 | 1.04 | 1.08 | 6.69 | 9.48 |
| B14 | 50% | 0.00 | 65.30 | +1.30 | 1.13 | 0.85 | 7.10 | 9.52 |
| B15 | 100% | 0.00 | 60.54 | +0.54 | 0.33 | 0.35 | 6.55 | 9.67 |
| B16 | 100% | 0.00 | 60.07 | +0.07 | 0.82 | 0.64 | 7.06 | 9.81 |
| B17 | 100% | 0.00 | 60.94 | +0.94 | 0.21 | 0.36 | 6.13 | 10.21 |
| D09 | 0% | 0.75 | 65.93 | — | 3.00 | 1.42 | 6.39 | 11.80 |
| D10 | 0% | 0.75 | 66.36 | — | 2.18 | 0.54 | 5.97 | 11.78 |
| D11 | 0% | 0.75 | 65.01 | — | 2.31 | 0.99 | 7.35 | 12.05 |

### Performance and controls

| Run | Units | lb | Flaps | Pressure altitude ft | Simulated | Reference | Difference | Shaft power error pp |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B22 | FPM | 3,150 | 0% | 2,338 | 753.11 | 730.73 | +22.38 | — |
| B23 | KTAS | 2,600 | 0% | 6,000 | 143.60 | 144.07 | -0.47 | +0.23 |
| B24 | FPM | 2,600 | 50% | 6,317 | 706.28 | 699.59 | +6.69 | — |
| B25 | FPM | 2,600 | 100% | 6,190 | 571.93 | 531.40 | +40.52 | — |
| D22 | FPM | 3,150 | 0% | 2,334 | 753.45 | 730.99 | +22.46 | — |
| D23 | KTAS | 2,600 | 0% | 6,000 | 143.60 | 144.07 | -0.47 | +0.23 |

All six results were inside the existing tolerances. D22 climbed 22.46 fpm above reference. D23 was 0.47 KTAS low with shaft power 0.23 percentage points high. The B24 and B25 points informed the earlier drag fit. These two checks are regressions and only B repeated them. D27 passed six scripted pitch, roll and yaw pulses. The 50 samples at 126.1–128.8 KIAS agreed with the simulator surface mapping to within 0.000001°. This checks the software signal path. The installed TelemFFB profile matched the aircraft. No physical grip force was measured or exercised.

## Verification and reproduction

The final plugin SHA-256 is `b79a2c0e44094b829dca337dacf4c4520d2d7a5ca8c7ab5d19b086f27ff39246`. The aircraft SHA-256 is `12e8fb63f24e8acc57ca3c0054ba3c56344a9b4055145370aca803ea876dc606`. Load the separate `r134a` trial with `--version 134`. Follow the [hidden session instructions](../../tools/flight-test-harness/README.md#sr20-g6-field-edition) and use an isolated aircraft with a new output directory for every flight.

| Session under Output/performance-tests | Completed | Identification |
| --- | ---: | --- |
| SR20FE_P134a | 38 | A01–38 are temporary settings on 1.33 |
| SR20FE_P134b | 30 | B01–27 are the first compiled changes, T01–03 in `braking` are adjustments |
| SR20FE_P134c | 33 | C01–07 and L01 in `legacy` use longer struts. R01–23 in `alternate` and S01–02 in `short` use the final standard struts |
| SR20FE_P134d | 30 | R24–33 in `revised`, D01–11, D18–24 and D26–27 use the same final build as R01–23 |

The two final sessions used a fresh copy at the same aircraft path and matching binaries, drivers and aircraft files. Numbers are identifiers, so gaps in D do not represent aborted flights. P in the handling table refers to the 1.33 comparison in `SR20FE_G133e`. The [takeoff](../../tools/sr20g6/takeoff.md#cross-session-checks-in-134) and [landing](../../tools/sr20g6/landing.md#brake-response-in-134) guides describe the added telemetry. The review verifies aircraft identity, the state of the controls, wind, loading, driver consistency, measured brake, flap and propulsion settings and recomputed scores. Check build hashes separately when reusing a path.

Run the following from the repository with `$runs` set to the simulator performance-test directory. Both runway commands return 1. The revised group has complete coverage with measured failures. The original group covers ISA and 30°C at KCDW, with failures and without the 5°C and 22°C extension. Exit 2 indicates a review error.

```powershell
$c = Join-Path $runs SR20FE_P134c
$d = Join-Path $runs SR20FE_P134d
python tools/sr20g6/runway_gate.py "$c/alternate" --continuation "$d/revised" --require-independent
python tools/sr20g6/runway_gate.py "$d" --continuation "$c/short"
python tools/sr20g6/stall_gate.py "$d/09-stall0-rep1" "$d/10-stall0-rep2" "$d/11-stall0-rep3"
python tools/sr20g6/forces/audit_response.py trace "$d/27-surfaces/controls.json" --trial p134s
```

Offline checks passed for 122 model, 120 plugin, six window, 210 tool and ten response tests, 113 host scenarios and the compiled contract. One model test was ignored. All four sessions exited cleanly and passed the harness restoration checks. Logs showed SAM and XJet messages at startup and a brief governor handoff on the 1.27 startup aircraft. The governor resumed before loading each trial. No further override conflict appeared on the test aircraft. The 44 saved checks matched after restoration and installation. All 202 installed files were verified. Only four guides changed from the tested package.
