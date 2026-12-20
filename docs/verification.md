# Reproduce the checks

Run the [protected workflow](../.github/workflows/v17.yml) on a clean feature branch. The owner reviews the pull request before merge. The required job is **V17 frame regression**. It runs every revision from V17 to V22 on one commit. Pull requests also check both parents of the proposed merge. Keep policy reviews separate from the design changes they govern.

## Local run

Use the pinned FreeCAD 26.3 Flatpak, CPython 3.12 on Linux x86-64, Xvfb, xauth and Mesa as specified in the workflow. Inspect the independent base and the diff before running candidate code. Run from the repository root.

```bash
set -euo pipefail
git fetch origin main
base=$(git rev-parse origin/main)
out=$(mktemp -d)
git show "$base:policy/preflight.py" > "$out/base.py"
python3 -I "$out/base.py" --base "$base"
python3 -m venv "$out/venv"
python="$out/venv/bin/python"
"$python" -m pip install --only-binary=:all: --require-hashes -r requirements-test.txt
for version in 17 18 19 20 21 22
do
  check="v$version/verify.py"
  if [ "$version" = 17 ]; then check=scripts/verify.py; fi
  dbus-run-session -- "$python" -I -B "$check" --base "$base" --output "$out/v$version"
done
```

Never start internal drivers in a desktop session. Each verifier launches disposable FreeCAD processes and requires a new output directory. For a historical release, use the independently reviewed base of that revision.

## Read the evidence

Each artifact contains a machine-readable `receipt.json` with status, commit, tree, inputs, tests and coverage. Compare all six receipts with the same Git SHA. Check the [V17 policy](../policy/v17.json) and [V22 requirements](../v22/contract22.py) for the expected inventory and defect cases.

| Suite | Checks | Main comparison |
|---|---:|---|
| [V17](../scripts/verify.py) | 71 | Golden board and native definitions |
| [V18](../v18/verify.py) | 57 | End panels and clearances |
| [V19](../v19/verify.py) | 68 | Installed legs and locked collar geometry |
| [V20](../v20/verify.py) | 90 | Upper brace modes, slots and passages |
| [V21](../v21/verify.py) | 114 | Collar orientation, height and bearing |
| [V22](../v22/verify.py) | 148 | Blind pilot controls, geometry and mode changes |

The README coverage badge reports executed V22 macro lines in isolated GUI checks. The verifier renders it from the measured line counts and rejects stale artwork. The workflow retains the SVG, XML contract coverage and complete missing-line list. The minimum is 96% for macro lines and 100% for the acceptance contract including branches. These percentages measure software execution. Physical fit, loads, fasteners and CAM need separate validation.

Use the original [V17 macro](../macro/Baseboard_V17.FCMacro) to reproduce the reference. The supplied [V17 model](../reference/Baseboards_v17_Parametric.FCStd) and all previously approved generator revisions stay frozen. Never derive a reference from a candidate.
