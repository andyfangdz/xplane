# Cabin details

`cabin_details.py` adds one small object, `objects/SR20_cabin.obj`, with its
own 1024 × 512 color and normal textures. All meshes, lettering and grain are
made in code. The object takes the placement and lighting rows of the donor's
interior in `SR20_G6.acf`. It sits outside the cockpit object, so it cannot
take a click from a control. The module also takes the oxygen switch out of
the donor's objects.

Run it after `caps.py`. It refuses a second conversion, linked files and an
aircraft without the converted avionics and CAPS.

## Fire extinguisher

* **Place.** The [SR20 POH](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf)
  puts it forward and outboard in the pilot's footwell, as the placard in the
  cabin says. AMM 26-20 shows it lying along the left sidewall forward of the
  drink holder, valve aft, in a quick-release bracket.
* **Size.** The AMM gives Halon 1211 and about 40 oz complete. A 1.25 lb unit
  fits that weight, such as the H3R A344T at
  [2 lb 4 oz](https://aircraftspruce.com/catalog/pspages/h3rhalon.php). The
  model uses 10.25 in height and a 2.6 in cylinder, which a search result for
  the maker's brochure gives for that unit. The brochure itself could not be
  opened, and the part Cirrus fits is not confirmed.
* **Clearance in the model.** 10.8 mm to the left rudder pedal at full right
  rudder with the brake down, 40 mm to the seated pilot and 21 mm to the drink
  holder, the nearest part aft of it. The seat is farther away and has no
  travel in the simulator. The door stays more than 50 mm away, closed,
  partly or fully open.
* The label is our own short text. It names no maker.

## Oxygen panel

The SR20 has no built-in oxygen, so the donor's switch on the console is gone:
its lever, the housing around it, the click zone and the eight lamps. A plain
plate, 0.45 mm thick, covers the lettering and the frame lines and leaves the
two screws. The housing shares a draw call with the console, so its
404 triangles are collapsed in place and no index moves.

## Bolster blanks

A plain dark panel fills the bolster from the pitot heat switch to the dimmer
knobs, where the SR22 has its ice protection switches and legends. A narrow
one closes the fourth exterior light position. Both follow the crown of the
bolster and use the brightness of the rockers beside them. They have no night
glow.
