"""The SR20 breaker panel on the left side of the centre console.

The donor console already models a four-row breaker panel with SR22 legends
and fixed caps. This module keeps its plate and channels, hides the fixed
caps, and places one copy of a donor cap at every SR20 breaker position
(column and row from the electrical model in sr20g6-core). Each cap slides
out along its own axis with sr20g6/field/cb_<key>_open. The legends are
redrawn in the int1 atlas from the same table, and invisible click targets
in the cockpit object run sr20g6/field/cb_<key>. See geometry.md.
"""

from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "crates/sr20g6-core/src/elec/mod.rs"
PREFIX = "sr20g6/field/"

# A pulled breaker stands about 6 mm proud. Estimate, not a measurement: at 4 mm
# a pulled cap was hard to tell from its neighbours in the cockpit view.
PULL_M = 0.006
# The donor console batch that holds the panel and its caps.
BATCH = "\tTRIS\t36126 255357\n"
# Atlas cells of the legends: top-left of the int1 crop, strip columns,
# strip width and row pitch, in texels.
ORIGIN = 54, 1805
STRIPS = 2, 97, 191, 286
STRIP_W = 50
ROW_PITCH = 20.69
INK = (84, 84, 84)


def layout(source: str | None = None):
    """(key, label, column, row) for every panel breaker, from the model."""
    text = source if source is not None else CORE.read_text(encoding="utf-8")
    rows = [(k, label, int(c), int(r)) for k, label, c, r in re.findall(
        r'cb\("(\w+)", "([^"]+)", \w+, [\d.]+, (\d+), (\d+)\)', text)]
    slots = {(c, r) for _, _, c, r in rows}
    if len(rows) != 47 or len(slots) != len(rows):
        raise ValueError("Unexpected breaker table in sr20g6-core")
    if not all(0 <= c < 4 and 0 <= r < 15 for _, _, c, r in rows):
        raise ValueError("Breaker outside the four-by-fifteen panel")
    return rows


def lines(label: str) -> list[str]:
    """One line for short legends, otherwise the most even two-line split."""
    words = label.split()
    if len(label) <= 8 or len(words) == 1:
        return [label]
    splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(splits, key=lambda s: max(len(s[0]), len(s[1]))))


def _cell(column: int, row: int):
    x0 = ORIGIN[0] + STRIPS[column]
    y0 = ORIGIN[1] + round(1 + ROW_PITCH * row)
    y1 = ORIGIN[1] + round(1 + ROW_PITCH * (row + 1))
    return x0, y0, x0 + STRIP_W, y1


def _light(column: int, row: int) -> bool:
    # The donor alternates light and dark legend boxes down each strip.
    return (row + column) % 2 == 1


