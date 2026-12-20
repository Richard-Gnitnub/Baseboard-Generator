"""Run the approved V17 macro twice in disposable FreeCAD sessions.

Invoke only after the independent package check. Requires Linux, Flatpak
org.freecad.FreeCAD 26.3, Xvfb, xvfb-run and xauth on PATH. No open desktop
document, real FreeCAD profile or working copy is mounted into the test.
"""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import tempfile
from pathlib import Path

SOURCE = "603a4668cd4173362226b188256ab033520242fe4bcdd12ac2a8eb46f8d6eed0"
MACRO = "cb9e0c2e56d05b83c0beb470e895b701f5d598456add2949a78e3f666ee1846c"
TOOL = ["26", "3", "0", "49480 (Git)"]
DRIVER = Path(__file__).resolve().parent / "gui" / "driver.py"
SUITES = {
    "uitest.json": (
        "UI01-standalone", "UI02-controls", "UI03-invalid-length",
        "UI04-invalid-inset", "UI05-count-min", "UI06-build",
        "UI07-default-summary", "UI08-delta", "UI09-variant",
        "UI10-isolation", "UI11-moved-braces", "UI12-reset", "UI13-read",
        "UI14-failed-build-cleanup", "UI15-reopen-parametric", "UI16-visible",
        "UI17-close", "UI18-complete-camera",
        "UI19-zero-ply", "UI20-shallow-frame", "UI21-precision",
        "UI22-foreign-document", "UI23-no-document",
    ),
    "original-test.json": (
        "OPEN01-original", "OPEN02-read-original", "OPEN03-compare-passages",
        "OPEN04-original-unchanged", "OPEN05-measured-ply",
        "OPEN06-upper-braces", "OPEN07-hash",
    ),
}

# FreeCAD inherits the launcher's PID through exec. The driver refuses to
# close anything unless this PID, isolated HOME, run path and arguments match.
START = """
set -eu
export V17_GUI_PID=$$ V17_GUI_ROOT="$1" V17_GUI_REPORT="$2"
export HOME="$1/profile"
export XDG_CONFIG_HOME="$HOME/config" XDG_CACHE_HOME="$HOME/cache" XDG_DATA_HOME="$HOME/data"
export QT_QPA_PLATFORM=xcb LIBGL_ALWAYS_SOFTWARE=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_DATA_HOME"
cd "$1"
shift 2
exec /app/bin/FreeCAD "$@"
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(filename, record, macro_hash):
    if (record["macro"] != macro_hash or record["source"] != SOURCE
            or record["tool"] != TOOL or record["driver"] != digest(DRIVER.read_bytes())):
        raise ValueError(f"{filename} differs from the expected inputs or toolchain")
    actual = [(name, status) for name, status, detail in record["checks"]]
    if actual != [(name, "PASS") for name in SUITES[filename]]:
        raise ValueError(f"{filename} contains missing, reordered, duplicate or failed checks")


def run_session(work, filename):
    inputs = [work / "Measure.FCMacro", work / "Baseboard_V17.FCMacro", work / "Driver.FCMacro"]
    if filename == "original-test.json":
        inputs.insert(0, work / "Original.FCStd")
    command = [
        "xvfb-run", "--auto-servernum", "--server-args=-screen 0 1800x1080x24 -nolisten tcp +extension GLX",
        "flatpak", "run", "--sandbox", "--socket=x11", f"--filesystem={work}",
        "--command=sh", "org.freecad.FreeCAD", "-c", START, "sh", work, filename, *inputs,
    ]
    with (work / "session.log").open("w+") as log:
        with subprocess.Popen(command, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                              start_new_session=True) as process:
            try:
                code = process.wait(timeout=180)
            except BaseException:
                # Only the new Xvfb session belongs to this test.
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                raise
        if code:
            error = work / "failure.txt"
            log.seek(0)
            details = error.read_text() if error.is_file() else log.read()
            raise RuntimeError(f"{filename} failed ({code})\n{details[-3000:]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("macro", "source", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    args = parser.parse_args()
    inputs = {
        "Original.FCStd": args.source.read_bytes(),
        "Baseboard_V17.FCMacro": args.macro.read_bytes(),
        "Driver.FCMacro": DRIVER.read_bytes(),
        "Measure.FCMacro": DRIVER.with_name("measure.py").read_bytes(),
    }
    if digest(inputs["Original.FCStd"]) != SOURCE:
        raise ValueError("Source is not the approved V17 model")
    macro_hash = digest(inputs["Baseboard_V17.FCMacro"])
    if macro_hash != MACRO:
        raise ValueError("Unreviewed V17 macro bytes")
    args.output.mkdir(parents=True, exist_ok=False)
    for filename, expected in SUITES.items():
        with tempfile.TemporaryDirectory(prefix="v17-gui-") as temp:
            work = Path(temp).resolve()
            for name, data in inputs.items():
                (work / name).write_bytes(data)
            run_session(work, filename)
            if any((work / n).read_bytes() != data for n, data in inputs.items()):
                raise ValueError("A staged input changed during testing")
            report = json.loads((work / filename).read_bytes())
            validate(filename, report, macro_hash)
            if filename == "uitest.json":
                rebuilt = (work / "Rebuilt.FCStd").read_bytes()
                if not rebuilt or digest(rebuilt) != report["saved"]:
                    raise ValueError("Rebuilt model is missing or changed")
                (args.output / "Rebuilt.FCStd").write_bytes(rebuilt)
            (args.output / filename).write_text(json.dumps(report, indent=2) + "\n")
            print(f"PASS {filename} ({len(expected)} checks)", flush=True)
    if digest(args.source.read_bytes()) != SOURCE or digest(args.macro.read_bytes()) != macro_hash:
        raise ValueError("The original source or macro changed during testing")


if __name__ == "__main__":
    main()
