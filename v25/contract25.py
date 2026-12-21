"""Independent acceptance criteria for optional diamonds and the full V24 frame."""
import ast

from acceptance import literals
from contract import check_ids, require, sha
from contract20 import declaration
from contract21 import NATIVE as V21_NATIVE, seats as check_seats
from contract22 import PILOT_DEFECTS, pilots as check_pilots
from contract23 import POSITIONS, SCREW_DEFECTS, screws as check_screws
from contract24 import GUI as V24_GUI, NATIVE as V24_NATIVE, REQUIREMENTS as V24_REQUIREMENTS
from contract24 import DEFECTS as V24_DEFECTS, DIAMOND_DEFECTS, diamonds as check_diamonds, package as check_v24

MACRO = "36e1ebdd84a075ae95dcbb681fbcf4487392021aa402feabf9a4b78a7ed5cf1c"
# Executable line table from static disassembly on the pinned FreeCAD runtime.
LINE_TABLE = "5d9e9734cee7ca2376939b85246b2f79bec73bd713abb6641782c20c51364dad"
DIAMOND_FIELDS = ("DiamondParameters", "Reinforcing diamonds", (
    ("Enabled", "Reinforcing diamonds", True),
    ("DiamondWidth", "Diamond width", 140.0),
    ("MinimumGap", "Minimum gap", 5.0),
))

# Optional diamonds review 01. Start enabled, retain size while disabled, reset to V24.
SWITCH_GUI = {
    "V25UI86-diamond-toggle": [True, 140, 5],
    "V25UI87-diamond-retain": [False, 120, 10, True, 120, 10],
    "V25UI88-diamond-dense": [4, 6],
    "V25UI89-frame-guards": [120, 80, 720],
    "V25UI90-diamond-upgrade": [True, 120, 10],
    "V25UI91-diamond-disabled": [0, 27, 64, 48],
    "V25UI92-disabled-preview": [1600, 1000],
    "V25UI93-disabled-reopen": [35, 27, 8, 0, 96, 64],
    "V25UI94-toggle-read-reset": [False, 140, 5, True, 140, 5],
    "V25UI95-toggle-loss": ["Enabled"],
}
GUI = tuple(key.replace("V24UI", "V25UI") for key in V24_GUI) + tuple(SWITCH_GUI)

# Solid and Through each retain 19 plywood parts, four legs and four collars.
# No reinforcement means zero active diamond limits. The upper brace selector is independent.
FRAME = dict(mode="Solid", enabled=False, grid=[3, 4], width_mm=140, target_mm=5,
             limits=[0, 0], clear=[0, 0], plates=0, diamond_screws=0, solids=27,
             plywood=19, screws=64, blocked=False)
