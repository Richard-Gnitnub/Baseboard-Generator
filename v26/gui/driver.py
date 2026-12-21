"""Private V26 comparison session. Run only through v26/run_gui.py."""
import hashlib
import json
import math
import os
import re
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    files = ("Original.FCStd", "Measure.FCMacro", "Baseboard_V17.FCMacro", "Driver.FCMacro")
    if (not work.name.startswith("v26-gui-") or work != Path.cwd()
            or Path.home() != work / "profile" or Path(__file__) != work / "Driver.FCMacro"
            or os.environ["V17_GUI_PID"] != str(os.getpid()) or not Path("/.flatpak-info").is_file()
            or sys.argv[1:] != [str(work / name) for name in files]):
        raise RuntimeError("V26 tests require the isolated launcher")
    return work


ROOT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui, QtWidgets


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),  # Scratch slot for V26 inside the protected launcher.
    "source": sha("Original.FCStd"),
    "driver": sha("Driver.FCMacro"),
    "tool": App.Version()[:4],
    "checks": [],
}


def check(name, ok, detail=""):
    record["checks"].append([name, "PASS" if ok else "FAIL", detail])
    if not ok:
        raise AssertionError(f"{name} {detail}")


CORNERS = {"SW": (-1, -1), "SE": (1, -1), "NE": (1, 1), "NW": (-1, 1)}
LINKS = [part + suffix for suffix in CORNERS for part in ("Leg", "Collar")]


def half_height(g):
    """Exercise the retained V25 path using the real V26 checkbox after reset."""
    g.reset()
    if g.values()["FullHeight"] is not True:
        raise AssertionError("Reset did not restore full-height members")
    g.controls["FullHeight"].click()
    if g.values()["FullHeight"] is not False:
        raise AssertionError("Cannot select half-height members")


def visible(board, *, diamonds=True):
    return (board.ReinforcedAssembly.Visibility and board.Diamonds.Visibility
            and [o.Name for o in board.ReinforcedAssembly.Group] == ["FullAssembly", "Diamonds"]
            and (all(o.Visibility for o in board.Diamonds.Group if o.Shape.Solids) if diamonds
                 else all(o.LinkedObject == board.EmptyUpperBrace for o in board.Diamonds.Group))
            and board.FullAssembly.Visibility and all(o.Visibility for o in board.FullAssembly.Group)
            and all(o.Visibility for o in board.FrameAssembly.Group)
            and not any(o.Visibility for o in board.Objects if o.TypeId == "PartDesign::Body")
            and not any(board.getObject(n).Visibility for n in
                        ("LegMaster", "SideCollarMaster", "TopCollarMaster",
                         "LongitudinalSeed", "CrossMemberSeed")))


def linked(board):
    if [o.Name for o in board.FullAssembly.Group] != ["FrameAssembly", *LINKS]:
        return False
    for name in LINKS:
        link = board.getObject(name)
        master = board.LegMaster if name.startswith("Leg") else board.SideCollarMaster
        if link.TypeId != "App::Link" or link.LinkedObject != master or len(link.Shape.Solids) != 1:
            return False
    return True


def flush(board, length, width, leg_z=-30, collar_min=12):
    """Check all eight placed shapes against the owner's outside dimensions in mm."""
    for suffix, (sx, sy) in CORNERS.items():
        for kind, offset, z in (("Leg", 20.1, leg_z), ("Collar", 35, collar_min)):
            shape = board.getObject(kind + suffix).Shape
            # The extrusion's B-spline bounds are slightly asymmetric about
            # its nominal axis. Read the positioned axis directly from the BRep.
            axis, box = shape.Placement.Base, shape.BoundBox
            expected = sx*(length/2 - 12 - offset), sy*(width/2 - 12 - offset), z
            actual = axis.x, axis.y, box.ZMin
            if kind == "Collar":
                expected += (sx*(length/2 - 12), sy*(width/2 - 12))
                actual += (box.XMax if sx > 0 else box.XMin, box.YMax if sy > 0 else box.YMin)
            if any(abs(a-b) > 1e-6 for a, b in zip(actual, expected)):
                raise AssertionError(f"{kind}{suffix} position {actual}, expected {expected}")
    return True


MODES = ("Off", "Through", "Solid")
DIAMONDS = ("DiamondWidth", "MinimumGap")
PILOTS = ("PilotDiameter", "PilotDepth")
SCREWS = ("ScrewDiameter", "ScrewLength", "ClearanceDiameter", "HeadDiameter",
          "BraceStation", "GridStation", "CornerStation")
SCREW_DEFAULTS = [3.5, 30.0, 4.0, 8.0, 110.0, 30.0, 30.0]
SCREW_EDIT = [3.5, 30.0, 4.2, 7.5, 111.0, 29.0, 31.0]


def screws(g):
    return [g.controls[key].value() for key in SCREWS]


def cut_volume():
    # The reviewed clearance is a 10 mm cylinder and 2 mm conical frustum.
    return math.pi * (2**2 * 10 + 2 * (4**2 + 4*2 + 2**2) / 3)


def screw_counts(board, mode, settings, width=600, members=3):
    """Measure each countersink and clearance bore on the installed entry parts."""
    _, length, clearance, head, brace, grid, corner = settings
    screw = board.PlywoodScrewParameters
    if ([getattr(screw, key).Value for key in SCREWS] != settings
            or abs(screw.Engagement.Value - (length - 12)) > 1e-6
            or not screw.GeometryStatus.startswith("PASS")):
        raise AssertionError("Incorrect screw settings")
    # Derive the expected head positions from the four groups in review 01.
    # All samples for this check use 12 mm plywood, a 900 × 150 mm frame
    # and 100 mm grid offsets. Width and longitudinal count vary.
    paths = {}
    for sign, side, end in ((-1, "SideSouth", "EndWest"), (1, "SideNorth", "EndEast")):
        paths[side] = [(x, sign*width/2, 75) for x in (-444, 444)]
        paths[end] = [(450*sign, y, z) for y in (6-width/2, width/2-6) for z in (corner, 150-corner)]
        for z in ([6] if mode == "Off" else [6, 144]):
            paths[side].extend((sx*(438-brace), sign*width/2, z) for sx in (-1, 1))
            paths[end].extend((sign*450, sy*(width/2-12-brace), z) for sy in (-1, 1))
        for z in (21.375, 77.625):
            paths[side].extend((-338 + i*676/3, sign*width/2, z) for i in range(4))
            paths[end].extend((450*sign, 112-width/2 + i*(width-224)/(members-1), z)
                              for i in range(members))
    for c, (sx, sy) in CORNERS.items():
        paths["LowerBrace"+c] = [(sx*(438-u), sy*(width/2-12-v), 0)
                                  for u, v in ((grid, 100), (100, grid))]
    totals = [0, 0, 0]
    depth = (head-clearance)/2
    cone_area = math.pi * (head+clearance)/2 * depth * math.sqrt(2)
    bore_area = math.pi * clearance * (12-depth)
    for name, positions in paths.items():
        group = 0 if name.startswith("Side") else 1 if name.startswith("End") else 2
        axis = (1, 0, 2)[group]
        sign = 1 if name in ("SideSouth", "EndWest") or group == 2 else -1
        cones, bores = [], []
        for face in board.getObject(name).Shape.Faces:
            surf = face.Surface
            box = face.BoundBox
            if surf.TypeId == "Part::GeomCone":
                found, area, offset = cones, cone_area, depth/2
            elif surf.TypeId == "Part::GeomCylinder" and abs(2*surf.Radius-clearance) < 1e-6:
                found, area, offset = bores, bore_area, (12+depth)/2
            else:
                continue
            if abs(face.Area-area) > 1e-6 or abs(abs(surf.Axis[axis])-1) > 1e-6:
                raise AssertionError(f"{name} screw dimensions or axis at {box.Center}")
            centre = list(box.Center)
            centre[axis] -= sign*offset
            found.append(tuple(centre))
        for found in (cones, bores):
            if len(found) != len(positions) or any(
                    sum(math.dist(pos, point) < 1e-6 for point in found) != 1 for pos in positions):
                raise AssertionError(f"{name} expected {positions}, got {found}")
        totals[group] += len(cones)
    if screw.ScrewCount != sum(totals):
        raise AssertionError("Stale screw count")
    return totals


def sizes(g):
    return [g.controls[key].value() for key in PILOTS]


def pilot_counts(board, mode, diameter=2, depth=8):
    """Count full cylindrical walls of the requested diameter and depth on installed parts."""
    groups = (
        ["Brace" + c for c in CORNERS] if mode != "Off" else [],
        ["LowerBrace" + c for c in CORNERS],
        ["SideNorth", "SideSouth"], ["EndWest", "EndEast"],
    )
    counts = []
    for group, expected in zip(groups, (6 if mode == "Solid" else 0, 0 if mode == "Solid" else 6, 6, 6)):
        counts.append(0)
        for name in group:
            count = 0
            for face in board.getObject(name).Shape.Faces:
                surface = face.Surface
                if surface.TypeId != "Part::GeomCylinder" or abs(2*surface.Radius - diameter) > 1e-6:
                    continue
                if abs(face.Area - math.pi*diameter*depth) > 1e-6:
                    raise AssertionError(f"Wrong cylindrical wall at {name}, area {face.Area}")
                count += 1
            if count != expected:
                raise AssertionError(f"{mode} {name} has {count} pilots, expected {expected}")
            counts[-1] += count
    return counts


