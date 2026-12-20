"""FreeCAD 26.3, isolated V19 native checks. Stage the reviewed V18 helper as v18_native.py."""
import FreeCAD as App
import Part

from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

HELPER = Path("v18_native.py").resolve()
HASH = "ffb6d3203b1952f8483edca892e2260b931ecc70594c6ef84133db5865fab877"
if hashlib.sha256(HELPER.read_bytes()).hexdigest() != HASH:
    raise ValueError("unreviewed V18 helper")
import v18_native as old
from v18_native import EPS, check, close_values, digest, equivalent, recompute, reject

IDS = (
    "N01-inputs", "N02-masters", "N03-saved", "N04-recompute", "N05-contacts",
    "N06-access", "N07-edits", "N08-reopen", "N09-leg", "N10-collar",
    "N11-upper", "N12-lower", "N13-shift", "N14-clash", "N15-shape",
    "N16-fixing", "N17-driver", "N18-detached", "N19-unchanged",
)
CORNERS = ("SW", "SE", "NE", "NW")
MASTERS = {"LegMaster": "Body006", "SideCollarMaster": "Body009", "TopCollarMaster": "Body008"}
LINKS = {"Leg": ("LegMaster", "ReviewPassThroughLeg"),
         "Collar": ("SideCollarMaster", "ReviewCornerCollar")}
NAMES = [kind+corner for corner in CORNERS for kind in LINKS]
V = App.Vector


def inputs():
    version = App.Version()
    check(Path(old.__file__).resolve() == HELPER and digest(HELPER) == HASH, "V18 helper changed")
    check(version[:4] == ["26", "3", "0", "49480 (Git)"] and version[-1] == old.FREECAD
          and Part.OCC_VERSION == "8.0.2", "unsupported toolchain")
    check(digest(old.SOURCE) == old.GOLDEN, "wrong reference")

    def inspect(path):
        with ZipFile(path) as z:
            check(len(set(z.namelist())) == len(z.namelist()), "duplicate resource")
            doc = ET.fromstring(z.read("Document.xml"))
            check(not any(e.get("file") for e in doc.iter("XLink")), "external link")
            return doc

    src, dst = inspect(old.SOURCE), inspect(old.MODEL)
    # Compare the V17 frame closure before FreeCAD restores any proxy.
    deps = {e.get("Name"): {o.get("Name") for o in e} for e in src.findall("Objects/ObjectDeps")}
    roots = {"FrameAssembly", "AssemblyDimensions", "Body", "LowerCornerBrace"}
    while roots != (expanded := roots.union(*(deps[k] for k in roots))):
        roots = expanded
    check(len(roots) == 145, "unknown frame inventory")
    expected = {o.get("name"): o.get("type") for o in src.findall("Objects/Object")
                if o.get("name") in roots}
    expected.update(dict.fromkeys(MASTERS, "Part::Feature"))
    expected.update(dict.fromkeys(NAMES, "App::Link"))
    expected.update(dict.fromkeys(old.GROUPS | {"AccessoryMasters"}, "App::DocumentObjectGroup"))
    expected.update(EndFixingParameters="App::VarSet", CornerFit="App::VarSet", FullAssembly="App::Part")
    declared = dst.findall("Objects/Object")
    actual = {o.get("name"): o.get("type") for o in declared}
    check(len(actual) == len(declared) == 170 and all(actual.get(k) == t for k, t in expected.items()),
          "unexpected V19 inventory")
    other = Counter(t for k, t in actual.items() if k not in expected)
    check(other == {"App::Origin": 1, "App::Line": 3, "App::Plane": 3, "App::Point": 1},
          "unexpected assembly origin")
    check(sorted(o.get("name") for o in dst.findall("ObjectData/Object")) == sorted(actual),
          "missing or duplicate V19 object data")
    objects = {o.get("name"): o for o in src.findall("ObjectData/Object")}
    objects["Sketch049"].find(".//Expression[@path='Constraints[0]']").set("expression", old.UPDATED)
    for obj in dst.findall("ObjectData/Object"):
        name = obj.get("name")
        if name in objects:
            check(sorted(sorted(e.attrib.items()) for e in obj.iter("Expression")) ==
                  sorted(sorted(e.attrib.items()) for e in objects[name].iter("Expression")),
                  f"changed driver {name}")

    def proxies(doc):
        return sorted((o.get("name"), sorted(e.attrib.items())) for o in doc.findall("ObjectData/Object")
                      if o.get("name") in ("Array", "Array001") for e in o.iter("Python"))

    check(len(list(dst.iter("Python"))) == 2 and proxies(dst) == proxies(src), "unreviewed proxy")
    return {"source_sha256": old.GOLDEN, "candidate_sha256": digest(old.MODEL),
            "validator_sha256": digest(Path(__file__)), "helper_sha256": HASH,
            "freecad": version, "occt": Part.OCC_VERSION}


