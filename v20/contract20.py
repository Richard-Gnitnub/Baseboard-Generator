"""Independent release criteria for the three V20 upper brace options."""
import ast

from contract import check_ids, require, sha
from acceptance import literals
from contract19 import GUI as V19_GUI, package as check_v19

MACRO = "5250ed353c0fd54cd65b6319343becee20e31ef8e490a19c4458d8b5e755c63f"
# Line table from disassembly on the pinned FreeCAD runtime, before GUI execution.
LINE_TABLE = "13d350a997f525126186a7b7db195a49a8a89cf5b6549428489ee7764e076632"
GUI = tuple(key.replace("V19UI", "V20UI") for key in V19_GUI) + (
    "V20UI32-options", "V20UI33-through", "V20UI34-off", "V20UI35-solid", "V20UI36-summary",
    "V20UI37-read", "V20UI38-cycle", "V20UI39-height", "V20UI40-reset", "V20UI41-mode-loss",
    "V20UI42-leg-drift", "V20UI43-upper-cut", "V20UI44-lower-cut",
)
NATIVE = (
    "N01-inputs", "N02-masters", "N03-solid", "N04-recompute", "N05-through", "N06-off",
    "N07-height", "N08-reopen", "N09-restore", "N10-upper", "N11-lower", "N12-notch",
    "N13-closed", "N14-high", "N15-short", "N16-driver", "N17-slot", "N18-stock",
    "N19-detached", "N20-mode", "N21-unchanged",
)
# Each decision has a positive case and two independent ways of losing it.
REQUIREMENTS = {
    "U01": ("Single board-wide selector with Through default", "V20UI32-options", "D01-selector", "D02-default"),
    "U02": ("Off removes all upper braces and slots", "N06-off", "D03-options", "D15-off"),
    "U03": ("Through retains V19 placement A", "N05-through", "N10-upper", "D16-through"),
    "U04": ("Solid keeps the full original pad and tabs", "N03-solid", "N10-upper", "N12-notch"),
    "U05": ("Both walls retain their matching slots", "V20UI35-solid", "N17-slot", "D17-contacts"),
    "U06": ("All lower passages remain open", "N04-recompute", "N11-lower", "N13-closed"),
    "U07": ("Leg ends meet the underside without overlap", "N09-restore", "N15-short", "N14-high"),
    "U08": ("Leg placement follows height after reopening", "N08-reopen", "N16-driver", "D18-height"),
    "U09": ("Leg and both collars match V17", "N02-masters", "D05-stock", "N18-stock"),
    "U10": ("Original end fixings remain accessible", "N03-solid", "V20UI24-missing", "D19-access"),
    "U11": ("VarSet and GUI retain all three modes", "V20UI38-cycle", "V20UI41-mode-loss", "N20-mode"),
    "U12": ("Complete assembly, live drivers and visible links", "V20UI28-visible", "N19-detached", "V20UI42-leg-drift"),
}


def declaration(raw, key):
    nodes = [n.value for n in ast.parse(raw).body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == key for t in n.targets)]
    require(len(nodes) == 1, "missing or duplicate " + key)
    return nodes[0]


def package(source, frozen, previous, macro):
    # The V19 verifier unpacks each accessory against the original V17 body.
    check_v19(source, frozen, previous)
    old, new = literals(previous), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS")
    require(old == new, "changed native definitions")
    expected = tuple((group, title, tuple(
        ("UpperBraceMode", "Upper brace", "Through") if key == "UpperBracesEnabled" else
        ("PassThroughEnabled", "Lower passages (fixed)", True) if key == "PassThroughEnabled" else
        (key, caption, default) for key, caption, default in rows)) for group, title, rows in expected)
    require(fields == expected, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(previous, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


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
    detectors = ("missing", "missing", "profile", "profile", "interference", "bearing",
                 "driver", "slot", "geometry", "detached", "mode")
    for key, expected in zip(NATIVE[9:20], detectors, strict=True):
        row = evidence[key]
        require(row["detector"] == expected and row["rejected"].startswith(expected + " "),
                "wrong rejection " + key)
    lines, seen = gui["coverage"]["executable"], gui["coverage"]["covered"]
    require(sha(str(lines).encode()) == LINE_TABLE and seen == sorted(set(seen))
            and set(seen) <= set(lines) and len(seen)*100 >= 96*len(lines), "coverage loss")
    return dict(executable=len(lines), covered=len(seen), uncovered=sorted(set(lines)-set(seen)))


def inventory(negative):
    tests = GUI + NATIVE + tuple(negative)
    require(len(set(tests)) == len(tests) == 90, "lost or duplicate check")
    require(len(REQUIREMENTS) == 12, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
