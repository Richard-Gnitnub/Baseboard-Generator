"""Verify a clean V17 commit and write fresh, out-of-tree evidence."""
import argparse
import datetime
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    return subprocess.run(args, check=True, timeout=600, **kwargs)


def capture(*args):
    return run(*args, stdout=subprocess.PIPE).stdout.decode().strip()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def verify(out, args, receipt):
    python = [sys.executable, "-I", "-B"]
    command = [*python, "policy/preflight.py", "--base", args.base]
    if args.head:
        command.extend(["--head", args.head])
    revision = json.loads(capture(*command))
    receipt.update(revision)
    sys.path.insert(0, str(ROOT / "tests"))
    import contract as c
    policy = c.strict_json(Path("policy/v17.json").read_bytes())
    source, macro = Path(policy["reference"]), Path(policy["macro"])
    c.inspect_package(source.read_bytes(), macro.read_bytes(), policy)
    receipt["package"] = "PASS"
    for tool in ["flatpak", "xvfb-run", "Xvfb", "xauth"]:
        if not shutil.which(tool):
            raise FileNotFoundError(tool + " is required")
    runtime = capture("flatpak", "info", "--show-commit", "org.freecad.FreeCAD")
    if runtime != policy["flatpak"]:
        raise FileNotFoundError("Required FreeCAD Flatpak revision is unavailable")
    receipt["runtime"] = runtime
    import coverage
    if coverage.__version__ != "7.10.7":
        raise FileNotFoundError("Install the pinned coverage wheel")
    receipt["coverage_version"] = coverage.__version__
    os.environ["COVERAGE_FILE"] = str(out / ".coverage")
    cov = [*python, "-m", "coverage"]
    tests = c.strict_json(capture(*cov, "run", "--branch", "--include=*/tests/contract.py",
                                  "tests/test_contract.py"))
    c.require(tests == policy["unit"], "contract test inventory differs")
    dump(out / "unit.json", tests)
    run(*cov, "report", "--show-missing", "--fail-under=100")
    run(*cov, "xml", "-o", str(out / "coverage.xml"))
    receipt["contract_tests"] = len(tests)
    gui = out / "gui"
    run(*python, "tests/run_gui.py", "--macro", macro, "--source", source, "--output", gui)
    ui, opened = [c.strict_json((gui / name).read_bytes()) for name in ("uitest.json", "original-test.json")]
    model = gui / "Rebuilt.FCStd"
    actual = c.sha(model.read_bytes())
    line_stats = c.coverage(policy, ui, opened)
    receipt["macro_lines"] = line_stats
    print("Macro line coverage", line_stats)
    with (out / "native.json").open("xb") as log:
        run(*python, "tests/check_v17.py", model, "--source", source, stdout=log)
    native = c.strict_json((out / "native.json").read_bytes())
    c.verify_reports(policy, ui, opened, native, actual)
    passed = tests + list(native["checks"]) + [row[0] for r in (ui, opened) for row in r["checks"]]
    c.require(len(set(passed)) == len(passed), "duplicate test IDs")
    c.check_features(policy, set(passed))
    c.require(c.sha(model.read_bytes()) == actual and json.loads(capture(*command)) == revision,
              "inputs changed during verification")
    receipt.update(model=actual, tests=passed, features=list(policy["features"]),
                   artifacts={str(p.relative_to(out)): c.sha(p.read_bytes())
                              for p in sorted(out.rglob("*")) if p.is_file() and p.name != ".coverage"})
    print(f"PASS {len(passed)} named checks at {revision['commit']}")


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="trusted full commit SHA, defaults to local origin/main")
    parser.add_argument("--head", help="PR head when testing GitHub's synthetic merge")
    parser.add_argument("--output", type=Path, required=True, help="new directory outside this checkout")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT):
        parser.error("output must be outside this checkout")
    out.mkdir(parents=True, exist_ok=False)
    receipt = dict(status="NOT RUN", started=utc(), run=str(uuid.uuid4()),
                   python=platform.python_version(), physical="NOT RUN", CAM="NOT RUN")
    try:
        args.base = args.base or capture("git", "rev-parse", "origin/main")
        verify(out, args, receipt)
        receipt["status"] = "PASS"
    except (FileNotFoundError, ModuleNotFoundError, subprocess.TimeoutExpired) as exc:
        receipt.update(status="BLOCKED", error=str(exc))
        traceback.print_exc()
    except Exception as exc:
        receipt.update(status="FAIL", error=str(exc))
        traceback.print_exc()
    finally:
        receipt["finished"] = utc()
        dump(out / "receipt.json", receipt)
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
