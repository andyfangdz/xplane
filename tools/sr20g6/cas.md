# Crew alerting system

The Field Edition draws its own crew alerting (CAS) window on the pilot
display, right of the altimeter and vertical speed tape, as POH section 7
(annunciation and alert system) places it, and the Alerts window under it in
the lower right corner. The same list, in the same order,
appears in **Systems → Alerts**. One model owns it:
`crates/sr20g6-core/src/cas.rs` (message table, order, acknowledgement and
tone schedule). The plugin side (`plugins/sr20g6-field/src/cas`) only reads
each condition from the model that owns it and plays the tone;
`eis/pages/cas.rs` draws.

## Sources

* POH P/N 11934-005: section 2 (limits), sections 3 and 3A (one procedure
  per message, its level and, where given, its trigger), section 7 (window,
  colours, grouping, aural alerts).
* Garmin Perspective pilot's guide 190-00820-12 Rev. B, annunciation
  appendix: the window, the white line between new and seen messages, the
  softkey that turns into WARNING / CAUTION / ADVISORY, acknowledgement by
  level, the Alerts window, and which messages chime and which only in the
  air. Figure A-1 gives the layout of both windows; figure A-1 of the Cessna
  Nav III guide, 190-00498-08, agrees and shows the dividing line.
* Garmin Perspective+ pilot's guide 190-02183-03 Rev. A (this aircraft's
  system), appendix A: the Alerts window's sentences and scroll bar, what a
  level change does, and messages present at power-up.
* AMM 24-30 for the ALT 1 bus-voltage condition (already in the electrical
  model).

Numbers are in the table in `cas.rs`. The message names and the Alerts
window's short sentences are the words the real displays show; the rest is
this project's wording.

## Layout

Both windows use the legacy X1000 font and the Perspective and Nav III
layouts. Coordinates are texels on a 1024 × 768 display.

* **Message window.** In the 1.39X trial the left edge sits at x 880, two
  texels beyond the vertical speed pointer. The right edge reaches x 1024.
  The bottom stays level with the barometric setting at y 484. Each new
  line adds 19 texels at the top. The window keeps the 11 × 24 X1000
  lettering. Long labels lose some space between words first. If more
  room is needed, letters sit closer together with their shapes intact.
* **Alerts window.** 306 x 224 texels above the transponder code and the
  clock, exactly where the X1000 puts its own (measured on a capture with the
  plugin switched off) and within four texels of the figure's size. Cyan title
  over a rule; white text whatever the level; each entry is the name, a dash
  and the sentence, wrapped, with a line below it; the name under the cursor
  is black on white; a scroll bar appears when the list does not fit.
* **Softkey 12.** Flashes the new level's colour; white with black lettering
  while any message is listed. With none the X1000 draws its own key.

## Messages

The 1.39Y systems trial has 37 messages and 55 message/level pairs.
The table uses W for warning, C for caution and A for advisory.

