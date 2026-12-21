"""Verify optional reinforcing diamonds and complete frame at an exact commit. Run only after the protected base preflight."""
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
# Reuse the V24 snapshot verifier and its pinned V17 contract without modifying either.
v24 = runpy.run_path(str(ROOT / "v24/verify.py"))
from verify import run, capture, dump, utc
from contract import sha, strict_json, require, inspect_package
sys.path.append(str(ROOT / "v25"))

BASELINE = "b6d3d2528a636c7ea573a44d82181e27066859bb"
MACRO = "macro/Baseboard_V25.FCMacro"
INPUTS = (MACRO, "v25/contract25.py", "v25/coverage.svg", "v25/defects25.py", "v25/gui/driver.py",
          "v25/native.py", "v25/run_gui.py", "v25/verify.py")
APP = "org.freecad.FreeCAD"


def snapshot(base, head):
    revision = v24["snapshot"](base, head)
    run("git", "merge-base", "--is-ancestor", BASELINE, base)
    if base != BASELINE:
        run("git", "diff", "--quiet", base, "HEAD", "--", MACRO, "v25")
    tracked = capture("git", "ls-tree", "-r", "--name-only", "HEAD", "--", MACRO, "v25")
    require(tracked.splitlines() == sorted(INPUTS), "unexpected V25 inputs")
    for path in INPUTS:
        entry = capture("git", "ls-tree", "HEAD", "--", path)
        require(entry.startswith("100644 blob ") and
                capture("git", "hash-object", "--no-filters", path) == entry.split()[2], "dirty input " + path)
        revision["files"][path] = sha(Path(path).read_bytes())
    return revision


def native(source, model, out):
    with tempfile.TemporaryDirectory(prefix="v25-native-") as temp:
        work = Path(temp)
        for path, name in ((source, "Original.FCStd"), (model, "Rebuilt.FCStd"),
                           ("v18/native.py", "v18_native.py"), ("v19/native.py", "v19_native.py"),
                           ("v23/positions.csv", "positions.csv"), ("v25/native.py", "native.py")):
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


def coverage_badge(stats):
    """Render the measured V25 GUI line coverage. The contract enforces its own floor."""
    hits, total = stats["covered"], stats["executable"]
    percentage = f"{100 * hits / total:.1f}%"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="193" height="22" role="img" aria-labelledby="title">
  <title id="title">V25 macro line coverage {percentage} ({hits} of {total})</title>
  <rect width="193" height="22" fill="#1e394c" rx="4"/>
  <path fill="#08745f" d="M136 0h53q4 0 4 4v14q0 4-4 4h-53z"/>
  <g font-family="DejaVu Sans, sans-serif" fill="white" font-size="11" text-anchor="middle">
    <text x="68" y="15">V25 macro coverage</text>
    <text x="164" y="15" font-weight="bold">{percentage}</text>
  </g>
</svg>
""".encode("ascii")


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
    cov = coverage.Coverage(branch=True, include=["*/v25/contract25.py"], data_file=str(out/".coverage"))
    cov.start()
    import contract25 as a
    import defects25
    inputs = (source.read_bytes(), frozen.read_bytes(), Path("macro/Baseboard_V19.FCMacro").read_bytes(),
              Path("macro/Baseboard_V20.FCMacro").read_bytes(),
              Path("macro/Baseboard_V21.FCMacro").read_bytes(),
              Path("macro/Baseboard_V22.FCMacro").read_bytes(),
              Path("macro/Baseboard_V23.FCMacro").read_bytes(),
              Path("macro/Baseboard_V24.FCMacro").read_bytes(), Path(MACRO).read_bytes())
    a.package(*inputs)
    require(revision["files"]["v23/positions.csv"] == a.POSITIONS, "wrong reviewed plywood positions")
    gui = out / "gui"
    run(sys.executable, "-I", "-B", "v25/run_gui.py", "--macro", MACRO, "--sha256", a.MACRO,
        "--source", source, "--output", gui)
    ui = strict_json((gui / "uitest.json").read_bytes())
    model = gui / "Rebuilt.FCStd"
    hashes = dict(driver=revision["files"]["v25/gui/driver.py"], validator=revision["files"]["v25/native.py"],
                  helper=revision["files"]["v18/native.py"], v19=revision["files"]["v19/native.py"],
                  positions=revision["files"]["v23/positions.csv"], model=sha(model.read_bytes()),
                  preview=sha((gui/"preview.png").read_bytes()),
                  enabled=sha((gui/"Enabled.FCStd").read_bytes()),
                  enabled_preview=sha((gui/"enabled.png").read_bytes()))
    gui_evidence = sha((gui / "uitest.json").read_bytes())
    report = native(source, model, out)
    native_evidence = sha((out / "native.json").read_bytes())
    stats = a.reports(policy, hashes, ui, report)
    negative = defects25.run(*inputs, policy, hashes, ui, report)
    tests = a.inventory(negative)
    cov.stop()
    cov.save()
    require(cov.report(show_missing=True) == 100, "V25 acceptance coverage dropped")
    cov.xml_report(outfile=str(out/"coverage.xml"))
    require(snapshot(args.base, args.head) == revision and sha(model.read_bytes()) == hashes["model"]
            and sha((gui / "preview.png").read_bytes()) == hashes["preview"]
            and sha((gui / "Enabled.FCStd").read_bytes()) == hashes["enabled"]
            and sha((gui / "enabled.png").read_bytes()) == hashes["enabled_preview"]
            and sha((gui / "uitest.json").read_bytes()) == gui_evidence
            and sha((out / "native.json").read_bytes()) == native_evidence
            and capture("flatpak", "info", "--show-commit", APP) == runtime, "changed input")
    badge = coverage_badge(stats)
    (out / "coverage.svg").write_bytes(badge)
    require(badge == (ROOT / "v25/coverage.svg").read_bytes(), "stale V25 line coverage badge")
    receipt.update(tests=tests, upper_brace="Solid", flange_seat="upper",
                   collar_pilots=report["checks"]["N03-solid"]["evidence"]["pilots"],
                   plywood_screws={mode: report["checks"][key]["evidence"]["screws"]
                                   for mode, key in (("Solid", "N03-solid"), ("Through", "N05-through"),
                                                     ("Off", "N06-off"))},
                   diamonds={mode: report["checks"][key]["evidence"]
                             for mode, key in (("Solid", "N47-diamond-solid"), ("Through", "N48-diamond-through"),
                                               ("Off", "N49-diamond-off"), ("Maximum", "N50-diamond-count"))},
                   diamond_mode="Disabled", enabled_model=hashes["enabled"],
                   without_diamonds={mode: report["checks"][key]["evidence"]
                                     for mode, key in (("Solid", "N62-switch-solid"), ("Through", "N63-switch-through"),
                                                       ("Off", "N64-switch-off"))},
                   features=a.REQUIREMENTS, macro_lines=stats, model=hashes["model"],
                   artifacts={str(p.relative_to(out)): sha(p.read_bytes()) for p in sorted(out.rglob("*"))
                              if p.is_file() and p.name != ".coverage"})
    print(f"PASS {len(tests)} V25 tests at {revision['commit']}")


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
