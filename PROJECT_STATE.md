# Project state

The owner selected the original V17 as the golden reference. This repository is independent of the Maryport installation. The root commit `afac64ada0745d0b0fb216d0ca687c2eb3af5bfd` contains the owner-supplied model, verification contract and input checker. It is the independent base for the first development branch.

The first review covers the standalone generator and V17 regressions. The installed macro and source document are unchanged. The project is a static plywood frame. Room context, separate legs, collars and CAM are outside this generator. The source includes accessory records that drive the brace passages. The original document's historical V16 notes do not define V17 quantities.

The reference has 15 assembled solids, 438 faces, 46 contacting pairs and no solid overlaps. The 900 × 600 × 150 mm frame has a volume of 9,962,986.562324 mm³. Compare geometry in assembly coordinates, including position. The length and volume tolerances are 0.000001 mm and 0.000001 mm³ respectively. Edited comparison cases include the 21-part variant at 1,000 × 650 mm, passages disabled and a return to the original. A 9 mm plywood trial exercises a parameter change only.

This record describes scope and decisions. The exact-commit results live in the verification receipt and GitHub Actions artifacts. Check the current PR head and prospective merge before approving a change. The initial branch has no manufacturing approval. Physical checks and CAM remain NOT RUN.

## V18 end panel revision

The owner approved 150 mm from each outside side edge to the two fixing centres on each end panel in review 02. The independent base is the reviewed V17 main commit `e77528ba74d1a5a09ae37e76957087b7bc270add`. V17 remains independently reproducible. The 41 mm collar opening study is outside this change.

`EndFixingParameters.Setback` drives `Sketch049.Constraints[0]`. The mirrored seat, bore and four satellite holes per group follow their existing references. Keep the Ø25 × 3 mm outer seat, Ø8 through bore and four Ø6 holes at ±15 mm horizontally and vertically. The bus holes remain 100 mm either side of the centre. The crossmember wiring margin `V_Master.pm_margin_x` remains 50 mm. Only two of 15 frame solids should change, with unchanged total volume, 46 contacts and no interference.

The independent clearance checks use a Ø20 × 80 mm straight gauge on each fixing axis, with 7 mm minimum longitudinal and 14 mm crossmember clearance on the default frame. The default lower bolt has 13.9 mm to the mortise. GUI validation and native expressions check the nearest longitudinal across the array, mortises, crossmembers, height, recess depth, corner envelope, opposite group and bus openings. The conservative rectangular clearance limits reserve space even when upper braces are disabled. No automatic relocation. On 550 mm width the 150 mm setback fails because the seat overlaps a bus opening by 2.5 mm. Direct VarSet edits report failures in the document. This does not prevent a user from saving an invalid edit.

The V18 model is generated from the same board-only definitions as V17. Legs and collars are test overlays only. Hardware access remains BLOCKED pending the intended fixing and tool dimensions. Physical fit, loads and CAM remain NOT RUN. Digital verification evidence belongs to the exact commit and saved artifact in each receipt.

## V19 placement A

The owner approved placement A in corner review 03. All leg collars are globally locked. Only placement may change. The independent base is V18 main at `8c95d656d574557ec44e16ef1463a67d1a2fc49b`. V19 copies the original V17 leg, top collar and side collar BRep records from Body006, Body008 and Body009 respectively. The unchanged V17 definitions drive the plywood frame. The V18 end panel setback stays at 150 mm.

The default assembly uses the four V17 side collars. The top collar is an alternative and stays in the hidden master group. The 200 mm reference leg extends from Z −30 to 170 mm. Each axis is 20.1 mm from the two inside walls. Each 70 mm collar base sits on the lower brace at Z 12 mm with the open side facing the walls. Each collar has two seated flanges and 16 mm clearance to the upper brace. Each 41.2 mm notch leaves 15.05 mm to its first tab. Both layers are enabled by default in V19. The existing upper brace option automatically cuts corresponding slots in both side walls and both end panels.

Expected inventory is 19 plywood solids plus eight installed accessories, 66 contacting pairs and zero overlaps. The previous 0.4 mm inward shift fails for lost wall bearing. Moving just the leg collides with the collar. Minimum digital clearance is 0.093 mm to the collar and 1.093 mm to each brace. No collar opening, fastener or leg length change is authorised. The 200 mm extrusion is a fit reference. Final installation leg lengths, actual hardware access and physical fit remain unverified. CAM, fabrication and load testing are NOT RUN.

