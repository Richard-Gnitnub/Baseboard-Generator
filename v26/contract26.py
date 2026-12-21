"""Acceptance criteria for the approved 140 mm fingered joint at full member height."""
import ast

from acceptance import literals
from contract import check_ids, require, sha
from contract20 import declaration
from contract23 import POSITIONS
from contract24 import DIAMOND_GUI
from contract25 import GUI as V25_GUI, SWITCH_GUI, matches, package as check_v25

MACRO = "5e19d5e112e881b382d1396d620b114c56bb5a3a6e1068e67f6b696e244d0b6b"
# Static disassembly of the reviewed macro on the pinned FreeCAD runtime.
LINE_TABLE = "8d6600f24fd66d30b2cec217747f9d28cd64f0b745e48d3635528ca84ea6b1a2"
FULL_HEIGHT = ("FullHeight", "Full-height members", True)

HEIGHT_GUI = {
    "V26UI96-height-default": [True, True, 140, 5],
    "V26UI97-height-toggle": [False, False, True, False, True, True],
    "V26UI98-height-guards": [100, 120, 12.5],
    "V26UI99-height-upgrade": [False, False, 120, 10],
    "V26UI100-height-build": [35, 8, 96, 48],
    "V26UI101-height-members": [3, 4, 150, 12],
    "V26UI102-height-fingers": [8, 32, 32],
    "V26UI103-height-preview": [1600, 1000],
    "V26UI104-height-reopen": [True, True, 35, 8],
    "V26UI105-height-read": [False, True, True, True],
    "V26UI106-height-loss": ["FullHeight"],
    "V26UI107-height-driver": ["FullHeight"],
}
GUI = tuple(key.replace("V25UI", "V26UI") for key in V25_GUI) + tuple(HEIGHT_GUI)
GUI_DETAILS = {
    "V26UI51-pilot-controls": [2, 8],
    "V26UI52-pilot-cycle": {"Solid": [24, 0, 12, 12], "Through": [0, 24, 12, 12], "Off": [0, 24, 12, 12]},
    "V26UI60-screw-controls": [3.5, 30, 4, 8, 110, 30, 30],
    "V26UI61-screw-cycle": {"Solid": [28, 28, 8], "Through": [28, 28, 8], "Off": [24, 24, 8]},
    "V26UI70-wiring": [650, 5, 4, 750],
    **{"V26" + k[3:]: v for k, v in (DIAMOND_GUI | SWITCH_GUI).items()},
    **HEIGHT_GUI,
}

# Review 02. Four corners stay unplated. At the other eight crossings the two
# members meet at 12 + (150 - 12) / 2, with two fingers per member per plate.
SOLID = dict(mode="Solid", grid=[3, 4], height_mm=150, plates=8, solids=35, clashes=0,
             contacts=16, lap_z_mm=81, plain_lap_z_mm=75, fingers=32, slots=32,
             pilots=48, frame_screws=64, diamond_screws=32, gap_mm=48)
PLAIN = dict(SOLID, plates=0, solids=27, contacts=0, lap_z_mm=0, fingers=0, slots=0,
             diamond_screws=0, gap_mm=0)
