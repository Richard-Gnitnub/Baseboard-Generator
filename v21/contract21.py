"""Independent release criteria for V21 collar placement against each solid upper brace."""
import ast

from contract import check_ids, require, sha
from acceptance import literals
from contract20 import GUI as V20_GUI, NATIVE as V20_NATIVE, declaration, package as check_v20

MACRO = "658439947bb40b35825a3956f59a5500415db8b044d49c53ae28819aea07df7d"
# Executable line table from static disassembly on the pinned FreeCAD runtime.
LINE_TABLE = "793db78eec4e1dcdd19d6f154fde2c1c95f4f7898ce675b56356d0b15ad4eab8"
GUI = tuple(key.replace("V20UI", "V21UI") for key in V20_GUI) + (
    "V21UI45-solid-flanges", "V21UI46-seat-cycle", "V21UI47-seat-height",
    "V21UI48-seat-loss", "V21UI49-rotation-loss", "V21UI50-short-brace",
)
NATIVE = V20_NATIVE[:-1] + (
    "N22-no-flange", "N23-inverted", "N24-gap", "N25-clash", "N26-height-link",
    "N27-turn-link", "N28-short-brace", "N21-unchanged",
)
# V17 Body009, flange face at local Z=0. Lower stock loses 81.4 mm² to the notch.
FULL_AREA = 3235.70513684086
LOWER_AREA = 3154.30513684086
# Each decision has a positive case and two independent ways of losing it.
REQUIREMENTS = {
    "U01": ("Single board-wide selector with Through default", "V21UI32-options", "D01-selector", "D02-default"),
    "U02": ("Off removes all upper braces and slots", "N06-off", "D03-options", "D15-off"),
    "U03": ("Through retains V19 placement A", "N05-through", "N10-upper", "D16-through"),
    "U04": ("Solid keeps the full original pad and tabs", "N03-solid", "N10-upper", "N12-notch"),
    "U05": ("Both walls retain their matching slots", "V21UI35-solid", "N17-slot", "D17-contacts"),
    "U06": ("All lower passages remain open", "N04-recompute", "N11-lower", "N13-closed"),
    "U07": ("Leg ends meet the underside without overlap", "N09-restore", "N15-short", "N14-high"),
    "U08": ("Leg placement follows height after reopening", "N08-reopen", "N16-driver", "D18-height"),
    "U09": ("Leg and both collars match V17", "N02-masters", "D05-stock", "N18-stock"),
    "U10": ("Original end fixings remain accessible", "N03-solid", "V21UI24-missing", "D19-access"),
    "U11": ("VarSet and GUI retain all three modes", "V21UI38-cycle", "V21UI41-mode-loss", "N20-mode"),
    "U12": ("Complete assembly, live drivers and visible links", "V21UI28-visible", "N19-detached", "V21UI42-leg-drift"),
    "C01": ("Four full flanges face up under solid braces", "V21UI45-solid-flanges", "N22-no-flange", "N23-inverted"),
    "C02": ("Solid seats touch without overlap", "N03-solid", "N24-gap", "N25-clash"),
    "C03": ("Follow height after saving", "V21UI47-seat-height", "N26-height-link", "D29-stale-seat"),
    "C04": ("Restore lower seating in Through and Off", "V21UI46-seat-cycle", "N27-turn-link", "D30-mode"),
    "C05": ("Solid requires complete flange support", "V21UI50-short-brace", "N28-short-brace", "D35-limit"),
}


def package(source, frozen, stock, previous, macro):
    # Validate the chain back to each original V17 BRep before comparing the new macro.
    check_v20(source, frozen, stock, previous)
    old, new = literals(previous), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS")
    require(old == new, "changed native definitions")
    require(fields == expected, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(previous, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def seats(gui, evidence):
    # Check real surface areas. A reversed collar can touch at the correct Z
    # with the opposite end and still have the expected number of contacts.
    def corner_areas(measured, target):
        require(set(measured) == {"SW", "SE", "NE", "NW"} and
                all(abs(v-target) <= 1e-6 for v in measured.values()), "GUI flange area")

    details = {key: data for key, status, data in gui["checks"]}
    corner_areas(details["V21UI45-solid-flanges"], FULL_AREA)
    corner_areas(details["V21UI47-seat-height"], FULL_AREA)
    cycle = details["V21UI46-seat-cycle"]
    require(set(cycle) == {"Solid", "Through", "Off"}, "GUI flange cycle")
    for mode, area in (("Solid", FULL_AREA), ("Through", LOWER_AREA), ("Off", LOWER_AREA)):
        corner_areas(cycle[mode], area)
    for key, area, z, gap in (
        ("N03-solid", FULL_AREA, 138, 16), ("N04-recompute", FULL_AREA, 138, 16),
        ("N05-through", LOWER_AREA, 12, 16), ("N06-off", LOWER_AREA, 12, None),
        ("N07-height", FULL_AREA, 143, 21), ("N08-reopen", FULL_AREA, 143, 21),
        ("N09-restore", FULL_AREA, 138, 16),
    ):
        row = evidence[key]
        measured = row.get("opposite_gap_mm")
        require(row.get("flange_count") == 4 and abs(row.get("flange_z_mm", -1)-z) <= 1e-6
                and abs(row.get("flange_area_mm2", 0)-area) <= 1e-6 and "opposite_gap_mm" in row
                and (measured is None if gap is None else measured is not None and abs(measured-gap) <= 1e-6),
                "invalid flange " + key)
    limit = evidence["N28-short-brace"]
    require(limit["limit_mm"] == 140 and limit["margin_mm"] == -5 and abs(limit["loss_mm2"]-12.5) <= 1e-6
            and abs(limit["limit_area_mm2"]-FULL_AREA) <= 1e-6, "flange support limit")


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
    seats(gui, evidence)
    detectors = ("missing", "missing", "profile", "profile", "interference", "bearing",
                 "driver", "slot", "geometry", "detached", "mode", "flange", "flange", "flange",
                 "interference", "driver", "driver", "flange")
    for key, expected in zip(NATIVE[9:-1], detectors, strict=True):
        row = evidence[key]
        require(row["detector"] == expected and row["rejected"].startswith(expected + " "),
                "wrong rejection " + key)
    lines, seen = gui["coverage"]["executable"], gui["coverage"]["covered"]
    require(sha(str(lines).encode()) == LINE_TABLE and seen == sorted(set(seen))
            and set(seen) <= set(lines) and len(seen)*100 >= 96*len(lines), "coverage loss")
    return dict(executable=len(lines), covered=len(seen), uncovered=sorted(set(lines)-set(seen)))


def inventory(negative):
    tests = GUI + NATIVE + tuple(negative)
    require(len(set(tests)) == len(tests) == 114, "lost or duplicate check")
    require(len(REQUIREMENTS) == 17, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
