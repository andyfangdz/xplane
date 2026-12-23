"""Review KCDW runway tests and separate KMMU, KTEB, KHPN and KEWR takeoff checks. Simulator development only, subject to log review."""
import argparse
from contextlib import redirect_stdout
from itertools import product
import io
import json
import math
from pathlib import Path

import landing
import runway_limits as distance
import takeoff
import touchdown_frames
from release import VERSION
from wheel_log import check as check_recorder, departure_windows, frame_edges


# Explicit historical schedules for reviewing earlier 1.35 experiments.
# Never infer a calibration from the flight being judged.
# Columns: rolling resistance, static thrust loss, rolling and fast braking.
SCHEDULES = {
    None: (.052, .17, .269, .215),
    "135h": (.049, .17, .269, .215),
    "135g": (.053, .166, .269, .215),
    "135c": (.052, .170, .266, .226),
    "135d": (.054, .161, .266, .226),
    "135e": (.054, .161, .268, .214),
    "135f": (.054, .161, .268, .214),
}


def check_capture(name, kind, card, replay=None):
    """Check where the card was flown and that the host retained the controls."""
    if card.get("envelope"):
        raise ValueError(f"{name}: landing sensitivity tests cannot be used for POH acceptance")
    request = card["request"]["data"]
    after = card["after"]
    if (request["aircraft"]["path"] != card["acf"] or after[takeoff.c.LOCK] != 0
            or card.get("trial_settings") or not card["trace"]):
        raise ValueError(f"{name}: aircraft, overrides or trace invalid")
    field = card.get("field", "KCDW")
    if kind == "takeoff":
        if (request["runway_start"] != {"airport_id": field, "runway": takeoff.RUNWAYS[field][0]}
                or after[takeoff.t.PAUSED] != 1):
            raise ValueError(f"{name}: invalid start or pause state")
    elif kind == "landing":
        start = request["lle_air_start"]
        location = start["latitude"], start["longitude"]
        if (field != "KCDW" or math.dist(location, landing.RW.point(landing.START)) > 1e-6
                or after[landing.TOES] != 0 or card["pump_before"] != card["pump_after"]):
            raise ValueError(f"{name}: invalid approach or control restoration")
    else:
        raise ValueError(f"Unknown card type {kind}")
    match = "aircraft_match" if kind == "takeoff" else "match"
    weight = card["weight_lb"] if kind == "takeoff" else 3150
    capture_faults = []
    for row in card["trace"]:
        if not (row[match] and row["active"] and row["version"] == card["version"]
                and row["lock"] == 1 and not row["path_override"] and not row["servos"]
                and not row["paused"] and row["running"] and row["prop_override"]
                and row["throttle_override"] and (kind == "takeoff" or row["toes"] == 1)
                and row["wind_mps"] <= .3):
            raise ValueError(f"{name}: unexpected aircraft, controls or weather")
        # Preserve a failed flight even if a cached load appears only on the
        # first frame. Keep this separate from event and distance failures.
        if not abs(row["kg"] - weight*takeoff.t.KG) <= 1.4 and not capture_faults:
            capture_faults.append("weight readback")
    if card["version"] in range(133, VERSION + 1):
        resistance = .036
        if card["version"] in range(135, VERSION + 1):
            resistance = SCHEDULES[replay][0]
        if any(not abs(r["rolling_co"] - resistance) < 1e-5 for r in card["trace"]):
            capture_faults.append("rolling resistance")
        # Check the deployed setting through the airborne part of the
        # approach. The pilot retracts the flaps during maximum braking.
        if kind == "landing":
            window = [r for r in card["trace"] if r["time"] > 7 and r["along"] < 0]
            drag = {50: .044, 100: .062}[card["flaps_pct"]]
        else:
            window, drag = card["trace"], .044
        if not window or any(not abs(r["flap_cd"] - drag) < .0002 for r in window):
            capture_faults.append("flap drag")
        if card["version"] in range(134, VERSION + 1):
            capture_faults.extend(check_schedule(kind, card, window, replay))
    return capture_faults


