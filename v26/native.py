"""Isolated V26 checks on the installed solids of the saved 900 × 600 board.

Use the frozen V17 model and the reviewed V25 measurement routines. All V26
dimensions below are independent of the generator and its VarSet expressions.
"""
import FreeCAD as App
import Part

import base64
from collections import defaultdict
import hashlib
import itertools
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

V25 = "8868e75d9783b51b84d8525de8f4de780bcfb78be0a049454c180d7ba3c88ceb"
if hashlib.sha256(Path("v25_native.py").read_bytes()).hexdigest() != V25:
    raise ValueError("unreviewed V25 oracle")
import v25_native as prior
from v18_native import EPS, V, check, close_values, digest, equivalent, recompute, reject

IDS = (
    "N01-inputs", "N02-solid", "N03-recompute", "N04-through", "N05-off",
    "N06-height", "N07-disabled", "N08-reopen", "N09-maximum", "N10-width",
    "N11-legacy", "N12-restore", "N13-finger-loss", "N14-finger-shift", "N15-slot-loss",
    "N16-slot-shift", "N17-lap-loss", "N18-seat-loss", "N19-plate-loss", "N20-driver-loss",
    "N21-brace-seat-loss", "N22-brace-seat-shift", "N23-unchanged",
)
SOURCE, MODEL, REPORT = prior.frame.SOURCE, prior.frame.MODEL, prior.frame.REPORT


def document(path):
    with ZipFile(path) as archive:
        check(len(archive.namelist()) == len(set(archive.namelist())), "duplicate resource")
        tree = ET.fromstring(archive.read("Document.xml"))
    check(not any(link.get("file") for link in tree.iter("XLink")), "external model")
    names = [e.get("name") for e in tree.findall("Objects/Object")]
    check(sorted(names) == sorted(set(names)) ==
          sorted(e.get("name") for e in tree.findall("ObjectData/Object")), "object inventory")
    return tree


def inputs():
    check(digest(SOURCE) == prior.frame.GOLDEN and digest(prior.POSITIONS) == prior.POSITIONS_SHA,
          "source substitution")
    version = App.Version()
    check(version[:4] == ["26", "3", "0", "49480 (Git)"] and version[-1] == prior.frame.FREECAD
          and Part.OCC_VERSION == "8.0.2", "unreviewed runtime")
    for module, pin in ((prior, V25), (prior.frame, prior.PINS["v18_native.py"]),
                        (prior.stock, prior.PINS["v19_native.py"])):
        path = Path(module.__file__).resolve()
        check(path == Path.cwd()/path.name and digest(path) == pin, "substituted helper " + path.name)
    src, target = document(SOURCE), document(MODEL)
    # The original frame closure has 145 native objects. Only the reviewed V18
    # setback, V20 mode, V21 stock and installed height readings may diverge.
    deps = {e.get("Name"): {obj.get("Name") for obj in e} for e in src.findall("Objects/ObjectDeps")}
    roots = {"FrameAssembly", "AssemblyDimensions", "Body", "LowerCornerBrace"}
    while roots != (expanded := roots.union(*(deps[k] for k in roots))):
        roots = expanded
    check(len(roots) == 145, "unknown V17 closure")
    source_objects = {o.get("name"): o for o in src.findall("ObjectData/Object")}
    installed = {o.get("name"): o for o in target.findall("ObjectData/Object")}
    for name in roots:
        original = source_objects[name]
        expressions = {e.get("path"): e.get("expression") for e in original.iter("Expression")}
        if name == "Sketch049":
            expressions["Constraints[0]"] = prior.frame.UPDATED
        elif name == "CornerBraceParameters":
            expressions["UpperBracesEnabled"] = prior.ENABLED
        elif name == "UpperBracePassage":
            expressions["Suppressed"] = prior.SOLID
        current = [(e.get("path"), e.get("expression")) for e in installed[name].iter("Expression")]
        if name == "AssemblyDimensions":
            # These readings are also checked numerically across height and selection edits.
            for key in ("InternalMemberHeight", "GridBaseHeight", "GridTopHeight", "GridToUpperBraceGap"):
                terms = [expr for path, expr in current if path == key]
                check(len(terms) == 1 and "DiamondParameters.FullHeight" in terms[0], "height expression " + key)
                expressions.pop(key, None)
                current.remove((key, terms[0]))
        check(sorted(expressions.items()) == sorted(current),
              "altered inherited driver " + name)
    props = target.find("ObjectData/Object[@name='DiamondParameters']/Properties")
    for key in ("FullHeight", "Enabled"):
        terms = props.findall(f"Property[@name='{key}']")
        check(len(terms) == 1 and terms[0].get("type") == "App::PropertyBool"
              and [node.get("value") for node in terms[0]] == ["true"], "switch saved " + key)
    # Draft's native array is the only Python proxy allowed in the model.
    original = src.find("ObjectData/Object[@name='Array']//Python")
    array = json.loads(base64.b64decode(original.get("value"), validate=True))
    # Two legacy arrays, two plates, then stock, brace and three lap patterns
    # per member direction. Draft records transient changed property names.
    names = ["Array"] + [f"Array{i:03d}" for i in range(1, 14)]
    # A GUI build may hide an array once while making its cut and again
    # when hiding the group. Require V17's exact non-visibility events.
    flags = array.pop("props_changed")
    check(len(list(target.iter("Python"))) == len(names), "unexpected proxy count")
    for name in names:
        proxies = target.findall(f"ObjectData/Object[@name='{name}']//Python")
        check(len(proxies) == 1, "missing or repeated proxy " + name)
        proxy = proxies[0]
        state = json.loads(base64.b64decode(proxy.get("value"), validate=True))
        changed = state.pop("props_changed")
        check(set(proxy.attrib) == set(original.attrib)
              and all(proxy.get(k) == original.get(k) for k in original.attrib if k != "value")
              and state == array and isinstance(changed, list)
              and changed in (flags, flags+["Visibility"], flags+["Visibility", "Visibility"]),
              "unreviewed array proxy " + name)
    return dict(source_sha256=digest(SOURCE), candidate_sha256=digest(MODEL),
                validator_sha256=digest(Path(__file__)), positions_sha256=digest(prior.POSITIONS),
                helper_sha256=prior.PINS["v18_native.py"], v19_sha256=prior.PINS["v19_native.py"],
                v25_sha256=V25, freecad=version, occt=Part.OCC_VERSION)