def legacy_controls(g, defaults, with_pilots=False, with_screws=False, with_diamonds=False, v25=False):
    """Exercise old VarSets without manufacturing new controls on the source."""
    revision = 25 if v25 else 24 if with_diamonds else 23 if with_screws else 22 if with_pilots else 21
    doc = App.newDocument(f"LegacyV{revision}")
    groups = {n: doc.addObject("App::VarSet", n) for n in (
        "BoardParameters", "CornerBraceParameters", "EndFixingParameters")}
    expected = dict(defaults, Length=950.0, UpperBraceMode="Solid", FullHeight=False)
    if with_pilots:
        control = doc.addObject("App::VarSet", "CollarPilotParameters")
        for key, value in zip(PILOTS, (1.8, 7)):
            control.addProperty("App::PropertyLength", key)
            setattr(control, key, value)
            expected[key] = value
    if with_screws:
        control = doc.addObject("App::VarSet", "PlywoodScrewParameters")
        for key, value in zip(SCREWS, SCREW_EDIT):
            control.addProperty("App::PropertyLength", key)
            setattr(control, key, value)
            expected[key] = value
    if with_diamonds:
        control = doc.addObject("App::VarSet", "DiamondParameters")
        for key, value in zip(DIAMONDS, (120, 10)):
            control.addProperty("App::PropertyLength", key)
            setattr(control, key, value)
            expected[key] = value
        control.addProperty("App::PropertyInteger", "Sites")
        control.Sites = 8
        control.addProperty("App::PropertyString", "GeometryStatus")
        control.GeometryStatus = "PASS - diamonds"
        control.addProperty("App::PropertyInteger", "DiamondCount")
        control.setExpression("DiamondCount", "GeometryStatus == <<PASS - diamonds>> ? Sites : "
                              "(GeometryStatus == <<PASS - outer diamonds omitted for wiring>> ? Sites : 0)")
    if v25:
        installed = doc.addObject("App::Part", "ReinforcedAssembly")
        installed.addProperty("App::PropertyString", "GeneratorRevision")
        installed.GeneratorRevision = "V25"
        control.addProperty("App::PropertyBool", "Enabled")
        control.Enabled = expected["Enabled"] = False
        control.addProperty("App::PropertyLength", "ProfileWidth")
        control.setExpression("ProfileWidth", "Enabled == 0 ? 140 mm : (DiamondWidth < 100 mm ? 140 mm : DiamondWidth)")
        control.setExpression("DiamondCount", "Enabled == 0 ? 0 : Sites")
    corner = groups["CornerBraceParameters"]
    corner.addProperty("App::PropertyEnumeration", "UpperBraceMode")
    corner.UpperBraceMode = list(MODES)
    corner.UpperBraceMode = "Solid"
    corner.addProperty("App::PropertyBool", "UpperBracesEnabled")
    corner.setExpression("UpperBracesEnabled", "UpperBraceMode > 0")
    for key, value in expected.items():
        if key in (*PILOTS, *SCREWS, *DIAMONDS, "Enabled", "FullHeight", "UpperBraceMode"):
            continue
        if key in ("PassThroughEnabled", "PassageExtraClearance"):
            obj = corner
        elif key == "Setback":
            obj = groups["EndFixingParameters"]
        else:
            obj = groups["BoardParameters"]
        kind = {float: "Length", int: "Integer", bool: "Bool"}[type(value)]
        obj.addProperty("App::Property" + kind, key)
        setattr(obj, key, value)
    doc.recompute()
    if v25:
        g.reset()
        g.read_active()
        check("V26UI99-height-upgrade", g.values() == expected and g.create.isEnabled()
              and not g.controls["FullHeight"].isChecked() and "FullHeight" not in control.PropertiesList
              and not control.Enabled and control.DiamondWidth.Value == 120 and control.MinimumGap.Value == 10,
              [g.values()[key] for key in ("FullHeight", "Enabled", *DIAMONDS)])
    elif with_diamonds:
        half_height(g)
        g.controls["Enabled"].click()
        g.read_active()
        check("V26UI90-diamond-upgrade", g.values() == expected and g.create.isEnabled()
              and g.controls["Enabled"].isChecked() and "Enabled" not in control.PropertiesList
              and all(g.controls[key].isEnabled() for key in DIAMONDS),
              [g.values()[key] for key in ("Enabled", *DIAMONDS)])
    elif with_screws:
        g.controls["DiamondWidth"].setValue(120)
        g.controls["MinimumGap"].setValue(10)
        g.read_active()
        check("V26UI76-diamond-legacy", g.values() == expected and g.create.isEnabled()
              and doc.getObject("DiamondParameters") is None, [g.values()[key] for key in DIAMONDS])
    elif with_pilots:
        g.controls["BraceStation"].setValue(111)
        g.read_active()
        check("V26UI65-screw-legacy", g.values() == expected and g.create.isEnabled()
              and doc.getObject("PlywoodScrewParameters") is None, screws(g))
    else:
        g.controls["PilotDiameter"].setValue(1.8)
        g.controls["PilotDepth"].setValue(7)
        g.read_active()
        check("V26UI59-pilot-legacy", g.values() == expected and g.create.isEnabled()
              and doc.getObject("CollarPilotParameters") is None, sizes(g))
    App.closeDocument(doc.Name)


def pilot_checks(g, board, defaults, patterns, edits, readback):
    half_height(g)
    control = board.CollarPilotParameters
    dimensions = [getattr(control, key).Value for key in PILOTS]
    check("V26UI51-pilot-controls", control.TypeId == "App::VarSet" and dimensions == sizes(g) == [2, 8]
          and all(g.controls[key].isEnabled() and "ReadOnly" not in control.getEditorMode(key)
                  and ("CollarPilotParameters." + key) in g.controls[key].toolTip() for key in PILOTS), dimensions)
    check("V26UI52-pilot-cycle", patterns == {"Solid": [24, 0, 12, 12], "Through": [0, 24, 12, 12],
                                              "Off": [0, 24, 12, 12]}, patterns)
    check("V26UI53-pilot-edit", edits == [1.8, 7, 48], edits)
    check("V26UI54-pilot-read", readback == [1.8, 7], readback)
    for key, value in zip(PILOTS, readback):
        g.controls[key].setValue(value)
    half_height(g)
    check("V26UI55-pilot-reset", g.values() == defaults and g.create.isEnabled(), sizes(g))

    def blocked(cases):
        for key, value in cases:
            half_height(g)
            g.controls[key].setValue(value)
            if g.create.isEnabled() or "pilot" not in g.status.text().lower():
                raise AssertionError(f"Expected pilot rejection for {key}={value}, got {g.status.text()}")
        return g.status.text()

    blocked((("BraceLegLength", 114), ("PassageExtraClearance", 42)))
    message = blocked((("PilotDiameter", 0), ("PilotDiameter", 3), ("PilotDiameter", 3.2)))
    check("V26UI56-pilot-diameter", not g.create.isEnabled(), message)
    message = blocked((("PilotDepth", 0), ("PilotDepth", 12), ("PlywoodThickness", 8)))
    check("V26UI57-pilot-depth", not g.create.isEnabled(), message)

    # Damage only this throwaway board. Existing pilot features must never
    # silently acquire defaults when a required control disappears.
    half_height(g)
    App.setActiveDocument(board.Name)
    verify_pilots = g.generate.__func__.__globals__["verify_pilots"]
    pocket = board.SidePilotPocket
    if dict(pocket.ExpressionEngine).get("Length") != "CollarPilotParameters.PilotDepth":
        raise AssertionError("Missing pilot depth driver")
    pocket.setExpression("Length", "7 mm")
    board.recompute()
    try:
        verify_pilots(board)
    except ValueError as exc:
        if "pilot depth" not in str(exc).lower():
            raise
    else:
        raise AssertionError("Accepted shallow panel pilots")
    pocket.setExpression("Length", "CollarPilotParameters.PilotDepth")
    board.recompute()
    verify_pilots(board)
    control.removeProperty("PilotDepth")
    g.read_active()
    check("V26UI58-pilot-loss", "pilot" in g.status.text().lower() and g.values() == defaults, g.status.text())
    legacy_controls(g, defaults)


def flange_seats(board, mode, height=150):
    """Measure the V17 base face against the selected plywood face on the 12 mm board."""
    solid = mode == "Solid"
    level = height-12 if solid else 12
    expected_area = 3235.70513684086 if solid else 3154.30513684086

    def at_level(shape):
        for face in shape.Faces:
            box = face.BoundBox
            if (face.Surface.TypeId == "Part::GeomPlane" and box.ZLength <= 1e-6
                    and abs(box.Center.z-level) <= 1e-6):
                yield face

    seats = {}
    for suffix in CORNERS:
        collar = board.getObject("Collar" + suffix).Shape
        brace = board.getObject(("Brace" if solid else "LowerBrace") + suffix).Shape
        # V17 Body009 has a 3235.705 mm² flange at local Z 0. The far end
        # spans the same 70 × 70 mm envelope but only has 1103 mm² of material.
        faces = list(at_level(collar))
        if len(faces) != 1 or not math.isclose(faces[0].Area, 3235.70513684086, rel_tol=0, abs_tol=1e-6):
            raise AssertionError(f"{mode} {suffix} flange missing at Z {level}")
        area = sum(faces[0].common(f).Area for f in at_level(brace))
        if not math.isclose(area, expected_area, rel_tol=0, abs_tol=1e-6):
            raise AssertionError(f"{mode} {suffix} flange contact {area} mm², expected {expected_area}")
        seats[suffix] = area
    return seats


