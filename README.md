# Baseboard Generator

[![V26 macro line coverage](v26/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V27.FCMacro](macro/Baseboard_V27.FCMacro) in FreeCAD 26.3. Choose the upper brace and member options, then **Build new board**. Use **Save As** to keep the editable assembly.

## Perimeter former

Select **Former** under **Upper brace or former**. Set **Former width** to the required straight band width. The 20 mm default widens at each corner to carry the Solid collar. Both sets of separate braces disappear. The former is flush with the panels. Only its integral fingers take screws, one at each end of every grid member.

After saving, use `CornerBraceParameters.UpperBraceMode` to switch modes and `FormerParameters.BandWidth` to resize the ring. Check `FormerParameters.GeometryStatus` after edits. The nominal 100 mm insets allow both 20 and 90 mm bands. Changing either member count or inset moves the fingers, seats and screw holes together. Both heights use the same plan limits. Keep the corner rebates clear of the first lap and the inner members clear of the corner extensions. Use **Read active VarSets** to build another board from existing controls.

With the lower grid there is a **51 mm gap** to the former on the example board. No risers or substitute lower supports are fitted. Lower support needs separate review before physical use. The nominal 2 mm countersink rim and plywood edge performance also need physical checks.

## Member and plate options

**Full-height members** and **Reinforcing diamonds** start on. Edit them later in **DiamondParameters** using **FullHeight** and **Enabled**. **Read active VarSets** preserves the half-height grid of V17–V25 boards.

| Full height | Diamonds | Joint on the 150 mm frame |
|---|---|---|
| On | On | 140 mm plate in 12 mm rebates, four flush fingers, 69 mm half-laps |
| On | Off | Plain 75 mm half-laps |
| Off | On | Raised 75 mm members with V25 plates underneath |
| Off | Off | Raised 75 mm members alone |

The 900 × 600 × 150 mm frame uses 12 mm plywood, 150 mm braces and a 3 × 4 grid. Eight plates add 32 screws. The 5 mm minimum gap permits a 3 × 5 grid with eleven plates. Counts include four legs and four collars.

| Upper brace | Collar mount | Parts / screws with plates | Parts / screws without |
|---|---|---:|---:|
| Through (default) | Lower brace | 35 / 96 | 27 / 64 |
| Solid | Upper brace | 35 / 96 | 27 / 64 |
| Off | Lower brace | 31 / 88 | 23 / 56 |
| Former | Integral corner | 28 / 86 | 20 / 54 |

Check every geometry status after editing VarSets. The fingered joint requires 140 mm diamonds and 12 mm ply. Physical fit, strength and CAM remain unverified.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V26 requirements](v26/contract26.py) · [V27 measurements](v27/native27.py) · [Engineering decisions](PROJECT_STATE.md)
