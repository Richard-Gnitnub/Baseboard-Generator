"""Isolated FreeCAD 26.3 checks for V25 optional reinforcement and the complete V23 frame.

The V17 reference, V18 panel oracle and V19 accessory checks come from the
reviewed base. Change only disposable copies when simulating the three poses.
"""
import FreeCAD as App
import Part

from collections import Counter, defaultdict, namedtuple
import base64
import csv
import hashlib
import itertools
import json
import math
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
    "N26-height-link", "N27-turn-link", "N28-short-brace",
    "N29-pilot-edit", "N30-pilot-reopen", "N31-pilot-loss", "N32-pilot-shift", "N33-pilot-depth",
    "N34-pilot-breakthrough", "N35-pilot-face", "N36-pilot-extra", "N37-pilot-driver",
    "N38-screw-edit", "N39-screw-reopen", "N40-screw-loss", "N41-screw-shift", "N42-screw-cone",
    "N43-screw-diameter", "N44-screw-tab", "N45-screw-extra", "N46-screw-driver",
    "N47-diamond-solid", "N48-diamond-through", "N49-diamond-off", "N50-diamond-count",
    "N51-diamond-limit", "N52-diamond-size", "N53-diamond-reopen", "N54-diamond-restore",
    "N55-diamond-loss", "N56-diamond-shift", "N57-diamond-outline", "N58-diamond-wire",
    "N59-diamond-screw", "N60-diamond-driver", "N61-diamond-gap",
    "N62-switch-solid", "N63-switch-through", "N64-switch-off", "N65-switch-reopen",
    "N66-switch-reenable", "N67-switch-dense", "N68-switch-hold", "N69-switch-wire",
    "N70-switch-restore", "N71-switch-loss", "N72-switch-ghost", "N73-switch-driver",
    "N74-switch-totals", "N75-switch-reset", "N76-switch-status", "N21-unchanged",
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


def switch_input(doc):
    """Inspect the delivered selection before FreeCAD can recompute or supply defaults."""
    props = doc.findall("ObjectData/Object[@name='DiamondParameters']/Properties/Property[@name='Enabled']")
    check(len(props) == 1 and props[0].get("type") == "App::PropertyBool"
          and [v.get("value") for v in props[0].findall("Bool")] == ["false"], "switch saved selection")


def inputs():
    """Verify inventory, dependencies and inherited expressions before opening."""
    version = App.Version()
    for module in (frame, stock):
        path = Path(module.__file__).resolve()
        check(path == Path.cwd()/path.name and digest(path) == PINS[path.name], "wrong helper")
    check(version[:4] == ["26", "3", "0", "49480 (Git)"] and version[-1] == frame.FREECAD
          and Part.OCC_VERSION == "8.0.2", "unsupported toolchain")
    check(digest(frame.SOURCE) == frame.GOLDEN, "wrong V17 reference")

    check(digest(POSITIONS) == POSITIONS_SHA, "screw review positions changed")

    def inspect(path):
        with ZipFile(path) as z:
            check(len(set(z.namelist())) == len(z.namelist()), "duplicate resource")
            doc = ET.fromstring(z.read("Document.xml"))
            check(not any(e.get("file") for e in doc.iter("XLink")), "external link")
            return doc

    src, dst = inspect(frame.SOURCE), inspect(frame.MODEL)
    switch_input(dst)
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
    expected["CollarPilotParameters"] = "App::VarSet"
    for part in PILOT_BODIES:
        expected[part+"PilotSketch"] = "Sketcher::SketchObject"
        expected[part+"PilotPocket"] = "PartDesign::Pocket"
    expected.update(PlywoodScrewParameters="App::VarSet", TurnedLowerBrace="PartDesign::Body",
                    TurnedBase="PartDesign::FeatureBase")
    for part in SCREW_FEATURES:
        expected[part+"ScrewSketch"] = "Sketcher::SketchObject"
        expected[part+"ScrewHole"] = "PartDesign::Hole"
    for part in ("Side", "End"):
        expected[part+"GridScrewPattern"] = "PartDesign::LinearPattern"
    expected.update(DiamondParameters="App::VarSet", DiamondMasters="App::DocumentObjectGroup",
                    ReinforcedAssembly="App::Part", Diamonds="App::Part",
                    Array002="Part::FeaturePython", Array003="Part::FeaturePython")
    for stem in ("DiamondOuter", "DiamondMiddle"):
        expected[stem] = "App::Link"
        expected[stem+"Body"] = "PartDesign::Body"
        expected[stem+"Profile"] = expected[stem+"ScrewSketch"] = "Sketcher::SketchObject"
        expected[stem+"Pad"] = "PartDesign::Pad"
        expected[stem+"ScrewHole"] = "PartDesign::Hole"
    declared = dst.findall("Objects/Object")
    actual = {o.get("name"): o.get("type") for o in declared}
    check(len(actual) == len(declared) == 258 and all(actual.get(k) == t for k, t in expected.items()),
          "unexpected V25 inventory")
    other = Counter(t for k, t in actual.items() if k not in expected)
    check(other == {"App::Origin": 6, "App::Line": 18, "App::Plane": 18, "App::Point": 6},
          "unexpected assembly origin")
    check(sorted(o.get("name") for o in dst.findall("ObjectData/Object")) == sorted(actual),
          "missing or duplicate object data")

    def proxies(doc):
        return sorted((o.get("name"), sorted(e.attrib.items())) for o in doc.findall("ObjectData/Object")
                      if o.get("name") in ("Array", "Array001") for e in o.iter("Python"))

    original_arrays = proxies(src)
    check(len(list(dst.iter("Python"))) == 4 and proxies(dst) == original_arrays, "unreviewed proxy")
    # Only the new source arrays are hidden behind installation links. Require the
    # pinned Draft module, class and JSON state plus exactly this visibility change.
    array = dict(original_arrays[0][1])
    state = json.loads(base64.b64decode(array["value"], validate=True))
    state["props_changed"].append("Visibility")
    array["value"] = base64.b64encode(json.dumps(state).encode()).decode()
    for name in ("Array002", "Array003"):
        target = dst.find(f"ObjectData/Object[@name='{name}']")
        check([e.attrib for e in target.iter("Python")] == [array], "unreviewed reinforcement proxy " + name)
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
            "positions_sha256": POSITIONS_SHA, "v19_sha256": PINS["v19_native.py"],
            "freecad": version, "occt": Part.OCC_VERSION}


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
        attached(lower, b.TurnedLowerBrace if corner in ("NW", "SE") else b.LowerCornerBrace)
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
        bores = 6 * math.pi * 8
        profile(lower.Shape, notched_volume - 2*screw_volume() - (0 if mode == "Solid" else bores))
        if mode == "Off":
            continue
        profile(upper.Shape, solid_volume-bores if mode == "Solid" else notched_volume)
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


PILOT_BODIES = dict(Upper="Body", Lower="LowerCornerBrace", Side="Body013", End="Body012")


def controls(b, mode, diameter, depth):
    opt = b.getObject("CollarPilotParameters")
    check(opt is not None and opt.TypeId == "App::VarSet", "control missing pilot VarSet")
    for prop, mm in (("PilotDiameter", diameter), ("PilotDepth", depth)):
        check(opt.getTypeIdOfProperty(prop) == "App::PropertyLength"
              and not {"ReadOnly", "Hidden"}.intersection(opt.getEditorMode(prop))
              and prop not in dict(opt.ExpressionEngine)
              and abs(getattr(opt, prop).Value-mm) <= EPS, "control " + prop)
    for prop in ("GeometryStatus", "BackThickness", "FirstHeight", "PanelInset", "NotchGap", "DiagonalGap"):
        locked(opt, prop)
    thickness = b.BoardParameters.PlywoodThickness.Value
    check(opt.GeometryStatus.startswith("PASS") and thickness > depth
          and abs(opt.BackThickness.Value-(thickness-depth)) <= EPS, "control pilot fit")
    for part, name in PILOT_BODIES.items():
        sketch = b.getObject(part+"PilotSketch")
        pocket = b.getObject(part+"PilotPocket")
        suppressed = (part == "Upper" and mode != "Solid") or (part == "Lower" and mode == "Solid")
        expressions = dict(sketch.ExpressionEngine)
        check(sketch.FullyConstrained and sketch.GeometryCount == 6 and sketch.ConstraintCount == 18
              and all(expressions.get(f"Constraints[{i}]") for i in range(18))
              and all(expressions[f"Constraints[{i}]"] == "CollarPilotParameters.PilotDiameter"
                      for i in range(2, 18, 3)),
              "control pilot sketch " + part)
        check(pocket in b.getObject(name).Group and (part != "Upper" or b.Body.Tip == pocket)
              and pocket.Profile[0] == sketch
              and pocket.Reversed == (part in ("Upper", "Side")) and pocket.Suppressed == suppressed
              and dict(pocket.ExpressionEngine).get("Length") == "CollarPilotParameters.PilotDepth"
              and abs(pocket.Length.Value-depth) <= EPS, "control pilot pocket " + part)


