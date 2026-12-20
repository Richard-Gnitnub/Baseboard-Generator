"""Isolated FreeCAD 26.3 checks for V21 upper profiles and collar seats.

The V17 reference, V18 panel oracle and V19 accessory checks come from the
reviewed base. Change only disposable copies when simulating the three poses.
"""
import FreeCAD as App
import Part

from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

PINS = {
    "v18_native.py": "ffb6d3203b1952f8483edca892e2260b931ecc70594c6ef84133db5865fab877",
    "v19_native.py": "5863aae76ff1512e01653c335e604628e8cd3352652cb9cd0c3e3f441ebefddc",
}
for filename, pin in PINS.items():
    if hashlib.sha256(Path(filename).read_bytes()).hexdigest() != pin:
        raise ValueError("unreviewed helper " + filename)

import v18_native as frame
import v19_native as stock
from v18_native import EPS, V, check, close_values, digest, equivalent, recompute, reject
from v19_native import CORNERS, NAMES, attached, bearing, locked, same_pose

IDS = (
    "N01-inputs", "N02-masters", "N03-solid", "N04-recompute", "N05-through",
    "N06-off", "N07-height", "N08-reopen", "N09-restore", "N10-upper",
    "N11-lower", "N12-notch", "N13-closed", "N14-high", "N15-short",
    "N16-driver", "N17-slot", "N18-stock", "N19-detached", "N20-mode",
    "N22-no-flange", "N23-inverted", "N24-gap", "N25-clash",
    "N26-height-link", "N27-turn-link", "N28-short-brace", "N21-unchanged",
)
MODES = ["Off", "Through", "Solid"]
ENABLED = "UpperBraceMode > 0"
SOLID = "CornerBraceParameters.UpperBraceMode == 2"
LEG_Z = SOLID + " ? CornerBraceParameters.UpperBraceBaseHeight - LegAndCollarParameters.LegLength : -30 mm"
COLLAR_Z = SOLID + " ? CornerBraceParameters.UpperBraceBaseHeight : BoardParameters.PlywoodThickness"
MARGIN = SOLID + " ? BoardParameters.BraceLegLength - 2 * LegAndCollarParameters.SideBaseSize : 0 mm"
# V17 Body009 bottom plane. The 41.2 mm passage removes 81.4 mm² on the lower brace.
FULL_AREA = 3235.70513684086
LOWER_AREA = 3154.30513684086


