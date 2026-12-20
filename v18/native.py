"""Isolated FreeCAD 26.3 worker for V18. Run only with the reviewed generator.

Original.FCStd is the unmodified V17 oracle. Rebuilt.FCStd must be a fresh
default build. Expected end panels come from solid operations on V17 only.
All lengths and volumes are measured in mm and mm³.
"""
import FreeCAD as App
import Part

import hashlib
import itertools
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SOURCE = Path("Original.FCStd")
MODEL = Path("Rebuilt.FCStd")
REPORT = Path("native.json")
GOLDEN = "603a4668cd4173362226b188256ab033520242fe4bcdd12ac2a8eb46f8d6eed0"
FREECAD = "bdfd04f951df2520c80ef7229a83e37b1d89d4a2"
EPS = 1e-6
UPDATED = "V_Master.mod_W / 2 - EndFixingParameters.Setback"
ENDS = {"EndEast": 1, "EndWest": -1}
MASTERS = ("Body010", "Body011", "Body012", "Body013", "Body", "LowerCornerBrace")
GROUPS = {"FrameMasters", "FrameDrivers"}
IDS = (
    "N01-inputs", "N02-wiring", "N03-saved", "N04-recompute", "N05-access",
    "N06-upper", "N07-edits", "N08-reopen", "N09-missing", "N10-legacy",
    "N11-poison", "N12-placement", "N13-diameter", "N14-control", "N15-unchanged",
)
V = App.Vector


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def reject(detector, operation):
    try:
        operation()
    except ValueError as exc:
        check(str(exc).startswith(detector + " "), f"unexpected rejection {exc}")
        return {"detector": detector, "rejected": str(exc)}
    raise ValueError(f"unnoticed damage {detector}")


def inputs():
    version = App.Version()
    check(version[:4] == ["26", "3", "0", "49480 (Git)"] and version[-1] == FREECAD
          and Part.OCC_VERSION == "8.0.2", "unsupported FreeCAD or OCCT")
    check(digest(SOURCE) == GOLDEN, "wrong V17 reference")
    # V18 adds one native VarSet. No new executable proxy is required.
    def xml(path):
        with ZipFile(path) as z:
            check(len(set(z.namelist())) == len(z.namelist()), "duplicate resource")
            doc = ET.fromstring(z.read("Document.xml"))
            check(all(not x.get("file") for x in doc.iter("XLink")), "external link")
            return doc

    src, dst = xml(SOURCE), xml(MODEL)
    types = {x.get("name"): x.get("type") for x in src.findall("Objects/Object")}
    types.update({name: "App::DocumentObjectGroup" for name in GROUPS})
    types["EndFixingParameters"] = "App::VarSet"
    for obj in dst.findall("Objects/Object"):
        check(obj.get("type") == types.get(obj.get("name")), "unexpected object type")

    def executable(obj):
        return sorted((e.tag, tuple(sorted(e.attrib.items())), (e.text or "").strip())
                      for e in obj.iter() if e.tag in {"Python", "Extension", "Expression"})

    ref = {o.get("name"): o for o in src.findall("ObjectData/Object")}
    old = ref["Sketch049"].find(".//Expression[@path='Constraints[0]']")
    check(old.get("expression") == "V_Master.mod_W / 2 - V_Master.pm_margin_x", "V17 driver")
    old.set("expression", UPDATED)  # In-memory expectation only. V17 remains read-only.
    names = [o.get("name") for o in dst.findall("Objects/Object")]
    data = dst.findall("ObjectData/Object")
    check(len(names) == len(set(names)) == 148 and sorted(names) == sorted(o.get("name") for o in data),
          "ambiguous feature inventory")
    count = 0
    for obj in data:
        name = obj.get("name")
        code = executable(obj)
        if name == "EndFixingParameters":
            check(all(tag == "Expression" for tag, _, _ in code), "unexpected VarSet proxy")
        else:
            original = ref["Parts" if name in GROUPS else name]
            check(code == executable(original), f"altered driver or proxy {name}")
        count += len(code)
    check(count == len(executable(dst)), "unassigned expression, extension or proxy")
    return {"source_sha256": GOLDEN, "candidate_sha256": digest(MODEL),
            "validator_sha256": digest(Path(__file__)), "freecad": version, "occt": Part.OCC_VERSION}


def close_values(left, right):
    return len(left) == len(right) and all(abs(x-y) <= EPS for x, y in zip(left, right))