CUSTOM = dict(FRAME, width_mm=120, target_mm=10)
DENSE = dict(FRAME, grid=[4, 4], solids=28, plywood=20, screws=68)
SWITCH_NATIVE = {
    "N62-switch-solid": FRAME,
    "N63-switch-through": dict(FRAME, mode="Through"),
    "N64-switch-off": dict(FRAME, mode="Off", solids=23, plywood=15, screws=56),
    "N65-switch-reopen": CUSTOM,
    "N66-switch-reenable": dict(CUSTOM, enabled=True, limits=[3, 6], clear=[3, 6], plates=8,
                                diamond_screws=32, solids=35, plywood=27, screws=96),
    "N67-switch-dense": DENSE,
    "N68-switch-hold": dict(DENSE, enabled=True, blocked=True, limits=[3, 5], clear=[3, 5]),
    "N69-switch-wire": dict(enabled=False, wiring_blocked=True, access_blocked=True),
    "N70-switch-restore": FRAME,
}
SWITCH_DEFECTS = {
    "N71-switch-loss": "switch saved selection",
    "N72-switch-ghost": "switch link targets",
    "N73-switch-driver": "switch missing driver DiamondCount",
    "N74-switch-totals": "switch screw inventory",
    "N75-switch-reset": "switch reset inputs",
    "N76-switch-status": "switch incorrect status",
}
NATIVE = V24_NATIVE[:-1] + tuple(SWITCH_NATIVE) + tuple(SWITCH_DEFECTS) + ("N21-unchanged",)
DEFECTS = V24_DEFECTS + (
    "D121-toggle-control", "D122-toggle-default", "D123-toggle-type", "D124-diamond-substitution",
    "D125-toggle-gui", "D126-toggle-number", "D127-toggle-retain", "D128-toggle-dense",
    "D129-toggle-guards", "D130-toggle-upgrade", "D131-toggle-disabled", "D132-toggle-preview",
    "D133-toggle-reopen", "D134-toggle-reset", "D135-toggle-loss", "D136-enabled-loss",
    "D137-preview-stale", "D138-model-reuse", "D139-preview-reuse", "D140-toggle-native",
    "D141-toggle-skip", "D142-toggle-detector", "D143-toggle-record", "D144-toggle-false",
    "D145-toggle-plate", "D146-toggle-screws", "D147-toggle-frame", "D148-toggle-through",
    "D149-toggle-off", "D150-toggle-width", "D151-toggle-gap", "D152-toggle-restore",
    "D153-toggle-clear", "D154-toggle-grid", "D155-toggle-hold", "D156-toggle-wire",
    "D157-toggle-access", "D158-toggle-limits", "D159-toggle-status", "D160-toggle-final",
)
REQUIREMENTS = {
    name: tuple(field.replace("V24UI", "V25UI") for field in row)
    for name, row in V24_REQUIREMENTS.items()
}
REQUIREMENTS.update({
    # Description, positive measurement, missing feature, plausible damage.
    "O01": ("Boolean checkbox and VarSet control default to enabled", "V25UI86-diamond-toggle",
            "D121-toggle-control", "D123-toggle-type"),
    "O02": ("Read a disabled board and reset to the enabled defaults", "V25UI94-toggle-read-reset",
            "V25UI95-toggle-loss", "D134-toggle-reset"),
    "O03": ("Upgrade V24 width and gap without losing reinforcement", "V25UI90-diamond-upgrade",
            "D121-toggle-control", "D130-toggle-upgrade"),
    "O04": ("Retain edited width and gap through both checkbox states", "V25UI87-diamond-retain",
            "D121-toggle-control", "D127-toggle-retain"),
    "O05": ("Save and reopen distinct reinforced and frame-only boards", "V25UI93-disabled-reopen",
            "D136-enabled-loss", "D138-model-reuse"),
    "O06": ("Deliver a separate frame-only preview", "V25UI92-disabled-preview",
            "D125-toggle-gui", "D139-preview-reuse"),
    "O07": ("Remove all plates and their screws while retaining the frame", "N62-switch-solid",
            "N71-switch-loss", "N72-switch-ghost"),
    "O08": ("Retain all three upper brace modes and frame fixing counts", "N64-switch-off",
            "D140-toggle-native", "D148-toggle-through"),
    "O09": ("Restore the saved plate width, gap and fixings on re-enabling", "N66-switch-reenable",
            "D141-toggle-skip", "D152-toggle-restore"),
    "O10": ("Deactivate only diamond limits for denser grids", "N67-switch-dense",
            "D143-toggle-record", "D158-toggle-limits"),
    "O11": ("Block incompatible reinforcement without moving members", "N68-switch-hold",
            "N76-switch-status", "D155-toggle-hold"),
    "O12": ("Keep wiring and driver clearance guards active with diamonds disabled", "N69-switch-wire",
            "N73-switch-driver", "D156-toggle-wire"),
})


