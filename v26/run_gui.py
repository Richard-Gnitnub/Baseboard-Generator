"""Exercise the V26 macro using the protected V17 sandbox and V18 input checks."""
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
    "V26UI27-passages", "V26UI28-visible", "V26UI29-links",
    "V26UI30-flush", "V26UI31-accessory-loss", "V26UI32-options",
    "V26UI33-through", "V26UI34-off", "V26UI35-solid", "V26UI36-summary",
    "V26UI37-read", "V26UI38-cycle", "V26UI39-height", "V26UI40-reset",
    "V26UI41-mode-loss", "V26UI42-leg-drift", "V26UI43-upper-cut", "V26UI44-lower-cut",
    "V26UI45-solid-flanges", "V26UI46-seat-cycle", "V26UI47-seat-height",
    "V26UI48-seat-loss", "V26UI49-rotation-loss", "V26UI50-short-brace",
    "V26UI51-pilot-controls", "V26UI52-pilot-cycle", "V26UI53-pilot-edit",
    "V26UI54-pilot-read", "V26UI55-pilot-reset", "V26UI56-pilot-diameter",
    "V26UI57-pilot-depth", "V26UI58-pilot-loss", "V26UI59-pilot-legacy",
    "V26UI60-screw-controls", "V26UI61-screw-cycle", "V26UI62-screw-edit",
    "V26UI63-screw-read", "V26UI64-screw-reset", "V26UI65-screw-legacy",
    "V26UI66-screw-invalid", "V26UI67-screw-edge", "V26UI68-screw-loss",
    "V26UI69-screw-status", "V26UI70-wiring",
    "V26UI71-diamond-controls", "V26UI72-diamond-limits", "V26UI73-diamond-edit",
    "V26UI74-diamond-read", "V26UI75-diamond-reset", "V26UI76-diamond-legacy",
    "V26UI77-diamond-max", "V26UI78-diamond-spacing", "V26UI79-diamond-wire",
    "V26UI80-diamond-loss", "V26UI81-diamond-boundary", "V26UI82-diamond-clear",
    "V26UI83-diamond-invalid", "V26UI84-diamond-insets", "V26UI85-diamond-gap",
    "V26UI86-diamond-toggle", "V26UI87-diamond-retain", "V26UI88-diamond-dense",
    "V26UI89-frame-guards", "V26UI90-diamond-upgrade", "V26UI91-diamond-disabled",
    "V26UI92-disabled-preview", "V26UI93-disabled-reopen", "V26UI94-toggle-read-reset",
    "V26UI95-toggle-loss",
    "V26UI96-height-default", "V26UI97-height-toggle", "V26UI98-height-guards",
    "V26UI99-height-upgrade", "V26UI100-height-build", "V26UI101-height-members",
    "V26UI102-height-fingers", "V26UI103-height-preview", "V26UI104-height-reopen",
    "V26UI105-height-read", "V26UI106-height-loss", "V26UI107-height-driver",
)


