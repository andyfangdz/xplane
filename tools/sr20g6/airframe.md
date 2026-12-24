# SR20 G6 physical configuration

For X-Plane simulation only. Use the measured flight results to assess fidelity. The dimensions, limits and calculated settings below describe model inputs.

## Loading

The [Perspective+ POH, P/N 11934-005, Reissue A](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=219) leaves basic empty weight to each airplane's records. This conversion uses the [N31DK G6 example](https://aerowoodaviation.com/site/wp-content/uploads/2025/05/5-25-25-N31DK-SR20-G6-WB-w-POH-pages.pdf#page=2), 2,184 lb at fuselage station (FS) 141.68 in, including unusable fuel and full oil. This gives 966 lb useful load at 3,150 lb gross, or 630 lb with full usable fuel.

| Load | Station in inches | Model limit |
| --- | ---: | ---: |
| Front occupants together | 143.5 | 440 lb |
| Rear occupants together | 180.0 | 440 lb |
| Baggage | 208.0 | 130 lb |
| Left and right tanks | 154.9 | 28 US gal usable each |

The 440 lb row limits are inherited simulator sliders. The fuel stations follow [FAA TCDS A00009CH Rev 25, §I, pp. 2–4](https://takeflightsandiego.com/assets/documents/Cirrus%20TCDS%20All%20Models.pdf#page=3) and the numerical moments in POH Fig. 6-3. For example, 100 lb of fuel gives 15,490 lb·in even though the table heading reads 153.8. At 6 lb/US gal, the simulator carries 336 lb usable. The remaining 2.5 gal of the published 58.5 gal total are already in empty weight.

The model origin is estimated at FS 139.5 in by aligning the wing's quarter-chord region with the POH mean aerodynamic chord (leading edge 133.1 in, chord 47.7 in). Every station uses the same aft-positive conversion, `Z_ft = (FS_in − 139.5) / 12`. The stock static CG sliders cover the full 137.8–148.1 in range. They cannot enforce the [weight-dependent forward boundary](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=37) at every mass. The boundary passes through FS 137.8, 139.1 and 141.1 in at 2,100, 2,700 and 3,150 lb respectively. A 400 lb front, 230 lb rear, full-fuel test load puts the model at FS 146.12 in and 3,150 lb.

## Controls and aerodynamics

The [SR20 maintenance manual, P/N 12137-002 Rev A1, ch. 6-00, pp. 2–4](https://www.scribd.com/document/600081303/AMM-RA1) covers serial 2220 and 2339 onward. It gives the following targets alongside the TCDS.

| Surface | Travel | Electric trim at centered input | Nominal movable area |
| --- | --- | --- | ---: |
| Aileron | 12.5° each way | 6° each way | 4.37 ft² each |
| Elevator | 25° up, 15° down | 17° up, 10.5° down | 7.73 ft² |
| Rudder | 20° each way | Ground adjustment only | 5.26 ft² |
| Flaps | 0°, 16°, 32° | None | 10.80 ft² each |

The converter sets 5.5° dihedral and keeps the panel roots connected. It sizes the moving surfaces by dividing the target area by the area of the ribs carrying each control, integrating the existing taper for the rudder. Five of six elements in each inner and middle panel give 8.92 ft flap and 4.67 ft aileron spans, compared with 8.80 and 4.70 ft in the manual. Integrating the active rib chords over the model's nominal panel lengths gives about 143.3 ft² vs 144.9 ft² in the manual. The stabilizer profiles and inertial estimates remain donor approximations.

### Stall and warning calibration

The build derives the standard and cuffed sections from [X-Plane's lift tables](https://developer.x-plane.com/manuals/airfoil_maker/) for the NACA 2412 series. The version 1.11 clean break at 66.35 KCAS suggested reducing maximum lift by about 7.5% at equal weight and load factor, from `1 − (66.35 / 69)²`. The wing fit lowers the peak by 7.5% and advances it by 0.8°. It preserves negative lift, the attached-flow region up to 7°, angles from 30° onward, drag and pitching moment. The cuff retains a higher and later peak than the inboard wing. Flap lift and the stalling angle with flaps are set separately, see [flap lift](#flap-lift). This is a simulator fit to selected measurements. The original airfoils stay in the simulator library.

**1.31, trial E.** The [powered stall comparison](stalls.md#131-powered-stall-investigation) isolated two changes. The standard section keeps its 14.2° local peak and spreads the loss in lift after the peak continuously to 20°. At each Reynolds number the coefficient for that interval is `CLmax − 0.8325 × ((α − 14.2) / 5.8)^1.4`. The 1.30 step immediately after the peak was 0.0925.

A third airfoil, `SR20G6 2412 aileron.afl`, replaces only the middle section reference on panels 4 and 5. The root still uses the standard section and the tip still uses the cuffed one. The new section uses the standard Reynolds tables, linear slopes, drag, pitching moment and peak lift. The pre-peak curve uses the existing join calculation with the peak delayed four degrees. From 18.2° to 20°, the same 1.4 exponent gives a total lift decrease of 5% of the peak. A cubic smoothstep then blends to the original 30° value. The outermost tip polar is unchanged. The profile is fitted for this simulator, with no artificial roll moment, rudder input or bank limiter. The recovery comparison changes only the external test pilot.

**1.31, trial F.** A single incidence of 2° across seven adjacent strips gave nearly identical local angles just before separation. On both sides, the six inner strips and the first strip of the next panel now use `2° + 0.2° × (c − i)`, where i runs from 0 to 6 and c is the area-weighted mean index. Strip areas come from the chord taper and span in [airframe.py](airframe.py). This gives 2.519° at the root and 1.319° at the last of the seven strips, preserving the 2° area-weighted mean. Incidence at the ailerons stays at 1°. Only the aerodynamic incidence changes. The taper is an empirical simulator fit for progressive separation, independent of angle, power, roll and test inputs. It needs a wider handling and performance check.

The [POH, pages 4-23 and 7-66](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=292) describes a wing pressure switch and roughly five knots of warning at full flaps. A single threshold referenced to fuselage angle produced widely different warning margins. The plugin interpolates between 10.5°, 8.8° and 7.8° at the three flap settings. Before 1.26 the last two were 7.5° and 5.4°, because the stronger flaps reached the stall at a lower angle. X-Plane still computes stall, annunciation and warning failure. The field model returns the initial value when suspended and stops writing if another plugin changes it. See the [stall measurements](stalls.md) and [flight checks](validation.md).

Pitch and roll use [X-Plane reversible trim](https://developer.x-plane.com/article/types-of-flight-control-trim/), with trim authority expressed as a fraction of travel in each direction. This models the change in spring center described in POH §7. Neutral is the takeoff trim mark. The donor's roll and yaw trim parameters of 10 s and flap extension and retraction times of 4 s remain estimates for this G6. Flap travel (0°, 16°, 32°) matches AMM 27-50. The ACF conversion leaves joystick settings alone. The separate [VPforce Rhino and TelemFFB profile](forces.md) moves the spring center with trim. Grip forces, breakout and damping still require measurements on the intended hardware.

### Electric pitch trim in 1.38

AMM 12137-002 §22-10, GFC 700 troubleshooting, specifies **20 ± 3 seconds** between the two pitch stops in each direction. In X-Plane the reversible trim range spans two normalized units, −1 to +1. A setting of 20 s produced 0.05 units/s on 1.37G. The trial uses `acf/_elev_trim_time = 10`, the same value as the donor. The limits and spring mapping stay unchanged.

[rigging_card.py](rigging_card.py) records the surface angles, directional rocker rates, current with the breaker closed, lack of motion and current with it open, recovery after reset, and the full stroke each way. It brackets motion with the adjacent simulator timestamps and checks for interruptions at intermediate positions. Writing a trim value directly bypasses the rocker and cannot verify motor speed.

### Flap lift

Up to 1.25, lowering 50% flaps at 95 KIAS with the stick held still pulled 1.7 g and raised the nose 7.5° to 9.6° in two seconds. The cause was this model's flap lift, about half as much again as the wing can give. 1.26 corrected the amount. 1.27 makes it, and the pitching moment, depend on the flap position.

**What was wrong.** X-Plane has one flap lift curve and the aircraft file only scales it (`_flap1_cl`). The lift grows in proportion to deflection up to 20°, then at about a quarter of that rate. An early build raised the scale from the donor's 0.991 to 1.167 to bring the full-flap stall speed down to the handbook's. That put far too much lift at 16°, on the steep part of the curve. The flap type in the file hardly matters: plain gave 1.75 g and Fowler 1.69 g. 1.26 used 0.70, which fits 50% and leaves full flaps too weak.

**1.27.** The plugin writes X-Plane's two flap coefficients from the position of the flaps (`sr20g6_core::flaps`, plugin module `airframe`). Each is constant up to 50% and then changes in proportion to the position.

| Coefficient | Up to 50% | Full flaps | 1.26, all positions |
| --- | ---: | ---: | ---: |
| Lift scale, `acf_flap_cl` | 0.65 | 0.86 | 0.70 |
| Pitching moment, `acf_flap_cm` | −0.20 | −0.40 | −0.306 |

The aircraft file keeps the 1.26 numbers, which X-Plane uses without the plugin. The plugin hands them back when it stops. If another plugin changes either coefficient, the schedule stands down, the file's values return and bit 128 of `conflict` is set, as for the brakes. The four numbers can be changed live as `sr20g6/field/tune/flap_lift_half`, `flap_lift_full`, `flap_moment_half` and `flap_moment_full`.

**Where the lift comes from.** More flap lift means the aircraft holds the same weight at a lower angle of attack. That difference can be read from a real instrument panel: the angle of attack is the pitch attitude less the angle of the flight path. Two public flight videos of one SR20 G6 ([part 1](https://www.youtube.com/watch?v=1GPuVAEOCGs), [part 2](https://www.youtube.com/watch?v=X37Uv5FXcgk)) show its flight display through several circuits. 23 steady stretches were measured frame by frame, 6 clean, 7 at 50% and 10 at full flaps. `python tools/sr20g6/flap_lift.py` calculates the flap lift from the planform, without X-Plane, and the same angle follows from that.

| Lower angle of attack for the same lift | G6, from video | Calculated | 1.26 | 1.27 |
| --- | ---: | ---: | ---: | ---: |
| 0 to 50% | 4.0° ± 0.4° | 3.3° to 3.6° | 4.1° to 4.3° | 4.0° |
| 0 to 100% | 7.5° ± 0.6° | 5.6° to 6.4° | 5.7° to 6.0° | 6.8° |

The weight in the videos is not known and was taken as 2,750 lb. It matters little for the differences. The calculation uses how well a slotted flap works in [a wind-tunnel test](#outside-evidence) at the low end and general engineering figures at the high end. The two disagree by about 1° at full flaps, and 1.27 sits between them.

**The stalling angle.** X-Plane also stalls a flapped wing at a lower angle, 17.6° clean against 13.4° with full flaps. The only native control for it is a slat. The SR20 has none, so the file carries one as a correction only: no drag, no moving part, only on the flapped stations, 0.98° at 50% and 2.8° at full flaps. X-Plane would run it from the flap handle. The plugin holds it to the flaps' real position, and with the flap motor failed and the handle moved up it stayed with the flaps. A larger 3.5° lowered the 1.26 break by about another 1 KCAS, but three of eight full-flap stalls then dropped a wing 17° to 20°. The 1.27 breaks, with the same 2.8°, are in [stalls](stalls.md).

**Travel time.** The flaps take 4 s to travel fully, the donor's value. No Cirrus document found gives it. A [preflight video](https://www.youtube.com/watch?v=xfI5Wd6vWZo) of an older SR20 shows the flap moving on the ground and the motor can be heard. Read either way it gives 3 to 5 s, so the 4 s stays.

### Pitch change with flaps

The pitch change follows from two things: the extra lift and the flaps' own nose-down moment. The moment was the donor's −0.306 until 1.26. Both values are now set from flights of real aircraft.

**Full flaps in one movement.** [Kimberlin, Wilde, Kish and Silver (2020)](https://doi.org/10.7771/2159-6670.1216) trimmed seven light aircraft in level flight with flaps up, lowered full flaps in one movement and left the pitch control alone. One was an SR20. Holding it level took a **22 lbf push**. The same flights are in the FAA report [DOT/FAA/TC-21/12](https://rosap.ntl.bts.gov/view/dot/62680), which does not name the aircraft. `maneuvers.py free` repeats the test. The SR20 column is read by eye from the paper's figures 1 and 2.

| Seconds after the handle moves | SR20, nose up | 1.24 | 1.26 | 1.27 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 5° | 2.2° | 0.7° | 1.3° |
| 2 | 11° | 8.4° | 3.1° | 5.7° |
| 3 | 16° | 17.3° | 7.1° | 10.4° |
| 4 | 20° | 28.0° | 12.2° | 14.6° |
| 5 | 23° | stopped | 17.0° | 17.9° |
| 6 | 25° | stopped | 21.0° | 20.9° |
| Highest | 25° when the pilot took over | over 28° | 24.3° | 22.7° |
| Peak load factor | about 1.5 g | 1.87 g | 1.43 g | 1.58 g |

The paper's clock seems to start late: the first 5° within a second is faster than any version here. With its clock moved by 1.3 s, 1.27 follows the curve within 1.5° on average. The paper gives no load factor. The 1.5 g comes from its fastest second. The envelope guard ended the 1.24 run before 5 s. All runs are at 3,150 lb, middle CG and about 100 KIAS (`SR20FE_FR1/50a`, `50e`, `SR20FE_FR3/01-free-0to100`).

The SR20 tested was an early one with the 135.2 ft² wing and a 3,000 lb limit. The G6 has the 144.9 ft² wing. Its pilot left the pitch control alone, while the simulator holds it still. The paper says that the pilot had to step in on the SR20 to stop it from pitching up further and stalling. So 25° is not where the real nose stops. In 1.27 it tops out by itself, comes down again and the wing does not stall. Whether the real aircraft would do the same is not known.

**The second notch alone.** On the way down to land in the G6 video, the second notch brings a small balloon and needs only slightly more forward pressure. A vortex-lattice calculation of the wing and tail puts the nose-up moment of the second notch at 57% to 69% of the first. With the stick still, 1.26 raised the nose 10.8° and gained 213 ft, far more than a slight push would hold. The full-flap moment is therefore set so that the nose stays within about 1° for the first 8 s and then drops slowly as the speed falls. No public source measures this step, so the exact value is a judgement.

| 50% to 100% at 95 KIAS, stick still | 1.24 | 1.26 | 1.27 |
| --- | ---: | ---: | ---: |
| Highest nose-up change | 16.5° | 10.8° | 0.0° |
| Change after 14 s | −1.8° | +0.5° | −4.0° |
| Height gained | 290 ft | 213 ft | 50 ft |

So most of the pitch-up now belongs to the first notch. An [Aero-News flight test of an SR22](https://www.aero-news.net/index.cfm?do=main.textpost&id=fe0efd40-64d6-4cd5-89c1-ce0e24be9a1b) from 2004 says the opposite, hardly any trim change with the first notch and clearly more with the second. Nothing measured was found for the first notch alone. Its values follow from the full movement and the second notch.

**With a pilot.** `maneuvers.py trim` levels at 95 KIAS clean, moves the flap handle to 50%, holds the stick where it was for 2 s and then lets the scripted pilot hold level flight at the entry speed. It repeats for 50% to 100% at 90 KIAS and for a go-around from an idle full-flap descent at 78 KIAS. Stick figures are fractions of travel from neutral to a stop.

| Step | 1.24 (`SR20FE_SQ4/air-h4-trim`) | 1.26 (`SR20FE_FL3/79-trim`) | 1.27 (`SR20FE_FR3/04-trim`) |
| --- | --- | --- | --- |
| 0 to 50%, stick still for 2 s | 1.74 g, nose up 9.6° | 1.35 g, nose up 2.9° | 1.45 g, nose up 4.8° |
| then to hold level flight | 0.46 forward, 326 ft gained, not steady after 40 s | 0.20 forward, 73 ft gained, steady in 17 s | 0.28 forward, 119 ft gained, steady in 24 s |
| 50% to 100%, stick still for 2 s | 1.35 g, nose up 4.8° | 1.18 g, nose up 2.1° | 1.09 g, nose down 0.7° |
| then to hold level flight | 0.20 forward, 90 ft | 0.15 forward, 25 ft | 0.03 forward, 11 ft |
| Go-around, stick still for 2 s | nose down 1.3° | nose down 1.0° | nose down 0.9° |
| then to hold the climb | 0.10 forward | 0.13 forward | 0.14 forward |

**Flaps up on a go-around in 1.27.** [FAA Table 27](https://rosap.ntl.bts.gov/view/dot/62680/dot_62680_DS1.pdf#page=78) lists +10° maximum pitch after 10 s for the aircraft labelled C. The identification with the paper's earlier SR20 is tentative. **1.27 does not reproduce this.** From 80 KIAS and 33% power it lowers the nose 12.6° in 10 s and is sinking 3,100 fpm by then (`SR20FE_FR3/06-go`). 1.26 did worse, 16.3° down and 3,800 fpm (`SR20FE_FR5/06-go-126`), so the fault is older than this change.

`maneuvers.py go` can move the power and the flaps separately (installed 1.27, `SR20FE_I127`):

| From full flaps, 80 KIAS and 33% power, stick still | Nose after 5 s | After 10 s | Vertical speed after 10 s |
| --- | ---: | ---: | ---: |
| Full power, flaps to none | −4.2° | −12.6° | −3,100 fpm |
| Full power, flaps left at full | +5.1° | +10.2° | +1,110 fpm |
| Power left alone, flaps to none | −7.6° | −18.7° | −4,170 fpm |
| Full power, flaps to 50%, the handbook's first step | +5.4° | +10.9° | +930 fpm |

Power alone raises the nose about as much as the real aircraft's whole go-around does. Taking all the flaps up outweighs it, because it removes the nose-up moment that the first notch brought. Going from full to 50% hardly matters, so the go-around as the handbook has it, full power and flaps to 50% first, climbs away normally. Nobody has published the split for the real aircraft, so which of the two is wrong is not known. The card's approach is also shallower than the report's 3° path, 257 fpm against about 420, so the real test added more power. The [1.28 tests](#power-and-flap-retraction-in-128) separate the two changes on a steeper approach.

### Power and flap retraction in 1.28

[FAA Table 23](https://rosap.ntl.bts.gov/view/dot/62680/dot_62680_DS1.pdf#page=69) informed the 3° entry. [Table 27](https://rosap.ntl.bts.gov/view/dot/62680/dot_62680_DS1.pdf#page=78) reports **maximum pitch** and **time to maximum**. A change in pitch at the ten-second mark is a different quantity. The report's 12 lb is a separately measured control force. The simulator holds the pilot input still, which differs from releasing the stick. There is no G6-specific force or free-response trace here.

The simulator trials start at 6,000 ft, 3,150 lb and middle CG. The 80 KIAS approach at 3° needs about 26% power and 460 fpm descent at the measured TAS. The manual sequence and the fixed-stick comparison are separate [cards](controls.md). Each run uses a fresh air start. The hidden session has no sound.

**Choice of model.** On 1.27, making both flap moments more negative (−0.38 and −0.58) reduced the ten-second drop when retracting from 50% from 24.9° to 5.8°. It also nearly eliminated the pitch rise on lowering full flaps at 100 KIAS (0.4° instead of about 23°). That fit was rejected. The lift, drag, static flap moments, flap speed, engine location and thrust line remain unchanged.

**What the added moment does.** The plugin adds an empirical nose-up moment to X-Plane's per-frame `M_plug_acf` accumulator. It represents a possible difference in tail load with the first notch retracted. The mechanism and size are unverified. The model uses measured propeller thrust after installation loss, air density, true airspeed and actual flap travel. It never reads the pitch target, test mode or flap handle. It applies equally in clean flight away from a go-around. It has no authority over the yoke, trim or attitude.

* Divide net thrust by free-stream dynamic pressure times the 74-inch propeller disk area. The blend is zero through a ratio of 0.30 and rises smoothly to one at 0.50. Cap the thrust in the moment calculation at 0.60 times dynamic pressure times disk area, so the correction tends to zero at rest.
* Multiply by the effective arm and blend, then reduce the moment linearly to zero between clean and 50% flaps. There is no added moment at half or full flaps. The fitted arm is a scale for a moment, separate from the physical thrust line.
* The first fit continued through a clean stall. On recovery that trial stayed partly separated for the entire 30 s window. The revised fit uses the simulator's aircraft angle of attack. Retain the estimated moment through 8° of incidence in either direction, blend it out smoothly and return to native pitch aerodynamics at 10.5°. The go-around cases with less than half flaps reached 7.2° at most, and the clean warning in 26-stall-clean came at 10.5°. These bounds limit extrapolation. They are not G6 aerodynamic measurements or a stall detector.
* The first trial that subtracted a fixed fraction of dynamic pressure from thrust lost too much effect during acceleration. With the revised blend a 0.95 m arm left a 14.4° drop in the isolated cleanup. A 1.25 m arm cut that to 1.3° but raised the nose 15.2° on a separate, shallower 2.58° approach. The 1.10 m candidate lies between those fits. Read `sr20g6/field/wash_nm` to see its contribution. A diagnostic `--set sr20g6/field/tune/wash_arm_m=0` isolates the governor.

**Results before limiting the estimate at high angle of attack.** `SR20FE_128a`, trial `r128e`. The first pair entered at −3.02° and −2.98° respectively, at 79.84 and 79.85 KIAS. The last pair entered at 84.39 and 84.76 KIAS with 478 and 559 fpm of climb. These are one run each. The results below are all taken ten seconds after the command.

| Pitch input fixed | Pitch change | Height change | Vertical speed | Peak RPM over the card |
| --- | ---: | ---: | ---: | ---: |
| 1.27 full power and full to clean, 01-path | −9.13° | −232 ft | −2,693 fpm | 2,851 |
| 1.28 full power and full to clean, 20-path | +12.29° | +1 ft | +580 fpm | 2,756 |
| 1.27 half to clean at full power, 02-clean | −24.88° | −402 ft | −4,743 fpm | 2,728 |
| 1.28 half to clean at full power, 21-clean | −7.89° | −26 ft | −732 fpm | 2,704 |

At ten seconds the new aircraft reached **+10.58° absolute pitch** from −1.71° on 20-path. It kept pitching up to +12.6° when recording stopped at 12.1 s. It gets the sign and approximate ten-second attitude of aircraft C, but the peak time is unresolved. The isolated cleanup still pitches down significantly. In the opposite direction, lowering full flaps from clean at 100 KIAS (23-free) gave +20.95° at six seconds, a +22.71° peak and 1.58 g, retaining the extension result. No real G6 data establishes the correct final-notch response.

**Staged go-around.** The scripted pilot advanced power over 3 s, selected half flaps once full lever travel registered, then selected clean in a climb through 50 ft above entry at 81 KIAS. Both runs lasted 40 s. The pilot aimed to accelerate by 0.8 kt/s toward 96 KIAS. The last two columns describe different things. The first measures a temporary descent from a local high point. The second measures net height from the clean command through the end of the card.

| Card | Peak RPM | Initial loss | Maximum change of pitch input from approach¹ | Minimum vertical speed after clean command | Largest subsequent dip | Net gain after clean command |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.27, 18-staged-127 | 2,722 | 29.2 ft | 0.203 | −42 fpm | 2.4 ft | 122 ft |
| 1.28, 22-staged | 2,703 | 28.9 ft | 0.038 | −130 fpm | 9.6 ft | 131 ft |

¹ Fraction of travel from centre to a stop, measured over the whole card. From the clean command alone the largest movement fell from 0.237 to 0.044. The 1.28 aircraft ended at 96.5 KIAS and +703 fpm. Both pilots briefly traded height for speed. With 1.28 the temporary descent **worsened** despite a smaller control movement and a higher final climb rate. These are aircraft-plus-pilot results. The [longitudinal audit](controls.md#longitudinal-audit-of-128) repeats the acceleration test at 0.5 kt/s and examines clean handling across loadings.

**Trim and clean climb checks.** In 24-trim, all three phases settled. The 95 KIAS first notch reached 1.50 g and +6.36° in two seconds versus 1.45 g and +4.76° in the 1.27 trial. Entry pitch rate was already +1.85°/s versus −0.27°/s and elevator angle was −3.61° versus −3.00°. This card permits a moving entry, so the difference cannot be attributed to flap aerodynamics alone. The steady-entry repeats below resolve the difference. The 90 KIAS second notch produced 1.09 g and −0.64°. Power alone in the idle-descent trim card produced −0.88° in two seconds, followed by an average 933 fpm climb with the pilot holding speed. The clean 3,150 lb climb (23a-climb) averaged 754 fpm at 2,293 ft against an interpolated 733 fpm, within the card's tolerance.

**Retest after the high-angle change.** `SR20FE_128b`, trial `r128f`, using the same control laws. The rows report elapsed time from the command. Only 03-path starts descending. The other two begin in separate full-power climbs with 50% flaps. The airspeeds in the names are the requested values.

| Fixed input | Actual entry KIAS | Entry fpm | Pitch change at 10 s | Height change at 10 s | fpm at 10 s | Peak RPM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 03-path, 3° | 79.85 | −457 | +12.31° | +1 ft | +583 | 2,756 |
| 02-clean81 | 80.40 | +601 | −2.71° | +5 ft | −176 | 2,702 |
| 04-clean, 85 KIAS | 84.74 | +560 | −7.70° | −25 ft | −715 | 2,704 |

03-path entered on a measured 2.98° descent. Pitch went from −1.71° to +10.60° in 10 s and was still rising at +12.52° after 12 s. Peak height loss was 27 ft. The longest continuous excursion above 2,730 RPM was 0.65 s and RPM settled within 10 of 2,700 by 1.43 s. Both cleanup tests were descending by 10 s. The separate climbs had different starting vertical speeds and elevator settings, so these two runs do not isolate the effect of airspeed alone.

With the pilot flying both stages (05-staged), the engine peaked at 2,703 RPM. The aircraft lost 29.0 ft initially. After the clean command it briefly descended at up to 131 fpm and dipped 9.7 ft from its local high point. It gained 133 ft net from the clean command to the end of the run at 96.5 KIAS and +708 fpm. Maximum pitch-axis movement from the original approach input was 0.038 of travel, 0.044 from the clean command input. The initial loss, additional dip during acceleration and net gain refer to separate intervals.

**First notch from steady flight.** With `free --cg aft --flaps 50 --kias 95`, 08-notch and 09-notch-127 both entered at 95.76 KIAS and +0.009°/s pitch rate. In 1.28 the two-second rise was 6.06° and peak load factor 1.493 g. In 1.27 they were 5.97° and 1.494 g. At seven seconds the nose had risen 23.64° and 23.65° respectively. The moving-entry difference did not repeat with steady initial conditions. The large later pitch rise is still unverified against a real G6.

**Release hold after the longitudinal audit.** In a clean full-lever climb with fixed trim the simulated aircraft required more aft input as speed increased from 94.4 to 104.3 KIAS. At the same time, the estimated wash moment dropped from 1,809 to 161 N·m. Power at the shaft changed by less than 0.5%. With the estimate turned off, the input trend tracked 1.27 and the reduced RPM overshoot remained. See the [power step, stick positions, pulse responses and staged repeats](controls.md#longitudinal-audit-of-128). The earlier match to one flap transition is insufficient to justify this implementation in the main aircraft.

### Governor response in 1.28

The [SR20 G6 POH, 2-6](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=30) allows for brief overshoot. [Page 2-9](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=33) gives separate warning delays for 2,710–2,730 RPM and above 2,730 RPM. The model retains the existing display timers, oil-pressure dependence, fault directions, blade stops and servo slew limits.

The last eighth of lever travel now blends in more response to **measured engine acceleration**. Only the coarse side gains extra response to RPM error. The setpoint still runs from 2,500 to 2,700 RPM. Changing it cannot kick the derivative term. The governor commands blade pitch and X-Plane calculates RPM. The gains are engineering estimates. A warning delay gives no measured overshoot curve.

The first trial isolated the governor on the 1.27 airframe. Each 12 s card began at 79.8 KIAS on a 3.02° descent, with the pitch input held and full flaps retracted in one movement. Times are sampled at roughly 0.1 s intervals from the lever command.

| Lever movement | Build and card | Peak RPM | Longest excursion above 2,730 | Settled within 10 RPM of 2,700 |
| --- | --- | ---: | ---: | ---: |
| Step | 1.27, 01-path | 2,851 | 1.39 s | outside at end |
| Step | Governor only, 09-gov | 2,757 | 0.63 s | 1.39 s |
| 3 s | 1.27, 03-ramp | 2,731 | 0.22 s | outside at end |
| 3 s | Governor only, 10-ramp | 2,709 | 0 s | 4.13 s |

The ten-second pitch change differed by less than 0.1° in either pair. All four runs recorded zero axial installation loss during the manoeuvre. Neither the governor nor the axial loss explains the nose drop.

### Slipstream and flap interaction in 1.29

The [1.28 audit](controls.md#longitudinal-audit-of-128) identified a steep slope in the correction itself. A change of only a few knots moved it from nearly full strength to nearly zero. The new trial retains the 1.28 governor, native propeller, axial loss and the 1.27 flap geometry, coefficients and timing. It changes only the estimate of the residual tail moment. All distances, time histories and stick positions in these tests are outputs. No pilot axis, trim, attitude, flight-path target or test flag enters the moment model.

In `crates/sr20g6-core/src/installation.rs`, let T be positive net thrust in N after installation loss, V true speed in m/s, A propeller disk area in m² and q the free-stream dynamic pressure in Pa. S(x) clamps x to [0,1] then evaluates x²(3−2x). Use the actual flap position f from zero to one and aircraft angle of attack α in degrees. Trial B used

```text
L = min(T, 0.60 q A)
P = S((T V − 32000) / 26000)
D = S((T / A − 450) / 230)
F = min(2 f, 1)
M = 1.10 L [1 − F (1 − P (1 − D))] [1 − S((|α| − 8) / 2.5)]
```

* The 1.10 m effective arm is a fitted residual. The clean moment grows at most 1.10 N·m for each additional N of thrust at fixed dynamic pressure and incidence. It reaches zero at zero speed or zero thrust. The high-incidence taper remains unchanged.
* In B, the extra moment acted through the first notch. At or beyond half flaps, low useful propulsive power leaves the native trim unchanged. Between 32 and 58 kW the common correction blends in. T V measures useful propulsive power, distinct from shaft power. The estimate tapers away with flaps down as disk pressure T/A rises from 450 to 680 Pa. This leaves the 1.28 full-power differential available at retraction. These bounds are empirical. The model does not resolve tail flow, propeller swirl or downwash directly.
* The first trial set P to one. Card 07 in `SR20FE_W128a` added 785 N·m on a settled 3° approach, shifted entry pitch input to −0.166 and lost 226.5 ft in ten seconds when power and flap retraction were commanded together at fixed pitch input. The pilot compensated during the two-stage test, but its input changed by up to 0.174. This trial was rejected. The low-power term in the second trial addresses the approach trim shift.
* The new clean estimate remains present at partial power and in cruise. Measure the resulting trim change, handling and performance separately. The arm and blends have no direct G6 flight-data calibration. Keep the [clean stability checks](controls.md#before-tuning-the-go-around) ahead of flap calibration.

**Power advance in trial B.** The same 3° approach in 17 and 18 followed by a three-second ramp showed a flaw in this fit. With flaps still full, the additional moment rose to about 1,390 N·m then fell to zero. Pitch rate reached 7.24°/s and the pilot moved 0.177 from the entry input before commanding half flaps, compared with 1.37°/s and 0.023 on 1.28. At 0.8 kt/s the post-cleanup dip was 10.3 ft. At 0.5 kt/s the dip disappeared but the initial surge remained. Reject B despite its clean-flight and fixed-input results.

**Fixed-input checks on trial B.** `SR20FE_W128a`, same 3,150 lb mid load as the 1.28 comparisons. Pitch and height are changes after ten seconds. RPM is the maximum sampled during the entire card.

| Card | Entry KIAS | Entry fpm | Pitch change | Height change | End fpm at 10 s | Peak RPM |
|---|---:|---:|---:|---:|---:|---:|
| 13, full power and full flaps to clean | 79.85 | −456 | +12.35° | +8.2 ft | +580 | 2,757 |
| 15, half flaps to clean, 85 target | 84.76 | +560 | −5.40° | −21.1 ft | −608 | 2,703 |
| 16, half flaps to clean, 81 target | 80.39 | +598 | −2.68° | +4.9 ft | −174 | 2,702 |

On 13 the added moment at the −2.98° entry was below 1 N·m. Absolute pitch reached +10.65° at ten seconds and +12.49° at twelve seconds, still rising. RPM exceeded 2,730 for 0.54 s. This is the abrupt full-power test. The isolated last notch at 85 KIAS now produces a smaller drop than the 7.70° in 1.28, but both cleanup runs still end in descent.

**Full extension from level flight.** On 14, at 100.77 KIAS, full extension gave +5.43° at 2 s, +16.30° at 4 s, +26.21° at 6 s and +29.33° at 7 s. Peak normal load was 1.62 g. At 9 s the aircraft had slowed to 54.2 KIAS and pitch was falling. The older SR20 comparison ends with pilot intervention at about +25°. The later motion in this simulation remains unverified.

**Trial C.** Keep the same T, q, A, L, F and high-angle taper. Replace both flaps-down blends with a cap on the available load. The fit leaves native flapped trim at low dynamic pressure and allows more common load during faster extension. The extra moment is still additive to the native model.

```text
L_flapped = min(L, 1.25 A max(0, q − 1180 Pa))
L_tail = L + F (L_flapped − L)
M = 1.10 L_tail [1 − S((|α| − 8) / 2.5)]
```

The cap starts near the measured dynamic pressure in the 85 KIAS half-flap climb. The slope allows approximately the full common load for a 100 KIAS level extension. At fixed speed, density, incidence and flap position, more positive thrust can no longer reduce this moment. Automated tests check 700 thrust values at each of seven speeds and five flap positions. These are empirical parameters for a residual moment. The changes in slope at the limits and the effect on steady flapped trim still need independent handling data.

The clean sweep and pulses 19–21 passed on C. In 22 the peak pitch rate during the lever advance dropped to 1.35°/s and the maximum axis change in that interval dropped to 0.023. The initial 29.1 ft loss and 9.9 ft acceleration dip remained. On 24, going from full flaps directly to clean with input fixed gave a 12.35° pitch rise after ten seconds. But on 23 the six-second extension response fell to +17.13°. The pressure limit removed the residual too early during deceleration.

**Trial D, current implementation.** Use the same capped load L, flap factor F and angle taper. Let S₂ = max(0, 2 f − 1) denote actual second-notch travel. The flapped load used for interpolation is now

```text
q0 = 1180 Pa − 80 Pa × S₂
L_flapped = min(L, 2 A max(0, q − q0))
```

The change allows the extra tail load to persist farther through the second notch as dynamic pressure falls. It keeps the same pressure onset at half flaps, limits the thrust sensitivity at all flap positions and does not change clean flight. The transition from native flapped trim to the capped value still needs checking at more combinations of speed and power. The pressure bounds model a simulator residual. No direct flow measurements at the stabilizer were available.

**Trial D results.** `SR20FE_W128b` on the compiled defaults. Compare these with the [clean sweep and releases](controls.md#129-clean-flight-regression). In the fixed-control cases the stick was held at the measured entry input. During the staged cases the pilot controlled pitch throughout. The minimum vertical speed and dip on the staged tests refer to the interval after the clean command.

| Card | Result |
|---|---|
| 04, full extension | 99.35 KIAS entry. +5.23° at 2 s, +15.97° at 4 s and +18.18° at 6 s. Peak load 1.61 g. Better than C, still about 3° below the six-second response in 1.28. |
| 05, staged at 0.8 kt/s | Peak 2,703 RPM. Initial loss 28.9 ft. Minimum −132 fpm, dip 9.8 ft, gain 134 ft from the clean command and 185 ft from entry. Ended at 96.5 KIAS and +702 fpm. |
| 06, abrupt full power and direct retraction | 79.85 KIAS at −2.98°. At 10 s, +12.33° pitch change to +10.62° absolute, +1.7 ft and +587 fpm. Still rising at 12 s. Sampled peak 2,757 RPM, 0.57 s above 2,730. |
| 07, last notch alone | 85.01 KIAS at +539 fpm. At 10 s, −6.10° pitch change, −30.6 ft, −722 fpm. |
| 08, last notch alone | 80.37 KIAS at +599 fpm. At 10 s, −2.71° pitch change, +4.5 ft, −178 fpm. |
| 09, staged at 0.5 kt/s | Peak 2,703 RPM. Initial loss 28.8 ft. Minimum +109 fpm, no dip. Ended at 95.4 KIAS and +769 fpm after 55 s instead of 40 s. |

On 05 the clean command came at 12.21 s. Flap position reached less than 0.5% at 14.25 s while the aircraft was climbing at 877 fpm. The descent began around 21 s at 85.4 KIAS, reached −132 fpm at 89.2 KIAS and ended around 27.3 s at 92.8 KIAS. This dip occurred during acceleration, well after flap travel ended. On 09 the minimum came at nearly the same time, at 85.9 KIAS and +109 fpm.

During the power ramp on 05 and 09, maximum pitch-axis movement from approach was 0.023, with peak absolute pitch rates 1.53 and 1.56°/s respectively. The corresponding movements over the whole card were 0.047 and 0.061. Neither showed the pronounced transient seen on trial B. The rapid acceleration dip, 85 KIAS fixed-stick descent, reduced pitch rise on extension and change of level-flight trim all remain subjects for comparison with measured handling data.

**Separate flap steps.** Entry trim was +0.16, with the pitch axis and power held during extension. The two cards used different CG presets and different starting flap positions. Their pitch changes cannot be added to predict a full extension from clean.

| Card | Entry | Pitch input | Pitch change at 2 / 4 / 6 / 7 s | Peak g |
|---|---|---:|---|---:|
| 19, clean to half | 95.02 KIAS, aft | −0.079 | +5.19° / +12.95° / +14.67° / +14.20° | 1.48 |
| 22, half to full | 95.77 KIAS, mid | −0.403 | −0.68° / −0.08° / +0.49° / +0.50° | 1.10 |

At seven seconds the first-notch rise was about 9.4° smaller than on the earlier 1.28 card. The second notch gave a small initial response, followed by −5.58° relative to entry and 91.9 KIAS at 14 s. The large forward input on 22 was already present **before** extension, with the lever at 71.4%, vertical speed +1 fpm and an added 1,490 N·m. Measure trim over the half-flap speed range before changing any more coefficients. None of these inputs is a grip-force measurement.

On 23, repeating 04 from 100.76 KIAS, full extension gave +5.40° at 2 s, +16.03° at 4 s, +19.04° at 6 s and +18.97° at 7 s. Peak load was 1.62 g. Both runs showed a smaller rise at 6 s than 1.28, with about 1.4 kt difference between the two entry speeds.

**Climb and cruise spot checks.** The [performance driver](trial.md) took 15 samples per card with the autopilot engaged. Both cards passed the existing limits. These are two points in ISA conditions, with different weights and CGs. Trim is the simulated pitch-trim ratio after autopilot stabilization. The comparison uses the project's POH tables.

| Card | Measured conditions | Observed | Table comparison | Trim |
|---|---|---|---|---:|
| 13, clean climb | 3,150 lb, 2,316 ft pressure altitude, 95.85 KIAS, 2,700 RPM | 753 fpm, 18.99 gph | 732 fpm at the sampled altitude and temperature, 18.84 gph | −0.024 |
| 14, cruise | 2,600 lb, 6,001 ft, 22.32 in Hg, 2,500 RPM | 143.12 KTAS, 66.33% power, 11.02 gph | 144.08 KTAS and 66.10% at the 6,000 ft table boundary, 11.0 gph on the target row | −0.139 |

The limits here were 75 fpm for climb and 3 kt and 1.5 percentage points of power for cruise. These passes do not establish trim accuracy. The full [performance matrix](matrix.md) has yet to be repeated on 1.29.

### Power and trim in 1.30

This trial uses the same aircraft file, governor, axial loss, flap geometry and native control authority as 1.29. Trials A and B revise only the estimated slipstream contribution. [Trial C](#half-flap-moment-and-retraction-in-130) also changes the half-flap pitching moment. There are two independent symptoms to check. On 1.29 an abrupt power change at the light rear load gave a large pitch and load-factor step. With half flaps at 3,150 lb, the forward input increased sharply over a small speed interval. The 1.29 pressure cap could add up to 6.10 N·m per Pa at fixed thrust before reaching the common load.

Use the same units as in [1.29](#slipstream-and-flap-interaction-in-129). A is propeller disk area, T positive thrust after installation loss, q free-stream dynamic pressure, f measured flap ratio and α aircraft angle of attack. S is a smoothstep with its argument clamped to zero through one.

```text
E = 1 / (1 + max(0, q − 1180 Pa) / 1650 Pa)
L = min(E T, 0.60 q A)
F = min(2 f, 1)
q0 = 1180 Pa − 50 Pa max(0, 2 f − 1)
Lf = min(L, 0.65 A max(0, q − q0))
M = 1.10 m × ((1 − F) L + F Lf) × (1 − S((|α| − 8°) / 2.5°))
```

The pressure factor E reduces the contribution of thrust as free-stream pressure rises. It applies to partial and full power alike. The lower bound of the taper preserves the low-speed load near the last notch. At fixed speed and incidence, the slope with thrust remains between zero and 1.10 N·m per N. At half or full flaps the pressure cap can now add at most 1.98 N·m per Pa. The smaller change in onset through the second notch limits the difference between flapped conditions.

**Why two revisions.** Trial A used 1,152 Pa onset and 1,250 Pa scale in E. It passed the ascending mid-load sweep and both pulses. The light step dropped from +8.88° and 1.23 g to +6.74° and 1.18 g. In the descending sweep the 85 to 95 KIAS input change was −0.0067, short of the −0.010 minimum magnitude. At the faster point the pilot was climbing at a higher altitude than during the ascending sweep. The measured thrust was 1,779 N at 1,454 Pa and the added moment had fallen to 1,576 N·m. Trial B uses the equation above to retain more of the common load at moderate speed. The flapped pressure cap and high-incidence fade remain the same.

The pressure scales, arm and blend are empirical. The code has no reference to weight, CG preset, target speed, pilot input or flight phase. It does not model the spring force at the grip. The [balance card](controls.md#measuring-steady-pitch-trim) measures only simulated trim and pitch input. Retain separate tests for flap extension, climb, cruise, recovery and the clean sweep.

**Staged go-around on B.** All runs below started near 80 KIAS on the same simulated 3° descent with full flaps. The target increased by 0.8 kt/s after the clean command. The [control card](controls.md#handling-cards-124) uses a 3 s lever advance and fixed trim. The last five columns concern the clean command through the end of the run. Airspeed rate is the maximum over two-second windows after actual retraction.

| Build and card | Rate feedback | Peak kt/s | Minimum fpm | Dip | Gain | Last KIAS |
|---|---:|---:|---:|---:|---:|---:|
| 1.29, 05 | 0.04 | 1.35 | −132 | 9.8 ft | 134 ft | 96.5 |
| 1.30 B, 25 | 0.04 | 1.35 | −133 | 10.0 ft | 132 ft | 96.5 |
| 1.30 B, 26 | 0.12 | 0.92 | +92 | 0 ft | 137 ft | 96.3 |
| 1.30 B, 27 | 0.12 | 0.92 | +92 | 0 ft | 136 ft | 96.3 |

On 25 actual flap travel ended 2.13 s after the clean command. The descent started another 6.78 s later. The aircraft climbed throughout retraction in each case. On 26 the pilot put more weight on the measured airspeed rate after the command. No target, aircraft coefficient, vertical-speed limit or phase before the command changed. The increased feedback avoided the later dip with about the same movement from the pitch input at the clean command (0.043 versus 0.044). This is sensitive to pilot technique. The original benchmark remains available at the default 0.04, including the dip. The initial loss of about 29 ft before the climb and peak 2,703 RPM on a gradual advance were essentially unchanged.

Reproduce 26 with `go --cg mid --path-deg 3 --ramp 3 --staged --seconds 40 --damping .12`. Use the same flags without `--damping` to repeat 25.

### Half-flap moment and retraction in 1.30

Session `SR20FE_T130b`. With the revised pressure taper the first two isolated 85 KIAS retractions on B ended about 42 ft below entry. A small increase in the nose-down pitching moment with half flaps moves the initial equilibrium toward less forward input. Retraction then removes this additional nose-down contribution. Trial C keeps the B pressure law and changes the coefficient `acf_flap_cm` in `crates/sr20g6-core/src/flaps.rs` to −0.22 through 50% travel, interpolated linearly to −0.40 at 100%. The earlier value was −0.20. Lift, timing, flap geometry, actual control travel, installed aircraft file and the governor remain the same. X-Plane applies the coefficient to its own flap aerodynamics. There is no added command to the controls.

**Isolated last notch.** 3,150 lb mid, full lever, pitch input and trim fixed for ten seconds. Heights and pitch changes are relative to the moment of the flap command. The nominal speed is a test entry target.

| Card | KIAS | Entry fpm | Pitch at 10 s, change | Height change | End fpm |
|---|---:|---:|---:|---:|---:|
| 01, B | 84.80 | +554 | −8.41° | −41.7 ft | −967 |
| 04b, B | 84.81 | +553 | −8.42° | −41.8 ft | −968 |
| 04c, B | 80.37 | +599 | −3.59° | +2.5 ft | −238 |
| 04d, B with temporary −0.22 | 84.71 | +559 | −5.35° | −7.4 ft | −537 |
| 06, C | 84.72 | +559 | −5.29° | −6.5 ft | −528 |
| 07, C | 80.33 | +597 | −0.48° | +29.5 ft | +95 |

Card 04d was diagnostic only. The plugin used compiled defaults on 06 and 07. The 85 KIAS case improved on the [1.29 result](#slipstream-and-flap-interaction-in-129), though it still ended descending. This speed sensitivity is one reason to retain both cards. The scripted pilot holds a fixed input throughout. No corresponding G6 hands-off flight data are available.

**Extension.** The second notch on B (03) changed pitch by −1.93° at 8 s. With the temporary change on 04e it rose by up to 1.11° at the one-second marks and was −0.42° at 8 s. On C (08) the corresponding figures were +1.12° and −0.38°. At 14 s C was 5.83° below entry and 38 ft higher, with vertical speed −499 fpm. This later motion still needs a matched reference.

On 09, full extension from 100.77 KIAS gave +5.08°, +12.93° and +17.10° at 2, 4 and 6 s, with peak 1.54 g. The same entry on B (02) gave +5.26°, +13.70° and +17.62° with peak 1.58 g. C loses some of the pitch rise at six seconds relative to 1.29's +18.18° and +19.04°. The [earlier-wing reference](#pitch-change-with-flaps) cannot settle which response fits the G6.

**Go-around on C.** The final trials use the same 40 s staged cards and 0.8 kt/s target increase as the [B comparison](#power-and-trim-in-130). All three lost 29.1 ft before climbing. The lever advance took three seconds and peak RPM was 2,703 to the nearest revolution per minute. No run lost height during retraction. The table starts at the clean command.

| Card | Rate feedback | Peak kt/s | Minimum fpm | Dip | Gain | Last KIAS |
|---|---:|---:|---:|---:|---:|---:|
| 13 | 0.04 | 1.38 | −146 | 11.2 ft | 133 ft | 96.4 |
| 14 | 0.12 | 0.93 | +93 | 0 ft | 137 ft | 96.3 |
| 15 | 0.12 | 0.93 | +92 | 0 ft | 135 ft | 96.3 |

On 13 the descent began 6.73 s after flap travel ended. The original pilot lost an additional 1.4 ft compared to 1.29. On all three runs the maximum pitch input change from the clean command was 0.030–0.031. The difference came from how the pilot timed the corrections. Keep both pilots to distinguish the acceleration response from the fixed-input test.

First-notch extension from 95.76 KIAS at the aft preset (16) raised pitch 3.97° at 2 s and 13.74° at 7 s with peak load factor 1.39 g. For comparison the equivalent B run (03b) gave 4.41°, 15.23° and 1.42 g. The first notch alone still has no matched G6 target.

The abrupt 3° approach test (17) combined a throttle step with immediate full-to-clean retraction at fixed pitch input. At 10 s pitch had increased 10.02°, height was 19.6 ft below entry and vertical speed was +340 fpm. Peak speed of the propeller was 2,757 RPM, with 0.56 s over 2,730. The staged cards above use different inputs and serve a different purpose.

**Climb and cruise checks on C.** The [performance driver](trial.md) uses separate autopilot flights, 15 observations per point, ISA conditions, full lever in climb and no tuning overrides. Each row uses the [project's POH tables](poh/README.md) at the measured altitude and temperature. Here b and c denote sessions `SR20FE_T130b` and `SR20FE_T130c`. The climb tolerance is 75 fpm.

| Card | Weight lb | Flaps | Mean ft | KIAS | Mean fpm (range) | POH fpm | Error | Mean trim |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| b / 20 | 3,150 | 50% | 2,092 | 86.95 | 662 (657–668) | 675 | −2.0% | −0.042 |
| b / 21 | 3,150 | 100% | 2,244 | 77.96 | 586 (582–591) | 569 | +3.0% | +0.041 |
| c / 15 | 3,150 | 0% | 2,339 | 95.83 | 750 (744–757) | 731 | +2.6% | +0.021 |
| c / 13 | 2,600 | 0% | 6,402 | 93.79 | 770 (764–776) | 733 | +5.0% | +0.071 |
| c / 14 | 2,600 | 50% | 6,196 | 85.91 | 658 (651–664) | 707 | −6.9% | +0.020 |
| c / 16 | 2,600 | 100% | 6,231 | 77.95 | 581 (575–586) | 529 | +9.8% | +0.088 |

All six climbs passed. The mean absolute error was 31 fpm and the worst was 52 fpm. The light half- and full-flap points miss in opposite directions, so a global change of power would worsen one of them. Retain both in future testing.

Cruise card b / 28 at 2,600 lb averaged 6,001 ft, 22.32 in Hg, 2,500 RPM and 11.02 gph. The result was 143.75 KTAS (143.74–143.75) against 144.08 at the 6,000 ft table boundary, −0.23%. Shaft power was 66.33%, +0.23 percentage points. Both were inside the 3 kt and 1.5 point limits. Autopilot trim averaged −0.0745 compared with −0.1386 on 1.29. The comparison checks steady performance at these points only.

### Outside evidence

Public sources for the size of the lift and the attitudes, looked up after 1.26 was flown.

| Source | What it says | 1.26 |
| --- | --- | --- |
| [NACA Report 732](https://ntrs.nasa.gov/api/citations/19930091811/downloads/19930091811.pdf), figure 13: tunnel test of a 23012 section with a slotted flap of 0.2566 chord | Read by eye, the flap works at 0.72 to 0.74 of theory at 16° and 0.57 to 0.62 at 32°. Through `flap_lift.py` that is +0.35 to +0.36 and +0.56 to +0.62 of wing lift coefficient | +0.41 and +0.57 |
| [Cirrus SR20/SR22 Flight Operations Manual](https://befa.org/wp-content/uploads/2021/04/FOM-SR20-and-SR22-Avidyne.pdf), 2007, p. 3-30 | After rotation, about 7.5° nose up in the SR20 to reach VX or VY | Settles near 80 KIAS at that attitude with 50% flaps. The handbook's 50 ft speed is 81 |
| The same page, first 50 ft | The same 7.5°; the takeoff profile on p. 3-32 gives 7.5° to 10° for both models | 9.8° on average from 10 to 50 ft |
| The same manual, p. 4-3 | A landing attitude of 5° to 7.5° for a power-off stall | Full-flap break at 8.9° to 9.7° |
| [Instructor edition](https://befa.org/wp-content/uploads/2021/04/FOM-Instructor-Perspective.pdf), 2013, p. 3-71 | Not compensating for ballooning when lowering flaps is a common pilot error | Balloons |
| [AOPA Pilot, November 1996](https://www.aopa.org/news-and-media/all-news/1996/november/pilot/the-next-generation) | The SR20 prototypes pitched down with flaps, and production aircraft were changed to reduce it. No figure | Pitches up |

The attitude rows are weak evidence. They are rules of thumb for an earlier, lighter SR20, and they depend on the angle at which the wing is set on the fuselage as much as on the flaps.

What stays uncertain: the weight of the G6 in the videos, how far the early SR20's smaller wing changes the flight-test curve, and the first notch by itself. No source measured the pull in g.

## Landing gear

The nose gear casters freely and the main gear retains differential brakes. Tire pressures use the midpoints in POH §8, 32.5 psi nose and 62.5 psi main. The uncompressed ACF gear and [exterior at its nominal 100 mm suspension key](geometry.md) both give a **7.26 ft wheelbase and 9.10 ft track** from [AMM 6-00, p. 3](https://www.scribd.com/document/600081303/AMM-RA1). The ACF locates the tops of the struts. The converter accounts for the nose leg's 45° forward rake and the mains' 37° outward splay.

The main axle is at **FS 156.0** and the nose axle at **FS 68.88**. AMM 8-20, "Weighing", says that dimension A, the main axle station measured with the airplane level, is typically about 157.5. The station diagrams in 6-00 give 157.4 and 157.5. Those stations run along the airplane's waterline. The X-Plane model's long axis is tilted 2.5° nose down against it, found by fitting the exterior to eight labelled stations of Figure 6-00-3 (1.0 in rms). The axle lies about 37 in below the model's center of gravity, so the tilt takes 1.6 in off the distance between them. That gives FS 155.9 in the model's own stations. Fitting only the drawn outline gives 154.6 to 155.4. Treat the station as good to about 1.5 in.

Up to 1.39 the axles were at FS 160.20 and 73.08, with the nose mount 40 mm aft of the stock position to clear a propeller that sat 197 mm too far aft (see [geometry.md](geometry.md)).

| 3,150 lb, CG station | Nose load to 1.39 | Nose load now | AMM axle stations, level |
| ---: | ---: | ---: | ---: |
| 141.1 (forward limit) | 691 lb, 21.9% | 539 lb, 17.1% | 593 lb, 18.8% |
| 146.12 (test load) | 509 lb, 16.2% | 357 lb, 11.3% | 411 lb, 13.1% |
| 148.1 (aft limit) | 437 lb, 13.9% | 286 lb, 9.1% | 340 lb, 10.8% |

The first two columns are moment balances along the model's axis. Parked, the model sits about 1.4° nose down on its struts and the nose wheel carries some 40 lb more, 398 lb at the test load. The real airplane parks about 1.2° nose up by the ground line of Figure 6-00-3, which gives about 385 lb. These figures leave out thrust and aerodynamic loads. The main struts keep their curves and carry correspondingly more.

The propeller moves with the drawn spinner from Z −6.65 to −7.29 ft. Its height above the center of gravity and its 1° tilt stay the same.

### Propeller loss trial in 1.32

Trial 1.32 keeps the 21% static loss and the J = 0.48 endpoint. The smooth taper now starts at J = 0.33. The previous value was 0.35. The change reduces the opposing force only between J = 0.33 and 0.48, where J is true airspeed divided by propeller revolutions per second and diameter. The maximum reduction is about 2.66 percentage points of uncorrected thrust. The fit is empirical and independent of aircraft weight, temperature, pilot input, runway distance and wheel contact. The original test pilot remains the default. See the repository runway follow-up for comparisons and limitations.

### Spring forces and flap drag in 1.33

The two calibrated spring force points come from the donor's 3,600 lb strut curves multiplied by 3,150/3,600. The reference deflections remain 0.12 and 0.24 ft. Each conversion starts from the same fixed reference forces.

| Strut | Preload lbf | Maximum weight lbf | Damping setting |
| --- | ---: | ---: | ---: |
| Nose | 447.54 | 919.48 | 281.13 |
| Each main | 563.73 | 1,115.26 | 456.00 |

Changing main damping alone stopped the full-flap bounce on KCDW 22 in three repeats, but increased peak touchdown load. The first landing with both the spring and damping changes brought the peak from 1.94 to 1.88 g and retained continuous main-wheel contact. The independent takeoffs at KMMU also distinguish between these settings. These are fitted simulator parameters. The flight data do not identify the actual G6 spring or damping curves.

For 1.33 paved rolling resistance is 0.036. The pilot's brake schedule, brake authority and 1.32 propeller taper are unchanged. The flap drag coefficient is 0.044 through half deployment. It rises linearly to 0.062 at full travel. X-Plane applies its native deflection law to this coefficient, giving zero incremental flap drag when clean. The plugin relinquishes all three flap coefficients if another writer takes one of them. The source report in `docs/sr20g6/validation-1.33.md` covers the drag and ground handling trials.

### Rotation and retraction in 1.34

The 1.34 trial uses the 1.33 aircraft file and keeps the two flap drag scales, the wing, rolling resistance and suspension. Its three changes are in the aircraft plugin.

* The native flap pitching moment scale is −0.25 through 50% travel, then linear to −0.40 at 100%. Full-flap lift and drag are unchanged. With half flaps the aircraft starts a stabilized climb with less forward stick. At 3,150 lb mid CG and 85 KIAS, removing the last notch with fixed input changed the ten-second result from −492 fpm on 1.33 to +100 fpm in the first compiled 1.34 trial. The change did not remove the dip in the original scripted staged go-around.
* The propeller installation loss begins to taper at advance ratio J = 0.308, down from 0.33. The static share is still 0.21 and the upper endpoint is 0.48. The fade follows the same cubic curve as 1.32.
* Braking uses two [smooth transitions](landing.md#brake-response-in-134). The initial transition still holds full static thrust. Only the effective friction coefficient changes. The pilot retains pedal control.

See the comparisons in `docs/sr20g6/validation-1.34.md` in the source repository. Changes apply throughout the flight according to actual flap position, advance ratio or ground speed. There are no runway-specific adjustments.

## Rolling resistance, propeller installation loss and brakes (1.24)

1.24 uses a paved, dry rolling coefficient of **0.03** (textbook hard-surface values are 0.02 to 0.05; 0.03 is also the stock trainer's value). The earlier 0.074 stood in for something else: a force balance of the 1.23 take-off trace (`SR20FE_GA1/to-base`) shows X-Plane's propeller giving about 4,240 N of static thrust at 202 shaft hp and 2,700 rpm, a figure of merit near 0.71 and 4.7 lbf/hp, and the residual drag on the roll equal to 0.074 times the wheel load. With 0.03 alone the roll came out 19.6% short (`to-rc30`). Blade twist, chord and design speed did not move static thrust in earlier builds; diameter (74 in, TCDS) and static rpm are fixed by the documents.

The plugin therefore removes a share of the simulator's propeller thrust at low advance ratio (`sr20g6_core::installation`, plugin module `airframe`): **21%** up to J = 0.35, fading smoothly to nothing at J = 0.48 (about 80 KTAS at 2,700 rpm). It adds the opposing force to `sim/flightmodel/forces/faxil_plug_acf` before each flight-model step and writes nothing while replaying or disabled. While paused it holds the force and the brake coefficient as they stand. Static thrust becomes about 3,350 N (3.8 lbf/hp, figure of merit about 0.50), within the usual range for a cowled light-aircraft installation. The climb tables are flown at J ≥ 0.55 and are untouched; the flap-50 and flap-100 climbs and the go-around are partly inside the fade and are checked in the [matrix](matrix.md) and [handling cards](controls.md). The share and both ratios are published as `sr20g6/field/tune/prop_loss`, `prop_loss_fade_from` and `prop_loss_fade_to` for diagnostics; `prop_loss_n` shows the force.

X-Plane models a braked wheel as a friction coefficient only. One coefficient cannot both hold the full-power run-up (AMM 61 static run-up; POH short-field take-off) and give the handbook landing ground roll with maximum braking: with the 0.03 rolling coefficient, maximum braking stopped in 378 ft at 1.0 (0.52 g), 504 ft at 0.6 and 562 ft at 0.5 against the handbook's 857 ft, while 0.30, 0.35 and 0.40 let the aircraft creep at full power on a 0 °C day. The aircraft file now carries **0.55**, which holds a cold full-power run-up at 3,150 lb; it is what X-Plane uses with the plugin off or handed back, a compromise between holding and a plugin-off landing roll. The plugin (`sr20g6_core::braking::Authority`) applies **0.75** at a standstill, because 0.55 let the aircraft creep at 2,600 lb and 0 °C (`SR20FE_SQ1/air-to-2600-0c`: 4,570 N of X-Plane thrust, 0.6 m/s after 10 s), and fades the coefficient to the fitted rolling value **0.26** above walking pace (0.5 to 3 m/s). Pads hold more static than sliding, and the handbook rolls come from test technique rather than wheel-lock braking; the lumped schedule is a simulator fit, not a brake model. Tunables `tune/brake_hold` and `tune/brake_rolling`, readout `brake_co`. Another writer of the coefficient suspends the schedule (bit 64 of `conflict`) until the value has been the aircraft's own for two seconds, or the plugin is enabled again, or a new airport or aircraft is loaded (a reload restores the file's own value, which is not another writer).

**What the fade does to the thrust curve.** This is a fit to the handbook ground roll and 50 ft distance, not a propeller model. Because the loss fades out over J = 0.35 to 0.48 while X-Plane's thrust keeps falling, the net thrust at full power and 2,700 rpm *rises* between about 57 and 75 KTAS, where a real fixed installation's falls steadily. From the a124d take-off trace (`SR20FE_SQ1/air-to-isa`, X-Plane thrust less the plugin force):

| KTAS | X-Plane thrust, N | Plugin force, N | Net thrust, N |
|---|---|---|---|
| 40 | 3,486 | 732 | 2,754 |
| 57 | 3,130 | 657 | 2,473 |
| 70 | 2,869 | 227 | 2,642 |
| 75 | 2,771 | 52 | 2,720 |
| 79 | 2,684 | 0 | 2,684 |

The bump is about 250 N (10%) across rotation and lift-off. It shortens the last part of the roll slightly and is part of what the fit absorbed.

**Flight-model steps per frame.** X-Plane here runs two flight-model steps per frame (`_fms_per_frame 2`) and the plugin writes the force once per frame, before the steps. A force balance on the roll (thrust less mass times acceleration, less 0.03 of the weight), binned by speed, compared with the plugin force, gives a missing force of **1.04 to 1.10 times `prop_loss_n` between 4 and 27 kt** (`air-to-isa`; 1.06 to 1.17 on `SR20FE_GA1/c-to-base`), and the same from the difference against the 1.23 trace. The small excess is aerodynamic drag and the drop in wheel load with lift, which grow with speed. So the force acts on both steps and the fit does not depend on that setting. A force not cleared between frames (the headless host has no flight model) is replaced, not added to, and a value another plugin wrote is kept (`tests/headless_airframe.py`).

Results and acceptance are in [takeoff](takeoff.md) and [landing](landing.md).

### Rolling resistance before 1.24

Up to 1.23 the model used a rolling coefficient of **0.074**. Both 0.079 trials in `SR20FE_117a` showed main wheel recontact after liftoff. The test excluded them before scoring distance. More resistance lengthens the takeoff roll and shortens the landing roll. The brake limits, blade angles and flight controls remain unchanged.

At 3,150 lb, the three [takeoff trials](takeoff.md) in `SR20FE_113` averaged 1,568 ft against a 1,710 ft reference. The [landing](landing.md) took 821 ft against 857 ft with the simulated toe brakes at 0.13. The earlier `SR20FE_111a/to03` and `to04` runs reached 38.65 m/s after 1,429 and 1,515 ft at coefficients of 0.042 and 0.060. That is about 4.8 ft more per 0.001. From 30.7 m/s down to a stop, `SR20FE_112/la1` and `SR20FE_113/la1` needed 872 and 820 ft at 0.060 and 0.074, about 3.7 ft less per 0.001. The full ground rolls suggest 4.55 and 4.14 ft per 0.001 respectively.

Extrapolating those local slopes by 0.005 predicts a takeoff roll of 1,591–1,592 ft and a landing roll of 800–802 ft. See [flight checks](validation.md) for measured results. Only one landing per earlier build informed this estimate. The two builds differed in flap lift and other details. The fit cannot isolate tire properties from thrust, lift, runway slope or pilot technique. Taxi behavior, maximum braking and unpaved surfaces remain unverified.

## Power and fuel

At 6.5° fine pitch with the brakes held, the warm descending sweep produced 759 rpm at 1.395 and 725 rpm at 1.36. These measurements used oil temperatures of 126–130°F. The 1.17 cold start with 1.36 returned to 764 rpm after 11 seconds at about 77°F. Testing 1.34 gave 752 rpm at 11 seconds and 744 rpm at 30 seconds. Both idle ratios used 1.34 from 1.17 to 1.23. Actual speed comes from the engine and propeller models.

Warm idle was not checked then. With 1.34 the runway start's lights on gave 733 rpm at 79 to 88°F oil and 716 at 121°F, but the checklist card, which has the navigation and landing lights off, read 757 at both 86 and 103°F (`SR20FE_SQ2`, `SR20FE_SQ3`), above the handbook's 700 to 750. The cause is electrical load: the alternators take power from the engine. At 120 to 126°F oil the same aircraft idled at 705 rpm with all the lights on, 750 with them off and 841 with both alternators off as well (`SR20FE_SQ5`). Since 1.24 both ratios are **1.326**, which puts the range from all lights on to all off at about 705 to 750 rpm. The cold start card then read 722 rpm, the hot one 705 and the checklist card passed.

The native fuel-injected engine is set to four cylinders, 215 hp and 2,700 rpm redline. The 725 rpm warm idle target uses the midpoint of the POH 4-14 range. [Plane Maker](https://developer.x-plane.com/manuals/planemaker/) uses the idle RPM field as a combustion threshold. Actual idle depends on the idle adjustment ratios, propeller load and engine state. The POH 7-32 single-lever targets are 2,500 rpm through cruise and 2,700 rpm at full power, subject to pitch-stop limits. The plugin reaches full throttle at an estimated 87.5% of lever travel. The remaining stroke raises the governor target to 2,700 rpm.

**Native single-lever control in 1.38.** The donor's 2,000/2,500/2,700 rpm settings passed control to a 2,000 rpm demand after cutoff. Using 2,500 for both idle and open had previously left effective throttle stuck at 0.50. With the native map, governor demand varies linearly with lever position and full throttle occurs at the intermediate setting. The [parked checks](trial.md#native-single-lever-checks) found that 2,500/2,675/2,700 maintains the 87.5% opening point while matching the idle demand. In native mode alone that gives 2,600 rpm demand at half lever. The plugin's powered linkage still requests 2,500 there. The setting for full opening is an engineering estimate.

The three-blade metal Hartzell HC-E3YR-1RF/F7392S-1 model uses a 37-inch radius. The TCDS specifies 13.4° and 30° pitch stops at the [30-inch blade station](https://intaerotechamt.com/Props/159.pdf#page=826). The ACF and [visual model](geometry.md) use effective simulator limits of **6.5° to 23.1°**, preserving the 16.6° travel. With the donor blade twist, a 10.364° fine stop yielded 2,394 rpm at full static power. The stationary sweep in `static.py` reached 2,700 rpm with the governor holding about 6.8° at a 6° stop. The selected 6.5° allows a small margin. Design speed scales with diameter by 74/78 to preserve the design advance ratio. Blade section shape, twist and pitch reference remain estimates.

The [Plane Maker fuel model](https://developer.x-plane.com/manuals/planemaker/) uses brake specific fuel consumption (BSFC) in lb/hp·h. Initial estimates come from [POH cruise](poh/cruise.csv) at ISA using `6 × GPH / (215 × power fraction)`.

* Half power at 2,000 ft uses 9.0 GPH. At 12,000 ft the 47% and 52% cells interpolate to 8.26 GPH at 50%.
* The 2,000 ft, 90% best-power cell at 15.8 GPH supplies an estimated 0.4899 lb/hp·h for both full-power coefficients. The initial enrichment factor of 1.1392 maps this to the [20 GPH sea-level target](poh/max_power.csv) at rated power.

Two leaned cruise probes at the published fuel flows gave 60.24% and 63.46% power against interpolated targets of 63.08% and 66.06%. The ACF scales all four BSFC estimates by 0.954 to address the shortfall.

Early full-rich climb probes measured 14.86 GPH near 1,900 ft and 13.19 GPH near 8,000 ft. Raising the native enrichment factor to 1.46 also reduced shaft power and made the fuel error worse. The installed model retains 1.1392. Above 62% mixture travel the plugin's fuel map in [`engine/adjust.rs`](../../plugins/sr20g6-field/src/engine/adjust.rs) adds enrichment. With `r = (mixture − 0.62) / 0.38`, the combined ACF and plugin multiplier on the initial BSFC estimates is `0.954 + 0.046 × r + k × r²`. The coefficient k is 0.30 below 2,000 ft and 0.235 above 8,000 ft, interpolated between those altitudes. Full-rich delivery thus retains the earlier 1.30 to 1.235 multiplier. X-Plane computes the resulting flow, thrust and motion. The plugin releases its coefficient changes at engine stop, pause, replay, disable and unload. It stops applying the fit if another plugin changes the coefficients.

At 4,005 ft and 2,701 rpm the stock 29.92 inHg maximum pressure setting yielded 26.08 inHg at full throttle. A diagnostic sweep produced 25.23 inHg with the setting at 28.94. The model uses 28.92 based on the POH target of 25.2 inHg. This is a simulator parameter for the pressure curve. The separate gauge markings remain as published. At the same throttle and mixture the parameter alone had little effect on measured shaft power. Matching the instrument indication does not validate engine torque.

The fuselage drag coefficient is 0.103. Earlier level-flight trials at 6,000 ft and 2,600 lb used 0.05 and 0.10, then 0.095 before the leaned power correction. This is an empirical estimate for X-Plane's fuselage model. See the [flight results](validation.md) for the tested configurations.

The 23 psi electric boost setting follows POH 7-40. The donor's 18 psi mechanical nominal lies inside the [IO-390 injector inlet range](https://www.easa.europa.eu/en/downloads/21316/en#page=9). The model uses 75 psi nominal oil pressure, 235°F oil temperature limit and 465°F cylinder head limit. The stock 100/70 A alternators and two batteries remain. The shared battery capacity and regulator settings approximate the independently rated batteries and buses in POH 7-46. TKS capacity is zero.

## Main gear and installation loss in 1.35

The main struts retain the 1.33 reference forces. Preload and maximum deflection move to 0.18 and 0.26 ft. The resulting spring rates are about 3,132 lbf/ft at light load and 6,894 lbf/ft above preload. The main damping setting is 290 on each side. The nose curve, unloaded wheel positions, tire pressures, track and wheelbase are unchanged. These are simulator fits. No measured G6 strut curves were available.

The paved rolling coefficient is 0.052. This parameter combines with the simulated tire forces and thrust correction. Treat it as a calibration of the combined model. The installation model removes 17% of positive propeller thrust through advance ratio 0.302. The fraction then falls to zero at 0.495 following a cubic smoothstep. The ratio uses true airspeed, measured propeller turns per second and 1.8796 m diameter. The engine and governor are unchanged. Field, pilot, runway length, desired speed, tire contact and POH distance never enter the thrust calculation.

See [landing roll](landing.md#brake-load-and-recording-in-135), [departure checks](takeoff.md#wheel-contact-in-135) and [go-around pilot](controls.md#staged-go-around-in-135). The source repository includes a flight-by-flight review in `docs/sr20g6/validation-1.35.md`.

## Main gear and governor in 1.36

The governor can reacquire a pair of overrides cleared together during startup. It must have held both, be on the ground below 1 m/s and be within the first two simulated seconds of linkage updates after rearming. It reads the native pitch and RPM again, verifies both flags and resumes in the same loop. This retry is available once. An occupied flag, a partial loss, failed readback or another loss still invokes the two-second quiet period. The log distinguishes pre-existing occupancy from lost readback.

Trial A retains the 1.35 aircraft file. Trial B moves each main's breakpoint to half of the 0.26 ft reference travel. Extending the loaded line through that point gives 219.03 lbf at 0.13 ft. The light-load slope falls from 3,132 to 1,685 lbf/ft. The loaded line still passes through 563.73 lbf at 0.18 ft and 1,115.26 lbf at 0.26 ft. Both mains retain damping 290. The change reduces the force associated with a millimeter of deflection near extension from about 45.7 N to 24.6 N. This is a simulator model assumption. There is no measured G6 strut curve for comparison.

Trial C retains the B curve and sets main damping to 342 lbf s/ft. For a linear approximation at the per-leg reference load of 1,115.26 lbf, the mass is 34.66 slugs. With the light-load spring slope, critical damping is about 483 lbf s/ft. The chosen ratio of 1/√2 gives 341.8 lbf s/ft before rounding. Verifying aircraft response would require measured strut loads and travel during ground runs. This calculation excludes tire dynamics, pitch and roll coupling and runway roughness.

Trial D uses 290 damping and 287.97 lbf at 0.14 ft. This moves the breakpoint 0.01 ft toward the A setting from B. The low-load ratio of damping to stiffness is 0.141 s, between A (0.093 s) and B (0.172 s). It tests whether restoring some support on rebound avoids the B and C full-flap bounces. A was the default for that comparison.

Trials E, F and G make the two slopes equal. Each main carries 557.63 lbf at 0.13 ft and 1,115.26 lbf at 0.26 ft. At the same reference mass the critical damping estimate is 771 lbf s/ft. E retains 290, F uses 545 and G uses 193. The G6 maintenance manual describes fiberglass leaf springs (chapter 32-10) and the wheels (32-41). It does not supply a measured force versus travel and rebound curve for these trials. All three returned to main-wheel contact in Newark screens. Keep A as the reference.

### Main gear under light load in trial H

H changes both main dampers from 290 to 275 lbf s/ft with the A spring, geometry, tires and nose gear unchanged. Below 0.18 ft of compression the spring rate is 563.7313 / 0.18 = 3,131.84 lbf/ft. At compression `x` in feet and compression rate `v` in ft/s, the [replay](iteration.md#compare-spring-curves-without-a-simulator-launch) estimates support in lbf as `max(0, 3131.84 x + c v)` while `x > 0`. During extension the negative velocity term can cancel the spring before the strut reaches zero deflection. H reduces the ratio of damping to stiffness from 92.60 to 87.81 ms. No plugin code applies this formula in flight. The simulator owns the strut reaction and contact switches.

The coefficient is an empirical simulation fit. On the saved motion from S136d and S136e, a 0.1 lbf s/ft sweep near A left 272.2–275.1 without a return across the 30 recorded windows. H uses the smallest whole-unit reduction from A in this local interval. The narrow interval and changed motion in a new flight make independent live repeats essential.

### Main gear in trial I

Trial I tests the same near-extension threshold with the original damping. It raises the slope below the breakpoint by the ratio 290/275 to 3,302.67 lbf/ft. Intersecting the new line with the original loaded line gives 622.75686 lbf at 0.188561739 ft. The second slope and the 1,115.26 lbf point at 0.26 ft are unchanged. The damping remains 290 lbf s/ft. The spring changes at partial compression in every regime, including landing and taxi. The parameters are fixed for both mains and independent of temperature, weight, airspeed, surface, pilot command and runway. No changes are made to the nose strut or wheels.

### Main gear in trial J

J keeps the A springs and uses the same reference damping ratio as C. Using the light-load rate of 3,131.84 lbf/ft and the reference mass of 34.66 slugs per leg gives `2 × sqrt(3131.84 × 34.66) / sqrt(2)`, rounded to 466 lbf s/ft. Only the two main damping fields differ from A. The spring curve and static compression stay fixed. With faster extension the damper can cancel the spring force earlier, so check the speeds and distances at first unloading as well as any later contact. See the [Caldwell trials](../../docs/sr20g6/caldwell-1.36.md) for the motion replay and live test results.

### Main gear in trial K

K is the default for new builds. In the [Caldwell comparison](../../docs/sr20g6/caldwell-1.36.md) it passed 40 normal-speed runway tests, including nine cold heavy Caldwell departures. The highest sampled landing load was 2.09 g at full flap and 5 °C. Keep A for comparisons and retain the first-liftoff rule.

K retains both spring segments from A. It sizes the damper using the slope from zero deflection to the full reference point, 1,115.26 lbf / 0.26 ft. Critical damping for that linear approximation is `2 × sqrt(4289.46 × 34.66)`, rounded to 771 lbf s/ft. With the original spring curve this coefficient corresponds to damping ratios of about 1.17 below the breakpoint and 0.79 above it at the reference mass. It is a simulation estimate. The original positions, static loads, nose strut, tire settings and flight controls are unchanged.

### Touchdown loads in 1.36

Let `k₂` be the loaded spring rate, 6,894.11 lbf/ft. At a chosen breakpoint `x` in feet, the force is `F = 1115.26 − k₂ × (0.26 − x)`. The initial rate is `k₁ = F / x`. This holds the loaded line and the force at 0.26 ft constant. A lower initial rate reduces force during the early part of compression. The main gear can also compress farther at light loads. Both trials leave the nosewheel and tire model alone.

Trial L uses J's damper. It scales the initial rate by 466/771 and intersects that line with the original loaded line, retaining K's ratio of damping to initial rate. Trial M places the breakpoint halfway between B and D at 0.135 ft. The nominal critical damping for the initial rate at the 34.66 slug reference mass is `2 × sqrt(k₁ × 34.66)`, rounded to 510 lbf s/ft. The rule applies equally at all weights, runway locations, speeds and temperatures. See the [touchdown comparison](../../docs/sr20g6/touchdown-1.37.md) for measurements and limitations.

## Compression damping in 1.37

The [damper adapter](../../plugins/sr20g6-field/src/airframe/damper.rs) uses the K aircraft file unchanged. X-Plane computes all ground reactions, tire contact, wheel motion and attitude. The plugin changes only the two main damping coefficients in `sim/aircraft/parts/acf_geardmp`. The original coefficient is 771 lbf s/ft per leg, reported as about 11,242 in the simulator's native units. The nose is index 0 and stays untouched.

At each pre-flight-model callback, let `v` be one strut's most recently observed compression rate in m/s. An unloaded strut with zero deflection has no useful compression rate before contact, so use the aircraft's downward velocity until it begins to compress. Use the measured rate independently on each compressed main. Within −0.5 to 2 m of reported AGL the coefficient multiplier is

* `1` for compression through 0.12 m/s.
* `a + (1 − a) × 0.12 / v` above 0.12 m/s, with `a = 290 / 771`.

This gives a continuous force curve at the knee. At high compression speed the additional force per unit speed follows A's lower damper slope. The model uses vertical speed as a proxy for initial closure and cannot resolve surface slope or individual wheel velocity before first contact. It has no explicit runway, weight, temperature or phase selection.

1.37A retained full K damping on extension. One heavy Newark departure briefly lost support while the right strut still had 7 mm of compression, then reloaded it. **1.37B** tapers rebound damping during slow extension below the spring breakpoint. The low-speed limit at full travel is the estimated critical coefficient for the first segment, `2 × sqrt(3131.84 × 34.66) ≈ 659` lbf s/ft. For a compressed leg extending at speed `s` in m/s with remaining compression `x` in metres, the coefficient in lbf s/ft is

`659 + (771 − 659) × min(1, max(x / 0.054864, (s / 0.04)²))`.

The taper retains more spring support during the last part of extension. Full damping returns at 40 mm/s or at the spring breakpoint. The rate and curve are empirical simulator assumptions. The damping force tends to zero at a direction change. The uncompressed gear retains the native coefficient unless descending near the surface.

### Rebound in 1.37C

B still had a return at Newark as the right main slowed on extension. C replaces the B taper with a rate-dependent rebound curve and a short relaxation time. Each main has a separate state. No wheel load or contact flag is an input. During extension with positive strut compression, define `u` as the extension speed limited to 0.06 m/s. Update the previous speed state `h` once per simulated step of length `dt`.

* `h ← u + max(0, h − u) × exp(−dt / τ)` where `τ = 771 / 3131.84 ≈ 0.246 s`.
* `c = min(978, 545 × h / u + 226 × (u / 0.06)²)` in lbf s/ft.

For steady extension the coefficient rises from 545 to 771. These are the 1/√2 and critical values for K's linear approximation. If extension slows the first term relaxes gradually. Its upper limit comes from critical damping on the loaded spring segment. The simulator multiplies the coefficient by the actual strut rate, including above 0.06 m/s. At zero speed, reversal or an unloaded strut the speed state clears. A pause, reset or loss of control also clears it. The coefficient stays positive and bounded. These settings are simulator fits. No measured G6 recovery curve is available.

### Rebound in 1.37D

Two right-main returns in C reached the 978 coefficient limit on a slowing rebound. D applies relaxation to the entire force curve. With the same `u`, `h` and `τ`, the rebound coefficient is

`c = min(1318, (545 + 226 × (h / 0.06)²) × h / u)` in lbf s/ft.

The limit is twice the initial-segment critical value. It keeps the force finite and brings it to zero as extension stops. The coefficient can exceed K temporarily while the leg slows. When extension reaches 60 mm/s, the ratio is one again. Compression remains the same as in 1.37A. Neither branch writes a force, wheel reaction or contact flag.

### Rebound in 1.37E

D changed the motion ahead of liftoff at Caldwell and Newark. E keeps K's coefficient whenever the strut is extending at or above 40 mm/s. For slower extension it keeps the same relaxation time but limits the speed state to 40 mm/s. For positive extension rate `s` and positive compression the equations are

* `u = min(s, 0.04)` in m/s.
* `h ← u + max(0, h − u) × exp(−dt / τ)`.
* `c = 771 × min(2, h / u)` in lbf s/ft.

Steady extension tends to K. Only a slowing leg or subsequent recovery can increase the coefficient. An unloaded strut or direction reversal resets the state. The zero-speed branch does not divide by zero. The upper limit keeps the damping force proportional to actual extension speed near rest. This is an empirical fit for X-Plane.

Each main is checked against its last write. The controller requires symmetric native K damping and a writable binding. Invalid motion, departure from the height band, pause, replay, disable and unload release owned values. Another writer or failed readback suspends the pair and leaves the other writer's values alone. Inspect `sr20g6/field/damper_left_ratio`, `damper_right_ratio` and `damper_conflict` under the same prefix. A ratio of 1 is the unmodified setting. A conflict of 1 calls for an ownership check.

## Idle with electrical load in 1.38

The engine drives X-Plane's generators. The Field electrical model calculates
the indicated current independently. In 1.37G those two models used different
loads for the same switches. The candidate changes the three native loads
to the existing Field estimates. The POH supplement and AMM describe breaker
ratings but give no measured current for each light assembly.

| Pair at 28 V | 1.37G native | Field and 1.38 native |
| --- | ---: | ---: |
| Landing | 7.5 A | 4 A |
| Navigation | 3 A | 1 A |
| Strobe | 3 A | 2 A |

The [handbook before-takeoff check](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=144)
calls for smooth operation at 700–750 RPM. These parked diagnostics use the
measured settled speed after run-up. Both alternators stayed on. Each row
switches NAV and LAND together. The temporary idle ratio changes in
`Heat137G` were restored before the last reading in each sequence.

| 1.37G oil | Ratio | Both on | Both off | Return to 1.326, both on |
| --- | ---: | ---: | ---: | ---: |
| 173 to 167 °F | 1.326 | 698.74 | 736.13 | 699.41 |
| Same start | 1.330 | 702.21 | 739.28 | — |
| 90 to 100 °F | 1.326 | 707.58 | 743.74 | 706.39 |
| Same start | 1.330 | 709.95 | 746.36 | — |

The switch effect exceeded 36 RPM in both sequences. Increasing the idle
ratio gained about 3 RPM and reduced the margin at the high end.

With the lamp loads matched, 1.38B idled at 722.33 RPM hot with both
lights on and 739.43 with them off. But the separate pre-takeoff
checklist gave 751.02 and 751.08 RPM with 103 °F oil and the same lamps
off. Both readings missed the 750 RPM upper limit.

Version 1.38C uses **1.316** for both idle ratios, down from 1.326.
This is one fixed mechanical adjustment in the simulator. It applies
at every temperature and electrical load. In a test at the new setting,
hot idle was 715.42 RPM with the lights on and 732.68 with them off.
Returning to the original setting with the lights on gave 723.25 RPM.
The oil cooled from 173 to 166 °F during the five steps. For the
independent packaged checks see `docs/sr20g6/results-1.38.md` in the
source repository.

## Fuel flow below governing speed in 1.38

At about 1,616 RPM and 13.54 inHg, 1.37G burned 3.36 US gal/h with
full mixture. A recorder showed 4–5 at similar RPM and manifold
pressure. The separate fleet comparison in the source repository's `docs/sr20g6/recorded-1.38.md`
gave 4.58 at 1,600 RPM. Neither source records mixture. The difference
grew above idle. Retain the measured idle behaviour and the POH schedule
on the governor.

The [engine deck](../../crates/sr20g6-core/src/power.rs) estimates the
fresh charge from manifold pressure, speed and inlet temperature. It
subtracts the gas left in the clearance volume at ambient pressure,
assuming equal temperatures for a first approximation. The compression
ratio of 8.9 comes from the [IO-390-C manual, Fig. C-3](https://www.lycoming.com/sites/default/files/attachments/IOM-IO-390-C%2520Series%2520-%25201-31-17.pdf#page=79).
Use absolute pressures in inches of mercury and outside temperature in
kelvin. Let F be the existing sea-level best-economy estimate at
28.92 inHg and 2,700 RPM on a standard day.

```text
fresh = max(0, MAP − ambient / 8.9)
flow  = F × RPM / 2700 × fresh / (28.92 − 29.92 / 8.9)
        × 288.15 / temperature × mixture strength × fuel gain
```

The correction fades in over 1,000–1,150 RPM, 7.2–10 inHg and
62–76% mixture travel. A direct crossfade of two moving targets made
demand fall from about 7.16 to 6.76 gal/h at fixed 14 inHg as speed
increased from 2,250 to 2,400 RPM in the full-rich Caldwell example.
Instead interpolate between fixed points. Start with the charge estimate
at 1,800 RPM and join the existing fuel curve at 2,250–2,400 RPM,
using the same mixture ramp to select the join speed. Cap the low
estimate at the join value where manifold pressure is very low.
The extra feedback fades out over 2,250–2,400 RPM as the POH
deck takes over. The dimensions are independent linear ramps. The
extra term drops out when stopped, cranking, without fuel pressure
or subject to a modeled power loss. An external change still
releases the map. No change to the
power target, propeller linkage, throttle, cylinder temperature,
fuel tanks or gauge readings is commanded by this calculation.

### Fuel map limit in 1.38K

In J, a single limit of twice the original brake specific fuel
consumption (BSFC) clipped the full-rich flow before it clipped the
leaner settings. At 10.5 inHg in a stabilized descent, pulling back
the mixture lever from full rich to 90% increased fuel delivery by
about 0.19 US gal/h. The simulated engine produces more shaft power
near best power. It needs less BSFC correction for a given flow.

K leaves the air-charge estimate in place. The
[fuel map](../../plugins/sr20g6-field/src/engine/adjust.rs) can
use a higher correction limit while shaft power is low and RPM
is high. Clamp each of the following fractions between zero and one.
Use the existing off-governor feedback weight for W.

```text
s = (RPM − 1800) / 450
p = (12 − MAP) / 2
maximum BSFC scale = 2 + W × s × (2 − s) × p
```

The slope with RPM goes to zero at 2,250 RPM as the ordinary
governor transition begins. The extra allowance cannot exceed one.
It vanishes at and below 1,800 RPM, at and above 12 inHg, outside
the low-speed fuel calculation or during single-magneto operation.
The limit on the learned correction falls immediately on a power
advance. The scale also keeps all four written coefficients below
the simulator input check of 0.000001. The original feedback time
constant of 0.3 s applies inside those limits.

This approximation omits volumetric efficiency variation, residual
gas temperature and detailed fuel-servo dynamics. It uses the same
law in flight and on the ground. Compare tank loss to integrated
engine flow as well as the gauge. A reduced flow error on the ground
must survive the power changes, approaches and cruise tests.

## Ground manifold pressure and fuel flow in 1.39

The [ground model](../../crates/sr20g6-core/src/power/ground.rs)
uses RPM, lever, ground speed, oil temperature, pressure altitude
and ambient temperature. It scales the manifold reference and
meters fresh charge from the resulting pressure. The additional
scale releases by 57% lever, 2,100 RPM or 21 m/s and is zero
in flight. The warm-day correction remains independent.
`ground_map_weight` and `ground_map_scale` describe the accepted
adjustment. `map_scale` includes the warm-day term as well.

At a healthy part-load point on the ground, the fuel coefficient
limit can rise to 2.6 times its base, subject to the per-coefficient
limit above. Take the maximum of the ground and descent allowances.
The new allowance is absent at closed idle and on a single
magneto. A normal left magneto check retains the same underlying
part-load metering as the right. See the [measurement results](../../docs/sr20g6/ground-1.39.md#live-ground-rerun-on-139-al).

## Startup and handover in 1.38

Through V, the 1.38 trials retain the 1.37G strut response. On G the initial
two-second window missed simultaneous resets of the propeller and
throttle flags at 2.047, 2.048, 2.078 and 2.187 s. The 2.25 s window
through H missed [a reset at 2.670 s](../../docs/sr20g6/results-1.38.md#startup-exception-before-the-second-group).

The [linkage](../../plugins/sr20g6-field/src/engine/adjust.rs) allows
one immediate retry. It must already own both flags and find both
clear together. The engine must have run continuously, with ground
contact and speed below 0.25 m/s at every linkage update. The original
2.25 s window applies with the lever advanced. A start with the lever
held at idle (within 1% of closed) allows up to six simulated seconds
after a [3.232 s loss on H](../../docs/sr20g6/results-1.38.md#replaying-the-parked-reset).
Crossing the idle boundary, moving the lever by more than 1% of travel,
moving the airplane, stopping the engine or deliberately handing back
control closes the window. Returning to idle cannot reopen it.
The model samples blade angle and RPM again and verifies both flags
before logging recovery. A partial loss, a second loss or an occupied
override requires two seconds with both flags free. The
[host cases](tests/headless_engine.py) exercise both paths.

Run `python -B tools/sr20g6/startup_review.py` with the closed session
directories for one aircraft and plugin build. The reader checks
the recorded hashes, loaded path, shutdown and restoration. A resumed
governor still counts as an interruption. A group with no observed
paired reset cannot demonstrate recovery. For frame timing only, use
the [read-only observer](tests/startup_probe.cpp) on an instrumented
copy. Never ship that observer with the ordinary aircraft.

Run [handover_card.py](handover_card.py) in a separate trial with `--flaps 0` and `--flaps 50`. The test holds level flight with a feedback pilot, turns off the Field model for 25 simulator seconds and reenables it for 15. Check the throttle and propeller flags, electrical and indicated-airspeed ownership, flap coefficients and return to governed power in `handover.json`. On 1.38 it also checks that the custom standby device yields to the underlying instrument. This tests the Field enable switch while the plugin remains loaded. The compiled host separately tests competing writes and the shutdown path.

## Climb installation loss in the 1.38V trial

The original 1.35 loss applies through 1.38T. On 1.37G the
standard-day climb indication exceeded its interpolated target on
27 of 28 flights. Fitting the actual height over time gave the same
count. The additional V trial tests a small residual loss at higher
advance ratios. It keeps the existing engine, governor, gear,
propeller diameter, wing and flap coefficients.

Calculate advance ratio J from true speed divided by propeller
turns per second and diameter. Use S for the clamped cubic
smoothstep. With the ordinary settings the two fractions are

* L = 0.17 × (1 − S((J − 0.302) / 0.193)).
* R = 0.015 × (1 − S((J − 0.65) / 0.10)).

Use L while L ≥ 2R. Otherwise use R + L²/(4R). This joins the
takeoff curve with the same value and slope. The R = 0 case always
uses the first branch. A reduced diagnostic setting for the static
loss scales R down in proportion, so zero still turns off both
terms. Increasing the static loss leaves R capped at 0.015.

The fraction is unchanged through J = 0.44. At 0.495 to 0.65 it
is 0.015. From 0.75 it is zero. Positive propeller thrust receives
one correction. Negative thrust, including windmilling drag, is
unchanged. The existing tail model still uses thrust after this
correction and can therefore change the pitch response. The
calculation has no mass, altitude, flap, field, time or pilot input.
It is a simulator fit. It does not identify the underlying source
of the climb difference.

[climb_motion.py](climb_motion.py) takes all 31 climb `trial.json`
files from one build. On the G reference it also computes the
first-order change in climb for the five original fit points and
the rest of the matrix. [installation_trace.py](installation_trace.py)
uses the recorded thrust, RPM and true speed in takeoffs and power
changes to predict both curves independently. Compare one aircraft
at a time. It reports the mean and largest absolute error in
percentage points of thrust. The time offsets between web readings
can affect those errors. The normal runway and handling checks
remain necessary.

## Slow extension in 1.38Y

A heavy Newark departure on 1.38K recorded the right main on the
pavement again for two frames. During these frames tire deflection
increased while the leg extended. The relaxed extension speed continued
to fall. The 1.37G term used that falling speed to limit how much of
the added tire travel it could account for.

Y keeps the speed history, tire history, spring, 0.04 m/s rebound
knee, time constant and 2× bound from G. The difference concerns
the travel limit during slow extension. Let τ = 771/3131.84 s,
s be the current positive extension speed and p the previous
relaxed tire deflection. With current tire deflection x, use

* b = τ × max(s, 0.04)
* Added coefficient ratio = max(0, min(x, b) − p) / b

The same b now limits and normalizes the travel term. Below the
knee b stays at 9.85 mm. G used a shrinking limit down to τ times
the relaxed speed, with the same denominator. At and above the
knee both expressions agree. The damper still multiplies the
coefficient by actual speed. It cannot sustain a damping force
at zero speed. There is no change to compression or to the control
of the nose leg.

[Rebound replay](rebound_replay.py) compares G, Y, Z and U on recorded
wheel motion with a one-frame delay. It also checks the takeoff
counter against the wheel trace and separates approach repositions.
The data start only a few frames before the first departure. Compare
the two initial speed histories and retain the observed returns even
when the replay predicts no load. The result is a model sensitivity
check. No measured SR20 main gear damping curve was available.

## Rebound rate history in 1.38Z

Y changed the travel term. Two additional heavy Newark takeoffs
exposed a remaining problem on slowing extension. On one flight
both mains were unloaded for two frames. During that time, right
tire deflection dropped to 8.04 mm and the rate of extension fell
to 24.44 mm/s. On the next frame, tire deflection rose above 9 mm
and right-wheel force reached 26.82 N. A travel correction computed
from this increase cannot change the force on that frame.

Z retains Y’s travel term and uses the existing rate and travel
histories. The rate excess is bounded by the amount the leg has
slowed and by the amount of relaxed travel still available. With
the updated relaxed extension speed h, the updated relaxed tire
deflection p, the capped speed u = min(s, 0.04) and the same τ as
before, the new calculation is

* Rate excess = max(0, h − max(u, p/τ)).
* Coefficient ratio = min(2, (h + rate excess)/u + Y’s travel term).

This calculation only runs for positive extension speed at positive
deflection. The excess is zero at steady extension, above the knee
and when relaxed compression exceeds τ × h. The original compression
curve and the 2× cap stay in force. Each leg responds independently.
There is no weight, airport, rotation, contact flag or time since
departure input. X-Plane still determines contact and force.

Use [runway_repeat.py](runway_repeat.py) with `--reference` followed
by all session directories for K or V, `--candidate` followed by all
session directories for Z, and `--out` with a new JSON path. The
reader checks the monitor, build, aircraft, initial state, starts,
wheel counts, flight requests and test pilots. It reports 58 normal
cases and five accelerated screens separately. The signed differences
are candidate minus reference. An earlier rejection stays in the
record even when the later build passes.

## Recovery time on each main in 1.38U

In the third standard-temperature 3,150 lb Newark 11 departure
on Z, the right leg continued to extend while its tire deflection
grew again. X-Plane restored support three times. Each frame used
the coefficient set during the previous callback. Z updated both
of its histories using the baseline time constant, including while
the applied damping coefficient was substantially higher.

U uses the previously verified coefficient of each leg when
relaxing the two histories on that leg. For positive deflection
and extension speed let `r` be this coefficient divided by the
native value. In the two exponential decays only, use

`τᵢ = (771 / 3131.84) × clamp(r, 1, 2)`

This gives 0.246 to 0.492 seconds. Use the original time constant
for all travel limits and for converting deflection to speed.
This preserves the original 40 mm/s knee. The two histories still
reset when the tire has no deflection or the leg stops extending.
A reduced compression coefficient cannot shorten the first time
step after reversal. The damper still releases both legs on loss
of control. The input is the coefficient that acted during the
elapsed interval, read back from X-Plane and checked against the
previous write. It contains no information about the next frame.

This is a simulator damping hypothesis. The replay keeps measured
motion fixed. The next flight may produce different motion. Use
`--rebound-u` together with `--extended-loss` and the actual plugin
hash for the build comparison. The compiled contract uses U by
default. Use `--rebound-z`, `--rebound-y` or `--prior-rebound`
for the archived Z, Y or V binary. Each checks the coefficient
on both legs at 0.10 s and 0.40 s after a change in rate.