def controls(doc, enabled, full=True):
    settings = doc.DiamondParameters
    check(doc.ReinforcedAssembly.GeneratorRevision == "V26"
          and "ReadOnly" in doc.ReinforcedAssembly.getEditorMode("GeneratorRevision"), "revision")
    dimensions = doc.AssemblyDimensions
    height = doc.BoardParameters.FrameHeight.Value
    check(dict(dimensions.ExpressionEngine).get("InternalMemberHeight")
          and abs(dimensions.InternalMemberHeight.Value-height*(1 if full else 0.5)) <= EPS,
          "driver lost member height")
    check(close_values([dimensions.GridBaseHeight.Value, dimensions.GridTopHeight.Value,
                        dimensions.GridToUpperBraceGap.Value],
                       [0, height, 0] if full else [12, 12+height/2, height/2-24]), "driver grid heights")
    for link, legacy in ((doc.Longitudinals, doc.Array), (doc.Crossmembers, doc.Array001)):
        check(link in doc.FrameAssembly.Group and link.Visibility and not legacy.Visibility
              and dict(link.ExpressionEngine).get("LinkedObject") and (link.LinkedObject == legacy) != full,
              "driver member installation " + link.Name)
    expressions = dict(settings.ExpressionEngine)
    for key, value in (("Enabled", enabled), ("FullHeight", full)):
        check(settings.getTypeIdOfProperty(key) == "App::PropertyBool" and getattr(settings, key) is value
              and key not in expressions and not {"ReadOnly", "Hidden"}.intersection(settings.getEditorMode(key)),
              "driver switch " + key)
    projection = 12 if enabled and full else 0
    check(close_values((settings.FingerProjection.Value, settings.PlatedLapHeight.Value),
                       (projection, (height+projection)/2)), "driver finger size")
    for key in ("GeometryStatus", "DiamondCount", "DiamondScrewCount", "TotalScrews", "TotalPlywoodParts",
                "FingerCount", "FingerProjection", "PlatedLapHeight",
                "MaximumLongitudinals", "MaximumCrossmembers", "ClearLongitudinals", "ClearCrossmembers"):
        check(expressions.get(key) and "ReadOnly" in settings.getEditorMode(key), "driver lost " + key)
    check(all(item.GeometryStatus.startswith("PASS") for item in (
        settings, doc.EndFixingParameters, doc.CornerFit, doc.CollarPilotParameters, doc.PlywoodScrewParameters
    )), "assembly status")
    limits = (3, 5) if enabled else (0, 0)
    check((settings.MaximumLongitudinals, settings.MaximumCrossmembers) == limits
          and (settings.ClearLongitudinals, settings.ClearCrossmembers) == limits
          and close_values((settings.DiamondWidth.Value, settings.MinimumGap.Value), (140, 5)), "limits")


def joint_centres(x, y):
    """One tab on each arm. Outer Y screws occupy the inboard stations."""
    for sign in (-1, 1):
        yield x + sign*23, y, 0
        yield x, y + sign*(45 if abs(y) > EPS else 23), 1


