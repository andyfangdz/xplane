"""Put preflight pick surfaces on the staged aircraft, in its cockpit OBJ8."""
from pathlib import Path

if __package__:
    from .cockpit_controls import _Mesh
    from .geometry import clip, cross, unit, vt
else:
    from cockpit_controls import _Mesh
    from geometry import clip, cross, unit, vt


COCKPIT = "SR22_cockpit.obj"
EXTERIOR = "objects/SR22_exterior.obj"
PREFIX = "sr20g6/field/check_"


def hatch(text):
    """Exchange matching patches of cowl paint without changing either atlas."""
    if "# SR20 G6 has no TKS filler caps" not in text or "# SR20 oil access" in text:
        raise ValueError("Expected the converted exterior before oil access")
    obj = _Mesh(text)
    rows = text.splitlines()
    vertices = [tuple(map(float, row.split()[1:])) for row in rows if row.startswith("VT")]
    indices = [int(k) for row in rows if row.startswith("IDX") for k in row.split()[1:]]
    # The donor oil door is baked into the *left* 4096 px UV chart.
    # The right chart runs in the other direction. Project the hatch and
    # matching bare paint onto their opposite skins after cowl shortening.
    for side, cx, cy in ((-1, 1504, 2367), (1, 1788, 1185)):
        shape = [(cx+u, cy+v) for u,v in ((-61,-61),(61,-61),(61,61),(-61,61))]
        covered = 0.
        for first in range(106368, 282213, 3):
            tri = [vertices[k] for k in indices[first:first+3]]
            if not all(p[1] > 1.45 and p[2] < -1.45 and side*p[0] >= -.01 for p in tri):
                continue
            uv = [(p[6]*4096, (1-p[7])*4096) for p in tri]
            area = cross(*uv)
            if abs(area)<1e-6:
                continue
            if area<0:
                uv.reverse()
                tri.reverse()
            a,b,c = uv
            polygon = clip(clip(clip(shape,a,b),b,c),c,a)
            base = obj.nv+len(obj.points)
            for u,v in polygon:
                pt = (u,v)
                w = (cross(b,c,pt), cross(c,a,pt), cross(a,b,pt))
                p = [sum(x*y for x,y in zip(k,w))/abs(area) for k in zip(*tri)]
                normal = unit(p[3:6])
                pos = [x+.00065*y for x,y in zip(p,normal)]
                obj.points.append(vt((*pos,*normal,(3292-u)/4096,1-(v+side*1182)/4096)))
            for j in range(1,len(polygon)-1):
                d = abs(cross(polygon[0], polygon[j], polygon[j+1]))
                if d < 1.e-6:
                    continue
                covered += d/2
                ids = (base,base+j,base+j+1)
                obj.indices.extend(ids if area>0 else ids[::-1])
        if abs(covered-122**2) > .1:
            raise ValueError(f"Incomplete oil access chart {side}, area {covered:.2f}")
    obj.add("TRIS\t106368 175845\n", "# SR20 oil access\n"+obj.draw(0))
    return obj.finish()


def clicks(text):
    """All dimensions are millimeters in the common exterior/cockpit frame."""
    if "sr20g6/field/fuel_release" not in text or PREFIX in text:
        raise ValueError("Expected the converted cockpit before inspections")
    obj = _Mesh(text)
    commands = ["\tANIM_begin\n\tANIM_hide\t0 0.5 sr20g6/field/parked\n"]

    def zone(command, label, points):
        commands.append(obj.target(PREFIX+command, label, points))

    zone("dipstick", "Oil access - check or reseat dipstick",
         [(86,1569,-1896), (336,1557,-1896), (336,1592,-1689), (86,1605,-1689)])
    # Section 8-17 specifies areas, not surveyed valve coordinates.
    # Do not cut holes or add fittings to the wing or lower cowl.
    for name, sign in (("left",-1), ("right",1)):
        for suffix, label, x, y in (("", "wing", 2020, 854),
                                    ("_collector", "collector", 1430, 794)):
            zone(name+suffix, f"Sample {name} {label}",
                 [(sign*(x+dx), y+.105*dx, z)
                  for dx,z in ((-180,-206),(180,-206),(180,124),(-180,124))])
    zone("gascolator", "Sample gascolator - three seconds",
         [(-193,714,-1530), (-39,714,-1530), (-39,686,-1370), (-193,686,-1370)])
    # Side and underside faces at the actual left pitot probe, including
    # the tip moved outboard by geometry.shell().
    zone("inspect", "Inspect pitot, air data and wheels",
         [(-5275,1018,-247), (-5275,1150,-247), (-5275,1150,-46), (-5275,1018,-46)])
    zone("inspect", "Inspect pitot, air data and wheels",
         [(-5310,1020,-247), (-5180,1020,-247), (-5180,1020,-46), (-5310,1020,-46)])
    commands.append("\tATTR_manip_none\n\tANIM_end\n")
    # This block already has drawing disabled, no cockpit texture and no
    # solid camera surface. Restore manip_none before the exporter footer.
    obj.add("TRIS\t8088 6\n", "".join(commands))
    return obj.finish()


def convert(package: Path):
    if (package/"Cirrus SR22.acf").exists() or not (package/"SR20_G6.acf").is_file():
        raise ValueError("Expected SR20 staging package")
    changes = {}
    for rel, edit in ((EXTERIOR,hatch),(COCKPIT,clicks)):
        path = package/rel
        if path.resolve()!=package.resolve()/rel or path.stat().st_nlink>1:
            raise ValueError("Refusing linked inspection asset")
        changes[path] = edit(path.read_text(encoding="latin1"))
    for path, text in changes.items():
        path.write_text(text, encoding="latin1", newline="\n")
    return {"oil_access":"right","pick_surfaces":8}
