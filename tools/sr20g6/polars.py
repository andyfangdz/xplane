"""Optional high-angle section lift adjustment for a staged local SR20 G6.

After airframe.convert(path), package.build can call
    inputs.update(polars.convert(xp, path, reduction=.065, advance_deg=.7))
before verify() and output hashing. derive() returns the three relative paths
and file contents in memory. convert() writes those files and changes only
the 18 main-wing foil references. Never write these to X-Plane/Airfoils.

See https://developer.x-plane.com/manuals/airfoil_maker/ for lift parameters
and aircraft-local lookup. The 1110 record layout and curve equations here
were checked against the two exact Laminar files below. Airfoil Maker can
regenerate the tables from parameters, losing hand-shaped portions. Rebuild
from the pinned sources instead. This is a simulator sensitivity experiment,
not measured section data. Recheck all flap settings, approach and climb.
"""
import hashlib
from math import log
from pathlib import Path


STANDARD = "NACA 2412 (popular).afl"
CUFF = "NACA 2412 (popular) cuffed.afl"
LOCAL = {STANDARD: "SR20G6 2412.afl", CUFF: "SR20G6 2412 cuffed.afl"}
AILERON = "SR20G6 2412 aileron.afl"
SOURCES = {
    "Airfoils/" + STANDARD: "8641ff5427da30b64aa7f3e850df142e4ca3b604165aa866755ab44d4da38dc1",
    "Airfoils/" + CUFF: "ada8667cf431e4a013c506df7f20f029b5cf04601d1ce96171239e22f85f40ce",
}


def _patch(source: bytes, reduction: float, advance_deg: float, *, aileron=False) -> bytes:
    if not .03 <= reduction <= .11 or not 0 <= round(advance_deg, 1) <= 1.2:
        raise ValueError("Use a 3 to 11% peak reduction and 0 to 1.2 degrees of stall advance")
    if abs(advance_deg - round(advance_deg, 1)) > 1e-8:
        raise ValueError("The stall must fall on the 0.1-degree polar grid")
    rows = source.splitlines(keepends=True)
    if rows[1].strip() != b"1110 Version" or len(rows) != 20 + 723 * int(rows[19]):
        raise ValueError("Expected an AFL 1110 file with 721 samples per Reynolds number")
    for block in range(20, len(rows), 723):
        fields = rows[block].split()
        if len(fields) != 25 or rows[block+1].strip() != b"alpha cl cd cm:":
            raise ValueError("Unexpected AFL 1110 Reynolds table")
        # Re, slope, intercept, negative and positive stall, end of the
        # linear range, approach curvature, max lift, then two drops and
        # the exponent governing the second drop down to 20 degrees.
        _, slope, intercept, _, stall, linear, _, peak, jump, fall_power, fall = map(float, fields[:11])
        table = range(block+2, block+723)
        original = {float(rows[i].split()[0]): float(rows[i].split()[1]) for i in table}
        if original[stall] != peak or abs(peak-jump-fall-original[20]) > .00001:
            raise ValueError("Peak or post-stall metadata disagrees with the lift table")
        stall = round(stall-advance_deg, 1)
        peak, jump, fall = (round(v * (1-reduction), 5) for v in (peak, jump, fall))
        # A finite lift step in the standard section makes the loss from
        # one newly separated element abrupt. Spread it over the existing
        # post-peak curve, preserving peak angle, CLmax and lift at 20 deg.
        # The cuff already has a continuous peak.
        fall, jump = round(fall + jump, 5), 0.
        if aileron:
            # Retain the standard Reynolds-dependent CLmax. Borrow the
            # cuff's four-degree delay and 5% decline to 20 degrees.
            stall += 4.
            fall = round(.05 * peak, 5)
        # Match the original attached slope at the join and flatten at
        # the new maximum. The lowest-Re polar starts bending at 6 deg.
        # Fit through its original 7 deg point to retain all samples below.
        # Move the original 8 and 10 degree breakpoints to 7 and 8.
        # This widens the transition without changing the cruise slope.
        linear = {6.: 6., 8.: 7., 10.: 8.}[linear]
        height = peak - (intercept + slope * linear)
        width = stall - linear
        power = slope * width / height
        if linear < 7:
            power = log((peak-original[7])/height) / log((stall-7)/width)
        power = round(power, 5)
        if power <= 1:
            raise ValueError("Requested lift curve would turn sharply at stall")
        for j, value in ((4, stall), (5, linear), (6, power), (7, peak), (8, jump), (10, fall)):
            fields[j] = b"%.5f" % value
        rows[block] = b" ".join(fields) + rows[block][len(rows[block].rstrip()):]
        for i in table:
            alpha, old, _, _ = rows[i].split()
            a = float(alpha)
            if a <= max(7., linear) or a >= 30:
                continue
            if a <= stall:
                cl = peak - height * ((stall-a)/width)**power
                # Five-place precision can otherwise move the first peak
                # one or two grid cells forward on the low-Re tables.
                if a < stall:
                    cl = min(cl, peak-.00001)
            elif a <= 20:
                cl = peak - jump - fall * ((a-stall)/(20-stall))**fall_power
            elif aileron:
                # Smoothly join the unchanged deep-stall data at 30 degrees.
                u = (a-20)/10
                cl = peak - fall + (original[30] - (peak-fall)) * u*u*(3-2*u)
            else:
                # Blend the reduction out between 20 and 30 deg. Zero
                # endpoint slopes avoid a second peak in the cuff table.
                u = (30-a)/10
                cl = float(old) * (1 - reduction * u*u*(3-2*u))
            row = rows[i]
            start = row.index(old, row.index(alpha)+len(alpha))
            rows[i] = row[:start] + (b"%.5f" % cl) + row[start+len(old):]
    return b"".join(rows)