def check_schedule(kind, card, window, replay=None):
    """Check the effective coefficients separately from the scored POH distances."""
    issues = []
    moment = -.40 if kind == "landing" and card["flaps_pct"] == 100 else -.25
    if any(not abs(r["flap_cm"] - moment) < .0002 for r in window):
        issues.append("flap moment")
    # Stay clear of the static transition. Datarefs sampled across frames
    # can lag the current speed slightly during deceleration.
    moving = [r for r in card["trace"] if r["groundspeed"] > 4.]
    if not moving or any(not math.isfinite(r["brake_co"]) for r in moving):
        issues.append("brake coefficient")
    else:
        for row in moving:
            u = min(1., max(0., (row["groundspeed"] - 20.) / 14.))
            if card["version"] == 134:
                expected = .283 - .106*u*u*(3.-2.*u)
            else:
                rolling, fast = SCHEDULES[replay][2:]
                expected = rolling + (fast-rolling)*u*u*(3.-2.*u)
                if kind == "landing":
                    factor = row["brake_factor"]
                    if not (.5499 <= factor <= 1.5001 and 0. <= row["brake_main_n"] <= 60000.):
                        issues.append("brake load")
                        break
                    expected *= factor
            if not abs(row["brake_co"] - expected) < .006:
                issues.append("brake coefficient")
                break
    if kind == "landing" and card["version"] in range(135, VERSION + 1):
        issues.extend(braking_checks(card, replay))
    if kind == "takeoff":
        check = [r for r in moving if 20. < r["tas_mps"] < 35.]
        if not check:
            issues.append("no propeller taper samples")
        for row in check:
            j = row["tas_mps"] * 60. / (row["rpm"] * 1.8796)
            share, start, end = .21, .308, .48
            if card["version"] in range(135, VERSION + 1):
                share = SCHEDULES[replay][1]
                start, end = (.308, .488) if replay == "135h" else (.302, .495)
            u = max(0., min(1., (j - start) / (end - start)))
            expected = share * (1. - u*u*(3.-2.*u))
            if not (row["loss_thrust_n"] > 0. and abs(row["prop_loss_n"]/row["loss_thrust_n"] - expected) < .01):
                issues.append("propeller loss")
                break
    return issues


def braking_checks(card, replay=None):
    """Check the brake torque model independent of the two distance scores."""
    issues = []
    # Along steady parts of the roll the two pedals are nearly at full
    # demand. Allow small input/readback offsets across adjacent frames.
    check = [r for r in card["trace"] if r["groundspeed"] > 10. and min(r["left"], r["right"]) > .95
             and min(r["gear"][1:3]) == 1]
    if len(check) < 10:
        issues.append("insufficient brake load samples")
    else:
        errors = []
        for r in check:
            load = r["brake_main_n"]
            if not 0. < load <= 60000.:
                issues.append("missing main wheel reaction")
                break
            ratio = max(-.25, min(.50, 2.*1115.26*4.44822/load-1.))
            common = min(r["left"], r["right"])
            if replay != "135f":
                expected = 1.+common*(ratio-1.25*(1.-common))
            else:
                expected = 1.+common*(common**2*ratio-1.5*(1.-common))
            errors.append(abs(expected-r["brake_factor"]))
        if errors and not sum(errors)/len(errors) < .005:
            issues.append("brake load response")
    return issues


def check_skid(card, profile):
    """For the gradual comparison require skid-free braking on the onboard recorder."""
    peak = card["recorder"]["brake_skid"]
    if not math.isfinite(peak) or peak < 0:
        raise ValueError("Missing or invalid recorder skid")
    return ["braking skid"] if profile == "gradual" and peak > .18 else []


