# Baseboard Generator

[![V26 macro line coverage](v26/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V26.FCMacro](macro/Baseboard_V26.FCMacro) in FreeCAD 26.3. Choose the upper brace and member options, then **Build new board**. Use **Save As** to keep the editable assembly.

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

Check every geometry status after editing VarSets. The fingered joint requires 140 mm diamonds and 12 mm ply. Physical fit, strength and CAM remain unverified.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V26 requirements](v26/contract26.py) · [Engineering decisions](PROJECT_STATE.md)
