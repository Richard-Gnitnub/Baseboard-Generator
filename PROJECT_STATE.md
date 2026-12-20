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