def slot_walls(shape, xy):
    """Check all straight lands and all 16 half-cylinders through the plate.

    Ø5 mm relief centres sit 2.5 / sqrt(2) in from both straight edges.
    Account for OCC splitting a circular face across its parameter seam.
    """
    radius = 2.5
    inset = radius/math.sqrt(2)
    walls, arcs = [], []
    for face in shape.Faces:
        surf, box = face.Surface, face.BoundBox
        if surf.TypeId == "Part::GeomCylinder" and abs(surf.Radius-radius) <= EPS:
            check(close_values([box.ZMin, box.ZMax, abs(surf.Axis.z)], [0, 12, 1]), "slot relief depth")
            arcs.append((surf.Center.x, surf.Center.y, face.Area))
        if surf.TypeId == "Part::GeomPlane" and abs(box.ZLength-12) <= EPS:
            walls.append((box.Center.x, box.Center.y, face.Area))
    count = 0
    for x, y, axis in joint_centres(*xy):
        rx, ry = (8.1, 6.1) if axis == 0 else (6.1, 8.1)
        for sign in (-1, 1):
            for target in ((x+sign*rx, y, 24*(ry-2*inset)), (x, y+sign*ry, 24*(rx-2*inset))):
                check(sum(close_values(w, target) for w in walls) == 1, "slot wall " + str(target))
            for side in (-1, 1):
                point = x+sign*(rx-inset), y+side*(ry-inset)
                area = sum(a for u, v, a in arcs if close_values((u, v), point))
                check(abs(area-12*math.pi*radius) <= EPS, "slot relief " + str(point))
        count += 1
    check(abs(sum(a for _, _, a in arcs)-16*12*math.pi*radius) <= EPS, "slot extra relief")
    return count


def plate(shape, xy, sites):
    """Measure the octagon perimeter, the four bores and the net material."""
    x, y = xy
    sides = []
    for face in shape.Faces:
        if face.Surface.TypeId == "Part::GeomPlane" and abs(face.BoundBox.ZLength-12) <= EPS:
            c = face.BoundBox.Center
            sides.append((c.x-x, c.y-y, face.Area))
    for sign in (-1, 1):
        for expected in ((70*sign, 0, 240), (0, 70*sign, 240),
                         (40*sign, 40, 720*math.sqrt(2)), (40*sign, -40, 720*math.sqrt(2))):
            check(sum(close_values(side, expected) for side in sides) == 1, "plate profile")
    prior.screw_faces(shape, sites)
    count = slot_walls(shape, xy)
    # Extra area per relieved corner equals a semicircle less its inscribed right triangle.
    one_slot = 16.2*12.2 + 4*2.5**2*(math.pi/2-1)
    expected = 12*(2*80**2-4*100-4*one_slot)-4*prior.screw_volume()
    check(abs(shape.Volume-expected) <= EPS and shape.isValid(), "plate material")
    return count


def plate_set(solids, expected):
    check(len(solids) == len(expected), "plate inventory")
    return prior.diamond_match(solids, expected) if expected else {}


def axes(nc):
    return [-338+676*i/(nc-1) for i in range(nc)], [-188, 0, 188]


def grid_members(doc, nc):
    """Find the installed parts by envelope, without using any hidden source array."""
    grid = {}
    shapes = doc.FullAssembly.Shape.Solids
    xs, ys = axes(nc)
    for prefix, stations, axis, length in (("Long", ys, 0, 900), ("Cross", xs, 1, 600)):
        for i, station in enumerate(stations, 1):
            matches = []
            for s in shapes:
                bb = s.BoundBox
                sizes = (bb.XLength, bb.YLength)
                if close_values((bb.Center[axis], bb.Center[1-axis], sizes[axis], sizes[1-axis]),
                                (0, station, length, 12)):
                    matches.append(s)
            check(len(matches) == 1, f"member missing or duplicate {prefix} {station}")
            grid[prefix+str(i)] = matches[0]
    return grid


def tip(shape, x, y, axis):
    """The complete projection must be one piece with its member and end at Z 0."""
    dx, dy = (16, 12) if axis == 0 else (12, 16)
    ends = [f for f in shape.Faces if abs(f.BoundBox.ZMin) <= EPS and abs(f.BoundBox.ZMax) <= EPS
            and (f.BoundBox.Center-V(x, y, 0)).Length <= EPS]
    check(len(ends) == 1 and close_values([ends[0].Area, ends[0].BoundBox.XLength, ends[0].BoundBox.YLength],
                                         [192, dx, dy]), f"finger wrong tip {x} {y}")


