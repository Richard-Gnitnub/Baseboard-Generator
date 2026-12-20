"""Exercise the reviewed V18 macro through the protected FreeCAD/Xvfb launcher."""
import argparse
import hashlib
import json
import runpy
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent / "tests"
SOURCE = "603a4668cd4173362226b188256ab033520242fe4bcdd12ac2a8eb46f8d6eed0"
LAUNCHER = "21345b09500a744247b4b3354af8a8b01ea5eb4094beb38384a2822c69055d6b"
MEASURE = "4d916b98ad34eb27e56b19cfebd59c16afe926f82a210acfe9f00f8da09adaea"
CHECKS = (
    "V18UI01-defaults", "V18UI02-original", "V18UI03-setback", "V18UI04-width",
    "V18UI05-longitudinal", "V18UI06-crossmember", "V18UI07-mirror", "V18UI08-extra",
    "V18UI09-reset", "V18UI10-build", "V18UI11-delta", "V18UI12-preview",
    "V18UI13-edit", "V18UI14-isolation", "V18UI15-reopen", "V18UI16-clearances",
    "V18UI17-frame", "V18UI18-cleanup", "V18UI19-stale", "V18UI20-independent",
    "V18UI21-bore", "V18UI22-live", "V18UI23-precision", "V18UI24-missing",
    "V18UI25-foreign", "V18UI26-empty",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, expected):
    data = path.read_bytes()
    if not data or digest(data) != expected:
        raise ValueError(f"Unexpected input bytes for {path.name}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Expected V18 macro SHA-256 from independent preflight")
    args = parser.parse_args()
    launcher = TESTS / "run_gui.py"
    pinned(launcher, LAUNCHER)
    runtime = runpy.run_path(str(launcher))
    # The immutable launcher and its monitor share a fixed scratch filename.
    # Only the private test session uses this alias. V17 files stay untouched.
    inputs = {
        "Original.FCStd": pinned(args.source, SOURCE),
        "Baseboard_V17.FCMacro": pinned(args.macro, args.sha256),
        "Measure.FCMacro": pinned(TESTS / "gui/measure.py", MEASURE),
        "Driver.FCMacro": (HERE / "gui/driver.py").read_bytes(),
    }
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="v18-gui-") as temp:
        work = Path(temp).resolve()
        for name, data in inputs.items():
            (work / name).write_bytes(data)
        # This mode opens a private copy of the V17 document before the V18 dialog.
        runtime["run_session"](work, "original-test.json")
        if any((work / name).read_bytes() != data for name, data in inputs.items()):
            raise ValueError("Staged inputs changed during the GUI run")
        report = json.loads((work / "uitest.json").read_bytes())
        if (report["macro"] != args.sha256 or report["source"] != SOURCE
                or report["driver"] != digest(inputs["Driver.FCMacro"]) or report["tool"] != runtime["TOOL"]):
            raise ValueError("GUI inputs or toolchain differ")
        if [(key, status) for key, status, detail in report["checks"]] != [(key, "PASS") for key in CHECKS]:
            raise ValueError("Missing, duplicated, reordered or failed V18 GUI checks")
        lines = report["coverage"]["executable"]
        seen = report["coverage"]["covered"]
        if not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen or sorted(set(lines)) != lines:
            raise ValueError("Invalid V18 macro coverage")
        pinned(args.source, SOURCE)
        pinned(args.macro, args.sha256)
        for file, key in (("Rebuilt.FCStd", "saved"), ("preview.png", "preview")):
            (args.output / file).write_bytes(pinned(work / file, report[key]))
        (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"PASS V18 GUI, {len(CHECKS)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
