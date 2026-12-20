# Baseboard Generator

[![V22 macro line coverage](v22/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V22.FCMacro](macro/Baseboard_V22.FCMacro) in FreeCAD 26.3. Select **Upper brace**, then **Build new board**. Use **Save As** to keep the editable assembly. **Read active VarSets** imports an existing board without changing it.

The default frame measures 900 × 600 × 150 mm with 12 mm plywood and 150 mm braces.

| Upper brace | Collar mount | Parts |
|---|---|---:|
| Through (default) | Lower brace, leg passes through both | 27 |
| Solid | Upper brace, leg stops underneath | 27 |
| Off | Lower brace only | 23 |

Each corner has six brace pilots and three per adjacent panel. Edit **Collar pilots** to change the Ø2 × 8 mm defaults. Check the fit and clearance statuses after recomputing.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V22 requirements](v22/contract22.py) · [Engineering decisions](PROJECT_STATE.md)
