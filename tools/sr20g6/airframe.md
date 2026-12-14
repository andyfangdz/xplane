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

The build generates two aircraft-local airfoils using [X-Plane's lift tables](https://developer.x-plane.com/manuals/airfoil_maker/) for the standard and cuffed NACA 2412 sections. The version 1.11 clean break at 66.35 KCAS suggested reducing maximum lift by about 7.5% at equal weight and load factor, from `1 − (66.35 / 69)²`. The wing fit lowers the peak by 7.5% and advances it by 0.8°. It preserves negative lift, the attached-flow region up to 7°, angles from 30° onward, drag and pitching moment. The cuff retains a higher and later peak than the inboard wing. The native flap lift increment increases from 0.991 to 1.167 to compensate for the higher full-flap break speed. This is a simulator fit to selected measurements. The original airfoils stay in the simulator library.

The [POH, pages 4-23 and 7-66](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=292) describes a wing pressure switch and roughly five knots of warning at full flaps. A single threshold referenced to fuselage angle produced widely different warning margins. The plugin interpolates between 10.5°, 7.5° and 5.4° at the three flap settings. X-Plane still computes stall, annunciation and warning failure. The field model returns the initial value when suspended and stops writing if another plugin changes it. See the [stall measurements](stalls.md) and [flight checks](validation.md).

Pitch and roll use [X-Plane reversible trim](https://developer.x-plane.com/article/types-of-flight-control-trim/), with trim authority expressed as a fraction of travel in each direction. This models the change in spring center described in POH §7. Neutral is the takeoff trim mark. The donor's nominal 10-second trim times and 4-second flap time remain estimates. The ACF conversion leaves joystick settings alone. The separate [VPforce Rhino and TelemFFB profile](forces.md) moves the spring center with trim. Grip forces, breakout and damping still require measurements on the intended hardware.

## Landing gear

The nose gear casters freely and the main gear retains differential brakes. Tire pressures use the midpoints in POH §8, 32.5 psi nose and 62.5 psi main. The uncompressed ACF gear and [exterior at its nominal 100 mm suspension key](geometry.md) both give a **7.26 ft wheelbase and 9.10 ft track** from [AMM 6-00, p. 3](https://www.scribd.com/document/600081303/AMM-RA1). The ACF locates the tops of the struts. The converter accounts for the nose leg's 45° forward rake and the mains' 37° outward splay.

The individual axle stations are estimates. The nose mount sits 40 mm aft of the stock SR22 mount to preserve propeller clearance. This puts the nose axle at FS 73.08 in and the mains at FS 160.20 in. For the 3,150 lb test load at FS 146.12 in, a level static moment balance gives about 509 lb on the nose wheel, or 16.2% of the weight. This calculation excludes suspension movement, thrust and aerodynamic loads. Ground steering and rotation also depend on those effects.

### Rolling resistance

The model retains a rolling coefficient of **0.074**. Both 0.079 trials in `SR20FE_117a` showed main wheel recontact after liftoff. The test excluded them before scoring distance. More resistance lengthens the takeoff roll and shortens the landing roll. The brake limits, blade angles and flight controls remain unchanged.

At 3,150 lb, the three [takeoff trials](takeoff.md) in `SR20FE_113` averaged 1,568 ft against a 1,710 ft reference. The [landing](landing.md) took 821 ft against 857 ft with the simulated toe brakes at 0.13. The earlier `SR20FE_111a/to03` and `to04` runs reached 38.65 m/s after 1,429 and 1,515 ft at coefficients of 0.042 and 0.060. That is about 4.8 ft more per 0.001. From 30.7 m/s down to a stop, `SR20FE_112/la1` and `SR20FE_113/la1` needed 872 and 820 ft at 0.060 and 0.074, about 3.7 ft less per 0.001. The full ground rolls suggest 4.55 and 4.14 ft per 0.001 respectively.

Extrapolating those local slopes by 0.005 predicts a takeoff roll of 1,591–1,592 ft and a landing roll of 800–802 ft. See [flight checks](validation.md) for measured results. Only one landing per earlier build informed this estimate. The two builds differed in flap lift and other details. The fit cannot isolate tire properties from thrust, lift, runway slope or pilot technique. Taxi behavior, maximum braking and unpaved surfaces remain unverified.

## Power and fuel

At 6.5° fine pitch with the brakes held, the warm descending sweep produced 759 rpm at 1.395 and 725 rpm at 1.36. These measurements used oil temperatures of 126–130°F. The 1.17 cold start with 1.36 returned to 764 rpm after 11 seconds at about 77°F. Testing 1.34 gave 752 rpm at 11 seconds and 744 rpm at 30 seconds. Both idle ratios now use **1.34**. Actual speed comes from the engine and propeller models. See the [1.17 verification record](study-1.17.md).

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
