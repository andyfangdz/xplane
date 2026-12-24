# Airframe and cabin geometry

This is a local X-Plane conversion for simulation. `geometry.py` reads the staged
`objects/SR22_exterior.obj` and its stock paint. It checks both SHA-256 hashes
before applying the draw ranges and UV coordinates for this export. Keep the
generated aircraft private. The source tree contains no Laminar geometry.

## Seat references

X-Plane places a VR seat at a preset head position relative to the default CG
unless the aircraft supplies a fixed reference. The conversion moves the CG
aft from 0.0500 to 0.18167 ft and retains the cabin object mounts. Leaving
the old VR coordinates relative to the new CG therefore moves every seat
40.13 mm aft inside the cabin.

The package writes `REF_POINT_ACF 0.000000 0.015240` using the donor's
vertical and longitudinal CG in meters, as described in the
[X-Plane 12 VR configuration specification](https://developer.x-plane.com/article/aircraft-vr-configuration-_vrconfig-txt-file-format-specification/).
This keeps all four teleport boxes and head positions anchored to the cabin.
The builder also removes commas between numeric fields in the box definitions.
`tests/test_seats.py` checks the positions, orientations and object mounts.
These checks cannot establish headset comfort or physical controller reach.

## Checking what a click reaches

`tests/test_click_rays.py` casts rays from the desktop pilot viewpoint and
the first VR seat. The test reads the built cockpit object, follows nested
rotations, translations and visibility for this donor, and checks the closest
active triangle on the ray. Following the
[OBJ8 manipulator specification](https://developer.x-plane.com/article/obj8-file-format-specification/),
an `ATTR_manip_none` surface lets the ray pass through. An
`ATTR_manip_noop` surface blocks a control behind it. The test includes
invisible click surfaces and checks both triangle orientations.

The 27 combinations put the stick at center and both limits on each axis,
and the throttle at idle, 55% and full. For each combination the test covers
47 breaker centers, the three cabin light positions, fuel release, alternate
static, TO/GA and both sets of five trim and disconnect buttons. At the
standby instrument it also checks 16 directions each on the push button and
rotary grip. A ray through the center of the annular grip must hit the button.
That gives 3,466 individual checks. This tests aiming at specific points on
the manipulators. Cursor resolution, wheel direction, visual obstruction by
other objects, and the feel of selecting the controls in VR need separate
checks in the simulator.

## Side yokes in 1.38

Both grips use X-Plane's linked control inputs, including the
[reversible trim center](https://developer.x-plane.com/article/types-of-flight-control-trim/).
The [G6 handbook](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=233)
describes the takeoff index on the sliding tube and the
[roll index on the turning shaft](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=235).
The [SR20 maintenance manual](https://www.scribd.com/document/600081303/AMM-RA1),
figures 27-10-2 and 27-10-3, shows the approximate 45° neutral angle,
the yoke button arrangement and the roll index. The red face button
disconnects the AP. The push-to-talk switch is on the far side of the grip.

| Quantity | Earlier pilot / copilot | 1.38 pilot / copilot |
| --- | ---: | ---: |
| Neutral angle from vertical, inward | 32.5° / 40.8° | 45.0° / 45.0° |
| End-to-end roll rotation | 75° / 60° | 90° / 90° |
| End-to-end fore-aft translation | 64.6 / 64.7 mm | 150 / 150 mm |

The neutral-angle check uses the line from the pivot to the centroid of
the upper grip vertices. The two exported meshes have different local
orientations. The travel estimates are from the
[RealSimGear Cirrus control loader](https://realsimgear.com/blogs/news/realsimgear-launches-cirrus-side-stick-yoke).
They are a secondary source. No particular G6 or physical controller was
measured. These are **animation** changes. Neither the simulator's control
stops nor the physical stick configuration changes.

The two interior objects and the selectable regions share the same keys.
The forward ends of the tubes extend another 65 mm inside the panel to
stay engaged at full aft. The trim scales retain their printed dimensions.
The T.O. midpoint sits against the bolster tab at the simulator's takeoff
trim setting of zero. The scale and cover travel with the handgrip. The
new fine white index turns with the shaft and stays under the fixed scale.

The modeled gap between the forward edge of the cover and the aft edge of
the tab is about 80 mm at center. Figure 27-30-3 gives 68.8 ±12.7 mm
at the rigging neutral, with a separate 12.7 ±2.5 mm offset to the center
of the T.O. range. The animation preserves takeoff alignment at simulator
zero. It does not distinguish a separate mechanical rigging position.

The old invisible grip extended above the trim hat. From some views a
click on the painted button selected the drag surface or another sector.
`grips.py` ends the drag area below the switches and places the four
sectors parallel to the hat. `tests/test_grips.py` verifies the visible
meshes and asks which triangle the cursor reaches first. It checks the
five controls on each grip at five spots apiece, for five roll positions,
three pitch positions and both pilot viewpoints. It separately checks
60 rays into the drag areas. The capsule and rim positions are measured
on this donor. Screen resolution, views outside this set, and actual mouse
or VR input in X-Plane still matter.

## Dimensions

[Cirrus SR20 POH 11934-005 Reissue A, Figure 1-1 and p. 1-7](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=16)
gives the exterior envelope and the standard Hartzell three-blade propeller.
These measurements use model coordinates with neutral flight controls. The
rudder hinge has a fixed cant even at zero deflection.

| Measurement | Donor mesh | Converted mesh | POH |
| --- | ---: | ---: | ---: |
| Spinner tip to rudder trailing edge | 7.935 m | 7.935 m | 26.0 ft (7.925 m) |
| Span including tip lights | 11.488 m | 11.674 m | 38.3 ft |
| Blade swept diameter at low pitch | 78.4 in | 74.0 in | 74.0 in |

The length needs no change. Versions up to 1.39 measured to the tip of the
rudder's static wick, 186 mm behind the trailing edge, and so shortened the
cowl by 196.85 mm. AMM 6-00 gives 7.90 m, and its station diagram puts the
spinner tip at FS 38.3 and the rudder at FS 350.2 (7.92 m).

The gear follows the [Cirrus AMM 12137-002, chapter 6-00, p. 3](https://www.scribd.com/document/600081303/AMM-RA1).
Wheelbase is measured between the nose and main axles with the caster straight.
Track is measured between main wheel centers at the donor's 100 mm suspension
animation key. The spring legs flex laterally as they unload. The wheelbase
is measured at the parked nose strut deflection, 39 mm. The drawn nose leg
swings about its socket, so its axle sits 18 mm farther aft when unloaded and
27 mm farther forward at 100 mm.

| Measurement | Converted mesh | AMM |
| --- | ---: | ---: |
| Wheelbase | 2.212848 m | 7.26 ft |
| Main wheel track | 2.773680 m | 9.10 ft |

The dimensional changes are modeled fits. The POH does not specify the cowl
sections or propeller blade planform. For proportion checks see the side views
of [2019 G6 N128WC, p. 6](https://aircraftdealer.com/dealers/l/lonemountainaircraft/86512/N128WC-Spec-Sheet.pdf#page=6).
The donor's two inlet openings and lower-cowl exhaust outlets remain, consistent
with [the POH systems description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=263).
There is no new under-cowl engine mesh.

## How it moves

- The cowl, spinner and nose strut root keep the donor's shape. The ACF
  propeller sits at the drawn blade sockets.
- The donor's landing light in the cowl chin is removed with its recess, frame
  plate and screws. AMM 33-00 lists landing lights at the wing tips only.
  A new skin closes the hole from the edge of the frame, on the same UV chart.
  The right front strobe has the same 25,000 cd as the other three.
- Each outer wing gains 92.93 mm beyond its aileron. The visual tip
  extension follows the [flight model](airframe.md) at 5.5°. Quarter-chord
  cuts on the retained contours give approximately 5.28° inboard and 5.58°
  outboard. The hinge locations follow those local contours. Navigation, strobe and landing light origins follow their housings.
  Normals use the inverse transpose of the local deformation.
- The blade roots stay fixed inside 190 mm radius. The rest of each blade
  contracts linearly to 939.8 mm radius. The donor's square ends are rounded
  over the last 7 cm, after photographs of 2019 aircraft. The three high-detail blades pitch
  about separate axes using `sim/flightmodel2/engines/prop_pitch_deg[0]`.
  The simulator's effective aerodynamic stops are 6.5° and 23.1°. The
  animation reads those endpoints directly from the airframe settings.
  Each blade starts at its mesh fine-pitch orientation, rotates linearly by
  16.6° through the interval and holds at either end. That travel matches
  the 13.4° to 30° mechanical range in [FAA TCDS A00009CH, §I, item 4](https://takeflightsandiego.com/assets/documents/Cirrus%20TCDS%20All%20Models.pdf#page=2).
  The simulated pitch datum reflects the X-Plane aerodynamic calibration.
  The donor blade shape and socket centers approximate the metal Hartzell.
- Main flap skin rotation now follows actual flap degrees one-for-one up to
  32°. The six hinge straps turn with it about their own bolts and end at 32°
  as well. The donor stopped them at 15° to 20°, short of the flap. Their upper
  ends stay seated in the flap, between 17 and 74 mm below its upper skin at full flap.
- The wheel centers derive from the physical ACF leg lengths, angles and
  mounts. Subtract the exterior attachment offset to obtain OBJ coordinates.
  Preserve the stock upper leg sockets and redirect the lower ends toward
  their new axles. Relative to the donor mesh, each main wheel moves 48.7 mm
  aft and about 7.8 mm inboard, which stands the leg upright as the AMM draws
  it. The nose wheel moves 58.5 mm forward. The nose leg stretches along its
  length for that, outside the cowl. The fairings keep their shape and move
  with the wheels, their pivots and the landing gear attributes.
- Two raised SR20 G6 emblems and paint over the former TKS cap footprints
  conform to the existing skin. The TKS filler draw call is removed. The stock
  registration and paint remain. Alternate SR22 liveries are excluded.

## Parked inspection

Park the simulated aircraft, turn the ignition off, wait for the propeller
to stop and leave X-Plane unpaused. A successful inspection click opens
**Walkaround** with the result. Use a movable 3-D cockpit viewpoint with
cockpit interaction enabled. Some outside camera modes do not support
cockpit clicks. In those views the same checks are available in the
Walkaround window.

| Where to click | Result in Walkaround |
| --- | --- |
| Oil door on the upper right cowling | Read the oil quantity. Click again to reseat the dipstick. |
| Underside of either wing, just outboard of the main gear | Check the corresponding collector sample. |
| About 0.6 m farther outboard under the same wing | Check the wing tank sample. |
| Lower cowling just left of center ahead of the firewall | Start the three-second gascolator sample. |
| Left pitot probe, from below or from the side | Inspect air data, stall sensor, tire and brake failure indications. |

The donor carries a painted access door on the left. The G6 has its oil
access on the upper right, as described in
[POH 7-36](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=262)
and [8-15](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=337).
`inspection.py` exchanges two small patches of the existing paint by
projecting each onto the cowl skin on the opposite side. The
door outline and latches remain painted details. The window shows the
dipstick state and oil reading.

[POH 4-7 and 4-8](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=137)
identify the two underside drains per wing and the left pitot probe.
[Figure 7-8](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=267)
and [8-17](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=339)
identify the five sample sources. The drain click areas are approximate
simulator controls. The handbook does not give exact valve coordinates.
There are no new holes in the wing or cowling.

Following [Laminar's manipulator documentation](https://developer.x-plane.com/article/manipulators/),
the invisible click surfaces belong to the cockpit object, which shares the
exterior object's origin. They are hidden when the plugin's parked signal is
off. The dedicated `sr20g6/field/check_*` commands open the window. The
original sample and dipstick commands preserve window visibility.

## Breaker panel

The donor console models a four-strip breaker panel with SR22 legends
and fixed caps on the left side of the centre console.
`tools/sr20g6/breaker_panel.py` makes it the SR20's while converting:

* **Positions.** The 47 breakers and their column and row come from the
  electrical model's table (`crates/sr20g6-core/src/elec/mod.rs`), the
  AMM panel order. The tool measures the donor's 47 cap buttons, maps
  each to its legend cell through the atlas, and fits one straight line
  per strip (the four strips are not exactly parallel; residuals under
  0.3 mm). Pitch along a strip is about 16 mm.
* **Caps.** Every donor cap triangle in the console batch is collapsed
  to a point. One donor cap (button, stem and nut, at the old A/C COMPR
  position) is copied to each SR20 position. Button and stem move about
  6 mm out along the cap axis with `sr20g6/field/cb_<key>_open`; the nut
  stays. Numbers are written in fixed notation.
* **Legends.** In `int1.png` every legend cell is replaced by a blank
  cell of the same shade from the donor strip, then lettered from the
  same table in Arial Bold at the donor's size and grey. The lit and
  normal maps carry nothing there and are unchanged.
* **Clicks.** The cockpit object (the one the ACF flags for clicks) gets
  one invisible 13 mm square per cap, 2 mm in front of it, running
  `sr20g6/field/cb_<key>`. `cockpit_audit.py` lists them.

`tests/test_breaker_panel.py` checks the layout, the console edit
(animation per breaker, table counts, no exponent numbers) and the click
targets against the stock SR22. `breaker_card.py` and `breaker_shot.py`
pull breakers in the simulator and picture the panel.

## Checks and remaining differences

Set `SR20_STOCK_ACF` to the stock ACF path and run
`python -m unittest discover -s tools/sr20g6/tests -p test_geometry.py -v`.
Run the same command with `test_inspection.py` to check the hatch projection,
both paint patches, object tables and the eight inspection click surfaces.
These tests do not verify live mouse or VR picking.
The optional installed-aircraft test operates on a temporary copy. It checks
the draw bounds and counts, both spinner positions, the blade radii, span,
wheelbase and nominal track. A separating-plane check requires more than
20 mm clearance across the blade pitch range and caster angles up to 90°
at 17 nose strut deflections from 0 to 150 mm. These are mesh
tests. Verify prop disc transitions, tire contact, panel visibility, emblem
shading and control motion in the simulator.

In the parked 1.13 trial at 2,552 lb, with the earlier wheel stations, X-Plane reported 2.212848 m
uncompressed wheelbase and 2.773680 m track. The nose tire deflected
39 mm and the main tires 58 and 57 mm. All three wheels made contact.
The original wing and tail contours, leading-edge finish, secondary linkage
motion and fine hardware details remain approximations.

### Parked height estimate

This estimate belongs to the 1.13 trial, with the main axle at FS 160.20.
With the axle at FS 156.0 the nose wheel carries less, so the tail should sit
roughly 2 cm lower. Repeat the parked sample before quoting a new figure.

The highest point is **2.707 m (8.88 ft)** above the mean main-wheel contact
level, about 6 mm below the POH's 8.9 ft figure. This is an estimate based on
the stationary KCDW runway 22 sample in `SR20FE_113/park/parked.json`.
The simulator recorded a pitch of −1.028821° and three loaded tires.

With the rudder centered, the highest projected exterior vertex is on the
rudder, at OBJ coordinates Y 2.633521 m and Z 4.634366 m. That includes
the fixed 20.691799° hinge cant. Apply the exterior attachment offsets,
then pitch the airframe. The tip sits 1.522786 m above the model origin.
For each wheel, project the uncompressed axle from the ACF leg geometry,
subtract the tire radius and add the recorded vertical deflection.

The nose contact gives 2.694 m. A plane through all three contacts extended
back to the tail gives 2.734 m. This spread exceeds the nominal 6 mm
difference. The trace lacks runway grade under the tail and fuselage roll.
The estimate assumes zero roll and cannot establish millimeter accuracy
or directly measure ground clearance beneath the rudder.

Run `python -m doctest tools/sr20g6/geometry.md` to reproduce the arithmetic.
The ACF inputs are in feet, with positive Z aft. The mesh coordinates and
logged deflections are in meters.

```pycon
>>> from math import cos, radians, sin
>>> pitch = radians(-1.0288211)
>>> def project(y, z):
...     return y*cos(pitch) - z*sin(pitch), z*cos(pitch) + y*sin(pitch)
>>> tip, tail_z = project(2.633521 - 1.2, 4.634366 + 0.35)
>>> def contact(y, z, length, rake, forward, radius, compression):
...     axle_y = y - length*cos(radians(rake))
...     axle_z = z - forward*length*sin(radians(rake))
...     h, station = project(0.3048*axle_y, 0.3048*axle_z)
...     return h - 0.3048*radius + compression, station
>>> nose, nose_z = contact(-0.96, -3.215222932, 3.28083992, 45, 1, 0.59, 0.03871581)
>>> main, main_z = contact(-0.93, 1.724872912, 3.2, 37, 0, 0.62, (0.05761181+0.05734357)/2)
>>> plane = main + (tail_z-main_z)*(main-nose)/(main_z-nose_z)
>>> [round(tip-level, 3) for level in (main, nose, plane)]
[2.707, 2.694, 2.734]
>>> round((tip-main)/0.3048, 2)
8.88

```