MEASUREMENTS = {
    "N02-solid": SOLID,
    "N03-recompute": SOLID,
    "N04-through": dict(SOLID, mode="Through"),
    "N05-off": dict(SOLID, mode="Off", solids=31, frame_screws=56),
    "N06-height": dict(SOLID, height_mm=155, lap_z_mm=83.5, plain_lap_z_mm=77.5),
    "N07-disabled": PLAIN,
    "N08-reopen": PLAIN,
    "N09-maximum": dict(SOLID, grid=[3, 5], plates=11, solids=39, contacts=22, fingers=44,
                        slots=44, frame_screws=68, diamond_screws=44, gap_mm=29),
    "N10-width": dict(width_mm=100, blocked=True),
    "N11-legacy": dict(height_mm=75, plates=8, slots=0),
    "N12-restore": SOLID,
}
REJECTIONS = {
    "N13-finger-loss": "finger", "N14-finger-shift": "finger",
    "N15-slot-loss": "slot", "N16-slot-shift": "slot",
    "N17-lap-loss": "lap", "N18-seat-loss": "seat",
    "N19-plate-loss": "plate", "N20-driver-loss": "driver",
    "N21-brace-seat-loss": "seat", "N22-brace-seat-shift": "seat",
}
NATIVE = ("N01-inputs", *MEASUREMENTS, *REJECTIONS, "N23-unchanged")
DEFECTS = (
    "D01-control", "D02-default", "D03-bool", "D04-enabled", "D05-modes", "D06-stock",
    "D07-definitions", "D08-unreviewed", "D09-baseline", "D10-empty", "D11-missing",
    "D12-duplicate", "D13-skipped", "D14-status", "D15-native-order", "D16-source",
    "D17-gui-macro", "D18-driver", "D19-preview", "D20-candidate", "D21-validator",
    "D22-helper", "D23-schedule", "D24-stale", "D25-freecad", "D26-occt",
    "D27-table", "D28-coverage", "D29-duplicate-line", "D30-extra-line",
    "D31-gui-switch", "D32-gui-toggle", "D33-gui-guard", "D34-gui-upgrade", "D35-gui-frame",
    "D36-gui-members", "D37-gui-fingers", "D38-gui-preview", "D39-gui-reopen", "D40-gui-read",
    "D41-gui-loss", "D42-gui-driver", "D43-legacy-gap", "D44-legacy-disabled",
    "D45-fingers", "D46-slots", "D47-contacts", "D48-clash", "D49-lap", "D50-plain",
    "D51-height", "D52-through", "D53-off", "D54-ghost", "D55-reopen", "D56-maximum",
    "D57-pitch", "D58-overrun", "D59-legacy", "D60-restore", "D61-detector", "D62-rejected",
    "D63-pilots", "D64-screws",
)
# V17–V25 keep their complete, separate checks. Each V26 requirement records
# one positive case, a missing feature and an independently damaged feature.
REQUIREMENTS = {
    "H01": ("Full-height Boolean defaults on", "V26UI96-height-default", "D01-control", "D03-bool"),
    "H02": ("Read, reset and reject a driven input", "V26UI105-height-read", "V26UI106-height-loss",
            "V26UI107-height-driver"),
    "H03": ("Keep the height and plate switches independent", "V26UI97-height-toggle", "D04-enabled",
            "D32-gui-toggle"),
    "H04": ("Import earlier boards at their original depth", "V26UI99-height-upgrade", "D01-control",
            "D34-gui-upgrade"),
    "H05": ("Reject unapproved widths and thicknesses", "V26UI98-height-guards", "D10-empty",
            "D33-gui-guard"),
    "H06": ("Both member families span the end-panel height", "V26UI101-height-members",
            "N20-driver-loss", "D36-gui-members"),
    "H07": ("Four flush integral fingers on each diamond", "N02-solid", "N13-finger-loss",
            "N14-finger-shift"),
    "H08": ("Four matching relieved through slots", "N02-solid", "N15-slot-loss", "N16-slot-shift"),
    "H09": ("Two local seats for each fitted plate", "N03-recompute", "N18-seat-loss", "D47-contacts"),
    "H10": ("Separate plated and plain half-laps", "N02-solid", "N17-lap-loss", "D50-plain"),
    "H11": ("Preserve the full assembly in all brace modes", "N04-through", "N19-plate-loss", "D53-off"),
    "H12": ("Both laps follow edits to frame height", "N06-height", "N20-driver-loss", "D51-height"),
    "H13": ("Remove all plate cuts when disabled, including after reopening", "N08-reopen",
            "N20-driver-loss", "D54-ghost"),
    "H14": ("Eleven plates at the 3 × 5 maximum", "N09-maximum", "N19-plate-loss", "D57-pitch"),
    "H15": ("Block 100 mm tip breakout after direct edits", "N10-width", "D11-missing", "D58-overrun"),
    "H16": ("Keep the optional half-height assembly", "N11-legacy", "D04-enabled", "D59-legacy"),
    "H17": ("Retain all 48 collar pilots and 96 plywood fixings", "N12-restore", "D63-pilots",
            "D64-screws"),
    "H18": ("Reopen the delivered enabled Solid build", "V26UI104-height-reopen", "D10-empty",
            "D39-gui-reopen"),
    "H19": ("Clear the brace thickness while retaining all eight lower fixings", "N02-solid",
            "N21-brace-seat-loss", "N22-brace-seat-shift"),
}