def pilot_axes(mode, height, length=900, width=600, ply=12):
    """Approved review 07 in board coordinates. The two flange rows differ by 1 mm."""
    solid = mode == "Solid"
    z = height-ply if solid else ply
    for corner in CORNERS:
        sx, sy = (-1 if "W" in corner else 1), (-1 if "S" in corner else 1)
        x, y = sx*(length/2-ply), sy*(width/2-ply)
        brace = ("Brace" if solid else "LowerBrace") + corner
        normal = V(0, 0, 1 if solid else -1)
        u, v = (63, 62) if solid == (corner in ("SW", "NE")) else (62, 63)
        for t in (20, 35, 50):
            yield corner, brace, V(x-sx*u, y-sy*t, z), normal
            yield corner, brace, V(x-sx*t, y-sy*v, z), normal
        for offset in (30, 60, 90):
            h = z-offset if solid else z+offset
            yield corner, "SideSouth" if sy < 0 else "SideNorth", V(x-sx*61, y, h), V(0, sy, 0)
            yield corner, "EndWest" if sx < 0 else "EndEast", V(x, y-sy*61, h), V(sx, 0, 0)


def measure(shape, expected, diameter, name):
    """Measure actual bore diameters, spans, entry faces and centres in the installed part."""
    # V22 and collar bores are Ø1.8 to Ø3.2. Plywood screw clearances start at Ø4.
    faces = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"
             and f.Surface.Radius < 1.75]
    check(len(faces) == len(expected), "pilot count " + name)
    errors = []
    for point, axis, depth in expected:
        mid = point+axis*(depth/2)
        face = min(faces, key=lambda f: (f.BoundBox.Center-mid).Length)
        faces.remove(face)
        box, cylinder = face.BoundBox, face.Surface
        span = (box.XLength, box.YLength, box.ZLength)[next(i for i in range(3) if axis[i])]
        check(close_values((2*cylinder.Radius, span, abs(cylinder.Axis.dot(axis)), face.Area),
                           (diameter, depth, 1, math.pi*diameter*depth)), "pilot dimensions " + name)
        errors.append((box.Center-mid).Length)
        check(errors[-1] <= EPS, "pilot centre " + name)
    return max(errors, default=0)


def pilots(b, mode, height=150, diameter=2, depth=8, length=900, width=600, ply=12):
    controls(b, mode, diameter, depth)
    wood, collars = defaultdict(list), defaultdict(list)
    for corner, name, point, direction in pilot_axes(mode, height, length, width, ply):
        wood[name].append((point, direction, depth))
        collars["Collar"+corner].append((point, -direction, 10 if "Brace" in name else 5))
    errors = [measure(b.getObject(name).Shape, holes, 3.2, name) for name, holes in collars.items()]
    counts = Counter()
    for name, holes in wood.items():
        errors.append(measure(b.getObject(name).Shape, holes, diameter, name))
        kind = "brace" if "Brace" in name else "side" if name.startswith("Side") else "end"
        counts[kind] += len(holes)
    check(len(wood) == 8 and len(collars) == 4 and counts == dict(brace=24, side=12, end=12),
          "pilot receiver inventory")
    for corner in CORNERS:
        inactive = b.getObject(("LowerBrace" if mode == "Solid" else "Brace")+corner)
        if mode != "Off":
            measure(inactive.Shape, [], diameter, inactive.Name)
    return dict(**counts, diameter_mm=diameter, depth_mm=depth, back_mm=ply-depth,
                seat="upper" if mode == "Solid" else "lower", max_axis_error_mm=max(errors))


# Positions from owner-reviewed Screw review 01. The input is LF-normalised.
POSITIONS = Path("positions.csv")
POSITIONS_SHA = "452aa1d5956c4a57a69f5b88a6e1ec83e1ef9688e4d69fcd7f53606212b736a5"
SCREW_FEATURES = ("SideBase", "SideUpper", "SideGrid", "EndBase", "EndUpper", "EndGrid",
                  "LowerGrid", "TurnedGrid")
SCREW_TIPS = {"Body013": "SideGridScrewPattern", "Body012": "EndGridScrewPattern",
              "LowerCornerBrace": "LowerGridScrewHole", "TurnedLowerBrace": "TurnedGridScrewHole"}
Screw = namedtuple("Screw", "ScrewDiameter ScrewLength ClearanceDiameter HeadDiameter "
                            "BraceStation GridStation CornerStation")
DEFAULT = Screw(3.5, 30, 4, 8, 110, 30, 30)
EDITED = Screw(3.5, 29, 4.2, 7.8, 112, 31, 31)
Site = namedtuple("Site", "key entry receiver p n")


def positions(mode, height=150, spec=DEFAULT, length=900, width=600, ply=12, long_inset=100, cross_inset=100):
    """Independent approved axes. Resolve grid coordinates at full precision for booleans."""
    rows = []
    for row in csv.DictReader(POSITIONS.read_text().splitlines()):
        if mode not in row["Modes"].split():
            continue
        label, kind, drive = row["ID"], row["Group"], row["Drive"]
        entry, receiver = row["Entry"], row["Receiver"]
        x, y, z = (float(row[k+"_mm"]) for k in "XYZ")
        sx, sy = (-1 if x < 0 else 1), (-1 if y < 0 else 1)
        n = V()
        n["XYZ".index(drive[1])] = 1 if drive[0] == "+" else -1
        side = entry.startswith("Side")
        tx, ty = length/2, width/2
        if kind == "A":
            if side:
                tx -= ply/2
                tz = height/2
            else:
                ty -= ply/2
                tz = spec.CornerStation if z == 30 else height-spec.CornerStation
        elif kind == "B":
            if side:
                tx -= ply+spec.BraceStation
            else:
                ty -= ply+spec.BraceStation
            tz = ply/2 if z == 6 else height-ply/2
        elif kind == "C":
            # Four crossmembers, three longitudinals in the reviewed board.
            i = int(receiver[-1])-1
            if side:
                tx = abs((tx-ply-cross_inset)*(2*i/3-1))
            else:
                ty = (ty-ply-long_inset)*abs(i-1)
            tz = ply + height*(1 if z < 49.5 else 7)/16
        else:
            along = receiver.startswith("Long")
            tx -= ply + (spec.GridStation if along else cross_inset)
            ty -= ply + (long_inset if along else spec.GridStation)
            tz = 0
        p = V(sx*tx, sy*ty, tz)
        if ((height, length, width, ply, long_inset, cross_inset) == (150, 900, 600, 12, 100, 100)
                and spec == DEFAULT):
            check((p-V(x, y, z)).Length <= EPS, "screw disagrees with approved centre " + label)
        rows.append(Site(label, entry, receiver, p, n))
    check(len(set(site.key for site in rows)) == len(rows) == (56 if mode == "Off" else 64),
          "screw position inventory")
    return rows


def screw_tool(p, n, spec=DEFAULT, ply=12):
    """90 degree included angle. No screw pilot is subtracted from the receiving part."""
    r, R = spec.ClearanceDiameter/2, spec.HeadDiameter/2
    taper = R-r
    return Part.makeCone(R, r, taper, p, n).fuse(Part.makeCylinder(r, ply-taper, p+n*taper, n))


def screw_volume():
    # Reviewed 12 mm entry, 2 mm frustum followed by a 10 mm Ø4 cylinder.
    return math.pi * (2*(4**2 + 4*2 + 2**2)/3 + 10*2**2)


