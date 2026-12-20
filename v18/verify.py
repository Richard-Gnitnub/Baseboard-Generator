"""Check V18 on a clean, reviewed commit, preserving the separate V17 gate."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("scripts", "tests", "v18")]
from verify import capture, dump, run, utc
from contract import inspect_package, require, sha, strict_json

BASELINE = "e77528ba74d1a5a09ae37e76957087b7bc270add"
MACRO = "macro/Baseboard_V18.FCMacro"
INPUTS = (MACRO, "v18/acceptance.py", "v18/defects.py", "v18/gui/driver.py",
          "v18/native.py", "v18/run_gui.py", "v18/verify.py")
APP = "org.freecad.FreeCAD"


def snapshot(base, head):
    # First review adds V18 to the independently verified V17 tree. From then
    # on the protected base must retain this revision, including its tests.
    command = [sys.executable, "-I", "-B", "policy/preflight.py", "--base", base]
    if head:
        command.extend(["--head", head])
    rev = strict_json(capture(*command))
    run("git", "merge-base", "--is-ancestor", BASELINE, base)
    if base != BASELINE:
        run("git", "diff", "--exit-code", "--quiet", base, "HEAD", "--", MACRO, "v18")
    tracked = capture("git", "ls-tree", "-r", "--name-only", "HEAD", "--", MACRO, "v18")
    require(tracked.splitlines() == sorted(INPUTS), "missing or additional V18 input")
    for path in INPUTS:
        entry = capture("git", "ls-tree", "HEAD", "--", path)
        require(entry.startswith("100644 blob ") and
                capture("git", "hash-object", "--no-filters", path) == entry.split()[2], "dirty input " + path)
        rev["files"][path] = sha(Path(path).read_bytes())
    return rev


def native(source, model, out):
    with tempfile.TemporaryDirectory(prefix="v18-native-") as temp:
        work = Path(temp)
        for path, name in ((source, "Original.FCStd"), (model, "Rebuilt.FCStd"), ("v18/native.py", "native.py")):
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
    cov = coverage.Coverage(branch=True, include=["*/v18/acceptance.py"], data_file=str(out/".coverage"))
    cov.start()
    import acceptance as a
    import defects
    inputs = source.read_bytes(), frozen.read_bytes(), Path(MACRO).read_bytes()
    a.package(*inputs)
    gui = out / "gui"
    run(sys.executable, "-I", "-B", "v18/run_gui.py", "--macro", MACRO, "--sha256", a.MACRO,
        "--source", source, "--output", gui)
    ui = strict_json((gui / "uitest.json").read_bytes())
    model = gui / "Rebuilt.FCStd"
    hashes = dict(driver=revision["files"]["v18/gui/driver.py"], validator=revision["files"]["v18/native.py"],
                  model=sha(model.read_bytes()), preview=sha((gui/"preview.png").read_bytes()))
    report = native(source, model, out)
    stats = a.reports(policy, hashes, ui, report)
    negative = defects.run(*inputs, policy, hashes, ui, report)
    cov.stop()
    cov.save()
    require(cov.report(show_missing=True) == 100, "V18 acceptance coverage dropped")
    cov.xml_report(outfile=str(out/"coverage.xml"))
    tests = list(a.GUI + a.NATIVE) + negative
    require(len(set(tests)) == len(tests) == 57, "missing or duplicate check")
    require(snapshot(args.base, args.head) == revision and sha(model.read_bytes()) == hashes["model"]
            and capture("flatpak", "info", "--show-commit", APP) == runtime, "changed input")
    receipt.update(tests=tests, features=a.REQUIREMENTS, macro_lines=stats, model=hashes["model"],
                   artifacts={str(p.relative_to(out)): sha(p.read_bytes()) for p in sorted(out.rglob("*"))
                              if p.is_file() and p.name != ".coverage"})
    print(f"PASS {len(tests)} V18 tests at {revision['commit']}")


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
