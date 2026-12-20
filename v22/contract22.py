"""Independent release criteria for the V22 collar pilots approved in corner review 07."""
import ast

from acceptance import literals
from contract import check_ids, require, sha
from contract20 import declaration
from contract21 import GUI as V21_GUI, NATIVE as V21_NATIVE, REQUIREMENTS as V21_REQUIREMENTS
from contract21 import package as check_v21, seats as check_seats
from defects21 import IDS as V21_DEFECTS

MACRO = "18f75812ef9451e3a76a67f71769322a4f0154f22b48c3bad6212d3fb87aefdf"
# Executable line table from static disassembly on the pinned FreeCAD runtime.
LINE_TABLE = "d942bac1f2c8432e84650450758dabb518a308f30763fbfb8445dcde229d7699"
PILOT_FIELDS = ("CollarPilotParameters", "Collar pilots", (
    ("PilotDiameter", "Pilot diameter", 2.0),
    ("PilotDepth", "Pilot depth", 8.0),
))
GUI = tuple(key.replace("V21UI", "V22UI") for key in V21_GUI) + (
    "V22UI51-pilot-controls", "V22UI52-pilot-cycle", "V22UI53-pilot-edit",
    "V22UI54-pilot-read", "V22UI55-pilot-reset", "V22UI56-pilot-diameter",
    "V22UI57-pilot-depth", "V22UI58-pilot-loss", "V22UI59-pilot-legacy",
)
PILOT_DEFECTS = (
    "N31-pilot-loss", "N32-pilot-shift", "N33-pilot-depth", "N34-pilot-breakthrough",
    "N35-pilot-face", "N36-pilot-extra", "N37-pilot-driver",
)
NATIVE = V21_NATIVE[:-1] + ("N29-pilot-edit", "N30-pilot-reopen") + PILOT_DEFECTS + ("N21-unchanged",)
DEFECTS = V21_DEFECTS + (
    "D37-missing-control", "D38-wrong-default", "D39-pilot-record", "D40-missing-side",
    "D41-missing-seat", "D42-axis-drift", "D43-blind-floor", "D44-stale-diameter",
    "D45-stale-depth", "D46-extra-end", "D47-wrong-brace", "D48-two-patterns",
    "D49-stale-read", "D50-legacy-default", "D51-misreported-error", "D52-skipped-pilot",
)
# Keep each earlier requirement. The V22 GUI runs its own copy of every check.
REQUIREMENTS = {
    name: tuple(field.replace("V21UI", "V22UI") for field in row)
    for name, row in V21_REQUIREMENTS.items()
}
REQUIREMENTS.update({
    # Description, positive measurement, missing feature, plausible damage.
    "P01": ("Independent 2 mm diameter and 8 mm depth controls", "V22UI51-pilot-controls",
            "D37-missing-control", "D38-wrong-default"),
    "P02": ("Only the seated brace gets six pilots per corner", "V22UI52-pilot-cycle",
            "N31-pilot-loss", "N36-pilot-extra"),
    "P03": ("Match all 48 collar axes, including side and end panels", "N03-solid",
            "D40-missing-side", "N32-pilot-shift"),
    "P04": ("Blind cuts start at contact and leave 4 mm in 12 mm plywood", "N05-through",
            "N31-pilot-loss", "N34-pilot-breakthrough"),
    "P05": ("Control edits survive save and reopen", "N30-pilot-reopen",
            "N37-pilot-driver", "N33-pilot-depth"),
    "P06": ("Mode and height changes follow the correct contact face", "N08-reopen",
            "D41-missing-seat", "N35-pilot-face"),
    "P07": ("Read existing controls, default old boards and reject invalid inputs", "V22UI54-pilot-read",
            "V22UI58-pilot-loss", "D49-stale-read"),
})


def package(source, frozen, stock, upper, previous, macro):
    """Validate V17–V21 before checking the sole permitted addition to the field table."""
    check_v21(source, frozen, stock, upper, previous)
    old, new = literals(previous), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS") + (PILOT_FIELDS,)
    require(old == new, "changed native definitions")
    require(fields == expected, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(previous, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def pilots(gui, evidence):
    """Check the three distinct interfaces, including results after edits and reopening."""
    details = {key: data for key, status, data in gui["checks"]}
    require(details["V22UI51-pilot-controls"] == details["V22UI55-pilot-reset"] ==
            details["V22UI59-pilot-legacy"] == [2, 8], "wrong pilot defaults")
    require(details["V22UI52-pilot-cycle"] == {
        "Solid": [24, 0, 12, 12], "Through": [0, 24, 12, 12], "Off": [0, 24, 12, 12]
    }, "wrong GUI pilot pattern")
    require(details["V22UI53-pilot-edit"] == [1.8, 7, 48] and
            details["V22UI54-pilot-read"] == [1.8, 7], "stale pilot controls")
    for key in ("V22UI56-pilot-diameter", "V22UI57-pilot-depth", "V22UI58-pilot-loss"):
        require(isinstance(details[key], str) and "pilot" in details[key].lower(), "missing pilot rejection")
    for key, seat, diameter, depth in (
        ("N03-solid", "upper", 2, 8), ("N04-recompute", "upper", 2, 8),
        ("N05-through", "lower", 2, 8), ("N06-off", "lower", 2, 8),
        ("N07-height", "upper", 2, 8), ("N08-reopen", "upper", 2, 8),
        ("N09-restore", "upper", 2, 8), ("N29-pilot-edit", "upper", 1.8, 7),
        ("N30-pilot-reopen", "upper", 1.8, 7),
    ):
        row = evidence[key].get("pilots", {})
        require((row.get("brace"), row.get("side"), row.get("end"), row.get("seat")) == (24, 12, 12, seat)
                and abs(row.get("diameter_mm", -1) - diameter) <= 1e-6
                and abs(row.get("depth_mm", -1) - depth) <= 1e-6
                and abs(row.get("back_mm", -1) - (12 - depth)) <= 1e-6
                and 0 <= row.get("max_axis_error_mm", -1) <= 1e-6, "invalid pilots " + key)


def reports(policy, inputs, gui, native):
    check_ids([(k, status) for k, status, _ in gui["checks"]], GUI, "GUI")
    check_ids([(k, row["status"]) for k, row in native["checks"].items()], NATIVE, "native")
    evidence = {k: row["evidence"] for k, row in native["checks"].items()}
    require(native["status"] == "PASS" and all(evidence.values()), "incomplete native evidence")
    first = evidence["N01-inputs"]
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
    # Feed the unchanged V21 seating oracle its original check names.
    check_seats({"checks": [(name.replace("V22UI", "V21UI"), status, data)
                            for name, status, data in gui["checks"]]}, evidence)
    pilots(gui, evidence)
    detectors = ("missing", "missing", "profile", "profile", "interference", "bearing",
                 "driver", "slot", "geometry", "detached", "mode", "flange", "flange", "flange",
                 "interference", "driver", "driver", "flange")
    detectors += ("pilot",) * 6 + ("control",)
    for key, expected in zip(V21_NATIVE[9:-1] + PILOT_DEFECTS, detectors, strict=True):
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
    require(len(set(tests)) == len(tests) == 148, "lost or duplicate check")
    require(len(REQUIREMENTS) == 24, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