def screw_controls(b, mode, spec):
    opt = b.getObject("PlywoodScrewParameters")
    check(opt and opt.TypeId == "App::VarSet", "screw missing VarSet")
    for prop, value in spec._asdict().items():
        check(opt.getTypeIdOfProperty(prop) == "App::PropertyLength"
              and not {"ReadOnly", "Hidden"}.intersection(opt.getEditorMode(prop))
              and prop not in dict(opt.ExpressionEngine)
              and abs(getattr(opt, prop).Value-value) <= EPS, "screw input " + prop)
    for prop in ("Engagement", "ScrewCount", "GeometryStatus"):
        locked(opt, prop)
    check(opt.GeometryStatus.startswith("PASS") and opt.ScrewCount == (56 if mode == "Off" else 64)
          and abs(opt.Engagement.Value-(spec.ScrewLength-b.BoardParameters.PlywoodThickness.Value)) <= EPS,
          "screw status")
    check(b.TurnedBase.BaseFeature == b.LowerPilotPocket, "screw turned stock link")
    for name, tip in SCREW_TIPS.items():
        check(b.getObject(name).Tip == b.getObject(tip), "screw body tip " + name)
    for prefix in SCREW_FEATURES:
        sketch, hole = (b.getObject(prefix+"Screw"+suffix) for suffix in ("Sketch", "Hole"))
        expressions = dict(hole.ExpressionEngine)
        check(sketch.FullyConstrained and hole.Profile[0] == sketch and
              hole.Suppressed == (prefix.endswith("Upper") and mode == "Off")
              and hole.HoleCutType == "Countersink"
              and abs(hole.HoleCutCountersinkAngle.Value-90) <= EPS
              and expressions.get("Diameter") == "PlywoodScrewParameters.ClearanceDiameter"
              and expressions.get("HoleCutDiameter") == "PlywoodScrewParameters.HeadDiameter",
              "screw disconnected " + prefix)


def screw_faces(shape, sites, spec=DEFAULT, ply=12):
    """Measure both cone rims and the entire straight bore on the installed entry part."""
    r, R = spec.ClearanceDiameter/2, spec.HeadDiameter/2
    taper = R-r
    cones, cylinders = [], []
    for f in shape.Faces:
        surface = f.Surface
        if surface.TypeId == "Part::GeomCone":
            cones.append(f)
        elif surface.TypeId == "Part::GeomCylinder" and abs(surface.Radius-r) <= EPS:
            cylinders.append(f)
    check(len(cones) == len(cylinders) == len(sites), "screw bore count")
    errors = []
    for site in sites:
        p, n = site.p, site.n
        cone = min(cones, key=lambda f: (f.BoundBox.Center-p).Length)
        cones.remove(cone)
        rims = [e.Curve for e in cone.Edges if e.Curve.TypeId == "Part::GeomCircle"]
        check(len(rims) == 2, "screw incomplete cone " + site.key)
        mouth, inner = sorted(rims, key=lambda e: -e.Radius)
        mid = p+n*((ply+taper)/2)
        bore = min(cylinders, key=lambda f: (f.BoundBox.Center-mid).Length)
        cylinders.remove(bore)
        errors.extend(((mouth.Location-p).Length, (inner.Location-p-n*taper).Length,
                       (bore.BoundBox.Center-mid).Length))
        check(close_values((mouth.Radius, inner.Radius, abs(bore.Surface.Axis.dot(n)), cone.Area, bore.Area),
                           (R, r, 1, math.pi*(R+r)*taper*math.sqrt(2), 2*math.pi*r*(ply-taper))),
              "screw countersink or bore " + site.key)
    error = max(errors, default=0)
    check(error <= EPS, "screw centre error " + str(error))
    return error


def members(b):
    solids = {}
    for obj in b.FrameAssembly.Group:
        if not hasattr(obj, "Shape"):
            continue
        if obj.Name in ("Array", "Array001"):
            prefix = "Long" if obj.Name == "Array" else "Cross"
            axis = 1 if prefix == "Long" else 0
            ordered = sorted(obj.Shape.Solids, key=lambda s: s.BoundBox.Center[axis])
            solids.update({prefix+str(i): s for i, s in enumerate(ordered, 1)})
        else:
            solids[obj.Name] = obj.Shape
    return solids


def support(receiver, shanks, name):
    group = Part.makeCompound(shanks)
    check(abs(receiver.common(group).Volume-group.Volume) <= EPS, "screw support " + name)


def screws(b, mode="Solid", height=150, spec=DEFAULT, **board):
    """Check every installed axis and the entire nominal engagement inside its intended receiver."""
    screw_controls(b, mode, spec)
    ply = board.get("ply", 12)
    reach = spec.ScrewLength-ply
    shapes = members(b)
    entries, shanks = defaultdict(list), defaultdict(list)
    rows = positions(mode, height, spec, **board)
    for site in rows:
        entries[site.entry].append(site)
        shanks[site.receiver].append(Part.makeCylinder(spec.ScrewDiameter/2, reach,
                                                        site.p+site.n*ply, site.n))
    check(len(entries) == 8, "screw entry count")
    errors = [screw_faces(shape, entries.get(name, []), spec, ply) for name, shape in shapes.items()]
    for name, probes in shanks.items():
        support(shapes[name], probes, name)
    groups = [sum(site.key.startswith(group) for site in rows) for group in "ABCD"]
    check(groups == [12, 8 if mode == "Off" else 16, 28, 8], "screw coverage")
    return dict(groups=groups, count=len(rows), clearance_mm=spec.ClearanceDiameter, head_mm=spec.HeadDiameter,
                screw_mm=spec.ScrewDiameter, engagement_mm=reach, stations_mm=list(spec[-3:]),
                max_axis_error_mm=max(errors))


def screw_clearance(b, mode):
    """Retain the review's exterior Ø20 × 80 mm access gauge and inter-screw separation."""
    rows = positions(mode)
    pairs = {tuple(sorted((s.entry, s.receiver))) for s in rows}
    check(len(pairs) == (34 if mode == "Off" else 42), "screw joints")
    shapes = [(solid, solid.BoundBox) for solid in b.FullAssembly.Shape.Solids]
    tools = []
    nearest = math.inf
    for site in rows:
        p, n = site.p, site.n
        gauge = Part.makeCylinder(10, 80, p, -n)
        for solid, box in shapes:
            if box.intersect(gauge.BoundBox):
                check(abs(solid.common(gauge).Volume) <= EPS, "screw access " + site.key)
        # Include the entire entry cut and the full nominal thread envelope in the receiver.
        tool = Part.makeCompound([screw_tool(p, n), Part.makeCylinder(1.75, 18, p+n*12, n)])
        for other in tools:
            box = tool.BoundBox
            if math.isfinite(nearest):
                box.enlarge(nearest)
                if not box.intersect(other.BoundBox):
                    continue
            nearest = min(nearest, tool.distToShape(other)[0])
        tools.append(tool)
    check(abs(nearest-10.25) <= EPS, "screw separation")
    return dict(gauges=len(rows), min_gap_mm=nearest, addressed=len(pairs))


def expected_masters(a, mode, diameter, depth):
    """Derive expected solids from the V17 reference and independent approved cuts."""
    masters = {name: a.getObject(name).Shape for name in frame.MASTERS}
    masters["Body012"] = frame.approved_end(a, 150)
    if mode == "Solid":
        masters["Body"] = a.Pad024.Shape
    # Derive the active local sets from independent V17 link placements, never from V22.
    cutters = defaultdict(list)
    for _, name, p, n in pilot_axes(mode, 150):
        if name not in ("SideSouth", "EndWest", "BraceSW", "LowerBraceSW"):
            continue
        link = a.getObject(name)
        inverse = link.Placement.inverse()
        q = inverse.multVec(p)
        axis = inverse.Rotation.multVec(n)
        cutters[link.LinkedObject.Name].append(Part.makeCylinder(diameter/2, depth+1, q-axis, axis))
    check(len(cutters) == 3 and all(len(items) == 6 for items in cutters.values()), "pilot master count")
    for name, tools in cutters.items():
        original = masters[name]
        masters[name] = original.cut(Part.makeCompound(tools))
        check(abs(original.Volume-masters[name].Volume-6*math.pi*(diameter/2)**2*depth) <= EPS,
              "pilot material " + name)
    # At the default equal insets both handed lower braces have the same geometry.
    cutters = defaultdict(list)
    for site in positions(mode):
        if site.entry not in ("SideSouth", "EndWest", "LowerBraceSW"):
            continue
        link = a.getObject(site.entry)
        inverse = link.Placement.inverse()
        cutters[link.LinkedObject.Name].append(screw_tool(inverse.multVec(site.p),
                                                          inverse.Rotation.multVec(site.n)))
    for name, tools in cutters.items():
        original = masters[name]
        masters[name] = original.cut(Part.makeCompound(tools))
        check(abs(original.Volume-masters[name].Volume-len(tools)*screw_volume()) <= EPS,
              "screw material " + name)
    masters["TurnedLowerBrace"] = masters["LowerCornerBrace"]
    return masters


