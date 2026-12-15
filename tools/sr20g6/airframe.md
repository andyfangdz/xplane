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

The build generates two aircraft-local airfoils using [X-Plane's lift tables](https://developer.x-plane.com/manuals/airfoil_maker/) for the standard and cuffed NACA 2412 sections. The version 1.11 clean break at 66.35 KCAS suggested reducing maximum lift by about 7.5% at equal weight and load factor, from `1 − (66.35 / 69)²`. The wing fit lowers the peak by 7.5% and advances it by 0.8°. It preserves negative lift, the attached-flow region up to 7°, angles from 30° onward, drag and pitching moment. The cuff retains a higher and later peak than the inboard wing. Flap lift and the stalling angle with flaps are set separately, see [flap lift](#flap-lift). This is a simulator fit to selected measurements. The original airfoils stay in the simulator library.

The [POH, pages 4-23 and 7-66](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=292) describes a wing pressure switch and roughly five knots of warning at full flaps. A single threshold referenced to fuselage angle produced widely different warning margins. The plugin interpolates between 10.5°, 8.8° and 7.8° at the three flap settings. Before 1.26 the last two were 7.5° and 5.4°, because the stronger flaps reached the stall at a lower angle. X-Plane still computes stall, annunciation and warning failure. The field model returns the initial value when suspended and stops writing if another plugin changes it. See the [stall measurements](stalls.md) and [flight checks](validation.md).

Pitch and roll use [X-Plane reversible trim](https://developer.x-plane.com/article/types-of-flight-control-trim/), with trim authority expressed as a fraction of travel in each direction. This models the change in spring center described in POH §7. Neutral is the takeoff trim mark. Electric pitch trim runs stop to stop in **20 s** (AMM 22-10, GFC 700 troubleshooting: 20 ± 3 s each way; the donor had 10 s). The donor's 10-second roll and yaw trim times and 4-second flap extension and retraction times stay: no SR20 document found gives them. Flap travel (0°, 16°, 32°) matches AMM 27-50 flap-travel test. The ACF conversion leaves joystick settings alone. The separate [VPforce Rhino and TelemFFB profile](forces.md) moves the spring center with trim. Grip forces, breakout and damping still require measurements on the intended hardware.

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

**Flaps up on a go-around.** The FAA report also gives the aircraft it calls C, which matches the paper's SR20, 10° nose up in 10 s after take-off power and full flaps to none in one movement, with the control left alone. **The model does not do this.** From 80 KIAS and 33% power it lowers the nose 12.6° in 10 s and is sinking 3,100 fpm by then (`SR20FE_FR3/06-go`). 1.26 did worse, 16.3° down and 3,800 fpm (`SR20FE_FR5/06-go-126`), so the fault is older than this change.

`maneuvers.py go` can move the power and the flaps separately (installed 1.27, `SR20FE_I127`):

| From full flaps, 80 KIAS and 33% power, stick still | Nose after 5 s | After 10 s | Vertical speed after 10 s |
| --- | ---: | ---: | ---: |
| Full power, flaps to none | −4.2° | −12.6° | −3,100 fpm |
| Full power, flaps left at full | +5.1° | +10.2° | +1,110 fpm |
| Power left alone, flaps to none | −7.6° | −18.7° | −4,170 fpm |
| Full power, flaps to 50%, the handbook's first step | +5.4° | +10.9° | +930 fpm |

Power alone raises the nose about as much as the real aircraft's whole go-around does. Taking all the flaps up outweighs it, because it removes the nose-up moment that the first notch brought. Going from full to 50% hardly matters, so the go-around as the handbook has it, full power and flaps to 50% first, climbs away normally. Nobody has published the split for the real aircraft, so which of the two is wrong is not known. The card's approach is also shallower than the report's 3° path, 257 fpm against about 420, so the real test added more power. The [handoff](../../docs/sr20g6/handoff.md#1-go-around-the-nose-drops-when-all-the-flaps-come-up-at-once) has the next steps. Until this is settled, hold the nose up by hand when the last 50% comes up.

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

The individual axle stations are estimates. The nose mount sits 40 mm aft of the stock SR22 mount to preserve propeller clearance. This puts the nose axle at FS 73.08 in and the mains at FS 160.20 in. For the 3,150 lb test load at FS 146.12 in, a level static moment balance gives about 509 lb on the nose wheel, or 16.2% of the weight. This calculation excludes suspension movement, thrust and aerodynamic loads. Ground steering and rotation also depend on those effects.

### Rolling resistance, propeller installation loss and brakes (1.24)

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

The native fuel-injected engine is set to four cylinders, 215 hp and 2,700 rpm redline. The 725 rpm warm idle target uses the midpoint of the POH 4-14 range. [Plane Maker](https://developer.x-plane.com/manuals/planemaker/) uses the idle RPM field as a combustion threshold. Actual idle depends on the idle adjustment ratios, propeller load and engine state. The POH 7-32 single-lever targets are 2,500 rpm through cruise and 2,700 rpm at full power, subject to pitch-stop limits. The plugin reaches full throttle at an estimated 87.5% of lever travel. The remaining stroke raises the governor target to 2,700 rpm. The ACF retains the donor's 2,000/2,500/2,700 rpm governor values as a fallback. An earlier test with identical 2,500 rpm idle and open endpoints left effective throttle stuck at 0.50 while the indicated lever moved.

The three-blade metal Hartzell HC-E3YR-1RF/F7392S-1 model uses a 37-inch radius. The TCDS specifies 13.4° and 30° pitch stops at the [30-inch blade station](https://intaerotechamt.com/Props/159.pdf#page=826). The ACF and [visual model](geometry.md) use effective simulator limits of **6.5° to 23.1°**, preserving the 16.6° travel. With the donor blade twist, a 10.364° fine stop yielded 2,394 rpm at full static power. The stationary sweep in `static.py` reached 2,700 rpm with the governor holding about 6.8° at a 6° stop. The selected 6.5° allows a small margin. Design speed scales with diameter by 74/78 to preserve the design advance ratio. Blade section shape, twist and pitch reference remain estimates.

The [Plane Maker fuel model](https://developer.x-plane.com/manuals/planemaker/) uses brake specific fuel consumption (BSFC) in lb/hp·h. Initial estimates come from [POH cruise](poh/cruise.csv) at ISA using `6 × GPH / (215 × power fraction)`.

* Half power at 2,000 ft uses 9.0 GPH. At 12,000 ft the 47% and 52% cells interpolate to 8.26 GPH at 50%.
* The 2,000 ft, 90% best-power cell at 15.8 GPH supplies an estimated 0.4899 lb/hp·h for both full-power coefficients. The initial enrichment factor of 1.1392 maps this to the [20 GPH sea-level target](poh/max_power.csv) at rated power.

Two leaned cruise probes at the published fuel flows gave 60.24% and 63.46% power against interpolated targets of 63.08% and 66.06%. The ACF scales all four BSFC estimates by 0.954 to address the shortfall.

Early full-rich climb probes measured 14.86 GPH near 1,900 ft and 13.19 GPH near 8,000 ft. Raising the native enrichment factor to 1.46 also reduced shaft power and made the fuel error worse. The installed model retains 1.1392. Above 62% mixture travel the plugin's fuel map in [`engine/adjust.rs`](../../plugins/sr20g6-field/src/engine/adjust.rs) adds enrichment. With `r = (mixture − 0.62) / 0.38`, the combined ACF and plugin multiplier on the initial BSFC estimates is `0.954 + 0.046 × r + k × r²`. The coefficient k is 0.30 below 2,000 ft and 0.235 above 8,000 ft, interpolated between those altitudes. Full-rich delivery thus retains the earlier 1.30 to 1.235 multiplier. X-Plane computes the resulting flow, thrust and motion. The plugin releases its coefficient changes at engine stop, pause, replay, disable and unload. It stops applying the fit if another plugin changes the coefficients.

At 4,005 ft and 2,701 rpm the stock 29.92 inHg maximum pressure setting yielded 26.08 inHg at full throttle. A diagnostic sweep produced 25.23 inHg with the setting at 28.94. The model uses 28.92 based on the POH target of 25.2 inHg. This is a simulator parameter for the pressure curve. The separate gauge markings remain as published. At the same throttle and mixture the parameter alone had little effect on measured shaft power. Matching the instrument indication does not validate engine torque.

The fuselage drag coefficient is 0.103. Earlier level-flight trials at 6,000 ft and 2,600 lb used 0.05 and 0.10, then 0.095 before the leaned power correction. This is an empirical estimate for X-Plane's fuselage model. See the [flight results](validation.md) for the tested configurations.

The 23 psi electric boost setting follows POH 7-40. The donor's 18 psi mechanical nominal lies inside the [IO-390 injector inlet range](https://www.easa.europa.eu/en/downloads/21316/en#page=9). The model uses 75 psi nominal oil pressure, 235°F oil temperature limit and 465°F cylinder head limit. The stock 100/70 A alternators and two batteries remain. The shared battery capacity and regulator settings approximate the independently rated batteries and buses in POH 7-46. TKS capacity is zero.
