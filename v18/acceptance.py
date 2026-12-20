"""V18 release criteria. No FreeCAD imports or execution of inspected inputs."""
import ast
from contract import check_ids, controls, require, sha

MACRO = "2645eb6d3e2c74dac778b9fac8e23a27416ce6f280865c78aab8f35dfadc633a"
GUI = (
    "V18UI01-defaults", "V18UI02-original", "V18UI03-setback", "V18UI04-width",
    "V18UI05-longitudinal", "V18UI06-crossmember", "V18UI07-mirror", "V18UI08-extra",
    "V18UI09-reset", "V18UI10-build", "V18UI11-delta", "V18UI12-preview",
    "V18UI13-edit", "V18UI14-isolation", "V18UI15-reopen", "V18UI16-clearances",
    "V18UI17-frame", "V18UI18-cleanup", "V18UI19-stale", "V18UI20-independent",
    "V18UI21-bore", "V18UI22-live", "V18UI23-precision", "V18UI24-missing",
    "V18UI25-foreign", "V18UI26-empty",
)
NATIVE = (
    "N01-inputs", "N02-wiring", "N03-saved", "N04-recompute", "N05-access",
    "N06-upper", "N07-edits", "N08-reopen", "N09-missing", "N10-legacy",
    "N11-poison", "N12-placement", "N13-diameter", "N14-control", "N15-unchanged",
)
# Requirement, positive evidence, missing feature, plausible damage.
REQUIREMENTS = {
    "F18-01": ("Both panel patterns 150 mm from each outside edge", "N03-saved", "N09-missing", "N10-legacy"),
    "F18-02": ("Only end fixings move. Keep wiring independent", "N02-wiring", "N14-control", "N11-poison"),
    "F18-03": ("Retain 8 mm bores, 6 mm satellites and 25 × 3 mm seats", "N04-recompute", "N09-missing", "N13-diameter"),
    "F18-04": ("Independent editable Setback survives reopening", "N08-reopen", "N14-control", "V18UI19-stale"),
    "F18-05": ("Check all 20 access paths with V17 legs and collars", "N05-access", "N09-missing", "N12-placement"),
    "F18-06": ("Reject clearance losses in GUI and saved VarSet", "N07-edits", "V18UI24-missing", "V18UI22-live"),
}


def literals(raw):
    keys = {"FIELDS", "DEFINITIONS_SHA256", "NATIVE_DEFINITIONS"}
    pairs = [(target.id, ast.literal_eval(node.value)) for node in ast.parse(raw).body
             if isinstance(node, ast.Assign) for target in node.targets
             if isinstance(target, ast.Name) and target.id in keys]
    require(len(pairs) == 3 and dict(pairs).keys() == keys, "missing or duplicate declaration")
    return dict(pairs)


def package(source, frozen, candidate):
    """Called after the protected V17 contract has verified source and frozen."""
    old, new = literals(frozen), literals(candidate)
    fields = new.pop("FIELDS")
    old.pop("FIELDS")
    require(old == new, "modified V17 definition archive")
    actual = [((group, key), value) for group, _, rows in fields for key, _, value in rows]
    expected = controls(source)
    expected["EndFixingParameters", "Setback"] = 150.0
    require(len(actual) == 14 and dict(actual) == expected, "missing or changed control")
    require(sha(candidate) == MACRO, "unreviewed macro")


def reports(policy, inputs, gui, native):
    check_ids([(key, status) for key, status, _ in gui["checks"]], GUI, "GUI")
    check_ids([(key, row["status"]) for key, row in native["checks"].items()], NATIVE, "native")
    data = {key: row["evidence"] for key, row in native["checks"].items()}
    require(native["status"] == "PASS" and all(data.values()), "incomplete evidence")
    first = data["N01-inputs"]
    require(first == data["N15-unchanged"] and
            first["candidate_sha256"] == gui["saved"] == inputs["model"] and
            first["source_sha256"] == gui["source"] == policy["reference_sha256"] and
            first["validator_sha256"] == inputs["validator"] and gui["driver"] == inputs["driver"] and
            gui["macro"] == MACRO and gui["preview"] == inputs["preview"], "stale or mixed inputs")
    require(first["freecad"][:4] == gui["tool"] == policy["freecad"]
            and first["occt"] == policy["occt"], "different toolchain")
    require(data["N02-wiring"]["preserved_expressions"] == 255, "V17 drivers changed")
    for row, n, s in ((data["N03-saved"], 15, 150), (data["N04-recompute"], 15, 150),
                      (data["N06-upper"], 19, 150), (data["N07-edits"], 21, 152),
                      (data["N08-reopen"]["edited"], 21, 152), (data["N08-reopen"]["restored"], 15, 150)):
        require((row["solids"], row["panels"], row["fixing_axes"], row["setback_mm"], row["clashes"])
                == (n, 2, 20, s, 0) and 0 <= row["max_difference_mm3"] <= 1e-6, "frame outside tolerance")
    require(data["N03-saved"]["contacts"] == data["N04-recompute"]["contacts"] ==
            data["N08-reopen"]["restored"]["contacts"] == 46, "contact loss")
    edits = data["N07-edits"]["status_edits"]
    for key, gap in (("BusGap", -2.5), ("MortiseGap", -6.1), ("LongitudinalGap", -3),
                     ("CrossmemberGap", -1), ("HeightGap", -2), ("CornerGap", -57),
                     ("MirrorGap", -5), ("DepthGap", 6)):
        require(edits[key]["gap_mm"] == gap and
                edits[key]["observed_status"].startswith("PASS" if gap > 0 else "FAIL"),
                "adaptive clearance loss")
    access = data["N05-access"]
    require(access["legacy"]["blocked_access"] == access["legacy"]["blocked_bores"] == 20,
            "legacy obstruction undetected")
    for row, gap in ((access["approved"], 7), (data["N06-upper"], 7), (data["N07-edits"], 9)):
        require((row["paths"], row["blocked_bores"], row["blocked_access"], row["longitudinal_gap_mm"],
                 row["crossmember_gap_mm"], row["access_diameter_mm"], row["access_length_mm"]) ==
                (20, 0, 0, gap, 14, 20, 80), "access result differs")
    for key, detector in (("N09-missing", "gauge"), ("N10-legacy", "gauge"), ("N11-poison", "geometry"),
                          ("N12-placement", "gauge"), ("N14-control", "control")):
        require(data[key]["detector"] == detector and data[key]["rejected"].startswith(detector + " "),
                "wrong defect detector")
    for field in ("depth", "diameter"):
        require(data["N13-diameter"][field]["detector"] == "gauge", "incorrect hole detector")
    lines, seen = (gui["coverage"][k] for k in ("executable", "covered"))
    require(len(lines) == 512 and lines == sorted(set(lines)) and seen == sorted(set(seen))
            and set(seen) <= set(lines) and 100*len(seen) >= 96*len(lines), "insufficient macro coverage")
    require(len(REQUIREMENTS) == 6, "lost requirement")
    for text, *ids in REQUIREMENTS.values():
        require(text and len(set(ids)) == 3 and set(ids) <= set(GUI + NATIVE), "incomplete requirement")
    return {"executable": len(lines), "covered": len(seen), "uncovered": sorted(set(lines) - set(seen))}