def frame_geometry(a, b, mode, count, diameter, depth):
    """V18 frame comparison with exact pilot, clearance and countersink removals."""
    for doc in (a, b):
        check(not [o.Name for o in doc.Objects if {"Invalid", "Touched"} & set(o.State)],
              "unsettled " + doc.Name)
        shape = doc.FrameAssembly.Shape
        check(shape.isValid() and len(shape.Solids) == count == doc.AssemblyDimensions.PlywoodPartCount,
              "inventory " + doc.Name)
    check(frame.members(a) == frame.members(b), "missing assembly member")
    masters = expected_masters(a, mode, diameter, depth)
    deltas = [equivalent(shape, b.getObject(name).Shape, name) for name, shape in masters.items()]
    seats = {}
    for name in frame.members(a):
        ref, new = a.getObject(name), b.getObject(name)
        if not hasattr(ref, "Shape"):
            check(not hasattr(new, "Shape"), "unexpected shape " + name)
            continue
        wanted = ref.Shape
        if ref.TypeId == "App::Link" and ref.LinkedObject.Name in masters:
            target = "TurnedLowerBrace" if name in ("LowerBraceNW", "LowerBraceSE") else ref.LinkedObject.Name
            attached(new, b.getObject(target))
            wanted = masters[ref.LinkedObject.Name].copy()
            wanted.Placement = ref.Placement.multiply(wanted.Placement)
        if name in frame.ENDS:
            # Restore exactly the expected pilots and screw entries before applying V18 gauges.
            plugs = [Part.makeCylinder(diameter/2, depth, p, n)
                     for _, key, p, n in pilot_axes(mode, 150) if key == name]
            plugs.extend(screw_tool(s.p, s.n) for s in positions(mode) if s.entry == name)
            restored = new.Shape.fuse(Part.makeCompound(plugs)).removeSplitter()
            seats[name] = frame.gauges(restored, frame.ENDS[name], 900, 600, 150)
        check(len(wanted.Solids) == len(new.Shape.Solids), "solid count " + name)
        for i, (x, y) in enumerate(zip(wanted.Solids, new.Shape.Solids, strict=True)):
            deltas.append(equivalent(x, y, f"{name}[{i}]"))
    check(len(deltas) == count+7, "incomplete comparison")
    removed = a.FrameAssembly.Shape.Volume - b.FrameAssembly.Shape.Volume
    expected = 48*math.pi*(diameter/2)**2*depth + len(positions(mode))*screw_volume()
    check(abs(removed-expected) <= EPS, "pilot and screw frame volume")
    contacts = 0
    for x, y in itertools.combinations(b.FrameAssembly.Shape.Solids, 2):
        if x.BoundBox.intersect(y.BoundBox):
            check(abs(x.common(y).Volume) <= EPS, "plywood overlap")
            contacts += x.distToShape(y)[0] <= EPS
    return dict(contacts=contacts, solids=count, masters=7, panels=2, fixing_axes=20, setback_mm=150,
                seat_y_z_depth_mm=seats, clashes=0, max_difference_mm3=max(deltas))


def assembly(a, b, mode, *, gauges=False):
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
    measurements = pilots(b, mode)
    report = frame_geometry(a, b, mode, count, 2, 8)
    report["pilots"] = measurements
    report["screws"] = screws(b, mode)
    if gauges:
        report["screws"].update(screw_clearance(b, mode))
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
    return dict(corners(b, "Solid", 155), pilots=pilots(b, "Solid", 155), screws=screws(b, height=155))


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


def edit_pilots(b, record):
    """Independent controls must persist and continue to drive both brace options after reopening."""
    opt = b.CollarPilotParameters
    # Saving is possible after a direct VarSet edit. Invalid dimensions
    # must flag a failure in the native document without a running macro.
    for prop, invalid, restored, reason in (
        ("PilotDepth", 12, 8, "FAIL - pilot breakthrough"),
        ("PilotDiameter", 3, 2, "FAIL - pilot diameter"),
    ):
        setattr(opt, prop, invalid)
        recompute(b)
        check(opt.GeometryStatus == reason, "control unsafe " + prop)
        setattr(opt, prop, restored)
        recompute(b)
        pilots(b, "Solid")
    opt.PilotDiameter = 1.8
    recompute(b)
    pilots(b, "Solid", diameter=1.8)
    opt.PilotDepth = 7
    recompute(b)
    record("N29-pilot-edit", dict(pilots=pilots(b, "Solid", diameter=1.8, depth=7), screws=screws(b)))
    path = Path("EditedPilots.FCStd")
    check(not path.exists(), "reused pilot edit")
    b.saveAs(str(path.resolve()))
    App.closeDocument(b.Name)
    b = frame.load(path)
    recompute(b)
    record("N30-pilot-reopen", dict(pilots=pilots(b, "Solid", diameter=1.8, depth=7), screws=screws(b)))
    p = b.BoardParameters
    p.Length, p.Width, p.PlywoodThickness = 1000, 650, 13
    for mode in ("Solid", "Through", "Off"):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        pilots(b, mode, diameter=1.8, depth=7, length=1000, width=650, ply=13)
        screws(b, mode, length=1000, width=650, ply=13)
    p.Length, p.Width, p.PlywoodThickness = 900, 600, 12
    b.CornerBraceParameters.UpperBraceMode = "Solid"
    b.CollarPilotParameters.PilotDiameter = 2
    b.CollarPilotParameters.PilotDepth = 8
    recompute(b)
    pilots(b, "Solid")
    return b


def pilot_damage(b, record):
    def test(key, name, shape):
        check(shape.isValid() and len(shape.Solids) == 1, "broken test specimen " + key)
        expected = [(p, n, 8) for _, part, p, n in pilot_axes("Solid", 150) if part == name]
        record(key, reject("pilot", lambda: measure(shape, expected, 2, name)))

    # A shifted blind bore removes the correct amount of material. Moving it
    # to the far face also preserves the entire part volume and bounding box.
    side, end, upper = b.SideSouth.Shape, b.EndWest.Shape, b.BraceSW.Shape
    x, y, z = V(-1, 0, 0), V(0, -1, 0), V(0, 0, 1)
    mouth = V(-375, -268, 138)
    filled = upper.fuse(Part.makeCylinder(1, 8, mouth, z)).removeSplitter()
    test("N31-pilot-loss", "BraceSW", filled)
    shifted = filled.cut(Part.makeCylinder(1, 8, mouth+x, z))
    check(abs(shifted.Volume-upper.Volume) <= EPS, "shift changes volume")
    test("N32-pilot-shift", "BraceSW", shifted)
    deeper = side.cut(Part.makeCylinder(1, 9, V(-377, -288, 48), y)).removeSplitter()
    test("N33-pilot-depth", "SideSouth", deeper)
    pierced = end.cut(Part.makeCylinder(1, 12, V(-438, -227, 78), x)).removeSplitter()
    test("N34-pilot-breakthrough", "EndWest", pierced)
    reverse = filled.cut(Part.makeCylinder(1, 8, mouth+z*12, -z))
    check(abs(reverse.Volume-upper.Volume) <= EPS, "face reversal changes volume")
    test("N35-pilot-face", "BraceSW", reverse)
    extra = b.LowerBraceSW.Shape.cut(Part.makeCylinder(1, 8, V(-376, -268, 12), -z))
    test("N36-pilot-extra", "LowerBraceSW", extra)
    b.SidePilotPocket.setExpression("Length", None)
    recompute(b)
    record("N37-pilot-driver", reject("control", lambda: controls(b, "Solid", 2, 8)))


def edit_screws(b, record):
    for key, value in EDITED._asdict().items():
        setattr(b.PlywoodScrewParameters, key, value)
    recompute(b)
    edited_diamond_holes(b)
    record("N38-screw-edit", dict(screws=screws(b, spec=EDITED), pilots=pilots(b, "Solid")))
    path = Path("EditedScrews.FCStd")
    check(not path.exists(), "reused screw edit")
    b.saveAs(str(path.resolve()))
    App.closeDocument(b.Name)
    b = frame.load(path)
    recompute(b)
    edited_diamond_holes(b)
    record("N39-screw-reopen", dict(screws=screws(b, spec=EDITED), pilots=pilots(b, "Solid")))
    # Equal default insets disguise swapping the two grid members at NW and SE.
    b.BoardParameters.LongitudinalInset = 102
    b.BoardParameters.CrossMemberInset = 98
    for mode in ("Solid", "Through", "Off"):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        screws(b, mode, spec=EDITED, long_inset=102, cross_inset=98)
    App.closeDocument(b.Name)


