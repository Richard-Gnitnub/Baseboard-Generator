# Baseboard Generator

[![V23 macro line coverage](v23/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V23.FCMacro](macro/Baseboard_V23.FCMacro) in FreeCAD 26.3. Select **Upper brace**, then **Build new board**. Use **Save As** to keep the editable assembly. **Read active VarSets** imports an existing board without changing it.

The default frame measures 900 × 600 × 150 mm with 12 mm plywood and 150 mm braces.

| Upper brace | Collar mount | Parts | Plywood screws |
|---|---|---:|---:|
| Through (default) | Lower brace, leg passes through both | 27 | 64 |
| Solid | Upper brace, leg stops underneath | 27 | 64 |
| Off | Lower brace only | 23 | 56 |

**Plywood screws** controls Ø3.5 × 30 mm fixings, Ø4 clearance holes, Ø8 × 90° countersinks and three position offsets. The 18 mm reach is checked against the receiving plywood. Receivers remain uncut. **Collar pilots** retains its own 48 blind Ø2 × 8 mm holes.

Check all geometry statuses after editing VarSets. The countersinks leave a 2 mm rim at the panel edges. Hardware fit and plywood strength need physical checks.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V23 requirements](v23/contract23.py) · [Engineering decisions](PROJECT_STATE.md)