def lap(shape, x, y, axis, z):
    """Measure the horizontal floor of the top slot or ceiling of the bottom slot."""
    dx, dy = (12.2, 12) if axis == 0 else (12, 12.2)
    faces = [f for f in shape.Faces if abs(f.BoundBox.ZMin-z) <= EPS and abs(f.BoundBox.ZMax-z) <= EPS
             and (f.BoundBox.Center-V(x, y, z)).Length <= EPS]
    check(len(faces) == 1 and close_values([faces[0].Area, faces[0].BoundBox.XLength,
                                          faces[0].BoundBox.YLength], [dx*dy, dx, dy]),
          f"lap wrong width or height {x} {y} at {z}")
    return faces[0].BoundBox.Center.z


def seat(shape, axis, offset, stations, plated, height, mode):
    """Independent side profile swept across 12 mm. Includes both end tabs,
    wire passages, every slot, both brace seats and all integral fingers.
    """
    half = 288 if axis else 438
    outer = abs(abs(offset)-(338 if axis else 188)) <= EPS
    bottom = 12 if outer else 0
    top = height-12 if outer and mode != "Off" else height
    tab_low, tab_high = 12+height/8, 12+3*height/8
    # The hypotenuse on each 150 mm triangular brace meets the near face
    # of the outer member 150 - (100 - 6) = 56 mm from the panel.
    run = half-56
    edge = [(-half, bottom)]
    if bottom:
        edge.extend([(-run, bottom), (-run, 0)])
    for c in stations:
        radius = 45 if axis and abs(c) > EPS else 23
        z = 12 if c in plated else 0
        if z:
            edge.extend([(c-70, 0), (c-70, z), (c-radius-8, z), (c-radius-8, 0),
                         (c-radius+8, 0), (c-radius+8, z)])
        if axis:
            level = (height+z)/2
            edge.extend([(c-6.1, z), (c-6.1, level), (c+6.1, level), (c+6.1, z)])
        if z:
            edge.extend([(c+radius-8, z), (c+radius-8, 0), (c+radius+8, 0),
                         (c+radius+8, z), (c+70, z), (c+70, 0)])
    if bottom:
        edge.extend([(run, 0), (run, bottom)])
    edge.extend([(half, bottom), (half, tab_low), (half+12, tab_low), (half+12, tab_high),
                 (half, tab_high), (half, top)])
    if top != height:
        edge.extend([(run, top), (run, height)])
    if not axis:
        for c in reversed(stations):
            level = (height+12*(c in plated))/2
            edge.extend([(c+6.1, height), (c+6.1, level), (c-6.1, level), (c-6.1, height)])
    if top != height:
        edge.extend([(-run, height), (-run, top)])
    edge.extend([(-half, top), (-half, tab_high), (-half-12, tab_high),
                 (-half-12, tab_low), (-half, tab_low)])
    points = [V(offset-6, u, z) if axis else V(u, offset-6, z) for u, z in edge]
    blank = Part.Face(Part.makePolygon(points+points[:1])).extrude(V(12, 0, 0) if axis else V(0, 12, 0))
    if axis:
        wires = [Part.makeCylinder(15, 12, V(offset-6, side, tab_low+height/8), V(1, 0, 0))
                 for side in (-238, 238)]
        blank = blank.cut(Part.makeCompound(wires))
    check(len(shape.Solids) == 1 and blank.isValid()
          and abs(blank.Volume-shape.Volume) <= EPS
          and abs(blank.Volume+shape.Volume-2*blank.common(shape).Volume) <= EPS,
          f"seat profile {axis} at {offset} expected {blank.Volume} measured {shape.Volume}")


def grid_geometry(grid, sites, nc, height, mode):
    xs, ys = axes(nc)
    for name, shape in grid.items():
        axis = int(name.startswith("Cross"))
        offset = (xs if axis else ys)[int(name[-1])-1]
        plated = {pos[axis] for pos in sites if pos[1-axis] == offset}
        seat(shape, axis, offset, ys if axis else xs, plated, height, mode)
        box = shape.BoundBox
        check(close_values((box.ZMin, box.ZMax), (0, height)), "member height " + name)
        # End tabs stay centred at 12 + H/4, with H/4 depth in elevation.
        for sign in (-1, 1):
            end = sign*(300 if axis else 450)
            faces = [f for f in shape.Faces if abs(f.BoundBox.Center[axis]-end) <= EPS]
            check(len(faces) == 1 and close_values([faces[0].BoundBox.ZMin, faces[0].BoundBox.ZMax,
                  faces[0].Area], [12+height/8, 12+3*height/8, 12*height/4]), "member end tab " + name)
        if axis:
            wires = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"
                     and abs(f.Surface.Radius-15) <= EPS]
            check(len(wires) == 2 and all(close_values([f.BoundBox.Center.y, f.BoundBox.Center.z, f.Area],
                  [y, 12+height/4, 360*math.pi]) for f, y in zip(
                  sorted(wires, key=lambda face: face.BoundBox.Center.y), [-238, 238], strict=True)),
                  "member wire clearance " + name)
    fingers = 0
    levels = {True: set(), False: set()}
    for i, y in enumerate(ys, 1):
        for j, x in enumerate(xs, 1):
            pair = grid["Long"+str(i)], grid["Cross"+str(j)]
            present = (x, y) in sites
            for axis, shape in enumerate(pair):
                z = lap(shape, x, y, axis, (height+12*present)/2)
                levels[present].add(round(z, 6))
            if present:
                for u, v, axis in joint_centres(x, y):
                    tip(pair[axis], u, v, axis)
                    fingers += 1
    check(len(levels[False]) == 1 and len(levels[True]) == int(bool(sites)), "lap inconsistent")
    return fingers, next(iter(levels[True]), 0), levels[False].pop()