def inputs():
    """Verify inventory, dependencies and inherited expressions before opening."""
    version = App.Version()
    for module in (frame, stock):
        path = Path(module.__file__).resolve()
        check(path == Path.cwd()/path.name and digest(path) == PINS[path.name], "wrong helper")
    check(version[:4] == ["26", "3", "0", "49480 (Git)"] and version[-1] == frame.FREECAD
          and Part.OCC_VERSION == "8.0.2", "unsupported toolchain")
    check(digest(frame.SOURCE) == frame.GOLDEN, "wrong V17 reference")

    def inspect(path):
        with ZipFile(path) as z:
            check(len(set(z.namelist())) == len(z.namelist()), "duplicate resource")
            doc = ET.fromstring(z.read("Document.xml"))
            check(not any(e.get("file") for e in doc.iter("XLink")), "external link")
            return doc

    src, dst = inspect(frame.SOURCE), inspect(frame.MODEL)
    deps = {e.get("Name"): {o.get("Name") for o in e} for e in src.findall("Objects/ObjectDeps")}
    roots = {"FrameAssembly", "AssemblyDimensions", "Body", "LowerCornerBrace"}
    while roots != (expanded := roots.union(*(deps[k] for k in roots))):
        roots = expanded
    check(len(roots) == 145, "unknown reference inventory")
    expected = {o.get("name"): o.get("type") for o in src.findall("Objects/Object")
                if o.get("name") in roots}
    expected.update(dict.fromkeys(stock.MASTERS, "Part::Feature"))
    expected.update(dict.fromkeys(NAMES, "App::Link"))
    expected.update(dict.fromkeys(frame.GROUPS | {"AccessoryMasters"}, "App::DocumentObjectGroup"))
    expected.update(EndFixingParameters="App::VarSet", CornerFit="App::VarSet", FullAssembly="App::Part")
    declared = dst.findall("Objects/Object")
    actual = {o.get("name"): o.get("type") for o in declared}
    check(len(actual) == len(declared) == 170 and all(actual.get(k) == t for k, t in expected.items()),
          "unexpected V21 inventory")
    other = Counter(t for k, t in actual.items() if k not in expected)
    check(other == {"App::Origin": 1, "App::Line": 3, "App::Plane": 3, "App::Point": 1},
          "unexpected assembly origin")
    check(sorted(o.get("name") for o in dst.findall("ObjectData/Object")) == sorted(actual),
          "missing or duplicate object data")

    def proxies(doc):
        return sorted((o.get("name"), sorted(e.attrib.items())) for o in doc.findall("ObjectData/Object")
                      if o.get("name") in ("Array", "Array001") for e in o.iter("Python"))

    check(len(list(dst.iter("Python"))) == 2 and proxies(dst) == proxies(src), "unreviewed proxy")
    original = {o.get("name"): o for o in src.findall("ObjectData/Object")}
    for obj in dst.findall("ObjectData/Object"):
        name = obj.get("name")
        if name in roots:
            wanted = {e.get("path"): e.get("expression") for e in original[name].iter("Expression")}
            if name == "Sketch049":
                wanted["Constraints[0]"] = frame.UPDATED
            if name == "CornerBraceParameters":
                wanted["UpperBracesEnabled"] = ENABLED
            if name == "UpperBracePassage":
                wanted["Suppressed"] = SOLID
            check(sorted((e.get("path"), e.get("expression")) for e in obj.iter("Expression"))
                  == sorted(wanted.items()), "driver " + name)
    return {"source_sha256": frame.GOLDEN, "candidate_sha256": digest(frame.MODEL),
            "validator_sha256": digest(Path(__file__)), "helper_sha256": PINS["v18_native.py"],
            "v19_sha256": PINS["v19_native.py"], "freecad": version, "occt": Part.OCC_VERSION}


def mode_control(b, mode):
    c = b.CornerBraceParameters
    check(c.getTypeIdOfProperty("UpperBraceMode") == "App::PropertyEnumeration" and
          c.getEnumerationsOfProperty("UpperBraceMode") == MODES and c.UpperBraceMode == mode and
          not {"ReadOnly", "Hidden"}.intersection(c.getEditorMode("UpperBraceMode")), "mode selection")
    enabled = mode != "Off"
    check(dict(c.ExpressionEngine).get("UpperBracesEnabled") == ENABLED and
          c.UpperBracesEnabled == enabled and c.UpperBraceCount == 4*enabled and c.PassThroughEnabled
          and not b.LowerBracePassage.Suppressed and b.UpperBracePassage.Suppressed == (mode == "Solid")
          and b.Pocket030.Suppressed == b.Pocket031.Suppressed == (not enabled), "mode routing")
    for name in ("UpperBracesEnabled", "PassThroughEnabled"):
        locked(c, name)
    locked(b.CornerFit, "LegHeightLimit")
    locked(b.CornerFit, "FlangeMargin")
    check(dict(b.CornerFit.ExpressionEngine).get("FlangeMargin") == MARGIN and
          abs(b.CornerFit.FlangeMargin.Value - (10 if mode == "Solid" else 0)) <= EPS,
          "driver flange margin")
    limit = SOLID + " ? LegAndCollarParameters.LegLength + V_Master.ply_t : 170 mm"
    check(dict(b.CornerFit.ExpressionEngine).get("LegHeightLimit") == limit
          and abs(b.CornerFit.LegHeightLimit.Value - (212 if mode == "Solid" else 170)) <= EPS,
          "mode height limit")
    frame.control(b, 150)
    check(c.GeometryStatus.startswith("PASS") and b.CornerFit.GeometryStatus.startswith("PASS"), "mode status")
    check(close_values((c.PassageEnd.Value, c.LegAxisInset.Value), (41.2, 20.1)), "mode dimensions")
    for corner in CORNERS:
        link = b.getObject("Brace"+corner)
        attached(link, b.Body if enabled else b.EmptyUpperBrace)
        check(hasattr(link, "Shape") == enabled, f"mode stale upper {corner}")