def correct_mode(board, mode, *, diamonds=True):
    """All four corners, 900 × 600 × 150 mm. Verify geometry as well as settings."""
    upper = mode != "Off"
    solid = mode == "Solid"
    params = board.CornerBraceParameters
    plates = getattr(board.Diamonds, "Shape", None)
    count = 0 if plates is None or plates.isNull() else len(plates.Solids)
    if (params.UpperBraceMode != mode or params.UpperBracesEnabled != upper
            or params.UpperBraceCount != 4*int(upper) or not params.PassThroughEnabled
            or board.UpperBracePassage.Suppressed != solid or board.LowerBracePassage.Suppressed
            or len(board.FullAssembly.Shape.Solids) != (27 if upper else 23)
            or len(board.ReinforcedAssembly.Shape.Solids) != (27 if upper else 23) + count
            or count != (8 if diamonds else 0) or board.DiamondParameters.Enabled != diamonds
            or not board.DiamondParameters.GeometryStatus.startswith("PASS")
            or len(board.FrameAssembly.Shape.Solids) != (19 if upper else 15)
            or not board.CornerFit.GeometryStatus.startswith("PASS")
            or not board.EndFixingParameters.GeometryStatus.startswith("PASS")
            or not board.CollarPilotParameters.GeometryStatus.startswith("PASS")
            or not board.PlywoodScrewParameters.GeometryStatus.startswith("PASS")
            or any("Invalid" in o.State for o in board.Objects)):
        return False
    # The two 37.5 × 12 × 12 tab slots in each panel follow upper brace presence.
    # Reviewed V21 blank volumes, less six flat-bottomed Ø2 × 8 mm pilots
    # on each full wall and on each brace receiving the collar flange.
    pilot_volume = 6 * math.pi * 8
    panel_cuts = cut_volume() * (14 if upper else 12)
    for name, volume in (("SideNorth", 1554840), ("SideSouth", 1554840),
                         ("EndWest", 1018401.041821), ("EndEast", 1018401.041821)):
        if abs(board.getObject(name).Shape.Volume - (volume - (10800 if upper else 0) - pilot_volume - panel_cuts)) > 1e-6:
            return False
    for suffix in CORNERS:
        cap = board.getObject("Brace" + suffix)
        if cap.LinkedObject != (board.Body if upper else board.EmptyUpperBrace):
            return False
        if upper and abs(cap.Shape.Volume - (145800 - pilot_volume if solid else 125430.72)) > 1e-6:
            return False
        expected = 125430.72 - (0 if solid else pilot_volume) - 2*cut_volume()
        if abs(board.getObject("LowerBrace" + suffix).Shape.Volume - expected) > 1e-6:
            return False
    return flush(board, 900, 600, -62 if solid else -30, 28 if solid else 12) and linked(board)


def detached(board, obj, path, verify):
    """A removed expression can leave the last shape and placement intact."""
    expression = dict(obj.ExpressionEngine)[path]
    obj.setExpression(path, None)
    board.recompute()
    try:
        verify(board)
    except ValueError as exc:
        return str(exc)
    finally:
        obj.setExpression(path, expression)
        board.recompute()
    raise AssertionError(f"Accepted detached driver {obj.Name}.{path}")


def modes(g, defaults, through, summary, verify):
    field = g.controls["UpperBraceMode"]
    check("V26UI32-options", field.isEnabled() and not field.isEditable()
          and tuple(field.itemText(i) for i in range(field.count())) == MODES
          and "UpperBracesEnabled" not in g.controls and not g.controls["PassThroughEnabled"].isEnabled())
    check("V26UI33-through", through)
    half_height(g)
    field.setCurrentText("Off")
    g.create.click()
    off = App.ActiveDocument
    check("V26UI34-off", off is not None and correct_mode(off, "Off")
          and off.Label.endswith(" · Off") and g.table.item(8, 2).text() == "8"
          and g.table.item(9, 2).text() == "31", g.status.text())
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    params = board.CornerBraceParameters
    check("V26UI35-solid", correct_mode(board, "Solid") and visible(board)
          and tuple(params.getEnumerationsOfProperty("UpperBraceMode")) == MODES
          and "ReadOnly" not in params.getEditorMode("UpperBraceMode")
          and "ReadOnly" in params.getEditorMode("PassThroughEnabled")
          and "ReadOnly" in params.getEditorMode("UpperBracesEnabled"))
    check("V26UI36-summary", summary == ["Upper braces", "0", "4", "0", "+582.597", "Solid"], summary)
    g.read_active()
    check("V26UI37-read", g.values() == dict(defaults, UpperBraceMode="Solid")
          and g.create.isEnabled() and field.currentText() == "Solid", g.status.text())
    reopened = flange_seats(board, "Solid")
    seats = {}
    patterns = {}
    screw_patterns = {}
    cycle = []
    # Touch all expressions after a reload. Cached pass values can mask lost
    # precedence in the serialized conditional that limits frame height.
    for obj in board.Objects:
        obj.touch()
    for mode in ("Through", "Off", "Solid"):
        params.UpperBraceMode = mode
        board.recompute()
        g.read_active()
        if (correct_mode(board, mode) and g.values() == dict(defaults, UpperBraceMode=mode)
                and g.create.isEnabled() and correct_mode(off, "Off")):
            seats[mode] = flange_seats(board, mode)
            patterns[mode] = pilot_counts(board, mode)
            screw_patterns[mode] = screw_counts(board, mode, SCREW_DEFAULTS)
            cycle.append(mode)
    check("V26UI38-cycle", cycle == ["Through", "Off", "Solid"],
          [cycle, board.CornerFit.GeometryStatus, g.status.text()])
    g.controls["FrameHeight"].setValue(170)
    valid = g.create.isEnabled()
    g.controls["FrameHeight"].setValue(212)
    limit = not g.create.isEnabled() and "frame height" in g.status.text()
    board.BoardParameters.FrameHeight = 212
    board.recompute()
    too_short = board.CornerFit.GeometryStatus
    board.BoardParameters.FrameHeight = 155
    board.recompute()
    g.read_active()
    check("V26UI39-height", valid and limit and g.create.isEnabled()
          and too_short.startswith("FAIL") and "leg too short" in too_short
          and board.CornerFit.GeometryStatus.startswith("PASS")
          and g.values() == dict(defaults, UpperBraceMode="Solid", FrameHeight=155)
          and flush(board, 900, 600, -57, 33) and all(
              abs(board.getObject("Brace"+suffix).Shape.BoundBox.ZMin - 143) < 1e-6
              and abs(board.getObject("Leg"+suffix).Shape.BoundBox.ZMax - 143) < 1e-6
              for suffix in CORNERS))
    raised = flange_seats(board, "Solid", 155)
    board.BoardParameters.FrameHeight = 150
    board.recompute()
    verify(board)
    half_height(g)
    check("V26UI40-reset", g.values() == defaults and field.currentText() == "Through"
          and correct_mode(board, "Solid") and g.create.isEnabled())

    # Reordering the list corrupts the native numeric selector. It must not
    # silently read this V26 file as an older on/off control.
    field.setCurrentIndex(-1)
    invalid_choice = not g.create.isEnabled() and "Upper brace mode" in g.status.text()
    half_height(g)
    App.setActiveDocument(off.Name)
    off.CornerBraceParameters.UpperBraceMode = ["Off", "Solid", "Through"]
    g.read_active()
    reordered = "Upper brace mode" in g.status.text() and g.values() == defaults
    half_height(g)
    off.CornerBraceParameters.removeProperty("UpperBraceMode")
    g.read_active()
    check("V26UI41-mode-loss", invalid_choice and reordered and g.values() == defaults
          and "Upper brace mode" in g.status.text(), g.status.text())
    App.closeDocument(off.Name)
    App.closeDocument(board.Name)
    return reopened, seats, raised, patterns, screw_patterns


def corner_faults(g, verify, reopened, seats, raised, patterns, edits, readback):
    """Run the destructive cases against another untouched copy of the saved Solid board."""
    defaults = g.values()
    field = g.controls["UpperBraceMode"]
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    if not correct_mode(board, "Solid"):
        raise AssertionError("Missing saved Solid assembly")
    for name, obj, path, reason in (
        ("V26UI42-leg-drift", board.LegNE, ".Placement.Base.z", "Leg height"),
        ("V26UI43-upper-cut", board.UpperBracePassage, "Suppressed", "Upper passage"),
        ("V26UI44-lower-cut", board.LowerBracePassage, "Suppressed", "Lower passage"),
    ):
        message = detached(board, obj, path, verify)
        check(name, reason in message, message)
    check("V26UI45-solid-flanges", len(reopened) == 4, reopened)
    check("V26UI46-seat-cycle", set(seats) == set(MODES) and all(len(v) == 4 for v in seats.values()), seats)
    check("V26UI47-seat-height", len(raised) == 4 and len(flange_seats(board, "Solid")) == 4, raised)
    for name, obj, path in (
        ("V26UI48-seat-loss", board.CollarNW, ".Placement.Base.z"),
        ("V26UI49-rotation-loss", board.CollarSE, ".Placement.Rotation"),
    ):
        message = detached(board, obj, path, verify)
        check(name, "Collar placement driver" in message, message)
    verify(board)
    # A 135 mm brace leg leaves 12.5 mm² of each top flange unsupported.
    # The two lower-seat modes still accept this shorter brace.
    half_height(g)
    # Move lower grid entries by 1 mm to clear the shorter diagonal.
    g.controls["GridStation"].setValue(29)
    length = g.controls["BraceLegLength"]
    length.setValue(135)
    through_ok = g.create.isEnabled()
    field.setCurrentText("Off")
    off_ok = g.create.isEnabled()
    field.setCurrentText("Solid")
    message = g.status.text()
    blocked = not g.create.isEnabled() and "flange" in message.lower()
    length.setValue(139.999)
    below_limit = not g.create.isEnabled() and "flange" in g.status.text().lower()
    length.setValue(140)
    check("V26UI50-short-brace", through_ok and off_ok and blocked and below_limit
          and g.create.isEnabled(), message)
    pilot_checks(g, board, defaults, patterns, edits, readback)
    App.closeDocument(board.Name)