def diagnostic_rollout(name, card, impact):
    """Review the changed stick input without admitting it to a release series."""
    import rollout_response

    with redirect_stdout(io.StringIO()):
        result = rollout_response.review(card, impact)
    if not card["pilot_variant"] or card["distance_eligible"]:
        raise ValueError("Expected an isolated post-contact pilot")
    faults = check_capture(name, "landing", card) + check_skid(card, card["brake_profile"])
    comparison = card["comparison"]
    errors = comparison["error_pct"]
    limits = distance.recorded("landing", dict(card, script_sha256=card["landing_sha256"]))
    if limits != landing.LIMITS or not all(math.isfinite(errors[k]) for k in limits):
        raise ValueError("Missing diagnostic landing distance evidence")
    frame = result["roll_error_pct"]
    if frame is None and "incomplete frame recorder" not in result["failures"]:
        raise ValueError("Missing onboard landing roll")
    checks = distance.compare(errors, frame)
    result.update(distance_eligible=False, error_pct=errors, distances=checks, limits_pct=limits,
                  failures=list(dict.fromkeys(result["failures"] + faults + checks["current_misses"])))
    return result


def return_loads(rows, departures):
    """Report observed returns without inferring loads for missed contacts.

    Each airborne sample holds the duration and peak of the preceding
    contact. On a later touchdown these fields begin recording again.
    Do not mistake a running value for the earlier completed contact.
    """
    measured = {}
    baseline = rows[0]["wheels_off"]
    for row in rows:
        event = int(row["wheels_off"] - baseline)
        if event < 2 or row["wheels"] or "gear_contact_s" not in row:
            continue
        duration, peak = row["gear_contact_s"], row["gear_contact_peak_n"]
        if not math.isfinite(duration) or duration <= 0. or not math.isfinite(peak) or peak < -1.:
            raise ValueError("Invalid wheel return measurement")
        measured.setdefault(event, dict(departure=event, seconds=duration,
                                        peak_n=peak if peak >= 0. else None))
    return dict(recorded_returns=list(measured.values()),
                unresolved_returns=max(0, departures - 1 - len(measured)))


def contact_evidence(kind, rows):
    """Measure the contact sequence at sample resolution without filtering brief returns."""
    departing = kind == "takeoff"
    if departing:
        for r in rows:
            mask = (r["gear_nose"], r["gear_left"], r["gear_right"])
            if any(x not in (0, 1) for x in mask) or r["wheels"] != sum(mask):
                raise ValueError("Inconsistent wheel contacts")
        first = next(i for i, r in enumerate(rows) if r["wheels"] == 0)
        events = [r for r in rows[first:] if r["wheels"]]
    else:
        if any(len(r["gear"]) != 3 or any(x not in (0, 1) for x in r["gear"]) for r in rows):
            raise ValueError("Invalid landing gear contacts")
        first = next(i for i, r in enumerate(rows) if any(r["gear"]))
        events = [r for r in rows[first:] if not any(r["gear"][1:])]
    zero = rows[first]
    if any(not math.isfinite(r[k]) for r in rows[first:] for k in ("time", "gear_y_n", "Q")):
        raise ValueError("Non-finite contact telemetry")
    report = dict(pitch_rate_deg_s=zero["Q"], fault_samples=len(events),
                  first_fault_s=events[0]["time"]-zero["time"] if events else None,
                  last_fault_s=events[-1]["time"]-zero["time"] if events else None)
    if departing:
        report.update(returned=[k for k in ("nose", "left", "right")
                                if any(r["gear_"+k] for r in events)],
                      peak_return_n=max((r["gear_y_n"] for r in events), default=0.))
        # Diagnose a short loss of contact separately from the final departure.
        # The first transition still determines roll, speed and rejection.
        if first == 0:
            raise ValueError("Missing initial ground sample")
        report.update(first_departure_bracket_ft=[rows[first-1]["ft"], zero["ft"]])
        if not rows[-1]["wheels"]:
            last = max(i for i, row in enumerate(rows) if row["wheels"])
            a, b = rows[last:last+2]
            if not (math.isfinite(a["ft"]) and math.isfinite(b["ft"]) and a["ft"] < b["ft"]
                    and math.isfinite(a["kias"]) and math.isfinite(b["kias"])):
                raise ValueError("Invalid final departure samples")
            report.update(final_departure_bracket_ft=[a["ft"], b["ft"]],
                          final_departure_kias=(a["kias"]+b["kias"])*.5)
    else:
        early = [r for r in rows[first:] if r["time"]-zero["time"] < .55]
        report.update(peak_gear_n=max(r["gear_y_n"] for r in early),
                      min_gear_n=min(r["gear_y_n"] for r in early))
    return report