def driver(link):
    locked(link, "Placement")
    corner = link.Name[-2:]
    collar = link.Name.startswith("Collar")
    inset = "35 mm" if collar else "CornerBraceParameters.LegAxisInset"
    expressions = dict(link.ExpressionEngine)
    for coord, variable, negative in (("x", "Length", "W"), ("y", "Width", "S")):
        expr = f"BoardParameters.{variable} / 2 - BoardParameters.PlywoodThickness - {inset}"
        if negative in corner:
            expr = "-(" + expr + ")"
        check(expressions.get(".Placement.Base."+coord) == expr, "driver " + link.Name)
    check(expressions.get(".Placement.Base.z") == (COLLAR_Z if collar else LEG_Z), "driver Z " + link.Name)
    if collar:
        i = CORNERS.index(corner)
        axis = ("1; -1; 0", "1; 0; 0", "1; 1; 0", "0; 1; 0")[i]
        turn = SOLID + f" ? rotation(vector({axis}); 180) : rotation(vector(0; 0; 1); {180+90*i})"
        check(expressions.get(".Placement.Rotation") == turn, "driver rotation " + link.Name)


def slot(panel, probe, present):
    remaining = panel.common(probe).Volume
    check(abs(remaining-(0 if present else probe.Volume)) <= EPS, "slot material")


def slots(b, mode, height):
    # The two 37.5 x 12 mm tabs are centred 75 mm along each inner face.
    for sx, sy in itertools.product((-1, 1), repeat=2):
        side = b.SideNorth if sy > 0 else b.SideSouth
        end = b.EndEast if sx > 0 else b.EndWest
        for z in (0, height-12):
            present = not z or mode != "Off"
            slot(end.Shape, Part.makeBox(12, 37.5, 12, V(444*sx-6, 213*sy-18.75, z)), present)
            slot(side.Shape, Part.makeBox(37.5, 12, 12, V(363*sx-18.75, 294*sy-6, z)), present)


def profile(shape, volume):
    check(abs(shape.Volume-volume) <= EPS, "profile notch")


def stop(leg, upper, z):
    check(abs(leg.common(upper).Volume) <= EPS, "interference at upper")
    # Actual end area. Do not derive it from volume / length on a spline profile.
    area = bearing(leg, upper, 2, z)
    check(abs(area-704.4859430234458) <= EPS and abs(leg.BoundBox.ZMax-z) <= EPS, "bearing at upper")


def flange(collar, brace, z, required=FULL_AREA):
    """A point or a sleeve rim touching the brace is insufficient."""
    check(abs(collar.common(brace).Volume) <= EPS, "interference at collar flange")
    area = bearing(collar, brace, 2, z)
    check(abs(area-required) <= EPS, f"flange area {area} at {z}")
    return area