def package(source, frozen, stock, upper, previous, pilots, plywood, diamonds, macro):
    """Pin V17 through V24. The only additional control is the Boolean selector."""
    check_v24(source, frozen, stock, upper, previous, pilots, plywood, diamonds)
    old, new = literals(diamonds), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS")[:-1] + (DIAMOND_FIELDS,)
    require(old == new, "changed native definitions")
    require(fields == expected and fields[-1][2][0][2] is True, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(diamonds, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def matches(actual, expected):
    """Require exact records. Reject numeric 0/1 in place of false/true and vice versa."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(matches(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(matches(a, b) for a, b in zip(actual, expected, strict=True)))
    return actual == expected and isinstance(actual, bool) == isinstance(expected, bool)


def switches(gui, evidence):
    details = {key: data for key, status, data in gui["checks"]}
    for key, expected in SWITCH_GUI.items():
        require(matches(details[key], expected), "invalid GUI switch result " + key)
    for key, expected in SWITCH_NATIVE.items():
        require(matches(evidence[key], expected), "invalid switch assembly " + key)
    for key, reason in SWITCH_DEFECTS.items():
        require(evidence[key] == dict(detector="switch", rejected=reason), "wrong rejection " + key)


def reports(policy, inputs, gui, native):
    check_ids([(k, status) for k, status, _ in gui["checks"]], GUI, "GUI")
    check_ids([(k, row["status"]) for k, row in native["checks"].items()], NATIVE, "native")
    evidence = {k: row["evidence"] for k, row in native["checks"].items()}
    require(native["status"] == "PASS" and all(evidence.values()), "incomplete native evidence")
    first = evidence["N01-inputs"]
    require(first.get("positions_sha256") == inputs.get("positions") == POSITIONS, "wrong fixing schedule")
    require(first == evidence["N21-unchanged"] and first["source_sha256"] == gui["source"] == policy["reference_sha256"]
            and first["candidate_sha256"] == gui["saved"] == inputs["model"]
            and first["validator_sha256"] == inputs["validator"] and first["helper_sha256"] == inputs["helper"]
            and first["v19_sha256"] == inputs["v19"] and gui["driver"] == inputs["driver"]
            and gui["macro"] == MACRO and gui["preview"] == inputs["preview"], "mixed or stale inputs")
    require(gui.get("enabled") == inputs["enabled"] != inputs["model"]
            and gui.get("enabled_preview") == inputs["enabled_preview"] != inputs["preview"],
            "missing, stale or repeated reinforcement comparison")
    require(first["freecad"][:4] == gui["tool"] == policy["freecad"] and first["occt"] == policy["occt"],
            "wrong toolchain")
    stock = evidence["N02-masters"]
    require(stock["masters"] == 3 and stock["locked_dimensions"] == 26
            and 0 <= stock["max_difference_mm3"] <= 1e-6 and abs(stock["axis_mm"] - 20.1) <= 1e-6
            and abs(stock["notch_mm"] - 41.2) <= 1e-6, "changed locked stock")
    for key, mode, frame, contacts, total, top, ends in (
        ("N03-solid", "Solid", 19, 54, 70, 138, 4), ("N04-recompute", "Solid", 19, 54, 70, 138, 4),
        ("N05-through", "Through", 19, 54, 66, 170, 0), ("N06-off", "Off", 15, 46, 58, 170, 0),
        ("N09-restore", "Solid", 19, 54, 70, 138, 4),
    ):
        row = evidence[key]
        require((row["mode"], row["solids"], row["full_solids"], row["contacts"], row["full_contacts"],
                 row["clashes"], row["end_contacts"], row["paths"], row["setback_mm"]) ==
                (mode, frame, frame + 8, contacts, total, 0, ends, 20, 150)
                and (row["fixing_axes"], row["blocked_bores"], row["blocked_access"], row["access_diameter_mm"],
                     row["access_length_mm"], row["longitudinal_gap_mm"], row["crossmember_gap_mm"]) ==
                    (20, 0, 0, 20, 80, 7, 14)
                and abs(row["notch_mm"] - 41.2) <= 1e-6 and abs(row["leg_top_mm"] - top) <= 1e-6
                and 0 <= row["max_difference_mm3"] <= 1e-6, "invalid assembly " + key)
    for key in ("N07-height", "N08-reopen"):
        row = evidence[key]
        require(row["mode"] == "Solid" and row["height_mm"] == 155 and abs(row["leg_top_mm"] - 143) <= 1e-6
                and row["end_contacts"] == 4, "stale height or missing bearing")
    # Reuse the unchanged seat, pilot, screw and diamond oracles with their original check names.
    check_seats({"checks": [(name.replace("V25UI", "V21UI"), status, data)
                            for name, status, data in gui["checks"]]}, evidence)
    check_pilots({"checks": [(name.replace("V25UI", "V22UI"), status, data)
                             for name, status, data in gui["checks"]]}, evidence)
    check_screws({"checks": [(name.replace("V25UI", "V23UI"), status, data)
                             for name, status, data in gui["checks"]]}, evidence)
    check_diamonds({"checks": [(name.replace("V25UI", "V24UI"), status, data)
                               for name, status, data in gui["checks"]]}, evidence)
    switches(gui, evidence)
    detectors = ("missing", "missing", "profile", "profile", "interference", "bearing",
                 "driver", "slot", "geometry", "detached", "mode", "flange", "flange", "flange",
                 "interference", "driver", "driver", "flange")
    detectors += ("pilot",) * 6 + ("control",) + ("screw",) * 7
    detectors += ("diamond", "diamond", "diamond", "wire", "screw", "diamond", "diamond")
    damaged = V21_NATIVE[9:-1] + PILOT_DEFECTS + SCREW_DEFECTS + DIAMOND_DEFECTS
    for key, expected in zip(damaged, detectors, strict=True):
        row = evidence[key]
        require(row["detector"] == expected and row["rejected"].startswith(expected + " "),
                "wrong rejection " + key)
    lines, seen = gui["coverage"]["executable"], gui["coverage"]["covered"]
    require(sha(str(lines).encode()) == LINE_TABLE and seen == sorted(set(seen))
            and set(seen) <= set(lines) and len(seen)*100 >= 96*len(lines), "coverage loss")
    return dict(executable=len(lines), covered=len(seen), uncovered=sorted(set(lines)-set(seen)))


def inventory(negative):
    require(tuple(negative) == DEFECTS, "wrong defect inventory")
    tests = GUI + NATIVE + DEFECTS
    require(len(set(tests)) == len(tests) == 331, "lost or duplicate check")
    require(len(REQUIREMENTS) == 59, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
