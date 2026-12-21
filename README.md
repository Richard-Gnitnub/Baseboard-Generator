# Baseboard Generator

[![V25 macro line coverage](v25/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V25.FCMacro](macro/Baseboard_V25.FCMacro) in FreeCAD 26.3. Choose **Upper brace** and **Reinforcing diamonds**, then **Build new board**. Use **Save As** to keep the editable assembly.

Diamonds start **on**. To change an existing V25 board, toggle **DiamondParameters → Enabled**. Switching off keeps the grid, width and gap. **Read active VarSets** imports those settings without editing the source. V24 boards load with diamonds on.

The 900 × 600 × 150 mm board uses 12 mm plywood, 150 mm braces and a 3 × 4 grid. Counts below include four legs and four collars. Each cell lists **parts / plywood screws**.

| Upper brace | Collar mount | Diamonds on | Diamonds off |
|---|---|---:|---:|
| Through (default) | Lower brace, leg passes through both | 35 / 96 | 27 / 64 |
| Solid | Upper brace, leg stops underneath | 35 / 96 | 27 / 64 |
| Off | Lower brace only | 31 / 88 | 23 / 56 |

Eight 140 mm diamonds add 32 Ø3.5 × 30 mm screws. With a 5 mm minimum gap the largest clear grid is **3 × 5** with eleven plates. When disabled, zero diamond limits mean inactive. Frame clearance checks and all 48 Ø2 × 8 mm collar pilots remain in place.

Check every geometry status after editing VarSets. Hardware fit and plywood strength need physical checks.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V25 requirements](v25/contract25.py) · [Engineering decisions](PROJECT_STATE.md)