def corners(b, mode, height=150):
    contacts = 0
    top = height-12 if mode == "Solid" else 170
    z = height-12 if mode == "Solid" else 12
    areas, elevations, gaps = [], [], []
    for corner in CORNERS:
        leg, collar, lower, upper = (b.getObject(k+corner) for k in ("Leg", "Collar", "LowerBrace", "Brace"))
        driver(leg)
        driver(collar)
        attached(leg, b.LegMaster)
        attached(collar, b.SideCollarMaster)
        attached(lower, b.LowerCornerBrace)
        post, base = leg.Shape, collar.Shape
        check(close_values((post.BoundBox.ZMin, post.BoundBox.ZMax), (top-200, top)), "leg position")
        check(close_values((post.distToShape(base)[0], post.distToShape(lower.Shape)[0]),
                           (.093266919, 1.093266919)), "leg clearance")
        if mode == "Solid":
            areas.append(flange(base, upper.Shape, z))
            elevations.append(base.BoundBox.ZMax)
        else:
            areas.append(flange(base, lower.Shape, z, LOWER_AREA))
            elevations.append(base.BoundBox.ZMin)
        check(abs(elevations[-1]-z) <= EPS, "flange elevation " + corner)
        check(close_values([base.distToShape(obj.Shape)[0] for obj in (b.Array, b.Array001)],
                           (24, 24)), "collar grid clearance " + corner)
        stock.seat(base, b.EndWest.Shape if "W" in corner else b.EndEast.Shape, 0, -438 if "W" in corner else 438)
        stock.seat(base, b.SideSouth.Shape if "S" in corner else b.SideNorth.Shape, 1, -288 if "S" in corner else 288)
        # Slot width and tab length track frame height, the corner cut always removes 41.2² mm².
        solid_volume = (150*150/2 + 2*12*height/4)*12
        notched_volume = solid_volume - 41.2**2*12
        profile(lower.Shape, notched_volume)
        if mode == "Off":
            continue
        profile(upper.Shape, solid_volume if mode == "Solid" else notched_volume)
        opposite = lower if mode == "Solid" else upper
        gaps.append(opposite.Shape.distToShape(base)[0])
        check(abs(gaps[-1]-(height-134)) <= EPS, "opposite brace clearance " + corner)
        if mode == "Solid":
            stop(post, upper.Shape, top)
            contacts += 1
        else:
            check(abs(post.distToShape(upper.Shape)[0]-1.093266919) <= EPS, "upper clearance")
    return {"mode": mode, "height_mm": height, "leg_top_mm": top, "end_contacts": contacts,
            "flange_count": len(areas), "flange_area_mm2": min(areas), "flange_z_mm": min(elevations),
            "opposite_gap_mm": min(gaps) if gaps else None,
            "notch_mm": b.CornerBraceParameters.PassageEnd.Value}


def assembly(a, b, mode):
    """Independently drive V17 slots and compare against the original uncut pad."""
    enabled = mode != "Off"
    a.CornerBraceParameters.UpperBracesEnabled = enabled
    a.UpperBracePassage.Suppressed = mode == "Solid"
    a.ReviewPassThroughLeg.setExpression(".Placement.Base.z", "-62 mm" if mode == "Solid" else "-30 mm")
    # Rotate the local V17 review part around the inward diagonal. The original
    # V18 gauges and the solid comparison below both use this independent pose.
    collar = a.ReviewCornerCollar
    rotation = App.Rotation(V(0, 0, 1), 180)
    if mode == "Solid":
        rotation = rotation.multiply(App.Rotation(V(1, 1, 0), 180))
    collar.Placement = App.Placement(collar.Placement.Base, rotation)
    collar.setExpression(".Placement.Base.z", "138 mm" if mode == "Solid" else "12 mm")
    recompute(a)
    mode_control(b, mode)
    count = 19 if enabled else 15
    if enabled:
        stock.inventory(a, b)
    else:
        check([o.Name for o in b.FullAssembly.Group] == ["FrameAssembly", *NAMES], "missing accessory")
        check(all(o.Visibility for o in [b.FullAssembly, *b.FullAssembly.Group, *b.FrameAssembly.Group]),
              "hidden assembly member")
    check(same_pose(b.FullAssembly.Placement, App.Placement())
          and same_pose(b.FrameAssembly.Placement, App.Placement()), "assembly placement")
    if mode == "Solid":
        equivalent(a.Pad024.Shape, b.Body.Shape, "uncut V17 upper")
    report = frame.frame(a, b, 150, count)
    check(report["contacts"] == (54 if enabled else 46), "frame contacts")
    slots(b, mode, 150)
    report.update(corners(b, mode), **frame.access(a, b, 150))
    check(b.FullAssembly.Shape.isValid(), "invalid full assembly")
    solids = b.FullAssembly.Shape.Solids
    check(len(solids) == count+8, "full inventory")
    contacts = report["contacts"]
    for index, name in enumerate(NAMES, count):
        ref = a.getObject(stock.LINKS[name[:-2]][1]).Shape.copy()
        ref.Placement = a.getObject("LowerBrace"+name[-2:]).Placement.multiply(ref.Placement)
        check(same_pose(ref.Placement, b.getObject(name).Placement), "placement " + name)
        measured = solids[index]
        delta = equivalent(ref, measured, name)
        report["max_difference_mm3"] = max(report["max_difference_mm3"], delta)
        box = measured.BoundBox
        box.enlarge(EPS)
        for other in solids[:index]:
            if box.intersect(other.BoundBox):
                check(abs(measured.common(other).Volume) <= EPS, "interference " + name)
                contacts += int(measured.distToShape(other)[0] <= EPS)
    check(contacts == {"Solid": 70, "Through": 66, "Off": 58}[mode], "contact loss")
    report.update(full_contacts=contacts, full_solids=len(solids))
    return report