## V20 upper brace options

The owner approved review 04 against the V19 checkpoint at `52228d7193c3b89940edd4479881e760eab70237`, tree `d444e640ba7c37d76d537e060e91d9411a2c1b9d`. The V17 golden file and the V17, V18 and V19 generators and checks stay frozen. V20 builds independently from the same embedded definitions and the same three V17 accessory solids.

`CornerBraceParameters.UpperBraceMode` is the board-wide enumeration Off, Through, Solid, in that order. Its numeric values control the original upper links, count and mortises through the derived `UpperBracesEnabled`. The existing lower passage driver remains enabled and read-only. Off retains 23 installed solids and 58 contacts. Through is the default and retains the approved 27 solids and 66 contacts. Solid suppresses only the upper notch pocket. It retains the original tabbed pad and all upper wall slots. At 12 mm ply each upper brace gains 20,369.28 mm³. The installed Solid board has 27 solids and 70 contacts, including all four leg ends, with zero solid interference. Both notched profiles use a 41.2 mm cut at the default clearance.

Solid moves the unchanged 200 mm leg sections vertically. The leg top follows frame height minus plywood thickness, with full end contact at Z 138 mm on the 150 mm board and Z 143 mm at 155 mm height. The leg bottom must stay below the frame. The Solid limit is 200 mm plus ply thickness. Off and Through retain the V19 limit of 170 mm. Both limits are exclusive. A separate read-only `CornerFit.LegHeightLimit` keeps the height comparison stable after FreeCAD saves and reopens the document. An early nested conditional lost parentheses on serialisation. A separate early defect selected Solid checks on subsequent Through corners. GUI and native mode changes must keep detecting both failures.

The 20.1 mm axes, original side collar seating, 16 mm gap above each collar on the default braced frame, 150 mm end setback and 20 digital access paths remain required. The top collar is still a hidden alternative. Actual hardware access remains BLOCKED pending confirmed dimensions. Physical fit, continuous leg length, load testing, CAM and manufacture are NOT RUN. Verification receipts and saved models belong to the exact tested revision outside this repository.

## V21 collar seating

The owner approved the V20 merge and requested that the flange face the solid upper brace. The reviewed base is `cb01b6177fd5c9f86975d1271e2080b249b24d58`, tree `cad24f88c4a0bade4d01d051951577aafc0498d0`. The V17 reference, V17–V20 generators and their tests remain frozen. V21 changes only placement of the four side collars in Solid. The hidden alternative, leg stock, axes, wall positions, plywood profiles and fixing pattern remain unchanged.

In Solid, turn each V17 Body009 through 180° around the local horizontal corner bisector. The flange faces up and both open faces still meet the inside walls. Drive its elevation from the underside of the upper brace. At 150 mm frame height and 12 mm plywood the collar spans Z 28 to 138 mm. At 155 mm it spans Z 33 to 143 mm. The opposite brace clearance increases from 16 to 21 mm. Through and Off retain the original lower seat at Z 12 mm. Solid still has 27 solids and 70 contacts, so counts alone cannot detect the previous orientation.

The independent V17 flange face measures 3,235.70513684086 mm². The V19 lower seat retains 3,154.30513684086 mm² after the notch. A sleeve end touching the upper brace provides only 1,103 mm². Check contact on the correct plane, both wall bearings, the opposite gap and zero solid interference. The uncut triangular brace covers the entire flange when its leg length reaches twice the 70 mm side base size. At 135 mm each seat loses a 5 × 5 mm triangle of area 12.5 mm². At 140 mm the full face bears. `CornerFit.FlangeMargin` expresses the spare brace leg length in Solid and reads zero in the other modes.

The [V21 contract](v21/contract21.py) records the requirements and permanent defect cases. Digital results live with their exact commit outside the repository. Actual hardware access remains BLOCKED until tool and fixing sizes are confirmed. Physical fit, working leg lengths, loads, CAM and manufacture are NOT RUN.

## V22 collar pilots