def same_pose(a, b):
    return close_values(a.toMatrix().A, b.toMatrix().A)


def locked(obj, prop):
    check("ReadOnly" in obj.getEditorMode(prop), f"unlocked {obj.Name}.{prop}")


def masters(a, b):
    controls = 0
    for name in ("LegAndCollarParameters", "CollarFixingDimensions"):
        src, dst = a.getObject(name), b.getObject(name)
        for prop in src.PropertiesList:
            if src.getTypeIdOfProperty(prop) in ("App::PropertyLength", "App::PropertyDistance"):
                locked(dst, prop)
                check(abs(getattr(src, prop).Value-getattr(dst, prop).Value) <= EPS,
                      f"changed accessory input {name}.{prop}")
                controls += 1
    check(controls == 26, "missing accessory dimensions")
    for key in ("AxisInset", "Notch", "HeightGap", "GridGap", "GeometryStatus"):
        locked(b.CornerFit, key)
    check(close_values([getattr(b.CornerFit, k).Value for k in ("AxisInset", "Notch", "HeightGap", "GridGap")],
                       [20.1, 41.2, 16, 24]), "corner fit values")

    check({o.Name for o in b.AccessoryMasters.Group} == set(MASTERS), "master group")
    deltas = []
    for name, source in MASTERS.items():
        obj, ref = b.getObject(name), a.getObject(source)
        check(obj.TypeId == "Part::Feature" and not obj.Visibility and same_pose(obj.Placement, ref.Placement),
              f"master {name}")
        locked(obj, "Shape")
        locked(obj, "Placement")
        deltas.append(equivalent(ref.Shape, obj.Shape, name))
    return {"masters": len(deltas), "max_difference_mm3": max(deltas),
            "locked_dimensions": controls, "notch_mm": b.CornerFit.Notch.Value,
            "axis_mm": b.CornerFit.AxisInset.Value}


def inventory(a, b):
    body = [o.Name for o in b.FullAssembly.Group]
    for name in NAMES:
        check(name in body, f"missing {name}")
    check(body == ["FrameAssembly", *NAMES], "full membership")
    frame = old.members(b)
    for corner in CORNERS:
        for prefix in ("Brace", "LowerBrace"):
            name = prefix + corner
            check(name in frame and hasattr(b.getObject(name), "Shape"), f"missing {name}")
    check(frame == old.members(a), "frame membership")
    check(b.FullAssembly.TypeId == "App::Part" and same_pose(b.FullAssembly.Placement, App.Placement())
          and same_pose(b.FrameAssembly.Placement, App.Placement()), "assembly placement")
    check(all(o.Visibility for o in (b.FullAssembly, *b.FullAssembly.Group, *b.FrameAssembly.Group)),
          "hidden assembly member")


def attached(link, target):
    check(link.TypeId == "App::Link" and link.LinkedObject == target, f"detached {link.Name}")


