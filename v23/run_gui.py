"""Exercise the V23 macro using the protected V17 sandbox and V18 input checks."""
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
    "V23UI27-passages", "V23UI28-visible", "V23UI29-links",
    "V23UI30-flush", "V23UI31-accessory-loss", "V23UI32-options",
    "V23UI33-through", "V23UI34-off", "V23UI35-solid", "V23UI36-summary",
    "V23UI37-read", "V23UI38-cycle", "V23UI39-height", "V23UI40-reset",
    "V23UI41-mode-loss", "V23UI42-leg-drift", "V23UI43-upper-cut", "V23UI44-lower-cut",
    "V23UI45-solid-flanges", "V23UI46-seat-cycle", "V23UI47-seat-height",
    "V23UI48-seat-loss", "V23UI49-rotation-loss", "V23UI50-short-brace",
    "V23UI51-pilot-controls", "V23UI52-pilot-cycle", "V23UI53-pilot-edit",
    "V23UI54-pilot-read", "V23UI55-pilot-reset", "V23UI56-pilot-diameter",
    "V23UI57-pilot-depth", "V23UI58-pilot-loss", "V23UI59-pilot-legacy",
    "V23UI60-screw-controls", "V23UI61-screw-cycle", "V23UI62-screw-edit",
    "V23UI63-screw-read", "V23UI64-screw-reset", "V23UI65-screw-legacy",
    "V23UI66-screw-invalid", "V23UI67-screw-edge", "V23UI68-screw-loss",
    "V23UI69-screw-status", "V23UI70-wiring",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V23 macro SHA-256 from preflight")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V23UI") for name in base["CHECKS"]) + EXTRA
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
        with tempfile.TemporaryDirectory(prefix="v23-gui-") as temp:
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
                raise ValueError("Missing, duplicated, reordered or failed V23 GUI checks")
            lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
            if (not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                    or sorted(set(lines)) != lines):
                raise ValueError("Invalid V23 session coverage")
            if expected == checks[:11]:
                return report, {}
            return report, {file: pinned(work / file, report[key]) for file, key in
                            (("Rebuilt.FCStd", "saved"), ("preview.png", "preview"))}

    # Keep the immutable 180 second launcher limit for every private build.
    # Share only hashed artifacts and validated results with each new profile.
    report, saved = session(inputs, checks[:11])
    lines = report["coverage"]["executable"]
    seen = set(report["coverage"]["covered"])
    for expected in (checks[11:12], checks[12:31], checks[31:59], checks[59:]):
        resume = json.dumps(report, allow_nan=False).encode()
        other, reloaded = session({**inputs, **saved, "build.json": resume}, expected)
        if not saved:
            # The second session creates the sole Solid delivery.
            saved = reloaded
            report.update(saved=other["saved"], preview=other["preview"])
        if reloaded != saved or other["coverage"]["executable"] != lines:
            raise ValueError("Inconsistent artifacts or executable table")
        report["checks"].extend(other["checks"])
        report["resume"] = other.get("resume")
        seen.update(other["coverage"]["covered"])
    del report["resume"]
    report["coverage"]["covered"] = sorted(seen)
    if 100*len(seen) < 96*len(lines):
        raise ValueError(f"Invalid V23 macro coverage {len(seen)}/{len(lines)}, "
                         f"uncovered {sorted(set(lines) - set(seen))}")
    pinned(args.source, base["SOURCE"])
    pinned(args.macro, args.sha256)
    for file, data in saved.items():
        (args.output / file).write_bytes(data)
    (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS V23 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