def exercise(g):
    base = App.ActiveDocument
    defaults = g.values()
    check("V26UI01-defaults", g.isVisible() and g.windowTitle().startswith("V26 baseboard")
          and g.objectName() == "BaseboardV26Dialog" and g.create.isEnabled() and defaults == {
        "Length": 900.0, "Width": 600.0, "FrameHeight": 150.0, "PlywoodThickness": 12.0,
        "LongitudinalCount": 3, "LongitudinalInset": 100.0, "CrossMemberCount": 4,
        "CrossMemberInset": 100.0, "SlotClearance": 0.2, "BraceLegLength": 150.0,
        "UpperBraceMode": "Through", "PassThroughEnabled": True, "PassageExtraClearance": 2.0,
        "Setback": 150.0, "PilotDiameter": 2.0, "PilotDepth": 8.0,
        "FullHeight": False, "Enabled": True, "DiamondWidth": 140.0, "MinimumGap": 5.0,
        **dict(zip(SCREWS, SCREW_DEFAULTS)),
    } and g.diffs["Setback"].text() == "+100"
          and all(g.diffs[key].text() == "New" for key in (*PILOTS, *SCREWS, *DIAMONDS)))
    g.controls["Setback"].setValue(50)
    g.controls["Length"].setValue(950)
    g.read_active()
    check("V26UI02-original", len(App.listDocuments()) == 1 and len(base.Objects) == 269
          and not base.getObject("EndFixingParameters") and g.values() == dict(defaults, UpperBraceMode="Off")
          and g.create.isEnabled(), g.status.text())

    # Older frames use one Boolean. Exercise both legacy states on the private
    # V17 copy only and never save the source.
    base.CornerBraceParameters.UpperBracesEnabled = True
    base.recompute()
    g.read_active()
    if g.values() != defaults:
        raise AssertionError("Legacy upper braces must map to Through")
    base.CornerBraceParameters.UpperBracesEnabled = False
    base.recompute()

    # All six proposals must be blocked by the editor before any build starts.
    for name, proposal, reason in (
        ("V26UI03-setback", {"Setback": 50}, "Leg and collar"),
        ("V26UI04-width", {"Width": 550}, "Bus hole"),
        ("V26UI05-longitudinal", {"LongitudinalInset": 120}, "Longitudinal mortise"),
        ("V26UI06-crossmember", {"CrossMemberInset": 80}, "Crossmember access"),
        ("V26UI07-mirror", {"Setback": 280}, "Opposite fixing"),
        ("V26UI08-extra", {"Width": 700, "LongitudinalCount": 12}, "Longitudinal mortise"),
    ):
        half_height(g)
        for field, value in proposal.items():
            g.controls[field].setValue(value)
        check(name, g.values() == {**defaults, **proposal} and not g.create.isEnabled()
              and g.status.text().startswith(reason) and len(App.listDocuments()) == 1, g.status.text())
    half_height(g)
    check("V26UI09-reset", g.create.isEnabled() and g.values() == defaults
          and g.diffs["UpperBraceMode"].text() == "Through")
    g.create.click()
    d = App.ActiveDocument
    check("V26UI10-build", len(App.listDocuments()) == 2 and not d.FileName
          and d.EndFixingParameters.TypeId == "App::VarSet" and d.EndFixingParameters.Setback.Value == 150
          and d.FrameAssembly.Visibility and len(d.FrameAssembly.Shape.Solids) == 19
          and len(d.ReinforcedAssembly.Shape.Solids) == 35 and d.ReinforcedAssembly.Shape.isValid()
          and len(d.FullAssembly.Shape.Solids) == 27 and d.FullAssembly.Shape.isValid(), g.status.text())

    def summary(row):
        return [g.table.item(row, i).text() for i in range(4)]

    # The V17 upper brace option cuts matching mortises on all four walls.
    check("V26UI11-delta", g.tabs.currentIndex() == 1
          and summary(0) == ["Long sides", "2", "2", "0"]
          and summary(1) == ["End panels", "2", "2", "0"]
          and summary(5) == ["Upper braces", "0", "4", "0"]
          and summary(4) == ["Lower braces", "4", "4", "0"]
          and [g.table.item(i, 4).text() for i in (0, 1, 4, 5)] ==
              ["-27.062", "-27.062", "-2.078", "+501.723"]
          and summary(6) == ["Legs", "0", "4", "0"]
          and summary(7) == ["Side collars", "0", "4", "0"]
          and summary(8) == ["Reinforcing diamonds", "0", "8", "0"]
          and summary(9) == ["Total", "15", "35", "7"],
          [summary(i) + [g.table.item(i, 4).text()] for i in (0, 1, 4, 5, 6, 7, 8, 9)])
    through = correct_mode(d, "Through") and d.Label.endswith(" · Through") and visible(d)
    App.closeDocument(d.Name)

    record["resume"] = [through]


