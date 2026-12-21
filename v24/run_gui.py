"""Exercise the V24 macro using the protected V17 sandbox and V18 input checks."""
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
    "V24UI27-passages", "V24UI28-visible", "V24UI29-links",
    "V24UI30-flush", "V24UI31-accessory-loss", "V24UI32-options",
    "V24UI33-through", "V24UI34-off", "V24UI35-solid", "V24UI36-summary",
    "V24UI37-read", "V24UI38-cycle", "V24UI39-height", "V24UI40-reset",
    "V24UI41-mode-loss", "V24UI42-leg-drift", "V24UI43-upper-cut", "V24UI44-lower-cut",
    "V24UI45-solid-flanges", "V24UI46-seat-cycle", "V24UI47-seat-height",
    "V24UI48-seat-loss", "V24UI49-rotation-loss", "V24UI50-short-brace",
    "V24UI51-pilot-controls", "V24UI52-pilot-cycle", "V24UI53-pilot-edit",
    "V24UI54-pilot-read", "V24UI55-pilot-reset", "V24UI56-pilot-diameter",
    "V24UI57-pilot-depth", "V24UI58-pilot-loss", "V24UI59-pilot-legacy",
    "V24UI60-screw-controls", "V24UI61-screw-cycle", "V24UI62-screw-edit",
    "V24UI63-screw-read", "V24UI64-screw-reset", "V24UI65-screw-legacy",
    "V24UI66-screw-invalid", "V24UI67-screw-edge", "V24UI68-screw-loss",
    "V24UI69-screw-status", "V24UI70-wiring",
    "V24UI71-diamond-controls", "V24UI72-diamond-limits", "V24UI73-diamond-edit",
    "V24UI74-diamond-read", "V24UI75-diamond-reset", "V24UI76-diamond-legacy",
    "V24UI77-diamond-max", "V24UI78-diamond-spacing", "V24UI79-diamond-wire",
    "V24UI80-diamond-loss", "V24UI81-diamond-boundary", "V24UI82-diamond-clear",
    "V24UI83-diamond-invalid", "V24UI84-diamond-insets", "V24UI85-diamond-gap",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V24 macro SHA-256 from preflight")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V24UI") for name in base["CHECKS"]) + EXTRA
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
        with tempfile.TemporaryDirectory(prefix="v24-gui-") as temp:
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
                raise ValueError("Missing, duplicated, reordered or failed V24 GUI checks")
            lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
            if (not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                    or sorted(set(lines)) != lines):
                raise ValueError("Invalid V24 session coverage")
            if expected == checks[:11]:
                return report, {}
            return report, {file: pinned(work / file, report[key]) for file, key in
                            (("Rebuilt.FCStd", "saved"), ("preview.png", "preview"))}

    # Keep the immutable 180 second launcher limit for every private build.
    # Share only hashed artifacts and validated results with each new profile.
    report, saved = session(inputs, checks[:11])
    lines = report["coverage"]["executable"]
    seen = set(report["coverage"]["covered"])
    for expected in (checks[11:12], checks[12:31], checks[31:59], checks[59:70], checks[70:]):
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
        raise ValueError(f"Invalid V24 macro coverage {len(seen)}/{len(lines)}, "
                         f"uncovered {sorted(set(lines) - set(seen))}")
    pinned(args.source, base["SOURCE"])
    pinned(args.macro, args.sha256)
    for file, data in saved.items():
        (args.output / file).write_bytes(data)
    (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS V24 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