def derive(xp: Path, *, reduction=.10, advance_deg=1.) -> dict[str, bytes]:
    """Generate three named local foils from the two pinned library inputs."""
    result = {}
    for relative, expected in SOURCES.items():
        source = (xp / relative).read_bytes()
        if hashlib.sha256(source).hexdigest() != expected:
            raise ValueError(f"Unrecognized Laminar airfoil: {relative}")
        result["Airfoils/" + LOCAL[Path(relative).name]] = _patch(source, reduction, advance_deg)
        if Path(relative).name == STANDARD:
            result["Airfoils/" + AILERON] = _patch(source, reduction, advance_deg, aileron=True)
    return result


def _references(acf: bytes) -> bytes:
    expected = {
        f"P _wing/{wing}/_afl_file_{slot} ".encode():
            CUFF if wing >= 6 or (wing >= 4 and slot == 3) else STANDARD
        for wing in range(2, 8) for slot in range(1, 4)
    }
    rows = acf.splitlines(keepends=True)
    for i, row in enumerate(rows):
        parts = row.split(maxsplit=2)
        if len(parts) != 3 or not parts[1].startswith(b"_wing/") or b"/_afl_file_" not in parts[1]:
            continue
        prefix = b" ".join(parts[:2]) + b" "
        name = expected.pop(prefix, None)
        if name is None:
            if parts[2].strip() in (STANDARD.encode(), CUFF.encode()):
                raise ValueError("Unexpected or repeated wing airfoil reference")
            continue
        if row.rstrip() != prefix + name.encode():
            raise ValueError(f"Unexpected source for {prefix!r}")
        # Panels 4 and 5 carry the ailerons. Keep the root and tip
        # assignments, changing only the intervening section on each side.
        local = LOCAL[name]
        if prefix in (b"P _wing/4/_afl_file_2 ", b"P _wing/5/_afl_file_2 "):
            local = AILERON
        rows[i] = prefix + local.encode() + row[len(row.rstrip()):]
    if expected:
        raise ValueError("Missing wing airfoil references")
    return b"".join(rows)


def convert(xp: Path, path: Path, *, reduction=.10, advance_deg=1.) -> dict[str, str]:
    """Apply once to a fresh local stage. Return source hashes for the build manifest."""
    if path.resolve().is_relative_to((xp / "Aircraft").resolve()):
        raise ValueError("Stage outside Aircraft")
    acf = path / "SR20_G6.acf"
    updated = _references(acf.read_bytes())
    files = derive(xp, reduction=reduction, advance_deg=advance_deg)
    (path / "Airfoils").mkdir()
    for relative, data in files.items():
        (path / relative).write_bytes(data)
    acf.write_bytes(updated)
    return dict(SOURCES)
