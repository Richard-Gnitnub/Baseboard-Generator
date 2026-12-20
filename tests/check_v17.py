#!/usr/bin/env python3
"""Check a default V17 frame saved by the macro against the owner's pinned model.

Linux: python3 check_v17.py Rebuilt.FCStd --source original.FCStd > result.json
Requires installed org.freecad.FreeCAD 26.3 Flatpak. Uses private temporary copies.
This compares the frame, its live dependencies and digital fit. No CAM or physical validation.
"""
import argparse
import collections
import datetime
import hashlib
import itertools
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
import zipfile

FLATPAK = "org.freecad.FreeCAD"
FLATPAK_COMMIT = "9591d64259615bcd0fa7e2f2369b2630d8757963b0ec04e932efce2d02d78ea7"
FREECAD_COMMIT = "bdfd04f951df2520c80ef7229a83e37b1d89d4a2"
SHA = "603a4668cd4173362226b188256ab033520242fe4bcdd12ac2a8eb46f8d6eed0"
EPS = 1e-6  # mm for distances and mm³ for differences in volume
BODIES = ("Body010", "Body011", "Body012", "Body013", "Body", "LowerCornerBrace")
GROUPS = {
    "FrameMasters": (*BODIES[:4], "LowerCornerBrace", "Body",
                     "LongitudinalSeed", "CrossMemberSeed", "EmptyUpperBrace"),
    "FrameDrivers": ("V_Master", "LegAndCollarParameters", "CollarFixingDimensions", "CollarDimensions"),
}
DEFAULT = (15, 438, 9962986.562324, (900, 600, 150))
EDIT = (21, 640, 12748144.841995, (1000, 650, 150))
CHECKS = (
    "01-source", "02-input", "03-toolchain", "04-inventory", "05-saved",
    "06-force", "07-interfaces", "08-parameters", "09-passages", "10-restore",
    "11-reopen", "12-missing", "13-shift", "14-stale", "15-constraints",
    "16-source-unchanged",
)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def gate(source, candidate):
    """Check both XML documents against the source before native deserialization."""
    def bundle(file):
        with zipfile.ZipFile(file) as z:
            names = set(z.namelist())
            require(len(names) == len(z.namelist()), "duplicate archive entry")
            docs = [ElementTree.fromstring(z.read(name)) for name in ("Document.xml", "GuiDocument.xml")]
            for doc in docs:
                require(all(not o.get("file") for o in doc.iter("XLink")), "external document link")
                for node in doc.iter():
                    entry = node.get("file")
                    if entry:
                        require(entry in names and "/" not in entry and "\\" not in entry,
                                "missing or nonlocal resource")
            return docs

    def objects(doc, path):
        entries = doc.findall(path)
        result = {o.get("name"): o for o in entries}
        require(len(result) == len(entries) and None not in result, f"ambiguous {path}")
        return result

    def signature(obj):
        schema = sorted((p.get("name"), p.get("type")) for p in obj.findall("Properties/Property"))
        code = sorted((x.tag, tuple(sorted(x.attrib.items())), (x.text or "").strip())
                      for x in obj.iter() if x.tag in ("Python", "Expression", "Extension"))
        return schema, code

    a, ga = bundle(source)
    b, gb = bundle(candidate)
    deps = {e.get("Name"): {n.get("Name") for n in e} for e in a.findall("Objects/ObjectDeps")}
    expected = {"FrameAssembly", "AssemblyDimensions", "Body", "LowerCornerBrace"}
    while True:
        expanded = expected.union(*(deps[k] for k in expected))
        if expected == expanded:
            break
        expected = expanded
    require(len(expected) == 145, "reference frame inventory")
    names = expected.union(GROUPS)
    original = objects(a, "Objects/Object")
    declared = objects(b, "Objects/Object")
    require(declared.keys() == names, "unexpected or missing object declaration")
    for n, obj in declared.items():
        ref = original["Parts" if n in GROUPS else n]
        require((obj.get("type"), obj.get("ViewType")) == (ref.get("type"), ref.get("ViewType")),
                f"unexpected type {n}")
    for src, dst, path in ((a, b, "ObjectData/Object"), (ga, gb, "ViewProviderData/ViewProvider")):
        reference, generated = objects(src, path), objects(dst, path)
        require(generated.keys() == names, f"missing or extra {path}")
        seen = 0
        for n, obj in generated.items():
            pattern = signature(reference["Parts" if n in GROUPS else n])
            require(signature(obj) == pattern, f"changed property schema, expression or proxy in {n}")
            seen += len(pattern[1])
        require(seen == len(signature(dst)[1]), "unexpected expression, proxy or extension")


def frame_objects(doc):
    roots = (doc.FrameAssembly, doc.AssemblyDimensions, doc.Body, doc.LowerCornerBrace)
    return set(roots).union(*(set(r.OutListRecursive) for r in roots))