def rollout_evidence(card):
    """Locate differences before and after 50 kt without changing the scored touchdown."""
    comp = card["comparison"]
    roll = comp["observed"]["roll_ft"]
    target = comp["expected"]["roll_ft"]
    res = comp["contact_resolution_ft"]
    if not (all(math.isfinite(v) for v in (roll, target, res)) and 0 < res < roll and target > 0):
        raise ValueError("Invalid landing roll or touchdown bracket")
    td = card["touchdown"]
    rows = card["trace"]
    speed = 50. * landing.t.MPS
    first = next((landing.crossing(a, b, "groundspeed", speed)
                  for a, b in zip(rows, rows[1:]) if a["time"] >= td["time"]
                  and a["groundspeed"] >= speed > b["groundspeed"]), None)
    before = first["along"] - td["along"] if first else None
    if before is not None and not 0 <= before <= roll:
        raise ValueError("50 kt crossing outside landing roll")
    limit = target * landing.LIMITS["roll_ft"] / 100.
    # Contact can occur between the last airborne sample and the first loaded
    # one. This uncertainty can only lengthen the measured roll for a fixed stop.
    return dict(touchdown_to_50kt_ft=before, from_50kt_to_stop_ft=roll-before if first else None,
                time_to_95pct_s=card["braking"]["time_to_95pct_s"],
                contact_resolution_ft=res, roll_margin_ft=limit-abs(roll-target),
                spans_limit=any(roll <= bound <= roll+res for bound in (target-limit, target+limit)))


