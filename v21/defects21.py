"""Changed inputs and missing, inconsistent or forged evidence must be rejected."""
from copy import deepcopy

from contract import require
from contract21 import package, reports

IDS = (
    "D01-selector", "D02-default", "D03-options", "D04-order", "D05-stock",
    "D06-substitution", "D07-frame", "D08-code", "D09-missing", "D10-skip",
    "D11-duplicate", "D12-empty", "D13-stale", "D14-repin", "D15-off",
    "D16-through", "D17-contacts", "D18-height", "D19-access", "D20-notch",
    "D21-detector", "D22-runtime", "D23-line-table", "D24-coverage", "D25-locks",
    "D26-absent", "D27-sleeve", "D28-partial", "D29-stale-seat", "D30-mode",
    "D31-opposite", "D32-cycle", "D33-corner", "D34-turn", "D35-limit", "D36-off",
)


def run(source, frozen, stock, previous, macro, policy, inputs, gui, native):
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
        reject(label, reason, package, source, frozen, stock, previous, macro.replace(old, new))

    damage("D01-selector", "controls", b'("UpperBraceMode", "Upper brace",', b'("Legacy", "Upper brace",')
    damage("D02-default", "defaults", b'"Upper brace", "Through"', b'"Upper brace", "Solid"')
    damage("D03-options", "duplicate UPPER_MODES", b'UPPER_MODES = ', b'LOST_MODES = ')
    damage("D04-order", "reordered", b'("Off", "Through", "Solid")', b'("Off", "Solid", "Through")')
    damage("D05-stock", "duplicate ACCESSORIES", b"ACCESSORIES = {", b"LOST = {")
    # Move the claimed hashes with the solids. Both hashes remain internally consistent.
    forged = macro.replace(b'"SideCollarMaster": (', b'"alternate": (')
    forged = forged.replace(b'"TopCollarMaster": (', b'"SideCollarMaster": (')
    forged = forged.replace(b'"alternate": (', b'"TopCollarMaster": (')
    reject("D06-substitution", "stock substitution", package, source, frozen, stock, previous, forged)
    damage("D07-frame", "native definitions", b'NATIVE_DEFINITIONS = b"""', b'NATIVE_DEFINITIONS = b"""X')
    damage("D08-code", "unreviewed generator", b"UpperBraceMode == 2", b"UpperBraceMode == 1")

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
    require(tuple(passed) == IDS, "missing defect checks")
    return passed
