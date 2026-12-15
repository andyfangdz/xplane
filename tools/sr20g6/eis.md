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
combined layout gets its own copy of the strip. The plugin leaves the
flight instruments and softkeys under X-Plane's control. It does not
draw on a failed display or on top of a startup logo.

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
display backup does not start a fuel edit. **UNDO** leaves the totalizer
untouched. To revisit the prompt, use **ENGINE → FUEL-W&B**.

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

* **Power, RPM and manifold pressure** use simulated shaft power relative
  to 215 hp, tachometer speed rounded to 10 rpm and manifold pressure in
  inches of mercury. Actual shaft power can differ from the published
  cruise percentage. Garmin's exact power estimation algorithm is unavailable.
  The same percent power is drawn in the field at the top left of the
  normal PFD. X-Plane fills that field with shaft power over its own power
  limit, which the [engine deck](matrix.md) trims in flight, so its figure
  ran up to 6 points away from the engine pages. See
  [percent power](#percent-power) for what the reading has been checked
  against.
* **Oil** has separate temperature and pressure sensors on a shared dial.
  Displayed oil pressure includes the [condition model's](condition.md)
  oil supply factor.
  Low oil pressure from 25 to below 55 psi is a caution above 1,000 rpm.
  Below 25 and above 115 psi are warnings. The RPM warning has separate
  10-second and 5-second delays under the conditions on POH page 2-9.
* **Fuel flow** uses 6 lb per US gallon. The green band on the 0–25 GPH
  scale follows the [maximum-power ISA table](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=125).
  It disappears outside the published altitude range. The cyan pointer
  uses a [POH cruise lookup](book.md) when altitude, temperature, RPM,
  manifold pressure and mixture technique give a valid flow below 75%
  measured power. The low-power cutoff of 40% is an estimate.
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
  labels survive two cylinders confirming together; only peaks at the very
  same moment leave the label out. Cyan markers show all recorded peaks.
  Delta is the first cylinder's current EGT minus its peak, dashes if
  there is no unique first cylinder. The thresholds are simulator
  estimates. Leaving the page resets tracking.
* **Electrical** reads two alternators, battery 1, essential bus and two
  main buses. Positive battery amps mean charge. Low alternator current
  and battery discharge cautions use the 20- and 30-second delays. Both
  alternators use a 0–100 A scale based on the pointer positions in Garmin
  Figure 3-5 and the POH green ranges. The POH captions instead give 75 A
  and 40 A. Bus voltage scales span 0–36 V.
* **Air data** uses pressure altitude and ambient temperature to calculate
  density altitude and ISA temperature deviation. OAT is shown in °F and °C.

## Percent power

The strip, the engine page dial and the field at the top left of the
normal PFD all show one number: X-Plane's shaft power over 215 hp, rounded
to a whole percent. The [engine deck](matrix.md) makes that shaft power
follow the handbook, so the reading is as good as the deck.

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

**What it is not**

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
* The reading is true shaft power. The handbook says the real display
  works percent power out from manifold pressure, outside air temperature,
  pressure altitude, engine speed and fuel flow. A worn or failing engine
  therefore shows its loss here, and may not on the real display.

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
3. Select **CONFIRM** to keep the plan. A pending fuel change also
   initializes the totalizer and resets fuel used. Reviewing the page or
   editing only the load or reserves leaves the totalizer running.
   **UNDO** cancels the plan. The actual tank quantities and payload stay
   unchanged throughout.

## GPS failures

Each GPS receiver belongs to a separate integrated avionics unit
([POH 7-76](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=302)).
The plugin checks the simulator's GPS and GIA failure states for each
side. One working side can support the calculations. If neither remains,
**Range** and **Econ** show dashes. **Time Rem** still works with valid
fuel and flow because [endurance](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=289)
does not depend on groundspeed. The W&B calculator clears the estimated
landing weight, fuel, excess and plotted landing position. Current
loading, tank quantities and the pilot's reserve entry remain available.
W&B requires a usable pilot flight plan, distance, TO or FROM indication,
normal sequencing and positive groundspeed before forecasts resume.

The simulator can still show an active waypoint and a changing distance
after both receivers fail. The plugin does not use those values to infer
position integrity or dead reckoning. It leaves native flight guidance
and alerts alone. The real system can use an estimated position in
[enroute or oceanic dead reckoning](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292).
The custom calculator conservatively withholds GPS-dependent estimates
because X-Plane does not expose a dedicated Perspective+ DR status.

For test readback, `sr20g6/field/gps_sources` reports 3 for both receiver
paths, 1 or 2 for the sole remaining side, 0 for neither and −1 before a
sample is available. This indicates faults only. Under the same prefix,
`fuel_range_nm`, `fuel_economy` (NM/gal), `fuel_endurance_hr` and
`wb_ete_hr` use −1 for unavailable values. Check `wb_estimated` before
reading landing or excess quantities.

## Scope

The plugin provides the W&B calculator as a separate MFD view. The
native AUX page list and initial power-up prompts remain unchanged.
X-Plane handles backup transitions, navigation, radio tuning, CAS and sound.
The plugin draws local alert colors and warning flashes.
Invalid instruments use Garmin's amber X convention except the tank
senders, which use a red X per the POH. A failed engine airframe unit
(GEA), lost ESS supply or loss of both powered integrated avionics units
invalidates engine, tank, electrical and calculated fuel indications.
A separate flow failure removes totalizer and forecast values. Valid tank
bars and the W&B zero-fuel and initial-loading calculations remain available.
On ENGINE, the W&B softkey skips the fuel editor during that fault.
OAT and density altitude need an available ADC and temperature probe
on the same path. This check applies to the custom ENGINE page.
ASSIST and fuel entry become unavailable. The air data group remains
independent. The totalizer registers stay under X-Plane's control during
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

In `SR20FE_118b/afcs`, the PFD showed yellow DR with the GPS flight mode and autopilot still engaged, and the MFD map showed yellow DR beside the aircraft. Track, groundspeed and ETE were yellow. After repair the PFD returned to ENR and the MFD lost the DR label. The [Garmin pilot guide, §5.11](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=292) describes the en route mode. A single fault left one usable receiver. During dual failure the ENGINE page retained 2 h 30 min time remaining and blanked range and economy. The direct-to destination and DME stayed in the native data throughout.

The separate utility reports receiver failures. Its CDI readout is the underlying scale and its DR status is unknown because there is no independent DR readback available to this code. Check the native display for that indication. This one en route flight cannot validate a terminal or approach failure or prolonged dead reckoning.
