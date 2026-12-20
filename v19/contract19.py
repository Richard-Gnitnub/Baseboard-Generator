"""V19 checks compare placement A with the owner-selected V17 stock and V18 frame."""
import ast
import base64
from io import BytesIO
from zipfile import ZipFile
import zlib

from contract import check_ids, controls, require, sha
from acceptance import GUI as V18_GUI, literals

MACRO = "3177f8e4bfbc5b42e0b0d04758439518ae66de7aa1aa5b9bf4a07148ebd586ec"
STOCK = {"LegMaster": "Body006", "SideCollarMaster": "Body009", "TopCollarMaster": "Body008"}
GUI = tuple(key.replace("V18UI", "V19UI") for key in V18_GUI) + (
    "V19UI27-passages", "V19UI28-visible", "V19UI29-links", "V19UI30-flush", "V19UI31-accessory-loss",
)
NATIVE = (
    "N01-inputs", "N02-masters", "N03-saved", "N04-recompute", "N05-contacts",
    "N06-access", "N07-edits", "N08-reopen", "N09-leg", "N10-collar", "N11-upper",
    "N12-lower", "N13-shift", "N14-clash", "N15-shape", "N16-fixing", "N17-driver",
    "N18-detached", "N19-unchanged",
)
# Description, positive test, missing case, damaged case. Test IDs in this revision.
REQUIREMENTS = {
    "A01": ("Both collar tools and the leg retain exact V17 geometry", "N02-masters", "D01-stock", "N15-shape"),
    "A02": ("Four reference legs pass through both braces", "N03-saved", "N09-leg", "N14-clash"),
    "A03": ("Four side collars bear on both walls and lower braces", "N05-contacts", "N10-collar", "N13-shift"),
    "A04": ("Upper braces use the original notched profile", "N04-recompute", "N11-upper", "V19UI27-passages"),
    "A05": ("Lower braces seat the collar without intersection", "N05-contacts", "N12-lower", "N13-shift"),
    "A06": ("Links follow board edits and survive reopening", "N08-reopen", "N17-driver", "N18-detached"),
    "A07": ("End panel setback preserves access with installed legs", "N06-access", "V19UI24-missing", "N16-fixing"),
    "A08": ("Show complete assembly, exclude spare masters", "V19UI28-visible", "V19UI31-accessory-loss", "N18-detached"),
}


def package(source, frozen, macro):
    """Original archive and frozen generator pins are checked upstream before this call."""
    old, new = literals(frozen), literals(macro)
    fields = new.pop("FIELDS")
    old.pop("FIELDS")
    require(new == old, "changed frame archive")
    actual = [((group, key), value) for group, _, rows in fields for key, _, value in rows]
    expected = controls(source)
    expected["EndFixingParameters", "Setback"] = 150.0
    expected["CornerBraceParameters", "UpperBracesEnabled"] = True
    require(len(actual) == 14 and dict(actual) == expected, "incorrect V19 controls")
    tables = [obj.value for obj in ast.parse(macro).body if isinstance(obj, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "ACCESSORIES" for t in obj.targets)]
    require(len(tables) == 1 and isinstance(tables[0], ast.Dict) and len(tables[0].keys) == 3,
            "missing or duplicate stock")
    stock = ast.literal_eval(tables[0])
    require(stock.keys() == STOCK.keys(), "wrong stock")
    with ZipFile(BytesIO(source)) as archive:
        for name, body in STOCK.items():
            reference = archive.read(body + ".Shape.brp")
            claimed, packed = stock[name]
            data = zlib.decompress(base64.b64decode(packed))
            require(data == reference and claimed == sha(reference), "V17 stock substitution " + name)
    require(sha(macro) == MACRO, "unreviewed generator")