def screw_damage(b, record):
    rows = positions("Solid")
    lookup = {s.key: s for s in rows}

    def test(key, site, shape, active=rows):
        check(shape.isValid() and len(shape.Solids) == 1, "invalid screw defect " + key)
        wanted = [s for s in active if s.entry == site.entry]
        record(key, reject("screw", lambda: screw_faces(shape, wanted)))

    base, brace, corner = lookup["B01"], lookup["D01"], lookup["A01"]
    missing = b.EndWest.Shape.fuse(screw_tool(base.p, base.n)).removeSplitter()
    test("N40-screw-loss", base, missing)
    # Move an otherwise correct lower-brace hole without changing the removed volume.
    lower_fill = b.LowerBraceSW.Shape.fuse(screw_tool(brace.p, brace.n)).removeSplitter()
    shifted = lower_fill.cut(screw_tool(brace.p + V(1, 0, 0), brace.n))
    check(abs(shifted.Volume-b.LowerBraceSW.Shape.Volume) <= EPS, "shifted screw volume")
    test("N41-screw-shift", brace, shifted)
    cap = b.EndWest.Shape.fuse(screw_tool(corner.p, corner.n)).removeSplitter()
    backwards = cap.cut(screw_tool(corner.p+corner.n*12, -corner.n))
    test("N42-screw-cone", corner, backwards)
    oversize = cap.cut(screw_tool(corner.p, corner.n, DEFAULT._replace(ClearanceDiameter=4.5)))
    test("N43-screw-diameter", corner, oversize)
    # A tab-centred screw runs wholly in the member and cannot clamp the side wall.
    axis = lookup["C01"]
    bad = V(axis.p.x, axis.p.y, 49.5)
    screw = Part.makeCylinder(1.75, 30, bad, axis.n)
    support(members(b)[axis.receiver], [screw], axis.receiver)
    record("N44-screw-tab", reject("screw", lambda: support(b.SideSouth.Shape,
                                                            [screw_tool(bad, axis.n)], axis.entry)))
    b.CornerBraceParameters.UpperBraceMode = "Off"
    recompute(b)
    top = lookup["B04"]
    extra = b.SideSouth.Shape.cut(screw_tool(top.p, top.n))
    test("N45-screw-extra", top, extra, positions("Off"))
    screw_controls(b, "Off", DEFAULT)
    b.LowerGridScrewHole.setExpression("Diameter", None)
    recompute(b)
    record("N46-screw-driver", reject("screw", lambda: screw_controls(b, "Off", DEFAULT)))


def diamond_controls(b, nl, nc, width, gap=5, *, blocked=False):
    """900 x 600 review board. Neither a size edit nor a limit may silently move a web."""
    panel = b.BoardParameters
    opt = b.DiamondParameters
    check(opt.Enabled is True, "diamond option inactive")
    check((panel.LongitudinalCount, panel.CrossMemberCount) == (nl, nc)
          and close_values([getattr(panel, k).Value for k in (
              "Length", "Width", "PlywoodThickness", "LongitudinalInset", "CrossMemberInset")],
              [900, 600, 12, 100, 100]), "diamond changed the board")
    expr = dict(opt.ExpressionEngine)
    for name, value in (("DiamondWidth", width), ("MinimumGap", gap)):
        check(opt.getTypeIdOfProperty(name) == "App::PropertyLength"
              and not {"ReadOnly", "Hidden"}.intersection(opt.getEditorMode(name))
              and name not in expr and abs(getattr(opt, name).Value-value) <= EPS, "diamond input " + name)
    for name in ("MaximumLongitudinals", "MaximumCrossmembers", "ClearLongitudinals", "ClearCrossmembers",
                 "GeometryStatus", "DiamondCount", "DiamondScrewCount"):
        check("ReadOnly" in opt.getEditorMode(name) and expr.get(name), "diamond driver " + name)
    limits = [1 + math.floor(span/(width+gap)) for span in (376, 676)]
    check([opt.MaximumLongitudinals, opt.MaximumCrossmembers] == limits, "diamond spacing limits")
    check(blocked == (nl > limits[0] or nc > limits[1])
          and opt.GeometryStatus.startswith("FAIL" if blocked else "PASS"), "diamond status " + opt.GeometryStatus)
    if blocked:
        check(opt.DiamondCount == opt.DiamondScrewCount == 0
              and all(link.LinkedObject == b.EmptyUpperBrace for link in b.Diamonds.Group)
              and not hasattr(b.Diamonds, "Shape"),
              "diamond held grid still installed")
    return dict(grid=[nl, nc], limits=limits, width_mm=width, target_mm=gap, blocked=blocked)


def diamond_sites(nl, nc, width, ix=100, iy=100):
    """Independently enumerate crossings, omitting only lower brace intersections."""
    result = {}
    for i, j in itertools.product(range(nl), range(nc)):
        x = -(438-ix) + j*2*(438-ix)/(nc-1)
        y = -(288-iy) + i*2*(288-iy)/(nl-1)
        # Lower brace hypotenuse advances 150 mm from the inside corner.
        if (438-abs(x)) + (288-abs(y)) <= 150 + width/2 + 10:
            continue
        outer = i in (0, nl-1)
        sites = []
        for sign in (-1, 1):
            for target, dx, dy in (("Long"+str(i+1), sign*44, 0),
                                   ("Cross"+str(j+1), 0, sign*(24 if outer else 44))):
                key = f"L{i+1}C{j+1} {target} {sign}"
                sites.append(Site(key, "Diamond", target, V(x+dx, y+dy, 0), V(0, 0, 1)))
        result[(x, y)] = sites
    return result


def diamond_match(solids, expected):
    check(len(solids) == len(expected) > 0, "diamond inventory")
    left = list(solids)
    matched = {}
    for xy in expected:
        centre = V(*xy, 6)
        s = min(left, key=lambda body: (body.BoundBox.Center-centre).Length)
        check((s.BoundBox.Center-centre).Length <= EPS, "diamond displaced " + str(xy))
        matched[xy] = s
        left.remove(s)
    return matched


def diamond_profile(solid, xy, width, sites, spec=DEFAULT):
    # Each pointed tip loses 10 mm along its axis, leaving a 20 mm flat.
    half = width/2
    points = [V(xy[0]+x, xy[1]+y, 0) for x, y in (
        (half, 10), (10, half), (-10, half), (-half, 10),
        (-half, -10), (-10, -half), (10, -half), (half, -10))]
    blank = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, 12))
    area = 2*(half+10)**2 - 4*100
    check(abs(blank.Volume-12*area) <= EPS, "diamond oracle")
    for s in sites:
        station = max(abs(s.p.x-xy[0]), abs(s.p.y-xy[1]))
        rim = min(half-station, (half+10-station)/math.sqrt(2))-spec.HeadDiameter/2
        check(rim >= 2-EPS, "diamond screw rim " + s.key)
    tools = Part.makeCompound([screw_tool(s.p, s.n, spec) for s in sites])
    wanted = blank.cut(tools)
    delta = abs(wanted.Volume + solid.Volume - 2*wanted.common(solid).Volume)
    check(solid.isValid() and len(solid.Solids) == 1 and delta <= EPS
          and abs(solid.Volume-wanted.Volume) <= EPS, "diamond profile " + str(xy))
    return delta


def edited_diamond_holes(b):
    """The shared V23 clearance and head edits must reach both diamond patterns."""
    expected = diamond_sites(3, 4, 140)
    for centre, plate in diamond_match(b.Diamonds.Shape.Solids, expected).items():
        screw_faces(plate, expected[centre], EDITED)
        diamond_profile(plate, centre, 140, expected[centre], EDITED)


def diamond_gap(solids, target):
    distances = []
    for one, other in itertools.combinations(solids, 2):
        # Remove remote pairs once the first gap has been measured.
        if distances:
            around = one.BoundBox
            around.enlarge(min(distances))
            if not around.intersect(other.BoundBox):
                continue
        clearance = one.distToShape(other)[0]
        check(clearance >= target-EPS, f"diamond edge gap {clearance}")
        distances.append(clearance)
    return min(distances)


def diamond_wire(web, site, spec=DEFAULT):
    """Measure the actual crossmember bores against the nearest side of the screw tip."""
    bores = [f for f in web.Faces if f.Surface.TypeId == "Part::GeomCylinder"
             and abs(f.Surface.Radius-15) <= EPS]
    check(len(bores) == 2, "wire opening count " + site.key)
    gaps = []
    for face, y in zip(sorted(bores, key=lambda f: f.BoundBox.Center.y), (-238, 238), strict=True):
        centre = face.BoundBox.Center
        check((centre - V(site.p.x, y, 49.5)).Length <= EPS
              and abs(face.Area - 2*math.pi*15*12) <= EPS, "wire opening location " + site.key)
        lateral = max(0, abs(centre.y-site.p.y)-spec.ScrewDiameter/2)
        gaps.append(math.hypot(lateral, centre.z-spec.ScrewLength)-face.Surface.Radius)
    check(min(gaps) >= 14.36-EPS, "wire screw clearance " + site.key)
    return min(gaps)


