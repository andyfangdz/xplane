"""Write the read-only handbook tables of crates/sr20g6-core (src/book_data.rs)
from the transcribed tables in poh/*.csv."""

import argparse
import csv
import math
from pathlib import Path


def load(name, key_columns):
    table = {}
    with (Path(__file__).parent / "poh" / f"{name}.csv").open(encoding="ascii", newline="") as f:
        reader = csv.reader(f)
        columns = next(reader)
        for line in reader:
            row = tuple(n if n == "ISA" else float(n) for n in line)
            if len(row) != len(columns) or any(n != "ISA" and not math.isfinite(n) for n in row):
                raise ValueError(f"Invalid {name} row {reader.line_num}")
            key = row[:key_columns]
            if key in table:
                raise ValueError(f"Duplicate {name} key {key}")
            table[key] = row[key_columns:]
    return table


def solve(matrix, values):
    """Gaussian elimination with partial pivoting, for the small normal equations."""
    n = len(values)
    m = [row[:] + [value] for row, value in zip(matrix, values)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[pivot] = m[pivot], m[i]
        for r in range(i + 1, n):
            factor = m[r][i] / m[i][i]
            for c in range(i, n + 1):
                m[r][c] -= factor * m[i][c]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][c] * x[c] for c in range(i + 1, n))) / m[i][i]
    return x


def power_terms(altitude, rpm, mp):
    step = (rpm - 2500) / 200
    return [1.0, mp, altitude / 1000, step, mp * step]


def power_plane(cruise):
    """Published percent power as a function of the engine's own state.

    The cruise table prints one power for each manifold pressure, RPM and
    altitude, whatever the leaning technique. On a standard day the 48 cells
    lie on one plane per RPM. Off the standard day they follow the square
    root of the temperature ratio. Both are checked against every cell.
    """
    cells = [(power_terms(h, rpm, mp), power) for (h, dt, rpm, mp), (power, _, _) in cruise.items() if dt == 0]
    n = len(cells[0][0])
    normal = [[sum(t[i] * t[j] for t, _ in cells) for j in range(n)] for i in range(n)]
    plane = solve(normal, [sum(t[i] * power for t, power in cells) for i in range(n)])
    worst = {0: 0.0, 30: 0.0}
    for (h, dt, rpm, mp), (power, _, _) in cruise.items():
        standard = 288.15 - 0.0019812 * h
        model = sum(a * b for a, b in zip(plane, power_terms(h, rpm, mp))) * math.sqrt(standard / (standard + dt))
        worst[abs(dt)] = max(worst[abs(dt)], abs(model - power))
    # The table is printed to a whole percent.
    if worst[0] > 0.8 or worst[30] > 2.0:
        raise ValueError(f"Cruise power no longer fits the engine-deck plane: {worst}")
    return plane, worst


def economy_fuel(cruise):
    """Published best-economy fuel flow as an air-flow rule.

    Below 75 % power the printed fuel flow is linear in manifold pressure
    with a small altitude term, and scales with RPM and with temperature like
    the mass of air the engine draws. It is not a constant amount per
    horsepower. The exponents are searched on a grid and the three linear
    terms solved for each pair.
    """
    rows = [(h, dt, rpm, mp, gph) for (h, dt, rpm, mp), (power, _, gph) in cruise.items() if power < 74.5]
    best = None
    for i in range(17):
        for j in range(31):
            rpm_power, temperature_power = 0.8 + 0.05 * i, 0.9 + 0.02 * j
            terms = []
            for h, dt, rpm, mp, _ in rows:
                standard = 288.15 - 0.0019812 * h
                scale = (rpm / 2500) ** rpm_power * (standard / (standard + dt)) ** temperature_power
                terms.append([mp * scale, scale, h / 1000 * scale])
            normal = [[sum(t[a] * t[b] for t in terms) for b in range(3)] for a in range(3)]
            x = solve(normal, [sum(t[a] * row[4] for t, row in zip(terms, rows)) for a in range(3)])
            errors = [sum(a * b for a, b in zip(x, t)) - row[4] for t, row in zip(terms, rows)]
            score = sum(e * e for e in errors)
            if best is None or score < best[0]:
                best = (score, [*x, rpm_power, temperature_power], max(map(abs, errors)))
    _, rule, worst = best
    # The table is printed to 0.1 gal/h.
    if worst > 0.2:
        raise ValueError(f"Best-economy fuel flow no longer fits the air-flow rule: {worst:.3f} gal/h")
    return rule, worst


