"""Anonymous 31-second SR20 thermal comparisons.

One second per sample after the normal recorder cleanup. Keep clock
breaks, source files and equipment groups separate. File numbers are
internal to this analysis. Only group statistics leave the process.
"""
from collections import Counter, defaultdict

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

import reference_garmin as reader


COLUMNS = ("gph", "rpm", "map_inhg", "oat_c", "pa_ft", "kias", "fpm", "oil_f",
           *(f"egt{k}_f" for k in range(1, 5)))
WIDTH = 31


def windows(x):
    return sliding_window_view(x, WIDTH)


def thermal_rows(a, starts):
    return np.stack([windows(a[k])[starts] for k in COLUMNS], axis=-1)


def starts(a):
    """Stable engine inputs apart from flow. Same bands as reference_power."""
    if len(a) < WIDTH:
        return np.array([], dtype=int)
    use = ((a.kias >= 100) & (a.kias <= 166) & (np.abs(a.bank) <= 10)
           & (a.pa_ft >= 1500) & (a.pa_ft <= 12000)
           & (a.rpm >= 2400) & (a.rpm <= 2750)
           & (a.map_inhg >= 18) & (a.map_inhg <= 27.5)
           & (a.gph >= 6) & (a.gph <= 21))
    candidates = np.flatnonzero(windows(use).all(axis=1))
    ok = np.ptp(windows(a.rpm)[candidates], axis=1) <= 60.
    ok &= np.ptp(windows(a.map_inhg)[candidates], axis=1) <= .5
    return candidates[ok]


def strongest(flow, sign):
    """Choose on flow alone. Reuse the 30 s decrease test in either direction."""
    candidates = np.flatnonzero(sign*(flow[:, 0]-flow[:, -1]) >= .6)
    if not len(candidates):
        return None
    f = sign*flow[candidates]
    change = np.median(f[:, :3], axis=1)-np.median(f[:, -3:], axis=1)
    d = np.diff(f, axis=1)
    keep = ((change >= .8) & (d.min(axis=1) >= -1.5)
            & (d.max(axis=1) <= .2) & (d.clip(0).sum(axis=1) <= .4))
    if not keep.any():
        return None
    i = np.argmax(change*keep)
    return change[i], candidates[i]


def independent(flow, locations):
    available = locations[np.ptp(flow, axis=1) <= .2]
    result = []
    i = 0
    while i < len(available):
        result.append(available[i])
        i = np.searchsorted(available, available[i]+WIDTH)
    return result


def blocks(runs):
    """One strongest change per direction per file. Non-overlapping holds."""
    best = {"drop": {}, "add": {}}
    holds, ids = [], []
    for number, a in runs:
        indices = starts(a)
        if not len(indices):
            continue
        flow = windows(a.gph)[indices]
        for key, sign in (("drop", 1.), ("add", -1.)):
            found = strongest(flow, sign)
            if found and found[0] > best[key].get(number, (0.,))[0]:
                best[key][number] = found[0], thermal_rows(a, [indices[found[1]]])[0]
        usable = independent(flow, indices)
        if usable:
            # Keep missing values missing. No interpolation across missing
            # telemetry, including a single bad cylinder in a steady hold.
            holds.append(np.median(thermal_rows(a, usable), axis=1))
            ids.extend([number]*len(usable))
    result = {"hold": (np.vstack(holds) if holds else np.empty((0, len(COLUMNS))), ids)}
    for key, changes in best.items():
        value = np.stack([v[1] for v in changes.values()]) if changes else np.empty((0, WIDTH, len(COLUMNS)))
        result[key] = (value, list(changes))
    return result


def collect(roots):
    """Return arrays and chronological membership. Never return timestamps."""
    counts = Counter()
    layout = []
    sections = seconds = 0

    def series():
        nonlocal seconds, sections
        for number, (system, rows) in enumerate(reader.recordings(roots, counts, defaultdict(Counter),
                                                                  defaultdict(Counter))):
            layout.append((system, min(r["t"] for r in rows), max(r["t"] for r in rows)))
            for part in reader.continuous(rows):
                sections += 1
                seconds += len(part)
                names = (*COLUMNS, "bank")
                yield number, np.rec.fromarrays([[r[k] for r in part] for k in names], names=names)

    values = blocks(series())
    membership = split(layout)
    return (dict(files=len(layout), sections=sections, seconds=seconds, input=dict(counts)),
            {k: (a, membership[ids]) for k, (a, ids) in values.items()})


def split(layout):
    """First 60 percent by file start within each group. Exclude files
    straddling the boundary from training, even across a clock gap.
    """
    ranks = np.zeros((len(layout), 3))
    for group in sorted(set(x[0] for x in layout)):
        indices = sorted((i for i, x in enumerate(layout) if x[0] == group), key=layout.__getitem__)
        n = len(indices)
        cut = int(.6*n+.5)
        first_late = layout[indices[cut]][1] if cut < n else None
        for position, index in enumerate(indices):
            early = position < cut
            overlap = early and first_late is not None and layout[index][2] >= first_late
            ranks[index] = group, -1 if overlap else int(not early), index
    return ranks