def evaluate(cards, replay=None, *, screen_only=False):
    """Retain diagnostics and misses. Never combine different aircraft or pilots."""
    identity = None
    brake_profile = None
    rotation = None
    interpolated = None
    scripts = {}
    diagnostics, results = [], []
    seen = set()
    for name, kind, card in cards:
        if card.get("version", 0) > VERSION:
            raise ValueError(f"{name}: unsupported runway recorder version")
        if bool(card.get("screen")) != screen_only:
            raise ValueError(f"{name}: keep accelerated screens separate from release evidence")
        if screen_only:
            screen = card["screen"]
            if (kind != "takeoff" or not screen["restored"]
                    or screen["rate"] not in (2, 4) or not 42. <= screen["handoff_kias"] < 50.
                    or [entry["request"] for entry in screen["changes"]] != [screen["rate"], 1, 1]
                    or any(c["readback"] != c["request"] or c["ground"] != 1 for c in screen["changes"])
                    or any(r["ground_rate"] != 1 or r["sim_rate"] not in (1, screen["rate"])
                           or (r["kias"] >= 50 and r["sim_rate"] != 1)
                           for r in card["trace"])):
                raise ValueError(f"{name}: invalid screen clock")
        elif kind == "takeoff" and any(r.get("sim_rate", 1) != 1 or r.get("ground_rate", 1) != 1
                                       for r in card.get("trace", ())):
            raise ValueError(f"{name}: accelerated takeoff cannot count as release evidence")
        if replay is not None and card.get("version") != 135:
            raise ValueError(f"{name}: historical schedule requires a 1.35 flight")
        if name in seen:
            raise ValueError(f"Duplicate run {name}")
        seen.add(name)
        if card["restore_errors"]:
            raise ValueError(f"{name}: restoration failure")
        # A single pilot experiment still needs a full distance/contact
        # review in the screen report. It never joins a release series.
        pilot_screen = screen_only and card.get("pilot_variant") and kind == "takeoff"
        if card.get("set") or card.get("perturbations") or (card.get("pilot_variant") and not pilot_screen):
            diagnostic = dict(run=name, status=card["status"])
            if card.get("version") in range(135, VERSION + 1) and card.get("trace"):
                rows = card["trace"]
                edges = frame_edges(kind, rows)
                valid = all(row["brake_phase"] != 4 for row in rows)
                diagnostic.update(flight_loop_departures=edges, frame_contact_ok=valid and edges == int(kind == "takeoff"))
                if (kind == "landing" and valid and card.get("comparison")
                        and card.get("recorder", {}).get("brake_phase") == 3):
                    expected = card["comparison"]["expected"]["roll_ft"]
                    diagnostic["frame_roll_error_pct"] = 100.*(card["recorder"]["brake_roll_ft"]/expected-1.)
            diagnostics.append(diagnostic)
            continue
        capture_faults = check_capture(name, kind, card, replay)
        profile = card.get("pilot_profile", "original")
        current = card["acf"], card["version"], profile
        identity = identity or current
        if current != identity or profile not in takeoff.PILOTS:
            raise ValueError(f"{name}: mixed aircraft, versions or pilots")
        digest = distance.pilot_id(kind, card["script_sha256"])
        if scripts.setdefault(kind, digest) != digest:
            raise ValueError(f"{name}: mixed {kind} drivers")
        # Recompute events from the samples. Keep the original result for comparison.
        j = card.copy()
        if kind == "takeoff":
            weight = j["weight_lb"]
            cue = j.get("light_rotation", "standard")
            if rotation is None:
                rotation = cue
            if rotation != cue or (j["pilot"] != takeoff.pilot_settings(weight, profile, cue) and not pilot_screen):
                raise ValueError(f"{name}: unexpected rotation or climb inputs")
            timing = j.get("interpolate_cue", False)
            if interpolated is None:
                interpolated = timing
            if type(timing) is not bool or timing != interpolated:
                raise ValueError(f"{name}: mixed cue timing")
            if timing:
                speed = j["pilot"]["rotate_kias"]
                rows = j["trace"]
                i = next(i for i, row in enumerate(rows) if row["kias"] >= speed)
                if i == 0 or takeoff.cue_time(rows[i-1], rows[i], speed) != j["cue_time_s"]:
                    raise ValueError(f"{name}: inconsistent rotation crossing")
            point = f"takeoff-{weight}"
            settled = j["settling"][-1]
            j["target"] = takeoff.reference(settled["pa_ft"], settled["oat_c"], weight)
            takeoff.score(j)
            reference = j["target"]
            faults = list(j["rejections"])
            errors = j["error_pct"]
            limits = takeoff.LIMITS
        elif kind == "landing":
            flaps = j["flaps_pct"]
            application = j.get("brake_profile", "standard")
            if brake_profile is None:
                brake_profile = application
            if (application != brake_profile or (application == "gradual" and profile != "later")
                    or j.get("pedal_rate", 1.5 if application == "standard" else None)
                    != landing.pressure_rate(flaps, application)):
                raise ValueError(f"{name}: mixed or inconsistent brake profiles")
            if (j["technique"] != "maximum" or j["brake_limit"] != 1 or flaps not in (50, 100)
                    or j.get("roundout_ft", 50.) != landing.roundout_height(profile, flaps)):
                raise ValueError(f"{name}: unexpected flare or brake technique")
            point = f"landing-{flaps}"
            with redirect_stdout(io.StringIO()):
                landing.score(j)
            reference = j["comparison"]["expected"]
            faults = list(j["measurement_rejections"])
            errors = j["comparison"]["error_pct"]
            limits = landing.LIMITS
        if not all(math.isfinite(errors[key]) for key in limits):
            raise ValueError(f"{name}: non-finite distance error")
        prior = distance.recorded(kind, card)
        distance.verify_status(card["status"], j["status"], errors, prior)
        if j["status"] == "diagnostic_only" and not pilot_screen:
            raise ValueError(f"{name}: score does not match saved result")
        oat = reference["oat_c"]
        isa = 15. - .00198*reference["pa_ft"]
        day = next((key for key, target in (("ISA", isa), ("5", 5.), ("22", 22.), ("30", 30.))
                    if abs(oat - target) < 1.), None)
        field = card.get("field", "KCDW")
        if day is None or abs(reference["pa_ft"] - takeoff.RUNWAYS[field][4]) > 60.:
            raise ValueError(f"{name}: outside {field} temperature or pressure altitude cases")
        contact = None
        if card["version"] in range(133, VERSION + 1):
            contact = contact_evidence(kind, card["trace"])
            fault = "wheel recontact" if kind == "takeoff" else "Bounce"
            if bool(contact["fault_samples"]) != (fault in faults):
                raise ValueError(f"{name}: inconsistent contact result")
        if card["version"] in range(135, VERSION + 1):
            recorder = check_recorder(card, kind, limits["roll_ft"])
            original = (check_recorder(card, kind, prior["roll_ft"]) if prior and prior != limits
                        else recorder)
            if "frame_review" in card and original != card["frame_review"]:
                raise ValueError(f"{name}: inconsistent flight-loop review")
            contact["flight_loop_departures"] = recorder["departures"]
            if kind == "takeoff":
                if card.get("_takeoff_impacts"):
                    contact["return_impacts"] = card["_takeoff_impacts"]
                contact.update(return_loads(card["trace"], recorder["departures"]))
                windows = departure_windows(card["trace"])
                contact["counter_windows"] = windows
                if windows:
                    contact["sampled_first_ft"] = contact["first_departure_bracket_ft"]
                    contact["sampled_final_ft"] = contact.get("final_departure_bracket_ft")
                    contact["first_departure_bracket_ft"] = j["measured"]["roll_bracket_ft"]
                    contact["first_liftoff_kias"] = j["measured"]["liftoff_kias"]
                    contact["first_roll_ft"] = j["measured"]["roll_ft"]
                    if (contact["sampled_final_ft"] and
                            windows[-1]["ft"][1] > contact["sampled_final_ft"][1]):
                        contact["final_departure_bracket_ft"] = windows[-1]["ft"]
                        contact["final_departure_kias"] = sum(windows[-1]["kias"]) / 2.
            faults.extend(recorder["failures"])
        faults.extend(capture_faults)
        faults.extend(k for k, limit in limits.items() if distance.outside(errors[k], limit))
        frame_pct = recorder.get("roll_error_pct") if card["version"] in range(135, VERSION + 1) else None
        distances = distance.compare(errors, frame_pct)
        distances.update(saved_limits_pct=prior, saved_status=card["status"], rescored_status=j["status"])
        results.append(dict(run=name, field=field, point=point, day=day, errors=errors, failures=faults,
                            contact=contact, distances=distances))
        if kind == "landing" and "_impact" in card:
            impact = touchdown_frames.compare(card["trace"], card["_impact"])
            results[-1]["impact"] = impact
            if impact["peak_g"] > touchdown_frames.LIMIT_G:
                faults.append("flight-loop touchdown load")
        if kind == "takeoff" and "measured" in j:
            # The published liftoff speed can be reached after the first
            # departure. Preserve both measurements without moving the gate.
            m = j["measured"]
            results[-1]["speeds"] = dict(liftoff_kias=m["liftoff_kias"], crossing_kias=m["crossing_kias"],
                                        target_liftoff_kias=reference["liftoff_kias"],
                                        target_crossing_kias=reference["crossing_kias"],
                                        ft_at_book_liftoff_kias=m["ft_at_book_liftoff_kias"],
                                        accel_error_pct=m["accel_error_pct"])
        if kind == "landing" and card["version"] in range(133, VERSION + 1):
            results[-1]["rollout"] = rollout_evidence(j)
            if j["version"] in range(135, VERSION + 1) and "roll_error_pct" in recorder:
                results[-1]["rollout"]["frame_roll_ft"] = j["recorder"]["brake_roll_ft"]
                results[-1]["rollout"]["frame_skid"] = j["recorder"]["brake_skid"]
                faults.extend(check_skid(j, brake_profile))
    if not results:
        raise ValueError("No verification runs")
    def series(days, field="KCDW"):
        points = ("takeoff-3150", "takeoff-2600")
        if field == "KCDW":
            points += ("landing-100", "landing-50")
        rows = [r for r in results if r["field"] == field]
        available = {(r["point"], r["day"]) for r in rows}
        missing = sorted(set(product(points, days)) - available)
        failed = [r["run"] for r in rows if (field != "KCDW" or r["day"] in days) and r["failures"]]
        return dict(passed=not screen_only and not missing and not failed, missing=missing, failed=failed)

    return dict(aircraft=identity[0], version=identity[1], pilot=identity[2], brake_profile=brake_profile,
                light_rotation=rotation, interpolate_cue=interpolated,
                distance_limits_pct=distance.LIMITS, previous_limits_pct=distance.PREVIOUS,
                original_conditions=series(("ISA", "30")), extended=series(("ISA", "30", "5", "22")),
                independent=series(("ISA", "30"), "KMMU"), holdout=series(("ISA", "30"), "KTEB"),
                westchester=series(("ISA", "30"), "KHPN"), newark=series(("ISA", "30"), "KEWR"),
                elevated=series(("ISA", "30"), "KSLC"),
                runs=results, diagnostics=diagnostics)


