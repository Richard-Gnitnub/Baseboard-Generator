"""Verify the standalone V27 macro and saved assemblies under the V17 sandbox."""

import argparse
import coverage
import os
from pathlib import Path
import runpy
import sys
import tempfile
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
v26 = runpy.run_path(str(ROOT / "v26/verify.py"))
from verify import run, capture, dump, utc
from contract import require, strict_json, sha, inspect_package

BASELINE = "d33354428d6f38de50d7c22ef691c96e80b19eae"
MACRO = "macro/Baseboard_V27.FCMacro"
APP = "org.freecad.FreeCAD"
FILES = (MACRO, "v27/contract27.py", "v27/cases.py", "v27/driver.py", "v27/native27.py", "v27/verify.py")
GUI = (
    "defaults",
    "legacy",
    "selection",
    "reject-width-0",
    "reject-width-94",
    "wide-band",
    "generate",
    "report",
    "visible",
    "readback",
    "preview",
    "reopen",
    "reject-bound-width",
    "unchanged",
)
GUARDS = (
    "validation", "lap-corner", "dense-cross", "dense-long", "failed-cleanup",
    "plain", "plain-read", "lost-controls", "reset",
)
NATIVE = (
    "lower",
    "lower-recomputed",
    "full",
    "full-recomputed",
    "missing-ring",
    "missing-finger",
    "shifted-ring",
    "missing-bore",
    "enlarged-bore",
    "deep-pilot",
    "missing-seat",
    "old-seat",
    "corner-cut",
    "disconnected-PerimeterFormer",
    "disconnected-SideSouth",
    "mode-Through",
    "mode-Off",
    "mode-Solid",
    "restored",
    "lap-corner",
    "dense-cross",
    "dense-long",
    "width-75",
    "width-90",
    "blocked-width",
    "more-members",
    "changed-insets",
    "without-plates",
    "edited-reopen",
    "switch-low",
    "restore-full",
)
# Each requirement has positive, absent and damaged cases. All IDs are mandatory.
REQUIREMENTS = {
    "PF07-08-bearing": ("full", "missing-ring", "corner-cut", "deep-pilot"),
    "PF09-countersinks": ("lower", "missing-bore", "enlarged-bore"),
    "PF14-alignment": ("changed-insets", "more-members", "missing-finger", "shifted-ring"),
    "PF15-seats": ("full-recomputed", "missing-seat", "old-seat", "lap-corner", "dense-cross", "dense-long"),
    "PF16-panel-only": ("full", "lower", "missing-bore", "enlarged-bore", "disconnected-SideSouth"),
    "PF17-replacement": ("restored", "mode-Solid", "disconnected-PerimeterFormer", "corner-cut"),
}


def snapshot(args):
    revision = v26["snapshot"](args.base, args.head)
    run("git", "merge-base", "--is-ancestor", BASELINE, args.base)
    if args.base != BASELINE:
        run("git", "diff", "--quiet", args.base, "HEAD", "--", MACRO, "v27")
    paths = capture("git", "ls-tree", "-r", "--name-only", "HEAD", "--", MACRO, "v27")
    require(paths.splitlines() == sorted(FILES), "V27 input inventory")
    for file in FILES:
        entry = capture("git", "ls-tree", "HEAD", "--", file)
        require(
            entry.startswith("100644 blob ")
            and capture("git", "hash-object", "--no-filters", file) == entry.split()[2],
            file,
        )
        revision["files"][file] = sha(Path(file).read_bytes())
    return revision


def sessions(out, receipt):
    runtime = runpy.run_path("tests/run_gui.py")
    macro = Path(MACRO).read_bytes()
    inputs = {
        "Baseboard_V17.FCMacro": macro,
        "Driver.FCMacro": Path("v27/driver.py").read_bytes(),
        "Original.FCStd": Path("reference/Baseboards_v17_Parametric.FCStd").read_bytes(),
        "Measure.FCMacro": Path("tests/gui/measure.py").read_bytes(),
    }
    require(sha(inputs["Original.FCStd"]) == runtime["SOURCE"], "wrong V17 source")
    require(
        sha(macro) == receipt["files"][MACRO]
        and sha(inputs["Driver.FCMacro"]) == receipt["files"]["v27/driver.py"],
        "wrong V27 inputs",
    )
    lines, seen, ids, models = None, set(), [], {}
    for name, full in (("Guards", None), ("Full", True), ("Lower", False)):
        expected = GUARDS if full is None else GUI
        with tempfile.TemporaryDirectory(prefix="v27-gui-") as temp:
            work = Path(temp)
            for file, data in inputs.items():
                (work / file).write_bytes(data)
            dump(work / "selection.json", dict(full=full))
            runtime["run_session"](work, "original-test.json")
            require(all((work / f).read_bytes() == b for f, b in inputs.items()), "changed staged input")
            report = strict_json((work / "uitest.json").read_bytes())
            require(
                report["tool"] == runtime["TOOL"]
                and all(
                    report[k] == sha(inputs[f])
                    for k, f in (
                        ("source", "Original.FCStd"),
                        ("driver", "Driver.FCMacro"),
                        ("macro", "Baseboard_V17.FCMacro"),
                    )
                ),
                "wrong session",
            )
            require(
                [(key, status) for key, status, _ in report["checks"]] == [(key, "PASS") for key in expected],
                "incomplete " + name + " GUI run",
            )
            ids.extend(name + "-" + key for key in expected)
            table = report["coverage"]["executable"]
            covered = report["coverage"]["covered"]
            require(
                table
                and table == sorted(set(table))
                and (lines is None or lines == table)
                and covered
                and covered == sorted(set(covered))
                and set(covered) <= set(table),
                "line inventory",
            )
            lines = table
            seen.update(covered)
            if full is None:
                dump(out / "Guards.json", report)
                print("PASS", name, len(GUARDS), flush=True)
                continue
            for filename, ext, key in (("Model.FCStd", ".FCStd", "saved"), ("Preview.png", ".png", "preview")):
                blob = (work / filename).read_bytes()
                require(blob and sha(blob) == report[key], "changed " + name + ext)
                (out / (name + ext)).write_bytes(blob)
            models[name + ".FCStd"] = report["saved"]
            dump(out / (name + ".json"), report)
            print("PASS", name, len(GUI), flush=True)
    require(len(set(models.values())) == 2, "duplicate model")
    require(len(seen) / len(lines) >= 0.96, "macro line coverage below 96 percent")
    receipt.update(models=models, macro_lines={"executable": len(lines), "covered": len(seen)})
    return ids


