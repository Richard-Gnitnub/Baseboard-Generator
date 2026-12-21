"""Private V23 comparison session. Run only through v23/run_gui.py."""
import hashlib
import json
import math
import os
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    files = ("Original.FCStd", "Measure.FCMacro", "Baseboard_V17.FCMacro", "Driver.FCMacro")
    if (not work.name.startswith("v23-gui-") or work != Path.cwd()
            or Path.home() != work / "profile" or Path(__file__) != work / "Driver.FCMacro"
            or os.environ["V17_GUI_PID"] != str(os.getpid()) or not Path("/.flatpak-info").is_file()
            or sys.argv[1:] != [str(work / name) for name in files]):
        raise RuntimeError("V23 tests require the isolated launcher")
    return work


ROOT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),  # Scratch slot for V23 inside the protected launcher.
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


def visible(board):
    return (board.FullAssembly.Visibility and all(o.Visibility for o in board.FullAssembly.Group)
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


def legacy_controls(g, defaults, with_pilots=False):
    """V21 has an upper selector. V22 also has independent collar pilots."""
    doc = App.newDocument("LegacyV22" if with_pilots else "LegacyV21")
    groups = {n: doc.addObject("App::VarSet", n) for n in (
        "BoardParameters", "CornerBraceParameters", "EndFixingParameters")}
    expected = dict(defaults, Length=950.0, UpperBraceMode="Solid")
    if with_pilots:
        control = doc.addObject("App::VarSet", "CollarPilotParameters")
        for key, value in zip(PILOTS, (1.8, 7)):
            control.addProperty("App::PropertyLength", key)
            setattr(control, key, value)
            expected[key] = value
    corner = groups["CornerBraceParameters"]
    corner.addProperty("App::PropertyEnumeration", "UpperBraceMode")
    corner.UpperBraceMode = list(MODES)
    corner.UpperBraceMode = "Solid"
    corner.addProperty("App::PropertyBool", "UpperBracesEnabled")
    corner.setExpression("UpperBracesEnabled", "UpperBraceMode > 0")
    for key, value in expected.items():
        if key in (*PILOTS, *SCREWS, "UpperBraceMode"):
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
    if with_pilots:
        g.controls["BraceStation"].setValue(111)
        g.read_active()
        check("V23UI65-screw-legacy", g.values() == expected and g.create.isEnabled()
              and doc.getObject("PlywoodScrewParameters") is None, screws(g))
    else:
        g.controls["PilotDiameter"].setValue(1.8)
        g.controls["PilotDepth"].setValue(7)
        g.read_active()
        check("V23UI59-pilot-legacy", g.values() == expected and g.create.isEnabled()
              and doc.getObject("CollarPilotParameters") is None, sizes(g))
    App.closeDocument(doc.Name)


def pilot_checks(g, board, defaults, patterns, edits, readback):
    g.reset()
    control = board.CollarPilotParameters
    dimensions = [getattr(control, key).Value for key in PILOTS]
    check("V23UI51-pilot-controls", control.TypeId == "App::VarSet" and dimensions == sizes(g) == [2, 8]
          and all(g.controls[key].isEnabled() and "ReadOnly" not in control.getEditorMode(key)
                  and ("CollarPilotParameters." + key) in g.controls[key].toolTip() for key in PILOTS), dimensions)
    check("V23UI52-pilot-cycle", patterns == {"Solid": [24, 0, 12, 12], "Through": [0, 24, 12, 12],
                                              "Off": [0, 24, 12, 12]}, patterns)
    check("V23UI53-pilot-edit", edits == [1.8, 7, 48], edits)
    check("V23UI54-pilot-read", readback == [1.8, 7], readback)
    for key, value in zip(PILOTS, readback):
        g.controls[key].setValue(value)
    g.reset()
    check("V23UI55-pilot-reset", g.values() == defaults and g.create.isEnabled(), sizes(g))

    def blocked(cases):
        for key, value in cases:
            g.reset()
            g.controls[key].setValue(value)
            if g.create.isEnabled() or "pilot" not in g.status.text().lower():
                raise AssertionError(f"Expected pilot rejection for {key}={value}, got {g.status.text()}")
        return g.status.text()

    blocked((("BraceLegLength", 114), ("PassageExtraClearance", 42)))
    message = blocked((("PilotDiameter", 0), ("PilotDiameter", 3), ("PilotDiameter", 3.2)))
    check("V23UI56-pilot-diameter", not g.create.isEnabled(), message)
    message = blocked((("PilotDepth", 0), ("PilotDepth", 12), ("PlywoodThickness", 8)))
    check("V23UI57-pilot-depth", not g.create.isEnabled(), message)

    # Damage only this throwaway board. Existing pilot features must never
    # silently acquire defaults when a required control disappears.
    g.reset()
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
    check("V23UI58-pilot-loss", "pilot" in g.status.text().lower() and g.values() == defaults, g.status.text())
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


def correct_mode(board, mode):
    """All four corners, 900 × 600 × 150 mm. Verify geometry as well as settings."""
    upper = mode != "Off"
    solid = mode == "Solid"
    params = board.CornerBraceParameters
    if (params.UpperBraceMode != mode or params.UpperBracesEnabled != upper
            or params.UpperBraceCount != 4*int(upper) or not params.PassThroughEnabled
            or board.UpperBracePassage.Suppressed != solid or board.LowerBracePassage.Suppressed
            or len(board.FullAssembly.Shape.Solids) != (27 if upper else 23)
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


def modes(g, defaults, through, summary, verify, edits, readback):
    field = g.controls["UpperBraceMode"]
    check("V23UI32-options", field.isEnabled() and not field.isEditable()
          and tuple(field.itemText(i) for i in range(field.count())) == MODES
          and "UpperBracesEnabled" not in g.controls and not g.controls["PassThroughEnabled"].isEnabled())
    check("V23UI33-through", through)
    g.reset()
    field.setCurrentText("Off")
    g.create.click()
    off = App.ActiveDocument
    check("V23UI34-off", off is not None and correct_mode(off, "Off")
          and off.Label.endswith(" · Off") and g.table.item(8, 2).text() == "23", g.status.text())
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    params = board.CornerBraceParameters
    check("V23UI35-solid", correct_mode(board, "Solid") and visible(board)
          and tuple(params.getEnumerationsOfProperty("UpperBraceMode")) == MODES
          and "ReadOnly" not in params.getEditorMode("UpperBraceMode")
          and "ReadOnly" in params.getEditorMode("PassThroughEnabled")
          and "ReadOnly" in params.getEditorMode("UpperBracesEnabled"))
    check("V23UI36-summary", summary == ["Upper braces", "0", "4", "0", "+582.597", "Solid"], summary)
    g.read_active()
    check("V23UI37-read", g.values() == dict(defaults, UpperBraceMode="Solid")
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
    check("V23UI38-cycle", cycle == ["Through", "Off", "Solid"],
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
    check("V23UI39-height", valid and limit and g.create.isEnabled()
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
    g.reset()
    check("V23UI40-reset", g.values() == defaults and field.currentText() == "Through"
          and correct_mode(board, "Solid") and g.create.isEnabled())

    # Reordering the list corrupts the native numeric selector. It must not
    # silently read this V23 file as an older on/off control.
    field.setCurrentIndex(-1)
    invalid_choice = not g.create.isEnabled() and "Upper brace mode" in g.status.text()
    g.reset()
    App.setActiveDocument(off.Name)
    off.CornerBraceParameters.UpperBraceMode = ["Off", "Solid", "Through"]
    g.read_active()
    reordered = "Upper brace mode" in g.status.text() and g.values() == defaults
    g.reset()
    off.CornerBraceParameters.removeProperty("UpperBraceMode")
    g.read_active()
    check("V23UI41-mode-loss", invalid_choice and reordered and g.values() == defaults
          and "Upper brace mode" in g.status.text(), g.status.text())
    App.setActiveDocument(board.Name)
    for name, obj, path, reason in (
        ("V23UI42-leg-drift", board.LegNE, ".Placement.Base.z", "Leg height"),
        ("V23UI43-upper-cut", board.UpperBracePassage, "Suppressed", "Upper passage"),
        ("V23UI44-lower-cut", board.LowerBracePassage, "Suppressed", "Lower passage"),
    ):
        message = detached(board, obj, path, verify)
        check(name, reason in message, message)
    check("V23UI45-solid-flanges", len(reopened) == 4, reopened)
    check("V23UI46-seat-cycle", set(seats) == set(MODES) and all(len(v) == 4 for v in seats.values()), seats)
    check("V23UI47-seat-height", len(raised) == 4 and len(flange_seats(board, "Solid")) == 4, raised)
    for name, obj, path in (
        ("V23UI48-seat-loss", board.CollarNW, ".Placement.Base.z"),
        ("V23UI49-rotation-loss", board.CollarSE, ".Placement.Rotation"),
    ):
        message = detached(board, obj, path, verify)
        check(name, "Collar placement driver" in message, message)
    verify(board)
    # A 135 mm brace leg leaves 12.5 mm² of each top flange unsupported.
    # The two lower-seat modes still accept this shorter brace.
    g.reset()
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
    check("V23UI50-short-brace", through_ok and off_ok and blocked and below_limit
          and g.create.isEnabled(), message)
    pilot_checks(g, board, defaults, patterns, edits, readback)
    App.closeDocument(off.Name)
    App.closeDocument(board.Name)
    return screw_patterns


def exercise(g):
    base = App.ActiveDocument
    defaults = g.values()
    check("V23UI01-defaults", g.isVisible() and g.windowTitle().startswith("V23 baseboard")
          and g.objectName() == "BaseboardV23Dialog" and g.create.isEnabled() and defaults == {
        "Length": 900.0, "Width": 600.0, "FrameHeight": 150.0, "PlywoodThickness": 12.0,
        "LongitudinalCount": 3, "LongitudinalInset": 100.0, "CrossMemberCount": 4,
        "CrossMemberInset": 100.0, "SlotClearance": 0.2, "BraceLegLength": 150.0,
        "UpperBraceMode": "Through", "PassThroughEnabled": True, "PassageExtraClearance": 2.0,
        "Setback": 150.0, "PilotDiameter": 2.0, "PilotDepth": 8.0,
        **dict(zip(SCREWS, SCREW_DEFAULTS)),
    } and g.diffs["Setback"].text() == "+100"
          and all(g.diffs[key].text() == "New" for key in (*PILOTS, *SCREWS)))
    g.controls["Setback"].setValue(50)
    g.controls["Length"].setValue(950)
    g.read_active()
    check("V23UI02-original", len(App.listDocuments()) == 1 and len(base.Objects) == 269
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
        ("V23UI03-setback", {"Setback": 50}, "Leg and collar"),
        ("V23UI04-width", {"Width": 550}, "Bus hole"),
        ("V23UI05-longitudinal", {"LongitudinalInset": 120}, "Longitudinal mortise"),
        ("V23UI06-crossmember", {"CrossMemberInset": 80}, "Crossmember access"),
        ("V23UI07-mirror", {"Setback": 280}, "Opposite fixing"),
        ("V23UI08-extra", {"Width": 700, "LongitudinalCount": 12}, "Longitudinal mortise"),
    ):
        g.reset()
        for field, value in proposal.items():
            g.controls[field].setValue(value)
        check(name, g.values() == {**defaults, **proposal} and not g.create.isEnabled()
              and g.status.text().startswith(reason) and len(App.listDocuments()) == 1, g.status.text())
    g.reset()
    check("V23UI09-reset", g.create.isEnabled() and g.values() == defaults
          and g.diffs["UpperBraceMode"].text() == "Through")
    g.create.click()
    d = App.ActiveDocument
    check("V23UI10-build", len(App.listDocuments()) == 2 and not d.FileName
          and d.EndFixingParameters.TypeId == "App::VarSet" and d.EndFixingParameters.Setback.Value == 150
          and d.FrameAssembly.Visibility and len(d.FrameAssembly.Shape.Solids) == 19
          and len(d.FullAssembly.Shape.Solids) == 27 and d.FullAssembly.Shape.isValid(), g.status.text())

    def summary(row):
        return [g.table.item(row, i).text() for i in range(4)]

    # The V17 upper brace option cuts matching mortises on all four walls.
    check("V23UI11-delta", g.tabs.currentIndex() == 1
          and summary(0) == ["Long sides", "2", "2", "0"]
          and summary(1) == ["End panels", "2", "2", "0"]
          and summary(5) == ["Upper braces", "0", "4", "0"]
          and summary(4) == ["Lower braces", "4", "4", "0"]
          and [g.table.item(i, 4).text() for i in (0, 1, 4, 5)] ==
              ["-27.062", "-27.062", "-2.078", "+501.723"]
          and summary(6) == ["Legs", "0", "4", "0"]
          and summary(7) == ["Side collars", "0", "4", "0"]
          and summary(8) == ["Total", "15", "27", "7"],
          [summary(i) + [g.table.item(i, 4).text()] for i in (0, 1, 4, 5, 6, 7, 8)])
    through = correct_mode(d, "Through") and d.Label.endswith(" · Through") and visible(d)
    App.closeDocument(d.Name)

    record["resume"] = [through]


def solid_frame(g, through):
    # Save the owner's top-deck option. The Through default stays untouched.
    g.reset()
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
    check("V23UI12-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4)
    record["preview"] = sha("preview.png")
    record["resume"] = [through, solid_summary, initial]


def edited_frame(g, through, solid_summary, initial):
    defaults = g.values()
    base = App.ActiveDocument
    d = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    d.recompute()

    g.reset()
    # In V22 these 650 mm settings built, but the additional upper shoulder
    # centres fall in both bus holes. Require the specific refusal, then
    # exercise the full five-member round trip on a clear 750 mm frame.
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
    g.controls["Width"].setValue(750)
    g.create.click()
    edited = App.ActiveDocument
    check("V23UI13-edit", len(App.listDocuments()) == 3 and edited.Name != d.Name
          and len(edited.FrameAssembly.Shape.Solids) == 17 and edited.BoardParameters.LongitudinalCount == 5
          and abs(edited.FrameAssembly.Shape.BoundBox.YLength - 750) < 1e-6
          and edited.EndFixingParameters.Setback.Value == 152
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
    g.reset()
    g.read_active()
    if not g.create.isEnabled() or g.values() != dict(defaults, Width=750, LongitudinalCount=5,
                                                     Setback=152, UpperBraceMode="Off",
                                                     PilotDiameter=1.8, PilotDepth=7, **dict(zip(SCREWS, SCREW_EDIT))):
        raise AssertionError("Could not read edited pilot dimensions: " + g.status.text())
    readback = sizes(g)
    screw_read = screws(g)
    check("V23UI14-isolation", base.getObject("EndFixingParameters") is None and len(base.Objects) == 269
          and abs(base.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-6
          and d.BoardParameters.Width.Value == 600 and record["saved"] == sha("Rebuilt.FCStd")
          and record["source"] == sha("Original.FCStd"))
    App.closeDocument(d.Name)
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.BoardParameters.Length = 960
    board.recompute()
    g.read_active()
    check("V23UI15-reopen", not any("Invalid" in o.State for o in board.Objects)
          and abs(board.FrameAssembly.Shape.BoundBox.XLength - 960) < 1e-6
          and g.values() == dict(defaults, Length=960.0, UpperBraceMode="Solid") and g.create.isEnabled()
          and len(board.FullAssembly.Shape.Solids) == 27, g.status.text())
    reopened = visible(board), linked(board), flush(board, 960, 600, -62, 28)

    def blocked(cases):
        for field, value, message in cases:
            g.reset()
            g.controls[field].setValue(value)
            if g.create.isEnabled() or message not in g.status.text():
                raise AssertionError(f"{field} {value} should fail on {message}, got {g.status.text()}")
        return True

    check("V23UI16-clearances", blocked((
        ("Setback", 142, "Longitudinal access"),
        ("FrameHeight", 70, "Brace height"),
        ("PlywoodThickness", 3, "Recess depth"),
        ("FrameHeight", 134, "frame height"), ("FrameHeight", 170, "frame height"),
        ("LongitudinalInset", 76, "collar base"),
    )))
    check("V23UI17-frame", blocked((
        ("Length", 100, "corner braces"), ("PlywoodThickness", 0, "positive thickness"),
        ("FrameHeight", 47, "four ply"), ("CrossMemberInset", 444, "Slots"),
    )))
    g.reset()
    # A 140 mm brace with extra passage clearance conflicts with the tab at
    # 155 mm frame height. The failed build must discard its private document.
    g.controls["FrameHeight"].setValue(155)
    g.controls["BraceLegLength"].setValue(140)
    g.controls["PassageExtraClearance"].setValue(24)
    g.create.click()
    check("V23UI18-cleanup", len(App.listDocuments()) == 3 and App.ActiveDocument.Name == board.Name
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

    check("V23UI19-stale", reject(dict(controls, Setback=151), "Stale end panel clearance"))
    board.V_Master.pm_margin_x = 51
    board.recompute()
    check("V23UI20-independent", reject(controls, "independent"))
    board.V_Master.pm_margin_x = 50
    board.V_Master.pm_bore = 9
    board.recompute()
    check("V23UI21-bore", reject(controls, "fixing pattern"))
    board.V_Master.pm_bore = 8
    board.EndFixingParameters.Setback = 50
    board.recompute()
    invalid = board.EndFixingParameters.GeometryStatus
    refused = reject(dict(controls, Setback=50), "FAIL")
    board.EndFixingParameters.Setback = 150
    board.recompute()
    verify(board, controls)
    check("V23UI22-live", refused and invalid.startswith("FAIL") and
          board.EndFixingParameters.GeometryStatus.startswith("PASS"), invalid)
    g.reset()
    board.BoardParameters.Length = 960.0004
    g.read_active()
    check("V23UI23-precision", g.values() == defaults and "precision" in g.status.text())
    board.BoardParameters.Length = 960
    board.removeObject("EndFixingParameters")
    g.read_active()
    check("V23UI24-missing", g.values() == defaults and "Missing end fixing" in g.status.text(), g.status.text())
    blank = App.newDocument("Unrelated")
    g.read_active()
    check("V23UI25-foreign", g.values() == defaults and "no control" in g.status.text())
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
    check("V23UI26-empty", g.values() == defaults and "Open a V17" in g.status.text())
    g.controls["PassThroughEnabled"].setCurrentIndex(0)
    check("V23UI27-passages", live.startswith("FAIL") and not g.create.isEnabled() and not App.listDocuments()
          and "passage" in g.status.text().lower(), g.status.text())
    check("V23UI28-visible", initial[0] and reopened[0])
    check("V23UI29-links", initial[1] and reopened[1], LINKS)
    check("V23UI30-flush", initial[2] and reopened[2])
    check("V23UI31-accessory-loss", "Incomplete corner" in refused, refused)
    record["resume"] = [through, solid_summary, edits, readback, screw_edit, screw_read]


def screw_checks(g, patterns, edit, readback):
    """Check editable controls separately from the already exercised collar pilots."""
    defaults = g.values()
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.recompute()
    control = board.PlywoodScrewParameters
    dimensions = [getattr(control, key).Value for key in SCREWS]
    check("V23UI60-screw-controls", control.TypeId == "App::VarSet"
          and dimensions == screws(g) == SCREW_DEFAULTS and control.ScrewCount == 64
          and all(g.controls[key].isEnabled() and "ReadOnly" not in control.getEditorMode(key)
                  and control.getTypeIdOfProperty(key) == "App::PropertyLength"
                  and "PlywoodScrewParameters." + key in g.controls[key].toolTip() for key in SCREWS),
          dimensions)
    check("V23UI61-screw-cycle", patterns == {"Solid": [28, 28, 8], "Through": [28, 28, 8],
                                              "Off": [24, 24, 8]}, patterns)
    check("V23UI62-screw-edit", edit == [64, 7.5, 4.2, 111, 29, 31], edit)
    check("V23UI63-screw-read", readback == SCREW_EDIT, readback)
    for key, value in zip(SCREWS, (3.4, 29, *SCREW_EDIT[2:])):
        g.controls[key].setValue(value)
    if not g.create.isEnabled() or sizes(g) != [2, 8]:
        raise AssertionError("Valid screw edit changed collar pilots or disabled the build")
    g.reset()
    check("V23UI64-screw-reset", g.values() == defaults and g.create.isEnabled(), screws(g))
    legacy_controls(g, defaults, with_pilots=True)

    def blocked(cases):
        for key, value in cases:
            g.reset()
            g.controls[key].setValue(value)
            if g.create.isEnabled() or "screw" not in g.status.text().lower():
                raise AssertionError(f"Expected screw rejection for {key}={value}, got {g.status.text()}")
        return g.status.text()

    message = blocked((("ScrewDiameter", 0), ("ScrewDiameter", 4), ("ClearanceDiameter", 3.5),
                       ("HeadDiameter", 4), ("ScrewLength", 12), ("ScrewLength", 50)))
    check("V23UI66-screw-invalid", not g.create.isEnabled(), message)
    message = blocked((("BraceStation", 75), ("CornerStation", 75), ("GridStation", 52),
                       ("GridStation", 18), ("HeadDiameter", 8.1)))
    check("V23UI67-screw-edge", not g.create.isEnabled(), message)

    # Native edits must update the status, physical bores and GUI independently.
    g.reset()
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
    g.reset()
    control.removeProperty("ScrewLength")
    g.read_active()
    check("V23UI68-screw-loss", "screw" in g.status.text().lower() and g.values() == defaults, g.status.text())
    check("V23UI69-screw-status", invalid.startswith("FAIL") and "screw" in invalid.lower(), invalid)
    App.closeDocument(board.Name)
    g.reset()
    g.controls["Width"].setValue(650)
    g.controls["LongitudinalCount"].setValue(5)
    rejected = not g.create.isEnabled() and "wiring opening" in g.status.text()
    g.controls["LongitudinalCount"].setValue(4)
    clear = g.create.isEnabled()
    g.controls["Width"].setValue(750)
    g.controls["LongitudinalCount"].setValue(5)
    check("V23UI70-wiring", rejected and clear and g.create.isEnabled(), [650, 5, 4, 750])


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
    if len(prior["checks"]) != 31:
        raise AssertionError("Unexpected GUI continuation")
    App.closeDocument(App.ActiveDocument.Name)
    through, summary, edits, readback, screw_edit, screw_read = prior["resume"]
    verify = g.generate.__func__.__globals__["verify_corners"]
    measured = modes(g, g.values(), through, summary, verify, edits, readback)
    record["resume"] = [measured, screw_edit, screw_read]


def run():
    isolated_launch()
    try:
        window = Gui.getMainWindow()
        Gui.updateGui()
        method = resume if (ROOT / "build.json").exists() else exercise
        method(window._v23BoardDialog)
        lines, seen = window._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / "uitest.json").write_text(json.dumps(record, indent=2))
    except BaseException:  # noqa: BLE001 - preserve failures from all GUI callback paths.
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    os._exit(0)  # Only the isolated, unsaved scratch documents exist here.


QtCore.QTimer.singleShot(500, run)
