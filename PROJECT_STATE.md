# Project state

The owner selected the original V17 as the golden reference. This repository is independent of the Maryport installation. The root commit `afac64ada0745d0b0fb216d0ca687c2eb3af5bfd` contains the owner-supplied model, verification contract and input checker. It is the independent base for the first development branch.

The first review covers the standalone generator and V17 regressions. The installed macro and source document are unchanged. The project is a static plywood frame. Room context, separate legs, collars and CAM are outside this generator. The source includes accessory records that drive the brace passages. The original document's historical V16 notes do not define V17 quantities.

The reference has 15 assembled solids, 438 faces, 46 contacting pairs and no solid overlaps. The 900 × 600 × 150 mm frame has a volume of 9,962,986.562324 mm³. Compare geometry in assembly coordinates, including position. The length and volume tolerances are 0.000001 mm and 0.000001 mm³ respectively. Edited comparison cases include the 21-part variant at 1,000 × 650 mm, passages disabled and a return to the original. A 9 mm plywood trial exercises a parameter change only.

This record describes scope and decisions. The exact-commit results live in the verification receipt and GitHub Actions artifacts. Check the current PR head and prospective merge before approving a change. The initial branch has no manufacturing approval. Physical checks and CAM remain NOT RUN.
