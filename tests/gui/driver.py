"""Internal driver, staged by run_gui.py as Driver.FCMacro only in a disposable sandbox."""
import hashlib
import json
import os
import re
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    report = os.environ["V17_GUI_REPORT"]
    args = [str(work / "Measure.FCMacro"), str(work / "Baseboard_V17.FCMacro"), str(work / "Driver.FCMacro")]
    if report == "original-test.json":
        args.insert(0, str(work / "Original.FCStd"))
    elif report != "uitest.json":
        raise RuntimeError("Unknown V17 GUI suite")
    if (not work.name.startswith("v17-gui-") or work != Path.cwd()
            or Path.home() != work / "profile" or Path(__file__) != work / "Driver.FCMacro"
            or os.environ["V17_GUI_PID"] != str(os.getpid()) or sys.argv[1:] != args
            or not Path("/.flatpak-info").is_file()):
        raise RuntimeError("V17 GUI tests require the disposable Flatpak launcher")
    return work, report


# Refuse a live session before scheduling any GUI work or process exit.
ROOT, REPORT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),
    "source": sha("Original.FCStd"),
    "driver": sha("Driver.FCMacro"),
    "tool": App.Version()[:4],
    "checks": [],
}


def check(name, ok, detail=""):
    record["checks"].append([name, "PASS" if ok else "FAIL", detail])
    if not ok:
        raise AssertionError(f"{name} {detail}")


def standalone(g):
    check("UI01-standalone", g.isVisible() and len(g.controls) == 13 and not App.listDocuments())
    defaults = g.values()
    check("UI02-controls", defaults == {
        "Length": 900.0, "Width": 600.0, "FrameHeight": 150.0, "PlywoodThickness": 12.0,
        "LongitudinalCount": 3, "LongitudinalInset": 100.0, "CrossMemberCount": 4,
        "CrossMemberInset": 100.0, "SlotClearance": 0.2, "BraceLegLength": 150.0,
        "UpperBracesEnabled": False, "PassThroughEnabled": True, "PassageExtraClearance": 2.0,
    })
    g.controls["Length"].setValue(100)
    check("UI03-invalid-length", not g.create.isEnabled() and not App.listDocuments(), g.status.text())
    g.reset()
    g.controls["CrossMemberInset"].setValue(444)
    check("UI04-invalid-inset", not g.create.isEnabled() and not App.listDocuments(), g.status.text())
    g.reset()
    g.controls["CrossMemberCount"].setValue(1)
    check("UI05-count-min", g.values()["CrossMemberCount"] == 2)
    g.reset()
    g.create.click()
    d = App.ActiveDocument
    check("UI06-build", len(App.listDocuments()) == 1 and d and not d.FileName
          and g.tabs.currentIndex() == 1 and len(d.FrameAssembly.Shape.Solids) == 15, g.status.text())
    check("UI07-default-summary", g.table.item(6, 3).text() == "15")
    Gui.updateGui()
    d.saveAs(str(ROOT / "Rebuilt.FCStd"))
    record["saved"] = sha("Rebuilt.FCStd")

    g.tabs.setCurrentIndex(0)
    g.controls["Width"].setValue(650.0)
    g.controls["Length"].setValue(1000.0)
    g.controls["LongitudinalCount"].setValue(4)
    g.controls["CrossMemberCount"].setValue(5)
    g.controls["UpperBracesEnabled"].setCurrentIndex(1)
    Gui.updateGui()
    check("UI08-delta", g.diffs["Width"].text() == "+50" and g.diffs["UpperBracesEnabled"].text() == "On"
          and g.diffs["FrameHeight"].text() == "—")
    edited = g.values()
    g.create.click()
    f = App.ActiveDocument
    check("UI09-variant", len(App.listDocuments()) == 2 and d.Name != f.Name
          and len(f.FrameAssembly.Shape.Solids) == 21
          and abs(f.FrameAssembly.Shape.Volume - 12748144.841995) < 1e-5, g.status.text())
    check("UI10-isolation", d.BoardParameters.Width.Value == 600.0 and len(d.FrameAssembly.Shape.Solids) == 15
          and record["saved"] == sha("Rebuilt.FCStd"))
    check("UI11-moved-braces", g.table.item(4, 3).text() == "0" and g.table.item(4, 4).text() == "0"
          and g.table.item(6, 2).text() == "21")
    g.reset()
    check("UI12-reset", g.values() == defaults)
    g.read_active()
    check("UI13-read", g.values() == edited)
    g.controls["BraceLegLength"].setValue(80)
    g.create.click()
    check("UI14-failed-build-cleanup", len(App.listDocuments()) == 2 and App.ActiveDocument.Name == f.Name
          and g.status.text().startswith("Build failed"), g.status.text())

    App.closeDocument(d.Name)
    d = App.openDocument(str(ROOT / "Rebuilt.FCStd"))
    d.BoardParameters.Length = 960
    d.recompute()
    check("UI15-reopen-parametric", abs(d.FrameAssembly.Shape.BoundBox.XLength - 960) < 1e-6
          and len(d.FrameAssembly.Shape.Solids) == 15 and not any("Invalid" in o.State for o in d.Objects))
    check("UI16-visible", d.FrameAssembly.Visibility and all(o.Visibility for o in d.FrameAssembly.Group)
          and not any(o.Visibility for o in d.Objects if o.TypeId == "PartDesign::Body"))
    Gui.updateGui()
    g.close()
    check("UI17-close", not g.isVisible() and len(App.listDocuments()) == 2)
    cam = Gui.getDocument(d.Name).activeView().getCamera()
    focal = float(re.search(r"focalDistance\s+([0-9.e+-]+)", cam).group(1))
    check("UI18-complete-camera", focal > 900, cam)
    g.reset()
    g.controls["PlywoodThickness"].setValue(0)
    check("UI19-zero-ply", not g.create.isEnabled() and "positive thickness" in g.status.text())
    g.reset()
    g.controls["FrameHeight"].setValue(47)
    check("UI20-shallow-frame", not g.create.isEnabled() and "four ply" in g.status.text())
    g.reset()
    d.BoardParameters.Length = 960.0004
    g.read_active()
    check("UI21-precision", g.values() == defaults and "precision" in g.status.text())
    blank = App.newDocument("Unrelated")
    g.read_active()
    check("UI22-foreign-document", g.values() == defaults and "no V17 control" in g.status.text())
    for doc in (blank, f, d):
        App.closeDocument(doc.Name)
    g.read_active()
    check("UI23-no-document", g.values() == defaults and "Open a V17" in g.status.text())


