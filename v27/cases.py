"""Independent tests on private copies of the V27 GUI outputs."""

import FreeCAD as App
import Part
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from native27 import V, check_former, check_panel, inspect_board, require

results = {}


def record(name, value):
    require(value and name not in results, "missing or repeated test")
    results[name] = value
    print("PASS", name, flush=True)


def rejected(name, reason, check):
    try:
        check()
    except ValueError as exc:
        require(str(exc) == reason, f"{name} unexpected rejection {exc}")
        record(name, reason)
    else:
        raise AssertionError("Accepted damaged assembly " + name)


def damage(doc):
    xs, ys = [-338, -338 / 3, 338 / 3, 338], [-188, 0, 188]
    ring, panel = doc.PerimeterFormer.Shape, doc.SideSouth.Shape

    def verify(shape):
        check_former(shape, xs, ys, 150, 20)

    # Mutate copied geometry. Never save these edits into an input file.
    rejected("missing-ring", "missing or split former", lambda: verify(None))
    tab = Part.makeBox(37.5, 12, 12, V(-356.75, -300, 138))
    rejected("missing-finger", "side finger", lambda: verify(ring.cut(tab)))
    shifted = ring.copy()
    shifted.translate(V(1, 0, 0))
    rejected("shifted-ring", "former envelope", lambda: verify(shifted))
    plug = Part.makeCylinder(4.5, 12, V(-338, -294, 138))
    rejected("missing-bore", "screw count former", lambda: verify(ring.fuse(plug).removeSplitter()))
    oversize = Part.makeCylinder(2.5, 12, V(-338, -294, 138))
    rejected("enlarged-bore", "screw count former", lambda: verify(ring.cut(oversize)))
    pilot = Part.makeCylinder(1, 9, V(-375, -268, 138))
    rejected("deep-pilot", "pilot geometry former", lambda: verify(ring.cut(pilot).removeSplitter()))
    wrong = Part.makeBox(37.5, 12, 12, V(363 - 18.75, -300, 138))

    def wall(shape):
        return check_panel(shape, "SideSouth", xs, 150, detailed=False)

    rejected("missing-seat", "panel seat count SideSouth", lambda: wall(panel.fuse(tab).removeSplitter()))
    rejected("old-seat", "panel seat SideSouth", lambda: wall(panel.cut(wrong).removeSplitter()))
    corner = Part.makeBox(10, 10, 12, V(-368, -218, 138))
    rejected("corner-cut", "corner diagonal", lambda: verify(ring.cut(corner)))
    for name in ("PerimeterFormer", "SideSouth"):
        obj = doc.getObject(name)
        expression = dict(obj.ExpressionEngine)["LinkedObject"]
        prior = obj.LinkedObject
        obj.setExpression("LinkedObject", None)
        obj.LinkedObject = doc.EmptyUpperBrace
        settle(doc)
        rejected("disconnected-" + name, "missing " + name, lambda: inspect_board(doc, detailed=False))
        obj.LinkedObject = prior
        obj.setExpression("LinkedObject", expression)
        settle(doc)


def settle(doc, force=False):
    if force:
        for obj in doc.Objects:
            obj.touch()
    doc.recompute()
    doc.recompute()
    faults = [o.Name for o in doc.Objects if {"Invalid", "Touched"} & set(o.State)]
    require(not faults, "failed to settle " + str(faults))


def open_model(path):
    with ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "duplicate resource")
        xml = ElementTree.fromstring(z.read("Document.xml"))
        require(not any(link.get("file") for link in xml.iter("XLink")), "external model link")
    doc = App.openDocument(str(path.resolve()))
    settle(doc)
    return doc


def legacy(doc):
    for mode, solids, screws in (("Through", 35, 96), ("Off", 31, 88), ("Solid", 35, 96)):
        doc.CornerBraceParameters.UpperBraceMode = mode
        settle(doc)
        assembly = doc.ReinforcedAssembly.Shape
        require(
            doc.PerimeterFormer.LinkedObject == doc.EmptyUpperBrace
            and not doc.FormerParameters.Installed
            and not doc.FormerParameters.FingerCount
            and doc.SideNorth.LinkedObject == doc.Body013
            and doc.EndEast.LinkedObject == doc.Body012
            and len(assembly.Solids) == solids
            and doc.DiamondParameters.TotalScrews == screws
            and len([f for f in assembly.Faces if f.Surface.TypeId == "Part::GeomCone"]) == screws
            and doc.CornerBraceParameters.LowerBraceCount == 4
            and doc.CornerBraceParameters.UpperBraceCount == (0 if mode == "Off" else 4)
            and assembly.isValid(),
            "legacy " + mode,
        )
        record("mode-" + mode, [solids, screws])
    doc.CornerBraceParameters.UpperBraceMode = "Former"
    settle(doc)
    record("restored", inspect_board(doc, detailed=False))