def native(out, models, contract):
    with tempfile.TemporaryDirectory(prefix="v27-native-") as temp:
        work = Path(temp)
        files = {k: (out / k).read_bytes() for k in models}
        files.update({k: Path("v27", k).read_bytes() for k in ("cases.py", "native27.py")})
        for filename, data in files.items():
            (work / filename).write_bytes(data)
        run(
            "flatpak",
            "run",
            "--sandbox",
            "--filesystem=" + temp,
            "--command=sh",
            APP,
            "-c",
            'set -eu; cd "$1"; export PYTHONNOUSERSITE=1 PYTHONPATH=/app/freecad/lib:/app/freecad/Mod/Draft '
            'LD_LIBRARY_PATH=/app/freecad/lib:/app/lib HOME="$1" XDG_CACHE_HOME="$1/cache" '
            'XDG_CONFIG_HOME="$1/config" XDG_DATA_HOME="$1/data" FREECAD_USER_HOME="$1" '
            "QT_QPA_PLATFORM=offscreen; exec python3 -B cases.py",
            "-",
            temp,
        )
        require(all((work / f).read_bytes() == b for f, b in files.items()), "changed native input")
        report = strict_json((work / "native.json").read_bytes())
        checks = report["checks"]
        require(
            report["status"] == "PASS"
            and report["source"] == models
            and list(checks) == list(NATIVE)
            and all(checks.values()),
            "incomplete native results",
        )
        require(all(set(ids) <= set(checks) for ids in REQUIREMENTS.values()), "missing feature checks")
        for name in ("full", "lower"):
            contract.assembly(checks[name], name == "full")
        require(
            checks["more-members"]["fingers"] == 16 and checks["lower"]["lower_gap_mm"] == 51, "changed layout"
        )
        dump(out / "native.json", report)
        return checks


def validate(args, out, receipt):
    revision = snapshot(args)
    receipt.update(revision)
    policy = strict_json(Path("policy/v17.json").read_bytes())
    inspect_package(Path(policy["reference"]).read_bytes(), Path(policy["macro"]).read_bytes(), policy)
    runtime = capture("flatpak", "info", "--show-commit", APP)
    require(runtime == policy["flatpak"], "wrong runtime")
    receipt.update(runtime=runtime, python=sys.version)
    require(coverage.__version__ == "7.10.7", "wrong coverage tool")
    cov = coverage.Coverage(branch=True, include=["*/v27/contract27.py"], data_file=str(out / ".coverage"))
    cov.start()
    sys.path.append(str(ROOT / "v27"))
    import contract27

    original = Path("macro/Baseboard_V26.FCMacro").read_bytes()
    macro = Path(MACRO).read_bytes()
    contract27.package(original, macro)
    gui = sessions(out, receipt)
    checks = native(out, receipt["models"], contract27)

    def reject(key, why, fn, *args):
        try:
            fn(*args)
        except ValueError as exc:
            require(str(exc) == why, "incorrect rejection " + key)
            gui.append(key)
        else:
            raise ValueError("accepted " + key)

    reject(
        "missing-mode",
        "former mode",
        contract27.package,
        original,
        macro.replace(b'"Solid", "Former")', b'"Solid")', 1),
    )
    reject(
        "wrong-width",
        "control inventory",
        contract27.package,
        original,
        macro.replace(b'"Former width", 20.0', b'"Former width", 30.0', 1),
    )
    reject(
        "missing-former-screws",
        "incomplete assembly",
        contract27.assembly,
        dict(checks["lower"], former_screws=0),
        False,
    )
    reject("grid-mismatch", "incomplete assembly", contract27.assembly, checks["full"], False)
    reject(
        "missing-contacts", "incomplete assembly", contract27.assembly, dict(checks["full"], flange_checks=3), True
    )
    cov.stop()
    cov.save()
    require(cov.report(show_missing=True) == 100, "V27 contract coverage")
    cov.xml_report(outfile=str(out / "coverage.xml"))
    receipt.update(coverage_version=coverage.__version__, contract_coverage=100)
    tests = gui + list(checks)
    require(len(tests) == len(set(tests)) == 73, "V27 inventory")
    require(
        snapshot(args) == revision
        and capture("flatpak", "info", "--show-commit", APP) == runtime
        and all(sha((out / f).read_bytes()) == h for f, h in receipt["models"].items()),
        "changed during checks",
    )
    receipt.update(
        tests=tests,
        features=REQUIREMENTS,
        full=checks["full"],
        lower=checks["lower"],
        artifacts={p.name: sha(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()},
    )


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT):
        parser.error("Use a fresh output directory outside the checkout")
    out.mkdir(parents=True, exist_ok=False)
    receipt = dict(
        status="NOT RUN",
        run=str(uuid.uuid4()),
        started=utc(),
        hardware_access="BLOCKED",
        physical="NOT RUN",
        CAM="NOT RUN",
    )
    try:
        validate(args, out, receipt)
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
    raise SystemExit(main())
