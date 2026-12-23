"""First-hit checks on the SR20's active OBJ8 manipulators.

Interpret the transform subset in the pinned donor. This is a two-sided,
mathematical ray test, independent of the cursor and panel rendering.
"""
from math import radians, cos, sin, sqrt
import re


def minus(a, b):
    return (a[0]-b[0], a[1]-b[1], a[2]-b[2])


def plus(a, b):
    return (a[0]+b[0], a[1]+b[1], a[2]+b[2])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def scale(a, f):
    return (f*a[0], f*a[1], f*a[2])


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def rotated(v, axis, degrees):
    a = radians(degrees)
    axis = scale(axis, 1/sqrt(dot(axis, axis)))
    extra = plus(scale(cross(axis, v), sin(a)), scale(axis, dot(v, axis)*(1-cos(a))))
    return plus(scale(v, cos(a)), extra)


def keyed(keys, value):
    keys = sorted(keys)
    for (lo, *a), (hi, *b) in zip(keys, keys[1:]):
        if value <= hi and lo < hi:
            t = max(0, (value-lo)/(hi-lo))
            return tuple(x+t*(y-x) for x, y in zip(a, b))
    return keys[-1][1:]


def transform(v, stack):
    for axis, val in reversed(stack):
        v = rotated(v, axis, val[0]) if axis else plus(v, val)
    return v


def intersect(eye, ray, a, b, c):
    """Möller–Trumbore distance in units of the original vector."""
    e, f = minus(b, a), minus(c, a)
    h = cross(ray, f)
    d = dot(e, h)
    if abs(d) < 1e-12:
        return None
    s = minus(eye, a)
    u = dot(s, h)/d
    if u < -1e-8 or u > 1.00000001:
        return None
    q = cross(s, e)
    v = dot(ray, q)/d
    if v < -1e-8 or u+v > 1.00000001:
        return None
    t = dot(f, q)/d
    return t if t > 0 else None


class Target:
    def __init__(self, command, points):
        self.command = command
        self.points = points
        self.bounds = tuple((min(c), max(c)) for c in zip(*points))
        self.center = tuple(.5*(lo+hi) for lo, hi in self.bounds)

    def hit(self, eye, ray):
        near, far = 0., float("inf")
        for (lo, hi), start, delta in zip(self.bounds, eye, ray):
            if abs(delta) < 1e-12:
                if not lo <= start <= hi:
                    return
            else:
                x, y = (lo-start)/delta, (hi-start)/delta
                near = max(near, min(x, y))
                far = min(far, max(x, y))
                if near > far+1e-8:
                    return
        return min((t for i in range(0, len(self.points), 3)
                    if (t := intersect(eye, ray, *self.points[i:i+3])) is not None), default=None)


def pick(targets, eye, aim):
    ray = minus(aim, eye)
    return min(((d, t.command) for t in targets if (d := t.hit(eye, ray)) is not None), default=(None, None))


def active(text, state):
    vertices, indices, frames = [], [], []
    stack, showing, current = [], True, None
    for line in text.splitlines():
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        op, *args = words
        if op == "VT":
            vertices.append(tuple(map(float, args[:3])))
        elif op in ("IDX", "IDX10"):
            indices.extend(map(int, args))
        elif op == "ANIM_begin":
            frames.append((stack.copy(), showing))
        elif op == "ANIM_end":
            stack, showing = frames.pop()
        elif op in ("ANIM_hide", "ANIM_show"):
            v = state.get(args[2], 0.)
            inside = float(args[0]) <= v <= float(args[1])
            showing &= inside == (op == "ANIM_show")
        elif op in ("ANIM_rotate_begin", "ANIM_trans_begin"):
            axis, ref, keys = tuple(map(float, args[:-1])), args[-1], []
        elif op in ("ANIM_rotate_key", "ANIM_trans_key"):
            keys.append(tuple(map(float, args)))
        elif op in ("ANIM_rotate_end", "ANIM_trans_end"):
            stack.append((axis, keyed(keys, state.get(ref, 0.))))
        elif op in ("ANIM_trans", "ANIM_rotate"):
            translate = op == "ANIM_trans"
            n = 3 if translate else 1
            axis = () if translate else tuple(map(float, args[:3]))
            rest = args[len(axis):]
            a, b = tuple(map(float, rest[:n])), tuple(map(float, rest[n:n*2]))
            if len(rest) == 2*n and a == b:
                stack.append((axis, a))
            elif len(rest) == 2*n+3:
                k = [(float(rest[-3]), *a), (float(rest[-2]), *b)]
                stack.append((axis, keyed(k, state.get(rest[-1], 0.))))
            else:
                raise ValueError(line)
        elif op.startswith("ANIM_"):
            raise ValueError(line)
        elif op == "ATTR_manip_none":
            current = None
        elif op.startswith("ATTR_manip_") and op != "ATTR_manip_wheel":
            current = args[1] if op in ("ATTR_manip_command", "ATTR_manip_command_knob") else line.strip()
        elif op == "TRIS" and current and showing:
            i, n = map(int, args)
            yield Target(current, [transform(vertices[k], stack) for k in indices[i:i+n]])
    if frames:
        raise ValueError("Unclosed animation group")


def eyes(root):
    acf = {k: float(v) for k, v in re.findall(r"(?m)^P (\S+) (-?\d+(?:\.\d+)?)$", (root/"SR20_G6.acf").read_text())}
    mount = tuple(acf[f"_obja/3/_v10_att_{x}_acf_prt_ref"]*.3048 for x in "xyz")
    desktop = tuple(acf[f"acf/_pe_xyz/{i}"]*.3048 for i in range(3))
    vr = (root/"SR20_G6_vrconfig.txt").read_text()
    reference = (0., *map(float, re.search(r"REF_POINT_ACF +(.+)", vr)[1].split()))
    seat = tuple(map(float, re.search(r"PRESET_XYZ +(.+)", vr)[1].split()))
    return minus(desktop, mount), minus(plus(reference, seat), mount)
