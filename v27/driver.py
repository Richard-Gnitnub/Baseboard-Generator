"""Private V27 comparison session. Run only through v27/verify.py."""

import hashlib
import json
import os
import sys
import traceback
from pathlib import Path


def isolated_launch():
    work = Path(os.environ["V17_GUI_ROOT"]).resolve(strict=True)
    files = ("Original.FCStd", "Measure.FCMacro", "Baseboard_V17.FCMacro", "Driver.FCMacro")
    if (
        not work.name.startswith("v27-gui-")
        or work != Path.cwd()
        or Path.home() != work / "profile"
        or Path(__file__) != work / "Driver.FCMacro"
        or os.environ["V17_GUI_PID"] != str(os.getpid())
        or not Path("/.flatpak-info").is_file()
        or sys.argv[1:] != [str(work / name) for name in files]
    ):
        raise RuntimeError("V27 tests require the isolated launcher")
    return work


ROOT = isolated_launch()

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


record = {
    "macro": sha("Baseboard_V17.FCMacro"),  # Scratch slot for V27 inside the protected launcher.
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


def guard_session(g):
    api = g.generate.__func__.__globals__
    defaults = g.values()

    def rejects(fn, *args):
        try:
            api[fn](*args)
        except ValueError:
            return
        raise AssertionError("Expected rejection in " + fn + " for " + str(args))

    def invalid(fn, **updates):
        rejects(fn, dict(defaults, **updates))

