"""Changed inputs and missing, inconsistent or forged evidence must be rejected."""
from copy import deepcopy

from contract import require
from contract25 import DEFECTS as IDS, package, reports


def run(source, frozen, stock, upper, previous, pilots, plywood, diamonds, macro, policy, inputs, gui, native):
    passed = []

    def reject(name, reason, method, *args):
        try:
            method(*args)
        except ValueError as exc:
            require(reason in str(exc), f"wrong rejection for {name}: {exc}")
            passed.append(name)
        else:
            raise ValueError(f"accepted damage {name}")

    def damage(label, reason, old, new):
        require(macro.count(old) == 1, "ambiguous mutation")
        reject(label, reason, package, source, frozen, stock, upper, previous, pilots, plywood, diamonds,
               macro.replace(old, new))

    damage("D01-selector", "controls", b'("UpperBraceMode", "Upper brace",', b'("Legacy", "Upper brace",')
    damage("D02-default", "defaults", b'"Upper brace", "Through"', b'"Upper brace", "Solid"')
    damage("D03-options", "duplicate UPPER_MODES", b'UPPER_MODES = ', b'LOST_MODES = ')
    damage("D04-order", "reordered", b'("Off", "Through", "Solid")', b'("Off", "Solid", "Through")')
    damage("D05-stock", "duplicate ACCESSORIES", b"ACCESSORIES = {", b"LOST = {")
    # Move the claimed hashes with the solids. Both hashes remain internally consistent.
    forged = macro.replace(b'"SideCollarMaster": (', b'"alternate": (')
    forged = forged.replace(b'"TopCollarMaster": (', b'"SideCollarMaster": (')
    forged = forged.replace(b'"alternate": (', b'"TopCollarMaster": (')
    reject("D06-substitution", "stock substitution", package,
           source, frozen, stock, upper, previous, pilots, plywood, diamonds, forged)
    damage("D07-frame", "native definitions", b'NATIVE_DEFINITIONS = b"""', b'NATIVE_DEFINITIONS = b"""X')
    damage("D08-code", "unreviewed generator", b'SOLID = "CornerBraceParameters.UpperBraceMode == 2"',
           b'SOLID = "CornerBraceParameters.UpperBraceMode == 1"')

    def case(name, reason, edit):
        ui, model = deepcopy((gui, native))
        edit(ui, model["checks"])
        reject(name, reason, reports, policy, inputs, ui, model)

    case("D09-missing", "native", lambda g, n: n.pop("N19-detached"))
    case("D10-skip", "native", lambda g, n: n["N12-notch"].update(status="SKIP"))
    case("D11-duplicate", "GUI", lambda g, n: g["checks"].append(g["checks"][0]))
    case("D12-empty", "incomplete", lambda g, n: n["N03-solid"]["evidence"].clear())
    case("D13-stale", "mixed", lambda g, n: g.update(saved="0"*64))

    def forge(g, n):
        g["source"] = "1"*64
        for key in ("N01-inputs", "N21-unchanged"):
            n[key]["evidence"]["source_sha256"] = g["source"]

    case("D14-repin", "mixed", forge)
    case("D15-off", "assembly N06", lambda g, n: n["N06-off"]["evidence"].update(solids=19, full_solids=27))
    case("D16-through", "assembly N05", lambda g, n: n["N05-through"]["evidence"].update(leg_top_mm=138))
    case("D17-contacts", "assembly N03", lambda g, n: n["N03-solid"]["evidence"].update(full_contacts=69))
    case("D18-height", "stale height", lambda g, n: n["N08-reopen"]["evidence"].update(leg_top_mm=138))
    case("D19-access", "assembly N09", lambda g, n: n["N09-restore"]["evidence"].update(blocked_access=1))
    case("D20-notch", "assembly N04", lambda g, n: n["N04-recompute"]["evidence"].update(notch_mm=0))
    case("D21-detector", "wrong rejection", lambda g, n: n["N14-high"]["evidence"].update(detector="missing"))
    case("D22-runtime", "toolchain", lambda g, n: g.update(tool=["26"]))
    case("D23-line-table", "coverage", lambda g, n: g["coverage"]["executable"].pop())
    case("D24-coverage", "coverage", lambda g, n: g["coverage"].update(covered=[]))
    case("D25-locks", "stock", lambda g, n: n["N02-masters"]["evidence"].update(locked_dimensions=25))
    case("D26-absent", "flange N03", lambda g, n: n["N03-solid"]["evidence"].pop("flange_count"))
    case("D27-sleeve", "flange N04", lambda g, n: n["N04-recompute"]["evidence"].update(flange_area_mm2=1103))
    case("D28-partial", "flange N09", lambda g, n: n["N09-restore"]["evidence"].update(flange_area_mm2=3223.205))
    case("D29-stale-seat", "flange N08", lambda g, n: n["N08-reopen"]["evidence"].update(flange_z_mm=138))
    case("D30-mode", "flange N05", lambda g, n: n["N05-through"]["evidence"].update(flange_z_mm=138))
    case("D31-opposite", "flange N07", lambda g, n: n["N07-height"]["evidence"].update(opposite_gap_mm=16))
    case("D32-cycle", "GUI flange cycle", lambda g, n: g["checks"][45][2].pop("Through"))
    case("D33-corner", "GUI flange area", lambda g, n: g["checks"][44][2].pop("SE"))
    case("D34-turn", "wrong rejection", lambda g, n: n["N27-turn-link"]["evidence"].update(detector="flange"))
    case("D35-limit", "flange support limit", lambda g, n: n["N28-short-brace"]["evidence"].update(limit_mm=135))
    case("D36-off", "flange N06", lambda g, n: n["N06-off"]["evidence"].pop("opposite_gap_mm"))
    damage("D37-missing-control", "controls", b'("PilotDiameter", "Pilot diameter",',
           b'("MissingDiameter", "Pilot diameter",')
    damage("D38-wrong-default", "defaults", b'("PilotDepth", "Pilot depth", 8.0)',
           b'("PilotDepth", "Pilot depth", 8.5)')

    def pilot_change(key, **fields):
        return lambda g, n: n[key]["evidence"]["pilots"].update(fields)

    case("D39-pilot-record", "pilots N03", lambda g, n: n["N03-solid"]["evidence"].pop("pilots"))
    case("D40-missing-side", "pilots N05", pilot_change("N05-through", side=9))
    case("D41-missing-seat", "pilots N06", pilot_change("N06-off", brace=0))
    case("D42-axis-drift", "pilots N07", pilot_change("N07-height", max_axis_error_mm=1))
    case("D43-blind-floor", "pilots N04", pilot_change("N04-recompute", back_mm=0))
    case("D44-stale-diameter", "pilots N29", pilot_change("N29-pilot-edit", diameter_mm=2))
    case("D45-stale-depth", "pilots N30", pilot_change("N30-pilot-reopen", depth_mm=8))
    case("D46-extra-end", "pilots N08", pilot_change("N08-reopen", end=13))
    case("D47-wrong-brace", "pilots N09", pilot_change("N09-restore", seat="lower"))
    case("D48-two-patterns", "GUI pilot pattern", lambda g, n: g["checks"][51][2].update(Solid=[24, 24, 12, 12]))
    case("D49-stale-read", "stale pilot controls", lambda g, n: g["checks"][53][2].reverse())
    case("D50-legacy-default", "pilot defaults", lambda g, n: g["checks"][58][2].pop())

    def wrong_reason(g, n):
        g["checks"][56][2] = "unrelated error"

    case("D51-misreported-error", "pilot rejection", wrong_reason)
    case("D52-skipped-pilot", "native", lambda g, n: n["N34-pilot-breakthrough"].update(status="SKIP"))
    damage("D53-screw-control", "controls", b'("ScrewDiameter", "Screw diameter",',
           b'("MissingDiameter", "Screw diameter",')
    damage("D54-screw-default", "defaults", b'("ScrewLength", "Screw length", 30.0)',
           b'("ScrewLength", "Screw length", 25.0)')
    case("D55-schedule-loss", "fixing schedule", lambda g, n: n["N01-inputs"]["evidence"].pop("positions_sha256"))

    # A substituted CSV must fail even when both native readings and the file digest agree.
    altered = dict(inputs, positions="2"*64)
    model = deepcopy(native)
    for key in ("N01-inputs", "N21-unchanged"):
        model["checks"][key]["evidence"]["positions_sha256"] = altered["positions"]
    reject("D56-schedule-repin", "fixing schedule", reports, policy, altered, gui, model)

    def screw_change(key, **fields):
        return lambda g, n: n[key]["evidence"]["screws"].update(fields)

    case("D57-screw-record", "screws N03", lambda g, n: n["N03-solid"]["evidence"].pop("screws"))
    case("D58-corner-loss", "screws N03", screw_change("N03-solid", groups=[11, 16, 28, 8], count=63))
    case("D59-off-extra", "screws N06", screw_change("N06-off", groups=[12, 16, 28, 8], count=64))
    case("D60-grid-count", "screws N05", screw_change("N05-through", groups=[12, 18, 26, 8]))
    case("D61-underside-loss", "screws N04", screw_change("N04-recompute", groups=[12, 16, 28, 0], count=56))
    case("D62-screw-clearance", "screws N38", screw_change("N38-screw-edit", clearance_mm=4))
    case("D63-screw-head", "screws N39", screw_change("N39-screw-reopen", head_mm=8))
    case("D64-screw-reach", "screws N09", screw_change("N09-restore", engagement_mm=30))
    case("D65-screw-axis", "screws N07", screw_change("N07-height", max_axis_error_mm=0.01))
    case("D66-screw-total", "screws N08", screw_change("N08-reopen", count=56))
    case("D67-screw-cycle", "GUI screw pattern", lambda g, n: g["checks"][60][2].update(Off=[28, 28, 8]))
    case("D68-screw-read", "stale screw controls", lambda g, n: g["checks"][62][2].reverse())
    case("D69-screw-reset", "screw defaults", lambda g, n: g["checks"][63][2].pop())
    case("D70-screw-legacy", "screw defaults", lambda g, n: g["checks"][64][2].pop())

    def wrong_screw_reason(g, n):
        g["checks"][68][2] = "unrelated error"

    case("D71-screw-message", "screw rejection", wrong_screw_reason)
    case("D72-screw-detector", "wrong rejection", lambda g, n: n["N44-screw-tab"]["evidence"].update(detector="pilot"))
    case("D73-skipped-screw", "native", lambda g, n: n["N41-screw-shift"].update(status="SKIP"))
    case("D74-pilot-coupling", "changed pilots", pilot_change("N39-screw-reopen", diameter_mm=3.5))
    case("D75-screw-coupling", "screws N30", screw_change("N30-pilot-reopen", screw_mm=1.8))
    case("D76-screw-station", "screws N39", screw_change("N39-screw-reopen", stations_mm=[110, 30, 30]))
    case("D77-wiring-loss", "GUI", lambda g, n: g["checks"].pop(69))
    case("D78-wiring-clash", "wiring clash", lambda g, n: g["checks"][69][2].reverse())
    case("D79-gauge-loss", "screw access", screw_change("N05-through", gauges=0))
    case("D80-screw-separation", "screw access", screw_change("N06-off", min_gap_mm=10.0))

    damage("D81-width-control", "controls", b'("DiamondWidth", "Diamond width",',
           b'("LostWidth", "Diamond width",')
    damage("D82-width-default", "defaults", b'("DiamondWidth", "Diamond width", 140.0)',
           b'("DiamondWidth", "Diamond width", 120.0)')
    damage("D83-gap-control", "controls", b'("MinimumGap", "Minimum gap",',
           b'("LostGap", "Minimum gap",')
    damage("D84-gap-default", "defaults", b'("MinimumGap", "Minimum gap", 5.0)',
           b'("MinimumGap", "Minimum gap", 4.0)')
    reject("D85-plywood-substitution", "unreviewed generator", package,
           source, frozen, stock, upper, previous, pilots, plywood + b"\n", diamonds, macro)

    # Alter just one observation per GUI check. Keep all its surrounding PASS labels intact.
    case("D86-diamond-gui", "missing GUI", lambda g, n: g["checks"].pop(80))
    for defect, number, index, changed in (
        ("D87-diamond-defaults", 71, 0, 160),
        ("D88-diamond-maxima", 72, 0, 4),
        ("D89-diamond-edit", 73, 4, 8),
        ("D90-diamond-read", 74, 0, 140),
        ("D91-diamond-reset", 75, 1, 10),
        ("D92-diamond-legacy", 76, 0, 120),
        ("D93-diamond-max", 77, 2, 15),
        ("D94-diamond-spacing", 78, 0, 3),
        ("D95-diamond-wire", 79, 1, 0),
        ("D96-diamond-controls", 80, 1, "DiamondWidth"),
        ("D97-diamond-rounding", 81, 1, 6),
        ("D98-diamond-clear", 82, 2, 4),
        ("D99-diamond-invalid", 83, 1, 5),
        ("D100-diamond-insets", 84, 5, 0),
        ("D101-diamond-gap", 85, 4, 6),
    ):
        def alter_detail(g, n):
            g["checks"][number - 1][2][index] = changed

        case(defect, f"invalid GUI diamond result V24UI{number}", alter_detail)

    def diamond_change(key, **fields):
        return lambda g, n: n[key]["evidence"].update(fields)

    case("D102-diamond-native", "missing native", lambda g, n: n.pop("N51-diamond-limit"))
    case("D103-diamond-skip", "missing native", lambda g, n: n["N53-diamond-reopen"].update(status="SKIP"))
    case("D104-diamond-detector", "wrong rejection", diamond_change("N58-diamond-wire", detector="diamond"))
    case("D105-diamond-missing", "diamond assembly N47", lambda g, n: n["N47-diamond-solid"]["evidence"].pop("plates"))
    case("D106-diamond-extra", "diamond assembly N48", diamond_change("N48-diamond-through", plates=9, solids=36))
    case("D107-diamond-exclusion", "diamond assembly N50", diamond_change("N50-diamond-count", excluded=0))
    case("D108-diamond-contacts", "diamond assembly N49", diamond_change("N49-diamond-off", contacts=15))
    case("D109-diamond-screws", "diamond assembly N48", diamond_change("N48-diamond-through", screws=0))
    case("D110-diamond-access", "diamond assembly N52", diamond_change("N52-diamond-size", gauges=47))
    case("D111-diamond-axis", "diamond geometry N47", diamond_change("N47-diamond-solid", max_axis_error_mm=0.001))
    case("D112-diamond-clash", "diamond assembly N49", diamond_change("N49-diamond-off", clashes=1))
    case("D113-diamond-outline", "diamond geometry N48", diamond_change("N48-diamond-through", max_difference_mm3=1))
    case("D114-diamond-wire-gap", "diamond geometry N50", diamond_change("N50-diamond-count", wire_mm=12.40095801))
    case("D115-diamond-edge-gap", "diamond geometry N52", diamond_change("N52-diamond-size", gap_mm=4.999))
    case("D116-diamond-target", "diamond assembly N47", diamond_change("N47-diamond-solid", target_mm=4))
    case("D117-diamond-limit", "diamond assembly N50", diamond_change("N50-diamond-count", limits=[3, 6]))
    case("D118-diamond-block", "unblocked grid", diamond_change("N51-diamond-limit", blocked=False))
    case("D119-diamond-reopen", "diamond assembly N53", diamond_change("N53-diamond-reopen", width_mm=140))
    case("D120-diamond-restore", "diamond assembly N54", diamond_change("N54-diamond-restore", grid=[4, 4]))

    # The Boolean default is part of the contract, even though Python compares True equal to 1.
    selector = b'("Enabled", "Reinforcing diamonds", True)'
    damage("D121-toggle-control", "controls", selector + b",", b"")
    damage("D122-toggle-default", "defaults", selector, b'("Enabled", "Reinforcing diamonds", False)')
    damage("D123-toggle-type", "controls", selector, b'("Enabled", "Reinforcing diamonds", 1)')
    reject("D124-diamond-substitution", "unreviewed generator", package,
           source, frozen, stock, upper, previous, pilots, plywood, diamonds + b"\n", macro)

    case("D125-toggle-gui", "missing GUI", lambda g, n: g["checks"].pop(91))
    for defect, number, index, changed in (
        ("D126-toggle-number", 86, 0, 1),
        ("D127-toggle-retain", 87, 4, 140),
        ("D128-toggle-dense", 88, 0, 3),
        ("D129-toggle-guards", 89, 1, 0),
        ("D130-toggle-upgrade", 90, 0, False),
        ("D131-toggle-disabled", 91, 2, 96),
        ("D132-toggle-preview", 92, 0, 1280),
        ("D133-toggle-reopen", 93, 3, 8),
        ("D134-toggle-reset", 94, 3, False),
        ("D135-toggle-loss", 95, 0, "DiamondWidth"),
    ):
        def alter_switch(g, n):
            g["checks"][number - 1][2][index] = changed

        case(defect, f"invalid GUI switch result V25UI{number}", alter_switch)

    case("D136-enabled-loss", "comparison", lambda g, n: g.pop("enabled"))
    case("D137-preview-stale", "comparison", lambda g, n: g.update(enabled_preview="0"*64))
    # Forge both the GUI report and delivery hashes to reuse a single board for both states.
    for defect, key, original in (
        ("D138-model-reuse", "enabled", "model"),
        ("D139-preview-reuse", "enabled_preview", "preview"),
    ):
        altered, ui = deepcopy((inputs, gui))
        altered[key] = ui[key] = inputs[original]
        reject(defect, "comparison", reports, policy, altered, ui, native)

    case("D140-toggle-native", "missing native", lambda g, n: n.pop("N64-switch-off"))
    case("D141-toggle-skip", "missing native", lambda g, n: n["N65-switch-reopen"].update(status="SKIP"))
    case("D142-toggle-detector", "wrong rejection",
         diamond_change("N72-switch-ghost", rejected="switch reset inputs"))
    case("D143-toggle-record", "switch assembly N67", lambda g, n: n["N67-switch-dense"]["evidence"].pop("limits"))
    case("D144-toggle-false", "switch assembly N62", diamond_change("N62-switch-solid", enabled=0))
    case("D145-toggle-plate", "switch assembly N62", diamond_change("N62-switch-solid", plates=1, solids=28))
    case("D146-toggle-screws", "switch assembly N62", diamond_change("N62-switch-solid", diamond_screws=32))
    case("D147-toggle-frame", "switch assembly N62", diamond_change("N62-switch-solid", screws=56))
    case("D148-toggle-through", "switch assembly N63", diamond_change("N63-switch-through", mode="Solid"))
    case("D149-toggle-off", "switch assembly N64", diamond_change("N64-switch-off", solids=27, plywood=19))
    case("D150-toggle-width", "switch assembly N65", diamond_change("N65-switch-reopen", width_mm=140))
    case("D151-toggle-gap", "switch assembly N65", diamond_change("N65-switch-reopen", target_mm=5))
    case("D152-toggle-restore", "switch assembly N66", diamond_change("N66-switch-reenable", plates=0, screws=64))
    case("D153-toggle-clear", "switch assembly N66", diamond_change("N66-switch-reenable", clear=[3, 5]))
    case("D154-toggle-grid", "switch assembly N67", diamond_change("N67-switch-dense", grid=[3, 4]))
    case("D155-toggle-hold", "switch assembly N68", diamond_change("N68-switch-hold", blocked=False))
    case("D156-toggle-wire", "switch assembly N69", diamond_change("N69-switch-wire", wiring_blocked=False))
    case("D157-toggle-access", "switch assembly N69", diamond_change("N69-switch-wire", access_blocked=False))
    case("D158-toggle-limits", "switch assembly N67", diamond_change("N67-switch-dense", limits=[3, 5]))
    case("D159-toggle-status", "switch assembly N68", diamond_change("N68-switch-hold", enabled=False))
    case("D160-toggle-final", "switch assembly N70", diamond_change("N70-switch-restore", enabled=True))
    require(tuple(passed) == IDS, "missing defect checks")
    return passed
