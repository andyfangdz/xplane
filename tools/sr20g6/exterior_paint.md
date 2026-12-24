# Exterior paint

`exterior_paint.py` runs after every other converter. It edits the staged
`objects/ext.png` and `objects/ext_NML.png` and the skin in
`objects/SR22_exterior.obj`. It checks the SHA-256 of both pictures first and
refuses a second run. The script holds atlas coordinates and sizes. All paint
comes from neighbouring texels of the staged picture, so keep the result private.

## What changes

| Area | Donor | SR20 G6 |
| --- | --- | --- |
| Leading edges of wing, stabilizer, elevator horns and fin | Porous metal de-icing panels, in paint only | Paint of the adjoining skin |
| Stall strips | One per wing, 0.72 to 1.23 m from the centerline | Two per wing, 0.93 to 1.39 m and 3.23 to 3.32 m |
| Chin | Landing lamp behind a framed opening | Plain paint. `geometry.py` closes the opening |
| Forward cowl ducts | One on each side, ahead of the vent | Closed and painted |

The aft duct on the right cowl stays. The maintenance manual describes one
NACA vent for cabin air on the lower right cowl (chapter 21), and photographs
of 2019 aircraft show one there and none on the left.

The manual places the landing lights in the wing tips (33-40) and the stall
strips along the inboard leading edge of the wing cuffs (57-20). It gives no
dimensions for the strips. Their ends come from two photographs, fitted to
known points on the model. The outer strip ends at the cuff notch. The inner
one may be up to 0.1 m off at its outboard end. Its section, 20 mm high and
8 mm proud, follows the donor's strip.

## How the paint continues

`ext_NML.png` holds the normal in red and green, metalness in blue and gloss
in alpha. All four follow the colour. Each panel takes the mirror image of the
skin next to it, with the vertical normal turned to match. The donor bakes a
darker tone into the lower surfaces, so the tone follows the surface normal
round the edge and the two sides meet without a step. The cowl patches copy
paint with similar wear and spread the difference at their rim across the
patch. New paint also extends 24 texels past the edge of each chart for
filtering and mipmaps, up to the margin of the next chart.

`tests/test_exterior_paint.py` finds every triangle that shows a changed texel
and checks that it belongs to one of the areas above. It needs `SR20_STOCK_ACF`.
Reflections, the closed ducts and the strips in low light need a look in the
simulator.