def _text(im, left, middle, message, size, width):
    font = ImageFont.truetype("arialbd.ttf", size * 4)
    x0, y0, x1, y1 = font.getbbox(message)
    mask = Image.new("L", (x1 - x0 + 8, y1 - y0 + 8))
    ImageDraw.Draw(mask).text((4 - x0, 4 - y0), message, 255, font=font)
    mask = mask.resize((min(width, round(mask.width / 4)), round(mask.height / 4)),
                       Image.Resampling.LANCZOS)
    im.paste(INK, (left, middle - mask.height // 2), mask)


def labels(im: Image.Image, rows=None):
    """Clear every donor legend, then letter the SR20 table (albedo only)."""
    rows = rows or layout()
    # Blank donor cells to copy, per strip and shade.
    blank = {(0, False): (0, 0), (0, True): (0, 1), (1, False): (1, 7), (1, True): (1, 2),
             (2, False): (2, 6), (2, True): (2, 5), (3, False): (3, 9), (3, True): (2, 5)}
    source = {k: im.crop(_cell(*v)) for k, v in blank.items()}
    for column in range(4):
        for row in range(16):
            box = _cell(column, row)
            patch = source[column, _light(column, row)]
            im.paste(patch.resize((box[2] - box[0], box[3] - box[1])), box[:2])
    for _, label, column, row in rows:
        x0, y0, _, y1 = _cell(column, row)
        text = lines(label)
        middle = (y0 + y1) / 2
        for i, line in enumerate(text):
            y = round(middle + (i - (len(text) - 1) / 2) * 6.5)
            _text(im, x0 + 3, y, line, 7, STRIP_W - 5)


class Panel:
    """Cap geometry and slot positions measured from the donor console."""

    def __init__(self, obj: str):
        if obj.count(BATCH) != 1:
            raise ValueError("Missing donor console batch")
        verts, idx = [], []
        for line in obj.split("\n"):
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "VT":
                verts.append([float(v) for v in parts[1:9]])
            elif parts[0] == "IDX10":
                idx.extend(int(v) for v in parts[1:11])
            elif parts[0] == "IDX":
                idx.append(int(parts[1]))
        self.v = np.array(verts)
        self.idx = idx
        start, count = 36126, 255357
        tris = np.array(idx[start:start + count]).reshape(-1, 3)
        first = np.arange(start, start + count, 3)
        pos = self.v[tris][:, :, :3].mean(1)
        uv = self.v[tris][:, :, 6:8].mean(1)
        box = ((pos[:, 0] > -0.08) & (pos[:, 0] < -0.03) & (pos[:, 1] > 0.85)
               & (pos[:, 1] < 1.16) & (pos[:, 2] > -0.95) & (pos[:, 2] < -0.6))
        legend = box & (uv[:, 0] > 0.012) & (uv[:, 0] < 0.1) & (uv[:, 1] > 0.476) & (uv[:, 1] < 0.56)
        # Caps sample the tiled metal area of the atlas (u above 1).
        cap = box & (uv[:, 0] > 1.3)
        self.caps = first[cap]
        if len(self.caps) < 3000:
            raise ValueError("Unexpected donor breaker caps")

        # Texel position of the flat legend strips as a function of (y, z).
        flat = np.unique(tris[legend].ravel())
        flat = flat[self.v[flat, 3] < -0.97]
        a = np.c_[self.v[flat, 1], self.v[flat, 2], np.ones(len(flat))]
        tx = self.v[flat, 6] * 4096 - ORIGIN[0]
        ty = (1 - self.v[flat, 7]) * 4096 - ORIGIN[1]
        fit_x = np.linalg.lstsq(a, tx, rcond=None)[0]
        fit_y = np.linalg.lstsq(a, ty, rcond=None)[0]

        # Split the caps into connected parts: button, stem and nut.
        parent = {}

        def find(k):
            while parent.setdefault(k, k) != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        def key(vertex):
            return tuple(np.round(self.v[vertex, :3], 5))

        for k in self.caps:
            ks = [key(v) for v in idx[k:k + 3]]
            for other in ks[1:]:
                parent[find(ks[0])] = find(other)
        parts = {}
        for k in self.caps:
            parts.setdefault(find(key(idx[k])), []).append(int(k))
        parts = list(parts.values())

        def centre(part):
            vs = np.unique([idx[k + j] for k in part for j in range(3)])
            return self.v[vs, :3].mean(0)

        buttons = [p for p in parts if len(p) == 50]
        if len(buttons) != 47:
            raise ValueError("Unexpected donor cap buttons")
        cells, points = [], []
        for part in buttons:
            c = centre(part)
            t = np.array([c[1], c[2], 1])
            cells.append((round((t @ fit_x - STRIPS[0] + 30) / 94.7), int(t @ fit_y // ROW_PITCH)))
            points.append(c)
        # Each strip is straight, but the four are not exactly parallel.
        points = np.array(points)
        self.fit = {}
        for column in range(4):
            mine = [i for i, c in enumerate(cells) if c[0] == column]
            grid = np.array([[1, cells[i][1]] for i in mine], float)
            self.fit[column] = np.linalg.lstsq(grid, points[mine], rcond=None)[0]
            error = np.abs(grid @ self.fit[column] - points[mine]).max()
            if len(mine) < 5 or error > 0.0003:
                raise ValueError(f"Donor caps off strip {column} ({error * 1000:.2f} mm)")
        axis = np.mean([self.v[np.unique([idx[k + j] for k in p for j in range(3)]), 3:6].mean(0)
                        for p in buttons], 0)
        self.axis = axis / np.linalg.norm(axis)

        # One complete donor cap is the template: its button, then the stem
        # and nut nearest to that button.
        home = min(range(len(cells)), key=lambda i: (cells[i] != (0, 4), i))
        self.home = cells[home]
        here = points[home]
        others = [p for p in parts if len(p) != 50]
        stem = min((p for p in others if len(p) == 12), key=lambda p: np.linalg.norm(centre(p) - here))
        nut = min((p for p in others if len(p) == 16), key=lambda p: np.linalg.norm(centre(p) - here))
        self.moving = buttons[home] + stem
        self.fixed = nut

    def slot(self, column: int, row: int):
        """Rest centre of the button in a panel position (metres)."""
        return np.array([1, row], float) @ self.fit[column]

    def console(self, obj: str, rows=None) -> str:
        """Hide the donor caps and add one animated cap per breaker."""
        rows = rows or layout()
        idx = list(self.idx)
        for k in self.caps:
            idx[k + 1] = idx[k + 2] = idx[k]
        nv, ni = len(self.v), len(idx)
        new_v, new_i = [], []
        home = self.slot(*self.home)

        def copy(part, offset):
            remap = {}
            for k in part:
                for j in range(3):
                    old = idx_old[k + j]
                    if old not in remap:
                        remap[old] = nv + len(new_v)
                        p = self.v[old].copy()
                        p[:3] += offset
                        new_v.append("VT\t" + "\t".join(f"{x:.8f}" for x in p))
                    new_i.append(remap[old])

        idx_old = self.idx
        blocks = []
        start = len(new_i)
        for _, _, column, row in rows:
            copy(self.fixed, self.slot(column, row) - home)
        blocks.append(f"\tTRIS\t{ni + start} {len(new_i) - start}\n")
        pull = self.axis * PULL_M
        move = "\t".join(f"{x:.8f}" for x in pull)
        for key, _, column, row in rows:
            start = len(new_i)
            copy(self.moving, self.slot(column, row) - home)
            blocks.append(f"\tANIM_begin\n\tANIM_trans\t0 0 0\t{move}\t0 1\t{PREFIX}cb_{key}_open\n"
                          f"\tTRIS\t{ni + start} {len(new_i) - start}\n\tANIM_end\n")
        obj = obj.replace(BATCH, BATCH + "".join(blocks), 1)

        header = re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", obj)
        if (int(header[1]), int(header[2])) != (nv, ni):
            raise ValueError("Console tables changed before the breaker panel")
        obj = obj[:header.start()] + f"POINT_COUNTS\t{nv + len(new_v)}\t0\t0\t{ni + len(new_i)}" + obj[header.end():]
        first = obj.index("\nIDX")
        end = obj.index("\n", obj.rindex("\nIDX") + 1)
        table = idx + new_i
        whole = len(table) // 10 * 10
        out = ["IDX10\t" + " ".join(map(str, table[i:i + 10])) for i in range(0, whole, 10)]
        out += [f"IDX\t{k}" for k in table[whole:]]
        return (obj[:first].rstrip("\n") + "\n" + "\n".join(new_v) + "\n" + "\n".join(out)
                + obj[end:])

    def targets(self, mesh, rows=None) -> str:
        """Invisible click targets in the cockpit object, one per breaker."""
        rows = rows or layout()
        along = sum(f[1] for f in self.fit.values())
        along /= np.linalg.norm(along)
        across = np.cross(self.axis, along)
        across /= np.linalg.norm(across)
        along = np.cross(across, self.axis)
        text = "\tATTR_draw_disable\n"
        for key, label, column, row in rows:
            c = self.slot(column, row) + self.axis * 0.002
            corners = [tuple(1000 * (c + 0.0065 * (su * along + sv * across)))
                       for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            text += mesh.target(f"{PREFIX}cb_{key}", f"{label} breaker", corners)
        return text + "\tATTR_manip_none\n\tATTR_draw_enable\n"


def check(obj: str) -> dict:
    """Facts about an already converted console, for tests and audits."""
    found = re.findall(r"ANIM_trans\t0 0 0\t\S+\t\S+\t\S+\t0 1\t" + re.escape(PREFIX)
                       + r"cb_(\w+)_open", obj)
    return dict(animated=found)