def inventory(a, b):
    ref = {x.Name: x.TypeId for x in frame_objects(a)}
    got = {x.Name: x.TypeId for x in b.Objects if x.TypeId != "App::DocumentObjectGroup"}
    require(len(ref) == 145 and got == ref, f"unexpected inventory {sorted(set(ref.items()) ^ set(got.items()))}")
    for group, expected in GROUPS.items():
        require(tuple(x.Name for x in b.getObject(group).Group) == expected, f"group {group}")
    for n in sorted(ref):
        x, y = a.getObject(n), b.getObject(n)
        require(sorted(i.Name for i in x.OutList) == sorted(i.Name for i in y.OutList), f"dependency {n}")
        require(sorted(x.ExpressionEngine) == sorted(y.ExpressionEngine), f"expression {n}")
        require(x.Visibility == y.Visibility, f"visibility {n}")
        if hasattr(x, "Placement"):
            require(all(abs(i-j) <= EPS for i, j in zip(x.Placement.toMatrix().A, y.Placement.toMatrix().A)),
                    f"placement {n}")
        if n in BODIES:
            require(x.Tip.Name == y.Tip.Name and
                    [i.Name for i in x.Group] == [i.Name for i in y.Group], f"feature tree {n}")
    expressions = sum(len(b.getObject(n).ExpressionEngine) for n in ref)
    require(expressions == 256, "expression count")
    return {"objects": len(got), "expressions": expressions, "types": dict(collections.Counter(ref.values()))}


def rounded(x):
    return round(x, 7)


def sketch(s):
    def geometry(g):
        if g.TypeId == "Part::GeomLineSegment":
            data = (*g.StartPoint, *g.EndPoint)
        elif g.TypeId == "Part::GeomPoint":
            data = (g.X, g.Y, g.Z)
        else:
            require(g.TypeId == "Part::GeomCircle", f"geometry {g.TypeId}")
            data = (*g.Location, *g.Axis, g.Radius)
        return g.TypeId, tuple(map(rounded, data))
    return (
        [(geometry(g), s.getConstruction(i)) for i, g in enumerate(s.Geometry)],
        [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Third, c.ThirdPos,
          c.Driving, c.IsActive, c.InVirtualSpace, c.Name, rounded(c.Value)) for c in s.Constraints],
        [(o.Name, tuple(names)) for o, names in s.AttachmentSupport],
        [(o.Name, tuple(names)) for o, names in s.ExternalGeometry],
        s.MapMode, tuple(map(rounded, s.Placement.toMatrix().A)), sorted(s.ExpressionEngine)
    )


def native(a, b):
    for doc in (a, b):
        bad = [o.Name for o in doc.Objects if {"Invalid", "Touched"} & set(o.State)]
        require(not bad, f"invalid or stale objects {bad}")
        for o in frame_objects(doc):
            if hasattr(o, "Shape") and o.Name != "EmptyUpperBrace":
                require(not o.Shape.isNull() and o.Shape.isValid(), f"invalid shape {o.Name}")
    counts = [0, 0, 0, 0]
    for x in sorted(frame_objects(a), key=lambda obj: obj.Name):
        y = b.getObject(x.Name)
        if x.TypeId == "Sketcher::SketchObject":
            require(x.FullyConstrained and y.FullyConstrained and sketch(x) == sketch(y), f"sketch {x.Name}")
            counts[0] += 1
            counts[1] += x.GeometryCount
            counts[2] += x.ConstraintCount
        elif x.TypeId == "App::VarSet":
            counts[3] += 1
            require(set(x.PropertiesList) == set(y.PropertiesList), f"properties {x.Name}")
            for p in set(x.PropertiesList) - {"Visibility", "ExpressionEngine", "Label", "Label2"}:
                u, v = getattr(x, p), getattr(y, p)
                require(x.getTypeIdOfProperty(p) == y.getTypeIdOfProperty(p) and
                        (u == v if isinstance(u, (str, bool, int)) else abs(float(u)-float(v)) <= EPS),
                        f"variable {x.Name}.{p}")
    require(counts == [26, 141, 373, 7], f"native counts {counts}")
    return dict(zip(("sketches", "elements", "constraints", "varsets"), counts))


def bounds(s):
    bb = s.BoundBox
    return (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)