The owner approved the Ø2 × 8 mm blind pilots in corner review 07. The V21 baseline is `bd125f3ebff8149038df0fc0a24f0d0024e422a2`, tree `b5520146c4ddf8f5b58a57a76c0120e41db1446b`. Its reviewed Solid model has SHA-256 `a71a225bad223a41a95e6d90c3e877f297c016410d509ae08182805952bef422`. The V17 reference, all earlier generators and their checks stay frozen.

`CollarPilotParameters.PilotDiameter` and `PilotDepth` control four native pocket features. Each installed assembly receives 24 brace, 12 side and 12 end pilots. Each bore starts on the contact face and leaves 4 mm at default thickness. The GUI requires positive dimensions, diameter below the nominal 3 mm screw diameter and depth below the ply thickness. After direct edits check `GeometryStatus` before using the board. FreeCAD can save invalid manual edits.

Solid places the brace pilots on the upper underside. Through and Off place them on the lower top face. The southwest and northeast local brace rows are (63, t) and (t, 62) mm in Solid for t = 20, 35 and 50 mm. The other corners exchange 62 and 63. Through and Off reverse these assignments. Panel centres lie 61 mm from the inside corner at 30, 60 and 90 mm from the occupied seat. Default heights are 48, 78 and 108 mm in Solid and 42, 72 and 102 mm otherwise. The Ø3.2 mm collar bores, Ø6.2 mm leg bolt holes, fitting clearances, wiring openings and independent 150 mm end setback remain unchanged.

The [V22 contract](v22/contract22.py) adds seven pilot requirements. The independent geometry checks subtract the approved holes from the V17 master profiles with the V18 end pattern. They verify all installed axes, contact faces and remaining material through edits and reopening. The [verification guide](docs/verification.md) describes coverage, retained tests and evidence. Hardware access remains BLOCKED pending fastener and tool selection. Physical testing, CAM and manufacture are NOT RUN.

## V23 plywood screw fixings

The owner approved screw review 01 for all three upper brace modes. The reviewed V22 base is `1be3abecabf82c92a35c00b928696dc80a477df8`, tree `3e3da588db6a1274541bafac1d04981b37096dd3`. Its Solid model has SHA-256 `24728511cd66e6333c7196561c6f58be2cf799e45eef4a7db8c4863a7fdc5bc3`. The original approved CSV has SHA-256 `308355d81f67a2380732be4eee193550e56f618c1af466a8c3c3808e3954fdae`. The [committed copy](v23/positions.csv) changes CRLF to LF only. Its SHA-256 is `452aa1d5956c4a57a69f5b88a6e1ec83e1ef9688e4d69fcd7f53606212b736a5`.

`PlywoodScrewParameters` owns seven independent lengths. `ScrewDiameter` and `ScrewLength` default to 3.5 and 30 mm. `ClearanceDiameter` and `HeadDiameter` default to 4 and 8 mm. The 90° countersink tapers over 2 mm, leaving a straight clearance through the remaining 10 mm. Each fixing passes through one piece. The generator checks the entire nominal 18 mm shank reach inside another piece. The drawing specified no receiving pilot. The model keeps the receiving material intact and excludes hardware solids from the assembly count. The 48 blind collar pilots remain independent.

| Group | Default entry rule in mm | Solid | Through | Off |
|---|---|---:|---:|---:|
| A | `CornerStation` 30 from top and bottom through ends, one at mid-height through each side finger | 12 | 12 | 12 |
| B | `BraceStation` 110 from inside corner along each adjoining panel, centred on the fitted brace thickness | 16 | 16 | 8 |
| C | Two shoulder centres at each grid end, Z 21.375 and 77.625 at default height | 28 | 28 | 28 |
| D | `GridStation` 30 from inside wall along each outer member, upwards through the lower brace | 8 | 8 | 8 |

Native Hole features and linear patterns track the frame, grid and upper option. The rotated SE and NW lower braces share the original lower pilot feature through a linked base. Their two member insets exchange axes. A 30 mm screw falls 7.5 mm short of a grid half-lap. All twelve crossings stay unscrewed.

**Retained defect.** On a 650 mm board with five longitudinals at 100 mm inset, two upper shoulder axes in each end fall at Y ±106.5, Z 77.625. They intersect Ø30 wiring openings centred at Y ±100, Z 75. V23 rejects the combination and tracks the nearest opening in the live VarSet. The 750 mm five-member and 650 mm four-member configurations clear these openings. Do not omit individual fixings to force a build.

