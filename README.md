# Baseboard Generator

Build an editable plywood frame in FreeCAD 26.3 and compare it with the [original V17 model](reference/Baseboards_v17_Parametric.FCStd). This project is independent of installation-specific layouts.

## V21 collar seating

Run [Baseboard_V21.FCMacro](macro/Baseboard_V21.FCMacro) in FreeCAD 26.3. Select **Solid** under **Upper brace**, then **Build new board**. For an existing V20 design, use **Read active VarSets** first. The new board uses the same V17 side collars at all four corners.

| Upper brace | Flange contact | Default assembly |
|---|---|---|
| Solid | Underside of the upper brace | Flange and leg end at Z 138 mm. The collar clears the lower brace by 16 mm. |
| Through (default) | Top of the lower brace | Flange at Z 12 mm. The leg passes through both braces. |
| Off | Top of the lower brace | Flange at Z 12 mm. No upper brace or upper wall slots. |

Changing `CornerBraceParameters.UpperBraceMode` in a saved V21 board updates collar height and rotation together. In Solid, the triangular brace must cover the full 70 × 70 mm flange envelope. The minimum brace leg is 140 mm. The 150 mm default gives 10 mm spare along the brace leg. A shorter Solid brace triggers a warning in **Corner fit A** if `FlangeMargin` falls below zero. The GUI blocks the invalid build. This check applies only to Solid.

## V20 upper brace options

Run [Baseboard_V20.FCMacro](macro/Baseboard_V20.FCMacro) in FreeCAD 26.3. Choose **Upper brace** and click **Build new board**. The option applies to all four corners. To change a saved assembly, open **12 - Corner brace and grid options (edit here)**, change `UpperBraceMode` and recompute. **Read active VarSets** copies a board's values into the dialog. **Reset to V20** selects Through. The comparison tab describes the last build.

| Upper brace | Default board | Leg and wall slots |
|---|---|---|
| Off | 23 parts | No upper braces or upper wall slots. The leg passes through the lower brace. |
| Through | 27 parts | Both notches open. Both slot sets present. Use this V19 default for an intermediate deck. |
| Solid | 27 parts | The upper brace is a continuous panel with the same tabs. The leg ends at its underside. Use on the top deck. |

The lower passage remains open in every mode. The locked leg is a 200 mm fit reference. In Solid its top follows the frame height minus the plywood thickness. At the default dimensions, its top is at Z 138 mm and its bottom at Z −62 mm. The leg axis, side collar and fixings stay in the same horizontal positions. The side panels are translucent and the upper faces are opaque for inspection.

V17 to V19 upper switches import as Off or Through. V20 rejects an invalid selector and prevents builds with blocked lower passages. Read the live **Corner fit A** and **End panel fixings** statuses after manual edits. FreeCAD allows saving an invalid manual edit. The macro creates a new board and leaves the source file alone.

## V19 complete assembly

Run [Baseboard_V19.FCMacro](macro/Baseboard_V19.FCMacro) in FreeCAD 26.3. Choose **Reset to V19** and **Build new board** for the approved placement A. Both brace layers and all leg passages start enabled. The outer panels and upper braces are translucent to expose the corner joints. Use **Save As** to keep the assembly.

**Complete baseboard** contains 19 plywood parts, four 200 mm reference legs and four side collars. Each collar seats on the lower brace, flush against two inside walls. The leg axis sits 20.1 mm from both walls. The plywood has 41.2 mm open notches and matching tab slots. The spare top collar is a hidden reference, excluded from the 27 installed parts. The leg and both collar geometries are locked to the V17 originals. The 150 mm end fixing setback remains independent.

**Read active VarSets** copies the board inputs, including the upper brace choice. Board length, width and plywood thickness drive the positions. Inspect **Corner fit A** and **End panel fixings** after edits. V19 requires open passages. For a plywood-only assembly use V18. The comparison tab compares installed parts with the original 15-part V17 frame.

## V18 end panel fixings

Run [Baseboard_V18.FCMacro](macro/Baseboard_V18.FCMacro) in FreeCAD 26.3. Use **Build new board** to generate an unsaved frame. **Read active VarSets** imports the 13 original controls and uses 150 mm for a V17 source. A V18 source also supplies the setback. **Reset to V18** restores all 14 defaults. The comparison column always uses V17.

In the saved model open **13 - End panel fixings (edit here)**. Edit **Setback** and recompute. Both ends follow this distance from each outside edge. The default centres on a 600 mm panel are 150 and 450 mm. Mating boards need matching centres. A 50 mm V17 panel will not align with the V18 pattern.

