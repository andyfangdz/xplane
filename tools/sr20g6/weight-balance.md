# SR20 G6 weight and balance

For simulation only. The reference is the [Perspective+ Pilot’s Guide,
190-02183-03 Rev A, §5.9](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=284),
including the [calculation and entry rules](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=285)
and [alert conditions](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=287).
The display uses the legacy X1000 ProFont, group outlines and softkey style
of this aircraft. The data and controls are specific to the SR20 G6.

## Open and use the calculator

On the MFD press **ENGINE → FUEL-W&B → W&B**. To skip fuel entry, use
**Plugins → SR20 G6 → Show or hide MFD weight and balance** from the
map or ENGINE page. That action is also available as
`sr20g6/field/weight_balance`. In 1.39 confirmation returns to NAV from
ENGINE. Canceling returns to the previous page.

1. Push the FMS knob to turn on the cursor. On the center console, select
   **FMS** before using the keypad. Radio and transponder modes retain their
   normal key assignments.
2. The first field is Taxi Fuel. The outer ring advances to Fuel Reserves,
   Pilot, Copilot, Pass M, Pass L, Pass R and Baggage, then wraps to Taxi Fuel.
3. Turn the inner ring or type whole pounds on the keypad. Taxi fuel and
   reserves also show the volume to the nearest tenth of a US gallon.
   For example, enter 63 for 10.5 gal of reserves. **ENT** accepts the weight
   and advances to the next field. **CLR** restores the previous value.
   Moving the outer ring or leaving the cursor discards any unfinished edit.
   Push the knob to exit the cursor.
4. Select **GRAPH → ZOOM** for a larger graph and the plotted
   weights and stations to the nearest pound and hundredth of an inch.
   **ZOOM** toggles the view and **BACK** returns to the calculator.
   **FUEL** reopens fuel entry.
5. Select **CONFIRM** to keep the plan in this aircraft session. **UNDO**
   leaves the page without saving the staged plan. Use X-Plane’s weight and
   balance menu to change actual occupants, baggage or tank quantities.

The installed aircraft exposes one combined weight for each seating row.
On import the calculator places the first 220 lb or less in the pilot or
left rear seat. It divides heavier rows between the outer seats and uses
the middle rear position for a rear row above 440 lb. These are inferred
seat assignments. All seats in each row have the same arm, so the split
preserves mass and moment. Verify the entries against your intended load.
A change to X-Plane’s station weights refreshes the import on the next
opening. Confirmed entries are local to the loaded aircraft. A fuel edit is confirmed
only after the initial, used and per-engine fuel registers read back correctly.
A rejected edit remains open for correction or cancellation. During a
flow-indication failure, W&B retains initial loading and omits current and
forecast quantities. An unconfirmed fuel proposal is discarded. Reserves
start at zero until set by the pilot.

## Compare the plan with X-Plane

Select **Plugins → SR20 G6 → Compare loading and POH speeds** or bind
`sr20g6/field/compare`. Select it again to close. This read-only view shares
the engine log window and runs outside the MFD. Open W&B once to import
the seat rows. The comparison uses the open MFD preview, or the saved plan
after leaving the page. It never applies that load to the simulator.

Read across from the flight model to the plan. A positive amber difference
means the plan is higher. Check both seating rows even when the payload
totals agree. Moving weight between rows changes the CG. The utility reads
gross weight and longitudinal CG directly from X-Plane, converting the CG
offset in metres to inches relative to the installed 141.68-inch reference.
An amber difference exceeds 0.5 lb, 0.05 US gal or 0.01 in. These are
display tolerances. Check the MFD envelope and loading limits separately.

The fuel row compares tank contents with remaining totalizer fuel. During
a proposed fuel change the table uses that proposal and shows the live
totalizer on a separate line. For example, with 56 gal in the tanks and
26 gal on the totalizer, the plan is 30 gal and 180 lb light. Correct
actual tank and payload quantities in X-Plane. Use **FUEL** on the MFD
to correct the totalizer. Dashes indicate missing values.

The speed references use **measured simulator weight**. The utility
interpolates linearly between the [POH 3-8 data points](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=62)
and shows dashes beyond the tabulated weights.

| Reference | Published weight and speed pairs |
| --- | --- |
| Best glide, flaps up | 2,600 lb at 92 KIAS and 3,150 lb at 100 KIAS |
| Maneuvering speed, VO | 2,300 lb at 114 KIAS, 2,700 lb at 123 KIAS and 3,150 lb at 133 KIAS |

The [glide chart on POH 3-16](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=70)
assumes power off, a windmilling propeller and zero wind.

## What the page calculates