The [V23 contract](v23/contract23.py) checks saved geometry against independent V17 profiles with only the approved changes. It includes mode changes, height edits, handed stock, missing and displaced cuts, uncovered threads, lost drivers, altered source data and incomplete evidence. Check `GeometryStatus` on all VarSets after direct edits. FreeCAD permits invalid edits to be saved. Regenerating through the GUI also checks actual material around each nominal screw path.

The approved digital study used a straight Ø20 × 80 mm approach gauge. The minimum separation between proposed screw envelopes is 10.25 mm. The surface rim at groups A and B is only 2 mm. Actual tool and screw fit remain BLOCKED pending hardware confirmation. Ply splitting, clamping, holding strength, load tests, CAM and manufacturing are NOT RUN. Digital checks do not authorise fabrication.

## V24 · Reinforcing diamonds

Approved design scope on V23 main `a6e8a8064e5f6197b9183455ebd7e6613086e48a` (tree `1eda4473e7a50661f5900eb69b6a299fbc8a65ec`). Keep the V17 source and all previous revisions frozen. The V23 macro SHA-256 is `a3cfc0c573c146014321853d9fa5f15604fcdcf4985678f17c3d777610207fb1`. The V23 fixing schedule SHA-256 is `452aa1d5956c4a57a69f5b88a6e1ec83e1ef9688e4d69fcd7f53606212b736a5`. Square collars remain deferred. The four installed L collars and their placements stay unchanged.

**Dimensions.** A 140 mm finished width across opposite 20 mm flats is a 160 mm diagonal with 10 mm clipped from each tip. The lower face is at Z 0 and the upper face at one plywood thickness. Keep the existing half-laps intact. Measure insets from the inside faces. Each crossing follows the original member axes. Use the same width on every plate, at least 100 mm for the Ø8 head with 2 mm edge rim. Require at least 5 mm between neighbouring plates. Never resize a plate or shift a member to force a fit.

**Spacing and access.** On each axis use `1 + floor((outside − 2 × ply − 2 × inset) / (width + gap))`. The width of the board governs longitudinal count. The length governs crossmember count. The two spans on the standard board are 376 and 676 mm. Pitch limits and clear limits are both 3 × 5. Keep 3 × 4 as the default. It has eight plates and a 48 mm minimum edge gap. A fifth crossmember gives eleven plates and a 29 mm minimum edge gap.

End access and wiring can exclude intermediate row counts. On a 1,000 × 720 mm frame at 100 mm insets, the 4 × 6 pitch limit reduces to 3 × 6 clear with 140 mm plates. With 100 mm plates, five rows can fit even though four fail. Evaluate rows independently. For a given row count extra columns within the pitch limit do not change end access. Where the outer screws fail the wiring margin, full coverage is possible only with two columns already excluded at the four braces. The GUI checks the selected grid independently. Native row expressions cover at least 12 rows and expand at generation for wider boards. A direct width edit beyond that search shows FAIL and requires a new build.

**Local exclusions.** Omit the corner plate when the two inside-face distances sum to at most the brace leg plus half the plate width plus 10 mm. Check the actual insets. A 2 × 2 frame at X 114 and Y 106 mm admits four 100 mm plates. End screws sit at ±44 mm along X, and ±44 mm along Y except on outer rows where Y uses ±24 mm. The trial wiring clearance is 14.36 mm. At Y inset 95 mm the outer rows are omitted with a warning and four interior plates remain. Reject a grid without a usable crossing.

**Inventory.** Select `ReinforcedAssembly` for the complete assembly. The retained `FullAssembly` contains the V23 frame, legs and collars. The two new arrays use native links and fully constrained Part Design masters. `DiamondParameters` carries the editable width and minimum gap, both limit pairs, actual gaps and counts including the frame screws. Through and Solid have 35 parts and 96 plywood screws at the default grid. Off has 31 parts and 88 screws. The four Ø3.5 × 30 mm fixings per plate enter from below and share the frame clearance and countersink controls. Check all VarSet statuses after direct edits. FreeCAD can save a document with invalid parameters.

[Requirements and permanent defect cases](v24/contract24.py) cover missing and shifted plates, damaged profiles, lost drivers, wrong gaps, wiring conflicts, changed screws and substituted evidence. Review the exact commit receipts before merge. Hardware and material fit remain BLOCKED. Load tests, CAM and manufacturing are NOT RUN.

