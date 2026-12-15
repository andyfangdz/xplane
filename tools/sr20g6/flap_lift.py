"""Flap lift of the SR20 planform from a vortex lattice, independent of X-Plane.

The wing and stabilizer panels are the aircraft file's (feet). Flap and elevator
deflection turn the local camber line. A lattice has no viscosity, so the
deflection is scaled by an effectiveness. Typical single-slotted flaps manage
about 0.8 at 16 degrees and 0.68 at 32 degrees; these are general engineering
values, not SR20 data, and are uncertain by about 0.08. NACA Report 732, figure
13, reads as 0.72 to 0.74 and 0.57 to 0.62 for a slotted flap of 0.2566 chord.
Run it to print the increments airframe.md quotes.
"""
from math import cos, pi, radians, sin, tan

import numpy as np

AREA, CHORD = 144.9, 3.975  # ft2, ft (AMM 6-00)
CG = np.array([0., 0., .552])  # ft aft of the datum at FS 139.5; FS 146.12
EFFECTIVENESS = {16: (.72, .80, .88), 32: (.60, .68, .76)}
# x, y, z of the root quarter chord, span, chords, sweep, incidence, dihedral,
# stations, control chord ratio, share of the span without it.
PANELS = {
    "inner": (0, -1.29, .4, 10.7, 5., 3.6, .2, 2, 5.5, 18, .2895, 1 / 6),
    "middle": (10.6507, -.26445, .44, 5.6, 3.7, 2.9, .3, 1, 5.5, 8, 0, 0),
    "tip": (16.225, .27229, .47, 2.85, 2.9, 1.45, 17, 0, 5.5, 6, 0, 0),
    "tail": (0, 0, 13., 6.4, 2.6, 1.7, 4, .8, 0, 14, .2809, 0),
}
CHORDWISE = 10


def lattice(flap, elevator, tail):
    """Bound-vortex ends, control points and normals of both sides."""
    ends, points, normals, on_tail = [], [], [], []
    for name, (x, y, z, span, root, tip, sweep, incidence, dihedral, stations, ratio, inboard) in PANELS.items():
        if name == "tail" and not tail:
            continue
        up, turn = radians(dihedral), elevator if name == "tail" else flap
        for j in range(stations):
            def section(u):
                return np.array([x + u*span*cos(up), y + u*span*sin(up), z + u*span*tan(radians(sweep))]), \
                    root + (tip - root)*u
            (a, ca), (b, cb), (m, cm) = (section((j + s) / stations) for s in (0, 1, .5))
            moving = ratio if (j + .5) / stations >= inboard else 0
            for i in range(CHORDWISE):
                tilt = radians(incidence)

                def at(point, chord, share):
                    aft = (share - .25) * chord
                    return point + [0, -aft*sin(tilt), aft*cos(tilt)]
                # Share of this panel behind the hinge.
                behind = min(1., max(0., i + 1 - CHORDWISE*(1 - moving))) if moving else 0.
                slope = tilt + radians(turn) * behind
                across = (b - a) / np.linalg.norm(b - a)
                normal = np.cross([0, -sin(slope), cos(slope)], across)
                left, right = at(a, ca, (i + .25) / CHORDWISE), at(b, cb, (i + .25) / CHORDWISE)
                point = at(m, cm, (i + .75) / CHORDWISE)
                flip = np.array([-1, 1, 1])
                for p, q, c, n in ((left, right, point, normal), (right*flip, left*flip, point*flip, normal*flip)):
                    ends.append((p, q))
                    points.append(c)
                    normals.append(n / np.linalg.norm(n) * (1 if n[1] > 0 else -1))
                    on_tail.append(name == "tail")
    ends = np.array(ends)
    return ends[:, 0], ends[:, 1], np.array(points), np.array(normals), np.array(on_tail)


def influence(points, left, right, wake):
    """Velocity at each point from each unit horseshoe vortex."""
    def safe(value):
        return np.where(np.abs(value) < 1e-9, np.inf, value)

    def trailing(start):
        r = points[:, None] - start[None]
        n = np.linalg.norm(r, axis=2)
        return np.cross(np.broadcast_to(wake, r.shape), r) / safe(n * (n - r @ wake))[..., None]
    r1, r2 = points[:, None] - left[None], points[:, None] - right[None]
    n1, n2 = np.linalg.norm(r1, axis=2), np.linalg.norm(r2, axis=2)
    bound = np.cross(r1, r2) * ((n1 + n2) / safe(n1*n2*(n1*n2 + np.einsum("ijk,ijk->ij", r1, r2))))[..., None]
    return (bound + trailing(right) - trailing(left)) / (4*pi)


def solve(alpha, flap=0., elevator=0., tail=True):
    """Lift and moment (about the CG, nose up) coefficients of wing and tail."""
    left, right, points, normals, on_tail = lattice(flap, elevator, tail)
    stream = np.array([0, sin(radians(alpha)), cos(radians(alpha))])
    strength = np.linalg.solve(np.einsum("ijk,ik->ij", influence(points, left, right, stream), normals),
                               -normals @ stream)
    middle = (left + right) / 2
    speed = stream + np.einsum("ijk,j->ik", influence(middle, left, right, stream), strength)
    force = 2 * strength[:, None] * np.cross(speed, right - left) / AREA
    lift = force @ [0, stream[2], -stream[1]]
    moment = np.cross(middle - CG, force)[:, 0] / CHORD
    return dict(wing=lift[~on_tail].sum(), tail=lift[on_tail].sum(),
                wing_moment=moment[~on_tail].sum(), tail_moment=moment[on_tail].sum())


def increment(flap, effectiveness, alpha=5.):
    clean, down = solve(alpha), solve(alpha, flap * effectiveness)
    return {key: down[key] - clean[key] for key in clean}


if __name__ == "__main__":
    slope = {k: v - solve(5.)[k] for k, v in solve(6.).items()}
    print("per degree of angle of attack", {k: round(float(v), 4) for k, v in slope.items()})
    for flap, values in EFFECTIVENESS.items():
        for value in values:
            print(flap, value, {k: round(float(v), 3) for k, v in increment(flap, value).items()})