def load_session(root, *continuations, screens=None, require_impacts=False):
    """Allow a long matrix to cross restarts. Require evidence in each requested directory."""
    seen = set()
    for source in (root, *continuations):
        found = False
        takeoff_impacts = {}
        samples = touchdown_frames.records(source, required=require_impacts, takeoff_impacts=takeoff_impacts)
        for path in sorted(source.glob("*/*.json")):
            if path.name in ("takeoff.json", "landing.json"):
                name = path.parent.name
                if name in seen:
                    raise ValueError(f"Duplicate run {name}")
                seen.add(name)
                card = json.loads(path.read_bytes())
                # Never accept a self-reported observer peak from a saved card.
                card.pop("_impact", None)
                card.pop("_takeoff_impacts", None)
                if path.stem == "takeoff" and name in takeoff_impacts:
                    card["_takeoff_impacts"] = takeoff_impacts[name]
                if path.stem == "landing" and name in samples:
                    card["_impact"] = samples[name]
                if screens is not None and card.get("screen"):
                    # A warm session can contain development aircraft and a
                    # normal-speed matrix. Validate and list every screen.
                    review = evaluate([(name, path.stem, card)], screen_only=True)
                    screens.append(dict(aircraft=review["aircraft"], pilot=review["pilot"],
                                        **review["runs"][0]))
                    continue
                found = True
                yield name, path.stem, card
        if not found:
            raise ValueError(f"No runway evidence in {source}")


