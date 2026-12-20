"""Private V18 comparison session. Run only through v18/run_gui.py."""
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    files = ("Original.FCStd", "Measure.FCMacro", "Baseboard_V17.FCMacro", "Driver.FCMacro")
    if (not work.name.startswith("v18-gui-") or work != Path.cwd()
            or Path.home() != work / "profile" or Path(__file__) != work / "Driver.FCMacro"
            or os.environ["V17_GUI_PID"] != str(os.getpid()) or not Path("/.flatpak-info").is_file()
            or sys.argv[1:] != [str(work / name) for name in files]):
        raise RuntimeError("V18 tests require the isolated launcher")
    return work


ROOT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),  # Scratch slot for V18 inside the protected launcher.
    "source": sha("Original.FCStd"),
    "driver": sha("Driver.FCMacro"),
    "tool": App.Version()[:4],
    "checks": [],
}


def check(name, ok, detail=""):
    record["checks"].append([name, "PASS" if ok else "FAIL", detail])
    if not ok:
        raise AssertionError(f"{name} {detail}")


def exercise(g):
    base = App.ActiveDocument
    defaults = g.values()
    check("V18UI01-defaults", g.isVisible() and g.create.isEnabled() and defaults == {
        "Length": 900.0, "Width": 600.0, "FrameHeight": 150.0, "PlywoodThickness": 12.0,
        "LongitudinalCount": 3, "LongitudinalInset": 100.0, "CrossMemberCount": 4,
        "CrossMemberInset": 100.0, "SlotClearance": 0.2, "BraceLegLength": 150.0,
        "UpperBracesEnabled": False, "PassThroughEnabled": True, "PassageExtraClearance": 2.0,
        "Setback": 150.0,
    } and g.diffs["Setback"].text() == "+100")
    g.controls["Setback"].setValue(50)
    g.controls["Length"].setValue(950)
    g.read_active()
    check("V18UI02-original", len(App.listDocuments()) == 1 and len(base.Objects) == 269
          and not base.getObject("EndFixingParameters") and g.values() == defaults
          and g.create.isEnabled(), g.status.text())

    # All six proposals must be blocked by the editor before any build starts.
    for name, proposal, reason in (
        ("V18UI03-setback", {"Setback": 50}, "Leg and collar"),
        ("V18UI04-width", {"Width": 550}, "Bus hole"),
        ("V18UI05-longitudinal", {"LongitudinalInset": 120}, "Longitudinal mortise"),
        ("V18UI06-crossmember", {"CrossMemberInset": 80}, "Crossmember access"),
        ("V18UI07-mirror", {"Setback": 280}, "Opposite fixing"),
        ("V18UI08-extra", {"Width": 700, "LongitudinalCount": 12}, "Longitudinal mortise"),
    ):
        g.reset()
        for field, value in proposal.items():
            g.controls[field].setValue(value)
        check(name, g.values() == {**defaults, **proposal} and not g.create.isEnabled()
              and g.status.text().startswith(reason) and len(App.listDocuments()) == 1, g.status.text())
    g.reset()
    check("V18UI09-reset", g.create.isEnabled() and g.values() == defaults)
    g.create.click()
    d = App.ActiveDocument
    check("V18UI10-build", len(App.listDocuments()) == 2 and not d.FileName
          and d.EndFixingParameters.TypeId == "App::VarSet" and d.EndFixingParameters.Setback.Value == 150
          and d.FrameAssembly.Visibility and len(d.FrameAssembly.Shape.Solids) == 15
          and abs(d.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-6, g.status.text())

    def summary(row):
        return [g.table.item(row, i).text() for i in range(1, 5)]

    check("V18UI11-delta", g.tabs.currentIndex() == 1 and summary(1) == ["2", "2", "0", "0"]
          and summary(6) == ["15", "15", "13", "0"], [summary(1), summary(6)])
    Gui.updateGui()
    d.saveAs(str(ROOT / "Rebuilt.FCStd"))
    record["saved"] = sha("Rebuilt.FCStd")
    path = str(ROOT / "preview.png")
    Gui.getDocument(d.Name).activeView().saveImage(path, 1600, 1000, "Current")
    image = QtGui.QImage(path)
    check("V18UI12-preview", image.size() == QtCore.QSize(1600, 1000)
          and len({image.pixel(x, y) for x in range(300, 1300, 10) for y in range(200, 800, 10)}) > 4)
    record["preview"] = sha("preview.png")

    g.reset()
    g.controls["Width"].setValue(650)
    g.controls["LongitudinalCount"].setValue(5)
    g.controls["Setback"].setValue(152)
    g.create.click()
    edited = App.ActiveDocument
    check("V18UI13-edit", len(App.listDocuments()) == 3 and edited.Name != d.Name
          and len(edited.FrameAssembly.Shape.Solids) == 17 and edited.BoardParameters.LongitudinalCount == 5
          and abs(edited.FrameAssembly.Shape.BoundBox.YLength - 650) < 1e-6
          and edited.EndFixingParameters.Setback.Value == 152, g.status.text())
    check("V18UI14-isolation", base.getObject("EndFixingParameters") is None and len(base.Objects) == 269
          and abs(base.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-6
          and d.BoardParameters.Width.Value == 600 and record["saved"] == sha("Rebuilt.FCStd")
          and record["source"] == sha("Original.FCStd"))
    App.closeDocument(d.Name)
    board = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    board.BoardParameters.Length = 960
    board.recompute()
    g.read_active()
    check("V18UI15-reopen", not any("Invalid" in o.State for o in board.Objects)
          and abs(board.FrameAssembly.Shape.BoundBox.XLength - 960) < 1e-6
          and g.values() == {**defaults, "Length": 960.0} and g.create.isEnabled(), g.status.text())


    def blocked(cases):
        for field, value, message in cases:
            g.reset()
            g.controls[field].setValue(value)
            if g.create.isEnabled() or message not in g.status.text():
                raise AssertionError(f"{field} {value} should fail on {message}, got {g.status.text()}")
        return True

    check("V18UI16-clearances", blocked((
        ("Setback", 142, "Longitudinal access"),
        ("FrameHeight", 70, "Brace height"),
        ("PlywoodThickness", 3, "Recess depth"),
    )))
    check("V18UI17-frame", blocked((
        ("Length", 100, "corner braces"), ("PlywoodThickness", 0, "positive thickness"),
        ("FrameHeight", 47, "four ply"), ("CrossMemberInset", 444, "Slots"),
    )))
    g.reset()
    g.controls["BraceLegLength"].setValue(80)
    g.create.click()
    check("V18UI18-cleanup", len(App.listDocuments()) == 3 and App.ActiveDocument.Name == board.Name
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

    check("V18UI19-stale", reject(dict(controls, Setback=151), "Stale end panel clearance"))
    board.V_Master.pm_margin_x = 51
    board.recompute()
    check("V18UI20-independent", reject(controls, "independent"))
    board.V_Master.pm_margin_x = 50
    board.V_Master.pm_bore = 9
    board.recompute()
    check("V18UI21-bore", reject(controls, "fixing pattern"))
    board.V_Master.pm_bore = 8
    board.EndFixingParameters.Setback = 50
    board.recompute()
    invalid = board.EndFixingParameters.GeometryStatus
    refused = reject(dict(controls, Setback=50), "FAIL")
    board.EndFixingParameters.Setback = 150
    board.recompute()
    verify(board, controls)
    check("V18UI22-live", refused and invalid.startswith("FAIL") and
          board.EndFixingParameters.GeometryStatus.startswith("PASS"), invalid)
    g.reset()
    board.BoardParameters.Length = 960.0004
    g.read_active()
    check("V18UI23-precision", g.values() == defaults and "precision" in g.status.text())
    board.BoardParameters.Length = 960
    board.removeObject("EndFixingParameters")
    g.read_active()
    check("V18UI24-missing", g.values() == defaults and "Missing end fixing" in g.status.text(), g.status.text())
    blank = App.newDocument("Unrelated")
    g.read_active()
    check("V18UI25-foreign", g.values() == defaults and "no control" in g.status.text())
    for doc in (blank, board, edited, base):
        App.closeDocument(doc.Name)
    g.read_active()
    check("V18UI26-empty", g.values() == defaults and "Open a V17 or V18" in g.status.text())


def run():
    isolated_launch()
    try:
        window = Gui.getMainWindow()
        Gui.updateGui()
        exercise(window._v18BoardDialog)
        lines, seen = window._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / "uitest.json").write_text(json.dumps(record, indent=2))
    except BaseException:  # noqa: BLE001 - preserve failures from all GUI callback paths.
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    os._exit(0)  # Only the isolated, unsaved scratch documents exist here.


QtCore.QTimer.singleShot(500, run)
