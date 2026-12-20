# Baseboard Generator

This project develops a FreeCAD macro for model railway baseboards independently of any installation. The owner selected [the original V17 model](reference/Baseboards_v17_Parametric.FCStd) as the golden reference. Keep its bytes unchanged. The reference includes the original project context. The generator targets the plywood frame only.

The reference frame measures 900 × 600 × 150 mm. It uses 12 mm plywood, three longitudinals, four crossmembers and four lower braces. With the optional upper braces disabled there are 15 parts. Enabling them brings the total to 19.

The [V17 contract](policy/v17.json) records the inputs and mandatory checks. The first implementation is under separate pull request review. Digital comparison does not authorise manufacture.