## V25 · Optional reinforcing diamonds

**Owner decision.** The approved optional-diamonds review 01 compares the same 900 × 600 × 150 mm Solid board on the V24 checkpoint `b6d3d2528a636c7ea573a44d82181e27066859bb`. Its 3 × 4 grid, 150 mm braces, legs, collars, panel joints, 48 collar pilots and 64 frame screw positions stay fixed. The requested review assembly has reinforcement switched off. The original V17 bytes and V18–V24 revisions stay frozen.

**Controls.** The GUI checkbox **Reinforcing diamonds** and the editable Boolean `DiamondParameters.Enabled` default to true. Read active VarSets preserves an existing V25 selection. Older boards default to on. A missing switch on a V25 board or a driven switch is an error. Reset restores on, 140 mm and 5 mm. Disabling greys out the two settings in the GUI and preserves both values for the next enable. Selection is independent of the upper brace.

**Installed geometry.** With reinforcement disabled both links resolve to the empty target. The hidden plate masters stay available for recomputation. No plate solid or diamond fixing belongs to `ReinforcedAssembly`. Diamond limits display zero when inactive. Frame, wiring, setback, pilot and screw checks still apply. Re-enabling recomputes the V24 spacing and exclusions without moving members. A conflicting direct VarSet edit reports failure and installs no plates. Check all statuses before use.

**Acceptance.** The [V25 requirements and defect cases](v25/contract25.py) cover both states and three brace options. Through and Solid each change from 35 parts and 96 plywood screws to 27 and 64. Off changes from 31 and 88 to 23 and 56. The workflow checks separate saved boards and previews, validates the delivered disabled assembly, exercises edits and refuses stale or substituted evidence. Consult the exact commit receipts for digital results. Physical hardware and material validation remain BLOCKED. Load tests, CAM and manufacture are NOT RUN.

## V26 · Full-height members and fingered diamonds

**Owner decision.** The approved joint review 02 drawing has SHA-256 `ea611dd2e3ab7ba9e8e65e267ad7bd51d04a714138c12cc5a913c19e8ef3a6ef`. V25 main is `ceadacf1043e7e522ef180ce2611ed9aa382e0fd`, tree `d8a9f071129f408eb67abbe3088d3278e9ef0af2`. The V25 macro SHA-256 is `36e1ebdd84a075ae95dcbb681fbcf4487392021aa402feabf9a4b78a7ed5cf1c`. Its enabled Solid comparison has SHA-256 `33c0e5ee20abf57db2d6bbe65b2937a49a9f41ec98fbd0336e7c193e642155ec`. Retain the V17 bytes, all V18–V25 revisions, locked collar stock, fixing schedule and the V25 spacing and exclusion rules.

**Selection.** New boards default to full height and reinforcement enabled. DiamondParameters.FullHeight selects both installed member families. DiamondParameters.Enabled independently selects the eligible plates. Turning off full height restores V25 members and plain diamond profiles. Reading an earlier board preserves its half-height grid. Retain the original half-height arrays as hidden sources. AssemblyDimensions reports the installed height and envelope.

**Joint.** Each full-height member runs from Z 0 to the frame height H, except at the local seats, half-laps and end tabs. At each fitted plate, remove a 140 × 12 mm seat from each member, leaving two integral 16 × 12 mm fingers per member. Each projects 12 mm and finishes at Z 0. The 16.2 × 12.2 mm through slots have 0.1 mm nominal clearance per straight face and Ø5 mm relief at the corners. End tabs span Z 12 + H/8 to 12 + 3H/8. The crossmember wiring passages keep their V17 centres.

| Fitted site | X fingers | Y fingers | X screw centres | Y screw centres |
|---|---:|---:|---:|---:|
| Interior | ±23 | ±23 | ±44 | ±44 |
| Outer rows | ±23 | ±45 | ±44 | ±24 |

All offsets are millimetres from the crossing. Each Ø3.5 × 30 mm screw has 18 mm nominal engagement. The longitudinal opens from above and the crossmember from below. The lap plane at a fitted site is (H + 12) / 2. On the 150 mm frame this gives two 69 mm laps at Z 81. A bare crossing uses H / 2 with no finger or plate seat. Only the 140 mm plate and 12 mm ply combination is approved for this joint. A 100 mm plate loses 3.83 mm at the outer Y slots. Reject an incompatible full-height selection and remove the installed plates on invalid direct edits.

