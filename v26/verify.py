"""Verify full-height members, fingered diamonds and complete frame at an exact commit. Run only after the protected base preflight."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
# Reuse the V25 snapshot verifier and its pinned V17 contract without modifying either.
v25 = runpy.run_path(str(ROOT / "v25/verify.py"))
from verify import run, capture, dump, utc
from contract import sha, strict_json, require, inspect_package
sys.path.append(str(ROOT / "v26"))

BASELINE = "ceadacf1043e7e522ef180ce2611ed9aa382e0fd"
MACRO = "macro/Baseboard_V26.FCMacro"
INPUTS = (MACRO, "v26/contract26.py", "v26/coverage.svg", "v26/defects26.py", "v26/gui/driver.py",
          "v26/native.py", "v26/run_gui.py", "v26/verify.py")
APP = "org.freecad.FreeCAD"


def snapshot(base, head):
    revision = v25["snapshot"](base, head)
    run("git", "merge-base", "--is-ancestor", BASELINE, base)
    if base != BASELINE:
        run("git", "diff", "--quiet", base, "HEAD", "--", MACRO, "v26")
    tracked = capture("git", "ls-tree", "-r", "--name-only", "HEAD", "--", MACRO, "v26")
    require(tracked.splitlines() == sorted(INPUTS), "unexpected V26 inputs")
    for path in INPUTS:
        entry = capture("git", "ls-tree", "HEAD", "--", path)
        require(entry.startswith("100644 blob ") and
                capture("git", "hash-object", "--no-filters", path) == entry.split()[2], "dirty input " + path)
        revision["files"][path] = sha(Path(path).read_bytes())
    return revision


def native(source, model, out):
    with tempfile.TemporaryDirectory(prefix="v26-native-") as temp:
        work = Path(temp)
        for path, name in ((source, "Original.FCStd"), (model, "Rebuilt.FCStd"),
                           ("v18/native.py", "v18_native.py"), ("v19/native.py", "v19_native.py"),
                           ("v23/positions.csv", "positions.csv"), ("v25/native.py", "v25_native.py"),
                           ("v26/native.py", "native.py")):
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
    """Render the measured V26 GUI line coverage. The contract enforces its own floor."""
    hits, total = stats["covered"], stats["executable"]
    percentage = f"{100 * hits / total:.1f}%"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="193" height="22" role="img" aria-labelledby="title">
  <title id="title">V26 macro line coverage {percentage} ({hits} of {total})</title>
  <rect width="193" height="22" fill="#1e394c" rx="4"/>
  <path fill="#08745f" d="M136 0h53q4 0 4 4v14q0 4-4 4h-53z"/>
  <g font-family="DejaVu Sans, sans-serif" fill="white" font-size="11" text-anchor="middle">
    <text x="68" y="15">V26 macro coverage</text>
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
    cov = coverage.Coverage(branch=True, include=["*/v26/contract26.py"], data_file=str(out/".coverage"))
    cov.start()
    import contract26 as a
    import defects26
    inputs = (source.read_bytes(), frozen.read_bytes(), Path("macro/Baseboard_V19.FCMacro").read_bytes(),
              Path("macro/Baseboard_V20.FCMacro").read_bytes(),
              Path("macro/Baseboard_V21.FCMacro").read_bytes(),
              Path("macro/Baseboard_V22.FCMacro").read_bytes(),
              Path("macro/Baseboard_V23.FCMacro").read_bytes(),
              Path("macro/Baseboard_V24.FCMacro").read_bytes(),
              Path("macro/Baseboard_V25.FCMacro").read_bytes(), Path(MACRO).read_bytes())
    a.package(*inputs)
    require(revision["files"]["v23/positions.csv"] == a.POSITIONS, "wrong reviewed plywood positions")
    gui = out / "gui"
    command = (sys.executable, "-I", "-B", "v26/run_gui.py", "--macro", MACRO, "--sha256", a.MACRO,
               "--source", source, "--output", gui)
    # First bind the delivered board to its two private GUI sessions. The
    # independent solid inspection and half-height comparisons can then
    # run on separate copies with their own bounded process lifetimes.
    run(*command, "--joint-only")
    joint_hash = sha((gui / "joint.json").read_bytes())
    model = gui / "Rebuilt.FCStd"
    with ThreadPoolExecutor(max_workers=1) as workers:
        legacy = workers.submit(run, *command, "--complete", joint_hash)
        report = native(source, model, out)
        legacy.result()
    ui = strict_json((gui / "uitest.json").read_bytes())
    hashes = dict(driver=revision["files"]["v26/gui/driver.py"], validator=revision["files"]["v26/native.py"],
                  helper=revision["files"]["v18/native.py"], v19=revision["files"]["v19/native.py"],
                  positions=revision["files"]["v23/positions.csv"], model=sha(model.read_bytes()),
                  v25=revision["files"]["v25/native.py"], preview=sha((gui/"preview.png").read_bytes()))
    gui_evidence = sha((gui / "uitest.json").read_bytes())
    native_evidence = sha((out / "native.json").read_bytes())
    stats = a.reports(policy, hashes, ui, report)
    negative = defects26.run(*inputs, policy, hashes, ui, report)
    tests = a.inventory(negative)
    cov.stop()
    cov.save()
    require(cov.report(show_missing=True) == 100, "V26 acceptance coverage dropped")
    cov.xml_report(outfile=str(out/"coverage.xml"))
    require(snapshot(args.base, args.head) == revision and sha(model.read_bytes()) == hashes["model"]
            and sha((gui / "joint.json").read_bytes()) == joint_hash
            and sha((gui / "preview.png").read_bytes()) == hashes["preview"]
            and sha((gui / "uitest.json").read_bytes()) == gui_evidence
            and sha((out / "native.json").read_bytes()) == native_evidence
            and capture("flatpak", "info", "--show-commit", APP) == runtime, "changed input")
    badge = coverage_badge(stats)
    (out / "coverage.svg").write_bytes(badge)
    require(badge == (ROOT / "v26/coverage.svg").read_bytes(), "stale V26 line coverage badge")
    evidence = {k: row["evidence"] for k, row in report["checks"].items()}
    receipt.update(tests=tests, upper_brace="Solid", flange_seat="upper",
                   full_height=True, diamond_mode="Enabled",
                   diamonds={name: evidence[key] for name, key in (
                       ("Solid", "N02-solid"), ("Through", "N04-through"), ("Off", "N05-off"),
                       ("Maximum", "N09-maximum"))},
                   without_diamonds=evidence["N08-reopen"], legacy=evidence["N11-legacy"],
                   changed_height=evidence["N06-height"], blocked_width=evidence["N10-width"],
                   features=a.REQUIREMENTS, macro_lines=stats, model=hashes["model"],
                   artifacts={str(p.relative_to(out)): sha(p.read_bytes()) for p in sorted(out.rglob("*"))
                              if p.is_file() and p.name != ".coverage"})
    print(f"PASS {len(tests)} V26 tests at {revision['commit']}")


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