def passed(report, required=()):
    """Check all observed fields and every extra run, including repeats."""
    primary = "original_conditions" if report["pilot"] == "original" else "extended"
    fields = {"KMMU": "independent", "KTEB": "holdout", "KEWR": "newark", "KHPN": "westchester",
              "KSLC": "elevated"}
    observed = {r["field"] for r in report["runs"]}
    return (report[primary]["passed"] and not any(r["failures"] for r in report["runs"])
            and all(report[key]["passed"] for field, key in fields.items()
                    if field in observed or key in required))


def compare_brakes(cards, required=()):
    """Compare complete landing series against exactly the same departures."""
    shared, landings = [], {"standard": [], "gradual": []}
    whole, timed = [], []
    seen = set()
    for name, kind, card in cards:
        if name in seen or card["pilot_profile"] != "later":
            raise ValueError(f"{name}: invalid pilot or duplicate run")
        seen.add(name)
        if kind == "takeoff" and card.get("interpolate_cue"):
            if card.get("light_rotation") != "whole":
                raise ValueError(f"{name}: timed comparison requires whole-knot departures")
            timed.append((name, kind, card))
        elif kind == "takeoff" and card.get("light_rotation") == "whole":
            whole.append((name, kind, card))
        elif kind == "takeoff":
            shared.append((name, kind, card))
        elif kind == "landing" and card.get("brake_profile", "standard") in landings:
            landings[card.get("brake_profile", "standard")].append((name, kind, card))
        else:
            raise ValueError(f"{name}: unrecognized braking comparison")
    if not shared or not all(landings.values()):
        raise ValueError("Need departures and both brake profiles")
    reports = {p: evaluate(shared + flights) for p, flights in landings.items()}
    # The second rotation series must supply its own complete set of
    # departures, including heavy controls and every independent field.
    if whole:
        reports["whole"] = evaluate(whole + landings["gradual"])
    if timed:
        reports["timed"] = evaluate(timed + landings["gradual"])
    for report in reports.values():
        report["passed"] = passed(report, required)
    return dict(passed=all(r["passed"] for r in reports.values()), flights=len(seen),
                shared_departures=len(shared), whole_departures=len(whole), timed_departures=len(timed),
                braking=reports)