def changed_height(b):
    mode_control(b, "Solid")
    check(abs(b.BoardParameters.FrameHeight.Value-155) <= EPS, "lost height")
    check(len(b.FullAssembly.Shape.Solids) == 27 and b.FullAssembly.Shape.isValid(), "height assembly")
    return corners(b, "Solid", 155)


def damage(a, b, record):
    for key, name in (("N10-upper", "BraceSW"), ("N11-lower", "LowerBraceNE")):
        record(key, stock.removal(a, b, b.FrameAssembly, name))
    recompute(b)
    stock.inventory(a, b)
    record("N12-notch", reject("profile", lambda: profile(b.LowerBraceSW.Shape, 145800)))
    record("N13-closed", reject("profile", lambda: profile(b.BraceSW.Shape, 125430.72)))
    for key, amount, detector in (("N14-high", 1, "interference"), ("N15-short", -1, "bearing")):
        post = b.LegSW.Shape.copy()
        post.translate(V(0, 0, amount))
        record(key, reject(detector, lambda: stop(post, b.BraceSW.Shape, 138)))

    b.LegSW.setExpression(".Placement.Base.z", None)
    recompute(b)
    record("N16-driver", reject("driver", lambda: driver(b.LegSW)))
    # Fill one upper tab slot in a copy. The disabled option must have this material.
    probe = Part.makeBox(12, 37.5, 12, V(-450, -231.75, 138))
    filled = b.EndWest.Shape.fuse(probe)
    slot(filled, probe, False)
    record("N17-slot", reject("slot", lambda: slot(filled, probe, True)))
    # Widen a side collar bore without changing the envelope.
    cutter = Part.makeCylinder(1.8, 12, V(-15, -28, -1))
    collar = b.SideCollarMaster.Shape.cut(cutter)
    check(collar.isValid() and collar.Volume < b.SideCollarMaster.Shape.Volume-EPS, "invalid damaged collar")
    record("N18-stock", reject("geometry", lambda: equivalent(a.Body009.Shape, collar, "side collar")))
    b.CollarNE.LinkedObject = None
    recompute(b)
    record("N19-detached", reject("detached", lambda: attached(b.CollarNE, b.SideCollarMaster)))
    b.CornerBraceParameters.setExpression("UpperBracesEnabled", None)
    recompute(b)
    record("N20-mode", reject("mode", lambda: mode_control(b, "Solid")))


def short_brace(b):
    """A 135 mm triangle clips a 5 × 5 mm right triangle from each flange seat."""
    b.BoardParameters.BraceLegLength = 135
    recompute(b)
    margin = b.CornerFit.FlangeMargin.Value
    check(abs(margin+5) <= EPS and b.CornerFit.GeometryStatus == "FAIL - collar flange unsupported",
          "unreported short brace")
    losses = []
    for corner in CORNERS:
        base, upper = (b.getObject(prefix+corner).Shape for prefix in ("Collar", "Brace"))
        losses.append(FULL_AREA-bearing(base, upper, 2, 138))
        check(abs(losses[-1]-12.5) <= EPS, "wrong unsupported area " + corner)
    evidence = reject("flange", lambda: flange(b.CollarSW.Shape, b.BraceSW.Shape, 138))
    for mode in ("Through", "Off"):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        check(abs(b.CornerFit.FlangeMargin.Value) <= EPS and b.CornerFit.GeometryStatus.startswith("PASS"),
              "unexpected upper flange condition " + mode)
    b.CornerBraceParameters.UpperBraceMode = "Solid"
    b.BoardParameters.BraceLegLength = 140
    recompute(b)
    check(abs(b.CornerFit.FlangeMargin.Value) <= EPS and b.CornerFit.GeometryStatus.startswith("PASS"),
          "140 mm boundary rejected")
    areas = [flange(b.getObject("Collar"+c).Shape, b.getObject("Brace"+c).Shape, 138) for c in CORNERS]
    evidence.update(limit_mm=b.BoardParameters.BraceLegLength.Value, margin_mm=margin,
                    loss_mm2=max(losses), limit_area_mm2=min(areas))
    return evidence