def corner_limits(doc):
    """Exercise direct edits with plate pitch restrictions out of the way."""
    board, former = doc.BoardParameters, doc.FormerParameters
    doc.DiamondParameters.Enabled = False
    # First the corner rebate reaches the first lap. The two dense layouts
    # instead place a second member inside the triangle outside the band.
    for name, leg, cross, long, nx, ny, expected in (
        ("lap-corner", 170, 90, 90, 4, 3, "FAIL - corner reaches lap"),
        ("dense-cross", 150, 90, 100, 18, 3, "FAIL - corner reaches inner member"),
        ("dense-long", 150, 100, 90, 4, 11, "FAIL - corner reaches inner member"),
    ):
        board.BraceLegLength = leg
        board.CrossMemberInset, board.LongitudinalInset = cross, long
        board.CrossMemberCount, board.LongitudinalCount = nx, ny
        settle(doc)
        require(
            former.GeometryStatus == expected
            and former.Installed == former.ScrewCount == former.FingerCount == 0
            and doc.PerimeterFormer.LinkedObject == doc.EmptyUpperBrace
            and doc.DiamondParameters.DiamondCount == 0,
            f"{name} failed to suppress former ({former.GeometryStatus})",
        )
        record(name, former.GeometryStatus)
    board.BraceLegLength = 150
    board.CrossMemberInset = board.LongitudinalInset = 100
    board.CrossMemberCount, board.LongitudinalCount = 4, 3
    doc.DiamondParameters.Enabled = True
    settle(doc)
    inspect_board(doc, detailed=False)


def run():
    require(
        App.Version()[:4] == ["26", "3", "0", "49480 (Git)"]
        and App.Version()[-1] == "bdfd04f951df2520c80ef7229a83e37b1d89d4a2"
        and Part.OCC_VERSION == "8.0.2",
        "unreviewed native toolchain",
    )
    paths = [Path(n + ".FCStd") for n in ("Full", "Lower")]

    def hashes():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

    before = hashes()
    lower = open_model(paths[1])
    record("lower", inspect_board(lower, full=False))
    settle(lower, True)
    record("lower-recomputed", inspect_board(lower, full=False, detailed=False))
    App.closeDocument(lower.Name)
    doc = open_model(paths[0])
    record("full", inspect_board(doc))
    settle(doc, True)
    record("full-recomputed", inspect_board(doc, detailed=False))
    damage(doc)
    legacy(doc)
    corner_limits(doc)
    for w in (75, 90):
        doc.FormerParameters.BandWidth = w
        settle(doc)
        record("width-" + str(w), inspect_board(doc, band=w, detailed=False))
    doc.FormerParameters.BandWidth = 94
    settle(doc)
    require(
        not doc.FormerParameters.Installed
        and doc.FormerParameters.GeometryStatus.startswith("FAIL")
        and doc.PerimeterFormer.LinkedObject == doc.EmptyUpperBrace
        and doc.DiamondParameters.TotalScrews == 72,
        "invalid band still installed",
    )
    record("blocked-width", doc.FormerParameters.GeometryStatus)
    doc.FormerParameters.BandWidth = 20
    doc.BoardParameters.CrossMemberCount = 5
    settle(doc)
    record("more-members", inspect_board(doc, nx=5, detailed=False))
    doc.BoardParameters.CrossMemberInset = 105
    doc.BoardParameters.LongitudinalInset = 106
    doc.BoardParameters.FrameHeight = 155
    settle(doc)
    changed = dict(nx=5, height=155, cross=105, longitudinal=106)
    record("changed-insets", inspect_board(doc, **changed))
    doc.DiamondParameters.Enabled = False
    settle(doc)
    record("without-plates", inspect_board(doc, plates=False, detailed=False, **changed))
    path = Path("Edited.FCStd")
    doc.saveAs(str(path.resolve()))
    App.closeDocument(doc.Name)
    doc = open_model(path)
    settle(doc, True)
    record("edited-reopen", inspect_board(doc, plates=False, detailed=False, **changed))
    doc.BoardParameters.CrossMemberCount = 4
    doc.BoardParameters.CrossMemberInset = doc.BoardParameters.LongitudinalInset = 100
    doc.BoardParameters.FrameHeight = 150
    doc.DiamondParameters.Enabled = True
    doc.DiamondParameters.FullHeight = False
    settle(doc)
    record("switch-low", inspect_board(doc, full=False, detailed=False))
    doc.DiamondParameters.FullHeight = True
    settle(doc)
    record("restore-full", inspect_board(doc, detailed=False))
    App.closeDocument(doc.Name)
    require(before == hashes(), "changed GUI output")
    Path("native.json").write_text(
        json.dumps(
            dict(status="PASS", checks=results, source=before, freecad=App.Version(), occ=Part.OCC_VERSION),
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    run()
