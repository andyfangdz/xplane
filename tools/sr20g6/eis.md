# SR20 G6 engine indications · Field Edition

Use the leftmost **ENGINE** softkey on the MFD to alternate between the
compact strip beside the map and the full engine page. The aircraft uses
the existing X1000 display, including its pop-out, header, radios and
navigation data. **Plugins → SR20 G6 → Toggle four-cylinder MFD engine
instruments** switches between the SR20 instruments and the stock display.
The stock display can show six cylinders and different fuel quantities.

## Startup and display backup

During startup the pilot's display can show the four-cylinder strip
before the avionics master is on, while the MFD waits for database
confirmation. The normal PFD keeps the entire flight display. In
**DISPLAY BACKUP**, each working screen that X-Plane switches to the
combined layout gets its own copy of the strip. In the 1.39 trial,
**ENGINE** (1) keeps the attitude indicator visible and opens a submenu
on just that display. **SYSTEM** (2) shows fuel calculations, currents,
bus voltages and engine hours. **ENGINE** switches back to the first strip.
**BACK** (11) closes the submenu without resetting fuel. Key 12 is reserved
for alerts. X-Plane runs the flight instruments. The plugin stays off the
startup logo and any failed display.

The native INSET, SENSOR, PFD and XPDR softkeys stay with X-Plane. On
the combined displays the first softkey can mean ENGINE, INSET OFF,
SYN VIS or the digit 0. The plugin follows each row separately. BACK
returns to the parent from WIND, ALT UNIT, SYN VIS or CODE. CLR leaves
the softkey row alone. INSET OFF and a completed four-digit code restore
the top row directly. X-Plane supplies no softkey label dataref, so this
tracking applies to the observed X1000 menu layout.

### Sensor selection

In the 1.39 systems aircraft, press **SENSOR** on the PFD. Use 3 or 4 for
ADC1 or ADC2, and 6 or 7 for AHRS1 or AHRS2. Press **BACK** (11). The
**USING ADC2** and **USING AHRS2** labels follow the selected sources.
In backup each GDU has its own pair. The normal MFD follows the pilot ADC.

The [SR20 handbook, 3-30](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=86)
distinguishes failed attitude from failed air data. After loss of power
to the first GSU, the trial can request AHRS2 via SENSOR once. It requires
a quiet, normal PFD, two previously aligned units, a usable second unit
and both primary failures under Field control. It leaves ADC selection
alone. There is no delayed change after dismissing a menu, and no forced
return when the first unit comes back. Verify the highlighted keys.
In VR, at startup, with the standby layout or an uncertain key row, use
manual source selection. The legacy simulator has no direct source
readback. Other software that intercepts these keys can defeat tracking.

A failed selected ADC removes percent power. RPM and manifold pressure
remain independent. With the normal static source, the airspeed correction
continues on each working instrument during an ADC failure. The failed
gauge receives no further calibrated values. Ice, a pitot fault or an
unresolved static fault hands airspeed back to the simulator. The
fully open alternate source still bypasses an isolated primary static
blockage. An ADC failure while using the alternate source leaves all
three indicators with X-Plane. A failed selected temperature source
removes OAT and ISA. [Garmin tables 2-4 and 2-5](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=112)
distinguish a missing comparison (white) from disagreement (amber). The
trial compares IAS, ALT, HDG, PIT and ROL. It omits compensated vertical
deviation and suppresses altitude disagreement for differing barometer
settings. It does not synthesize a second pitot installation.

Under `sr20g6/field/`, `adc_source` and `ahrs_source` are one-based,
with `_mfd` variants for the other display. `ahrs_auto` counts requests.
The low byte of `sensor_compare` reports missing inputs and the high
byte reports disagreements. Bits 1, 2, 4, 8 and 16 are IAS, ALT, HDG,
PIT and ROL respectively.

This follows the display roles in [POH 7-72](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=298).
X-Plane determines when the screens switch layouts. This installation
checks the essential bus for the PFD and main bus 1 for the MFD, along
with the individual EFIS and screen failure states. It does not simulate
each redundant power feed in the handbook. Leaving the MFD map or engine
page for backup cancels an unconfirmed fuel or loading edit.

On a cold start, acknowledge the native database page. The MFD then
opens **Initial Usable Fuel** on the first normal navigation map as
described in [POH 7-43](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=269).
The plugin must first observe the aircraft parked with the engine and
starter stopped, both battery switches off and avionics off. The prompt
appears once. Starting with the engine already running or returning from
display backup does not start a fuel edit. **UNDO** restores the amount
shown on entry and keeps the editor open. **CLR** exits without saving. To revisit the prompt, use **ENGINE → FUEL-W&B**.

The startup check tolerates a coasting propeller and delayed wheel
contact after loading. Starting the engine after the cold check still
allows fuel entry once the map is stable for 0.25 simulated seconds.
For troubleshooting, `sr20g6/field/eis_startup_stage` reports 0 while
waiting for the initial state, 1 for cold, 2 after seeing the database
page, 3 after prompting and 4 for an excluded session. A new flight can
reset this sequence even when X-Plane reuses the aircraft.

## References and appearance

The equipment and layout follow Garmin's [Cirrus Perspective+ Pilot's
Guide, 190-02183-03 Rev A, Figure 3-5](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=120)
and [Figure 3-2](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=116).
The [Cirrus SR20 handbook, 11934-005 Reissue A, pages 2-9 and 2-10](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=35)
provides operating bands, with [Section 7](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=259)
describing the individual indications. The SR20 page omits the optional
oxygen dial and the SR22-series TKS controls.

