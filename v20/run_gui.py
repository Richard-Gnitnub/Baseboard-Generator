"""Exercise the V20 macro using the protected V17 sandbox and V18 input checks."""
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
    "V20UI27-passages", "V20UI28-visible", "V20UI29-links",
    "V20UI30-flush", "V20UI31-accessory-loss", "V20UI32-options",
    "V20UI33-through", "V20UI34-off", "V20UI35-solid", "V20UI36-summary",
    "V20UI37-read", "V20UI38-cycle", "V20UI39-height", "V20UI40-reset",
    "V20UI41-mode-loss", "V20UI42-leg-drift", "V20UI43-upper-cut", "V20UI44-lower-cut",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V20 macro SHA-256 from preflight")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V20UI") for name in base["CHECKS"]) + EXTRA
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
    with tempfile.TemporaryDirectory(prefix="v20-gui-") as temp:
        work = Path(temp).resolve()
        for name, data in inputs.items():
            (work / name).write_bytes(data)
        runtime["run_session"](work, "original-test.json")
        if any((work / name).read_bytes() != data for name, data in inputs.items()):
            raise ValueError("Staged inputs changed during the GUI run")
        report = json.loads((work / "uitest.json").read_bytes())
        if (report["macro"] != args.sha256 or report["source"] != base["SOURCE"]
                or report["driver"] != digest(inputs["Driver.FCMacro"]) or report["tool"] != runtime["TOOL"]):
            raise ValueError("GUI inputs or toolchain differ")
        if [(k, status) for k, status, _ in report["checks"]] != [(k, "PASS") for k in checks]:
            raise ValueError("Missing, duplicated, reordered or failed V20 GUI checks")
        lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
        if (not seen or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                or sorted(set(lines)) != lines or 100*len(seen) < 96*len(lines)):
            raise ValueError(f"Invalid V20 macro coverage {len(seen)}/{len(lines)}, "
                             f"uncovered {sorted(set(lines) - set(seen))}")
        pinned(args.source, base["SOURCE"])
        pinned(args.macro, args.sha256)
        for file, key in (("Rebuilt.FCStd", "saved"), ("preview.png", "preview")):
            (args.output / file).write_bytes(pinned(work / file, report[key]))
        (args.output / "uitest.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"PASS V20 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