def control(doc, setback):
    opt = doc.getObject("EndFixingParameters")
    check(opt is not None and opt.TypeId == "App::VarSet", "control missing VarSet")
    check(opt.getTypeIdOfProperty("Setback") == "App::PropertyLength"
          and abs(opt.Setback.Value-setback) <= EPS, "control setback")
    check("ReadOnly" in opt.getEditorMode("GeometryStatus")
          and opt.GeometryStatus.startswith("PASS"), "control status")
    check(dict(doc.Sketch049.ExpressionEngine).get("Constraints[0]") == UPDATED,
          "control disconnected pattern")


def wiring(a, b, setback):
    control(b, setback)
    roots = (a.FrameAssembly, a.AssemblyDimensions, a.Body, a.LowerCornerBrace)
    source = set(roots).union(*(set(o.OutListRecursive) for o in roots))
    names = {o.Name for o in source}
    check(len(names) == 145 and {o.Name for o in b.Objects} ==
          names | GROUPS | {"EndFixingParameters"}, "inventory mismatch")
    expressions = sketches = constraints = geometry = 0
    for x in sorted(source, key=lambda obj: obj.Name):
        y = b.getObject(x.Name)
        check(x.TypeId == y.TypeId and x.Visibility == y.Visibility, f"feature {x.Name}")
        expected = dict(x.ExpressionEngine)
        if x.Name == "Sketch049":
            expected["Constraints[0]"] = UPDATED
        check(expected == dict(y.ExpressionEngine), f"expression {x.Name}")
        expressions += len(expected)
        linked = sorted(o.Name for o in y.OutList if o.Name != "EndFixingParameters")
        check(linked == sorted(o.Name for o in x.OutList), f"dependency {x.Name}")
        if hasattr(x, "Placement"):
            check(close_values(x.Placement.toMatrix().A, y.Placement.toMatrix().A),
                  f"placement {x.Name}")
        if x.TypeId == "PartDesign::Body":
            check(x.Tip.Name == y.Tip.Name and [o.Name for o in x.Group] ==
                  [o.Name for o in y.Group], f"body tree {x.Name}")
        if x.TypeId == "App::VarSet":
            check(set(x.PropertiesList) == set(y.PropertiesList), f"VarSet {x.Name}")
            for p in set(x.PropertiesList) - {"ExpressionEngine", "Label", "Label2", "Visibility"}:
                u, v = getattr(x, p), getattr(y, p)
                check(x.getTypeIdOfProperty(p) == y.getTypeIdOfProperty(p) and
                      (u == v if isinstance(u, (str, bool, int)) else abs(float(u)-float(v)) <= EPS),
                      f"variable {x.Name}.{p}")
        if x.TypeId == "Sketcher::SketchObject":
            sketches += 1
            constraints += x.ConstraintCount
            geometry += x.GeometryCount
            check(y.FullyConstrained and x.GeometryCount == y.GeometryCount
                  and x.ConstraintCount == y.ConstraintCount and x.MapMode == y.MapMode,
                  f"sketch {x.Name}")
            for key in ("AttachmentSupport", "ExternalGeometry"):
                check([(o.Name, subs) for o, subs in getattr(x, key)] ==
                      [(o.Name, subs) for o, subs in getattr(y, key)], f"attachment {x.Name}")
            for i, (u, v) in enumerate(zip(x.Constraints, y.Constraints)):
                value = u.Value
                if x.Name == "Sketch049" and i == 0:
                    value = a.BoardParameters.Width.Value / 2 - setback
                fields = ("Type", "First", "FirstPos", "Second", "SecondPos", "Third",
                          "ThirdPos", "Driving", "IsActive", "InVirtualSpace", "Name")
                check(abs(value-v.Value) <= EPS and all(getattr(u, k) == getattr(v, k) for k in fields),
                      f"constraint {x.Name}[{i}]")
    check((expressions, sketches, constraints, geometry) == (256, 26, 373, 141), "history changed")
    return {"preserved_expressions": 255, "redirected_expressions": 1,
            "sketches": sketches, "constraints": constraints, "elements": geometry}