def diamond_interfaces(solids, plates, grid, expected, spec=DEFAULT):
    """Check both bearings, full thread material and a straight driver below each entry."""
    contacts = 0
    probes = defaultdict(list)
    approaches, wire = [], []
    stock_boxes = [(body, body.BoundBox) for body in solids]
    obstacles = [(body, box) for body, box in stock_boxes if box.ZMin < -EPS]
    for xy, plate in plates.items():
        box = plate.BoundBox
        box.enlarge(EPS)
        for body, bounds in stock_boxes:
            if box.intersect(bounds):
                check(abs(plate.common(body).Volume) <= EPS, "diamond interference " + str(xy))
                contacts += int(plate.distToShape(body)[0] <= EPS)
        for s in expected[xy]:
            web = grid[s.receiver]
            check(plate.distToShape(web)[0] <= EPS, "diamond no contact " + s.key)
            shank = Part.makeCylinder(spec.ScrewDiameter/2, spec.ScrewLength-12, s.p+s.n*12, s.n)
            probes[s.receiver].append(shank)
            if s.receiver.startswith("Cross"):
                wire.append(diamond_wire(web, s, spec))
            gauge = Part.makeCylinder(10, 80, s.p, -s.n)
            for obstacle, bounds in obstacles:
                if gauge.BoundBox.intersect(bounds):
                    check(abs(gauge.common(obstacle).Volume) <= EPS, "diamond driver blocked " + s.key)
            # Panel screws extend 30 mm inwards. The lower brace screws run at 42 mm
            # inset with 4 mm heads. Keep the complete 10 mm radius approach clear.
            check(min(450-abs(s.p.x), 300-abs(s.p.y)) > 42+4+10
                  and all((s.p-other).Length > 20 for other in approaches), "diamond fixing clash " + s.key)
            approaches.append(s.p)
    check(contacts == 2*len(plates), "diamond contacts")
    for name, group in probes.items():
        support(grid[name], group, name)
    return dict(contacts=contacts, screws=sum(map(len, probes.values())), gauges=len(approaches),
                wire_mm=min(wire), clashes=0)


def diamond_assembly(a, b, mode, nl=3, nc=4, width=140, gap=5):
    report = diamond_controls(b, nl, nc, width, gap)
    opt = b.DiamondParameters
    check([opt.ClearLongitudinals, opt.ClearCrossmembers] == report["limits"], "diamond clear counts")
    check(not [o.Name for o in b.Objects if {"Invalid", "Touched"} & set(o.State)], "unsettled reinforcement")
    check(b.CornerBraceParameters.UpperBraceMode == mode
          and [o.Name for o in b.ReinforcedAssembly.Group] == ["FullAssembly", "Diamonds"]
          and [o.Name for o in b.Diamonds.Group] == ["DiamondOuter", "DiamondMiddle"]
          and all(o.Visibility for o in [b.ReinforcedAssembly, b.FullAssembly, b.Diamonds, *b.Diamonds.Group])
          and all(same_pose(o.Placement, App.Placement()) for o in (b.ReinforcedAssembly, b.FullAssembly,
                                                                   b.Diamonds)), "diamond installation")
    for stem, array in (("DiamondOuter", b.Array002), ("DiamondMiddle", b.Array003)):
        link = b.getObject(stem)
        body = b.getObject(stem+"Body")
        hole = b.getObject(stem+"ScrewHole")
        expressions = dict(hole.ExpressionEngine)
        check(link.LinkedObject == array and body.Tip == hole and not hole.Suppressed
              and b.getObject(stem+"Profile").FullyConstrained and b.getObject(stem+"ScrewSketch").FullyConstrained
              and hole.HoleCutType == "Countersink" and abs(hole.HoleCutCountersinkAngle.Value-90) <= EPS
              and expressions.get("Diameter") == "PlywoodScrewParameters.ClearanceDiameter"
              and expressions.get("HoleCutDiameter") == "PlywoodScrewParameters.HeadDiameter",
              "diamond feature chain " + stem)
    expected = diamond_sites(nl, nc, width)
    plates = diamond_match(b.Diamonds.Shape.Solids, expected)
    original, combined = b.FullAssembly.Shape, b.ReinforcedAssembly.Shape
    check(original.isValid() and combined.isValid() and len(original.Solids) == (20 if mode != "Off" else 16)+nl+nc
          and len(combined.Solids) == len(original.Solids) + len(plates)
          and abs(combined.Volume-original.Volume-sum(s.Volume for s in plates.values())) <= EPS
          and opt.DiamondCount == len(plates) and opt.DiamondScrewCount == 4*len(plates)
          and opt.TotalPlywoodParts == len(combined.Solids)-8
          and opt.TotalScrews == 28+4*(nl+nc)+8*(mode != "Off")+4*len(plates), "diamond stock")
    # Neither the reinforcement nor its screws cut the webs. Recompute both original V17
    # arrays at this count and compare every half-lap, shoulder and bore to the installation.
    a.BoardParameters.LongitudinalCount = nl
    a.BoardParameters.CrossMemberCount = nc
    recompute(a)
    reference, grid = members(a), members(b)
    changes, errors = [], []
    for family, count in (("Long", nl), ("Cross", nc)):
        for i in range(1, count+1):
            name = family+str(i)
            changes.append(equivalent(reference[name], grid[name], name))
    for xy, plate in plates.items():
        errors.append(screw_faces(plate, expected[xy]))
        changes.append(diamond_profile(plate, xy, width, expected[xy]))
    report.update(mode=mode, plates=len(plates), excluded=nl*nc-len(plates), solids=len(combined.Solids),
                  gap_mm=diamond_gap(list(plates.values()), gap), max_axis_error_mm=max(errors),
                  max_difference_mm3=max(changes))
    report.update(diamond_interfaces(original.Solids, plates, grid, expected))
    return report


def diamond_damage(b, record):
    expected = diamond_sites(3, 4, 140)
    solids = b.Diamonds.Shape.Solids
    matched = diamond_match(solids, expected)
    record("N55-diamond-loss", reject("diamond", lambda: diamond_match(solids[:-1], expected)))
    shifted = solids[0].copy()
    shifted.translate(V(1, 0, 0))
    record("N56-diamond-shift", reject("diamond", lambda: diamond_match([shifted, *solids[1:]], expected)))

    xy = next(iter(expected))
    plate, sites = matched[xy], expected[xy]
    short = plate.cut(Part.makeBox(2, 30, 14, V(xy[0]+69, xy[1]-15, -1)))
    check(short.isValid() and len(short.Solids) == 1 and short.Volume < plate.Volume, "invalid tip defect")
    record("N57-diamond-outline", reject("diamond", lambda: diamond_profile(short, xy, 140, sites)))

    # Copying the middle pattern to the outer row keeps the screw in wood but loses wiring clearance.
    near = next(s for s in sites if s.p.y < xy[1])
    wrong = near._replace(p=near.p-V(0, 20, 0))
    web = members(b)[near.receiver]
    support(web, [Part.makeCylinder(1.75, 18, wrong.p+wrong.n*12, wrong.n)], near.receiver)
    record("N58-diamond-wire", reject("wire", lambda: diamond_wire(web, wrong)))

    # Same removal volume, countersink driven from inside the joint.
    filled = plate.fuse(screw_tool(near.p, near.n)).removeSplitter()
    reverse = filled.cut(screw_tool(near.p+near.n*12, -near.n))
    check(reverse.isValid() and len(reverse.Solids) == 1 and abs(reverse.Volume-plate.Volume) <= EPS,
          "invalid countersink defect")
    record("N59-diamond-screw", reject("screw", lambda: screw_faces(reverse, sites)))
    b.DiamondParameters.setExpression("MaximumLongitudinals", None)
    recompute(b)
    record("N60-diamond-driver", reject("diamond", lambda: diamond_controls(b, 3, 4, 140)))

    other = matched[(xy[0], 0)].copy()
    other.translate(V(0, -43.1, 0))
    check(abs(plate.distToShape(other)[0]-4.9) <= EPS, "invalid gap defect")
    record("N61-diamond-gap", reject("diamond", lambda: diamond_gap([plate, other], 5)))


