"""Exercise the V25 macro using the protected V17 sandbox and V18 input checks."""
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
    "V25UI27-passages", "V25UI28-visible", "V25UI29-links",
    "V25UI30-flush", "V25UI31-accessory-loss", "V25UI32-options",
    "V25UI33-through", "V25UI34-off", "V25UI35-solid", "V25UI36-summary",
    "V25UI37-read", "V25UI38-cycle", "V25UI39-height", "V25UI40-reset",
    "V25UI41-mode-loss", "V25UI42-leg-drift", "V25UI43-upper-cut", "V25UI44-lower-cut",
    "V25UI45-solid-flanges", "V25UI46-seat-cycle", "V25UI47-seat-height",
    "V25UI48-seat-loss", "V25UI49-rotation-loss", "V25UI50-short-brace",
    "V25UI51-pilot-controls", "V25UI52-pilot-cycle", "V25UI53-pilot-edit",
    "V25UI54-pilot-read", "V25UI55-pilot-reset", "V25UI56-pilot-diameter",
    "V25UI57-pilot-depth", "V25UI58-pilot-loss", "V25UI59-pilot-legacy",
    "V25UI60-screw-controls", "V25UI61-screw-cycle", "V25UI62-screw-edit",
    "V25UI63-screw-read", "V25UI64-screw-reset", "V25UI65-screw-legacy",
    "V25UI66-screw-invalid", "V25UI67-screw-edge", "V25UI68-screw-loss",
    "V25UI69-screw-status", "V25UI70-wiring",
    "V25UI71-diamond-controls", "V25UI72-diamond-limits", "V25UI73-diamond-edit",
    "V25UI74-diamond-read", "V25UI75-diamond-reset", "V25UI76-diamond-legacy",
    "V25UI77-diamond-max", "V25UI78-diamond-spacing", "V25UI79-diamond-wire",
    "V25UI80-diamond-loss", "V25UI81-diamond-boundary", "V25UI82-diamond-clear",
    "V25UI83-diamond-invalid", "V25UI84-diamond-insets", "V25UI85-diamond-gap",
    "V25UI86-diamond-toggle", "V25UI87-diamond-retain", "V25UI88-diamond-dense",
    "V25UI89-frame-guards", "V25UI90-diamond-upgrade", "V25UI91-diamond-disabled",
    "V25UI92-disabled-preview", "V25UI93-disabled-reopen", "V25UI94-toggle-read-reset",
    "V25UI95-toggle-loss",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V25 macro SHA-256 from preflight")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V25UI") for name in base["CHECKS"]) + EXTRA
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
        with tempfile.TemporaryDirectory(prefix="v25-gui-") as temp:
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
                raise ValueError("Missing, duplicated, reordered or failed V25 GUI checks")
            lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
            if (not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                    or sorted(set(lines)) != lines):
                raise ValueError("Invalid V25 session coverage")
            if expected == checks[:11]:
                return report, {}
            artifacts = {"Rebuilt.FCStd": "saved", "preview.png": "preview"}
            if expected == checks[85:]:
                artifacts.update({"Disabled.FCStd": "disabled", "disabled.png": "disabled_preview"})
            return report, {file: pinned(work / file, report[key]) for file, key in artifacts.items()}

    # Keep the immutable 180 second launcher limit for every private build.
    # Share only hashed artifacts and validated results with each new profile.
    report, saved = session(inputs, checks[:11])
    lines = report["coverage"]["executable"]
    seen = set(report["coverage"]["covered"])
    for expected in (checks[11:12], checks[12:31], checks[31:59], checks[59:70], checks[70:85], checks[85:]):
        resume = json.dumps(report, allow_nan=False).encode()
        other, reloaded = session({**inputs, **saved, "build.json": resume}, expected)
        if not saved:
            # Preserve the enabled Solid fixture through every retained V24 check.
            saved = reloaded
            report.update(saved=other["saved"], preview=other["preview"])
        if expected == checks[85:]:
            disabled = reloaded.pop("Disabled.FCStd")
            preview = reloaded.pop("disabled.png")
        if reloaded != saved or other["coverage"]["executable"] != lines:
            raise ValueError("Inconsistent artifacts or executable table")
        if expected == checks[85:]:
            if disabled == saved["Rebuilt.FCStd"] or preview == saved["preview.png"]:
                raise ValueError("Disabled assembly or preview duplicates the enabled one")
            saved = {"Enabled.FCStd": saved["Rebuilt.FCStd"], "enabled.png": saved["preview.png"],
                     "Rebuilt.FCStd": disabled, "preview.png": preview}
            report.update(enabled=report["saved"], enabled_preview=report["preview"],
                          saved=other["disabled"], preview=other["disabled_preview"])
        report["checks"].extend(other["checks"])
        report["resume"] = other.get("resume")
        seen.update(other["coverage"]["covered"])
    del report["resume"]
    report["coverage"]["covered"] = sorted(seen)
    if 100*len(seen) < 96*len(lines):
        raise ValueError(f"Invalid V25 macro coverage {len(seen)}/{len(lines)}, "
                         f"uncovered {sorted(set(lines) - set(seen))}")
    pinned(args.source, base["SOURCE"])
    pinned(args.macro, args.sha256)
    for file, data in saved.items():
        (args.output / file).write_bytes(data)
    (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS V25 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