def driver(link, kind):
    locked(link, "Placement")
    axis = dict(link.ExpressionEngine)
    for coordinate, var in (("x", "Length"), ("y", "Width")):
        inset = "35 mm" if kind == "Collar" else "CornerBraceParameters.LegAxisInset"
        expr = f"BoardParameters.{var} / 2 - BoardParameters.PlywoodThickness - {inset}"
        if ("W" if coordinate == "x" else "S") in link.Name[-2:]:
            expr = "-(" + expr + ")"
        check(axis.get(".Placement.Base." + coordinate) == expr, f"driver {link.Name}.{coordinate}")
    z = "-30 mm" if kind == "Leg" else "BoardParameters.PlywoodThickness"
    check(axis.get(".Placement.Base.z") == z, f"driver {link.Name}.z")


def assembly(a, b, edited=False):
    setback, count, frame_contacts = (152, 21, 66) if edited else (150, 19, 54)
    inventory(a, b)
    old.control(b, setback)
    check(b.CornerFit.GeometryStatus.startswith("PASS"), f"fit {b.CornerFit.GeometryStatus}")
    report = old.frame(a, b, setback, count)
    check(report["contacts"] == frame_contacts, "changed plywood contacts")
    shape = b.FullAssembly.Shape
    solids = shape.Solids
    check(shape.isValid() and len(solids) == count+8, "invalid full assembly")
    deltas = [report["max_difference_mm3"], masters(a, b)["max_difference_mm3"]]
    extras = []
    for index, name in enumerate(NAMES):
        kind, corner = name[:-2], name[-2:]
        master, review = LINKS[kind]
        link = b.getObject(name)
        attached(link, b.getObject(master))
        driver(link, kind)
        ref = a.getObject(review).Shape.copy()
        ref.Placement = a.getObject("LowerBrace"+corner).Placement.multiply(ref.Placement)
        check(same_pose(ref.Placement, link.Placement), f"placement {name}")
        deltas.append(equivalent(ref, solids[count+index], name))
        extras.append(link.Shape)

    # The V18 frame check already covers all wood-to-wood pairs.
    pairs = 0
    for i, extra in enumerate(extras):
        for other in solids[:count+i]:
            box = extra.BoundBox
            box.enlarge(EPS)
            if box.intersect(other.BoundBox):
                check(abs(extra.common(other).Volume) <= EPS, f"overlap {NAMES[i]}")
                pairs += int(extra.distToShape(other)[0] <= EPS)
    check(pairs == 12, f"accessory contacts {pairs}")
    report.update(full_solids=len(solids), links=len(extras), accessory_contacts=pairs,
                  full_contacts=frame_contacts+pairs, max_difference_mm3=max(deltas))
    return report


def bearing(left, right, axis, coordinate):
    def faces(shape):
        for face in shape.Faces:
            box = face.BoundBox
            if (face.Surface.TypeId == "Part::GeomPlane" and abs(box.Center[axis]-coordinate) <= EPS
                    and (box.XLength, box.YLength, box.ZLength)[axis] <= EPS):
                yield face
    return sum(x.common(y).Area for x in faces(left) for y in faces(right))


def seat(collar, wall, axis, coordinate):
    area = bearing(collar, wall, axis, coordinate)
    check(abs(area-3253.87256842043) <= EPS, f"bearing {axis} area {area}")
    return area


def leg_clear(leg, collar):
    volume = abs(leg.common(collar).Volume)
    check(volume <= EPS, f"interference leg and collar {volume}")
    return leg.distToShape(collar)[0]