The [G6 loading form and station table](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=220)
use weight times arm for each moment. Dividing total moment by total weight
gives the station in inches aft of the POH datum.

| Item | Weight or limit | Arm |
| --- | --- | ---: |
| Installed example empty aircraft | 2,184 lb including oil and unusable fuel | 141.68 in |
| Pilot and copilot | 440 lb combined simulator station capacity | 143.5 in |
| Rear passengers | 440 lb combined simulator station capacity | 180.0 in |
| Baggage | 130 lb maximum | 208.0 in |
| Usable fuel | 56 US gal at 6 lb/gal | 154.9 in |

The fuel moment values in Figure 6-3 and the 1.394 thousand lb-in taxi
moment on page 6-4 agree with the installed 154.9-inch station. The chart
heading gives 153.8 inches. We use the tabulated moments and aircraft arm.

Zero-fuel weight includes the entered load. Ramp weight uses the initial
fuel. Takeoff weight subtracts the entered taxi fuel, limited to the fuel
available. The initial 9 lb allowance comes from the aircraft handbook.
The SR20 trainer used zero in the example aircraft. Current weight uses
initial fuel less the amount already counted. The same rule applies when
previewing Tabs or Full. **CONFIRM** writes the new initial figure and
preserves fuel used. No calculator operation writes simulator payload,
CG or tank masses. The MAC field uses the unrounded current station,
subtracts 133.1 in and divides by 47.7 in to express the result as a
percentage of [mean aerodynamic chord](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=193).

If you refuel in X-Plane, check the totalizer against the new tank contents
and account for fuel already used. An initial entry of 26 gal with 1 gal
counted indicates 25 gal remaining. The initial value is limited to 56 gal.
Any discrepancy carries through to the calculated weights and CG.

## Reading the diagram

On the right, the aircraft drawing groups entries by seating row. The
centre passenger entry sits higher on the screen for legibility. All three
rear passengers use the same 180-inch arm.

On the left, the white polygon is [POH Figure 2-1](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=37).
Read CG in inches aft of datum horizontally and loaded weight in pounds
vertically. The normal scale spans 136–150 in and 2,000–3,200 lb.
It expands to include loads outside the chart.
The forward edge connects 137.8 in at 2,100 lb, 139.1 in at 2,700 lb and
141.1 in at 3,150 lb. The aft edge is at 148.1 in. Green and amber show
in-envelope and out-of-envelope points and fuel-burn segments. The
triangle is takeoff, the diamond is current and the square is estimated
landing. Read the centre of each symbol. When two symbols overlap, an
outline lets you see the other point at the same position. **GRAPH → ZOOM**
lists the coordinates even when there is less than a pixel between them.

Fuel at 154.9 in lies aft of every in-envelope CG in this model. As fuel
burns the aircraft gets lighter and the CG moves forward, so the trace
runs down and left. It continues beyond the predicted landing to zero
usable fuel. Its upper end is the heavier of takeoff and current weight.
Current can exceed planned takeoff when the totalizer has recorded less
than the selected taxi allowance, including on an airborne simulator start.
The static ramp total does not extend the flight trace.

The [weight limits](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=34)
specify 3,150 lb for takeoff and landing. There is no separate published
maximum zero-fuel or ramp weight in this G6 table. The planner flags
zero-fuel weight above 3,150 lb and keeps a planning reminder at 3,159 lb
ramp, based on the standard 9 lb allowance. Check the separate takeoff
weight whenever changing the taxi entry. No SR22 maximum zero-fuel line or TKS field
is shown.

## Landing estimates

The three estimated fields show dashes on the ground or without a usable
destination. Airborne, the calculator uses remaining GPS distance and
groundspeed. The simulator exposes the active leg, so the plugin adds
great-circle distances between subsequent flight-plan fixes. Direct-To
is supported. Ambiguous routes, an unresolved fix, suspended sequencing
and separate approach plans can suppress estimates. Wind or groundspeed
changes on future legs and procedure turn geometry are unmodeled.

