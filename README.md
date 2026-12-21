# Baseboard Generator

[![V24 macro line coverage](v24/coverage.svg)](docs/verification.md)
[![FreeCAD checks](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml/badge.svg?branch=main)](https://github.com/Richard-Gnitnub/Baseboard-Generator/actions/workflows/v17.yml)

Run [Baseboard_V24.FCMacro](macro/Baseboard_V24.FCMacro) in FreeCAD 26.3. Select **Upper brace**, then **Build new board**. Use **Save As** to keep the editable assembly. **Read active VarSets** imports an existing board without changing it.

The 900 × 600 × 150 mm board uses 12 mm plywood, 150 mm braces and eight reinforcing diamonds under the 3 × 4 grid. **Reinforcing diamonds** sets the finished width (140 mm) and minimum gap (5 mm). The default frame allows up to **3 longitudinals × 5 crossmembers**, with eleven diamonds. Changing a limit leaves your selected counts alone.

| Upper brace | Collar mount | Parts | Plywood screws |
|---|---|---:|---:|
| Through (default) | Lower brace, leg passes through both | 35 | 96 |
| Solid | Upper brace, leg stops underneath | 35 | 96 |
| Off | Lower brace only | 31 | 88 |

**DiamondParameters** shows pitch limits, the largest clear grid and installed totals. Each plate adds four Ø3.5 × 30 mm screws with Ø4 clearance and Ø8 × 90° countersinks. The default board has 32 diamond screws. The 48 blind Ø2 × 8 mm collar pilots remain separate.

Check all geometry statuses after editing VarSets. The countersinks leave a 2 mm rim at the panel edges. Hardware fit and plywood strength need physical checks.

[Golden V17](reference/Baseboards_v17_Parametric.FCStd) · [Verification](docs/verification.md) · [V24 requirements](v24/contract24.py) · [Engineering decisions](PROJECT_STATE.md)