def distinct(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Repeated GUI evidence key")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Reviewed V26 macro SHA-256 from preflight")
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--joint-only", action="store_true")
    phase.add_argument("--complete", metavar="JOINT_SHA256")
    args = parser.parse_args()
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PIN:
        raise ValueError("Unreviewed V18 test utilities")
    base = runpy.run_path(str(PREVIOUS))
    pinned, digest = base["pinned"], base["digest"]
    checks = tuple(name.replace("V18UI", "V26UI") for name in base["CHECKS"]) + EXTRA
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
    if not args.complete:
        args.output.mkdir(parents=True, exist_ok=False)

    def session(files, expected):
        with tempfile.TemporaryDirectory(prefix="v26-gui-") as temp:
            work = Path(temp).resolve()
            for name, data in files.items():
                (work / name).write_bytes(data)
            runtime["run_session"](work, "original-test.json")
            if any((work / name).read_bytes() != data for name, data in files.items()):
                raise ValueError("Staged inputs changed during the GUI run")
            report = json.loads((work / "uitest.json").read_bytes(), object_pairs_hook=distinct)
            if (report["macro"] != args.sha256 or report["source"] != base["SOURCE"]
                    or report["driver"] != digest(inputs["Driver.FCMacro"]) or report["tool"] != runtime["TOOL"]):
                raise ValueError("GUI inputs or toolchain differ")
            if [(k, status) for k, status, _ in report["checks"]] != [(k, "PASS") for k in expected]:
                raise ValueError("Missing, duplicated, reordered or failed V26 GUI checks")
            lines, seen = (report["coverage"][k] for k in ("executable", "covered"))
            if (not seen or any(type(i) is not int or i <= 0 for i in lines + seen)
                    or not set(seen) <= set(lines) or sorted(set(seen)) != seen
                    or sorted(set(lines)) != lines):
                raise ValueError("Invalid V26 session coverage")
            if expected == checks[:11]:
                return report, {}
            artifacts = {"Rebuilt.FCStd": "saved", "preview.png": "preview"}
            if expected == checks[85:95]:
                artifacts.update({"Disabled.FCStd": "disabled", "disabled.png": "disabled_preview"})
            return report, {file: pinned(work / file, report[key]) for file, key in artifacts.items()}

    # Keep the immutable 180 second launcher limit for every private build.
    # Share only hashed artifacts and validated results with each new profile.
    # Start with the requested full-height Solid assembly. A second fresh
    # profile reopens those exact bytes before any destructive fault tests.
    joint = args.output / "joint.json"
    if args.complete:
        full, reopened = json.loads(pinned(joint, args.complete), object_pairs_hook=distinct)
        delivery = {name: pinned(args.output / name, full[key])
                    for name, key in (("Rebuilt.FCStd", "saved"), ("preview.png", "preview"))}
        for result, expected in ((full, checks[95:103]), (reopened, checks[103:])):
            if (result["source"] != base["SOURCE"] or result["macro"] != args.sha256
                    or result["driver"] != digest(inputs["Driver.FCMacro"]) or result["tool"] != runtime["TOOL"]
                    or result["saved"] != full["saved"] or result["preview"] != full["preview"]
                    or [(k, status) for k, status, _ in result["checks"]] != [(k, "PASS") for k in expected]):
                raise ValueError("Mismatched joint evidence")
    else:
        full, delivery = session({**inputs, "full.json": b"{}"}, checks[95:103])
        reopened, observed = session({**inputs, **delivery, "full.json": json.dumps(full, allow_nan=False).encode()},
                                     checks[103:])
        if delivery != observed:
            raise ValueError("Changed full-height model or preview")
        for file, data in delivery.items():
            (args.output / file).write_bytes(data)
        joint.write_text(json.dumps([full, reopened], allow_nan=False))
        if args.joint_only:
            return

    # Independently exercise all retained paths with full height switched off.
    report, saved = session(inputs, checks[:11])
    lines = report["coverage"]["executable"]
    seen = set(report["coverage"]["covered"])
    for expected in (checks[11:12], checks[12:31], checks[31:41], checks[41:59],
                     checks[59:70], checks[70:85], checks[85:95]):
        resume = json.dumps(report, allow_nan=False).encode()
        other, reloaded = session({**inputs, **saved, "build.json": resume}, expected)
        if not saved:
            # Preserve the enabled Solid fixture through every retained V24 check.
            saved = reloaded
            report.update(saved=other["saved"], preview=other["preview"])
        if expected == checks[85:95]:
            disabled = reloaded.pop("Disabled.FCStd")
            preview = reloaded.pop("disabled.png")
        if reloaded != saved or other["coverage"]["executable"] != lines:
            raise ValueError("Inconsistent artifacts or executable table")
        if expected == checks[85:95]:
            if disabled == saved["Rebuilt.FCStd"] or preview == saved["preview.png"]:
                raise ValueError("Disabled assembly or preview duplicates the enabled one")
            if delivery["Rebuilt.FCStd"] in (disabled, saved["Rebuilt.FCStd"]) or delivery["preview.png"] in (
                    preview, saved["preview.png"]):
                raise ValueError("Full-height assembly or preview duplicates a half-height comparison")
        report["checks"].extend(other["checks"])
        report["resume"] = other.get("resume")
        seen.update(other["coverage"]["covered"])
    del report["resume"]
    for result in (full, reopened):
        if result["coverage"]["executable"] != lines:
            raise ValueError("Mismatched full-height executable table")
        seen.update(result["coverage"]["covered"])
        report["checks"].extend(result["checks"])
    report.update(saved=full["saved"], preview=full["preview"])
    report["coverage"]["covered"] = sorted(seen)
    if 100*len(seen) < 96*len(lines):
        raise ValueError(f"Invalid V26 macro coverage {len(seen)}/{len(lines)}, "
                         f"uncovered {sorted(set(lines) - set(seen))}")
    pinned(args.source, base["SOURCE"])
    pinned(args.macro, args.sha256)
    pinned(HERE / "gui/driver.py", report["driver"])
    for file, key in (("Rebuilt.FCStd", "saved"), ("preview.png", "preview")):
        pinned(args.output / file, report[key])
    (args.output / "uitest.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
    print(f"PASS V26 GUI, {len(checks)} checks, {len(seen)}/{len(lines)} executable lines")


if __name__ == "__main__":
    main()