With [GPS position unavailable](eis.md#gps-failures), even a moving
active-leg distance cannot validate the forecast. The 1.39 trial
withdraws the landing point and estimated excess, retains the pilot's
reserve and keeps current weight available with a healthy totalizer.
Restoring one practice receiver permits recalculation on a valid route.

Estimated landing fuel is totalized fuel less current fuel flow times
estimated hours to the destination. The page adds that signed fuel weight
to zero-fuel weight for the landing estimate. Excess is estimated fuel
less reserves. At or below reserves, fuel and excess turn amber. When
projected fuel is negative the deficit remains visible and the graph
omits the physically impossible landing point.

## Simulator checks

### Version 1.16

The earlier graph moved closely spaced symbols sideways to make them
visible. That made a landing CG of 142.30 in appear to be about 140.65 in
in the 1.15 Direct-To capture. The numeric model was correct. The graph
now keeps each symbol at its calculated station as the scale changes.

In X-Plane 12, `Output/performance-tests/SR20FE_116/air/zoom.png`
shows the following KLAX Direct-To example. The independent inputs were
a 200.54 lb pilot, 28 gal initial totalized fuel and 165.69 lb remaining.

| Point | Loaded weight | Station |
| --- | ---: | ---: |
| Takeoff triangle | 2,544 lb | 142.65 in |
| Current diamond | 2,550 lb | 142.68 in |
| Landing square | 2,472 lb | 142.30 in |
| End of fuel-burn line | 2,385 lb | 141.83 in |

The current and takeoff points are only about one pixel apart horizontally.
The landing square falls between them and the zero-fuel end of the curve.
The flight began airborne with less than the assumed taxi burn recorded.
The test used the independent totalizer. Simulator tank contents can differ.
The offline drawing test checks the actual vertices in both views, including
all three symbols at the same coordinates and a case with fuel already
burned below the takeoff quantity.

The parked check in `keypad/overload.png` moved the station to 150.61 in
with a deliberately excessive baggage entry. The graph expanded to
152 in and showed the points in amber beyond the 148.1 in aft limit.
Undo restored the original load. The 6,000 ft cruise regression averaged
144.50 KTAS at 6,001 ft against the interpolated 144.06 KTAS.

### Version 1.15

The local record for Field Edition 1.15 on Windows is
`Output/performance-tests/SR20FE_115` in X-Plane 12.

* In `park` the recorded station weights gave 2,667 lb zero fuel, 2,835 lb
  ramp, 2,826 lb takeoff and a current station of 146.896 in. The display
  rounded to 146.9 in and left the three landing estimates dashed.
  The FMS knob, field acceptance, graph zoom and undo were also checked
  in flight in `air`. Recalculating moments from the simulator rows and
  totalizer agreed with the displayed station to within 0.002 in before
  display rounding.
* In `keypad` the GCU entered a 185 lb pilot and 10.5 gal reserve.
  A deliberate 350 lb baggage entry triggered the baggage and aft-CG
  cautions. Canceling left the aircraft load and fuel registers intact
  apart from engine consumption. In `fuel`, confirming TABS initialized
  26 gal and reset fuel used. The test restored the prior fuel registers
  accounting for engine consumption.
* The first offshore cruise attempt used an altitude correction intended
  for a different location and settled at 6,791 ft. It was excluded from
  the 6,000 ft comparison. The repeat in `normal2` used
  `--wb-route --offset 0` and averaged 6,001 ft and 144.47 KTAS over
  15 samples, against 144.14 KTAS interpolated from the POH.
* In `landing`, 170.58 NM to KLAX, 144.55 kt groundspeed and 11.06 GPH
  gave 87.63 lb of landing fuel using unrounded inputs. The plugin
  reported 87.62 lb, or 88 lb on the MFD. Setting a 20 gal reserve
  produced an amber 32 lb shortfall. This test used Direct-To. The
  multi-leg distance calculation has offline coverage only.
* The cruise fixture loaded 36 gal in the tanks while the independent
  totalizer started at 28 gal. This explains the 48 lb difference between
  the calculated current weight and actual simulator mass. The calculator
  continued to use the pilot's fuel entry.
* `engine` covers the engine page, ASSIST, DCLTR, fuel controls and native
  display comparison. `state` covers pause, resume, disable and re-enable.

## Checking the rendered diagram

The [offline reviewer](wb_pixels.py) takes the three capture
directories from the standard 1,296 × 759 popup test. It needs
Pillow. Keep the PNGs at the captured resolution with their
original evidence files.

```powershell
python tools/sr20g6/wb_pixels.py "$run/0005-balance" "$run/0006-keypad" "$run/0008-destination"
```

Each PNG must match its saved SHA-256. The reviewer recalculates
the six plans from station moments and live totalizer readings.
For the two Direct-To captures it calculates landing fuel from
distance, groundspeed and fuel flow. It uses the visible axis
endpoints to locate the five white edges, the burn path and the
markers. The 350 lb baggage exercise changes the horizontal
scale. Zoom changes the vertical scale.

The result reports the longest distance from a probe to a pixel
of the expected color. That is a coverage check. A wide line,
a nearby symbol and the marker outlines can all cover neighboring
pixels. Use the computed numbers and visual review to check
labels, rounding, symbol overlap and the actual warning text.
A green landing marker and amber fuel shortfall can coexist when
the landing load stays within the envelope.