def screws(doc, grid, mode, height, nc):
    """Check V23 axes and shank engagement against the actual full-height receivers."""
    rows = prior.positions(mode, height)
    if nc == 5:
        # A fifth crossing changes the side pattern and the index of the eastern column.
        rows = [s._replace(receiver="Cross5") if s.key.startswith("D") and s.receiver == "Cross4" else s
                for s in rows if not (s.entry.startswith("Side") and s.key.startswith("C"))]
        for sign, side in ((1, "SideNorth"), (-1, "SideSouth")):
            for index, x in enumerate(axes(nc)[0], 1):
                for z in (21.375, 77.625):
                    rows.append(prior.Site(f"C{index} {side} {z}", side, "Cross"+str(index),
                                           V(x, 300*sign, z), V(0, -sign, 0)))
    else:
        prior.screw_controls(doc, mode, prior.DEFAULT)
    targets, shanks = defaultdict(list), defaultdict(list)
    for site in rows:
        targets[site.entry].append(site)
        shanks[site.receiver].append(Part.makeCylinder(1.75, 18, site.p+site.n*12, site.n))
    for name, sites in targets.items():
        prior.screw_faces(doc.getObject(name).Shape, sites)
    for name, probes in shanks.items():
        receiver = grid[name] if name in grid else doc.getObject(name).Shape
        prior.support(receiver, probes, name)
    cones = sum(f.Surface.TypeId == "Part::GeomCone" for f in doc.FrameAssembly.Shape.Faces)
    check(cones == len(rows) == doc.PlywoodScrewParameters.ScrewCount, "frame screw inventory")
    return cones


# One sandbox process, one model. Reuse a passed boolean only if BOTH located
# BReps are byte-identical. Do not retain numbers, names or bounding boxes as
# geometry keys. Nothing persists to later verification runs.
CLEAR = set()


def signature(solid):
    return hashlib.sha256(solid.exportBrepToString().encode()).digest(), tuple(solid.Placement.toMatrix().A)


def separate(a, b, key):
    if key not in CLEAR:
        check(abs(a.common(b).Volume) <= EPS, "assembly interference")
        CLEAR.add(key)


def joints(doc, grid, plates, expected, height):
    """All four arms must bear. A pair of zero distances elsewhere is insufficient."""
    if not plates:
        return 0, 0
    contacts = 0
    shanks = defaultdict(list)
    approaches = []
    stock = [(s, s.BoundBox, signature(s)) for s in doc.FullAssembly.Shape.Solids]
    for xy, body in plates.items():
        outer = body.BoundBox
        outer.enlarge(EPS)
        fingerprint = signature(body)
        adjacent = []
        for other, box, key in stock:
            if outer.intersect(box):
                separate(body, other, (fingerprint, key))
                adjacent.append(key)
        partners = set()
        for site in expected[xy]:
            member = grid[site.receiver]
            partners.add(signature(member))
            # On each arm 59 mm lies beyond every mortise and screw. Check a
            # shared witness at Z 12 on both actual solids, not their bounds.
            delta = site.p - V(*xy, 0)
            witness = Part.Vertex(V(*xy, 12) + delta*(59/delta.Length))
            check(body.distToShape(witness)[0] <= EPS and member.distToShape(witness)[0] <= EPS,
                  "plate bearing " + site.key)
            shanks[site.receiver].append(Part.makeCylinder(1.75, 18, site.p+site.n*12, site.n))
            if site.receiver.startswith("Cross"):
                # The measured wire centres are checked at every height in grid_geometry.
                lateral = max(0, 238-abs(site.p.y)-1.75)
                check(math.hypot(lateral, 12+height/4-30)-15 >= 14.36-EPS, "wire clearance")
            gauge = Part.makeCylinder(10, 80, site.p, -site.n)
            for obstacle, bounds, _ in stock:
                if bounds.ZMin < -EPS and bounds.intersect(gauge.BoundBox):
                    check(abs(gauge.common(obstacle).Volume) <= EPS, "plate access " + site.key)
            check(min(450-abs(site.p.x), 300-abs(site.p.y)) > 42+4+10
                  and all((site.p-p).Length > 20 for p in approaches), "plate fixing " + site.key)
            approaches.append(site.p)
        check(len(adjacent) == len(partners) == 2 and set(adjacent) == partners, "unexpected plate contact")
        contacts += len(partners)
    for name, probes in shanks.items():
        prior.support(grid[name], probes, name)
    return contacts, len(approaches)


