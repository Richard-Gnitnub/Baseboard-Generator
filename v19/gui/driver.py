"""Private V19 comparison session. Run only through v19/run_gui.py."""
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    files = ("Original.FCStd", "Measure.FCMacro", "Baseboard_V17.FCMacro", "Driver.FCMacro")
    if (not work.name.startswith("v19-gui-") or work != Path.cwd()
            or Path.home() != work / "profile" or Path(__file__) != work / "Driver.FCMacro"
            or os.environ["V17_GUI_PID"] != str(os.getpid()) or not Path("/.flatpak-info").is_file()
            or sys.argv[1:] != [str(work / name) for name in files]):
        raise RuntimeError("V19 tests require the isolated launcher")
    return work


ROOT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),  # Scratch slot for V19 inside the protected launcher.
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


def flush(board, length, width):
    """Check all eight placed shapes against the owner's outside dimensions in mm."""
    for suffix, (sx, sy) in CORNERS.items():
        for kind, offset, z in (("Leg", 20.1, -30), ("Collar", 35, 12)):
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


def exercise(g):
    base = App.ActiveDocument
    defaults = g.values()
    check("V19UI01-defaults", g.isVisible() and g.create.isEnabled() and defaults == {
        "Length": 900.0, "Width": 600.0, "FrameHeight": 150.0, "PlywoodThickness": 12.0,
        "LongitudinalCount": 3, "LongitudinalInset": 100.0, "CrossMemberCount": 4,
        "CrossMemberInset": 100.0, "SlotClearance": 0.2, "BraceLegLength": 150.0,
        "UpperBracesEnabled": True, "PassThroughEnabled": True, "PassageExtraClearance": 2.0,
        "Setback": 150.0,
    } and g.diffs["Setback"].text() == "+100")
    g.controls["Setback"].setValue(50)
    g.controls["Length"].setValue(950)
    g.read_active()
    check("V19UI02-original", len(App.listDocuments()) == 1 and len(base.Objects) == 269
          and not base.getObject("EndFixingParameters") and g.values() == dict(defaults, UpperBracesEnabled=False)
          and g.create.isEnabled(), g.status.text())

    # All six proposals must be blocked by the editor before any build starts.
    for name, proposal, reason in (
        ("V19UI03-setback", {"Setback": 50}, "Leg and collar"),
        ("V19UI04-width", {"Width": 550}, "Bus hole"),
        ("V19UI05-longitudinal", {"LongitudinalInset": 120}, "Longitudinal mortise"),
        ("V19UI06-crossmember", {"CrossMemberInset": 80}, "Crossmember access"),
        ("V19UI07-mirror", {"Setback": 280}, "Opposite fixing"),
        ("V19UI08-extra", {"Width": 700, "LongitudinalCount": 12}, "Longitudinal mortise"),
    ):
        g.reset()
        for field, value in proposal.items():
            g.controls[field].setValue(value)
        check(name, g.values() == {**defaults, **proposal} and not g.create.isEnabled()
              and g.status.text().startswith(reason) and len(App.listDocuments()) == 1, g.status.text())
    g.reset()
    check("V19UI09-reset", g.create.isEnabled() and g.values() == defaults
          and g.diffs["UpperBracesEnabled"].text() == "On")
    g.create.click()
    d = App.ActiveDocument
    check("V19UI10-build", len(App.listDocuments()) == 2 and not d.FileName
          and d.EndFixingParameters.TypeId == "App::VarSet" and d.EndFixingParameters.Setback.Value == 150
          and d.FrameAssembly.Visibility and len(d.FrameAssembly.Shape.Solids) == 19
          and len(d.FullAssembly.Shape.Solids) == 27 and d.FullAssembly.Shape.isValid(), g.status.text())

    def summary(row):
        return [g.table.item(row, i).text() for i in range(4)]

    # The V17 upper brace option cuts matching mortises on all four walls.
    check("V19UI11-delta", g.tabs.currentIndex() == 1
          and summary(0) == ["Long sides", "2", "2", "0"]
          and summary(1) == ["End panels", "2", "2", "0"]
          and summary(5) == ["Upper braces", "0", "4", "0"]
          and [g.table.item(i, 4).text() for i in (0, 1, 5)] == ["-21.600", "-21.600", "+501.723"]
          and summary(6) == ["Legs", "0", "4", "0"]
          and summary(7) == ["Side collars", "0", "4", "0"]
          and summary(8) == ["Total", "15", "27", "11"],
          [summary(i) + [g.table.item(i, 4).text()] for i in (0, 1, 5, 6, 7, 8)])
    initial = visible(d), linked(d), flush(d, 900, 600)
    Gui.updateGui()
    d.saveAs(str(ROOT / "Rebuilt.FCStd"))
    record["saved"] = sha("Rebuilt.FCStd")
    path = str(ROOT / "preview.png")
    Gui.getDocument(d.Name).activeView().saveImage(path, 1600, 1000, "Current")
    image = QtGui.QImage(path)
    check("V19UI12-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4)
    record["preview"] = sha("preview.png")

    g.reset()
    g.controls["Width"].setValue(650)
    g.controls["LongitudinalCount"].setValue(5)
    g.controls["Setback"].setValue(152)
    g.controls["UpperBracesEnabled"].setCurrentIndex(0)
    g.create.click()
    edited = App.ActiveDocument
    check("V19UI13-edit", len(App.listDocuments()) == 3 and edited.Name != d.Name
          and len(edited.FrameAssembly.Shape.Solids) == 17 and edited.BoardParameters.LongitudinalCount == 5
          and abs(edited.FrameAssembly.Shape.BoundBox.YLength - 650) < 1e-6
          and edited.EndFixingParameters.Setback.Value == 152
          and len(edited.FullAssembly.Shape.Solids) == 25 and flush(edited, 900, 650), g.status.text())
    check("V19UI14-isolation", base.getObject("EndFixingParameters") is None and len(base.Objects) == 269
          and abs(base.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-6
          and d.BoardParameters.Width.Value == 600 and record["saved"] == sha("Rebuilt.FCStd")
          and record["source"] == sha("Original.FCStd"))
    App.closeDocument(d.Name)
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.BoardParameters.Length = 960
    board.recompute()
    g.read_active()
    check("V19UI15-reopen", not any("Invalid" in o.State for o in board.Objects)
          and abs(board.FrameAssembly.Shape.BoundBox.XLength - 960) < 1e-6
          and g.values() == {**defaults, "Length": 960.0} and g.create.isEnabled()
          and len(board.FullAssembly.Shape.Solids) == 27, g.status.text())
    reopened = visible(board), linked(board), flush(board, 960, 600)

    def blocked(cases):
        for field, value, message in cases:
            g.reset()
            g.controls[field].setValue(value)
            if g.create.isEnabled() or message not in g.status.text():
                raise AssertionError(f"{field} {value} should fail on {message}, got {g.status.text()}")
        return True

    check("V19UI16-clearances", blocked((
        ("Setback", 142, "Longitudinal access"),
        ("FrameHeight", 70, "Brace height"),
        ("PlywoodThickness", 3, "Recess depth"),
        ("FrameHeight", 134, "frame height"), ("FrameHeight", 170, "frame height"),
        ("LongitudinalInset", 76, "collar base"),
    )))
    check("V19UI17-frame", blocked((
        ("Length", 100, "corner braces"), ("PlywoodThickness", 0, "positive thickness"),
        ("FrameHeight", 47, "four ply"), ("CrossMemberInset", 444, "Slots"),
    )))
    g.reset()
    g.controls["BraceLegLength"].setValue(80)
    g.create.click()
    check("V19UI18-cleanup", len(App.listDocuments()) == 3 and App.ActiveDocument.Name == board.Name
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

    check("V19UI19-stale", reject(dict(controls, Setback=151), "Stale end panel clearance"))
    board.V_Master.pm_margin_x = 51
    board.recompute()
    check("V19UI20-independent", reject(controls, "independent"))
    board.V_Master.pm_margin_x = 50
    board.V_Master.pm_bore = 9
    board.recompute()
    check("V19UI21-bore", reject(controls, "fixing pattern"))
    board.V_Master.pm_bore = 8
    board.EndFixingParameters.Setback = 50
    board.recompute()
    invalid = board.EndFixingParameters.GeometryStatus
    refused = reject(dict(controls, Setback=50), "FAIL")
    board.EndFixingParameters.Setback = 150
    board.recompute()
    verify(board, controls)
    check("V19UI22-live", refused and invalid.startswith("FAIL") and
          board.EndFixingParameters.GeometryStatus.startswith("PASS"), invalid)
    g.reset()
    board.BoardParameters.Length = 960.0004
    g.read_active()
    check("V19UI23-precision", g.values() == defaults and "precision" in g.status.text())
    board.BoardParameters.Length = 960
    board.removeObject("EndFixingParameters")
    g.read_active()
    check("V19UI24-missing", g.values() == defaults and "Missing end fixing" in g.status.text(), g.status.text())
    blank = App.newDocument("Unrelated")
    g.read_active()
    check("V19UI25-foreign", g.values() == defaults and "no control" in g.status.text())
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
    check("V19UI26-empty", g.values() == defaults and "Open a V17" in g.status.text())
    g.controls["PassThroughEnabled"].setCurrentIndex(0)
    check("V19UI27-passages", live.startswith("FAIL") and not g.create.isEnabled() and not App.listDocuments()
          and "passage" in g.status.text().lower(), g.status.text())
    check("V19UI28-visible", initial[0] and reopened[0])
    check("V19UI29-links", initial[1] and reopened[1], LINKS)
    check("V19UI30-flush", initial[2] and reopened[2])
    check("V19UI31-accessory-loss", "Incomplete corner" in refused, refused)


def run():
    isolated_launch()
    try:
        window = Gui.getMainWindow()
        Gui.updateGui()
        exercise(window._v19BoardDialog)
        lines, seen = window._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / "uitest.json").write_text(json.dumps(record, indent=2))
    except BaseException:  # noqa: BLE001 - preserve failures from all GUI callback paths.
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    os._exit(0)  # Only the isolated, unsaved scratch documents exist here.


QtCore.QTimer.singleShot(500, run)
