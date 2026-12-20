"""Verify the upper collar seats at an exact commit. Run only after the protected base preflight."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
# Reuse the V20 snapshot verifier and its pinned V17 contract without modifying either.
v20 = runpy.run_path(str(ROOT / "v20/verify.py"))
from verify import run, capture, dump, utc
from contract import sha, strict_json, require, inspect_package
sys.path.append(str(ROOT / "v21"))

BASELINE = "cb01b6177fd5c9f86975d1271e2080b249b24d58"
MACRO = "macro/Baseboard_V21.FCMacro"
INPUTS = (MACRO, "v21/contract21.py", "v21/defects21.py", "v21/gui/driver.py",
          "v21/native.py", "v21/run_gui.py", "v21/verify.py")
APP = "org.freecad.FreeCAD"


def snapshot(base, head):
    revision = v20["snapshot"](base, head)
    run("git", "merge-base", "--is-ancestor", BASELINE, base)
    if base != BASELINE:
        run("git", "diff", "--quiet", base, "HEAD", "--", MACRO, "v21")
    tracked = capture("git", "ls-tree", "-r", "--name-only", "HEAD", "--", MACRO, "v21")
    require(tracked.splitlines() == sorted(INPUTS), "unexpected V21 inputs")
    for path in INPUTS:
        entry = capture("git", "ls-tree", "HEAD", "--", path)
        require(entry.startswith("100644 blob ") and
                capture("git", "hash-object", "--no-filters", path) == entry.split()[2], "dirty input " + path)
        revision["files"][path] = sha(Path(path).read_bytes())
    return revision


def native(source, model, out):
    with tempfile.TemporaryDirectory(prefix="v21-native-") as temp:
        work = Path(temp)
        for path, name in ((source, "Original.FCStd"), (model, "Rebuilt.FCStd"),
                           ("v18/native.py", "v18_native.py"), ("v19/native.py", "v19_native.py"),
                           ("v21/native.py", "native.py")):
            shutil.copyfile(path, work / name)
        command = [
            "flatpak", "run", "--sandbox", "--filesystem="+temp, "--command=sh", APP, "-c",
            'set -eu; cd "$1"; export PYTHONNOUSERSITE=1 PYTHONPATH=/app/freecad/lib:/app/freecad/Mod/Draft '
            'LD_LIBRARY_PATH=/app/freecad/lib:/app/lib HOME="$1" XDG_CACHE_HOME="$1/cache" '
            'XDG_CONFIG_HOME="$1/config" XDG_DATA_HOME="$1/data" FREECAD_USER_HOME="$1" '
            'QT_QPA_PLATFORM=offscreen; exec python3 -B native.py', "-", temp]
        try:
            run(*command)
        finally:
            if (work / "native.json").exists():
                shutil.copyfile(work / "native.json", out / "native.json")
    return strict_json((out / "native.json").read_bytes())


def validate(out, args, receipt):
    revision = snapshot(args.base, args.head)
    receipt.update(revision)
    policy = strict_json(Path("policy/v17.json").read_bytes())
    source, frozen = Path(policy["reference"]), Path(policy["macro"])
    inspect_package(source.read_bytes(), frozen.read_bytes(), policy)
    runtime = capture("flatpak", "info", "--show-commit", APP)
    import coverage
    if runtime != policy["flatpak"] or coverage.__version__ != "7.10.7":
        raise FileNotFoundError("Required Flatpak or coverage version unavailable")
    receipt.update(runtime=runtime, coverage_version=coverage.__version__, python=sys.version)
    cov = coverage.Coverage(branch=True, include=["*/v21/contract21.py"], data_file=str(out/".coverage"))
    cov.start()
    import contract21 as a
    import defects21
    inputs = (source.read_bytes(), frozen.read_bytes(), Path("macro/Baseboard_V19.FCMacro").read_bytes(),
              Path("macro/Baseboard_V20.FCMacro").read_bytes(), Path(MACRO).read_bytes())
    a.package(*inputs)
    gui = out / "gui"
    run(sys.executable, "-I", "-B", "v21/run_gui.py", "--macro", MACRO, "--sha256", a.MACRO,
        "--source", source, "--output", gui)
    ui = strict_json((gui / "uitest.json").read_bytes())
    model = gui / "Rebuilt.FCStd"
    hashes = dict(driver=revision["files"]["v21/gui/driver.py"], validator=revision["files"]["v21/native.py"],
                  helper=revision["files"]["v18/native.py"], v19=revision["files"]["v19/native.py"],
                  model=sha(model.read_bytes()),
                  preview=sha((gui/"preview.png").read_bytes()))
    gui_evidence = sha((gui / "uitest.json").read_bytes())
    report = native(source, model, out)
    native_evidence = sha((out / "native.json").read_bytes())
    stats = a.reports(policy, hashes, ui, report)
    negative = defects21.run(*inputs, policy, hashes, ui, report)
    tests = a.inventory(negative)
    cov.stop()
    cov.save()
    require(cov.report(show_missing=True) == 100, "V21 acceptance coverage dropped")
    cov.xml_report(outfile=str(out/"coverage.xml"))
    require(snapshot(args.base, args.head) == revision and sha(model.read_bytes()) == hashes["model"]
            and sha((gui / "preview.png").read_bytes()) == hashes["preview"]
            and sha((gui / "uitest.json").read_bytes()) == gui_evidence
            and sha((out / "native.json").read_bytes()) == native_evidence
            and capture("flatpak", "info", "--show-commit", APP) == runtime, "changed input")
    receipt.update(tests=tests, upper_brace="Solid", flange_seat="upper",
                   features=a.REQUIREMENTS, macro_lines=stats, model=hashes["model"],
                   artifacts={str(p.relative_to(out)): sha(p.read_bytes()) for p in sorted(out.rglob("*"))
                              if p.is_file() and p.name != ".coverage"})
    print(f"PASS {len(tests)} V21 tests at {revision['commit']}")


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="trusted base commit SHA")
    parser.add_argument("--head", help="PR head for GitHub's prospective merge")
    parser.add_argument("--output", required=True, type=Path, help="new evidence directory outside checkout")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT):
        parser.error("output must be outside checkout")
    out.mkdir(parents=True, exist_ok=False)
    receipt = dict(status="NOT RUN", run=str(uuid.uuid4()), started=utc(),
                   hardware_access="BLOCKED", physical="NOT RUN", CAM="NOT RUN")
    try:
        validate(out, args, receipt)
        receipt["status"] = "PASS"
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        receipt.update(status="BLOCKED", error=str(exc))
        traceback.print_exc()
    except Exception as exc:
        receipt.update(status="FAIL", error=str(exc))
        traceback.print_exc()
    finally:
        receipt.update(finished=utc())
        dump(out / "receipt.json", receipt)
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