    for key, value in (
        ("CrossMemberCount", 1),
        ("UpperBraceMode", "Other"),
        ("PlywoodThickness", 0),
        ("Length", 200),
        ("FrameHeight", 25),
        ("LongitudinalCount", 100),
    ):
        invalid("dimensions", **{key: value})
    for key, value in (
        ("PilotDiameter", 3),
        ("PilotDepth", 12),
        ("BraceLegLength", 112),
        ("PassageExtraClearance", 50),
    ):
        invalid("pilot_inputs", **{key: value})
    for key, value in (
        ("HeadDiameter", 9),
        ("ScrewLength", 12),
        ("CornerStation", 1),
        ("Width", 424),
        ("GridStation", 10),
    ):
        invalid("screw_inputs", **{key: value})
    for fields in (
        dict(PassThroughEnabled=False),
        dict(UpperBraceMode="Solid", BraceLegLength=130),
        dict(FrameHeight=112),
        dict(CrossMemberInset=75),
    ):
        invalid("fit_inputs", **fields)
    for fields in (dict(BandWidth=0), dict(CrossMemberCount=20), dict(BraceLegLength=148), dict(ScrewLength=80)):
        invalid("former_inputs", UpperBraceMode="Former", **fields)
    for fields in (
        dict(DiamondWidth=100),
        dict(MinimumGap=3),
        dict(CrossMemberInset=60),
        dict(BraceLegLength=270),
    ):
        invalid("diamond_layout", **fields)
    for fields in (dict(LongitudinalCount=4), dict(LongitudinalCount=2, CrossMemberCount=2)):
        p = dict(defaults, **fields)
        rejects("require_diamonds", p, api["diamond_layout"](p))
    rejects("read_values", None)
    invalid("clearance_gaps", Setback=50)
    check("validation", g.values() == defaults)
    # The stock finger pitch alone is insufficient. Exercise both sides of
    # the seat limits without the independent plate spacing constraint.
    former = dict(defaults, UpperBraceMode="Former", Enabled=False, CrossMemberInset=90)
    for name, fields, fix, message in (
        ("lap-corner", dict(LongitudinalInset=90, BraceLegLength=170), dict(BraceLegLength=167), "first lap"),
        ("dense-cross", dict(CrossMemberCount=18), dict(BandWidth=26), "inner member"),
        ("dense-long", dict(LongitudinalInset=90, LongitudinalCount=11), dict(BandWidth=27), "inner member"),
    ):
        bad = dict(former, **fields)
        try:
            api["former_inputs"](bad)
        except ValueError as exc:
            check(name, message in str(exc), str(exc))
        else:
            raise AssertionError("Accepted " + name)
        api["former_inputs"](dict(bad, **fix))
    # Real failed build must leave the source active and the next build possible.
    source = App.ActiveDocument
    g.controls["PassageExtraClearance"].setValue(34)
    g.generate()
    check(
        "failed-cleanup",
        App.ActiveDocument == source and len(App.listDocuments()) == 1 and "Build failed" in g.status.text(),
        g.status.text(),
    )
    g.reset()
    g.controls["Enabled"].setChecked(False)
    g.controls["UpperBraceMode"].setCurrentText("Off")
    g.create.click()
    board = App.ActiveDocument
    check(
        "plain",
        board != source
        and g.tabs.currentIndex() == 1
        and len(board.ReinforcedAssembly.Shape.Solids) == 23
        and board.PlywoodScrewParameters.ScrewCount == 56
        and not board.FormerParameters.Installed,
        g.status.text(),
    )
    g.read_active()
    check("plain-read", g.values() == dict(defaults, Enabled=False, UpperBraceMode="Off"))
    # All mutations apply to this disposable board only.
    opts = board.CornerBraceParameters
    opts.setExpression("UpperBracesEnabled", None)
    rejects("upper_mode", board)
    opts.setExpression("UpperBracesEnabled", api["ENABLED"])
    board.DiamondParameters.setExpression("Enabled", "0")
    rejects("read_values", board)
    board.DiamondParameters.setExpression("Enabled", None)
    board.DiamondParameters.removeProperty("Enabled")
    rejects("read_values", board)
    board.DiamondParameters.removeProperty("FullHeight")
    rejects("read_values", board)
    check("lost-controls", len(App.listDocuments()) == 2)
    App.closeDocument(board.Name)
    g.reset()
    check("reset", g.values() == defaults and g.create.isEnabled())


def run():
    isolated_launch()
    try:
        window = Gui.getMainWindow()
        Gui.updateGui()
        g = window._v27BoardDialog
        full = json.loads((ROOT / "selection.json").read_text())["full"]
        if full is None:
            guard_session(g)
        else:
            original = App.ActiveDocument
            check(
                "defaults",
                g.values()["UpperBraceMode"] == "Through"
                and not g.controls["BandWidth"].isEnabled()
                and g.values()["BandWidth"] == 20
                and g.values()["FullHeight"]
                and g.create.isEnabled(),
            )
            g.read_active()
            check(
                "legacy",
                g.values()["UpperBraceMode"] == "Off"
                and not g.values()["FullHeight"]
                and g.values()["BandWidth"] == 20,
            )
            g.reset()
            g.controls["UpperBraceMode"].setCurrentText("Former")
            g.controls["FullHeight"].setChecked(full)
            width = g.controls["BandWidth"]
            check(
                "selection",
                width.isEnabled()
                and g.create.isEnabled()
                and "14 finger screws" in g.diamond_summary.text()
                and not g.controls["BraceStation"].isEnabled(),
            )
            for invalid in (0, 94):
                width.setValue(invalid)
                check("reject-width-" + str(invalid), not g.create.isEnabled() and "width" in g.status.text())
            width.setValue(90)
            check("wide-band", g.create.isEnabled() and g.values()["BandWidth"] == 90)
            width.setValue(20)
            settings = g.values()
            g.create.click()
            board = App.ActiveDocument
            check(
                "generate",
                board != original and g.tabs.currentIndex() == 1 and len(App.listDocuments()) == 2,
                g.status.text(),
            )
            check(
                "report",
                g.table.item(g.table.rowCount() - 1, 2).text() == "28"
                and "86 total" in g.detail.text()
                and board.ReinforcedAssembly.GeneratorRevision == "V27",
            )
            check(
                "visible",
                all(
                    board.getObject(k).Visibility
                    for k in LINKS
                    + [
                        "FrameAssembly",
                        "FullAssembly",
                        "ReinforcedAssembly",
                        "Diamonds",
                        "PerimeterFormer",
                        "Crossmembers",
                        "Longitudinals",
                    ]
                )
                and not board.FormerStock.Visibility,
            )
            g.reset()
            g.read_active()
            check("readback", g.values() == settings and g.create.isEnabled(), g.status.text())
            Gui.updateGui()
            board.saveAs(str(ROOT / "Model.FCStd"))
            record["saved"] = sha("Model.FCStd")
            view = Gui.getDocument(board.Name).activeView()
            filename = str(ROOT / "Preview.png")
            view.saveImage(filename, 1600, 1000, "Current")
            image = QtGui.QImage(filename)
            record["preview"] = sha("Preview.png")
            check(
                "preview",
                image.size() == QtCore.QSize(1600, 1000)
                and len({image.pixel(x, y) for x in range(200, 1400, 10) for y in range(100, 900, 10)}) > 5,
            )
            App.closeDocument(board.Name)
            doc = App.openDocument(str(ROOT / "Model.FCStd"))
            doc.recompute()
            doc.recompute()
            g.reset()
            g.read_active()
            check(
                "reopen",
                g.values() == settings
                and doc.PerimeterFormer.Visibility
                and len(doc.ReinforcedAssembly.Shape.Solids) == 28
                and doc.FormerParameters.FingerCount == 14
                and not any({"Invalid", "Touched"} & set(o.State) for o in doc.Objects),
            )
            doc.FormerParameters.setExpression("BandWidth", "20 mm")
            g.reset()
            g.read_active()
            check(
                "reject-bound-width", "BandWidth" in g.status.text() and g.values()["UpperBraceMode"] == "Through"
            )
            check("unchanged", record["saved"] == sha("Model.FCStd") and record["source"] == sha("Original.FCStd"))
        lines, seen = window._v17Coverage
        sys.monitoring.set_events(sys.monitoring.COVERAGE_ID, 0)
        record["coverage"] = {"executable": sorted(lines), "covered": sorted(lines & seen)}
        (ROOT / "uitest.json").write_text(json.dumps(record, indent=2))
    except BaseException:
        (ROOT / "failure.txt").write_text(traceback.format_exc())
        os._exit(1)
    os._exit(0)


QtCore.QTimer.singleShot(500, run)