def diamond_exclusions(b):
    """Direct edits must recompute the clear limit and the actual installed arrays."""
    board, opt = b.BoardParameters, b.DiamondParameters
    board.LongitudinalInset = 95
    recompute(b)
    check(opt.GeometryStatus.startswith("PASS") and opt.DiamondCount == 4
          and (opt.ClearLongitudinals, opt.ClearCrossmembers) == (3, 2), "diamond wiring exclusions")
    # Both outer rows fail the wiring margin. Every middle crossing still receives one plate.
    expected = {xy: sites for xy, sites in diamond_sites(3, 4, 140, iy=95).items() if xy[1] == 0}
    for xy, plate in diamond_match(b.Diamonds.Shape.Solids, expected).items():
        diamond_profile(plate, xy, 140, expected[xy])

    # No middle rows, but the four corners now all clear a lower brace. This rejects a
    # fixed four-site subtraction and a row selector that cannot disable the middle array.
    board.LongitudinalInset, board.CrossMemberInset = 106, 114
    board.LongitudinalCount, board.CrossMemberCount = 2, 2
    opt.DiamondWidth = 100
    recompute(b)
    check(opt.GeometryStatus.startswith("PASS") and opt.DiamondCount == 4, "diamond clear corners")
    expected = diamond_sites(2, 2, 100, ix=114, iy=106)
    plates = diamond_match(b.Diamonds.Shape.Solids, expected)
    for xy, plate in plates.items():
        diamond_profile(plate, xy, 100, expected[xy])
    diamond_interfaces(b.FullAssembly.Shape.Solids, plates, members(b), expected)

    # The V23 gauge just touches at X 86. This holds every candidate,
    # including layouts with generous pitch and enough unbraced crossings.
    board.LongitudinalInset, board.CrossMemberInset = 100, 86
    board.LongitudinalCount, board.CrossMemberCount = 3, 4
    opt.DiamondWidth = 140
    recompute(b)
    check((opt.ClearLongitudinals, opt.ClearCrossmembers) == (0, 0)
          and opt.GeometryStatus.startswith("FAIL") and opt.DiamondCount == 0,
          "diamond lost frame clearance")

    # A legal pitch can still drive an end-panel screw into a bus opening.
    board.LongitudinalInset, board.CrossMemberInset = 100, 100
    board.Length, board.Width = 1000, 720
    board.LongitudinalCount, board.CrossMemberCount = 4, 6
    opt.DiamondWidth = 140
    recompute(b)
    check((opt.MaximumLongitudinals, opt.MaximumCrossmembers) == (4, 6)
          and (opt.ClearLongitudinals, opt.ClearCrossmembers) == (3, 6)
          and opt.GeometryStatus.startswith("FAIL") and opt.DiamondCount == 0,
          "diamond end wiring exception")
    board.Length, board.Width = 900, 600
    board.LongitudinalCount, board.CrossMemberCount = 3, 4
    recompute(b)


def diamond_trials(record):
    a, b = frame.load(frame.SOURCE), frame.load(frame.MODEL)
    b.DiamondParameters.Enabled = True
    recompute(b)
    record("N47-diamond-solid", diamond_assembly(a, b, "Solid"))
    for key, mode in (("N48-diamond-through", "Through"), ("N49-diamond-off", "Off")):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        record(key, diamond_assembly(a, b, mode))

    b.CornerBraceParameters.UpperBraceMode = "Solid"
    b.BoardParameters.CrossMemberCount = 5
    recompute(b)
    record("N50-diamond-count", diamond_assembly(a, b, "Solid", nc=5))
    b.BoardParameters.CrossMemberCount = 4
    diamond_exclusions(b)
    b.BoardParameters.LongitudinalCount = 4
    recompute(b)
    record("N51-diamond-limit", diamond_controls(b, 4, 4, 140, blocked=True))
    b.DiamondParameters.DiamondWidth = 120
    b.DiamondParameters.MinimumGap = 6
    recompute(b)
    diamond_controls(b, 4, 4, 120, 6, blocked=True)
    b.DiamondParameters.MinimumGap = 5
    recompute(b)
    record("N52-diamond-size", diamond_assembly(a, b, "Solid", nl=4, width=120))
    edited = Path("EditedDiamonds.FCStd")
    check(not edited.exists(), "reused reinforcement output")
    b.saveAs(str(edited.resolve()))
    App.closeDocument(b.Name)
    b = frame.load(edited)
    recompute(b)
    record("N53-diamond-reopen", diamond_assembly(a, b, "Solid", nl=4, width=120))
    b.BoardParameters.LongitudinalCount = 3
    b.DiamondParameters.DiamondWidth = 140
    for obj in b.Objects:
        obj.touch()
    recompute(b)
    record("N54-diamond-restore", diamond_assembly(a, b, "Solid"))
    diamond_damage(b, record)
    for doc in (a, b):
        App.closeDocument(doc.Name)


def switch_state(b, mode="Solid", *, enabled=False, nl=3, nc=4, width=140, gap=5, blocked=False):
    """Count installed material and bores independently of the VarSet totals."""
    opt, board = b.DiamondParameters, b.BoardParameters
    full, plates = b.ReinforcedAssembly, b.Diamonds
    expr = dict(opt.ExpressionEngine)
    check(getattr(full, "GeneratorRevision", "") == "V25" and "ReadOnly" in full.getEditorMode("GeneratorRevision")
          and "Enabled" in opt.PropertiesList and opt.getTypeIdOfProperty("Enabled") == "App::PropertyBool"
          and not {"ReadOnly", "Hidden"}.intersection(opt.getEditorMode("Enabled"))
          and "Enabled" not in expr and opt.Enabled is enabled, "switch selection")
    check(b.CornerBraceParameters.UpperBraceMode == mode
          and (board.LongitudinalCount, board.CrossMemberCount) == (nl, nc)
          and close_values([board.Length.Value, board.Width.Value, board.PlywoodThickness.Value,
                            board.LongitudinalInset.Value, board.CrossMemberInset.Value], [900, 600, 12, 100, 100]),
          "switch frame changed")
    check(close_values([opt.DiamondWidth.Value, opt.MinimumGap.Value], [width, gap]), "switch reset inputs")
    for name in ("GeometryStatus", "DiamondCount", "DiamondScrewCount", "TotalScrews", "TotalPlywoodParts",
                 "MaximumLongitudinals", "MaximumCrossmembers", "ClearLongitudinals", "ClearCrossmembers"):
        check(expr.get(name) and "ReadOnly" in opt.getEditorMode(name), "switch missing driver " + name)
    check(opt.getTypeIdOfProperty("ProfileWidth") == "App::PropertyDistance"
          and "Hidden" in opt.getEditorMode("ProfileWidth") and expr.get("ProfileWidth")
          and abs(opt.ProfileWidth.Value-(width if enabled else 140)) <= EPS, "switch dormant profile")
    limits = [opt.MaximumLongitudinals, opt.MaximumCrossmembers]
    clear = [opt.ClearLongitudinals, opt.ClearCrossmembers]
    expected = [1 + math.floor(span/(width+gap)) for span in (376, 676)] if enabled else [0, 0]
    check(limits == clear == expected and blocked == (enabled and (nl > limits[0] or nc > limits[1])),
          "switch spacing limits")
    status = "PASS - diamonds disabled" if not enabled else ("FAIL - diamond row pitch" if blocked else
                                                           "PASS - diamonds")
    check(opt.GeometryStatus == status, "switch incorrect status")
    check(all(item.GeometryStatus.startswith("PASS") for item in (b.EndFixingParameters, b.CornerFit,
              b.PlywoodScrewParameters, b.CollarPilotParameters)), "switch frame checks")
    check([o.Name for o in full.Group] == ["FullAssembly", "Diamonds"]
          and [o.Name for o in plates.Group] == ["DiamondOuter", "DiamondMiddle"]
          and all(o.Visibility for o in [full, b.FullAssembly, plates, *plates.Group])
          and all(same_pose(o.Placement, App.Placement()) for o in (full, b.FullAssembly, plates))
          and not any(o.Visibility for o in [b.Array002, b.Array003, b.DiamondOuterBody, b.DiamondMiddleBody]),
          "switch installation")
    installed = len(diamond_sites(nl, nc, width)) if enabled and not blocked else 0
    sources = [b.Array002, b.Array003] if installed else [b.EmptyUpperBrace]*2
    check([link.LinkedObject for link in plates.Group] == sources
          and all(dict(link.ExpressionEngine).get("LinkedObject") for link in plates.Group), "switch link targets")
    if not installed:
        check(not hasattr(plates, "Shape") and not any("Invalid" in o.State for o in b.Objects),
              "switch inactive geometry")
    base, combined = b.FullAssembly.Shape, full.Shape
    solids = len(combined.Solids)
    count = len(plates.Shape.Solids) if installed else 0
    volume = plates.Shape.Volume if installed else 0
    check(base.isValid() and combined.isValid() and len(base.Solids) == 16+4*(mode != "Off")+nl+nc
          and solids == len(base.Solids)+count and abs(combined.Volume-base.Volume-volume) <= EPS
          and opt.DiamondCount == count == installed and opt.TotalPlywoodParts == solids-8,
          "switch plywood inventory")
    frame_holes = sum(f.Surface.TypeId == "Part::GeomCone" for f in b.FrameAssembly.Shape.Faces)
    holes = sum(f.Surface.TypeId == "Part::GeomCone" for f in plates.Shape.Faces) if installed else 0
    check(frame_holes == 28+4*(nl+nc)+8*(mode != "Off") == b.PlywoodScrewParameters.ScrewCount
          and holes == opt.DiamondScrewCount == 4*count and opt.TotalScrews == frame_holes+holes,
          "switch screw inventory")
    return dict(mode=mode, enabled=enabled, grid=[nl, nc], width_mm=width, target_mm=gap, limits=limits,
                clear=clear, plates=count, diamond_screws=holes, solids=solids, plywood=solids-8,
                screws=frame_holes+holes, blocked=blocked)