def original_open(g):
    base = App.ActiveDocument
    check("OPEN01-original", len(App.listDocuments()) == 1 and len(base.Objects) == 269
          and len(base.FrameAssembly.Shape.Solids) == 15)
    defaults = g.values()
    g.controls["Length"].setValue(950)
    g.read_active()
    check("OPEN02-read-original", defaults == g.values())
    g.controls["PassThroughEnabled"].setCurrentIndex(0)
    g.create.click()
    new = App.ActiveDocument
    check("OPEN03-compare-passages", new.Name != base.Name and g.table.item(6, 3).text() == "11"
          and g.table.item(4, 3).text() == "0"
          and abs(new.FrameAssembly.Shape.Volume - 10044463.682324) < 1e-5, g.status.text())
    check("OPEN04-original-unchanged", base.CornerBraceParameters.PassThroughEnabled and len(base.Objects) == 269
          and abs(base.FrameAssembly.Shape.Volume - 9962986.562324) < 1e-5)
    g.reset()
    g.controls["PlywoodThickness"].setValue(9)
    g.create.click()
    partial = App.ActiveDocument
    check("OPEN05-measured-ply", partial.Name not in (base.Name, new.Name)
          and partial.BoardParameters.PlywoodThickness.Value == 9 and len(partial.FrameAssembly.Shape.Solids) == 15
          and abs(partial.FrameAssembly.Shape.Volume - 7539768.096634) < 1e-5, g.status.text())
    g.reset()
    g.controls["UpperBracesEnabled"].setCurrentIndex(1)
    g.create.click()
    up = App.ActiveDocument
    check("OPEN06-upper-braces", len(up.FrameAssembly.Shape.Solids) == 19
          and abs(up.FrameAssembly.Shape.Volume - 10421509.442324) < 1e-5, g.status.text())
    check("OPEN07-hash", sha("Original.FCStd") == "603a4668cd4173362226b188256ab033520242fe4bcdd12ac2a8eb46f8d6eed0")


def run():
    isolated_launch()
    try:
        dialog = Gui.getMainWindow()._v17BoardDialog
        Gui.updateGui()
        suite = standalone if REPORT == "uitest.json" else original_open
        suite(dialog)
        lines, seen = Gui.getMainWindow()._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / REPORT).write_text(json.dumps(record, indent=2))
    except BaseException:  # noqa: BLE001 - record every test termination and fail the isolated process
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    # This isolated process has unsaved test boards. Suppress save prompts.
    os._exit(0)


QtCore.QTimer.singleShot(500, run)
