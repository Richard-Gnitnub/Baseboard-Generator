"""Permanent negative cases against a run that passed independent geometric checks."""
from copy import deepcopy

from acceptance import package, reports
from contract import require

IDS = (
    "D01-missing", "D02-default", "D03-archive", "D04-macro",
    "D05-gui-loss", "D06-native-loss", "D07-duplicate", "D08-skip",
    "D09-stale-model", "D10-forged-pin", "D11-clearance", "D12-contact",
    "D13-false-pass", "D14-geometry", "D15-coverage", "D16-oracle",
)


def run(source, frozen, macro, policy, inputs, gui, native):
    passed = []

    def reject(name, reason, method, *args):
        try:
            method(*args)
        except ValueError as exc:
            require(reason in str(exc), f"wrong failure for {name}: {exc}")
            passed.append(name)
        else:
            raise ValueError(f"accepted damaged input {name}")

    reject("D01-missing", "control", package, source, frozen, frozen)
    changed = macro.replace(b'outside edge", 150.0', b'outside edge", 50.0')
    reject("D02-default", "control", package, source, frozen, changed)
    reject("D03-archive", "archive", package, source, frozen,
           macro.replace(b'NATIVE_DEFINITIONS = b"""', b'NATIVE_DEFINITIONS = b"""X'))
    reject("D04-macro", "unreviewed", package, source, frozen, macro + b"\npass\n")

    def case(name, reason, edit):
        ui, model = deepcopy((gui, native))
        edit(ui, model["checks"])
        reject(name, reason, reports, policy, inputs, ui, model)

    case("D05-gui-loss", "GUI", lambda g, n: g["checks"].pop())
    case("D06-native-loss", "native", lambda g, n: n.pop("N10-legacy"))
    case("D07-duplicate", "GUI", lambda g, n: g["checks"].append(g["checks"][0]))
    case("D08-skip", "native", lambda g, n: n["N14-control"].update(status="SKIP"))
    case("D09-stale-model", "stale", lambda g, n: g.update(saved="0"*64))

    def forge(g, n):
        g["source"] = "1"*64
        for key in ("N01-inputs", "N15-unchanged"):
            n[key]["evidence"]["source_sha256"] = g["source"]

    case("D10-forged-pin", "mixed", forge)
    case("D11-clearance", "access", lambda g, n: n["N05-access"]["evidence"]["approved"].update(blocked_access=1))
    case("D12-contact", "contact", lambda g, n: n["N03-saved"]["evidence"].update(contacts=45))
    case("D13-false-pass", "adaptive", lambda g, n: n["N07-edits"]["evidence"]["status_edits"]["BusGap"].update(
        observed_status="PASS"))
    case("D14-geometry", "tolerance", lambda g, n: n["N04-recompute"]["evidence"].update(max_difference_mm3=1e-5))
    case("D15-coverage", "coverage", lambda g, n: g["coverage"].update(covered=[]))
    case("D16-oracle", "legacy", lambda g, n: n["N05-access"]["evidence"]["legacy"].update(blocked_access=0))
    require(tuple(passed) == IDS, "lost defect test")
    return passed