**Corner clearance.** V25 places the outer axes 100 mm inside the panel faces. The 24 mm grid gap clears the 70 mm collar base. The 150 mm triangular brace projects under the outer members to support the eight lower brace fixings. Its longest contact runs 150 − 100 + 12/2 = 56 mm. V26 uses square 12 mm deep end seats over that length on the standard board, calculated separately from each perpendicular inset. The upper seats follow upper brace presence. Preserve the V23 lower brace screw centres 30 mm from the panel faces and keep the four corner crossings unplated on this board.

**Retained failure.** A nested expression could lose its parentheses when FreeCAD saved the document. The displayed shape survived but forcing recomputation made a longitudinal lap height dimensionless. Separate per-family drivers prevent this. The [V26 contract](v26/contract26.py) measures the delivered geometry again after touching every object, after changing the frame height and grid, after disabling and reopening, and after restoring the approved selection. Use the exact commit receipts for results. Material fit, cutter access at the shoulders, strength, loads and CAM need separate checks. No manufacturing approval.

## V27 · Flush perimeter former

**Owner decision.** Review 05 approved the one-piece top former and its panel-only screws for both grid heights. The reviewed SVG SHA-256 is `6ee45441b6008784815087c3950e83f7da16b6792e1f988ee54ccc4e39bfc0b2`. The 14-centre CSV SHA-256 is `1e33a988e8f49fb92b20bf473c5391b640c56c4bde172027bc6d7fa82d26a315`. V26 main is `d33354428d6f38de50d7c22ef691c96e80b19eae`, tree `ccb5c8d58994f515bbc0d6f47ffe1804b2fce071`. Preserve every previous generator and test. V26 remains available. The new fourth mode leaves Off, Through and Solid in their original enumeration order. Through remains the default.

**PF07–08 and PF17.** Former removes both sets of four separate braces, their seats and their B and D screws. Keep the Solid placement of the four unmodified collars. Preserve the 24 wall pilots and the 24 underside pilots. Use the union of the straight band and the four 150 mm triangles measured from the inside panel faces. The diagonal clip has legs max(0, 150 − 2w) on the example board. The 20 mm example has an 836 × 536 mm opening with 110 mm clips. The 90 mm example has a rectangular 696 × 396 mm opening. Keep the complete 70 mm collar footprint and 7.07 mm nominal minimum diagonal margin at the narrow width.

**PF14–15.** Each member axis locates two fingers and two matching open-top panel seats. Use the same unbored arrays to cut the two panel masters. Nominal finger width is H/4, or 37.5 mm here. Each projects 12 mm, the full panel thickness. The top sheet spans Z 138–150. Full-height members receive 12 mm deep upper rebates over the greater of the band width and the corner contact run. At 100 mm insets the outer run is 56 mm. Clear the first lap, including the half slot width. Both heights share the plan limits to allow a height change without replacing the former. Reject the 170 mm corner at two 90 mm insets. With a 90 mm inset, 150 mm corners and a 20 mm band, reject 18 crossmembers or 11 longitudinals. An inner member would intersect a corner beyond the straight rebate. Check both the generator and the live VarSets. Remove the old bottom rebates in Former. Preserve V26 plate exclusions and joints, end fixings and wiring.

**PF09 and PF16.** There are 2 × (3 + 4) downward screws through the fingers at the panel mid-planes. Keep the Ø3.5 × 30 mm screw, Ø8 × 90° countersink and Ø4 clearance through the finger, with the last 18 mm in intact panel material. No receiving pilot, riser screw, diagonal panel fixing or screw into a grid member. Keep 12 frame corner screws A, 28 grid screws C and 32 plate screws with the eight plates enabled. The former is one installed part. The complete example has 28 solids and 86 plywood screws.

**Scope.** The raised grid stays at Z 12–87. Its 51 mm gap to the former is intentional in this top-only study. No loose risers. Lower support is unresolved. Cutter access, plywood allowances, the nominal 2 mm edge rim, screw performance and loading need separate checks. No manufacturing approval. Exact run results belong in the external receipts. The owner reviews the PR before any merge.
