"""Independent release criteria for the V23 plywood fixings and the complete V22 frame."""
import ast

from acceptance import literals
from contract import check_ids, require, sha
from contract20 import declaration
from contract21 import NATIVE as V21_NATIVE, seats as check_seats
from contract22 import GUI as V22_GUI, NATIVE as V22_NATIVE, REQUIREMENTS as V22_REQUIREMENTS
from contract22 import DEFECTS as V22_DEFECTS, PILOT_DEFECTS, package as check_v22, pilots as check_pilots

MACRO = "a3cfc0c573c146014321853d9fa5f15604fcdcf4985678f17c3d777610207fb1"
# Executable line table from static disassembly on the pinned FreeCAD runtime.
LINE_TABLE = "393e9ae30c4fa2ce2b1df39d76dc45fabced2695473c04d6d32a085d3a67e5c1"
# Approved Trial-positions.csv with repository LF line endings.
POSITIONS = "452aa1d5956c4a57a69f5b88a6e1ec83e1ef9688e4d69fcd7f53606212b736a5"
SCREW_FIELDS = ("PlywoodScrewParameters", "Plywood screws", (
    ("ScrewDiameter", "Screw diameter", 3.5),
    ("ScrewLength", "Screw length", 30.0),
    ("ClearanceDiameter", "Clearance diameter", 4.0),
    ("HeadDiameter", "Countersink diameter", 8.0),
    ("BraceStation", "Brace station", 110.0),
    ("GridStation", "Grid station", 30.0),
    ("CornerStation", "Corner station", 30.0),
))
GUI = tuple(key.replace("V22UI", "V23UI") for key in V22_GUI) + (
    "V23UI60-screw-controls", "V23UI61-screw-cycle", "V23UI62-screw-edit",
    "V23UI63-screw-read", "V23UI64-screw-reset", "V23UI65-screw-legacy",
    "V23UI66-screw-invalid", "V23UI67-screw-edge", "V23UI68-screw-loss", "V23UI69-screw-status", "V23UI70-wiring",
)
SCREW_DEFECTS = (
    "N40-screw-loss", "N41-screw-shift", "N42-screw-cone", "N43-screw-diameter",
    "N44-screw-tab", "N45-screw-extra", "N46-screw-driver",
)
NATIVE = V22_NATIVE[:-1] + ("N38-screw-edit", "N39-screw-reopen") + SCREW_DEFECTS + ("N21-unchanged",)
DEFECTS = V22_DEFECTS + (
    "D53-screw-control", "D54-screw-default", "D55-schedule-loss", "D56-schedule-repin",
    "D57-screw-record", "D58-corner-loss", "D59-off-extra", "D60-grid-count",
    "D61-underside-loss", "D62-screw-clearance", "D63-screw-head", "D64-screw-reach",
    "D65-screw-axis", "D66-screw-total", "D67-screw-cycle", "D68-screw-read",
    "D69-screw-reset", "D70-screw-legacy", "D71-screw-message", "D72-screw-detector",
    "D73-skipped-screw", "D74-pilot-coupling", "D75-screw-coupling", "D76-screw-station", "D77-wiring-loss", "D78-wiring-clash",
    "D79-gauge-loss", "D80-screw-separation",
)
REQUIREMENTS = {
    name: tuple(field.replace("V22UI", "V23UI") for field in row)
    for name, row in V22_REQUIREMENTS.items()
}
REQUIREMENTS.update({
    # Description, positive measurement, missing feature, plausible damage.
    "S01": ("Seven independent controls for 3.5 × 30 mm screws and their entries", "V23UI60-screw-controls",
            "D53-screw-control", "D54-screw-default"),
    "S02": ("Keep the reviewed entry centres and drive directions", "N01-inputs",
            "D55-schedule-loss", "D56-schedule-repin"),
    "S03": ("A · Three alternating panel entries at each corner", "N03-solid",
            "D58-corner-loss", "N42-screw-cone"),
    "S04": ("B · Two panel entries per fitted brace, none for absent braces", "N06-off",
            "N40-screw-loss", "N45-screw-extra"),
    "S05": ("C · Both shoulders at each grid end, clear of the tab", "N05-through",
            "D60-grid-count", "N44-screw-tab"),
    "S06": ("D · Eight lower brace entries into outer grid members", "N04-recompute",
            "D61-underside-loss", "N41-screw-shift"),
    "S07": ("4 mm clearance, 8 mm countersink and 18 mm nominal reach", "N09-restore",
            "D57-screw-record", "N43-screw-diameter"),
    "S08": ("Parameter edits survive reopening without changing collar pilots", "N39-screw-reopen",
            "N46-screw-driver", "D74-pilot-coupling"),
    "S09": ("Read existing values, default legacy boards and reject invalid entries", "V23UI63-screw-read",
            "V23UI68-screw-loss", "D68-screw-read"),
    "S10": ("Keep the grid countersinks clear of the wiring apertures", "V23UI70-wiring",
            "D77-wiring-loss", "D78-wiring-clash"),
    "S11": ("Preserve the reviewed driver access and separation", "N03-solid",
            "D79-gauge-loss", "D80-screw-separation"),
})