def frame(a, b, expected):
    count, faces, volume, size = expected
    ar, br = a.FrameAssembly, b.FrameAssembly
    require([x.Name for x in ar.Group] == [x.Name for x in br.Group], "frame members")
    for doc in (a, b):
        s = doc.FrameAssembly.Shape
        require(s.isValid() and len(s.Solids) == count == doc.AssemblyDimensions.PlywoodPartCount
                and len(s.Faces) == faces and math.isclose(s.Volume, volume, rel_tol=0, abs_tol=EPS),
                f"frame totals {doc.Name}: {len(s.Solids)} solids, {len(s.Faces)} faces, {s.Volume} mm3")
        wanted = tuple(sign * x / 2 for sign in (-1, 1) for x in size[:2])
        require(all(abs(x-y) <= EPS for x, y in zip(bounds(s), (*wanted[:2], 0, *wanted[2:], size[2]))),
                f"assembly bounds {doc.Name} {bounds(s)}")
    deltas = []
    def compare(x, y, name):
        require(all(abs(i-j) <= EPS for i, j in zip(bounds(x), bounds(y))), f"part bounds {name}")
        require(abs(x.Volume-y.Volume) <= EPS and x.Volume > EPS, f"solid volume {name}")
        require(len(x.Faces) == len(y.Faces) and len(x.Edges) == len(y.Edges), f"topology {name}")
        diff = abs(x.Volume + y.Volume - 2*x.common(y).Volume)
        require(diff <= EPS, f"symmetric difference {name} {diff} mm3")
        deltas.append(diff)
    for i, (x, y) in enumerate(zip(ar.Shape.Solids, br.Shape.Solids)):
        compare(x, y, f"solid {i+1}")
    for name in BODIES:
        compare(a.getObject(name).Shape, b.getObject(name).Shape, name)
    return {"solids": count, "masters": len(BODIES), "faces": faces, "volume_mm3": br.Shape.Volume,
            "bounds_mm": bounds(br.Shape), "max_symmetric_difference_mm3": max(deltas)}


def contacts(doc):
    parts = doc.FrameAssembly.Shape.Solids
    touch = []
    for (i, x), (j, y) in itertools.combinations(enumerate(parts, 1), 2):
        # Ignore pairs separated by more than EPS on at least one axis.
        box = x.BoundBox
        box.enlarge(EPS)
        if box.intersect(y.BoundBox):
            require(abs(x.common(y).Volume) <= EPS, f"overlap {i} {j}")
            if x.distToShape(y)[0] <= EPS:
                touch.append((i, j))
    return touch


def interfaces(a, b, check_default=True):
    expected = contacts(a)
    actual = contacts(b)
    require(expected == actual and (not check_default or len(actual) == 46), "changed frame contacts")
    return {"pairs": math.comb(len(b.FrameAssembly.Shape.Solids), 2), "contacts": len(actual), "clashes": 0}


def force(d):
    for obj in d.Objects:
        obj.touch()
    d.recompute()


def adjust(doc, edited):
    p, c = doc.BoardParameters, doc.CornerBraceParameters
    p.Length, p.Width, p.LongitudinalCount, p.CrossMemberCount = (1000, 650, 4, 5) if edited else (900, 600, 3, 4)
    c.UpperBracesEnabled = edited
    c.PassThroughEnabled = True
    doc.recompute()


def reject(fn, reason):
    try:
        fn()
    except ValueError as e:
        require(str(e).startswith(reason), f"unexpected rejection {e}")
        return {"rejected": str(e)}
    raise ValueError(f"accepted damage {reason}")


