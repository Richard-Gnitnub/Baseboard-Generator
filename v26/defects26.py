"""Permanent V26 failures. No model or approved input on disk is altered."""
from copy import deepcopy

from contract import require
from contract26 import package, reports


def run(source, frozen, stock, upper, previous, pilots, plywood, diamonds, optional, macro, policy, inputs, gui, native):
    passed = []

    def reject(name, reason, method, *args):
        try:
            method(*args)
        except ValueError as exc:
            require(reason in str(exc), f"wrong rejection for {name}: {exc}")
            passed.append(name)
        else:
            raise ValueError(f"accepted damage {name}")

    legacy = (source, frozen, stock, upper, previous, pilots, plywood, diamonds)

    def damage(name, reason, old, new):
        require(macro.count(old) == 1, "ambiguous mutation " + name)
        reject(name, reason, package, *legacy, optional, macro.replace(old, new))

    control = b'("FullHeight", "Full-height members", True)'
    damage("D01-control", "controls", control + b",", b"")
    damage("D02-default", "defaults", control, control.replace(b"True", b"False"))
    damage("D03-bool", "controls", control, control.replace(b"True", b"1"))
    damage("D04-enabled", "controls", b'("Enabled", "Reinforcing diamonds", True),', b"")
    damage("D05-modes", "reordered", b'("Off", "Through", "Solid")', b'("Through", "Off", "Solid")')
    damage("D06-stock", "stock substitution", b'"SideCollarMaster": (', b'"OtherCollar": (')
    damage("D07-definitions", "native definitions", b'NATIVE_DEFINITIONS = b"""', b'NATIVE_DEFINITIONS = b"""X')
    damage("D08-unreviewed", "unreviewed generator", b"EPS = 1e-6", b"EPS = 1e-3")
    reject("D09-baseline", "unreviewed generator", package, *legacy, optional + b"\n# repinned\n", macro)

    def case(name, reason, edit):
        ui, model = deepcopy((gui, native))
        edit(ui, model)
        reject(name, reason, reports, policy, inputs, ui, model)

    case("D10-empty", "GUI check", lambda g, n: g["checks"].clear())
    case("D11-missing", "native check", lambda g, n: n["checks"].pop("N10-width"))
    case("D12-duplicate", "GUI check", lambda g, n: g["checks"].append(g["checks"][-1]))
    case("D13-skipped", "native check", lambda g, n: n["checks"]["N08-reopen"].update(status="SKIP"))
    case("D14-status", "incomplete native", lambda g, n: n.update(status="FAIL"))
    case("D15-native-order", "native check", lambda g, n: n.update(checks=dict(reversed(n["checks"].items()))))

    def forged(field, value, gui_key=None):
        def edit(ui, model):
            if gui_key:
                ui[gui_key] = value
            for key in ("N01-inputs", "N23-unchanged"):
                model["checks"][key]["evidence"][field] = value
        return edit

    bogus = "0" * 64
    case("D16-source", "mixed", forged("source_sha256", bogus, "source"))
    case("D17-gui-macro", "mixed", lambda g, n: g.update(macro=bogus))
    case("D18-driver", "mixed", lambda g, n: g.update(driver=bogus))
    case("D19-preview", "mixed", lambda g, n: g.update(preview=bogus))
    case("D20-candidate", "mixed", forged("candidate_sha256", bogus, "saved"))
    case("D21-validator", "mixed", forged("validator_sha256", bogus))
    case("D22-helper", "mixed", forged("v25_sha256", bogus))
    case("D23-schedule", "schedule", forged("positions_sha256", bogus))
    case("D24-stale", "changed native", lambda g, n: n["checks"]["N23-unchanged"]["evidence"].update(
        candidate_sha256=bogus))
    case("D25-freecad", "toolchain", lambda g, n: g.update(tool=["26"]))
    case("D26-occt", "toolchain", forged("occt", "7.9.0"))
    case("D27-table", "coverage", lambda g, n: g["coverage"]["executable"].pop())
    case("D28-coverage", "coverage", lambda g, n: g["coverage"]["covered"].clear())
    case("D29-duplicate-line", "coverage", lambda g, n: g["coverage"]["covered"].append(
        g["coverage"]["covered"][-1]))
    case("D30-extra-line", "coverage", lambda g, n: g["coverage"]["covered"].append(
        g["coverage"]["executable"][-1]+1))

    def gui_damage(name, key, wrong):
        def change(g, n):
            row, = (r for r in g["checks"] if r[0] == key)
            row[2] = wrong
        case(name, "invalid GUI measurement " + key, change)

    gui_damage("D31-gui-switch", "V26UI96-height-default", [1, True, 140, 5])
    gui_damage("D32-gui-toggle", "V26UI97-height-toggle", [False, False, False, False, True, True])
    gui_damage("D33-gui-guard", "V26UI98-height-guards", [120, 12.5])
    gui_damage("D34-gui-upgrade", "V26UI99-height-upgrade", [True, False, 140, 10])
    gui_damage("D35-gui-frame", "V26UI100-height-build", [35, 8, 64, 48])
    gui_damage("D36-gui-members", "V26UI101-height-members", [3, 4, 75, 12])
    gui_damage("D37-gui-fingers", "V26UI102-height-fingers", [8, 32, 31])
    gui_damage("D38-gui-preview", "V26UI103-height-preview", [1000, 1600])
    gui_damage("D39-gui-reopen", "V26UI104-height-reopen", [False, True, 35, 8])
    gui_damage("D40-gui-read", "V26UI105-height-read", [False, True, False, True])
    gui_damage("D41-gui-loss", "V26UI106-height-loss", [])
    gui_damage("D42-gui-driver", "V26UI107-height-driver", ["Enabled"])
    gui_damage("D43-legacy-gap", "V26UI85-diamond-gap", [949, 5, 6, 10, 6])
    gui_damage("D44-legacy-disabled", "V26UI91-diamond-disabled", [0, 27, 96, 48])

    def changed(name, key, **fields):
        case(name, key, lambda g, n: n["checks"][key]["evidence"].update(fields))

    changed("D45-fingers", "N02-solid", fingers=28)
    changed("D46-slots", "N02-solid", slots=31)
    changed("D47-contacts", "N03-recompute", contacts=15)
    changed("D48-clash", "N02-solid", clashes=1)
    changed("D49-lap", "N02-solid", lap_z_mm=75)
    changed("D50-plain", "N02-solid", plain_lap_z_mm=81)
    changed("D51-height", "N06-height", lap_z_mm=81)
    changed("D52-through", "N04-through", mode="Solid")
    changed("D53-off", "N05-off", solids=35)
    changed("D54-ghost", "N07-disabled", fingers=4, slots=4)
    changed("D55-reopen", "N08-reopen", plates=8)
    changed("D56-maximum", "N09-maximum", plates=8, fingers=32)
    changed("D57-pitch", "N09-maximum", gap_mm=48)
    changed("D58-overrun", "N10-width", blocked=False)
    changed("D59-legacy", "N11-legacy", slots=32)
    changed("D60-restore", "N12-restore", height_mm=155)
    changed("D61-detector", "N14-finger-shift", detector="slot")
    changed("D62-rejected", "N16-slot-shift", rejected=1)
    changed("D63-pilots", "N12-restore", pilots=0)
    changed("D64-screws", "N04-through", diamond_screws=31)
    return passed