def contacts(b):
    """Actual assembled faces and gaps, independent of the display VarSet."""
    areas, bases, gaps = [], [], []
    for corner in CORNERS:
        leg = b.getObject("Leg"+corner).Shape
        collar = b.getObject("Collar"+corner).Shape
        lower = b.getObject("LowerBrace"+corner).Shape
        upper = b.getObject("Brace"+corner).Shape
        end = b.EndWest.Shape if "W" in corner else b.EndEast.Shape
        side = b.SideSouth.Shape if "S" in corner else b.SideNorth.Shape
        areas.extend((seat(collar, end, 0, -438 if "W" in corner else 438),
                      seat(collar, side, 1, -288 if "S" in corner else 288)))
        bases.append(bearing(collar, lower, 2, 12))
        check(abs(bases[-1]-3154.30513684086) <= EPS, f"base contact {corner}")
        walls = sorted(leg.distToShape(o)[0] for o in (side, end))
        dimensions = (leg_clear(leg, collar), *walls, leg.distToShape(lower)[0],
                      leg.distToShape(upper)[0], collar.distToShape(upper)[0],
                      collar.distToShape(b.Array.Shape)[0], collar.distToShape(b.Array001.Shape)[0])
        check(close_values(dimensions, (.093266919, .093266919, .098277730,
                                        1.093266919, 1.093266919, 16, 24, 24)), f"clearance {corner}")
        gaps.append(dimensions)
    return {"corners": len(gaps), "wall_area_mm2": min(areas), "base_area_mm2": min(bases),
            "leg_gap_mm": min(v[0] for v in gaps), "wall_gap_mm": min(v[1] for v in gaps),
            "brace_gap_mm": min(v[3] for v in gaps), "upper_gap_mm": min(v[5] for v in gaps),
            "grid_gap_mm": min(v[6] for v in gaps)}


def removal(a, b, group, name):
    saved = group.Group
    group.removeObject(b.getObject(name))
    evidence = reject("missing", lambda: inventory(a, b))
    group.Group = saved
    return evidence


def invalid_edits(b):
    edits = {}
    for obj, field, value in (
        (b.CornerBraceParameters, "PassThroughEnabled", False),
        (b.BoardParameters, "FrameHeight", 130),
        (b.BoardParameters, "FrameHeight", 170),
        (b.BoardParameters, "LongitudinalInset", 75),
        (b.LegAndCollarParameters, "LegClearance", 1),
    ):
        previous = getattr(obj, field)
        setattr(obj, field, value)
        recompute(b)
        error = str(b.CornerFit.GeometryStatus)
        check(error.startswith("FAIL"), f"accepted bad corner {field}={value}")
        edits[f"{field}={value}"] = error
        setattr(obj, field, previous)
        recompute(b)
        check(b.CornerFit.GeometryStatus.startswith("PASS"), "stale fit status")
    return edits


def damage(a, b, record):
    for number, stem in enumerate(("Leg", "Collar", "Brace", "LowerBrace"), 9):
        group = b.FullAssembly if stem in LINKS else b.FrameAssembly
        record(IDS[number-1], removal(a, b, group, stem+"SW"))
    recompute(b)
    inventory(a, b)

    # Placement B shifts both pieces, preserving their mutual gap but losing both wall seats.
    collar, leg = b.CollarSW.Shape.copy(), b.LegSW.Shape.copy()
    for obj in collar, leg:
        obj.translate(V(0.4, 0.4, 0))
    check(abs(leg_clear(leg, collar)-.093266919) <= EPS, "unexpected mutual translation")
    for wall in (b.EndWest.Shape, b.SideSouth.Shape):
        check(abs(collar.distToShape(wall)[0]-0.4) <= EPS, "wrong placement B gap")
    record("N13-shift", reject("bearing", lambda: seat(collar, b.EndWest.Shape, 0, -438)))
    record("N14-clash", reject("interference", lambda: leg_clear(leg, b.CollarSW.Shape)))

    # Preserve topology. Trim 1 mm off the leg and open one bore in each collar.
    cutters = {
        "LegMaster": Part.makeBox(50, 50, 2, V(-25, -25, 199)),
        "SideCollarMaster": Part.makeCylinder(1.8, 12, V(-15, -28, -1)),
        "TopCollarMaster": Part.makeCylinder(3.3, 7, V(19, 0, 35), V(1, 0, 0)),
    }
    defects = {}
    for key, source in MASTERS.items():
        original = b.getObject(key).Shape
        shape = original.cut(cutters[key])
        loss = original.Volume-shape.Volume
        check(loss > EPS and shape.isValid(), f"invalid defect {key}")
        defects[key] = reject("geometry", lambda: equivalent(a.getObject(source).Shape, shape, key))
        defects[key]["removed_mm3"] = loss
    record("N15-shape", defects)
    b.EndFixingParameters.Setback = 50
    recompute(b)
    record("N16-fixing", reject("gauge", lambda: old.gauges(b.EndWest.Shape, -1, 900, 600, 150)))
    b.EndFixingParameters.Setback = 150
    b.LegSW.setExpression(".Placement.Base.x", None)
    recompute(b)
    record("N17-driver", reject("driver", lambda: driver(b.LegSW, "Leg")))
    b.CollarNE.LinkedObject = None
    record("N18-detached", reject("detached", lambda: attached(b.CollarNE, b.SideCollarMaster)))


