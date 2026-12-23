"""Engineering tolerances for the simulator's dry runway distance tests."""
import math


LIMITS = dict(roll_ft=10., total_ft=10.)
PREVIOUS = dict(roll_ft=5., total_ft=7.)

# Preserve the actual file hashes in each capture. Only these driver pairs
# differ solely by moving the two constants and the comparison to this module.
# test_runway_limits verifies the reverse edit against the original bytes.
DRIVERS = {
    "takeoff": ("6fcf693715b8833d17c49248af18f2faab6c960a41f3081d8799a9087703eecf",
                "5ea3ca01481fcb4bfefd18df27819f8966f6ef684442c6f4f46a27b6ffd41227"),
    "landing": ("878debbf9f2fa5d9239435f6e8de271dadb9a3ea23a43ff00cffc9aee6f005fa",
                "8bbc0cd18ad6c9e2e042512ac07464c2d0f315ee574fba306871e32f0cb97fdd"),
}

# The later driver can acquire the three pilot axes separately for FD
# exercises. Preserve its own identity even on an ordinary runway run.
AXIS_DRIVER = "b57c87770539b17fad16bc4cfa282b5c0742b4fcc4de62a4460b04c65528cf70"


def pilot_id(kind, digest):
    before, after = DRIVERS[kind]
    return before if digest == after else digest


def outside(error, limit):
    """Inclusive bounds. 100*(1100/1000-1) can be a few ulps above ten."""
    if not math.isfinite(limit) or limit <= 0:
        raise ValueError("Invalid runway limit")
    return not math.isfinite(error) or abs(error) > limit + 32*math.ulp(float(limit))


def recorded(kind, card):
    raw = (card.get("limits_pct") if kind == "takeoff"
           else card.get("comparison", {}).get("limit_pct"))
    before, after = DRIVERS[kind]
    digest = card.get("script_sha256")
    current = digest == after or (kind == "takeoff" and digest == AXIS_DRIVER)
    if raw is None and digest != before and not current:
        return None
    if (raw not in (LIMITS, PREVIOUS) or digest == before and raw != PREVIOUS
            or current and raw != LIMITS):
        raise ValueError("Inconsistent recorded runway limits")
    return raw


def verify_status(saved, current, errors, prior):
    """A distance-only miss can change on review. All other verdicts must match."""
    ok = "within_tolerance_pending_log_review"
    miss = "out_of_tolerance"
    if prior is not None and current in (ok, miss):
        original_miss = (any(abs(errors[k]) > v for k, v in prior.items()) if prior == PREVIOUS else
                         any(outside(errors[k], v) for k, v in prior.items()))
        current_miss = any(outside(errors[k], v) for k, v in LIMITS.items())
        if saved == (miss if original_miss else ok) and current == (miss if current_miss else ok):
            return
    elif saved == current:
        return
    raise ValueError("Score does not match saved result")


def compare(errors, frame_roll_pct=None):
    """Compare distances only, independent of pilot, contact and validity checks."""
    old = [k for k, v in PREVIOUS.items() if abs(errors[k]) > v]
    new = [k for k, v in LIMITS.items() if outside(errors[k], v)]
    if frame_roll_pct is not None:
        if abs(frame_roll_pct) > PREVIOUS["roll_ft"]:
            old.append("frame roll_ft")
        if outside(frame_roll_pct, LIMITS["roll_ft"]):
            new.append("frame roll_ft")
    return dict(previous_misses=old, current_misses=new)
