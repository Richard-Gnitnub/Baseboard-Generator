"""Exercise the V22 macro using the protected V17 sandbox and V18 input checks."""
import argparse
import hashlib
import json
import runpy
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "v18/run_gui.py"
PIN = "55b5e2e650e5aba5d36eb05d04a1cc311e1c6f4da5eeb72e4bb1c7199179daa6"
EXTRA = (
    "V22UI27-passages", "V22UI28-visible", "V22UI29-links",
    "V22UI30-flush", "V22UI31-accessory-loss", "V22UI32-options",
    "V22UI33-through", "V22UI34-off", "V22UI35-solid", "V22UI36-summary",
    "V22UI37-read", "V22UI38-cycle", "V22UI39-height", "V22UI40-reset",
    "V22UI41-mode-loss", "V22UI42-leg-drift", "V22UI43-upper-cut", "V22UI44-lower-cut",
    "V22UI45-solid-flanges", "V22UI46-seat-cycle", "V22UI47-seat-height",
    "V22UI48-seat-loss", "V22UI49-rotation-loss", "V22UI50-short-brace",
    "V22UI51-pilot-controls", "V22UI52-pilot-cycle", "V22UI53-pilot-edit",
    "V22UI54-pilot-read", "V22UI55-pilot-reset", "V22UI56-pilot-diameter",
    "V22UI57-pilot-depth", "V22UI58-pilot-loss", "V22UI59-pilot-legacy",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V22 macro SHA-256 from preflight")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V22UI") for name in base["CHECKS"]) + EXTRA
    launcher = base["TESTS"] / "run_gui.py"
    pinned(launcher, base["LAUNCHER"])
    runtime = runpy.run_path(str(launcher))
    # The launcher and monitor share one fixed macro filename inside the scratch session.
    inputs = {
        "Original.FCStd": pinned(args.source, base["SOURCE"]),
        "Baseboard_V17.FCMacro": pinned(args.macro, args.sha256),
        "Measure.FCMacro": pinned(base["TESTS"] / "gui/measure.py", base["MEASURE"]),
        "Driver.FCMacro": (HERE / "gui/driver.py").read_bytes(),
    }
    args.output.mkdir(parents=True, exist_ok=False)

    def session(files, expected):
        with tempfile.TemporaryDirectory(prefix="v22-gui-") as temp:
            work = Path(temp).resolve()
            for name, data in files.items():
                (work / name).write_bytes(data)
            runtime["run_session"](work, "original-test.json")
            if any((work / name).read_bytes() != data for name, data in files.items()):
                raise ValueError("Staged inputs changed during the GUI run")
            report = json.loads((work / "uitest.json").read_bytes())
            if (report["macro"] != args.sha256 or report["source"] != base["SOURCE"]
                    or report["driver"] != digest(inputs["Driver.FCMacro"]) or report["tool"] != runtime["TOOL"]):
                raise ValueError("GUI inputs or toolchain differ")
            if [(k, status) for k, status, _ in report["checks"]] != [(k, "PASS") for k in expected]:
                raise ValueError("Missing, duplicated, reordered or failed V22 GUI checks")
            lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
            if (not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                    or sorted(set(lines)) != lines):
                raise ValueError("Invalid V22 session coverage")
            return report, {file: pinned(work / file, report[key]) for file, key in
                            (("Rebuilt.FCStd", "saved"), ("preview.png", "preview"))}

    # Retain the original 180 second limit and disposable profile for each session.
    report, saved = session(inputs, checks[:12])
    lines = report["coverage"]["executable"]
    seen = set(report["coverage"]["covered"])
    for expected in (checks[12:31], checks[31:]):
        resume = json.dumps(report, allow_nan=False).encode()
        other, reloaded = session({**inputs, **saved, "build.json": resume}, expected)
        if reloaded != saved or other["coverage"]["executable"] != lines:
            raise ValueError("Inconsistent artifacts or executable table")
        report["checks"].extend(other["checks"])
        report["resume"] = other.get("resume")
        seen.update(other["coverage"]["covered"])
    del report["resume"]
    report["coverage"]["covered"] = sorted(seen)
    if 100*len(seen) < 96*len(lines):
        raise ValueError(f"Invalid V22 macro coverage {len(seen)}/{len(lines)}, "
                         f"uncovered {sorted(set(lines) - set(seen))}")
    pinned(args.source, base["SOURCE"])
    pinned(args.macro, args.sha256)
    for file, data in saved.items():
        (args.output / file).write_bytes(data)
    (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS V22 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