def run(record):
    before = inputs()
    record("N01-inputs", before)
    a = old.load(old.SOURCE)
    a.CornerBraceParameters.UpperBracesEnabled = True
    recompute(a)
    b = old.load(old.MODEL)
    record("N02-masters", masters(a, b))
    record("N03-saved", assembly(a, b))
    for doc in a, b:
        for obj in doc.Objects:
            obj.touch()
        recompute(doc)
    record("N04-recompute", assembly(a, b))
    record("N05-contacts", contacts(b))
    record("N06-access", old.access(a, b, 150))
    edits = invalid_edits(b)
    for doc in a, b:
        p = doc.BoardParameters
        p.Length, p.Width, p.LongitudinalCount, p.CrossMemberCount = 1000, 650, 4, 5
    b.EndFixingParameters.Setback = 152
    for doc in a, b:
        recompute(doc)
    record("N07-edits", {**assembly(a, b, True), **old.access(a, b, 152), "status_edits": edits})
    path = Path("EditedV19.FCStd")
    check(not path.exists(), "reused edited file")
    b.saveAs(str(path.resolve()))
    App.closeDocument(b.Name)
    b = old.load(path)
    recompute(b)
    edited = assembly(a, b, True)
    for doc in a, b:
        p = doc.BoardParameters
        p.Length, p.Width, p.LongitudinalCount, p.CrossMemberCount = 900, 600, 3, 4
    b.EndFixingParameters.Setback = 150
    for doc in a, b:
        recompute(doc)
    record("N08-reopen", {"edited": edited, "restored": assembly(a, b)})
    damage(a, b, record)
    App.closeDocument(a.Name)
    App.closeDocument(b.Name)
    check(inputs() == before, "changed inputs during native verification")
    record("N19-unchanged", before)


def main():
    check(not old.REPORT.exists(), "reused native report")
    rows = {name: {"status": "NOT RUN"} for name in IDS}
    completed = []

    def record(name, evidence):
        check(name == IDS[len(completed)] and evidence, f"unexpected or empty result {name}")
        rows[name] = {"status": "PASS", "evidence": evidence}
        completed.append(name)
        print("PASS", name, flush=True)

    try:
        run(record)
        check(tuple(completed) == IDS, "missing native check")
    except Exception as exc:
        if len(completed) < len(IDS):
            rows[IDS[len(completed)]] = {"status": "FAIL", "error": str(exc)}
        old.REPORT.write_text(json.dumps({"status": "FAIL", "checks": rows}, indent=2))
        raise
    old.REPORT.write_text(json.dumps({"status": "PASS", "checks": rows}, indent=2))


if __name__ == "__main__":
    main()