The GUI disables generation on a clearance failure. Direct FreeCAD edits retain the requested value and update **GeometryStatus** and signed gaps. Check status after recomputing. A nonpositive gap fails, with 0.000001 mm tolerance. The setback never moves automatically. The Ø20 × 80 mm gauge checks a straight approach from the inside panel face. Actual hardware and tool fit remain unverified.

## Reproduce the V17 reference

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
.venv/bin/python -I scripts/verify.py --base "$base" --output "$scratch/v17"
.venv/bin/python -I -B v18/verify.py --base "$base" --output "$scratch/v18"
.venv/bin/python -I -B v19/verify.py --base "$base" --output "$scratch/v19"
.venv/bin/python -I -B v20/verify.py --base "$base" --output "$scratch/v20"
.venv/bin/python -I -B v21/verify.py --base "$base" --output "$scratch/v21"
```

Each command refuses a reused output directory. Each writes a fresh board, raw test results, coverage and a receipt tied to the commit, tree, selected base, toolchain and input hashes. Never launch the internal GUI drivers manually. They are for disposable FreeCAD processes only.

## What the checks protect

- The protected base pins the original model, installed V17 macro, embedded definitions, test scripts, test IDs and tolerances. Changing a file and its claimed digest together fails the base check.
- 25 contract tests exercise the package, VarSet defaults, coverage and results. The contract module must retain 100% statement and branch coverage.
- 30 GUI checks run the actual macro both alone and beside the original. The two sessions must exercise at least 96% of executable macro lines. The receipt identifies every uncovered line.
- 16 native checks compare the rebuilt frame with the original, force recomputation, change parameters, save and reopen. Permanent defects include a missing brace, a 0.5 mm shift, a stale array and a lost constraint.
- Each [requirement](policy/v17.json) names its positive, missing and damaged cases. Empty, skipped, duplicated, stale and incomplete results fail verification. Coverage percentages alone cannot approve geometry.

V18 adds [six requirements](v18/acceptance.py) with 26 GUI checks, 15 native checks and 16 permanent input or evidence defects. The native test fills only the old fixing patterns on a copy of V17, then cuts the expected geometry independently and compares both placed ends. It uses the original legs and collars as test obstacles. The V18 acceptance module requires 100% line and branch coverage. The GUI test requires at least 96% of the V18 macro's executable lines.

V19 adds [eight requirements](v19/contract19.py) and 68 checks. The package test compares the three embedded accessory solids byte for byte with V17, even if the claimed checksums are replaced. FreeCAD checks local geometry, placed solids, actual flange contact, passages, wiring and the full reopened assembly. Negative cases include a missing brace, a shifted collar, an altered bore and a severed placement expression. V19 retains the 100% acceptance coverage and 96% macro line coverage gates.

V20 adds [12 requirements](v20/contract20.py) with 44 GUI checks, 21 native checks and 25 defect cases. The GUI delivers a saved Solid board. Native checks compare the profiles with the original V17 pad, the corresponding wall slots, the V18 fixing pattern and the V19 stock. They exercise all modes, a height change, recomputation and reopening. The tests detect damage to geometry, selection order, expression links, test inventory and evidence. The V20 acceptance contract requires 100% statement and branch coverage. The actual macro must exercise at least 96% of its pinned executable line table.

V21 adds [five flange requirements](v21/contract21.py) to the V20 requirements. Its 50 GUI, 28 native and 36 defect checks measure flange area, position, both wall seats and clearance after mode changes and reopening. They reject an upside-down collar with the same overall bounds, a 0.2 mm gap or intrusion, severed placement expressions and partial flange support. The same 100% contract and 96% macro coverage gates apply.

## Review policy

Use a feature branch and an owner-reviewed pull request. The required **V17 frame regression** runs on the proposed merge and validates its exact parents. Review workflow changes explicitly because GitHub reads the workflow from the proposed merge. The required job runs V17 through V21. All five receipts must pass on the same commit. Each revision preserves its predecessors. After the first review of a revision, builds compare its generator and checks with the protected base before execution.

Keep the V17 suite and golden inputs frozen. Develop future generators as separate revisions with their own requirements, tests and checks. Any change to the protected contract needs explicit owner review separate from the change relying on it. Do not refresh a reference from a generated board.

See [project state](PROJECT_STATE.md) for engineering decisions and limitations. Digital checks do not authorise manufacture.