| Message | Levels | Condition (owner) | Tone |
| --- | --- | --- | --- |
| OIL PRESS | W C | W below 25 or above 115 psi at any RPM, so it shows before start; C 25 to 55 psi above 1000 RPM (`alerts.rs` from the engine page oil pressure) | W repeating, C single; both in the air only |
| OIL TEMP | W (C) | W above 235 F (engine page). C is a practice fault: the POH gives no trigger | repeating / single |
| CHT | W C | W above 465 F, C from 435 F, hottest cylinder (engine page) | repeating / single |
| RPM | W | the engine page's red timers: 2710 to 2730 for 10 s, above 2730 for 5 s | repeating |
| FUEL LOW LEFT / RIGHT | W C A | the electrical model's sensed tank levels: W under 1 gal; C both tanks under 8.2 gal; A one tank | repeating / single |
| FUEL LOW TOTAL | W C | electrical model: W under 7 gal, C 10 gal or less | repeating / single |
| FUEL IMBALANCE | W C A | electrical model, latched: 9.5 / 7.5 / 5.5 gal | W repeating, C and A silent |
| M BUS 1 / M BUS 2 | W C | electrical model bus alerts: W above 32 V, C below 24.5 V | W repeating, C in the air only |
| ESS BUS | W | electrical model: above 32 or below 24.5 V | repeating, in the air only |
| CO LVL HIGH | W | above 50 ppm. No cabin CO model: the Systems CO test input | repeating |
| STALL | W | the simulator's stall warning, in the air | the simulator's horn |
| SPIN SPIN SPIN | W | practice fault only | repeating chime in place of the voice |
| BRAKE TEMP | W C | brake temperature estimate: W above 293 F, C 270 F for 5 s | repeating / single |
| START ENGAGED | W C | starter engaged: C after 15 s, W after 30 s | repeating / single |
| BATT 1 | C | electrical model battery alert | in the air only |
| ALT 1 / ALT 2 | C | electrical model alternator alerts (2 A for 20 s; ALT 1 also M BUS 1 under 27 V) | in the air only |
| AVIONICS OFF | C | avionics master switch off with a display powered | single |
| PITOT HEAT FAIL | C | switch on and the heater unpowered or failed | single |
| PITOT HEAT REQD | C | switch off with outside air under 5 C for 15 s | in the air only |
| FLAPS OVERSPEED | C | 100% above 115 KIAS or 50% above 155 KIAS for 5 s | single |
| TAKEOFF FLAPS | C | on the ground, at least 2500 RPM, flaps not within 5% of 50% (estimate) | single |
| STALL WARN FAIL | C | STALL WARNING breaker unpowered or detector failed | single |
| PARK BRAKE | C | parking brake set | silent |
| PFD FAN FAIL / MFD FAN FAIL | A | PFD (AVIONICS FAN 2) or MFD (AVIONICS FAN 1) powered with its fan breaker unpowered | silent |
| FLAPS CLIMB | A | in the air, flaps out, at least 2500 RPM, climbing over 300 fpm for 60 s (estimate) | silent |
| AP MISCOMPARE | C | Two aligned, powered AHRS units disagree on pitch or bank | single |
| ALTITUDE SEL | A | Coupled VS commands a climb or descent away from the armed altitude | silent |
| NO ADC MODES | C | A coupled pilot AP has reverted to PIT and its air data input remains unavailable | single |
| AP/PFD DIF ADC | C | Coupled pilot AP uses ADC 1, powered PFD uses ADC 2, both sources available | single |
| AP/PFD DIF AHRS | C | Coupled pilot AP uses AHRS 1, powered PFD uses AHRS 2, both sources aligned | single |
| ROL MODE | A | Pilot flight director in Roll Hold for 30 seconds | silent |
| HDG MODE | A | Pilot flight director in Heading Select for ten minutes without changing the bug | silent |
| COURSE SEL | A | In Roll Hold with NAV armed, the ground track misses the selected course | silent |

A message the table gives only one level shows at that level whatever the
severity (ESS BUS: a low essential bus is a warning).

Estimates, not handbook values: the TAKEOFF FLAPS and FLAPS CLIMB conditions,
the 2.5 s repeat interval, the 1 s tone length and the tone itself.

PFD FAN FAIL and MFD FAN FAIL stand in the message window as the POH's
advisories (3A-15). The Garmin guide lists the fans only among the messages
of the Alerts window.