def approved_end(a, setback):
    """Repair only the old fixing islands. Unchanged slots and bus cuts remain V17."""
    w = a.BoardParameters.Width.Value
    z = a.BoardParameters.FrameHeight.Value / 2
    t = a.BoardParameters.PlywoodThickness.Value
    plate = a.Body012.Shape.copy()
    for side in (-1, 1):
        old = side * (w/2 - 50)
        # The old 36 mm pattern fits inside this solid 38 mm square.
        plate = plate.fuse(Part.makeBox(38, 38, t, V(old-19, z-19, 0))).removeSplitter()
        x = side * (w/2 - setback)
        plate = plate.cut(Part.makeCylinder(12.5, 4, V(x, z, -1)))  # 3 mm deep outer seat
        plate = plate.cut(Part.makeCylinder(4, t+2, V(x, z, -1)))
        for dx, dz in itertools.product((-15, 15), repeat=2):
            plate = plate.cut(Part.makeCylinder(3, t+2, V(x+dx, z+dz, -1)))
    check(plate.isValid() and len(plate.Solids) == 1, "invalid independent end")
    return plate


def axes(width, setback):
    for sign in (-1, 1):
        y = sign * (width/2 - setback)
        yield y, 75, 8
        for dy, dz in itertools.product((-15, 15), repeat=2):
            yield y+dy, 75+dz, 6


def gauges(shape, sign, length, width, setback):
    # Match complete cylindrical faces in assembly coordinates. The bore
    # emerges below the 3 mm counterbore. The panel is 12 mm thick.
    expected = [(y, 75, 30, 0, 12) for y in (-100, 100)]
    for y, z, diameter in axes(width, setback):
        if diameter == 8:
            expected.extend(((y, z, 25, 0, 3), (y, z, 8, 3, 9)))
        else:
            expected.append((y, z, 6, 0, 12))
    seats = []
    for f in shape.Faces:
        g = f.Surface
        if g.TypeId != "Part::GeomCylinder":
            continue
        check(abs(abs(g.Axis.x)-1) <= EPS, "gauge axis")
        bb = f.BoundBox
        offset = length/2 - max(sign*bb.XMin, sign*bb.XMax)
        measured = (g.Center.y, g.Center.z, 2*g.Radius, offset, bb.XLength)
        match = next((row for row in expected if close_values(measured, row)), None)
        check(match is not None, f"gauge unexpected cylinder {measured}")
        expected.remove(match)
        if match[2] == 25:
            seats.append([round(measured[k], 7) for k in (0, 1, 4)])
    check(not expected, f"gauge missing cylinder {expected}")
    return sorted(seats)


def equivalent(source, actual, name):
    check(source.isValid() and actual.isValid(), f"invalid {name}")
    check(len(source.Faces) == len(actual.Faces) and len(source.Edges) == len(actual.Edges)
          and len(source.Solids) == len(actual.Solids) > 0, f"topology {name}")
    delta = abs(source.Volume + actual.Volume - 2*source.common(actual).Volume)
    check(abs(source.Volume-actual.Volume) <= EPS and delta <= EPS, f"geometry {name} {delta}")
    return delta


def members(doc):
    return [o.Name for o in doc.FrameAssembly.Group]


def frame(a, b, setback, expected_count):
    p = a.BoardParameters
    for doc in (a, b):
        check(not [o.Name for o in doc.Objects if {"Invalid", "Touched"} & set(o.State)],
              f"unsettled {doc.Name}")
        s = doc.FrameAssembly.Shape
        check(s.isValid() and len(s.Solids) == expected_count == doc.AssemblyDimensions.PlywoodPartCount,
              f"inventory {doc.Name}")
    check(members(a) == members(b), "missing assembly member")
    cap = approved_end(a, setback)
    deltas, seats = [], {}
    for name in MASTERS + tuple(members(a)):
        ref, new = a.getObject(name), b.getObject(name)
        if name in ENDS:
            seats[name] = gauges(new.Shape, ENDS[name], p.Length.Value, p.Width.Value, setback)
            wanted = cap.copy()
            wanted.Placement = ref.Placement.multiply(wanted.Placement)
        elif name == "Body012":
            wanted = cap
        elif not hasattr(ref, "Shape"):
            check(not hasattr(new, "Shape"), f"unexpected shape {name}")
            continue
        else:
            wanted = ref.Shape
        check(len(wanted.Solids) == len(new.Shape.Solids), f"solid count {name}")
        for i, (x, y) in enumerate(zip(wanted.Solids, new.Shape.Solids)):
            deltas.append(equivalent(x, y, f"{name}[{i}]"))
    check(len(deltas) == expected_count+6, "incomplete comparison")
    check(abs(a.FrameAssembly.Shape.Volume-b.FrameAssembly.Shape.Volume) <= EPS, "frame volume")
    solids = b.FrameAssembly.Shape.Solids
    contacts = 0
    for i, j in itertools.combinations(range(len(solids)), 2):
        x, y = solids[i], solids[j]
        if x.BoundBox.intersect(y.BoundBox):
            check(abs(x.common(y).Volume) <= EPS, f"overlap {i}/{j}")
            contacts += x.distToShape(y)[0] <= EPS
    if expected_count == 15:
        check(contacts == 46, f"changed default interfaces {contacts}")
    return {"contacts": contacts, "solids": len(solids), "masters": 6, "panels": 2, "fixing_axes": 20,
            "setback_mm": setback, "seat_y_z_depth_mm": seats,
            "clashes": 0, "max_difference_mm3": max(deltas)}


