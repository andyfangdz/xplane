"""Paint over SR22 equipment that the SR20 G6 lacks. See exterior_paint.md for the sources."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

if __package__:
    from .geometry import ALBEDO, unit, vt
else:
    from geometry import ALBEDO, unit, vt


EXTERIOR = "objects/SR22_exterior.obj"
COLOUR = "objects/ext.png"
MATERIAL = "objects/ext_NML.png"
NORMALS = "064fa50b59eca67b60e2df2a2059da0b7c29f4802021550a783a9e51594a8847"
SIZE = 4096
SKIN = "TRIS\t106368 175845"
MARK = "# SR20 exterior paint"

# De-icing panels in atlas pixels. Each has the first and last column, the row
# of its edge at those columns, and the side of the skin it continues.
# Rows past the edge belong to the panel up to the end of the UV chart.
WINGS = (
    ("left inboard, upper", 2880, 4096, 363.2, 366.0, "upper", -1),
    ("right inboard, upper", 2896, 4096, 3189.7, 3186.7, "upper", 1),
    ("right outboard, upper", 2872, 3825, 896.7, 881.1, "upper", -1),
    ("left outboard, upper", 3142, 4096, 3348.8, 3364.5, "upper", -1),
    ("right inboard, lower", 0, 1190, 1600.0, 1594.4, "lower", 1),
    ("left inboard, lower", 0, 1200, 2571.0, 2576.8, "lower", -1),
    ("left outboard, lower", 0, 956, 1665.8, 1686.9, "lower", -1),
    ("right outboard, lower", 214, 1172, 2121.2, 2097.3, "lower", -1),
)
# One chart wraps round each stabilizer nose, so both edges are listed.
STABS = (
    ("left stabilizer", 2076, 2872, (1001.3, 999.9), (1046.2, 1058.1), 1),
    ("right stabilizer", 1884, 2680, (2795.5, 2785.6), (2754.6, 2723.9), -1),
)
# Outline of each fin panel, then two points on its aft edge.
FINS = (
    ("fin, left side", [(2645, 31), (2627, 31), (2618, 26), (2590, 60), (2425, 306), (2462, 310), (2488, 310)],
     (2640, 40), (2501, 280)),
    ("fin, right side", [(183, 3181), (198, 3181), (210, 3172), (225, 3195), (430, 3410), (412, 3420), (396, 3425)],
     (192, 3190), (385, 3410)),
)
# The panels go on over the elevator horns. Outline, and clean paint on the stabilizer chart.
HORNS = (
    ("left horn, upper", [(2934, 1320), (2936, 1346), (2925, 1350), (2917, 1358), (2910, 1368), (2907, 1378),
                          (2886, 1375), (2880, 1360), (2900, 1325)], (2200, 1075), "upper"),
    ("right horn, lower", [(3067, 2350), (3066, 2375), (3055, 2379), (3047, 2387), (3042, 2395), (3040, 2404),
                           (3016, 2399), (3012, 2385), (3040, 2352)], (2300, 935), "lower"),
    ("left horn, lower", [(3894, 2455), (3894, 2482), (3905, 2484), (3914, 2491), (3919, 2498), (3923, 2509),
                          (3946, 2505), (3950, 2490), (3925, 2455)], (2400, 935), "lower"),
    ("right horn, upper", [(449, 3403), (451, 3400), (472, 3400), (475, 3409), (482, 3423), (495, 3438),
                           (492, 3460), (470, 3460), (446, 3420)], (2500, 1075), "upper"),
)
# The landing lamp panel in the chin, including both outlines and its screws.
CHIN = [(1336, 2825), (1355, 2826), (1373, 2836), (1446, 2876), (1445, 2880), (1399, 2978), (1395, 2978),
        (1325, 2945), (1302, 2929), (1287, 2905), (1285, 2882), (1291, 2855), (1307, 2834), (1322, 2826)]
# Pixel box of each forward cowl duct on the skin, and the offset of clean paint with like wear.
DUCTS = (("right", (1845, 1950, 1500, 1560), (-150, -5)),
         ("left", (1332, 1436, 2678, 2742), (75, -45)))
# The donor's stall strips, and the new spans in metres from the centerline.
OLD_STRIPS = (1873, 2207, 3002, 3027)
STRIPS = ((0.93, 1.39), (3.23, 3.317))
STRIP_HALF, STRIP_HEIGHT = 0.010, 0.008


def pixels(vertices):
    return np.stack([vertices[..., 6]*SIZE, (1-vertices[..., 7])*SIZE], -1)


def edge_row(line, columns):
    x0, x1, y0, y1 = line
    return y0 + (columns-x0)*(y1-y0)/(x1-x0)


def raster(triangles, box):
    """Give texel masks with the normals and positions of the surface that uses them."""
    x0, x1, y0, y1 = box
    used = np.zeros((y1-y0, x1-x0), bool)
    where, normal = (np.zeros((y1-y0, x1-x0, 3)) for _ in range(2))
    uv = pixels(triangles)
    # A chart may sit one or more tiles away from the first.
    uv = uv - np.floor(uv.min(1, keepdims=True)/SIZE)*SIZE
    low, high = uv.min(1), uv.max(1)
    near = np.nonzero((low[:, 0] < x1) & (high[:, 0] > x0) & (low[:, 1] < y1) & (high[:, 1] > y0))[0]
    for k in near:
        (ax, ay), (bx, by), (cx, cy) = uv[k]
        area = (bx-ax)*(cy-ay) - (by-ay)*(cx-ax)
        if abs(area) < 1e-9:
            continue
        left, top = max(x0, int(low[k, 0]-.5)), max(y0, int(low[k, 1]-.5))
        right, bottom = min(x1, int(high[k, 0]+1.5)), min(y1, int(high[k, 1]+1.5))
        gx, gy = np.meshgrid(np.arange(left, right)+.5, np.arange(top, bottom)+.5)
        a = ((bx-gx)*(cy-gy) - (by-gy)*(cx-gx))/area
        b = ((cx-gx)*(ay-gy) - (cy-gy)*(ax-gx))/area
        inside = (a > -1e-9) & (b > -1e-9) & (a+b < 1+1e-9)
        if inside.any():
            weights = np.stack([a[inside], b[inside], 1-a[inside]-b[inside]], 1)
            rows, columns = np.nonzero(inside)
            at = rows+top-y0, columns+left-x0
            used[at] = True
            where[at] = weights @ triangles[k, :, :3]
            normal[at] = weights @ triangles[k, :, 3:6]
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-9)
    return used, where, normal


def outline(points, box, grow=0):
    x0, x1, y0, y1 = box
    image = Image.new("L", (x1-x0, y1-y0))
    ImageDraw.Draw(image).polygon([(x-x0, y-y0) for x, y in points], fill=1, outline=1)
    mask = np.asarray(image).astype(bool)
    for _ in range(grow):
        mask = spread(mask)
    return mask


def spread(mask):
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


def bleed(atlas, box, used, mask, steps=24):
    """Extend new paint past the chart edge, where filtering and mipmaps read it.

    Every chart grows at the same speed, so a neighbour's margin stays as it is.
    """
    x0, x1, y0, y1 = box
    view = atlas[y0:y1, x0:x1]
    known, ours = used.copy(), used & mask
    for _ in range(steps):
        grown, mine, paint = known.copy(), ours.copy(), view.copy()
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(known, step, axis)
            edge = [slice(None)]*2
            edge[axis] = 0 if step == 1 else -1
            near[tuple(edge)] = False
            take = near & ~grown
            source = take & np.roll(ours, step, axis)
            paint[source] = np.roll(view, step, axis)[source]
            mine |= source
            grown |= take
        known, ours = grown, mine
        view[:] = paint


def shade(up):
    """Share of the upper paint tone. The donor bakes a darker tone below the wing."""
    t = np.clip((up+.9)/1.8, 0, 1)
    return (t*t*(3-2*t))[..., None]


def reflect(atlas, rows, columns, flip=1):
    """Sample the donor at mirrored texels. Turn the normal map with it."""
    rows = np.clip(np.rint(rows).astype(int), 0, SIZE-1)
    columns = np.clip(np.rint(columns).astype(int), 0, SIZE-1)
    out = atlas[rows, columns].astype(float)
    if flip:
        out[..., 4] = 254 - out[..., 4]
    return out


def leading_edges(atlas, skin, everything):
    """Continue the paint of each surface round its leading edge.

    `skin` holds the fixed airframe, `everything` also the parts that must stay as they are.
    """
    donor = atlas.copy()
    tone = {"upper": [], "lower": []}
    for _, x0, x1, y0, y1, side, step in WINGS:
        columns = np.arange(x0+30, x1-30)
        base = np.rint(edge_row((x0, x1, y0, y1), columns)).astype(int)
        for k in range(6, 40):
            tone[side].append(donor[base - step*k, columns, :3])
    tone = {side: np.median(np.concatenate(rows), 0) for side, rows in tone.items()}
    if not (170 < tone["upper"].mean() < 240 and 100 < tone["lower"].mean() < 150):
        raise ValueError("Unexpected wing paint next to the de-icing panels")

    def paint(box, mask, source, side, up):
        x, _, y, _ = box
        rows, columns = np.nonzero(mask)
        new = source
        blend = tone["lower"] + (tone["upper"]-tone["lower"])*shade(up[mask])
        base = np.where(side[:, None], tone["upper"], tone["lower"])
        new[:, :3] *= blend/base
        atlas[rows+y, columns+x] = np.clip(np.rint(new), 0, 255)
        bleed(atlas, box, raster(everything, box)[0], mask)

    for name, x0, x1, y0, y1, side, step in WINGS:
        box = (x0, x1, int(min(y0, y1))-70, int(max(y0, y1))+70)
        used, where, normal = raster(skin, box)
        gy, gx = np.mgrid[box[2]:box[3], box[0]:box[1]]
        edge = edge_row((x0, x1, y0, y1), gx) - 3*step
        # The other wing's chart can start a few rows past the end of this one.
        span = where[..., 0] * (-1 if name.startswith("left") else 1)
        mask = used & (span > .7) & ((gy-edge)*step > 0) & (where[..., 2] < -.3)
        source = reflect(donor, (2*edge-gy)[mask], gx[mask])
        paint(box, mask, source, np.full(mask.sum(), side == "upper"), normal[..., 1])
    for _, x0, x1, lower, upper, step in STABS:
        box = (x0, x1, int(min(lower+upper))-40, int(max(lower+upper))+40)
        used, where, normal = raster(skin, box)
        gy, gx = np.mgrid[box[2]:box[3], box[0]:box[1]]
        low = edge_row((x0, x1, *lower), gx) - 3*step
        high = edge_row((x0, x1, *upper), gx) + 3*step
        mask = used & ((gy-low)*step > 0) & ((high-gy)*step > 0) & (where[..., 2] > 3.4)
        top = normal[..., 1] > 0
        source = reflect(donor, np.where(top, 2*high-gy, 2*low-gy)[mask], gx[mask])
        paint(box, mask, source, top[mask], normal[..., 1])
    for _, points, (x, y), side in HORNS:
        xs, ys = zip(*points)
        box = (min(xs)-30, max(xs)+30, min(ys)-30, max(ys)+30)
        used, _, normal = raster(everything, box)
        mask = used & outline(points, box, 2)
        rows, columns = np.nonzero(mask)
        source = donor[rows-rows.min()+y, columns-columns.min()+x].astype(float)
        paint(box, mask, source, np.full(len(rows), side == "upper"), normal[..., 1])
    for _, points, p, q in FINS:
        xs, ys = zip(*points)
        box = (max(0, min(xs)-60), max(xs)+60, max(0, min(ys)-40), max(ys)+40)
        used, where, _ = raster(skin, box)
        gy, gx = np.mgrid[box[2]:box[3], box[0]:box[1]]
        nx, ny = unit((q[1]-p[1], p[0]-q[0]))
        # Point from the panel into the painted side of the fin.
        if (np.mean(xs)-p[0])*nx + (np.mean(ys)-p[1])*ny > 0:
            nx, ny = -nx, -ny
        far = 4 - ((gx-p[0])*nx + (gy-p[1])*ny)
        mask = used & outline(points, box, 5) & (far > 0) & (where[..., 2] > 3.5)
        # Keep the painted joint between the fin and its cap.
        joint = donor[box[2]:box[3], box[0]:box[1], 5] < 60
        cap = np.maximum.accumulate(joint[::-1], 0)[::-1]
        mask &= ~(cap & (gy < p[1]+4))
        source = reflect(donor, (gy+2*far*ny)[mask], (gx+2*far*nx)[mask], flip=0)
        rows, columns = np.nonzero(mask)
        atlas[rows+box[2], columns+box[0]] = np.clip(np.rint(source), 0, 255)
        bleed(atlas, box, raster(everything, box)[0], mask)


def clone(atlas, box, mask, offset):
    """Copy nearby paint and spread the difference at the rim smoothly across it."""
    x0, x1, y0, y1 = box
    dx, dy = offset
    here = atlas[y0:y1, x0:x1].astype(float)
    there = atlas[y0+dy:y1+dy, x0+dx:x1+dx].astype(float)
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        raise ValueError("The paint patch reaches the edge of its box")
    gap = here - there
    rim = spread(mask) & ~mask
    # Average round each rim texel, or its single specks smear across the patch.
    clean = (~mask)[..., None].astype(float)
    total, weight = np.zeros_like(gap), np.zeros_like(clean)
    for shift in np.ndindex(9, 9):
        move = tuple(k-4 for k in shift)
        total += np.roll(gap*clean, move, (0, 1))
        weight += np.roll(clean, move, (0, 1))
    gap[rim] = (total/np.maximum(weight, 1))[rim]
    # Start from the mean rim so the relaxation only has to find the slope.
    gap[mask] = gap[rim].mean(0)
    odd = np.add.outer(np.arange(y1-y0), np.arange(x1-x0)) % 2 == 1
    for _ in range(1200):
        for half in (odd, ~odd):
            near = (np.roll(gap, 1, 0)+np.roll(gap, -1, 0)+np.roll(gap, 1, 1)+np.roll(gap, -1, 1))/4
            at = mask & half
            gap[at] += 1.9*(near[at]-gap[at])
    # The normal map is flat apart from fine grain, so take it unchanged.
    gap[..., 3:5] = 0
    atlas[y0:y1, x0:x1][mask] = np.clip(np.rint(there+gap), 0, 255)[mask]


def rim_of(vertices, triangles, box):
    """Find the closed edge of a hole in the cowl chart."""
    uv = pixels(vertices)
    x0, x1, y0, y1 = box
    corners = uv[triangles]
    near = ((corners > (x0-60, y0-60)) & (corners < (x1+60, y1+60))).any(1).all(1)
    key = {k: tuple(np.round((*vertices[k, :3], *uv[k]), 4)) for k in np.unique(triangles[near])}
    count, vertex = Counter(), {}
    for tri in triangles[near]:
        for a, b in zip(tri, np.roll(tri, -1)):
            count[frozenset((key[a], key[b]))] += 1
            vertex[key[a]] = a
    links = defaultdict(set)
    for edge, n in count.items():
        if n == 1 and len(edge) == 2 and all(x0 < p[3] < x1 and y0 < p[4] < y1 for p in edge):
            a, b = edge
            links[a].add(b)
            links[b].add(a)
    if not links or any(len(n) != 2 for n in links.values()):
        raise ValueError("Unexpected edge round a cowl duct")
    loop = [min(links)]
    while True:
        ahead = [p for p in links[loop[-1]] if p not in loop[-2:]]
        if not ahead or ahead[0] == loop[0]:
            break
        loop.append(ahead[0])
    if len(loop) != len(links):
        raise ValueError("Unexpected edge round a cowl duct")
    return [vertex[p] for p in loop], near


def ears(points):
    """Triangulate a simple outline, taking the best shaped corner first."""
    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    left = list(range(len(points)))
    if sum(turn((0, 0), points[a], points[b]) for a, b in zip(left, left[1:]+left[:1])) < 0:
        left.reverse()
    result = []
    while len(left) > 3:
        best = None
        for i, b in enumerate(left):
            a, c = left[i-1], left[(i+1) % len(left)]
            p, q, r = points[a], points[b], points[c]
            area = turn(p, q, r)
            if area <= 1e-6 or any(min(turn(p, q, points[k]), turn(q, r, points[k]), turn(r, p, points[k])) > -1e-9
                                   for k in left if k not in (a, b, c)):
                continue
            longest = max((u[0]-v[0])**2 + (u[1]-v[1])**2 for u, v in ((p, q), (q, r), (r, p)))
            if best is None or area/longest > best[0]:
                best = area/longest, i, (a, b, c)
        if best is None:
            raise ValueError("Cannot close a cowl duct")
        result.append(best[2])
        del left[best[1]]
    return result + [tuple(left)]


def facing(vertices, tri):
    """Order a triangle clockwise as seen from the side its normals point to."""
    a, b, c = (np.array(vertices[k][:3]) for k in tri)
    normal = sum(np.array(vertices[k][3:6]) for k in tri)
    return tri if np.cross(b-a, c-a) @ normal < 0 else (tri[0], tri[2], tri[1])


def close_duct(vertices, triangles, box):
    """Return the hidden duct triangles and the flush cowl skin that covers them."""
    loop, chart = rim_of(vertices, triangles, box)
    places = {k: tuple(np.round(vertices[k, :3], 4)) for k in np.unique(triangles)}
    rim = {places[k] for k in loop}
    span = vertices[loop, :3]
    corners = vertices[triangles][..., :3]
    near = ((corners > span.min(0)-.08) & (corners < span.max(0)+.08)).all((1, 2)) & ~chart
    touching = defaultdict(list)
    for i in np.nonzero(near)[0]:
        for k in triangles[i]:
            touching[places[k]].append(i)
    inner, front = set(), {i for p in rim for i in touching[p]}
    while front:
        inner |= front
        front = {j for i in front for k in triangles[i] if places[k] not in rim
                 for j in touching[places[k]]} - inner
    if not 100 < len(inner) < 260:
        raise ValueError(f"Unexpected cowl duct with {len(inner)} triangles")
    flat = pixels(vertices[loop])
    cover = [facing(vertices, tuple(loop[k] for k in ear)) for ear in ears([tuple(p) for p in flat])]
    return inner, cover, flat


def nose(wing, x):
    """Leading edge at one station: the foremost point and the skin 10 mm above and below."""
    pts = wing[..., :3]
    points = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        p, q = pts[:, a], pts[:, b]
        cut = (p[:, 0]-x)*(q[:, 0]-x) < 0
        t = ((x-p[cut, 0])/(q[cut, 0]-p[cut, 0]))[:, None]
        points.append((p[cut]+t*(q[cut]-p[cut]))[:, 1:])
    points = np.concatenate(points)
    if len(points) < 8:
        raise ValueError(f"No leading edge at {x:.3f} m")
    y, z = points[points[:, 1].argmin()]
    result = [(y, z)]
    for side in (1, -1):
        part = points[((points[:, 0]-y)*side >= 0) & (points[:, 1] < z+.08)]
        part = part[np.argsort((part[:, 0]-y)*side)]
        result.append((y+side*STRIP_HALF, float(np.interp(STRIP_HALF, (part[:, 0]-y)*side, part[:, 1]))))
    return result


def strip(wing, side, inner, outer):
    """A wedge along the leading edge, with ends that slope to the skin."""
    stations = np.linspace(inner, outer, max(2, round((outer-inner)/.08)+1))
    ends = min(.009, (outer-inner)/6)
    rows = []
    for i, x in enumerate(stations):
        (y, z), up, down = nose(wing, side*x)
        tip = x + (ends if i == 0 else -ends if i == len(stations)-1 else 0)
        # Set the base a little into the skin so no gap shows at the edges.
        rows.append(((side*tip, y, z-STRIP_HEIGHT), (side*x, up[0], up[1]+.001), (side*x, down[0], down[1]+.001)))
    faces = []
    for a, b in zip(rows, rows[1:]):
        faces += [(3009.5, (a[0], b[0], b[1], a[1])), (3018, (a[0], b[0], b[2], a[2]))]
    faces += [(3009.5, rows[0]), (3009.5, rows[-1])]
    middle = np.mean([p for row in rows for p in row[1:]], 0) + (0, 0, .02)
    vertices, triangles = [], []
    for row, face in faces:
        p = np.array(face)
        normal = np.cross(p[1]-p[0], p[2]-p[0])
        normal /= np.linalg.norm(normal)
        if normal @ (p.mean(0)-middle) < 0:
            normal = -normal
        first = len(vertices)
        for k, q in enumerate(p):
            u = 1890 + 627*(abs(q[0])-inner)
            v = row + (2 if k in (0, 1) and len(p) == 4 else -2)
            vertices.append((*q, *normal, u/SIZE, 1-v/SIZE))
        for k in range(1, len(p)-1):
            triangles.append(tuple(first+j for j in facing(vertices[first:], (0, k, k+1))))
    return vertices, triangles


def load(package):
    for name in (EXTERIOR, COLOUR, MATERIAL):
        path = package/name
        if path.resolve() != package.resolve()/name or path.stat().st_nlink > 1:
            raise ValueError("Refusing to paint a linked file")
    if ((package/"Cirrus SR22.acf").exists()
            or sha256((package/COLOUR).read_bytes()).hexdigest() != ALBEDO
            or sha256((package/MATERIAL).read_bytes()).hexdigest() != NORMALS):
        raise ValueError("Unknown exterior paint. Review the UV layout.")
    # One array with colour in 0-2, the normal in 3-4, metalness in 5 and gloss in 6.
    colour, material = (Image.open(package/name) for name in (COLOUR, MATERIAL))
    if (colour.mode, material.mode, colour.size, material.size) != ("RGB", "RGBA", (SIZE,)*2, (SIZE,)*2):
        raise ValueError("Unexpected paint format")
    return np.concatenate([np.asarray(colour), np.asarray(material)], 2).copy()


def convert(package: Path):
    """Run last. Everything before this step reads the donor's paint and UV charts."""
    atlas = load(package)
    path = package/EXTERIOR
    rows = path.read_text(encoding="latin1").splitlines()
    if MARK in rows or [row.strip() for row in rows].count(SKIN) != 1:
        raise ValueError("Expected the converted exterior before its paint")
    vertices = np.array([row.split()[1:9] for row in rows if row.startswith("VT")], float)
    indices = np.array([k for row in rows if row.startswith("IDX") for k in row.split()[1:]], int)
    start, count = map(int, SKIN.split()[1:])
    triangles = indices[start:start+count].reshape(-1, 3)

    leading_edges(atlas, vertices[triangles], vertices[indices.reshape(-1, 3)])
    hidden, extra, new = set(), [], []
    for _, box, offset in DUCTS:
        inner, cover, flat = close_duct(vertices, triangles, box)
        hidden |= inner
        extra += cover
        area = (box[0]-10, box[1]+10, box[2]-10, box[3]+10)
        clone(atlas, area, outline(flat, area, 4), offset)
    area = (1268, 1464, 2808, 2996)
    clone(atlas, area, outline(CHIN, area, 5), (230, -228))

    x0, x1, y0, y1 = OLD_STRIPS
    uv = pixels(vertices[triangles])
    uv[..., 0] %= SIZE
    old = ((uv > (x0, y0)) & (uv < (x1, y1))).all((1, 2)) & (abs(vertices[triangles][..., 0]) > .6).all(1)
    if old.sum() != 36:
        raise ValueError(f"Expected two stall strips, found {old.sum()} triangles")
    skin = vertices[triangles[~old]]
    for side in (-1, 1):
        x = side*skin[..., 0]
        wing = skin[(x > .7).all(1) & (x < 3.6).all(1) & (skin[..., 2] < -.38).all(1)]
        for inner, outer in STRIPS:
            points, faces = strip(wing, side, inner, outer)
            extra += [tuple(k+len(vertices)+len(new) for k in tri) for tri in faces]
            new += points

    # Collapse what goes away. The draw ranges keep their place in the table.
    for k in [*hidden, *np.nonzero(old)[0]]:
        indices[start+3*k:start+3*k+3] = indices[start+3*k]
    first = next(i for i, row in enumerate(rows) if row.startswith("IDX"))
    tables = [row for row in rows[:first] if row.strip()] + [vt(p) for p in new]
    added = np.array(extra).ravel()
    total = np.concatenate([indices, added])
    tables = [f"POINT_COUNTS\t{len(vertices)+len(new)}\t0\t0\t{len(total)}"
              if row.startswith("POINT_COUNTS") else row for row in tables]
    full = len(total)//10*10
    tables += ["IDX10\t" + "\t".join(map(str, ten)) for ten in total[:full].reshape(-1, 10)]
    tables += [f"IDX\t{k}" for k in total[full:]]
    for row in rows[first:]:
        if not row.startswith("IDX"):
            tables.append(row)
            if row.strip() == SKIN:
                tables += [MARK, f"\tTRIS\t{len(indices)} {len(added)}"]
    path.write_text("\n".join(tables)+"\n", encoding="latin1", newline="\n")
    Image.fromarray(atlas[..., :3]).save(package/COLOUR)
    Image.fromarray(atlas[..., 3:]).save(package/MATERIAL)
    return {"closed_ducts": len(DUCTS), "stall_strips": 2*len(STRIPS), "hidden_triangles": len(hidden)+int(old.sum())}
