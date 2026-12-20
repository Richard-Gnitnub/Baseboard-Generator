"""Acceptance rules for V17. This module never executes the inspected macro."""
import ast
import base64
import hashlib
from io import BytesIO
import json
from xml.etree import ElementTree
import zipfile
import zlib


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def strict_json(raw):
    def unique(pairs):
        data = dict(pairs)
        require(len(data) == len(pairs), "duplicate key")
        return data
    return json.loads(raw, object_pairs_hook=unique)


def controls(source):
    """Read the editable VarSets from the independently pinned FreeCAD project."""
    with zipfile.ZipFile(BytesIO(source)) as archive:
        doc = ElementTree.fromstring(archive.read("Document.xml"))
    result = {}
    for name in ("BoardParameters", "CornerBraceParameters"):
        obj = doc.find(f"ObjectData/Object[@name='{name}']")
        calculated = {e.get("path") for e in obj.findall(".//Expression")}
        for field in obj.findall("Properties/Property"):
            key = field.get("name")
            if key in calculated | {"Label", "Label2", "Visibility", "ExpressionEngine"}:
                continue
            value = field[0].get("value")
            result[name, key] = value == "true" if value in ("true", "false") else float(value)
    return result


def inspect_package(source, macro, policy):
    require(sha(source) == policy["reference_sha256"], "golden reference changed")
    values = {}
    names = {"FIELDS", "DEFINITIONS_SHA256", "NATIVE_DEFINITIONS"}
    for statement in ast.parse(macro).body:
        if isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name):
            key = statement.targets[0].id
            if key in names:
                require(key not in values, "duplicate declaration")
                values[key] = ast.literal_eval(statement.value)
    require(values.keys() == names, "missing definitions")
    raw = zlib.decompress(base64.b64decode(values["NATIVE_DEFINITIONS"]))
    require(sha(raw) == values["DEFINITIONS_SHA256"] == policy["definitions_sha256"],
            "definition hash differs from the independent pin")
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        doc = ElementTree.fromstring(archive.read("Document.xml"))
        require(not doc.findall(".//Part") and not any(
            n.lower().endswith((".brp", ".py", ".pyc", ".fcmacro")) for n in archive.namelist()
        ), "embedded shapes or scripts")
        require(len(doc.findall("Objects/Object")) == 145 and len(doc.findall(".//Expression")) == 256,
                "native inventory")
        require(not any(e.get("file") for e in doc.iter("XLink")), "external reference")
        proxies = [(e.get("module"), e.get("class")) for e in doc.iter("Python") if e.get("module")]
        require(proxies == [("draftobjects.array", "Array")] * 2, "unexpected proxy")
    rows = [((group, key), value) for group, _, fields in values["FIELDS"] for key, _, value in fields]
    require(len(rows) == 13 and len(dict(rows)) == 13, "lost or duplicate VarSet control")
    require(dict(rows) == controls(source), "wrong VarSet default")
    require(sha(macro) == policy["macro_sha256"], "unreviewed macro bytes")


def check_ids(actual, expected, label):
    require(len(expected) > 0 and len(set(expected)) == len(expected), "empty or duplicate baseline")
    require(actual == [(name, "PASS") for name in expected], f"failed, skipped or missing {label} check")


def verify_reports(policy, ui, opened, native, model_hash):
    """Only accept receipts produced together for one newly saved model."""
    for label, report in (("gui", ui), ("open", opened)):
        check_ids([(key, status) for key, status, _ in report["checks"]], policy[label], label)
        require(report["macro"] == policy["macro_sha256"] and report["source"] == policy["reference_sha256"]
                and report["tool"] == policy["freecad"]
                and report["driver"] == policy["files"]["tests/gui/driver.py"], "wrong GUI provenance")
    checks = native["checks"]
    check_ids([(key, row["status"]) for key, row in checks.items()], policy["native"], "native")
    require(native["validator_sha256"] == policy["files"]["tests/check_v17.py"]
            and native["status"] == "PASS", "wrong validator or status")
    data = {k: row["evidence"] for k, row in checks.items()}
    require(all(data.values()), "empty evidence")
    require(data["01-source"] == policy["reference_sha256"]
            and data["02-input"] == ui["saved"] == model_hash
            and data["16-source-unchanged"] == {"source": data["01-source"], "candidate": model_hash},
            "stale result or changed inputs")
    tool = data["03-toolchain"]
    require(tool["freecad"][:4] == policy["freecad"] and tool["occt"] == policy["occt"]
            and tool["flatpak"] == policy["flatpak"], "wrong native toolchain")
    require(data["07-interfaces"] == {"pairs": 105, "contacts": 46, "clashes": 0}, "incorrect interfaces")
    for key, n in (("05-saved", 15), ("06-force", 15), ("08-parameters", 21),
                   ("09-passages", 15), ("10-restore", 15), ("11-reopen", 15)):
        result = data[key]
        require(result["solids"] == n and 0 <= result["max_symmetric_difference_mm3"] <= policy["volume_mm3"],
                f"{key} out of tolerance")
    for key, reason in (("12-missing", "frame members"), ("13-shift", "part bounds"),
                        ("14-stale", "frame totals Rebuilt"), ("15-constraints", "sketch Sketch041")):
        require(data[key]["rejected"].startswith(reason), f"incorrect detector {key}")


def coverage(policy, ui, opened):
    a, b = ui["coverage"], opened["coverage"]
    lines = set(a["executable"])
    covered = set(a["covered"]) | set(b["covered"])
    require(lines == set(b["executable"]) and len(lines) == 404 and covered <= lines,
            "invalid executable line inventory")
    require(100*len(covered) >= policy["minimum_macro_line_percent"]*len(lines), "macro coverage below floor")
    return {"executable": len(lines), "covered": len(covered), "uncovered": sorted(lines-covered)}


def check_features(policy, passed):
    require(len(policy["features"]) >= 5, "missing feature register")
    for key, row in policy["features"].items():
        ids = {row["present"], row["missing"], row["corrupt"]}
        require(row["requirement"].strip() and len(ids) == 3 and ids <= passed, f"uncovered requirement {key}")