def access(a, b, setback, blocked=False):
    """Project the bore and a separate 20 × 80 mm access cylinder from each inside face."""
    length, width = a.BoardParameters.Length.Value, a.BoardParameters.Width.Value
    obstacles = [s for o in b.FrameAssembly.Group if o.Name not in ENDS
                 and hasattr(o, "Shape") for s in o.Shape.Solids]
    for suffix in ("SW", "SE", "NE", "NW"):
        corner = a.getObject("LowerBrace"+suffix).Placement
        for part in (a.ReviewCornerCollar, a.ReviewPassThroughLeg):
            shape = part.Shape.copy()
            shape.Placement = corner.multiply(shape.Placement)
            obstacles.append(shape)
    hits = [0, 0]
    paths = 0
    for sign in ENDS.values():
        for y, z, diameter in axes(width, setback):
            paths += 1
            start = V(sign*(length/2-12), y, z)
            for i, radius in enumerate((diameter/2, 10)):
                gauge = Part.makeCylinder(radius, 80, start, V(-sign, 0, 0))
                if any(gauge.BoundBox.intersect(o.BoundBox) and abs(gauge.common(o).Volume) > EPS
                       for o in obstacles):
                    hits[i] += 1
    check(paths == 20 and hits == ([20, 20] if blocked else [0, 0]), f"access failures {hits}")
    result = {"paths": paths, "blocked_bores": hits[0], "blocked_access": hits[1],
              "access_diameter_mm": 20, "access_length_mm": 80}
    if not blocked:
        # The near lower screw lies closest to the first longitudinal.
        start = V(12-length/2, setback-15-width/2, 60)
        cylinder = Part.makeCylinder(10, 80, start, V(1, 0, 0))
        gaps = [cylinder.distToShape(row.Shape)[0] for row in (b.Array, b.Array001)]
        check(close_values(gaps, (setback-143, 14)), f"access gap {gaps}")
        result.update(longitudinal_gap_mm=round(gaps[0], 7), crossmember_gap_mm=round(gaps[1], 7))
    return result


def recompute(doc):
    doc.recompute()
    doc.recompute()


def load(path):
    return App.openDocument(str(path.resolve()))


def status_edits(doc):
    """Change native inputs directly, independently of GUI validation."""
    p, f = doc.BoardParameters, doc.EndFixingParameters
    cases = (
        (p, "Width", 550, "BusGap", -2.5),                 # 25 and 30 mm cuts 25 mm apart
        (p, "LongitudinalInset", 120, "MortiseGap", -6.1),
        (p, "LongitudinalInset", 110, "LongitudinalGap", -3),
        (p, "CrossMemberInset", 85, "CrossmemberGap", -1),
        (p, "FrameHeight", 70, "HeightGap", -2),
        (f, "Setback", 50, "CornerGap", -57),
        (f, "Setback", 280, "MirrorGap", -5),
        (p, "PlywoodThickness", 9, "DepthGap", 6),         # Positive control
    )
    results = {}
    for obj, prop, value, field, expected in cases:
        old = getattr(obj, prop)
        setattr(obj, prop, value)
        recompute(doc)
        measured = getattr(f, field).Value
        status = "FAIL" if expected < 0 else "PASS"
        check(abs(measured-expected) <= EPS and f.GeometryStatus.startswith(status),
              f"status {prop}={value}, {field}={measured}, {f.GeometryStatus}")
        results[field] = {"input": prop, "value_mm": value, "gap_mm": round(measured, 7),
                          "expected_status": status, "observed_status": str(f.GeometryStatus)}
        setattr(obj, prop, old)
        recompute(doc)
        control(doc, 150)
    return results