def economy_gph(rule, altitude, rpm, mp):
    return (rule[0] * mp + rule[1] + rule[2] * altitude / 1000) * (rpm / 2500) ** rule[3]


def airspeed_tables():
    # Both charts start at 60 KIAS and use 10-knot increments. Preserve
    # blank cells above each column's top speed by storing its actual length.
    tables = {}
    for name, limits in (("airspeed", (200, 150, 110)), ("airspeed_alternate", (210, 160, 120))):
        table = load(name, 2)
        columns = []
        for flap, limit in zip((0, 50, 100), limits):
            cas = [table.pop((flap, ias))[0] for ias in range(60, limit + 1, 10)]
            if cas[0] <= 0 or any(a >= b for a, b in zip(cas, cas[1:])):
                raise ValueError(f"Noninvertible {name} column at flaps {flap}")
            columns.append(cas)
        if table:
            raise ValueError(f"Unexpected {name} cells")
        tables[name] = columns
    return tables


def tables():
    """Every value both outputs print, checked and in lookup order."""
    # Access every expected cell by key. A hole must fail the build instead
    # of silently shifting later rows or becoming an implicit zero.
    cruise = load("cruise", 4)
    plane, worst = power_plane(cruise)
    rule, fuel_worst = economy_fuel(cruise)
    best_power = [gph * 6 / (power * 2.15) for (_, dt, _, _), (power, _, gph) in cruise.items() if power >= 74.5]
    wide_open = {h: max(mp for a, _, rpm, mp in cruise if a == h and rpm == 2700) for h in range(2000, 14001, 2000)}
    climb = load("climb", 4)
    fuel = load("max_power", 1)
    cruise_bands = []
    for altitude, steps in zip(range(2000, 14001, 2000), (7, 7, 6, 5, 4, 3, 2)):
        wot = max(mp for h, _, rpm, mp in cruise if h == altitude and rpm == 2700)

        def settings(rpm, step):
            mp = round(wot - 1.1 * step, 1)
            return [cruise.pop((altitude, dt, rpm, mp)) for dt in (-30, 0, 30)]

        high = settings(2700, 0)
        normal = [settings(2500, s) for s in range(steps + 1)]
        cruise_bands.append((wot, steps, high, normal))
    climb_bands = []
    for flap, ceiling in ((0, 14000), (50, 10000), (100, 10000)):
        rows = []
        for altitude in range(0, ceiling + 1, 2000):
            speeds, rates = set(), []
            for lb in (2600, 3150):
                data = []
                for temp in (-20, 0, 20, 40, 50, "ISA"):
                    target, rate = climb.pop((lb, flap, altitude, temp))
                    speeds.add(target)
                    data.append(rate)
                rates.append(data)
            if len(speeds) != 1:
                raise ValueError(f"Inconsistent climb speed at {altitude} ft, flaps {flap}")
            rows.append((speeds.pop(), rates))
        climb_bands.append(rows)
    schedule = [fuel.pop((h,))[0] for h in range(0, 16001, 4000)]
    # Maximum-power schedule over the best-economy flow at wide-open throttle
    # and 2700 RPM, where the cruise table prints that manifold pressure.
    rich = [(schedule[h // 4000] + schedule[(h + 2000) // 4000]) / 2 / economy_gph(rule, h, 2700, wide_open[h])
            for h in range(2000, 14001, 2000)]
    if any(not 1.15 < v < 1.65 for v in rich):
        raise ValueError(f"Implausible full-rich strength {rich}")
    # Counted after the lookups above have taken their cells.
    fuel_cells = sum(1 for v in cruise.values() if v[0] < 74.5)
    airspeed = airspeed_tables()
    if cruise or climb or fuel:
        raise ValueError("Unexpected POH cells outside the checked lookup grids")
    return {
        "cruise_bands": cruise_bands,
        "climb_bands": climb_bands,
        "max_gph": schedule,
        "plane": plane,
        "worst": worst,
        "rule": rule,
        "fuel_worst": fuel_worst,
        "fuel_cells": fuel_cells,
        "best_power_sfc": sum(best_power) / len(best_power),
        "rich": rich,
        "airspeed": airspeed,
    }


RUST_WIDTH = 100
CRUISE_ROWS, CLIMB_ROWS, AIRSPEED_CELLS = 8, 8, 16


def rust_float(v):
    text = repr(float(v))
    if not math.isfinite(v) or "e" in text or "." not in text:
        raise ValueError(f"Cannot print {v!r} as a Rust float literal")
    return text


def rust_list(items, indent):
    """An array of short literals, filled to the line width as rustfmt does."""
    single = "[" + ", ".join(items) + "]"
    if len(single) <= 60 and indent + len(single) + 2 <= RUST_WIDTH:
        return [single]
    pad = " " * (indent + 4)
    lines, line = ["["], pad
    for item in items:
        piece = item + ","
        if line != pad and len(line) + 1 + len(piece) > RUST_WIDTH:
            lines.append(line)
            line = pad
        line += piece if line == pad else " " + piece
    lines.append(line)
    lines.append(" " * indent + "]")
    return lines


def rust_field(indent, name, items):
    pad = " " * indent
    body = rust_list(items, indent)
    return [f"{pad}{name}: {body[0]}" + ("," if len(body) == 1 else "")] + body[1:-1] + (
        [body[-1] + ","] if len(body) > 1 else [])


def rust_setting(cell):
    return f"setting({', '.join(rust_float(v) for v in cell)})"


def rust_settings(indent, cells):
    pad = " " * indent
    return [f"{pad}    {rust_setting(cell)}," for cell in cells]


def generate_rust(t=None):
    t = t or tables()
    worst, plane, rule, rich = t["worst"], t["plane"], t["rule"], t["rich"]
    out = [
        "// Generated by tools/sr20g6/generate.py from the handbook tables in tools/sr20g6/poh.",
        "// Do not edit by hand: change the tables or the generator and run it again.",
        "",
        "//! Handbook tables read by the cruise, climb, fuel-flow, engine-deck and",
        "//! airspeed models.",
        "",
        "/// One published cruise setting.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct Setting {",
        "    /// Percent of rated power.",
        "    pub power_pct: f64,",
        "    /// True airspeed, knots.",
        "    pub ktas: f64,",
        "    /// Fuel flow, gal/h.",
        "    pub gph: f64,",
        "}",
        "",
        "const fn setting(power_pct: f64, ktas: f64, gph: f64) -> Setting {",
        "    Setting {",
        "        power_pct,",
        "        ktas,",
        "        gph,",
        "    }",
        "}",
        "",
        "/// The cruise table at one pressure altitude.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct CruiseBand {",
        "    /// Wide-open-throttle manifold pressure, inHg.",
        "    pub wot: f64,",
        "    /// Last manifold-pressure step printed at 2500 rpm.",
        "    pub last_step: i32,",
        "    /// 2700 rpm, ISA -30, ISA, ISA +30.",
        "    pub high: [Setting; 3],",
        "    /// 2500 rpm, WOT then successive 1.1 inHg drops.",
        f"    pub normal: [[Setting; 3]; {CRUISE_ROWS}],",
        "}",
        "",
        "/// Cruise tables from 2,000 to 14,000 ft in 2,000 ft steps.",
        f"pub static CRUISE_BANDS: [CruiseBand; {len(t['cruise_bands'])}] = [",
    ]
    for wot, steps, high, normal in t["cruise_bands"]:
        out += ["    CruiseBand {", f"        wot: {rust_float(wot)},", f"        last_step: {steps},",
                "        high: ["]
        out += rust_settings(8, high)
        out += ["        ],", "        normal: ["]
        for row in normal:
            out.append("            [")
            out += rust_settings(12, row)
            out.append("            ],")
        out += ["            [setting(0.0, 0.0, 0.0); 3],"] * (CRUISE_ROWS - len(normal))
        out += ["        ],", "    },"]
    out += [
        "];",
        "",
        "/// The full-power climb table at one pressure altitude.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct ClimbBand {",
        "    /// Climb speed, KIAS.",
        "    pub kias: f64,",
        "    /// 2600 and 3150 lb, each at -20, 0, 20, 40, 50 C and ISA.",
        "    pub fpm: [[f64; 6]; 2],",
        "}",
        "",
        "const NO_CLIMB: ClimbBand = ClimbBand {",
        "    kias: 0.0,",
        "    fpm: [[0.0; 6]; 2],",
        "};",
        "",
        "/// Climb tables for flaps 0, 50 and 100 %, from sea level in 2,000 ft steps.",
        f"pub static CLIMB_BANDS: [[ClimbBand; {CLIMB_ROWS}]; {len(t['climb_bands'])}] = [",
    ]
    for rows in t["climb_bands"]:
        out.append("    [")
        for speed, rates in rows:
            out += ["        ClimbBand {", f"            kias: {rust_float(speed)},", "            fpm: ["]
            for data in rates:
                body = rust_list([rust_float(v) for v in data], 16)
                out += [" " * 16 + body[0] + ("," if len(body) == 1 else "")] + body[1:-1] + (
                    [body[-1] + ","] if len(body) > 1 else [])
            out += ["            ],", "        },"]
        out += ["        NO_CLIMB,"] * (CLIMB_ROWS - len(rows))
        out.append("    ],")
    out += [
        "];",
        "",
        "/// Maximum-power fuel flow, gal/h, from sea level to 16,000 ft in 4,000 ft steps.",
    ]
    max_gph = ", ".join(rust_float(v) for v in t["max_gph"])
    out.append(f"pub const MAX_GPH: [f64; {len(t['max_gph'])}] = [{max_gph}];")
    out += [
        "",
        "// Least-squares plane through the 48 standard-day cruise power cells.",
        f"// Largest error {worst[0]:.2f} points on a standard day and {worst[30]:.2f} at ISA +/-30",
        "// with the square-root temperature rule. See power.rs.",
        "/// Percent power as a plane in manifold pressure, altitude and RPM step.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct PowerPlane {",
        "    /// Constant term.",
        "    pub base: f64,",
        "    /// Per inHg of manifold pressure.",
        "    pub per_inhg: f64,",
        "    /// Per 1,000 ft of pressure altitude.",
        "    pub per_kft: f64,",
        "    /// Per 200 rpm above 2500.",
        "    pub per_step: f64,",
        "    /// Per inHg per 200 rpm above 2500.",
        "    pub per_inhg_step: f64,",
        "}",
        "",
        "/// The fitted cruise power plane.",
        "pub const POWER_PLANE: PowerPlane = PowerPlane {",
    ]
    out += [f"    {k}: {v:.6f}," for k, v in zip(("base", "per_inhg", "per_kft", "per_step", "per_inhg_step"), plane)]
    out += [
        "};",
        "",
        "// Best-economy fuel flow, gal/h, below 75 % power:",
        "// (per_inhg * MAP + base + per_kft * kft) * (RPM / 2500)^rpm_power * (T_standard / T)^temperature_power.",
        f"// Largest error {t['fuel_worst']:.2f} gal/h over {t['fuel_cells']} cells. See power.rs.",
        "/// Best-economy fuel flow as an air-flow rule.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct FuelRule {",
        "    /// Per inHg of manifold pressure.",
        "    pub per_inhg: f64,",
        "    /// Constant term.",
        "    pub base: f64,",
        "    /// Per 1,000 ft of pressure altitude.",
        "    pub per_kft: f64,",
        "    /// Exponent of RPM / 2500.",
        "    pub rpm_power: f64,",
        "    /// Exponent of T_standard / T.",
        "    pub temperature_power: f64,",
        "}",
        "",
        "/// The fitted best-economy fuel rule.",
        "pub const ECONOMY_FUEL: FuelRule = FuelRule {",
    ]
    out += [f"    {k}: {v:.6f},"
            for k, v in zip(("per_inhg", "base", "per_kft", "rpm_power", "temperature_power"), rule)]
    out += [
        "};",
        "",
        "/// Mean fuel per published horsepower at 75 % power and above, lb/hp/h.",
        f"pub const BEST_POWER_SFC: f64 = {t['best_power_sfc']:.4f};",
        "",
        "/// Maximum-power schedule over the best-economy flow, 2,000 to 14,000 ft.",
    ]
    rich_items = [f"{v:.4f}" for v in rich]
    out.append(f"pub const RICH_STRENGTH: [f64; {len(rich)}] = [{', '.join(rich_items)}];")
    out += [
        "",
        "/// One flap column of an airspeed calibration chart.",
        "#[derive(Debug, Clone, Copy, Default, PartialEq)]",
        "pub struct AirspeedBand {",
        "    /// Number of printed stations.",
        "    pub count: i32,",
        "    /// KCAS at 60, 70, ... KIAS. Unused stations are zero.",
        f"    pub kcas: [f64; {AIRSPEED_CELLS}],",
        "}",
    ]
    docs = {
        "airspeed": "Normal static source, flaps 0, 50 and 100 %.",
        "airspeed_alternate": "Alternate static source, flaps 0, 50 and 100 %.",
    }
    for name, columns in t["airspeed"].items():
        out += ["", f"/// {docs[name]}", f"pub static {name.upper()}: [AirspeedBand; {len(columns)}] = ["]
        for cas in columns:
            items = [rust_float(v) for v in cas] + ["0.0"] * (AIRSPEED_CELLS - len(cas))
            out += ["    AirspeedBand {", f"        count: {len(cas)},"]
            out += rust_field(8, "kcas", items)
            out.append("    },")
        out.append("];")
    return out


def write(output, t=None):
    with output.open("w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(generate_rust(t)) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write(args.output)