def surroundings(source, doc, mode):
    """Compare panel and brace profiles to independent cuts on the V17 solids."""
    source.CornerBraceParameters.UpperBracesEnabled = mode != "Off"
    source.UpperBracePassage.Suppressed = mode == "Solid"
    recompute(source)
    masters = prior.expected_masters(source, mode, 2, 8)
    for name in ("SideSouth", "SideNorth", "EndWest", "EndEast",
                 *("LowerBrace"+c for c in prior.CORNERS), *("Brace"+c for c in prior.CORNERS)):
        if name.startswith("Brace") and mode == "Off":
            continue
        link = source.getObject(name)
        wanted = masters[link.LinkedObject.Name].copy()
        wanted.Placement = link.Placement.multiply(wanted.Placement)
        equivalent(wanted, doc.getObject(name).Shape, name)
    prior.slots(doc, mode, 150)
    # V19's single upper geometry assumes two braces. Its 16 mm height gap
    # grows to 28 mm with the upper brace removed. Keep the full stock oracle.
    stock = prior.stock
    controls = 0
    for name in ("LegAndCollarParameters", "CollarFixingDimensions"):
        original, current = source.getObject(name), doc.getObject(name)
        for key in original.PropertiesList:
            if original.getTypeIdOfProperty(key) in ("App::PropertyLength", "App::PropertyDistance"):
                stock.locked(current, key)
                check(abs(getattr(original, key).Value-getattr(current, key).Value) <= EPS,
                      "changed accessory " + key)
                controls += 1
    check(controls == 26 and {obj.Name for obj in doc.AccessoryMasters.Group} == set(stock.MASTERS),
          "locked accessory inventory")
    for key in ("AxisInset", "Notch", "HeightGap", "GridGap", "GeometryStatus"):
        stock.locked(doc.CornerFit, key)
    check(close_values([getattr(doc.CornerFit, key).Value for key in ("AxisInset", "Notch", "HeightGap", "GridGap")],
                       [20.1, 41.2, 28 if mode == "Off" else 16, 24]), "corner fit values")
    for name, master in stock.MASTERS.items():
        obj, ref = doc.getObject(name), source.getObject(master)
        check(obj.TypeId == "Part::Feature" and not obj.Visibility and stock.same_pose(obj.Placement, ref.Placement),
              "stock " + name)
        stock.locked(obj, "Shape")
        stock.locked(obj, "Placement")
        equivalent(ref.Shape, obj.Shape, name)


def frame_fit(doc, grid, mode, height):
    """Require engagement at every outer member end, including all upper reliefs."""
    prior.mode_control(doc, mode)
    prior.corners(doc, mode, height)
    for corner in prior.CORNERS:
        for prefix in (("LowerBrace",) if mode == "Off" else ("LowerBrace", "Brace")):
            brace = doc.getObject(prefix + corner).Shape
            touching = [s for s in grid.values() if s.BoundBox.intersect(brace.BoundBox)
                        and s.distToShape(brace)[0] <= EPS]
            check(len(touching) == 2, "brace seat " + prefix + corner)
    solids = [(s, signature(s)) for s in doc.FullAssembly.Shape.Solids]
    for (a, sa), (b, sb) in itertools.combinations(solids, 2):
        if a.BoundBox.intersect(b.BoundBox):
            separate(a, b, (sa, sb))


