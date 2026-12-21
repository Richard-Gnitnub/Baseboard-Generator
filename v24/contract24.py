"""Independent acceptance criteria for V24 reinforcement and the complete V23 frame."""
import ast

from acceptance import literals
from contract import check_ids, require, sha
from contract20 import declaration
from contract21 import NATIVE as V21_NATIVE, seats as check_seats
from contract22 import PILOT_DEFECTS, pilots as check_pilots
from contract23 import GUI as V23_GUI, NATIVE as V23_NATIVE, REQUIREMENTS as V23_REQUIREMENTS
from contract23 import DEFECTS as V23_DEFECTS, POSITIONS, SCREW_DEFECTS, package as check_v23, screws as check_screws

MACRO = "77d92a6556fd84b6570eb00f00013ec2533844c3bc37dd49a0d7e974140243d7"
# Executable line table from static disassembly on the pinned FreeCAD runtime.
LINE_TABLE = "17ae620f3471bb747d5b39efcda1d79c93876257b4c92339b29c0d2ad2e77767"
DIAMOND_FIELDS = ("DiamondParameters", "Reinforcing diamonds", (
    ("DiamondWidth", "Diamond width", 140.0),
    ("MinimumGap", "Minimum gap", 5.0),
))

# Approved review 02. Pitch ceilings are separate from geometrically clear grids.
DIAMOND_GUI = {
    "V24UI71-diamond-controls": [140, 5],
    "V24UI72-diamond-limits": [3, 5, 8],
    "V24UI73-diamond-edit": [120, 5, 4, 6, 12],
    "V24UI74-diamond-read": [120, 5],
    "V24UI75-diamond-reset": [140, 5],
    "V24UI76-diamond-legacy": [140, 5],
    "V24UI77-diamond-max": [3, 5, 11],
    "V24UI78-diamond-spacing": [4, 4, 140, 5],
    "V24UI79-diamond-wire": [95, 4],
    "V24UI80-diamond-loss": ["DiamondWidth", "MinimumGap"],
    "V24UI81-diamond-boundary": [948, 5, 949, 6],
    "V24UI82-diamond-clear": [4, 6, 3, 6],
    "V24UI83-diamond-invalid": [99, 4.999],
    "V24UI84-diamond-insets": [114, 106, 100, 2, 2, 4],
    "V24UI85-diamond-gap": [949, 5, 6, 10, 5],
}
GUI = tuple(key.replace("V23UI", "V24UI") for key in V23_GUI) + tuple(DIAMOND_GUI)
DIAMOND_DEFECTS = (
    "N55-diamond-loss", "N56-diamond-shift", "N57-diamond-outline", "N58-diamond-wire",
    "N59-diamond-screw", "N60-diamond-driver", "N61-diamond-gap",
)
NATIVE = V23_NATIVE[:-1] + (
    "N47-diamond-solid", "N48-diamond-through", "N49-diamond-off", "N50-diamond-count",
    "N51-diamond-limit", "N52-diamond-size", "N53-diamond-reopen", "N54-diamond-restore",
) + DIAMOND_DEFECTS + ("N21-unchanged",)
DEFECTS = V23_DEFECTS + (
    "D81-width-control", "D82-width-default", "D83-gap-control", "D84-gap-default",
    "D85-plywood-substitution", "D86-diamond-gui", "D87-diamond-defaults", "D88-diamond-maxima",
    "D89-diamond-edit", "D90-diamond-read", "D91-diamond-reset", "D92-diamond-legacy",
    "D93-diamond-max", "D94-diamond-spacing", "D95-diamond-wire", "D96-diamond-controls",
    "D97-diamond-rounding", "D98-diamond-clear", "D99-diamond-invalid", "D100-diamond-insets",
    "D101-diamond-gap", "D102-diamond-native", "D103-diamond-skip", "D104-diamond-detector",
    "D105-diamond-missing", "D106-diamond-extra", "D107-diamond-exclusion", "D108-diamond-contacts",
    "D109-diamond-screws", "D110-diamond-access", "D111-diamond-axis", "D112-diamond-clash",
    "D113-diamond-outline", "D114-diamond-wire-gap", "D115-diamond-edge-gap", "D116-diamond-target",
    "D117-diamond-limit", "D118-diamond-block", "D119-diamond-reopen", "D120-diamond-restore",
)
REQUIREMENTS = {
    name: tuple(field.replace("V23UI", "V24UI") for field in row)
    for name, row in V23_REQUIREMENTS.items()
}
REQUIREMENTS.update({
    # Description, positive measurement, missing feature, plausible damage.
    "R01": ("Independent 140 mm diamond width in GUI and VarSet", "V24UI71-diamond-controls",
            "D81-width-control", "D82-width-default"),
    "R02": ("Independent minimum gap of 5 mm affects the pitch ceiling", "V24UI85-diamond-gap",
            "D83-gap-control", "D84-gap-default"),
    "R03": ("Read, reset and upgrade boards without stale controls", "V24UI74-diamond-read",
            "V24UI80-diamond-loss", "D92-diamond-legacy"),
    "R04": ("Floor both pitch limits before display and retain the selected grid", "V24UI81-diamond-boundary",
            "D86-diamond-gui", "D88-diamond-maxima"),
    "R05": ("Reject excessive counts without shrinking plates or moving members", "N51-diamond-limit",
            "D102-diamond-native", "D118-diamond-block"),
    "R06": ("Distinguish largest clear grid from the spacing limit", "V24UI82-diamond-clear",
            "D77-wiring-loss", "D98-diamond-clear"),
    "R07": ("Omit only lower brace crossings, recalculate after inset changes", "V24UI84-diamond-insets",
            "N55-diamond-loss", "D107-diamond-exclusion"),
    "R08": ("Centre clipped plates under intact half-laps with two contacts each", "N47-diamond-solid",
            "D105-diamond-missing", "N57-diamond-outline"),
    "R09": ("Retain all three brace modes and avoid interference", "N49-diamond-off",
            "D108-diamond-contacts", "D112-diamond-clash"),
    "R10": ("Fit four accessible countersinks per plate, clear of wiring", "N48-diamond-through",
            "D109-diamond-screws", "N58-diamond-wire"),
    "R11": ("Recompute plate count and edge gaps when grid counts change", "N50-diamond-count",
            "N60-diamond-driver", "N61-diamond-gap"),
    "R12": ("Resized plates and live controls survive save, reopen and restore", "N53-diamond-reopen",
            "D103-diamond-skip", "D119-diamond-reopen"),
})