def run(record):
    original = inputs()
    record("N01-inputs", original)
    a, b = load(SOURCE), load(MODEL)
    record("N02-wiring", wiring(a, b, 150))
    record("N03-saved", frame(a, b, 150, 15))
    for doc in (a, b):
        for obj in doc.Objects:
            obj.touch()
        recompute(doc)
    wiring(a, b, 150)
    record("N04-recompute", frame(a, b, 150, 15))
    record("N05-access", {"legacy": access(a, a, 50, True), "approved": access(a, b, 150)})
    cases = status_edits(b)
    for doc in (a, b):
        doc.CornerBraceParameters.UpperBracesEnabled = True
        recompute(doc)
    wiring(a, b, 150)
    record("N06-upper", {**frame(a, b, 150, 19), **access(a, b, 150)})
    for doc in (a, b):
        p = doc.BoardParameters
        p.Length, p.Width, p.LongitudinalCount, p.CrossMemberCount = 1000, 650, 4, 5
    b.EndFixingParameters.Setback = 152
    for doc in (a, b):
        recompute(doc)
    wiring(a, b, 152)
    record("N07-edits", {**frame(a, b, 152, 21), **access(a, b, 152), "status_edits": cases})
    path = Path("EditedV18.FCStd")
    check(not path.exists(), "reused native output")
    b.saveAs(str(path.resolve()))
    App.closeDocument(b.Name)
    b = load(path)
    recompute(b)
    wiring(a, b, 152)
    edited = frame(a, b, 152, 21)
    for doc in (a, b):
        p = doc.BoardParameters
        p.Length, p.Width, p.LongitudinalCount, p.CrossMemberCount = 900, 600, 3, 4
        doc.CornerBraceParameters.UpperBracesEnabled = False
    b.EndFixingParameters.Setback = 150
    for doc in (a, b):
        recompute(doc)
    wiring(a, b, 150)
    record("N08-reopen", {"edited": edited, "restored": frame(a, b, 150, 15)})

    # Each mutation must fail its intended detector, not merely throw an error.
    def west():
        gauges(b.EndWest.Shape, -1, 900, 600, 150)

    plug = Part.makeCylinder(3, 12, V(-450, -165, 60), V(1, 0, 0))
    missing = b.EndWest.Shape.fuse(plug).removeSplitter()
    check(missing.isValid() and missing.Volume > b.EndWest.Shape.Volume, "failed to plug fixing")
    record("N09-missing", reject("gauge", lambda: gauges(missing, -1, 900, 600, 150)))
    b.EndFixingParameters.Setback = 50
    recompute(b)
    record("N10-legacy", reject("gauge", west))
    b.EndFixingParameters.Setback = 150
    b.V_Master.pm_margin_x = 150
    recompute(b)
    west()  # End holes alone cannot detect damage to the crossmember holes.
    record("N11-poison", reject("geometry", lambda: equivalent(
        a.Body011.Shape, b.Body011.Shape, "crossmember")))
    App.closeDocument(b.Name)
    b = load(MODEL)
    b.EndWest.setExpression(".Placement.Base.y", None)
    place = b.EndWest.Placement
    place.Base = place.Base + V(0, 0.5, 0)
    b.EndWest.Placement = place
    recompute(b)
    record("N12-placement", reject("gauge", west))
    App.closeDocument(b.Name)
    b = load(MODEL)
    b.V_Master.SB_dia = 6.4
    recompute(b)
    diameter = reject("gauge", west)
    b.V_Master.SB_dia = 6
    b.V_Master.pm_depth = 3.5
    recompute(b)
    record("N13-diameter", {"diameter": diameter, "depth": reject("gauge", west)})
    App.closeDocument(b.Name)
    b = load(MODEL)
    b.Sketch049.setExpression("Constraints[0]", None)
    recompute(b)
    west()  # The default geometry still looks correct with its driver removed.
    record("N14-control", reject("control", lambda: control(b, 150)))
    App.closeDocument(a.Name)
    App.closeDocument(b.Name)
    check(inputs() == original, "changed inputs during native verification")
    record("N15-unchanged", original)


def main():
    check(not REPORT.exists(), "reused native report")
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
        REPORT.write_text(json.dumps({"status": "FAIL", "checks": rows}, indent=2))
        raise
    REPORT.write_text(json.dumps({"status": "PASS", "checks": rows}, indent=2))


if __name__ == "__main__":
    main()