def assembly(source, doc, mode="Solid", nc=4, height=150, enabled=True, reference=False):
    controls(doc, enabled)
    settings, board = doc.DiamondParameters, doc.BoardParameters
    faults = [(obj.Name, obj.State, obj.getStatusString()) for obj in doc.Objects
              if {"Invalid", "Touched"} & set(obj.State)]
    check(not faults, f"unsettled assembly {faults}")
    check(doc.CornerBraceParameters.UpperBraceMode == mode
          and (board.LongitudinalCount, board.CrossMemberCount) == (3, nc)
          and close_values([board.FrameHeight.Value, board.Length.Value, board.Width.Value,
                            board.PlywoodThickness.Value, board.SlotClearance.Value], [height, 900, 600, 12, .2]),
          "board values")
    installed = doc.ReinforcedAssembly
    check([o.Name for o in installed.Group] == ["FullAssembly", "Diamonds"]
          and [o.Name for o in doc.FullAssembly.Group] == ["FrameAssembly", *prior.NAMES]
          and [o.Name for o in doc.Diamonds.Group] == ["DiamondOuter", "DiamondMiddle"]
          and all(o.Visibility for o in (installed, *installed.Group, *doc.Diamonds.Group,
                                        *doc.FullAssembly.Group, *doc.FrameAssembly.Group))
          and all(prior.same_pose(o.Placement, App.Placement()) for o in (
              installed, *installed.Group, doc.FrameAssembly)), "installed assembly")
    expected = prior.diamond_sites(3, nc, 140) if enabled else {}
    if not enabled:
        check(not hasattr(doc.Diamonds, "Shape")
              and all(o.LinkedObject == doc.EmptyUpperBrace for o in doc.Diamonds.Group), "ghost plate")
    plates = plate_set(doc.Diamonds.Shape.Solids if enabled else [], expected)
    full = installed.Shape
    solids = len(full.Solids)
    check(full.isValid() and len(doc.FullAssembly.Shape.Solids) == (16 if mode == "Off" else 20)+3+nc
          and solids == len(doc.FullAssembly.Shape.Solids) + len(plates) == settings.TotalPlywoodParts+8
          and settings.DiamondCount == len(plates)
          and abs(full.Volume-doc.FullAssembly.Shape.Volume-sum(p.Volume for p in plates.values())) <= EPS,
          "assembly inventory")
    if reference:
        surroundings(source, doc, mode)
    grid = grid_members(doc, nc)
    fingers, lap_z, plain_z = grid_geometry(grid, plates, nc, height, mode)
    slots = sum(plate(p, xy, expected[xy]) for xy, p in plates.items())
    check(settings.FingerCount == fingers == slots == 4*len(plates), "joint count")
    gap = prior.diamond_gap(list(plates.values()), 5) if enabled else 0
    frame_fit(doc, grid, mode, height)
    pilots = prior.pilots(doc, mode, height)
    frame_screws = screws(doc, grid, mode, height, nc)
    contacts, plate_screws = joints(doc, grid, plates, expected, height)
    check(plate_screws == settings.DiamondScrewCount and settings.TotalScrews == plate_screws+frame_screws,
          "screw totals")
    return dict(mode=mode, grid=[3, nc], height_mm=height, plates=len(plates), solids=solids, clashes=0,
                contacts=contacts, lap_z_mm=lap_z, plain_lap_z_mm=plain_z, fingers=fingers, slots=slots,
                pilots=sum(pilots[k] for k in ("brace", "side", "end")), frame_screws=frame_screws,
                diamond_screws=plate_screws, gap_mm=round(gap, 6))


def damage(doc, record):
    """Use actual altered solid copies. Require the specific detector to reject them."""
    def failure(key, detector, operation):
        reject(detector, operation)
        record(key, dict(rejected=True, detector=detector))

    expected = prior.diamond_sites(3, 4, 140)
    solids = doc.Diamonds.Shape.Solids
    plates = plate_set(solids, expected)
    grid = grid_members(doc, 4)
    xy = x, y = (-338, 0)
    beam, original = grid["Long2"], plates[xy]
    tab = Part.makeBox(16, 12, 12, V(x+15, y-6, 0))
    missing = beam.cut(tab)
    moved = missing.fuse(Part.makeBox(16, 12, 12, V(x+16, y-6, 0)))
    check(missing.isValid() and moved.isValid() and abs(moved.Volume-beam.Volume) <= EPS,
          "invalid displaced tongue specimen")
    failure("N13-finger-loss", "finger", lambda: tip(missing, x+23, y, 0))
    failure("N14-finger-shift", "finger", lambda: tip(moved, x+23, y, 0))

    # Restore the opening only, then move that same opening 1 mm. Keep all screws fixed.
    plug = Part.makeBox(18, 14, 12, V(x+14, y-7, 0))
    filled = original.fuse(plug).removeSplitter()
    hole = plug.cut(original)
    hole.translate(V(1, 0, 0))
    moved = filled.cut(hole)
    check(filled.isValid() and moved.isValid() and abs(moved.Volume-original.Volume) <= EPS,
          "invalid shifted slot specimen")
    failure("N15-slot-loss", "slot", lambda: slot_walls(filled, xy))
    failure("N16-slot-shift", "slot", lambda: slot_walls(moved, xy))

    short = beam.cut(Part.makeBox(12.2, 12, 2, V(x-6.1, y-6, 80)))
    proud = beam.fuse(Part.makeBox(10, 12, 12, V(x+52, y-6, 0)))
    check(short.isValid() and proud.isValid(), "invalid lap or seat specimen")
    failure("N17-lap-loss", "lap", lambda: lap(short, x, y, 0, 81))
    columns = axes(4)[0]
    failure("N18-seat-loss", "seat", lambda: seat(proud, 0, 0, columns, columns, 150, "Solid"))
    failure("N19-plate-loss", "plate", lambda: plate_set(solids[:-1], expected))

    outer = grid["Long1"].copy()
    doc.AssemblyDimensions.setExpression("InternalMemberHeight", None)
    recompute(doc)
    failure("N20-driver-loss", "driver", lambda: controls(doc, True))

    # SW outer longitudinal. Filling either cut intrudes on the brace, even
    # though every diamond and the Z 0 and Z 150 extremes remain unchanged.
    for key, start, length, z in (("N21-brace-seat-loss", -438, 56, 0),
                                  ("N22-brace-seat-shift", -383, 1, 138)):
        altered = outer.fuse(Part.makeBox(length, 12, 12, V(start, -194, z)))
        check(altered.isValid() and len(altered.Solids) == 1
              and abs(altered.Volume-outer.Volume-length*144) <= EPS, "invalid brace seat specimen")
        failure(key, "seat", lambda: seat(altered, 0, -188, columns, columns[1:-1], 150, "Solid"))