The gauges follow the proportions of the engine strip and engine page
figures in that guide and in Garmin's [Cirrus Perspective Pilot's Guide,
190-00820-12 Rev B](https://static.garmin.com/pumac/190-00820-12_B.pdf).
The strip has 14-texel cylinder bars, a 6-texel percent power band inside
a white rim, and 8-texel fuel, fuel flow and oil bands on hairline frames.
The engine page has 20-texel cylinder bars with dotted leaders to their
numbers. Bands and bars use the softer greens of the figures. Frames are
white hairlines as on the earlier Perspective. The Perspective+ figures
print them in gray.

The gauges are the repository's shared xplane-g1000 widgets: `ArcGauge`,
`TapeGauge`, `BarGauge`, `CylinderBars`, `ScaleRail` and `RadialGauge`. The
DA40 page uses the same widgets with its own layout. The renderer also
supplies both display callbacks and the calibrated ProFont at 8, 11 and 14
texels per character. That font is narrower and shorter than the Garmin
typeface, so text rows sit on the figures' baselines but captions such as
`EssBus V` are closed up. The black background, square group outlines, gray
dial faces and inverted active keys follow the stock X1000.

## Reading the page

* **Power, RPM and manifold pressure** share the same inputs across the
  normal PFD, strip and engine pages. The 1.39 AB systems trial computes
  [percent power](#percent-power) from engine and air data. The tachometer
  rounds to 10 rpm and manifold pressure is in inches of mercury.
* **Oil** has separate temperature and pressure sensors on a shared dial.
  Displayed oil pressure includes the [condition model's](condition.md)
  oil supply factor.
  Low oil pressure from 25 to below 55 psi is a caution above 1,000 rpm.
  Below 25 and above 115 psi are warnings. A tachometer fault leaves a
  valid pressure readable. In the 25 to 55 psi interval the reading is
  white if RPM is unavailable. This is the simulator's treatment of an
  unknown caution condition. Independent warnings remain active.
  The RPM warning has separate
  10-second and 5-second delays under the conditions on POH page 2-9.
* **Fuel flow** uses 6 lb per US gallon. The green band on the 0–25 GPH
  scale follows the [maximum-power ISA table](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=125).
  It disappears outside the published altitude range. The cyan pointer
  uses a [POH cruise lookup](book.md) when altitude, temperature, RPM,
  manifold pressure and mixture technique give a valid flow below 75%
  indicated power. It is hidden below 55%, as in Garmin's trainer, which
  shows none at 53% and one at 57%.
* **Temperatures** show four physical cylinders, with the hottest readings
  on the map strip. The full page marks CHT from 100–500 °F and EGT from
  1,000–1,600 °F as specified on [POH page 7-35](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=261).
  Digits continue outside the graph. At idle EGT can be below the bottom
  tick. **DCLTR** hides normal graphs while retaining abnormal CHT.
* **[ASSIST](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=127)**
  initially highlights the hottest EGT. A reduction of 0.005 in mixture
  ratio and 0.05 GPH arms the detector. A cylinder has peaked once it has
  stayed at least 5 °F below its highest reading for two seconds without a
  break while the pilot leans (1.24; before, a single 5 °F sample did, so
  probe noise could mark a peak). The order of peaks is the order of the
  times each cylinder reached its highest reading, so the first and last
  labels survive two cylinders confirming together. A slower temperature
  fall can confirm an earlier peak later. The first marker and delta
  then follow that earlier high. A tie leaves the corresponding label
  out. Cyan markers show all confirmed peaks. Starting with 1.39Z,
  two seconds at least 5 °F above a confirmed peak reopen that
  cylinder while leaning continues. Time just above the old peak
  within 5 °F does not count. Returning to or below the old peak
  cancels the new candidate. Enriching by 0.005 or more from the
  leanest position inhibits replacement. Until the cylinder qualifies
  again its marker is absent. First follows the earliest confirmed
  peak. Last waits for all four. Delta is the first cylinder's present
  EGT minus its peak, with dashes if there is no unique first.
  The [replay comparison](../../docs/sr20g6/systems-1.39.md#rechecking-stored-egt-peaks-before-139z)
  uses recorded flows and temperatures with a simulated lever.
  The thresholds are simulator estimates. Leaving the page resets tracking.
* **Electrical** reads two alternators, battery 1, essential bus and two
  main buses. Positive battery amps mean charge. Low alternator current
  and battery discharge cautions use the 20- and 30-second delays. Both
  alternators use a 0–100 A scale based on the pointer positions in Garmin
  Figure 3-5 and the POH green ranges. The POH captions instead give 75 A
  and 40 A. Bus voltage scales span 0–36 V.
* **Air data** uses pressure altitude and ambient temperature to calculate
  density altitude and ISA temperature deviation. OAT is shown in °F and °C.

## Manifold pressure with the engine stopped

On trials 1.38R and S the [Field instrument](../../plugins/sr20g6-field/src/flight.rs)
can use local absolute pressure when parked with the engine stopped.
The [FAA description of manifold pressure](https://www.faa.gov/sites/faa.gov/files/09_phak_ch7.pdf#page=6)
explains the expected reading. The native stopped reading is low.
At Caldwell it follows the aircraft's intake limit of 28.92 inHg
relative to 29.92 inHg. At Salt Lake the relationship changes.
Both trials require the following.

* Ground contact, groundspeed below 0.25 m/s, engine and starter
  off and actual shaft speed below 1 RPM in either direction.
* Pressure at the aircraft between 15 and 33 inHg.
* A recognized raw MAP within 0.02 inHg of its prediction.

R checks only local pressure times 28.92 / 29.92 and misses two
of the three Salt Lake comparisons. S retains that check. At
24.75–26.30 inHg local it can also recognize the lower of that
prediction and `1.20 × local − 6.10`. The second check is based
on the native input observed in this simulator. The display uses
the actual local pressure whenever a check succeeds.

In S the above conditions must persist for 0.25 simulated seconds.
This prevents a brief reversal of the propeller at shutdown from
switching the reading. Starter engagement or motion immediately
releases the correction. The read-only `sr20g6/field/eis_map_rests`
counts entries into this state since the aircraft or airport loaded.

The strip, backup strip, dial page and Field windows use the same
reading. The custom EIS still suppresses a failed sender or GEA.
Read `sr20g6/field/eis_map_inhg` for the EIS value (−1 when unavailable)
and `sr20g6/field/map_inhg` for engine data. The pressure supplied to
the engine, fuel logic and book interpolation stays raw. The native
instrument can still read low while stopped. Rolling, cranking and
running readings retain the engine input. A replacement pressure
source that mimics either signature within tolerance is indistinguishable
from the default model.

[The dedicated diagnostic](rest_pressure.py) uses a separate trial.
It records the raw and indicated channels, local pressure and
pressure altitude. `--cycle` includes the cold start, magneto check,
idle and shutdown. `--shots` exercises a temporary MAP indication
failure and records the display. Run `rest_pressure.py review` with
the resulting JSON to verify the readings and capture hashes.
Use [pressure_envelope.py](pressure_envelope.py) for an independent
stopped comparison across `--field KCDW` and `--field KSLC` with
`--qnh` in hPa. Check the actual pressure altitude and the restored
regional settings. A valid reading outside tolerance and a rejected
weather setup both return 2. The saved status distinguishes them.
See the [R and S measurements](../../docs/sr20g6/verification-1.38.md#how-the-stopped-pressure-correction-on-r-fails-at-elevation).

## Percent power

### 1.39 AB systems trial

The [POH, page 7-36](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=262)
lists MAP, OAT, pressure altitude, RPM and fuel flow as inputs. The
[estimate](../../crates/sr20g6-core/src/eis/indication.rs) uses those five
inputs. Its coefficients come from recorded SR20 indications. The short
0.18 s lag approximates changes between one-second samples. Neither
the coefficients nor the lag are manufacturer specifications.

The normal PFD, strip, engine and system pages use the same value,
rounded for the display. The backup strip checks the air data source
on its own display. Loss of the selected ADC, GEA, RPM or MAP crosses
out the field. For an isolated OAT or flow loss, during a start, with
the engine stopped or outside the fit limits, the simulator falls back
to shaft power divided by 215 hp. These fallback rules are model choices.
The estimate also rejects a high apparent load with very little fuel flow.

* `eis_power_pct` is the unrounded pilot reading or −1 if unavailable.
  `eis_power_estimated` is 1 while the estimate supplies that reading.
* `shaft_pct` remains the mechanical result. The [engine deck](matrix.md),
  governor, wear calculations and measured aircraft performance are
  independent of the indication. The cyan flow pointer uses the indication.
* [Reference analysis](reference_indication.py) fits steady windows,
  holds each recorder out in turn, and replays recorded inputs through
  the [compiled example](../../crates/sr20g6-core/examples/indication.rs).
  See the [trial report](../../docs/sr20g6/systems-1.39.md) for samples,
  transient error and limits. A recorded power value cannot validate thrust.

### Shaft power and earlier displays

On the 1.38 V handling build and systems trials through 1.39 AA the strip,
engine page dial and pilot power field show shaft power over 215 hp.

**What has been checked**

* The deck's plane against all 144 cells of the handbook cruise tables,
  offline: within 0.8 points at ISA and within 1.6 at ISA ±30 °C.
* Shaft power in flight against the handbook at the manifold pressure,
  RPM, altitude and temperature flown: 17 cruise cards on 1.20 (RMS 0.4
  points, worst −0.7), five again on 1.22 (+0.2, +0.7, 0.0, −0.7, −0.1)
  and three on 1.23 (−0.1, −0.7, 0.0).
* The digits on the screen. `power_card.py` pictures the PFD, the strip
  and the engine page after a matrix card. On every flight pictured, over
  three sessions, the strip and the engine page showed the rounded shaft
  power.
* The PFD field, with the simulator running. Before 1.23 it was X-Plane's
  own figure and read 87 against 86, 71 against 65, 64 against 69 and 83
  against 78 on the four flights pictured that way. Paused it agreed,
  because the plugin puts the simulator's power limit back while paused,
  which is why earlier captures did not show it. On 1.23 the field showed
  the strip's digits on four flights: 65, 69, 78 and 43. The old build
  flown in the same session as the new drawing code still read 83 against
  78.

**Limits of the older shaft indication**

* Full rich, the reading is 2 to 3 points below the handbook's figure for
  the same manifold pressure and RPM. The deck takes that much power away
  for the rich mixture so that the climb tables come out. What the real
  display shows at full rich is not published.
* Below 2,400 RPM or 14 inHg (idle, taxi, run-up, low-power descent) the
  deck does nothing and the reading is X-Plane's own engine. The handbook
  gives no percent power there and nothing has been compared. This stays an
  estimate in 1.24: no public IO-390 part-throttle data was found to fit
  against, and the run-up checks that matter there (magneto drop, idle
  speed) are judged in RPM, not percent.
* The handbook tables start at 2,000 ft. At sea level the plane
  extrapolates to roughly 95 to 97% at full throttle and 2,700 RPM leaned to best
  power; the 1.24 [takeoff](takeoff.md) trials measured about 202 hp
  (94 %) at the static 2,650 to 2,700 RPM. Lycoming rates the IO-390 at
  215 hp at 2,700 RPM and full throttle at sea level, so the reading is 3
  to 6 % under the bare-engine rating. That is left as is on purpose: an
  installed engine loses some manifold pressure in the filter and induction,
  the static RPM is below 2,700, and raising it would shorten a takeoff
  roll that now matches the handbook. Treat the
  sea-level figure as an estimate.
* Wear or loss of mechanical output reduces the shaft reading directly.
  The newer estimate only sees the changes in its five inputs.

## Fuel and loading

**Fuel Qty** reads independent left and right quantities, each with 28
usable gallons. For markings we use Section 2's 10-gallon caution band
and 25 GPH full scale. The [systems description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=268)
also mentions 8.2 gallons and 30 GPH. The per-tank alert logic uses 8.2
gallons separately. A total below 7 gallons is red and 7–10 is amber.

The full engine page shows fuel messages below the temperature graphs.
The compact strip abbreviates them as **L LO**, **R LO**, **LOW TOT**
and **IMBAL**. A single side below 8.2 gallons produces a white advisory,
both below 8.2 produce amber and a side below 1 gallon turns red.
Imbalance is white above 5.5 gallons, amber above 7.5 and red above
9.5. Each level clears when the difference drops below its threshold.
See [POH 3-24 and 3-25](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=80)
and [3A-10 and 3A-11](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=106).
These are local visual cues. X-Plane retains control of the PFD alerts and audio.

**[Fuel Calculation](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=123)**
uses X-Plane's initial fuel and accumulated fuel-used registers. Remaining
fuel divided by current flow gives endurance in hours and minutes. Range
uses endurance and groundspeed. Economy uses groundspeed divided by flow.
Unavailable calculations show dashes. The remaining quantity can differ
from the sum of the tank gauges.

The starting value (1.24): X-Plane sets its initial-fuel register when the
aircraft loads to the aircraft file's default fill, half of 56 gal, not
to the fuel actually loaded, so before 1.24 a flight with 36 gal aboard
started at 28. The Garmin system counts from the last time the pilot set
it (Cirrus Perspective pilot's guide, fuel calculations); a flight that
loads with fuel aboard stands for an aircraft whose pilot set it at
fuelling. Until the engine first runs or a figure is entered, the plugin
keeps the starting value equal to the fuel in the tanks, so a fuel load
made after the flight loads is followed too. A register already counting
is left alone. The power-up prompt still asks for the figure.

1. Select **FUEL-W&B**. **FULL** selects 56 gallons and **TABS** selects 26.
   The inner FMS knob changes one gallon per detent and the outer changes ten.
2. Select **W&B** or **ENT** to open the [weight and balance calculator](weight-balance.md).
   Check the proposed fuel, seat assignments, baggage and reserves. Use
   **GRAPH → ZOOM** to inspect the fuel burn path. **FUEL** returns to fuel entry.
3. Select **CONFIRM** to keep the plan and return to NAV. This changes
   the initial fuel register only when the pilot has selected a different
   value. Previously counted fuel stays in the calculation. Reopening
   **FUEL** from the sheet starts a fresh comparison at the pending value.
   **UNDO** in fuel entry restores that value. **UNDO** on the weight sheet
   discards the entire plan. Actual tanks and payload remain unchanged.

## GPS failures

Each GPS receiver belongs to a separate integrated avionics unit
([POH 7-76](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=302)).
In the 1.39 trial, open the Systems window's **Guidance** tab to practice
a GPS 1 or 2 failure. One working receiver can support the shared route.
Failing the remaining one also takes the simulator's shared solution
offline. The native primary GPS failure by itself can put *both* X1000
screens into DR even with GPS 2 hardware operational. A GIA failure can
affect additional equipment. With no usable shared solution,
**Range** and **Econ** show dashes. **Time Rem** still works with valid
fuel and flow because [endurance](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=289)
does not depend on groundspeed. The W&B calculator clears the estimated
landing weight, fuel, excess and plotted landing position. Current
loading, tank quantities and the pilot's reserve entry remain available.
W&B requires a usable pilot flight plan, distance, TO or FROM indication,
normal sequencing and positive groundspeed before forecasts resume.

The simulator can still show an active waypoint and a changing distance
after both receivers fail. The plugin does not use those values to infer
position integrity or dead reckoning. For a known position interruption,
**GPS LOI** appears beside the lower left of the HSI, followed by
**INTEG OK** for five simulated seconds on recovery. These cues model
known failures and do not perform satellite integrity monitoring. The real system can use an estimated position in
[enroute or oceanic dead reckoning](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292).
The custom calculator conservatively withholds GPS-dependent estimates
because X-Plane does not expose a dedicated Perspective+ DR status.

For test readback, `sr20g6/field/gps_sources` reports 3 for both receiver
paths, 1 or 2 for the sole remaining side, 0 for neither and −1 before a
sample is available. `gps_solution` reports the subset eligible for route
and groundspeed estimates. `gps_integrity_s` is the remaining display
time for INTEG OK. Under the same prefix,
`fuel_range_nm`, `fuel_economy` (NM/gal), `fuel_endurance_hr` and
`wb_ete_hr` use −1 for unavailable values. Check `wb_estimated` before
reading landing or excess quantities.

## Scope

The plugin provides the W&B calculator as a separate MFD view. The
native AUX page list and initial power-up prompts remain unchanged.
X-Plane handles backup transitions, navigation and radio tuning. The plugin
adds the aircraft's [crew alerts](cas.md), system messages and chimes.
Invalid instruments use Garmin's amber X convention except the tank
senders, which use a red X per the POH. A failed engine airframe unit
(GEA), lost ESS supply or loss of both powered integrated avionics units
invalidates engine, tank and electrical measurements. During a GEA outage,
the indicated used and remaining quantities hold at their last valid values.
Time, economy, range and destination calculations disappear. The indication
resumes without adding the burn that went unobserved. Compare the indicated
total with tank quantities after the data path returns.
A separate flow failure removes totalizer and forecast values. Valid tank
bars and the W&B zero-fuel and initial-loading calculations remain available.
On ENGINE, the W&B softkey skips the fuel editor during that fault.
An interruption of flow discards any proposed change of initial fuel.
Seat and baggage edits stay available. After recovery the fuel editor
reopens at the last confirmed quantity with zero added. Loss of the GEA
itself closes the editor.
OAT and density altitude need an available ADC and temperature probe
on the selected path. This check applies to the custom ENGINE page
and the normal PFD temperature boxes.
ASSIST needs flow, exhaust temperature and engine data. A blank key
leaves the declutter setting alone. The air data group remains independent. The totalizer registers stay under X-Plane's control during
the failure. Replay, the startup pages, the MFD's native overlays and
disabling the custom instruments return the indications to X-Plane. The
PFD's native windows open beside them. Pausing freezes the sampled readings
and alert timers. A dual GPS fault can invalidate the displayed
forecasts during pause. Recovery requires a new flight-loop sample.

Simulator use only. See [flight checks](validation.md) for the earlier
airframe and performance runs.

## Simulator checks

After a paused `idle.py` test in a dedicated Windows session, run
`python tools/sr20g6/display_card.py --port PORT --out NEW_DIRECTORY`.
The 1.17 card records the two displays, stock comparison, load comparison,
manual backup, each display failure separately, GEA failure and recovery.
It checks the draw counters and writes the observations and screenshot
hashes to `results.json`. Inspect the captured images for placement and
readability. The card acknowledges the MFD database prompt if necessary,
clears faults it injects and leaves the engine running with X-Plane paused.

The `SR20FE_117a/displays` run captured 16 images. The normal PFD was
unobstructed. Manual backup and each surviving screen after a display
failure showed four cylinders. The failed screens remained black.
GEA failure crossed out the engine, fuel and electrical indications
on both layouts, while air data remained on the full page. This run
preceded the cold fuel prompt, fuel message and ASSIST tie changes.

The 1.14 Windows build was exercised in X-Plane 12.4.5 beta 1. The
local record is `Output/performance-tests/SR20FE_114b`. The earlier
`SR20FE_114` session used a different renderer and is retained for comparison.

* `park` and `air` contain the cockpit, pop-out, stock comparison,
  ASSIST, DCLTR and fuel editor captures. Each has 15 screenshots and a
  corresponding dataref log. FULL displayed 56.0, TABS displayed 26.0
  and an inner knob increment produced 27.0. Canceling preserved the
  initial fuel value and tracked normal burn. In the separate `fuel`
  check, two ENT presses confirmed 26 gallons. The editor reset used
  fuel to zero. The check restored the starting registers with the
  intervening burn accounted for.
* `normal` averaged 144.50 KTAS and 66.38% shaft power over 15 samples
  at approximately 6,000 ft, 2,500 rpm, 22.3 inHg and ISA. The interpolated
  POH references were 144.06 KTAS and 66.08%. The unchanged aircraft
  definition uses the same flight model as the 1.13 release.
* `air/popup.png` showed 11.0 GPH and 27.7 gallons remaining. The raw
  11.034 GPH, 27.670 gallons and 144.49 kt groundspeed give 2 hours
  30 minutes, 362 NM and 13.1 NM/gal after display rounding. The four
  CHTs were 315, 321, 318 and 320 °F and EGTs were 1329, 1356, 1341 and
  1352 °F. All eight match the captured simulator channels.
* `lean/peaks.png` shows four recorded peaks and a −29 °F delta. The
  simulated channels peaked close together. That version broke ties
  by cylinder number. This check demonstrates the display logic and cannot
  establish real injector spread or Garmin's internal detection thresholds.
* `state` checks pause, resume, disable and re-enable. Softkeys were
  verified while running. Navigation during pause, every sensor failure
  combination and reversionary display behavior remain unverified.

The redrawn 1.23 gauges were pictured in session `SR20FE_EIS1` on a trial
copy. One cruise card passed 0.6 kt under the handbook, the same as before
the change. The strip was pictured on the MFD in cruise and at idle, in
manual backup on the MFD and the PFD, on each surviving display after a
display failure and with the GEA failed. The engine page was pictured in
cruise, at idle and with the GEA failed. Each state was pictured once. At
idle the EGT bars are below the scale and the percent power pointer rests
beside its caption.

## Dual-receiver test

In `SR20FE_118b/afcs`, the PFD showed yellow DR with the GPS flight mode and autopilot still engaged, and the MFD map showed yellow DR beside the aircraft. Track, groundspeed and ETE were yellow. After repair the PFD returned to ENR and the MFD lost the DR label. The [Garmin pilot guide, §5.11](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292) describes the en route mode. In that earlier build a single fault left one receiver in the fault mask. Later checks identified the shared native solution loss described above. During dual failure the ENGINE page retained 2 h 30 min time remaining and blanked range and economy. The direct-to destination and DME stayed in the native data throughout.

The separate utility reports receiver failures. Its CDI readout is the underlying scale and its DR status is unknown because there is no independent DR readback available to this code. Check the native display for that indication. This one en route flight cannot validate a terminal or approach failure or prolonged dead reckoning.

### Mixture response at a fixed throttle

Use a separate systems trial. Start each exercise with a fresh
paused ISA cruise at 2,500 RPM. For example, use the 6,000 ft,
22.3 inHg row in [the test matrix](matrix.py), then run
[mixture_response.py](mixture_response.py) with
`--alt 6000 --map 22.3 --seconds 30` in the same monitored
session. The 15 and 60 second options use the same end settings.

The input schedule changes the simulated mixture alone. It first
holds the measured entry setting and a richer setting. It then
reduces the lever position at a fixed rate, holds, reverses at
twice that rate and returns to the original setting. It checks
the approach to each commanded lever position, cruise mode, RPM,
shaft power, MAP, thermal limits and clock throughout. The final steps restore
the lever and pause even if the checks interrupt the sweep.

Compare the raw X-Plane temperatures with the four indicated
channels. Preserve timestamps and treat API batches as observations
that can cross frames. A lever sweep is a simulator diagnostic.
A reduction in recorded fuel flow does not establish control
position, cylinder mixture, fuel distribution or operating intent.
The [POH cruise mixture descriptions](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=150)
and [fuel schedule](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=207)
are independent references. The test does not change performance
scoring or the indicated pilot technique.

## Four cruise EGT indications in the 1.39 systems trial

[The temperature model](../../crates/sr20g6-core/src/eis/exhaust.rs)
affects the Field EGT readings and the values used by Lean Assist.
It leaves the underlying X-Plane engine data, fuel flow, shaft power,
cooling and condition model alone. The standby instrument, power
estimate and CHT calculations do not depend on this correction.

The four stock exhaust temperatures moved nearly in proportion
in the recorded simulator flights. The new indication uses a fit
to three groups of SR20 recordings. The inputs are measured fuel
flow, RPM, manifold pressure and outside air temperature. The
normalized flow q rescales flow to 2,500 RPM, 22.5 inHg and
15 °C. This proxy does not measure manifold air temperature or
individual injector delivery.

Each channel has a rounded maximum and a response time between
4.9 and 5.1 seconds. The displayed curve keeps differences from
the usual native spread, then applies the existing plug offsets.
The usual bound is ±180 °F per channel. On the lean side the
positive bound rises smoothly to 460 °F as q falls from 11.0 to 9.7.
A lower fixed bound introduced artificial peaks during a test
with stable RPM. The correction fades with low shaft power per
unit of charge. An implausible temperature, a large channel
disagreement or a substantial torque loss bypasses the correction.
Corrections enter over five seconds in normal cruise with warm
oil, flaps up and low vertical speed. Pressure altitude, speed, temperature, RPM,
manifold pressure and flow have soft boundaries. The read-only
field `egt_cruise_weight` shows the fraction in use. It is zero
on the ground at idle, in full-power climb and beyond the tested
cruise range. A single-magneto selection holds an existing
correction while native and plugin ignition responses continue.
A cold, stopped or out-of-range engine gets no new correction.
The indicated degrees F remain available in `egt1_f` through
`egt4_f`.

The [POH](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=150) gives target fuel flow as a separate advisory technique.
Neither the cyan pointer nor the position of the mixture lever
selects a peak. The [Assist rules](#reading-the-page) operate on the
displayed temperatures. Variations in individual real cylinders
can produce different labels or no unique first and last.

### Checking the cruise indications

- See the [cruise comparison](../../docs/sr20g6/egt-1.39.md).
  The [exhaust replay](../../crates/sr20g6-core/examples/exhaust.rs)
  accepts only engine, atmosphere and timing inputs. Run a release
  build of this example with [reference_egt.py](reference_egt.py)
  using `--program`, one `--recordings` directory per collection
  and a new `--out` path. Use the original pilot and matrix reviewer
  when supplying a complete set of `--cruise` logs plus a
  `--native-hold` for channel ratios. Only cylinder 1 is present
  in the historical matrix. The other three historical native
  values are estimates and have their own comparison.
- [mixture_response.py](mixture_response.py) records raw and
  displayed temperatures together. At 6,000 ft and 22.3 inHg,
  `--deep` takes the same lower lever limit as the Assist test.
  Both stop at 0.445 in the test input scale. The simulator lost
  power abruptly near 0.433 during an earlier test aiming at 0.42.
  Both scripts now stop on a change greater than 15% of entry
  shaft power, including when RPM stays near 2,500.
  Run [mixture_review.py](mixture_review.py) with one result
  file to recheck the schedule and restoration. Pass a second
  result with the same inputs to compare flight conditions.
  Both files must match the pilot script. The lowest flow
  during a sweep is separate from the time of maximum EGT.
  The optional `--program` names the
  [display replay](../../crates/sr20g6-core/examples/exhaust_display.rs).
  Build this example in release mode. It takes only the native
  temperatures, measured flight conditions and sample intervals.
  It initializes at steady entry and repeats the display calculation
  at observation times. The report includes the weight range and
  absolute differences from the installed indication. The API
  samples fewer times per second than the plugin runs.
- [lean_check.py](lean_check.py) keeps the raw probes under
  `native_f`. The trace and final drop test use the displayed
  values under `egt_f`. With `--slow` the same limits and
  confirmation rules apply, with more time at each position.
  Use `--slow --require-marks` to check four marks on AI.
  The separate rapid control uses `--expect-three`. It must have
  exactly three temperature drops, exactly three confirmed marks
  and no Last label throughout. The same 5 °F and 2.25 second
  observation limits apply. A fourth confirmed mark fails that
  test, as does an unsampled or missing probe.
  The [four-channel diagnostic](cylinder_response.py) continues
  to read the native temperatures on either file format.

### Checking the start separately

Use [start_card.py](start_card.py) with `--warmup --probes --warmup-rpm 1200`
on a disposable 1.39 trial. Capture a second run with `--warm-restart`.
Each run writes a separate `start.json`. Retain that exact pilot
version with both records. The lower speed is a diagnostic option.
The default warm-up target remains 1,600 RPM.

For the [stationary comparison](reference_start_thermal.py), pass
`--sim` once for each start file, `--recordings` once for each
recording collection and `--out` with a new report path. The output
uses the digest of each simulator record. Keep the raw records
and recording collections private.

The reader verifies the stopped engine, crossing, clock, motion,
power and return to idle and shutdown. It interpolates the
simulation to whole seconds after 500 RPM. The recordings remain
at one sample per second. Each file can supply at most one start
for each comparison. The report gives the 10th, 50th and 90th
percentiles of the recorded four-channel means, plus errors
computed per cylinder. Check starting probe temperatures separately
from oil before interpreting a warm restart. See the
[stationary observations](../../docs/sr20g6/egt-1.39.md#stationary-starts-on-139-ai).

### Ground probe response in 1.39 AL

The [ground estimate](../../crates/sr20g6-core/src/eis/ground.rs)
initializes a stopped engine from CHT. At startup each EGT
responds to the native gas temperature at two rates. Cutoff
starts a separate decay toward the head temperature. The
estimator keeps its heat through a short shaft reversal and
a restart. The [measured responses](../../docs/sr20g6/ground-1.39.md)
include the initial conditions and the remaining differences.

Use `egt_ground_weight` to distinguish these readings from
the cruise model. At high throttle ground response fades
above 1,750 RPM or 12 m/s and ends by 2,250 RPM, 22 m/s or
liftoff. [AP](../../docs/sr20g6/engine-1.39-ap.md#heat-through-the-run-up)
retains the response during a stationary run-up below 60%
throttle, up to 2,250 RPM. The added range fades out by 80%
throttle, 2,500 RPM or 11 m/s. When power rises from a warm
ground hold, residual probe lag can briefly outlast the steady
correction. It ends by 22 m/s or liftoff. The ignition model
still adds the individual cylinder changes.

With `--probes`, the pilot records the final coast-down before
switching off the ignition. Add `--ground-checks` to the stationary
comparison above to report fuel balance over the last minute of
the hold, check probe continuity and compare simultaneous native
and indicated EGT changes during the stop.

### Ground head response and restart comparisons in 1.39 AM

After a witnessed stop, the head indication uses trapped
charge, heat loss to ambient and a 20-second lag. The same
mean offset applies to all four cylinders before ignition
offsets. The correction ends by 320 °F on the hottest native
head, at liftoff or on leaving the ground probe range. Native
datarefs remain untouched. The fast EGT response shortens
as RPM rises above 1,200 with cold heads.

For [the AM comparisons](../../docs/sr20g6/ground-1.39.md#head-temperature-and-hot-starts-on-139-am)
use the ordinary probe test at all three speeds. Repeat the
cold 1,600 RPM test with `--direct-warmup`, and use
`--warm-restart --warmup-rpm 1000 --soak-seconds 28` in a
separate warm-up test with probes. For a restart use the
`hot_restart` entry in the `--ground-checks` report. Zero
matches means there is no equivalent measurement. The wider
oil-based comparison alone cannot establish probe response.

### High-power ground probes and heated restarts in 1.39 AO

The cold 1,600 RPM estimate uses a 5.15-second fast time
constant and separate cylinder terms. The warm recovery term
requires a witnessed shutdown with hot heads. It scales with
the fraction of excess heat lost while stopped and changes
the slow response as RPM increases above 1,200. It adds no
steady heat. See the [comparison and test settings](../../docs/sr20g6/ground-1.39.md#cold-egt-and-heated-restarts-on-139-ao).

For a heated test add `--heated-restart` to the direct 1,600 RPM
probe test with `--warm-restart` and a nonzero `--soak-seconds`.
Allow time for heating, idle, shutdown, the full stopped interval
and the normal two-minute hold. Use `--ground-checks` when
comparing the results. `restart_first_five` matches the initial
RPM over seconds 2–5. `hot_restart` keeps the 5–15 second RPM
check and requires coverage through second 15. When no complete
two-minute comparison exists for a restart, the top-level
`starts` count can be zero. Check the two shorter intervals
individually. Their matches may overlap or differ.

AP also reports what happened in the next ten seconds under
`after_five`. See `stopped_at_minus_three` for the separate errors
against recordings below 50 RPM with no more than 0.1 US gal/h
three seconds before the crossing. A missing match there means
that the [closer check](../../docs/sr20g6/engine-1.39-ap.md#which-warm-restarts-are-comparable)
lacks evidence.

### Weak firing and approach probes in 1.39 AP

A weak starter-dependent pulse now contributes only to the
fast EGT element. Cutoff cooling continues until the engine
fires on its own. Use `restart_sequence.py` on a separate
systems aircraft and `reference_crank.py` on the completed
observations. A reported recoil exclusion has no comparison
score. The pilot still checks actual firing, heat rise,
starter release and recovery.

The EIS carries probe heat through a warm, nearly full-rich
reduction below cruise and into the ground roll. The public
`egt_arrival_weight` reports the share of the transition
filter in the displayed signal. The normal cruise and ground
weights describe their own calculations before this final
blend. A fresh ground load cannot arm it. Small changes on
individual native probes pass through, and the original
X-Plane temperature datarefs remain unchanged.

Use `reference_arrival.py` with one `--recordings` directory
per collection, a new `--out` file and one `--session` per
verified circuit with its subsequent aircraft reload. The
script checks the observers and simulator log before reading
the trace. It reports three comparisons separately. The
first measures a steady curve on files held back from the fit.
The second compares the observed approach against similar
recordings. The third compares the transient around a rapid
power reduction and a 70 KIAS crossing. See the
[AP report](../../docs/sr20g6/engine-1.39-ap.md#probes-through-descent-and-rollout)
for the matching tolerances and limitations.

### Comparing ground signals in AP

Use a separate `start_card.py --warmup --probes` run with
`--warmup-rpm 1600` for each cold throttle profile. Keep the
normal 1,000 RPM check on one. Add `--direct-warmup` on the other.
Repeat both with `--lean-hold` for the fixed 0.92 mixture
comparison. This changes a simulator lever after the engine
starts. It is separate from the full-rich checks.

For the intermediate heat test, combine `--heated-restart`,
`--moderate-heat`, `--warm-restart`, `--direct-warmup` and
`--soak-seconds 90` on a two-minute probe run. The test pilot
warms the oil to at least 150 °F and mean head temperature to
at least 296 °F before returning to idle. The standard heated
test uses 166 and 322 °F. Each has a cooling interval and a
separate check that oil, engine and fuel state remain valid.
Keep the first five seconds, the first 15 seconds and the
two-minute comparison distinct.

The [stationary reader](reference_start_thermal.py) accepts one
`--sim` per probe run and a `--cycle` for a closed flight with
its post-flight readback. With `--ground-checks` it also measures
fuel consumption and all four EGTs at cutoff. Use two
`--fixed-controls` arguments, each followed by RPM, US gal/h
and inHg, to preserve both AO comparison groups. See
[what a match means](../../docs/sr20g6/engine-1.39-ap.md#what-a-1600-rpm-match-means).
The [ground mixture reader](reference_ground_mixture.py) uses
separate 15-second windows. Use one `--sim` per two-minute
1,600 RPM hold and `--sweep` for the full
`engine_ground.py mixture` exercise. Both readers take
`--recordings` for each recording directory and a new `--out`
file. The logs do not contain real mixture lever positions.

### Run-up and climb in 1.39 AP

The [seven steady power holds](../../docs/sr20g6/engine-1.39-ap.md#stationary-pressure-at-run-up)
exercise the taper between taxi and full power. The plugin
adjusts the simulator's pressure reference. Read both
`ground_map_scale` and `ground_map_weight`. The reference has to
be accepted and read back before it can authorize the additional
ground metering. A normal single-magneto ground check can use
the same charge model. Its existing coefficient ceiling stays
in place. No additional ground fuel adjustment remains at 2,250 RPM.

Use the [departure comparison](reference_climb.py) with three
`--recordings` directories, one or more completed `--session`
directories from the continuous flight exercise and a fresh
`--out` file. The public `egt_climb_weight` reports the
departure model's remaining influence, including its handoff
to cruise. The `cht_climb_lag_f` value is the current downward
correction in degrees Fahrenheit on a rising bank. Raw engine
temperatures and the four Field indications remain separate.
Neither change replaces a failed channel or changes power.

### Stopped probes on a long park

Use [reference_soak.py](reference_soak.py) with the same recording
directories, a new output file and individual heated restart
`start.json` files via `--sim`. For a longer stopped interval,
`start_card.py` accepts up to 720 seconds only on a heated
restart trial. The optional `--hot-oil` setting requires oil at
186 °F and mean head temperature at 350 °F before returning to
idle. The standard setting uses 166 °F and 322 °F. Both wait for
the head reading to fall to 315 °F or less at idle. The
`--moderate-heat` test uses 150 °F, 296 °F and 292 °F. These are
simulation comparison points only. Oil, parking and electrical
checks remain live while the engine is stopped. For the
[full flight and reload](condition.md#a-complete-engine-cycle-in-the-simulator)
pass the verified session directory with `--cycle`. This checks
the same stopped period and single fuel transfer, then reports
them separately from ground trials. The comparison reports continuous
observations and gapped pairs separately. The
[temperature model and bounds](../../docs/sr20g6/engine-1.39-ap.md#cooling-during-a-longer-stop)
refer to an observed shutdown in the same simulator session.
There is no wall-clock cooling of an unloaded aircraft.