def reports(policy, inputs, gui, native):
    check_ids([(key, status) for key, status, _ in gui["checks"]], GUI, "GUI")
    check_ids([(key, row["status"]) for key, row in native["checks"].items()], NATIVE, "native")
    data = {key: row["evidence"] for key, row in native["checks"].items()}
    require(native["status"] == "PASS" and all(data.values()), "empty V19 evidence")
    first = data["N01-inputs"]
    require(first == data["N19-unchanged"] and gui["macro"] == MACRO and
            first["candidate_sha256"] == gui["saved"] == inputs["model"] and
            first["source_sha256"] == gui["source"] == policy["reference_sha256"] and
            first["validator_sha256"] == inputs["validator"] and first["helper_sha256"] == inputs["helper"] and
            gui["driver"] == inputs["driver"] and gui["preview"] == inputs["preview"], "stale or mixed inputs")
    require(first["freecad"][:4] == gui["tool"] == policy["freecad"]
            and first["occt"] == policy["occt"], "changed toolchain")
    stock = data["N02-masters"]
    require(stock["masters"] == 3 and 0 <= stock["max_difference_mm3"] <= 1e-6, "incorrect master geometry")
    require(stock["locked_dimensions"] == 26 and abs(stock["axis_mm"]-20.1) <= 1e-6
            and abs(stock["notch_mm"]-41.2) <= 1e-6, "placement or lock lost")
    edits = data["N07-edits"]["status_edits"]
    require(set(edits) == {"PassThroughEnabled=False", "FrameHeight=130", "FrameHeight=170",
                           "LongitudinalInset=75", "LegClearance=1"}
            and all(message.startswith("FAIL") for message in edits.values()), "lost status test")
    for row, count, contacts, setback in (
        (data["N03-saved"], 19, 54, 150), (data["N04-recompute"], 19, 54, 150),
        (data["N07-edits"], 21, 66, 152), (data["N08-reopen"]["edited"], 21, 66, 152),
        (data["N08-reopen"]["restored"], 19, 54, 150),
    ):
        require((row["solids"], row["full_solids"], row["links"], row["contacts"], row["full_contacts"],
                 row["accessory_contacts"], row["fixing_axes"], row["setback_mm"], row["clashes"]) ==
                (count, count+8, 8, contacts, contacts+12, 12, 20, setback, 0)
                and 0 <= row["max_difference_mm3"] <= 1e-6, "assembly outside acceptance limits")
    fit = data["N05-contacts"]
    require(fit["corners"] == 4, "lost corner")
    for name, expected in (("wall_area_mm2", 3253.87256842), ("base_area_mm2", 3154.30513684),
                           ("leg_gap_mm", .093266919), ("wall_gap_mm", .093266919),
                           ("brace_gap_mm", 1.093266919), ("upper_gap_mm", 16), ("grid_gap_mm", 24)):
        require(abs(fit[name]-expected) <= 1e-6, "placement A drift " + name)
    for row, gap in ((data["N06-access"], 7), (data["N07-edits"], 9)):
        require((row["paths"], row["blocked_bores"], row["blocked_access"], row["longitudinal_gap_mm"],
                 row["crossmember_gap_mm"], row["access_diameter_mm"], row["access_length_mm"]) ==
                (20, 0, 0, gap, 14, 20, 80), "lost access")
    detectors = dict.fromkeys(NATIVE[8:12], "missing")
    detectors.update({"N13-shift": "bearing", "N14-clash": "interference", "N16-fixing": "gauge",
                      "N17-driver": "driver", "N18-detached": "detached"})
    for key, detector in detectors.items():
        require(data[key]["detector"] == detector and data[key]["rejected"].startswith(detector + " "),
                "wrong defect detector")
    require(data["N15-shape"].keys() == STOCK.keys(), "missing damaged stock case")
    for row in data["N15-shape"].values():
        require(row["detector"] == "geometry" and row["removed_mm3"] > 1e-6, "wrong shape detector")
    seen, lines = (gui["coverage"][k] for k in ("covered", "executable"))
    require(len(lines) == 619 and lines == sorted(set(lines)) and seen == sorted(set(seen))
            and set(seen) <= set(lines) and len(seen)*100 >= 96*len(lines), "macro coverage loss")
    return dict(executable=len(lines), covered=len(seen), uncovered=sorted(set(lines)-set(seen)))


def inventory(negative):
    all_ids = GUI + NATIVE + tuple(negative)
    require(len(set(all_ids)) == len(all_ids) == 68, "lost or duplicate test")
    require(len(REQUIREMENTS) == 8, "missing V19 requirement")
    for description, *ids in REQUIREMENTS.values():
        require(description and len(set(ids)) == 3 and set(ids) <= set(all_ids), "missing defect coverage")
    return all_ids