def package(source, frozen, stock, upper, previous, pilots, macro):
    """Require the complete V22 chain and only the approved new field group."""
    check_v22(source, frozen, stock, upper, previous, pilots)
    old, new = literals(pilots), literals(macro)
    fields = new.pop("FIELDS")
    expected = old.pop("FIELDS") + (SCREW_FIELDS,)
    require(old == new, "changed native definitions")
    require(fields == expected, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(pilots, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def screws(gui, evidence):
    """Check the GUI by entry face and the installed geometry by joint group."""
    details = {key: data for key, status, data in gui["checks"]}
    require(details["V23UI60-screw-controls"] == details["V23UI64-screw-reset"] ==
            details["V23UI65-screw-legacy"] == [3.5, 30, 4, 8, 110, 30, 30], "wrong screw defaults")
    require(details["V23UI61-screw-cycle"] == {
        "Solid": [28, 28, 8], "Through": [28, 28, 8], "Off": [24, 24, 8]
    }, "wrong GUI screw pattern")
    require(details["V23UI62-screw-edit"] == [64, 7.5, 4.2, 111, 29, 31] and
            details["V23UI63-screw-read"] == [3.5, 30, 4.2, 7.5, 111, 29, 31], "stale screw controls")
    for key in ("V23UI66-screw-invalid", "V23UI67-screw-edge", "V23UI68-screw-loss", "V23UI69-screw-status"):
        require(isinstance(details[key], str) and "screw" in details[key].lower(), "missing screw rejection")

    require(details["V23UI70-wiring"] == [650, 5, 4, 750], "wiring clash")

    def pattern(key, braces=16, clearance=4, head=8, reach=18, stations=(110, 30, 30)):
        row = evidence[key].get("screws", {})
        require(row.get("groups") == [12, braces, 28, 8] and row.get("count") == 48 + braces
                and abs(row.get("screw_mm", -1) - 3.5) <= 1e-6
                and abs(row.get("clearance_mm", -1) - clearance) <= 1e-6
                and abs(row.get("head_mm", -1) - head) <= 1e-6
                and abs(row.get("engagement_mm", -1) - reach) <= 1e-6
                and row.get("stations_mm") == list(stations)
                and 0 <= row.get("max_axis_error_mm", -1) <= 1e-6, "invalid screws " + key)

    for key in ("N03-solid", "N04-recompute", "N05-through", "N07-height", "N08-reopen",
                "N09-restore", "N29-pilot-edit", "N30-pilot-reopen"):
        pattern(key)
    pattern("N06-off", braces=8)
    for key, count, joints in (("N03-solid", 64, 42), ("N05-through", 64, 42), ("N06-off", 56, 34)):
        row = evidence[key]["screws"]
        require((row.get("gauges"), row.get("addressed")) == (count, joints)
                and abs(row.get("min_gap_mm", -1) - 10.25) <= 1e-6, "screw access or separation")
    for key in ("N38-screw-edit", "N39-screw-reopen"):
        pattern(key, clearance=4.2, head=7.8, reach=17, stations=(112, 31, 31))
        row = evidence[key].get("pilots", {})
        require((row.get("brace"), row.get("side"), row.get("end"), row.get("seat")) == (24, 12, 12, "upper")
                and abs(row.get("diameter_mm", -1) - 2) <= 1e-6
                and abs(row.get("depth_mm", -1) - 8) <= 1e-6
                and abs(row.get("back_mm", -1) - 4) <= 1e-6
                and 0 <= row.get("max_axis_error_mm", -1) <= 1e-6, "changed pilots during screw edit " + key)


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
    # Feed the unchanged V21 seating oracle its original check names.
    check_seats({"checks": [(name.replace("V23UI", "V21UI"), status, data)
                            for name, status, data in gui["checks"]]}, evidence)
    check_pilots({"checks": [(name.replace("V23UI", "V22UI"), status, data)
                             for name, status, data in gui["checks"]]}, evidence)
    screws(gui, evidence)
    detectors = ("missing", "missing", "profile", "profile", "interference", "bearing",
                 "driver", "slot", "geometry", "detached", "mode", "flange", "flange", "flange",
                 "interference", "driver", "driver", "flange")
    detectors += ("pilot",) * 6 + ("control",) + ("screw",) * 7
    for key, expected in zip(V21_NATIVE[9:-1] + PILOT_DEFECTS + SCREW_DEFECTS, detectors, strict=True):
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
    require(len(set(tests)) == len(tests) == 196, "lost or duplicate check")
    require(len(REQUIREMENTS) == 35, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(tests), "missing requirement coverage")
    return tests