def solid_frame(g, through):
    # Save the owner's top-deck option. The Through default stays untouched.
    half_height(g)
    g.controls["UpperBraceMode"].setCurrentText("Solid")
    g.create.click()
    d = App.ActiveDocument
    if len(App.listDocuments()) != 2 or not correct_mode(d, "Solid"):
        raise AssertionError(f"Solid build failed: {g.status.text()}")
    # FreeCAD replaces the document label with the filename on Save As.
    solid_summary = [g.table.item(5, i).text() for i in range(5)] + [d.Label.split(" · ")[-1]]
    if "64 plywood screws" not in g.detail.text() or "Ø3.5 × 30 mm" not in g.detail.text():
        raise AssertionError("Solid comparison omitted the plywood screw specification")
    if "48 collar pilots" not in g.detail.text() or "Ø2 × 8 mm" not in g.detail.text():
        raise AssertionError("Solid comparison omitted the pilot specification")
    initial = visible(d), linked(d), flush(d, 900, 600, -62, 28)
    Gui.updateGui()
    d.saveAs(str(ROOT / "Rebuilt.FCStd"))
    record["saved"] = sha("Rebuilt.FCStd")
    path = str(ROOT / "preview.png")
    Gui.getDocument(d.Name).activeView().saveImage(path, 1600, 1000, "Current")
    image = QtGui.QImage(path)
    check("V26UI12-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4)
    record["preview"] = sha("preview.png")
    record["resume"] = [through, solid_summary, initial]


def edited_frame(g, through, solid_summary, initial):
    defaults = g.values()
    base = App.ActiveDocument
    d = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    d.recompute()

    half_height(g)
    # In V22 these 650 mm settings built, but the additional upper shoulder
    # centres fall in both bus holes. Require the specific refusal, then
    # exercise the full five-member round trip with 120 mm plates at 750 mm.
    g.controls["DiamondWidth"].setValue(100)
    g.controls["Width"].setValue(650)
    g.controls["LongitudinalCount"].setValue(5)
    g.controls["Setback"].setValue(152)
    g.controls["UpperBraceMode"].setCurrentText("Off")
    g.controls["PilotDiameter"].setValue(1.8)
    if sizes(g) != [1.8, 8]:
        raise AssertionError("Diameter edit changed pilot depth")
    g.controls["PilotDepth"].setValue(7)
    for key, value in zip(SCREWS, SCREW_EDIT):
        g.controls[key].setValue(value)
    if g.create.isEnabled() or "wiring opening" not in g.status.text():
        raise AssertionError("Five longitudinal screws crossed the wiring holes")
    g.controls["DiamondWidth"].setValue(120)
    g.controls["Width"].setValue(750)
    g.create.click()
    edited = App.ActiveDocument
    check("V26UI13-edit", len(App.listDocuments()) == 3 and edited.Name != d.Name
          and len(edited.FrameAssembly.Shape.Solids) == 17 and edited.BoardParameters.LongitudinalCount == 5
          and abs(edited.FrameAssembly.Shape.BoundBox.YLength - 750) < 1e-6
          and edited.EndFixingParameters.Setback.Value == 152
          and len(edited.ReinforcedAssembly.Shape.Solids) == 41 and len(edited.Diamonds.Shape.Solids) == 16
          and len(edited.FullAssembly.Shape.Solids) == 25 and flush(edited, 900, 750), g.status.text())
    # Reopen this non-default Off assembly independently of the Solid delivery.
    path = ROOT / "Edited.FCStd"
    edited.saveAs(str(path))
    App.closeDocument(edited.Name)
    edited = App.openDocument(str(path))
    edited.recompute()
    total = sum(screw_counts(edited, "Off", SCREW_EDIT, width=750, members=5))
    values = edited.PlywoodScrewParameters
    screw_edit = [total] + [getattr(values, key).Value for key in (
        "HeadDiameter", "ClearanceDiameter", "BraceStation", "GridStation", "CornerStation")]
    edits = [getattr(edited.CollarPilotParameters, key).Value for key in PILOTS]
    edits.append(sum(pilot_counts(edited, "Off", 1.8, 7)))
    half_height(g)
    g.read_active()
    if not g.create.isEnabled() or g.values() != dict(defaults, Width=750, LongitudinalCount=5,
                                                     Setback=152, UpperBraceMode="Off", DiamondWidth=120,
                                                     PilotDiameter=1.8, PilotDepth=7, **dict(zip(SCREWS, SCREW_EDIT))):
        raise AssertionError("Could not read edited pilot dimensions: " + g.status.text())
    readback = sizes(g)
    screw_read = screws(g)
    check("V26UI14-isolation", base.getObject("EndFixingParameters") is None and len(base.Objects) == 269
          and abs(base.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-6
          and d.BoardParameters.Width.Value == 600 and record["saved"] == sha("Rebuilt.FCStd")
          and record["source"] == sha("Original.FCStd"))
    App.closeDocument(d.Name)
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.BoardParameters.Length = 960
    board.recompute()
    g.read_active()
    check("V26UI15-reopen", not any("Invalid" in o.State for o in board.Objects)
          and abs(board.FrameAssembly.Shape.BoundBox.XLength - 960) < 1e-6
          and g.values() == dict(defaults, Length=960.0, UpperBraceMode="Solid") and g.create.isEnabled()
          and len(board.FullAssembly.Shape.Solids) == 27, g.status.text())
    reopened = visible(board), linked(board), flush(board, 960, 600, -62, 28)

    def blocked(cases):
        for field, value, message in cases:
            half_height(g)
            g.controls[field].setValue(value)
            if g.create.isEnabled() or message not in g.status.text():
                raise AssertionError(f"{field} {value} should fail on {message}, got {g.status.text()}")
        return True

    check("V26UI16-clearances", blocked((
        ("Setback", 142, "Longitudinal access"),
        ("FrameHeight", 70, "Brace height"),
        ("PlywoodThickness", 3, "Recess depth"),
        ("FrameHeight", 134, "frame height"), ("FrameHeight", 170, "frame height"),
        ("LongitudinalInset", 76, "collar base"),
    )))
    check("V26UI17-frame", blocked((
        ("Length", 100, "corner braces"), ("PlywoodThickness", 0, "positive thickness"),
        ("FrameHeight", 47, "four ply"), ("CrossMemberInset", 444, "Slots"),
    )))
    half_height(g)
    # A 140 mm brace with extra passage clearance conflicts with the tab at
    # 155 mm frame height. The failed build must discard its private document.
    g.controls["FrameHeight"].setValue(155)
    g.controls["BraceLegLength"].setValue(140)
    g.controls["PassageExtraClearance"].setValue(24)
    g.create.click()
    check("V26UI18-cleanup", len(App.listDocuments()) == 3 and App.ActiveDocument.Name == board.Name
          and g.status.text().startswith("Build failed"), g.status.text())

    # Deliberately damage only the private reopened copy. Check the production
    # verifier against independently selected defects, including equal volumes.
    g.read_active()
    controls = g.values()
    verify = g.generate.__func__.__globals__["verify_fixings"]
    verify(board, controls)

    def reject(values, reason):
        try:
            verify(board, values)
        except ValueError as exc:
            return reason in str(exc)
        return False

    check("V26UI19-stale", reject(dict(controls, Setback=151), "Stale end panel clearance"))
    board.V_Master.pm_margin_x = 51
    board.recompute()
    check("V26UI20-independent", reject(controls, "independent"))
    board.V_Master.pm_margin_x = 50
    board.V_Master.pm_bore = 9
    board.recompute()
    check("V26UI21-bore", reject(controls, "fixing pattern"))
    board.V_Master.pm_bore = 8
    board.EndFixingParameters.Setback = 50
    board.recompute()
    invalid = board.EndFixingParameters.GeometryStatus
    refused = reject(dict(controls, Setback=50), "FAIL")
    board.EndFixingParameters.Setback = 150
    board.recompute()
    verify(board, controls)
    check("V26UI22-live", refused and invalid.startswith("FAIL") and
          board.EndFixingParameters.GeometryStatus.startswith("PASS"), invalid)
    half_height(g)
    board.BoardParameters.Length = 960.0004
    g.read_active()
    check("V26UI23-precision", g.values() == defaults and "precision" in g.status.text())
    board.BoardParameters.Length = 960
    board.removeObject("EndFixingParameters")
    g.read_active()
    check("V26UI24-missing", g.values() == defaults and "Missing end fixing" in g.status.text(), g.status.text())
    blank = App.newDocument("Unrelated")
    g.read_active()
    check("V26UI25-foreign", g.values() == defaults and "no control" in g.status.text())
    verify_corners = g.generate.__func__.__globals__["verify_corners"]
    verify_corners(edited)
    edited.CornerBraceParameters.PassThroughEnabled = False
    edited.recompute()
    live = edited.CornerFit.GeometryStatus
    try:
        verify_corners(edited)
    except ValueError as exc:
        if "passage" not in str(exc).lower():
            raise
    else:
        raise AssertionError("The board accepted a blocked leg passage")
    edited.CornerBraceParameters.PassThroughEnabled = True
    edited.recompute()
    verify_corners(edited)
    edited.FullAssembly.removeObject(edited.LegSW)
    edited.recompute()
    refused = ""
    try:
        verify_corners(edited)
    except ValueError as exc:
        refused = str(exc)
    for doc in (blank, board, edited, base):
        App.closeDocument(doc.Name)
    g.read_active()
    check("V26UI26-empty", g.values() == defaults and "Open a V17" in g.status.text())
    g.controls["PassThroughEnabled"].setCurrentIndex(0)
    check("V26UI27-passages", live.startswith("FAIL") and not g.create.isEnabled() and not App.listDocuments()
          and "passage" in g.status.text().lower(), g.status.text())
    check("V26UI28-visible", initial[0] and reopened[0])
    check("V26UI29-links", initial[1] and reopened[1], LINKS)
    check("V26UI30-flush", initial[2] and reopened[2])
    check("V26UI31-accessory-loss", "Incomplete corner" in refused, refused)
    record["resume"] = [through, solid_summary, edits, readback, screw_edit, screw_read]


def screw_checks(g, patterns, edit, readback):
    """Check editable controls separately from the already exercised collar pilots."""
    defaults = g.values()
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    control = board.PlywoodScrewParameters
    dimensions = [getattr(control, key).Value for key in SCREWS]
    check("V26UI60-screw-controls", control.TypeId == "App::VarSet"
          and dimensions == screws(g) == SCREW_DEFAULTS and control.ScrewCount == 64
          and all(g.controls[key].isEnabled() and "ReadOnly" not in control.getEditorMode(key)
                  and control.getTypeIdOfProperty(key) == "App::PropertyLength"
                  and "PlywoodScrewParameters." + key in g.controls[key].toolTip() for key in SCREWS),
          dimensions)
    check("V26UI61-screw-cycle", patterns == {"Solid": [28, 28, 8], "Through": [28, 28, 8],
                                              "Off": [24, 24, 8]}, patterns)
    check("V26UI62-screw-edit", edit == [64, 7.5, 4.2, 111, 29, 31], edit)
    check("V26UI63-screw-read", readback == SCREW_EDIT, readback)
    for key, value in zip(SCREWS, (3.4, 29, *SCREW_EDIT[2:])):
        g.controls[key].setValue(value)
    if not g.create.isEnabled() or sizes(g) != [2, 8]:
        raise AssertionError("Valid screw edit changed collar pilots or disabled the build")
    half_height(g)
    check("V26UI64-screw-reset", g.values() == defaults and g.create.isEnabled(), screws(g))
    legacy_controls(g, defaults, with_pilots=True)

    def blocked(cases):
        for key, value in cases:
            half_height(g)
            g.controls[key].setValue(value)
            if g.create.isEnabled() or "screw" not in g.status.text().lower():
                raise AssertionError(f"Expected screw rejection for {key}={value}, got {g.status.text()}")
        return g.status.text()

    message = blocked((("ScrewDiameter", 0), ("ScrewDiameter", 4), ("ClearanceDiameter", 3.5),
                       ("HeadDiameter", 4), ("ScrewLength", 12), ("ScrewLength", 50)))
    check("V26UI66-screw-invalid", not g.create.isEnabled(), message)
    message = blocked((("BraceStation", 75), ("CornerStation", 75), ("GridStation", 52),
                       ("GridStation", 18), ("HeadDiameter", 8.1)))
    check("V26UI67-screw-edge", not g.create.isEnabled(), message)

    # Native edits must update the status, physical bores and GUI independently.
    half_height(g)
    App.setActiveDocument(board.Name)
    verify = g.generate.__func__.__globals__["verify_screws"]
    control.ScrewLength = 12
    board.recompute()
    invalid = control.GeometryStatus
    try:
        verify(board)
    except ValueError as exc:
        if "screw" not in str(exc).lower():
            raise
    else:
        raise AssertionError("No thread reach was accepted")
    edited = [3.4, 29, *SCREW_EDIT[2:]]
    for key, value in zip(SCREWS, edited):
        setattr(control, key, value)
    board.recompute()
    g.read_active()
    if (not g.create.isEnabled() or screws(g) != edited or sizes(g) != [2, 8]
            or screw_counts(board, "Solid", edited) != [28, 28, 8]
            or pilot_counts(board, "Solid") != [24, 0, 12, 12]):
        raise AssertionError("Incorrect direct screw edit or coupling to collar pilots")
    verify(board)

    # Force a missing upper row only on this private Solid copy.
    hole = board.SideUpperScrewHole
    hole.setExpression("Suppressed", None)
    hole.Suppressed = True
    board.recompute()
    try:
        verify(board)
    except ValueError as exc:
        if "screw" not in str(exc).lower():
            raise
    else:
        raise AssertionError("Missing upper screw entries were accepted in Solid")
    half_height(g)
    control.removeProperty("ScrewLength")
    g.read_active()
    check("V26UI68-screw-loss", "screw" in g.status.text().lower() and g.values() == defaults, g.status.text())
    check("V26UI69-screw-status", invalid.startswith("FAIL") and "screw" in invalid.lower(), invalid)
    App.closeDocument(board.Name)
    half_height(g)
    # At 100 mm the 650/5 pitch clears the plates. The wiring alone blocks it.
    g.controls["DiamondWidth"].setValue(100)
    g.controls["Width"].setValue(650)
    g.controls["LongitudinalCount"].setValue(5)
    rejected = not g.create.isEnabled() and "wiring opening" in g.status.text()
    g.controls["DiamondWidth"].setValue(120)
    g.controls["LongitudinalCount"].setValue(4)
    clear = g.create.isEnabled()
    g.controls["Width"].setValue(750)
    g.controls["LongitudinalCount"].setValue(5)
    check("V26UI70-wiring", rejected and clear and g.create.isEnabled(), [650, 5, 4, 750])


# Owner-reviewed Diamond review 02, Limits.csv. First eleven columns in source order.
# SHA-256 223bd002f1b0bb8b9bb084fd892404b85eab93c5b0a0386c3be629cec5ff0999
# Length, width, X/Y inset, finished plate, gap, pitch L/C, clear L/C, fitted plates.
# Zero clear counts denote a held layout. Exercise those with the original 3 × 4 grid.
REVIEWED_LIMITS = (
    (900, 600, 100, 100, 100, 5, 4, 7, 4, 7, 24),
    (900, 600, 100, 100, 120, 5, 4, 6, 4, 6, 20),
    (900, 600, 100, 100, 140, 5, 3, 5, 3, 5, 11),
    (900, 600, 100, 100, 160, 5, 3, 5, 3, 5, 11),
    (1000, 650, 100, 100, 100, 5, 5, 8, 4, 8, 28),
    (1000, 650, 100, 100, 120, 5, 4, 7, 4, 7, 24),
    (1000, 650, 100, 100, 140, 5, 3, 6, 3, 6, 14),
    (1000, 650, 100, 100, 160, 5, 3, 5, 3, 5, 11),
    (1000, 720, 100, 100, 100, 5, 5, 8, 5, 8, 36),
    (1000, 720, 100, 100, 120, 5, 4, 7, 3, 7, 17),
    (1000, 720, 100, 100, 140, 5, 4, 6, 3, 6, 14),
    (1000, 720, 100, 100, 160, 5, 4, 5, 3, 5, 11),
    (1200, 800, 100, 100, 100, 5, 6, 10, 6, 10, 56),
    (1200, 800, 100, 100, 120, 5, 5, 8, 5, 8, 36),
    (1200, 800, 100, 100, 140, 5, 4, 7, 3, 7, 17),
    (1200, 800, 100, 100, 160, 5, 4, 6, 3, 6, 14),
    (949, 600, 100, 100, 140, 5, 3, 6, 3, 6, 14),
    (948, 600, 100, 100, 140, 5, 3, 5, 3, 5, 11),
    (900, 600, 100, 95, 140, 5, 3, 5, 3, 2, 2),
    (900, 600, 100, 98, 140, 5, 3, 5, 3, 5, 11),
    (900, 600, 100, 107, 140, 5, 3, 5, 0, 0, 0),
    (900, 600, 114, 106, 100, 5, 4, 7, 4, 7, 28),
    (900, 600, 114, 106, 120, 5, 3, 6, 3, 6, 14),
    (900, 600, 86, 100, 140, 5, 3, 5, 0, 0, 0),
    (900, 600, 100, 100, 140, 10, 3, 5, 3, 5, 11),
)


def diamond_checks(g):
    """Read reviewed dimensions and limits independently of the macro's layout code."""
    defaults = g.values()
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    params = board.DiamondParameters

    def dimensions():
        return [g.controls[key].value() for key in DIAMONDS]

    def measured(doc):
        control = doc.DiamondParameters
        count = len(doc.Diamonds.Shape.Solids)
        if (not control.GeometryStatus.startswith("PASS") or control.DiamondCount != count
                or len(doc.ReinforcedAssembly.Shape.Solids) != len(doc.FullAssembly.Shape.Solids) + count
                or any("Invalid" in obj.State for obj in doc.Objects)):
            raise AssertionError(f"Diamond inventory {count}, status {control.GeometryStatus}")
        return [control.MaximumLongitudinals, control.MaximumCrossmembers, count]

    def summary(pitch, clear, count):
        text = " ".join(g.diamond_summary.text().split())
        outcome = f"{count} diamonds" if count else "Layout blocked"
        if (not count and re.search(r"\d+ diamonds", text)) or (count and "Layout blocked" in text):
            raise AssertionError("Stale diamond layout: " + text)
        if not all(re.search(r"\b" + re.escape(part) + r"\b", text) for part in (
                "Pitch limits " + pitch, "Clear grid " + clear, outcome)):
            raise AssertionError(f"Expected pitch {pitch}, clear {clear}, plates {count}. Got {text}")
        return text

    def proposal(**values):
        half_height(g)
        for key, value in values.items():
            g.controls[key].setValue(value)
        if g.values() != {**defaults, **values}:
            raise AssertionError(f"Layout silently changed another field: {g.values()}")
        return g.create.isEnabled()

    def reject(**values):
        if proposal(**values) or "diamond" not in g.status.text().lower():
            raise AssertionError(f"Expected diamond rejection for {values}, got {g.status.text()}")
        return True

    check("V26UI71-diamond-controls", params.TypeId == "App::VarSet"
          and dimensions() == [getattr(params, key).Value for key in DIAMONDS] == [140, 5]
          and any(label.text() == "Reinforcing diamonds" for label in g.tabs.widget(0).findChildren(QtWidgets.QLabel))
          and all(g.controls[key].isEnabled() and g.controls[key].isVisible()
                  and "DiamondParameters." + key in g.controls[key].toolTip()
                  and "ReadOnly" not in params.getEditorMode(key)
                  and params.getTypeIdOfProperty(key) == "App::PropertyLength" for key in DIAMONDS),
          dimensions())
    installed = measured(board)
    check("V26UI72-diamond-limits", installed == [3, 5, 8] and summary("3 × 5", "3 × 5", 8)
          and all("ReadOnly" in params.getEditorMode(key)
                  for key in ("MaximumLongitudinals", "MaximumCrossmembers", "DiamondCount")), installed)

    # A denser layout only becomes available when the user explicitly edits the plate.
    if not proposal(LongitudinalCount=4, DiamondWidth=120):
        raise AssertionError("120 mm plate layout failed: " + g.status.text())
    summary("4 × 6", "4 × 6", 12)
    g.create.click()
    edited = App.ActiveDocument
    if edited.Name == board.Name or g.tabs.currentIndex() != 1:
        raise AssertionError("Edited diamond build failed: " + g.status.text())
    result = [getattr(edited.DiamondParameters, key).Value for key in DIAMONDS] + measured(edited)
    check("V26UI73-diamond-edit", result == [120, 5, 4, 6, 12]
          and g.table.item(8, 2).text() == "12" and g.table.item(9, 2).text() == "40"
          and len(edited.FullAssembly.Shape.Solids) == 28 and visible(edited)
          and all(abs(span - 120) < 1e-6 for plate in edited.Diamonds.Shape.Solids
                  for span in (plate.BoundBox.XLength, plate.BoundBox.YLength)), result)
    half_height(g)
    g.read_active()
    check("V26UI74-diamond-read", g.values() == dict(defaults, LongitudinalCount=4, DiamondWidth=120)
          and g.tabs.currentIndex() == 0 and g.create.isEnabled() and summary("4 × 6", "4 × 6", 12),
          dimensions())
    g.controls["MinimumGap"].setValue(6)
    rejected = not g.create.isEnabled()
    half_height(g)
    check("V26UI75-diamond-reset", rejected and g.values() == defaults and g.create.isEnabled()
          and summary("3 × 5", "3 × 5", 8) and measured(edited) == [4, 6, 12], dimensions())
    legacy_controls(g, defaults, with_pilots=True, with_screws=True)

    clear = proposal(CrossMemberCount=5)
    summary("3 × 5", "3 × 5", 11)
    check("V26UI77-diamond-max", clear and "39 parts" in g.status.text(), [3, 5, 11])
    reject(LongitudinalCount=4)
    summary("3 × 5", "3 × 5", 0)
    blocked = [g.values()["LongitudinalCount"], g.values()["CrossMemberCount"], *dimensions()]
    check("V26UI78-diamond-spacing", blocked == [4, 4, 140, 5] and reject(CrossMemberCount=6)
          and reject(LongitudinalCount=2, CrossMemberCount=2), blocked)
    partial = proposal(LongitudinalInset=95)
    warning = summary("3 × 5", "3 × 2", 4)
    check("V26UI79-diamond-wire", partial and "wir" in warning.lower()
          and reject(LongitudinalInset=95, LongitudinalCount=2), [95, 4])

    # Corrupt the two independent private copies, each losing one required property.
    missing = []
    for doc, key in zip((board, edited), DIAMONDS):
        half_height(g)
        App.setActiveDocument(doc.Name)
        doc.DiamondParameters.removeProperty(key)
        g.read_active()
        if "diamond" in g.status.text().lower() and g.values() == defaults:
            missing.append(key)
        App.closeDocument(doc.Name)
    check("V26UI80-diamond-loss", missing == list(DIAMONDS), missing)

    # 949 - 24 - 200 = 725 mm fits exactly five 145 mm intervals.
    before = proposal(Length=948)
    summary("3 × 5", "3 × 5", 8)
    after = proposal(Length=949, CrossMemberCount=6)
    summary("3 × 6", "3 × 6", 14)
    check("V26UI81-diamond-boundary", before and after and reject(Length=948, CrossMemberCount=6),
          [948, 5, 949, 6])
    fits = proposal(Length=1000, Width=720, CrossMemberCount=6)
    summary("4 × 6", "3 × 6", 14)
    clash = not proposal(Length=1000, Width=720, LongitudinalCount=4, CrossMemberCount=6)
    summary("4 × 6", "3 × 6", 0)
    check("V26UI82-diamond-clear", fits and clash and "wiring opening" in g.status.text(), [4, 6, 3, 6])
    check("V26UI83-diamond-invalid", reject(DiamondWidth=99) and reject(MinimumGap=4.999), [99, 4.999])
    free = proposal(CrossMemberInset=114, LongitudinalInset=106, DiamondWidth=100,
                    LongitudinalCount=2, CrossMemberCount=2)
    check("V26UI84-diamond-insets", free and summary("4 × 7", "4 × 7", 4), [114, 106, 100, 2, 2, 4])
    if len(REVIEWED_LIMITS) != 25 or len({row[:6] for row in REVIEWED_LIMITS}) != 25:
        raise AssertionError("Missing or repeated diamond review case")
    for index, row in enumerate(REVIEWED_LIMITS, 1):
        length, width, x, y, plate, gap, ml, mc, nl, nc, fitted = row
        try:
            allowed = proposal(Length=length, Width=width, CrossMemberInset=x, LongitudinalInset=y,
                               DiamondWidth=plate, MinimumGap=gap,
                               LongitudinalCount=nl or 3, CrossMemberCount=nc or 4)
            summary(f"{ml} × {mc}", f"{nl} × {nc}", fitted)
            if allowed != bool(fitted):
                raise AssertionError("Unexpected build state. " + g.status.text())
        except AssertionError as exc:
            raise AssertionError(f"Limits.csv case {index}, {length} × {width} mm, X/Y insets {x}/{y}, "
                                 f"plate {plate} mm, gap {gap} mm. {exc}") from exc
    wider = proposal(Length=949, MinimumGap=10)
    check("V26UI85-diamond-gap", wider and summary("3 × 5", "3 × 5", 8)
          and reject(Length=949, MinimumGap=10, CrossMemberCount=6), [949, 5, 6, 10, 5])


def optional_controls(g, enabled):
    """Use the real checkbox. Plate limits must never mask frame errors."""
    defaults = g.values()
    field = g.controls["Enabled"]
    params = enabled.DiamondParameters

    def state(on):
        values = [g.values()[key] for key in ("Enabled", *DIAMONDS)]
        if (values[0] is not on or field.isChecked() != on or field.text() != ("On" if on else "Off")
                or any(not g.controls[k].isVisible() or g.controls[k].isEnabled() != on for k in DIAMONDS)
                or not on and " ".join(g.diamond_summary.text().split()) != "Diamonds off · No diamond spacing limit"):
            raise AssertionError(f"Unexpected toggle {values}, {g.diamond_summary.text()}")
        return values

    check("V26UI86-diamond-toggle", isinstance(field, QtWidgets.QCheckBox) and field.isVisible()
          and field.isEnabled() and not field.isTristate() and "DiamondParameters.Enabled" in field.toolTip()
          and g.labels["Enabled"].text() == "Reinforcing diamonds" and g.diffs["Enabled"].text() == "New"
          and params.getTypeIdOfProperty("Enabled") == "App::PropertyBool" and params.Enabled
          and "Enabled" not in dict(params.ExpressionEngine) and "ReadOnly" not in params.getEditorMode("Enabled")
          and state(True) == [True, 140, 5], state(True))
    g.controls["DiamondWidth"].setValue(120)
    g.controls["MinimumGap"].setValue(10)
    field.click()
    values = state(False)
    if not g.create.isEnabled() or g.values() != dict(defaults, Enabled=False, DiamondWidth=120, MinimumGap=10):
        raise AssertionError("Disabling diamonds changed the grid or locked a valid build")
    field.click()
    values += state(True)
    check("V26UI87-diamond-retain", values == [False, 120, 10, True, 120, 10]
          and g.create.isEnabled() and "8 diamonds" in g.diamond_summary.text(), values)

    half_height(g)
    g.controls["LongitudinalCount"].setValue(4)
    g.controls["CrossMemberCount"].setValue(6)
    dense = dict(defaults, LongitudinalCount=4, CrossMemberCount=6)
    for step, on in enumerate((True, False, True)):
        if step:
            field.click()
        if (state(on) != [on, 140, 5] or g.values() != dict(dense, Enabled=on)
                or g.create.isEnabled() == on
                or ("diamond" if on else "30 parts") not in g.status.text().lower()):
            raise AssertionError("Wrong 4 × 6 grid decision. " + g.status.text())
    check("V26UI88-diamond-dense", "Layout blocked" in g.diamond_summary.text(),
          [g.values()[key] for key in ("LongitudinalCount", "CrossMemberCount")])

    rejected = []
    for changes, reason, key in (
            ({"LongitudinalInset": 120}, "Longitudinal mortise", "LongitudinalInset"),
            ({"CrossMemberInset": 80}, "Crossmember access", "CrossMemberInset"),
            ({"Length": 1000, "Width": 720, "LongitudinalCount": 4}, "wiring opening", "Width")):
        half_height(g)
        field.click()
        for k, value in changes.items():
            g.controls[k].setValue(value)
        if g.create.isEnabled() or reason not in g.status.text() or g.values() != dict(defaults, Enabled=False, **changes):
            raise AssertionError(f"Expected blocked frame {changes}. {g.status.text()}")
        rejected.append(g.values()[key])
    check("V26UI89-frame-guards", rejected == [120, 80, 720], rejected)
    legacy_controls(g, defaults, with_pilots=True, with_screws=True, with_diamonds=True)


def disabled_inventory(board):
    params = board.DiamondParameters
    screws = screw_counts(board, "Solid", SCREW_DEFAULTS)
    pilots = pilot_counts(board, "Solid")
    if (not visible(board, diamonds=False) or not correct_mode(board, "Solid", diamonds=False)
            or params.GeometryStatus != "PASS - diamonds disabled"
            or [o.Name for o in board.Diamonds.Group] != ["DiamondOuter", "DiamondMiddle"]
            or any((params.MaximumLongitudinals, params.MaximumCrossmembers, params.ClearLongitudinals,
                    params.ClearCrossmembers, params.DiamondCount, params.DiamondScrewCount))
            or params.TotalPlywoodParts != 19 or params.TotalScrews != 64
            or screws != [28, 28, 8] or pilots != [24, 0, 12, 12]):
        raise AssertionError(f"Disabled Solid inventory failed. {params.GeometryStatus}, {screws}, {pilots}")
    return [params.DiamondCount, len(board.ReinforcedAssembly.Shape.Solids), sum(screws), sum(pilots)]


def same_frame(enabled, disabled):
    """Each fitted solid must still be at its original position, with the same cuts."""
    remaining = list(disabled.ReinforcedAssembly.Shape.Solids)
    for original in enabled.FullAssembly.Shape.Solids:
        for i, solid in enumerate(remaining):
            if ((solid.CenterOfMass - original.CenterOfMass).Length < 1e-6
                    and abs(solid.Volume - original.Volume) < 1e-6
                    and len(solid.Faces) == len(original.Faces)
                    and abs(solid.Area - original.Area) < 1e-6):
                remaining.pop(i)
                break
        else:
            raise AssertionError(f"Missing or altered frame part at {original.CenterOfMass}")
    return not remaining


def optional_checks(g):
    defaults = g.values()
    enabled = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    enabled.recompute()
    optional_controls(g, enabled)
    half_height(g)
    g.controls["UpperBraceMode"].setCurrentText("Solid")
    g.controls["Enabled"].click()
    off = dict(defaults, UpperBraceMode="Solid", Enabled=False)
    if not g.create.isEnabled() or g.values() != off or "27 parts" not in g.status.text():
        raise AssertionError("Disabled build unavailable. " + g.status.text())
    g.create.click()
    board = App.ActiveDocument
    if g.tabs.currentIndex() != 1 or len(App.listDocuments()) != 3:
        raise AssertionError("Disabled build failed. " + g.status.text())
    result = disabled_inventory(board)
    check("V26UI91-diamond-disabled", result == [0, 27, 64, 48]
          and [g.table.item(8, j).text() for j in range(5)] == ["Reinforcing diamonds", "0", "0", "0", "0"]
          and g.table.item(9, 2).text() == "27"
          and all(s in g.detail.text() for s in ("0 diamonds", "64 total", "64 plywood screws", "48 collar pilots")),
          result)
    Gui.updateGui()
    path = ROOT / "Disabled.FCStd"
    board.saveAs(str(path))
    record["disabled"] = sha(path.name)
    preview = ROOT / "disabled.png"
    Gui.getDocument(board.Name).activeView().saveImage(str(preview), 1600, 1000, "Current")
    image = QtGui.QImage(str(preview))
    record["disabled_preview"] = sha(preview.name)
    check("V26UI92-disabled-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4,
          [image.width(), image.height()])
    App.closeDocument(board.Name)
    board = App.openDocument(str(path))
    board.recompute()
    comparison = [len(d.ReinforcedAssembly.Shape.Solids) for d in (enabled, board)]
    for key in ("DiamondCount", "TotalScrews"):
        comparison.extend(getattr(d.DiamondParameters, key) for d in (enabled, board))
    check("V26UI93-disabled-reopen", comparison == [35, 27, 8, 0, 96, 64]
          and correct_mode(enabled, "Solid") and visible(enabled) and disabled_inventory(board) == result
          and same_frame(enabled, board) and sha(path.name) == record["disabled"], comparison)

    half_height(g)
    g.read_active()
    fields = ("Enabled", *DIAMONDS)
    values = [g.values()[k] for k in fields]
    if (g.values() != off or not g.create.isEnabled() or g.tabs.currentIndex() != 0
            or any(g.controls[k].isEnabled() for k in DIAMONDS)):
        raise AssertionError("Read Active lost disabled state. " + g.status.text())
    half_height(g)
    values.extend(g.values()[k] for k in fields)
    check("V26UI94-toggle-read-reset", values == [False, 140, 5, True, 140, 5]
          and g.create.isEnabled() and g.values() == defaults and "8 diamonds" in g.diamond_summary.text()
          and all(g.controls[k].isEnabled() for k in DIAMONDS) and not board.DiamondParameters.Enabled, values)

    # Damage only the reopened scratch copy after proving the saved bytes.
    params = board.DiamondParameters
    params.setExpression("Enabled", "1")
    g.read_active()
    if "DiamondParameters.Enabled" not in g.status.text() or g.values() != defaults:
        raise AssertionError("Accepted a driven checkbox. " + g.status.text())
    params.setExpression("Enabled", None)
    params.removeProperty("Enabled")
    half_height(g)
    g.read_active()
    check("V26UI95-toggle-loss", "Enabled" not in params.PropertiesList and g.values() == defaults
          and "Missing DiamondParameters.Enabled" in g.status.text() and record["disabled"] == sha(path.name),
          ["Enabled"])


def resume(g):
    """A fresh private session exercises the actual Solid board saved by the first."""
    prior = json.loads((ROOT / "build.json").read_text())
    for key in ("macro", "source", "driver", "tool"):
        if prior[key] != record[key]:
            raise AssertionError("Changed input " + key)
    if len(prior["checks"]) == 11:
        solid_frame(g, *prior["resume"])
        return
    for key, filename in (("saved", "Rebuilt.FCStd"), ("preview", "preview.png")):
        record[key] = sha(filename)
        if prior[key] != record[key]:
            raise AssertionError("Stale " + key)
    if len(prior["checks"]) == 12:
        edited_frame(g, *prior["resume"])
        return
    if len(prior["checks"]) == 59:
        screw_checks(g, *prior["resume"])
        return
    if len(prior["checks"]) == 70:
        diamond_checks(g)
        return
    if len(prior["checks"]) == 85:
        optional_checks(g)
        return
    if len(prior["checks"]) == 41:
        App.closeDocument(App.ActiveDocument.Name)
        measured, edits, readback, screw_edit, screw_read = prior["resume"]
        opened, seats, raised, patterns, screws = measured
        corner_faults(g, g.generate.__func__.__globals__["verify_corners"],
                      opened, seats, raised, patterns, edits, readback)
        record["resume"] = [screws, screw_edit, screw_read]
        return
    if len(prior["checks"]) != 31:
        raise AssertionError("Unexpected GUI continuation")
    App.closeDocument(App.ActiveDocument.Name)
    through, summary, edits, readback, screw_edit, screw_read = prior["resume"]
    verify = g.generate.__func__.__globals__["verify_corners"]
    measured = modes(g, g.values(), through, summary, verify)
    record["resume"] = [measured, edits, readback, screw_edit, screw_read]


def joint_inventory(board):
    """Measure the installed 3 × 4 grid independently of the VarSet and feature names."""
    longitudinal, cross = {}, {}
    for solid in board.FrameAssembly.Shape.Solids:
        b = solid.BoundBox
        if abs(b.YLength - 12) < 1e-6 and b.XLength > 860 and abs(b.Center.y) < 200:
            longitudinal[round(b.Center.y, 6)] = solid
        if abs(b.XLength - 12) < 1e-6 and b.YLength > 560 and abs(b.Center.x) < 350:
            cross[round(b.Center.x, 6)] = solid
    xs = [round(-338 + 676*i/3, 6) for i in range(4)]
    if sorted(longitudinal) != [-188, 0, 188] or sorted(cross) != xs:
        raise AssertionError(f"Moved or missing members {sorted(longitudinal)}, {sorted(cross)}")
    member_depths = set()
    for member in (*longitudinal.values(), *cross.values()):
        b = member.BoundBox
        if abs(b.ZMin) > 1e-6 or abs(b.ZMax-150) > 1e-6:
            raise AssertionError(f"Expected full height at {b}")
        member_depths.add(round(b.ZLength, 6))
    expected = {(x, y) for x in xs for y in (-188, 0, 188) if y == 0 or abs(x) < 338}
    fingers = 0
    slots = 0
    plate_depths = set()
    for plate in board.Diamonds.Shape.Solids:
        b = plate.BoundBox
        x, y = round(b.Center.x, 6), round(b.Center.y, 6)
        if ((x, y) not in expected or abs(b.XLength-140) > 1e-6 or abs(b.YLength-140) > 1e-6
                or abs(b.ZMin) > 1e-6 or abs(b.ZMax-12) > 1e-6):
            raise AssertionError(f"Displaced or incorrect plate at {b}")
        expected.remove((x, y))
        plate_depths.add(round(b.ZLength, 6))
        for sign in (-1, 1):
            for member, dx, dy in ((longitudinal[y], sign*23, 0), (cross[x], 0, sign*(45 if y else 23))):
                point = App.Vector(x + dx, y + dy, 6)
                side = App.Vector(0, 1, 0) if dx else App.Vector(1, 0, 0)
                if (member.isInside(point, 1e-6, False)
                        and member.isInside(point + side*5.99, 1e-6, False)
                        and not member.isInside(point + side*6.01, 1e-6, False)):
                    fingers += 1
                if (not plate.isInside(point, 1e-6, False)
                        and not plate.isInside(point + side*6.09, 1e-6, False)
                        and plate.isInside(point + side*6.11, 1e-6, False)):
                    slots += 1
    if expected:
        raise AssertionError(f"Missing plate at {expected}")
    return ([len(longitudinal), len(cross), *sorted(member_depths), *sorted(plate_depths)],
            [len(board.Diamonds.Shape.Solids), fingers, slots])


def full_build(g):
    """Exercise the real controls and produce the Solid review assembly."""
    defaults = g.values()
    field = g.controls["FullHeight"]
    enabled = g.controls["Enabled"]
    state = [defaults[k] for k in ("FullHeight", "Enabled", *DIAMONDS)]
    check("V26UI96-height-default", isinstance(field, QtWidgets.QCheckBox)
          and field.isVisible() and field.isEnabled() and field.isChecked() and not field.isTristate()
          and "DiamondParameters.FullHeight" in field.toolTip()
          and g.labels["FullHeight"].text() == "Full-height members"
          and g.diffs["FullHeight"].text() == "New" and state == [True, True, 140, 5]
          and g.create.isEnabled() and "8 diamonds" in g.diamond_summary.text(), state)

    switches = []
    for full, on in ((False, False), (True, False), (True, True)):
        if full != field.isChecked():
            field.click()
        if on != enabled.isChecked():
            enabled.click()
        if (not field.isEnabled() or not enabled.isEnabled() or not g.create.isEnabled()
                or g.values() != dict(defaults, FullHeight=full, Enabled=on)):
            raise AssertionError(f"Coupled height and diamond switches {g.values()}")
        switches.extend((field.isChecked(), enabled.isChecked()))
    check("V26UI97-height-toggle", switches == [False, False, True, False, True, True], switches)

    rejected = []
    for key, value in (("DiamondWidth", 100), ("DiamondWidth", 120), ("PlywoodThickness", 12.5)):
        g.reset()
        g.controls[key].setValue(value)
        if (g.create.isEnabled() or g.values() != {**defaults, key: value} or not g.status.text()):
            raise AssertionError(f"Incorrect guard {key} = {value}. {g.status.text()}")
        rejected.append(g.values()[key])
    check("V26UI98-height-guards", rejected == [100, 120, 12.5], rejected)
    legacy_controls(g, defaults, with_pilots=True, with_screws=True, with_diamonds=True, v25=True)

    g.reset()
    g.controls["UpperBraceMode"].setCurrentText("Solid")
    if g.values() != dict(defaults, UpperBraceMode="Solid") or not g.create.isEnabled():
        raise AssertionError("Solid selection lost the full-height defaults")
    g.create.click()
    board = App.ActiveDocument
    if g.tabs.currentIndex() != 1 or len(App.listDocuments()) != 2:
        raise AssertionError("Full-height build failed. " + g.status.text())
    params = board.DiamondParameters
    inventory = [len(board.ReinforcedAssembly.Shape.Solids), len(board.Diamonds.Shape.Solids),
                 sum(screw_counts(board, "Solid", SCREW_DEFAULTS)) + sum(
                     f.Surface.TypeId == "Part::GeomCone" for f in board.Diamonds.Shape.Faces),
                 sum(pilot_counts(board, "Solid"))]
    check("V26UI100-height-build", inventory == [35, 8, 96, 48] and inventory[2] == params.TotalScrews
          and board.ReinforcedAssembly.GeneratorRevision == "V26" and params.FullHeight
          and params.getTypeIdOfProperty("FullHeight") == "App::PropertyBool"
          and "FullHeight" not in dict(params.ExpressionEngine)
          and "ReadOnly" not in params.getEditorMode("FullHeight")
          and correct_mode(board, "Solid") and visible(board) and board.ReinforcedAssembly.Shape.isValid()
          and g.table.item(9, 2).text() == "35" and g.table.item(8, 2).text() == "8", inventory)
    members, seats = joint_inventory(board)
    check("V26UI101-height-members", members == [3, 4, 150, 12], members)
    check("V26UI102-height-fingers", seats == [8, 32, 32], seats)

    Gui.updateGui()
    board.saveAs(str(ROOT / "Rebuilt.FCStd"))
    record["saved"] = sha("Rebuilt.FCStd")
    path = str(ROOT / "preview.png")
    Gui.getDocument(board.Name).activeView().saveImage(path, 1600, 1000, "Current")
    image = QtGui.QImage(path)
    record["preview"] = sha("preview.png")
    check("V26UI103-height-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4,
          [image.width(), image.height()])


def full_reopen(g, prior):
    for key, filename in (("saved", "Rebuilt.FCStd"), ("preview", "preview.png")):
        record[key] = sha(filename)
    for key in ("macro", "source", "tool", "driver", "saved", "preview"):
        if prior[key] != record[key]:
            raise AssertionError("Changed input " + key)
    path = str(ROOT / "Rebuilt.FCStd")
    board = App.openDocument(path)
    board.recompute()
    params = board.DiamondParameters
    observed = [params.FullHeight, params.Enabled, len(board.ReinforcedAssembly.Shape.Solids), params.DiamondCount]
    check("V26UI104-height-reopen", observed == [True, True, 35, 8]
          and board.ReinforcedAssembly.GeneratorRevision == "V26" and correct_mode(board, "Solid")
          and visible(board) and joint_inventory(board) == ([3, 4, 150, 12], [8, 32, 32]), observed)

    defaults = g.values()
    params.FullHeight = False
    board.recompute()
    g.read_active()
    if (g.values() != dict(defaults, UpperBraceMode="Solid", FullHeight=False)
            or not g.create.isEnabled() or not correct_mode(board, "Solid")):
        raise AssertionError(f"Lost height readback {g.values()} {correct_mode(board, 'Solid')} " + g.status.text())
    pair = ("FullHeight", "Enabled")
    values = [g.values()[k] for k in pair]
    g.reset()
    values += [g.values()[k] for k in pair]
    check("V26UI105-height-read", values == [False, True, True, True] and g.values() == defaults
          and not params.FullHeight and params.Enabled and g.create.isEnabled(), values)

    # Only damage reopened private copies. The first has no switch and the
    # second drives the switch with an expression that leaves its value unchanged.
    params.removeProperty("FullHeight")
    g.read_active()
    check("V26UI106-height-loss", "FullHeight" not in params.PropertiesList
          and g.values() == defaults and "FullHeight" in g.status.text(), ["FullHeight"])
    App.closeDocument(board.Name)
    board = App.openDocument(path)
    board.recompute()
    board.DiamondParameters.setExpression("FullHeight", "1")
    g.reset()
    g.read_active()
    check("V26UI107-height-driver", "FullHeight" in dict(board.DiamondParameters.ExpressionEngine)
          and g.values() == defaults and "FullHeight" in g.status.text()
          and record["saved"] == sha("Rebuilt.FCStd"), ["FullHeight"])


def run():
    isolated_launch()
    try:
        window = Gui.getMainWindow()
        Gui.updateGui()
        g = window._v26BoardDialog
        if (ROOT / "full.json").exists():
            prior = json.loads((ROOT / "full.json").read_text())
            if prior:
                full_reopen(g, prior)
            else:
                full_build(g)
        else:
            half_height(g)
            method = resume if (ROOT / "build.json").exists() else exercise
            method(g)
        lines, seen = window._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / "uitest.json").write_text(json.dumps(record, indent=2))
    except BaseException:  # noqa: BLE001 - preserve failures from all GUI callback paths.
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    os._exit(0)  # Only the isolated, unsaved scratch documents exist here.


QtCore.QTimer.singleShot(500, run)