def collar_damage(b, record):
    # Repeat the previous lower seat, then raise it until only the sleeve end
    # touches. Both are valid V17 shapes. Neither presents the flange above.
    upper = b.BraceSW.Shape
    old = b.SideCollarMaster.Shape.copy()
    old.Placement = App.Placement(V(-403, -253, 12), App.Rotation(V(0, 0, 1), 180))
    flange(old, b.LowerBraceSW.Shape, 12, LOWER_AREA)
    record("N22-no-flange", reject("flange", lambda: flange(old, upper, 138)))
    old.translate(V(0, 0, 16))
    check(old.distToShape(upper)[0] <= EPS, "sleeve did not touch brace")
    record("N23-inverted", reject("flange", lambda: flange(old, upper, 138)))
    for key, dz, detector in (("N24-gap", -0.2, "flange"), ("N25-clash", 0.2, "interference")):
        shifted = b.CollarSW.Shape.copy()
        shifted.translate(V(0, 0, dz))
        record(key, reject(detector, lambda: flange(shifted, upper, 138)))
    for key, field in (("N26-height-link", ".Placement.Base.z"), ("N27-turn-link", ".Placement.Rotation")):
        expression = dict(b.CollarNW.ExpressionEngine)[field]
        b.CollarNW.setExpression(field, None)
        recompute(b)
        record(key, reject("driver", lambda: driver(b.CollarNW)))
        b.CollarNW.setExpression(field, expression)
        recompute(b)
        driver(b.CollarNW)
    record("N28-short-brace", short_brace(b))


def run(record):
    before = inputs()
    record("N01-inputs", before)
    a, b = frame.load(frame.SOURCE), frame.load(frame.MODEL)
    a.UpperBracePassage.setExpression("Suppressed", None)
    record("N02-masters", stock.masters(a, b))
    record("N03-solid", assembly(a, b, "Solid"))
    for obj in b.Objects:
        obj.touch()
    recompute(b)
    record("N04-recompute", assembly(a, b, "Solid"))
    for key, mode in (("N05-through", "Through"), ("N06-off", "Off")):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        record(key, assembly(a, b, mode))

    b.CornerBraceParameters.UpperBraceMode = "Solid"
    b.BoardParameters.FrameHeight = 155
    recompute(b)
    record("N07-height", changed_height(b))
    edited = Path("EditedV21.FCStd")
    check(not edited.exists(), "reused edited output")
    b.saveAs(str(edited.resolve()))
    App.closeDocument(b.Name)
    b = frame.load(edited)
    recompute(b)
    record("N08-reopen", changed_height(b))
    b.BoardParameters.FrameHeight = 150
    recompute(b)
    stock.masters(a, b)
    record("N09-restore", assembly(a, b, "Solid"))
    damage(a, b, record)
    for doc in (a, b):
        App.closeDocument(doc.Name)
    b = frame.load(frame.MODEL)
    recompute(b)
    collar_damage(b, record)
    App.closeDocument(b.Name)
    check(inputs() == before, "changed inputs during native verification")
    record("N21-unchanged", before)


def main():
    check(not frame.REPORT.exists(), "reused native report")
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
        frame.REPORT.write_text(json.dumps({"status": "FAIL", "checks": rows}, indent=2))
        raise
    frame.REPORT.write_text(json.dumps({"status": "PASS", "checks": rows}, indent=2))


if __name__ == "__main__":
    main()