The alert list omits optional ice protection, oxygen, traffic and terrain
messages. Autopilot status uses the flight display, including the
[1.39 disconnect warning](avionics.md#ap-disconnect-indications-in-the-139-trial).
The simulation omits the STALL and SPIN voice calls.

The two AFCS messages follow [Garmin pp. 503–504](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=523)
and [11934-S57 pp. 7–9](https://img1.wsimg.com/blobby/go/b935e94d-5f2f-4b56-b1d0-4fa3f3c5e20a/downloads/903033e6-5dce-403d-9f2f-c8afe9801657/GFC%20700%20Automatic%20Flight%20Control%20System%20%28Persp.pdf?ver=1738266302330#page=7).
For a pitch difference above 5° or bank difference above 6°, the amber
PIT or ROL comparison mark appears first. The model confirms the same
condition across successive samples for 0.1 s before requesting release
of both director and AP. Isolating one source clears the disagreement,
leaves a white comparison mark and does not engage the AP. The time
filter and the scope of this simulation are described in the
[avionics notes](avionics.md#attitude-and-altitude-checks-in-139u).

The ALTITUDE SEL line distinguishes a climb from a descent in the expanded
Alerts window. It requires an armed target over 100 ft away, a selected
magnitude of at least 100 ft/min and at least 50 ft/min of measured motion
in that direction. These three margins are model choices. The alert clears
on correction, cancellation, LVL, loss of coupling or protection taking
over the pitch channel. Neither practice message changes flight guidance.

In the systems trial a closed breaker cannot clear an externally failed
pressure switch. A failed detector suppresses the red STALL indication
and its use as evidence for an automatic disconnect. The [detector
check](stall_detector.py) compares both inputs and their recovery.
See [POH 7-66](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=292).
The native failure input is `sim/operation/failures/rel_stall_warn`.
X-Plane still supplies the warning horn. The aircraft does not model
new ice accumulation at the pressure port.

## Behaviour

* Order: new (unacknowledged) messages above seen ones, a white line between
  the two parts; in each part warnings, then cautions, then advisories,
  newest first. Up to 22 lines fit below the title bar; more stay in the
  list and the Alerts window.
* A new message flashes (inverse, 1 Hz) and softkey 12 flashes WARNING,
  CAUTION or ADVISORY for the most urgent new level. One press acknowledges
  every new message of that level and opens the Alerts window, its cursor on
  the newest of them. While another level still flashes the next press
  acknowledges that one and the window stays open.
* With nothing new the key reads ALERTS and a press closes the window, or
  opens it again.
* The Perspective+ guide's table of levels says a caution's and an advisory's
  press opens the window (1.24 only acknowledged, which is how its overview
  and the older guides read). For a warning it mentions only the
  acknowledgement; the window opens for it too, at the owner's request.
* The X1000's own Alerts window opens and closes with ours, underneath. It
  holds airspace and database messages that no dataref gives, so they are not
  in our list: with no aircraft message listed the key is the X1000's alone
  and shows them. The real unit has one list.
* The pilot display's FMS knob, either ring, moves the Alerts window's cursor
  while the window is open. The cursor stays with its message as the list
  changes.
* Opening another X1000 window (NRST, TMR/REF, flight plan) or pressing CLR
  closes the Alerts window. The message window and the softkey stay.
* Messages present when the displays get power count as seen: no flashing and
  no tone. "Present" is the first 0.5 s, an estimate.
* A cleared condition removes its message, acknowledged or not. A message
  that rises to a higher level comes back as a new one. A message that drops
  to a lower level moves to the top of its new group and needs no new
  acknowledgement.
* Practice faults (Systems window, or write a message number, 1 based in
  table order, to `cas_practice`) show exactly like real conditions.
* A pause keeps the list and its tones wait. Replay, the plugin switched off
  or another aircraft empties it, practice faults included.
* A lost sensor removes only the messages that need it: engine data (GEA,
  or a single failed sensor) takes the engine messages and the bus, alternator
  and battery messages read through it; everything else stays. With every
  display dark the list is empty.

### System messages in 1.39

The PFD carries the normal CAS and Alerts windows. In display backup each
working display has key 12, an independent list and its own FMS cursor.
Both see acknowledgements immediately. A press on one screen leaves the
other screen's list where it was. Turning either FMS ring scrolls only its
own list. CLR closes that list. With no aircraft alert the native key passes
through, including access to X-Plane's own messages.

The [Perspective+ alert levels](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=520)
include a fourth, silent level. **MESSAGE** flashes in white and has no
upper CAS line. A warning, caution or advisory takes priority. Acknowledging
the message opens the Alerts list. Cleared system messages dim during review
and disappear after the last list closes. A fault that returns flashes again.
The original 29 CAS entries keep their numbers, removal rules and sounds.
AP MISCOMPARE and ALTITUDE SEL use 30 and 31. The [source cautions](avionics.md#ap-and-pfd-sources-in-139v) use 32 for NO ADC MODES, 33 for AP/PFD DIF ADC and 34 for AP/PFD DIF AHRS. They describe the pilot AP and PFD. The source choices on the MFD in display backup do not change them. The [timed advisories](avionics.md#timed-flight-director-messages-in-139w) use 35 for ROL MODE and 36 for HDG MODE.
[COURSE SEL](avionics.md#elevator-trim-and-course-selection-on-139y) is 37. Acknowledgement leaves the armed NAV mode and needle alone.

| Input | Indication |
| --- | --- |
| A receiver failure with its integrated avionics unit available | GPS1 SERVICE or GPS2 SERVICE |
| An unavailable integrated avionics unit | FAILED PATH |
| Both navigation paths unavailable or native shared position lost | GPS NAV LOST |
| Radio unavailable with its upstream avionics unit available | COM1 SERVICE or COM2 SERVICE |
| Inoperative transponder | XPDR1 FAIL |

The labels follow [the message tables](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=529).
These are simulator mappings. There is no detailed unit self-test or repair
diagnosis. On the current systems trial, a single fault via **Guidance**
leaves a working receiver and gives its service message. The native
primary GPS failure can also remove the navigation solution, with
[GPS NAV LOST](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=533)
in addition to GPS1 SERVICE. A missing flight plan alone never triggers GPS NAV LOST. The
master switch and actual powered displays gate these messages. On the ground,
`backup_card.py --messages` checks the individual inputs, both GPS paths
together, priority, recovery and the two cursors on a separate trial.

## Sound

`XPLMPlayPCMOnBus` through the existing `xplane_plugin::xplm::play_pcm_on_bus`
wrapper, on the cockpit (interior) bus, mono 16-bit at 22.05 kHz. The double
chime is synthesised in code (`cas/sound.rs`): two decaying struck tones,
1047 Hz then 831 Hz, 0.9 s. Tones never overlap; messages that appear
together share one chime. Test sessions run with `--no_sound`, so the
evidence is the counters below and the offline tests. **Nobody has listened
to the chime yet.**

## Datarefs and commands

`sr20g6/field/` + `cas_warnings`, `cas_cautions`, `cas_advisories`,
`cas_unacked`, `cas_softkey` (0 ALERTS, 1–3 CAS, 4 MESSAGE),
`cas_window`, `cas_cursor` (line under the Alerts window's cursor, 0 the
first), `cas_chimes` (tones started), `cas_played` (tones the simulator
accepted), `cas_draws`, `cas_practice` (writable), `cas_line_0` to
`cas_line_11` (message number + 100 x level + 1000 when acknowledged, 0
empty). Command `cas_ack` presses ALERTS.

Two are for displays of another program in place of the simulator's.
While they sound the alerts themselves, it writes 1 to
`cas_sounded_outside` at least every 2 s, and our chimes stay silent; if
it stops, they return. `ap_disconnect_tone` plays the disconnect tone for
an autopilot of theirs: 1 one group of three, 2 until the disconnect or the
electric trim switch is pressed or 0 is written.

The `cas_message_active`, `cas_message_pending` and `cas_message_cleared`
masks use 1 and 2 for GPS, 4 for an avionics path, 8 for navigation loss,
16 and 32 for COM, and 64 for the transponder. These lower-list entries
are independent of `cas_unacked` and `cas_line_*`. Append `_pfd` or
`_mfd` to `cas_window` and `cas_cursor` to read a specific display.

## Checks

* `cargo test -p sr20g6-core cas::` turns every message on and off at its
  threshold and checks order, flashing, acknowledgement and the tone
  schedule; `cargo test -p sr20g6-field cas` checks the feed, the datarefs,
  tones reaching the simulator and the drawing.
* Pictures: `cargo test -p sr20g6-field --features preview -- --ignored
  preview_cas` writes `cas_*.bgra`.
* `python tools/sr20g6/tests/headless.py build/sr20g6/win.xpl cas --out DIR`
  runs `headless_cas.py` in the headless host (40 scenarios, no simulator):
  each measured message from the input the plugin reads, just inside and
  outside its limit and delay, and cleared; losing the engine data or one
  sensor; order, acknowledgement, softkey level, Alerts window and tone
  counts; pause (list kept, silent), replay, plugin off, another aircraft
  and a new flight (list cleared, silent); and the words drawn on the pilot
  display in normal and reversionary mode and on the MFD when the pilot
  display is dark. The draw scenarios run on a paced clock: the page
  repaints its live layer at most every 33 ms of wall time.
* `tests/headless_checklist.py` reads the messages through the ground
  checklists and raises M BUS 1, M BUS 2 and ESS BUS from the electrical
  network: both alternators off until the batteries are below 24.5 V, and
  an overvoltage with the trip inoperative.
* `cas_card.py --port P --out DIR --acf "Aircraft/<trial>/SR20_G6.acf"`
  loads an idling aircraft at KCDW and makes messages through real causes
  (AVIONICS FAN 2 and STALL WARNING breakers, a fuel imbalance then low fuel,
  the ALT 2 breaker pulled, the engine stopped), one practice
  fault, checks that one press acknowledges and opens the Alerts window and the
  next closes it, scrolls it, swaps it with NRST and back, and pictures the PFD
  at each stage in normal and reversionary mode.
  Results in `cas.json`.
