"""Permanent attempts to lose or poison V19 stock, status and test evidence."""
from copy import deepcopy

from contract import require
from contract19 import package, reports

IDS = (
    "D01-stock", "D02-swap", "D03-repin", "D04-upper", "D05-frame", "D06-code",
    "D07-missing", "D08-duplicate", "D09-skip", "D10-stale", "D11-contact", "D12-gap",
    "D13-hide-loss", "D14-forged-source", "D15-wrong-tool", "D16-cut", "D17-coverage", "D18-access",
)


def run(source, frozen, macro, policy, inputs, gui, native):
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
        reject(label, reason, package, source, frozen, macro.replace(old, new))

    damage("D01-stock", "missing or duplicate", b"ACCESSORIES = {", b"LOST = {")
    damage("D02-swap", "wrong stock", b'"SideCollarMaster": (', b'"TopCollarMaster": (')
    # Exchange both solids AND their local digests. Only an independent oracle detects this.
    forged = macro.replace(b'"SideCollarMaster": (', b'"placeholder": (')
    forged = forged.replace(b'"TopCollarMaster": (', b'"SideCollarMaster": (')
    forged = forged.replace(b'"placeholder": (', b'"TopCollarMaster": (')
    reject("D03-repin", "stock substitution", package, source, frozen, forged)
    damage("D04-upper", "controls", b'"Upper braces", True', b'"Upper braces", False')
    damage("D05-frame", "frame archive", b'NATIVE_DEFINITIONS = b"""', b'NATIVE_DEFINITIONS = b"""X')
    reject("D06-code", "unreviewed", package, source, frozen, macro + b"\npass\n")

    def case(name, reason, edit):
        ui, model = deepcopy((gui, native))
        edit(ui, model["checks"])
        reject(name, reason, reports, policy, inputs, ui, model)

    case("D07-missing", "native", lambda g, n: n.pop("N10-collar"))
    case("D08-duplicate", "GUI", lambda g, n: g["checks"].append(g["checks"][0]))
    case("D09-skip", "native", lambda g, n: n["N15-shape"].update(status="SKIP"))
    case("D10-stale", "stale", lambda g, n: g.update(saved="0"*64))
    case("D11-contact", "assembly", lambda g, n: n["N03-saved"]["evidence"].update(full_contacts=65))
    case("D12-gap", "placement A", lambda g, n: n["N05-contacts"]["evidence"].update(wall_gap_mm=.493267))
    case("D13-hide-loss", "lost status", lambda g, n: n["N07-edits"]["evidence"]["status_edits"].clear())

    def forge(g, n):
        g["source"] = "1"*64
        for key in ("N01-inputs", "N19-unchanged"):
            n[key]["evidence"]["source_sha256"] = g["source"]

    case("D14-forged-source", "mixed", forge)
    case("D15-wrong-tool", "toolchain", lambda g, n: g.update(tool=["26"]))
    case("D16-cut", "shape detector", lambda g, n: n["N15-shape"]["evidence"]["SideCollarMaster"].update(
        removed_mm3=0))
    case("D17-coverage", "coverage", lambda g, n: g["coverage"].update(covered=[]))
    case("D18-access", "lost access", lambda g, n: n["N06-access"]["evidence"].update(blocked_access=1))
    require(tuple(passed) == IDS, "missing V19 defect checks")
    return passed