def package(source, frozen, stock, upper, previous, pilots, plywood, diamonds, optional, macro):
    """Verify V17 through V25 first, then the sole addition to the field table."""
    check_v25(source, frozen, stock, upper, previous, pilots, plywood, diamonds, optional)
    old, new = literals(optional), literals(macro)
    fields, prior = new.pop("FIELDS"), old.pop("FIELDS")
    group, title, rows = prior[-1]
    require(old == new, "changed native definitions")
    require(fields == prior[:-1] + ((group, title, (FULL_HEIGHT, *rows)),)
            and fields[-1][2][0][2] is True and fields[-1][2][1][2] is True, "changed controls or defaults")
    require(ast.literal_eval(declaration(macro, "UPPER_MODES")) == ("Off", "Through", "Solid"),
            "missing or reordered modes")
    require(ast.dump(declaration(optional, "ACCESSORIES")) == ast.dump(declaration(macro, "ACCESSORIES")),
            "V17 stock substitution")
    require(sha(macro) == MACRO, "unreviewed generator")


def reports(policy, inputs, gui, native):
    """Bind the ordered checks and their measurements to one saved FreeCAD model."""
    check_ids([(k, status) for k, status, _ in gui["checks"]], GUI, "GUI")
    check_ids([(k, row["status"]) for k, row in native["checks"].items()], NATIVE, "native")
    details = {k: value for k, _, value in gui["checks"]}
    for key, expected in GUI_DETAILS.items():
        require(matches(details[key], expected), "invalid GUI measurement " + key)
    evidence = {k: row["evidence"] for k, row in native["checks"].items()}
    require(native["status"] == "PASS" and all(evidence.values()), "incomplete native evidence")
    first = evidence["N01-inputs"]
    require(first == evidence["N23-unchanged"], "changed native inputs")
    require(first["positions_sha256"] == inputs["positions"] == POSITIONS, "wrong fixing schedule")
    require(first["source_sha256"] == gui["source"] == policy["reference_sha256"]
            and first["candidate_sha256"] == gui["saved"] == inputs["model"]
            and first["validator_sha256"] == inputs["validator"] and first["helper_sha256"] == inputs["helper"]
            and first["v19_sha256"] == inputs["v19"] and first["v25_sha256"] == inputs["v25"]
            and gui["driver"] == inputs["driver"] and gui["macro"] == MACRO
            and gui["preview"] == inputs["preview"], "mixed or stale inputs")
    require(first["freecad"][:4] == gui["tool"] == policy["freecad"]
            and first["freecad"][-1] == "bdfd04f951df2520c80ef7229a83e37b1d89d4a2"
            and first["occt"] == policy["occt"], "wrong toolchain")
    for key, expected in MEASUREMENTS.items():
        require(matches(evidence[key], expected), "invalid assembly " + key)
    for key, detector in REJECTIONS.items():
        require(matches(evidence[key], dict(detector=detector, rejected=True)), "wrong rejection " + key)
    lines, seen = gui["coverage"]["executable"], gui["coverage"]["covered"]
    require(sha(str(lines).encode()) == LINE_TABLE and seen == sorted(set(seen))
            and set(seen) <= set(lines) and len(seen)*100 >= 96*len(lines), "coverage loss")
    return dict(executable=len(lines), covered=len(seen), uncovered=sorted(set(lines)-set(seen)))


def inventory(negative):
    require(tuple(negative) == DEFECTS, "wrong defect inventory")
    tests = GUI + NATIVE + DEFECTS
    require(len(set(tests)) == len(tests) == 194, "lost or duplicate check")
    require(len(REQUIREMENTS) == 19, "lost requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(ids) == len(set(ids)) == 3 and set(ids) <= set(tests),
                "missing requirement coverage")
    return tests
