# Reproduce the checks

Run the [protected workflow](../.github/workflows/v17.yml) on a clean feature branch. The owner reviews the pull request before merge. The required job is **V17 frame regression**. It runs every revision from V17 to V27 on one commit. Pull requests also check both parents of the proposed merge. Keep policy reviews separate from the design changes they govern.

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
for version in 17 18 19 20 21 22 23 24 25 26 27
do
  check="v$version/verify.py"
  if [ "$version" = 17 ]; then check=scripts/verify.py; fi
  dbus-run-session -- "$python" -I -B "$check" --base "$base" --output "$out/v$version"
done
```

Never start internal drivers in a desktop session. Each verifier launches disposable FreeCAD processes and requires a new output directory. For a historical release, use the independently reviewed base of that revision.

## Read the evidence

Each artifact contains a machine-readable `receipt.json` with status, commit, tree, inputs, tests and coverage. Compare all eleven receipts with the same Git SHA. Check the [V17 policy](../policy/v17.json) and [V27 requirements](../v27/verify.py) for the expected inventory and defect cases.

| Suite | Checks | Main comparison |
|---|---:|---|
| [V17](../scripts/verify.py) | 71 | Golden board and native definitions |
| [V18](../v18/verify.py) | 57 | End panels and clearances |
| [V19](../v19/verify.py) | 68 | Installed legs and locked collar geometry |
| [V20](../v20/verify.py) | 90 | Upper brace modes, slots and passages |
| [V21](../v21/verify.py) | 114 | Collar orientation, height and bearing |
| [V22](../v22/verify.py) | 148 | Blind pilot controls, geometry and mode changes |
| [V23](../v23/verify.py) | 196 | Plywood screw controls, installed countersinks and receiving material |
| [V24](../v24/verify.py) | 266 | Diamond spacing, clear grids, installed plates and screw paths |
| [V25](../v25/verify.py) | 331 | Optional reinforcement, saved switch, unchanged frame and independent limits |
| [V26](../v26/verify.py) | 194 | Full-height members, through fingers, relieved slots and local half-laps |
| [V27](../v27/verify.py) | 73 | Flush former, 14 finger screws, corner seat limits and both saved grid heights |

The eleven suites run 1,608 named checks. Every revision uses its own immutable input manifest. For V23 compare the [approved centres](../v23/positions.csv) with each of the three installed configurations. The 70 GUI cases, 46 native cases and 80 defect cases cover 35 requirements. The GUI test exercises a five-longitudinal build with wiring clearance at 750 mm and rejects the 650 mm wiring conflict. V22 and earlier retain the original 650 mm case.

V24 retains those 744 checks. Its 85 GUI, 61 native and 120 defect cases cover 47 requirements. Test pitch ceilings separately from clear member counts. Check the 948/949 mm length threshold, a 4 × 4 overlap, the 1,000 × 720 mm wiring conflict, the 95 mm inset exclusion and a 2 × 2 layout clear of all braces. Reopen the saved assembly, resize the grid and plates, check all three brace options and restore the original. The native checks compare actual solids, hole centres, attachment, material around the shanks, access and spacing with independently calculated positions.

V25 adds 95 GUI, 76 native and 160 defect checks across 59 requirements. The V25 artifact contains two Solid boards. Compare `gui/Rebuilt.FCStd` (disabled) with `gui/Enabled.FCStd` and their separate previews. Verify the hashes and check `without_diamonds` and `diamonds` for all three upper brace modes. A disabled frame must lose only its plates and their four screws per plate. Compare actual solids and countersinks against the saved totals. Reopen with a custom 120 mm width and 10 mm gap, re-enable and compare the fitted members. A 4 × 4 grid with 140 mm plates must be blocked when enabled. The frame alone must still reject wiring and fixing conflicts.

V26 retains all 1,341 checks. Its 107 GUI, 23 native and 64 defect cases cover 19 requirements. Reopen the delivered Solid board and force every object to recompute. Check actual member profiles, 32 finger tips, 32 relieved slots, 16 plate contacts, brace seats, 48 pilots and 96 screw paths. Exercise Through, Solid and Off, edit the height to 155 mm, reopen with plates removed, fit eleven plates, try the unsafe 100 mm width, switch back to the V25 grid and restore full height. Permanent cases remove and displace fingers and slots, damage the lap and rebate, fill a lower brace seat, shorten an upper seat by 1 mm, and substitute controls or stale evidence.

V27 retains all 1,535 earlier checks. The isolated sessions create `Full.FCStd` and `Lower.FCStd` with separate PNG previews. The native worker reopens both, forces recomputation and verifies the complete installed geometry. Count the 40 frame, 14 former and 32 plate screws independently. Verify 48 collar pilots, all four contact sets, 86 shank gauges and the absence of separate braces and old seats. Exercise both member heights, a fifth crossmember, different insets, width changes through the corner transition, a blocked width, all earlier brace modes and an edited board saved without plates. The V27 receipt records GUI line coverage and contract coverage. Its checks include absent and damaged examples on disposable copies.

The README coverage badge reports executed V26 macro lines in isolated GUI checks. The verifier renders it from the measured line counts and rejects stale artwork. The workflow retains the SVG, XML contract coverage and complete missing-line list. The minimum is 96% for macro lines and 100% for the acceptance contract including branches. These percentages measure software execution. Physical fit, loads, fasteners and CAM need separate validation.

Use the original [V17 macro](../macro/Baseboard_V17.FCMacro) to reproduce the reference. The supplied [V17 model](../reference/Baseboards_v17_Parametric.FCStd) and all previously approved generator revisions stay frozen. Never derive a reference from a candidate.