def switch_damage(record):
    """Mutate independent copies. Require each failure to identify the intended fault."""
    with ZipFile(frame.MODEL) as z:
        doc = ET.fromstring(z.read("Document.xml"))
    props = doc.find("ObjectData/Object[@name='DiamondParameters']/Properties")
    props.remove(props.find("Property[@name='Enabled']"))
    record("N71-switch-loss", reject("switch", lambda: switch_input(doc)))

    def damaged(key, reason, mutate, **expected):
        b = frame.load(frame.MODEL)
        opt = b.DiamondParameters
        if expected:
            opt.Enabled = expected.get("enabled", False)
            opt.DiamondWidth = expected.get("width", 140)
            opt.MinimumGap = expected.get("gap", 5)
            b.BoardParameters.LongitudinalCount = expected.get("nl", 3)
            recompute(b)
            switch_state(b, **expected)
        mutate(b, opt)
        recompute(b)
        result = reject("switch", lambda: switch_state(b, **expected))
        check(result["rejected"] == "switch " + reason, "wrong switch rejection " + key)
        record(key, result)
        App.closeDocument(b.Name)

    damaged("N72-switch-ghost", "link targets",
            lambda b, p: b.DiamondOuter.setExpression("LinkedObject", "Array002._self"))
    damaged("N73-switch-driver", "missing driver DiamondCount",
            lambda b, p: p.setExpression("DiamondCount", None))
    damaged("N74-switch-totals", "screw inventory",
            lambda b, p: p.setExpression("TotalScrews", "PlywoodScrewParameters.ScrewCount + 32"))
    damaged("N75-switch-reset", "reset inputs", lambda b, p: setattr(p, "DiamondWidth", 140), width=120, gap=10)
    damaged("N76-switch-status", "incorrect status",
            lambda b, p: p.setExpression("GeometryStatus", "<<PASS - diamonds>>"), enabled=True, nl=4, blocked=True)


def switch_trials(record, delivered):
    """Reopen an edited disabled model, then switch it on and off without rebuilding."""
    for key, mode in (("N62-switch-solid", "Solid"), ("N63-switch-through", "Through"), ("N64-switch-off", "Off")):
        record(key, delivered[mode])
    a, b = frame.load(frame.SOURCE), frame.load(frame.MODEL)
    opt = b.DiamondParameters
    opt.Enabled, opt.DiamondWidth, opt.MinimumGap = True, 120, 10
    recompute(b)
    switch_state(b, enabled=True, width=120, gap=10)
    opt.Enabled = False
    recompute(b)
    switch_state(b, width=120, gap=10)
    edited = Path("OptionalDiamonds.FCStd")
    check(not edited.exists(), "reused switch output")
    b.saveAs(str(edited.resolve()))
    App.closeDocument(b.Name)
    b = frame.load(edited)
    switch_state(b, width=120, gap=10)
    recompute(b)
    record("N65-switch-reopen", switch_state(b, width=120, gap=10))
    original = [s.copy() for s in b.ReinforcedAssembly.Shape.Solids]
    board, opt = b.BoardParameters, b.DiamondParameters
    opt.Enabled = True
    recompute(b)
    diamond_assembly(a, b, "Solid", width=120, gap=10)
    for i, (source, actual) in enumerate(zip(original, b.FullAssembly.Shape.Solids, strict=True)):
        equivalent(source, actual, "switch frame " + str(i))
    record("N66-switch-reenable", switch_state(b, enabled=True, width=120, gap=10))

    # The V23 frame admits four rows. At 140 + 5 mm the diamonds admit only three.
    opt.Enabled, opt.DiamondWidth, opt.MinimumGap = False, 140, 5
    board.LongitudinalCount = 4
    recompute(b)
    a.BoardParameters.LongitudinalCount = 4
    recompute(a)
    for name in ("Array", "Array001"):
        equivalent(a.getObject(name).Shape, b.getObject(name).Shape, "switch dense " + name)
    record("N67-switch-dense", switch_state(b, nl=4))
    opt.Enabled = True
    recompute(b)
    record("N68-switch-hold", switch_state(b, nl=4, enabled=True, blocked=True))

    # Turning off the plates must never turn off the frame or wiring checks.
    opt.Enabled = False
    board.Length, board.Width, board.CrossMemberCount = 1000, 720, 6
    recompute(b)
    wire = b.PlywoodScrewParameters.GeometryStatus == "FAIL - screw wiring opening"
    board.Length, board.Width, board.LongitudinalCount, board.CrossMemberCount = 900, 600, 3, 4
    board.CrossMemberInset = 86
    recompute(b)
    access = b.EndFixingParameters.GeometryStatus == "FAIL - Crossmember access"
    check(not opt.Enabled and wire and access, "switch frame safety")
    record("N69-switch-wire", dict(enabled=opt.Enabled, wiring_blocked=wire, access_blocked=access))
    board.CrossMemberInset = 100
    for obj in b.Objects:
        obj.touch()
    recompute(b)
    check(not any({"Invalid", "Touched"} & set(o.State) for o in b.Objects), "switch unsettled frame")
    for i, (source, actual) in enumerate(zip(original, b.ReinforcedAssembly.Shape.Solids, strict=True)):
        equivalent(source, actual, "switch restored frame " + str(i))
    record("N70-switch-restore", switch_state(b))
    for doc in (a, b):
        App.closeDocument(doc.Name)
    switch_damage(record)


def run(record):
    before = inputs()
    record("N01-inputs", before)
    a, b = frame.load(frame.SOURCE), frame.load(frame.MODEL)
    delivered = {"Solid": switch_state(b, "Solid")}
    a.UpperBracePassage.setExpression("Suppressed", None)
    record("N02-masters", stock.masters(a, b))
    record("N03-solid", assembly(a, b, "Solid", gauges=True))
    for obj in b.Objects:
        obj.touch()
    recompute(b)
    record("N04-recompute", assembly(a, b, "Solid"))
    check(switch_state(b, "Solid") == delivered["Solid"], "switch drift on full recompute")
    for key, mode in (("N05-through", "Through"), ("N06-off", "Off")):
        b.CornerBraceParameters.UpperBraceMode = mode
        recompute(b)
        record(key, assembly(a, b, mode, gauges=True))
        delivered[mode] = switch_state(b, mode)

    b.CornerBraceParameters.UpperBraceMode = "Solid"
    b.BoardParameters.FrameHeight = 155
    recompute(b)
    record("N07-height", changed_height(b))
    edited = Path("EditedV25.FCStd")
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
    b = frame.load(frame.MODEL)
    recompute(b)
    b = edit_pilots(b, record)
    pilot_damage(b, record)
    App.closeDocument(b.Name)
    b = frame.load(frame.MODEL)
    b.DiamondParameters.Enabled = True
    recompute(b)
    edit_screws(b, record)
    b = frame.load(frame.MODEL)
    recompute(b)
    screw_damage(b, record)
    App.closeDocument(b.Name)
    diamond_trials(record)
    switch_trials(record, delivered)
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