def worker():
    import FreeCAD as App
    import Part
    def mark(i, evidence):
        print(json.dumps([CHECKS[i-1], evidence]), flush=True)
    v = App.Version()
    require(v[:4] == ["26", "3", "0", "49480 (Git)"] and v[-1] == FREECAD_COMMIT
            and Part.OCC_VERSION == "8.0.2",
            f"unreviewed toolchain {v} {Part.OCC_VERSION}")
    mark(3, {"freecad": v, "occt": Part.OCC_VERSION, "flatpak": FLATPAK_COMMIT})
    def load(name):
        return App.openDocument(str(Path(name).resolve()))
    a, b = load("Oracle.FCStd"), load("Rebuilt.FCStd")
    def test(expected):
        inventory(a, b)
        return {**native(a, b), **frame(a, b, expected)}
    mark(4, inventory(a, b))
    mark(5, test(DEFAULT))
    for doc in (a, b):
        force(doc)
    mark(6, test(DEFAULT))
    mark(7, interfaces(a, b))
    for doc in (a, b):
        adjust(doc, True)
    mark(8, {**test(EDIT), "interfaces": interfaces(a, b, check_default=False)})
    for doc in (a, b):
        adjust(doc, False)
        doc.CornerBraceParameters.PassThroughEnabled = False
        doc.recompute()
    mark(9, {**test((15, 430, 10044463.682324, (900, 600, 150))),
             "interfaces": interfaces(a, b, check_default=False)})
    for doc in (a, b):
        doc.CornerBraceParameters.PassThroughEnabled = True
        doc.recompute()
    mark(10, test(DEFAULT))
    b.saveAs(str(Path("RoundTrip.FCStd").resolve()))
    App.closeDocument(b.Name)
    b = load("RoundTrip.FCStd")
    force(b)
    mark(11, {**test(DEFAULT), "interfaces": interfaces(a, b)})
    b.FrameAssembly.removeObject(b.LowerBraceSW)
    b.recompute()
    mark(12, reject(lambda: frame(a, b, DEFAULT), "frame members"))
    App.closeDocument(b.Name)
    b = load("Rebuilt.FCStd")
    b.SideSouth.setExpression(".Placement.Base.y", None)
    p = b.SideSouth.Placement
    p.Base = p.Base + App.Vector(0, 0.5, 0)
    b.SideSouth.Placement = p
    b.recompute()
    mark(13, reject(lambda: frame(a, b, DEFAULT), "part bounds"))
    App.closeDocument(b.Name)
    b = load("Rebuilt.FCStd")
    b.Array.setExpression("NumberY", None)
    b.BoardParameters.LongitudinalCount = 4
    b.recompute()
    a.BoardParameters.LongitudinalCount = 4
    a.recompute()
    changed = a.FrameAssembly.Shape
    stale = (16, len(changed.Faces), changed.Volume, (900, 600, 150))
    mark(14, reject(lambda: frame(a, b, stale), "frame totals Rebuilt"))
    App.closeDocument(b.Name)
    b = load("Rebuilt.FCStd")
    adjust(a, False)
    b.Sketch041.delConstraint(0)
    b.recompute()
    mark(15, reject(lambda: native(a, b), "sketch Sketch041"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    result = {k: {"status": "NOT RUN"} for k in CHECKS}
    report = {"checks": result, "validator_sha256": sha(__file__),
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "physical": "NOT RUN", "CAM": "NOT RUN"}
    def passed(name, detail):
        require(name == next(k for k in result if result[k]["status"] == "NOT RUN"), f"unexpected ID {name}")
        result[name] = {"status": "PASS", "evidence": detail}
        print("PASS", name, file=sys.stderr)
    try:
        with tempfile.TemporaryDirectory(prefix="v17-check-") as tmp:
            base = Path(tmp)
            oracle, model = base/"Oracle.FCStd", base/"Rebuilt.FCStd"
            shutil.copyfile(args.source, oracle)
            require(sha(oracle) == SHA, "wrong reference SHA-256")
            passed(CHECKS[0], SHA)
            shutil.copyfile(args.candidate, model)
            gate(oracle, model)
            model_sha = sha(model)
            passed(CHECKS[1], model_sha)
            shutil.copyfile(__file__, base/"check.py")
            require(sha(base/"check.py") == report["validator_sha256"], "validator changed")
            current = subprocess.check_output(["flatpak", "info", "--show-commit", FLATPAK], text=True).strip()
            require(current == FLATPAK_COMMIT, f"unreviewed FreeCAD Flatpak {current}")
            command = [
                "flatpak", "run", "--nofilesystem=host:reset", "--unshare=network", "--nosocket=x11",
                "--filesystem="+tmp, "--command=sh", FLATPAK, "-c",
                'set -eu; cd "$1"; export PYTHONNOUSERSITE=1 PYTHONPATH=/app/freecad/lib:/app/freecad/Mod/Draft '
                'LD_LIBRARY_PATH=/app/freecad/lib:/app/lib HOME="$1" XDG_CACHE_HOME="$1/cache" '
                'XDG_CONFIG_HOME="$1/config" XDG_DATA_HOME="$1/data" FREECAD_USER_HOME="$1" '
                'QT_QPA_PLATFORM=offscreen; exec python3 -B -c "import check; check.worker()"', "-", tmp]
            with (base/"log").open("w+") as log:
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log, text=True)
                for line in process.stdout:
                    if line.startswith('["'):
                        passed(*json.loads(line))
                code = process.wait()
                log.seek(0)
                require(code == 0, f"worker exit {code}: {log.read()[-1200:]}")
            require(sha(oracle) == sha(args.source) == SHA and sha(model) == sha(args.candidate) == model_sha,
                    "source or candidate changed during verification")
            require(sha(__file__) == sha(base/"check.py") == report["validator_sha256"], "validator changed")
            passed(CHECKS[15], {"source": SHA, "candidate": model_sha})
    except Exception as e:
        failed = next((n for n in CHECKS if result[n]["status"] == "NOT RUN"), "runner")
        result[failed] = {"status": "BLOCKED" if failed in (CHECKS[0], CHECKS[2]) else "FAIL", "error": str(e)}
        print(result[failed]["status"], failed, str(e), file=sys.stderr)
    ok = all(c["status"] == "PASS" for c in result.values()) and tuple(result) == CHECKS
    report["status"] = "PASS" if ok else "BLOCKED" if any(c["status"] == "BLOCKED" for c in result.values()) else "FAIL"
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
