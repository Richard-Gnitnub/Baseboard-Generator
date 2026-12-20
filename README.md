# Baseboard Generator

Build an editable plywood frame in FreeCAD 26.3 and compare it with the [original V17 model](reference/Baseboards_v17_Parametric.FCStd). This project is independent of installation-specific layouts.

## Use the generator

1. Download [Baseboard_V17.FCMacro](macro/Baseboard_V17.FCMacro) and open it in FreeCAD's Macro menu.
2. Leave the defaults to reproduce V17, or edit the **Proposed** column. **Read active VarSets** copies the 13 supported inputs from an open V17 board.
3. Select **Build new board**. Each run opens a separate, unsaved document. **Part comparison** shows quantities, unchanged parts and volume differences. A moved part counts as changed.
4. Use **Save As** to keep the result. The saved frame retains native VarSets, sketches, PartDesign history and Draft arrays.

The macro contains the board definitions and works without the original file. The default frame measures 900 × 600 × 150 mm with 12 mm plywood, three longitudinals, four crossmembers and four lower braces. There are 15 parts, or 19 with upper braces enabled.

## Verify a change

The tested Linux environment uses x86-64, CPython 3.12, Xvfb, xauth and the FreeCAD 26.3 Flatpak pinned in [the contract](policy/v17.json). The [workflow](.github/workflows/v17.yml) records the full installation. Keep the checkout clean. Inspect the diff and verify the base before running candidate code.

```bash
git fetch origin main
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-test.txt
base=$(git rev-parse origin/main)
scratch=$(mktemp -d)
git show "$base:policy/preflight.py" > "$scratch/preflight.py"
.venv/bin/python -I "$scratch/preflight.py" --base "$base"
.venv/bin/python -I scripts/verify.py --base "$base" --output "$scratch/results"
```

The command refuses a reused output directory. It writes a fresh board, raw test results, coverage and a receipt tied to the commit, tree, selected base, toolchain and input hashes. Never launch the internal GUI drivers manually. They are for disposable FreeCAD processes only.

## What the checks protect

- The protected base pins the original model, installed V17 macro, embedded definitions, test scripts, test IDs and tolerances. Changing a file and its claimed digest together fails the base check.
- 25 contract tests exercise the package, VarSet defaults, coverage and results. The contract module must retain 100% statement and branch coverage.
- 30 GUI checks run the actual macro both alone and beside the original. The two sessions must exercise at least 96% of executable macro lines. The receipt identifies every uncovered line.
- 16 native checks compare the rebuilt frame with the original, force recomputation, change parameters, save and reopen. Permanent defects include a missing brace, a 0.5 mm shift, a stale array and a lost constraint.
- Each [requirement](policy/v17.json) names its positive, missing and damaged cases. Empty, skipped, duplicated, stale and incomplete results fail verification. Coverage percentages alone cannot approve geometry.

## Review policy

Use a feature branch and an owner-reviewed pull request. The required **V17 frame regression** runs on the proposed merge and validates its exact parents. Review workflow changes explicitly because GitHub reads the workflow from the proposed merge. A green result covers the V17 checks only.

Keep the V17 suite and golden inputs frozen. Develop future generators as separate revisions with their own requirements, tests and checks. Any change to the protected contract needs explicit owner review separate from the change relying on it. Do not refresh a reference from a generated board.

See [project state](PROJECT_STATE.md) for engineering decisions and limitations. Digital checks do not authorise manufacture.