def compare_pilots(cards, required=(), replay=None):
    """Score both matrices separately, including mixed-pilot repeat folders."""
    groups = {"original": [], "revised": []}
    scripts = {}
    seen = set()
    for name, kind, card in cards:
        profile = card["pilot_profile"]
        if profile not in groups or name in seen:
            raise ValueError(f"{name}: invalid pilot or duplicate run")
        seen.add(name)
        digest = distance.pilot_id(kind, card["script_sha256"])
        if scripts.setdefault(kind, digest) != digest:
            raise ValueError(f"{name}: mixed {kind} drivers")
        groups[profile].append((name, kind, card))
    reports = {p: evaluate(group, replay) for p, group in groups.items()}
    if len({(r["aircraft"], r["version"]) for r in reports.values()}) != 1:
        raise ValueError("Pilots flew different aircraft or versions")
    for p, report in reports.items():
        # Only the revised pilot is scheduled for independent fields.
        report["passed"] = passed(report, required if p == "revised" else ())
    runs = [row for report in reports.values() for row in report["runs"]]
    return dict(passed=all(r["passed"] for r in reports.values()), runs_scored=len(runs),
                runs_failed=sum(bool(r["failures"]) for r in runs), pilots=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("--continuation", action="append", default=[], type=Path,
                        help="Additional runs of the same aircraft and scripts. Run names must be unique.")
    parser.add_argument("--separate-screens", action="store_true",
                        help="Check and list accelerated takeoffs separately. Require normal runs in each session.")
    parser.add_argument("--both-pilots", action="store_true",
                        help="Require both pilot matrices. Require extra fields on the revised pilot.")
    parser.add_argument("--compare-brakes", action="store_true",
                        help="Check standard and gradual landings separately with shared later-pilot departures")
    parser.add_argument("--require-independent", action="store_true", help="Also require KMMU at ISA and 30 C")
    parser.add_argument("--require-holdout", action="store_true", help="Also require KTEB at ISA and 30 C")
    parser.add_argument("--require-newark", action="store_true", help="Also require KEWR at ISA and 30 C")
    parser.add_argument("--require-impacts", action="store_true",
                        help="Require an independent post-flight-model peak for every landing")
    parser.add_argument("--require-westchester", action="store_true", help="Also require KHPN at ISA and 30 C")
    parser.add_argument("--require-elevated", action="store_true", help="Also require KSLC at ISA and 30 C")
    parser.add_argument("--replay", choices=tuple(k for k in SCHEDULES if k),
                        help="Replay a specific earlier calibration, without changing the acceptance limits")
    args = parser.parse_args()
    try:
        required = {key for key in ("independent", "holdout", "newark", "westchester", "elevated")
                    if getattr(args, "require_" + key)}
        screens = [] if args.separate_screens else None
        cards = load_session(args.session, *args.continuation, screens=screens, require_impacts=args.require_impacts)
        if args.compare_brakes:
            if args.both_pilots or args.replay:
                parser.error("Compare brake profiles separately from pilot and historical replays")
            report = compare_brakes(cards, required)
            ok = report["passed"]
        elif args.both_pilots:
            report = compare_pilots(cards, required, args.replay)
            ok = report["passed"]
        else:
            report = evaluate(cards, args.replay)
            ok = passed(report, required)
        if screens is not None:
            report["excluded_screens"] = screens
        report["passed"] = ok
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, RuntimeError, StopIteration) as exc:
        parser.error(f"Invalid or incomplete runway evidence ({exc})")
    raise SystemExit(int(not ok))