def package(source, frozen, stock, upper, previous, pilots, plywood, macro):
    """Require the complete V23 chain and only the reviewed additional VarSet group."""
    check_v23(source, frozen, stock, upper, previous, pilots, plywood)
    old, new = literals(plywood), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS") + (DIAMOND_FIELDS,)
    require(old == new, "changed native definitions")
    require(fields == expected, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(plywood, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def diamonds(gui, evidence):
    details = {key: data for key, status, data in gui["checks"]}
    for key, expected in DIAMOND_GUI.items():
        require(details[key] == expected, "invalid GUI diamond result " + key)
    held = evidence["N51-diamond-limit"]
    require(held == dict(grid=[4, 4], limits=[3, 5], width_mm=140, target_mm=5, blocked=True)
            and held["blocked"] is True, "unblocked grid or stale limits")

    # Reviewed 900 × 600 frame. Along Y, spans of 376 mm divide into two or three pitches.
    # Along X the fifth crossmember brings the minimum pitch down to 676 / 4 = 169 mm.
    for key, mode, grid, limits, width, plates, solids, gap in (
        ("N47-diamond-solid", "Solid", [3, 4], [3, 5], 140, 8, 35, 48),
        ("N48-diamond-through", "Through", [3, 4], [3, 5], 140, 8, 35, 48),
        ("N49-diamond-off", "Off", [3, 4], [3, 5], 140, 8, 31, 48),
        ("N50-diamond-count", "Solid", [3, 5], [3, 5], 140, 11, 39, 29),
        ("N52-diamond-size", "Solid", [4, 4], [4, 6], 120, 12, 40, 16 / 3),
        ("N53-diamond-reopen", "Solid", [4, 4], [4, 6], 120, 12, 40, 16 / 3),
        ("N54-diamond-restore", "Solid", [3, 4], [3, 5], 140, 8, 35, 48),
    ):
        row = evidence[key]
        require(row.get("blocked") is False and
                (row.get("mode"), row.get("grid"), row.get("limits"), row.get("width_mm"),
                 row.get("target_mm"), row.get("plates"), row.get("excluded"), row.get("solids"),
                 row.get("contacts"), row.get("screws"), row.get("gauges"), row.get("clashes")) ==
                (mode, grid, limits, width, 5, plates, 4, solids, plates * 2, plates * 4, plates * 4, 0),
                "invalid diamond assembly " + key)
        # Independent trial margin at the outer rows with 24 mm screw offsets.
        require(abs(row.get("gap_mm", -1) - gap) <= 1e-6
                and abs(row.get("wire_mm", -1) - 16.11772003) <= 1e-6
                and 0 <= row.get("max_difference_mm3", -1) <= 1e-6
                and 0 <= row.get("max_axis_error_mm", -1) <= 1e-6,
                "invalid diamond geometry " + key)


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
    # Reuse the unchanged seat, pilot and screw oracles with their original check names.
    check_seats({"checks": [(name.replace("V24UI", "V21UI"), status, data)
                            for name, status, data in gui["checks"]]}, evidence)
    check_pilots({"checks": [(name.replace("V24UI", "V22UI"), status, data)
                             for name, status, data in gui["checks"]]}, evidence)
    check_screws({"checks": [(name.replace("V24UI", "V23UI"), status, data)
                             for name, status, data in gui["checks"]]}, evidence)
    diamonds(gui, evidence)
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
    require(len(set(tests)) == len(tests) == 266, "lost or duplicate check")
    require(len(REQUIREMENTS) == 47, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