def legacy(source, doc):
    """Restore V17 member profiles and the V25 diamond patterns with screw holes only."""
    controls(doc, True, full=False)
    check(doc.DiamondParameters.FingerCount == 0, "legacy fingers")
    expected = prior.diamond_sites(3, 4, 140)
    fitted = plate_set(doc.Diamonds.Shape.Solids, expected)
    reference = prior.members(source)
    grid = grid_members(doc, 4)
    for name, shape in grid.items():
        equivalent(reference[name], shape, name)
    for xy, shape in fitted.items():
        prior.diamond_profile(shape, xy, 140, expected[xy])
    joints(doc, grid, fitted, expected, 150)
    return dict(height_mm=round(grid["Long1"].BoundBox.ZLength, 6), plates=len(fitted), slots=0)


def run(record):
    before = inputs()
    record("N01-inputs", before)
    source, doc = prior.frame.load(SOURCE), prior.frame.load(MODEL)
    source.UpperBracePassage.setExpression("Suppressed", None)
    record("N02-solid", assembly(source, doc, reference=True))
    for obj in doc.Objects:
        obj.touch()
    recompute(doc)
    record("N03-recompute", assembly(source, doc))
    for key, mode in (("N04-through", "Through"), ("N05-off", "Off")):
        doc.CornerBraceParameters.UpperBraceMode = mode
        recompute(doc)
        record(key, assembly(source, doc, mode, reference=True))
    doc.CornerBraceParameters.UpperBraceMode = "Solid"
    doc.BoardParameters.FrameHeight = 155
    recompute(doc)
    record("N06-height", assembly(source, doc, height=155))
    doc.BoardParameters.FrameHeight = 150
    doc.DiamondParameters.Enabled = False
    recompute(doc)
    record("N07-disabled", assembly(source, doc, enabled=False))
    edited = Path("Plain.FCStd")
    check(not edited.exists(), "reused edited board")
    doc.saveAs(str(edited.resolve()))
    App.closeDocument(doc.Name)
    doc = prior.frame.load(edited)
    recompute(doc)
    record("N08-reopen", assembly(source, doc, enabled=False))
    doc.BoardParameters.CrossMemberCount = 5
    doc.DiamondParameters.Enabled = True
    recompute(doc)
    record("N09-maximum", assembly(source, doc, nc=5))

    doc.BoardParameters.CrossMemberCount = 4
    settings = doc.DiamondParameters
    settings.DiamondWidth = 100
    recompute(doc)
    def blocked():
        check(settings.Enabled and settings.GeometryStatus.startswith("FAIL")
              and settings.DiamondCount == settings.FingerCount == settings.DiamondScrewCount == 0
              and not hasattr(doc.Diamonds, "Shape") and len(doc.ReinforcedAssembly.Shape.Solids) == 27
              and all(link.LinkedObject == doc.EmptyUpperBrace for link in doc.Diamonds.Group)
              and not any({"Invalid", "Touched"} & set(obj.State) for obj in doc.Objects),
              "unapproved 100 mm joint")
        grid_geometry(grid_members(doc, 4), {}, 4, 150, "Solid")

    blocked()
    settings.Enabled = False
    recompute(doc)
    check(settings.DiamondWidth.Value == 100 and settings.GeometryStatus.startswith("PASS"),
          "width not retained while dormant")
    settings.Enabled = True
    recompute(doc)
    blocked()
    record("N10-width", dict(width_mm=settings.DiamondWidth.Value, blocked=True))

    settings.DiamondWidth = 140
    settings.FullHeight = False
    recompute(doc)
    record("N11-legacy", legacy(source, doc))
    settings.FullHeight = True
    recompute(doc)
    record("N12-restore", assembly(source, doc))
    damage(doc, record)
    for session in (source, doc):
        App.closeDocument(session.Name)
    check(inputs() == before, "native input changed")
    record("N23-unchanged", before)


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
