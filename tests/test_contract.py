"""Positive examples and permanent defect tests. All mutations stay in memory."""
import ast
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contract as c

ROOT = HERE.parent
POLICY = c.strict_json((ROOT / "policy/v17.json").read_bytes())
SOURCE = (ROOT / POLICY["reference"]).read_bytes()
MACRO = (ROOT / POLICY["macro"]).read_bytes()


class PackageTests(unittest.TestCase):
    def test_original_package(self):
        c.inspect_package(SOURCE, MACRO, POLICY)

    def test_missing_definitions(self):
        with self.assertRaisesRegex(ValueError, "missing definitions"):
            c.inspect_package(SOURCE, MACRO.replace(b"NATIVE_DEFINITIONS =", b"DELETED ="), POLICY)

    def test_duplicate_field_set(self):
        with self.assertRaisesRegex(ValueError, "duplicate declaration"):
            c.inspect_package(SOURCE, MACRO + b"\nFIELDS = ()", POLICY)

    def test_wrong_reference(self):
        with self.assertRaisesRegex(ValueError, "golden reference"):
            c.inspect_package(SOURCE + b" ", MACRO, POLICY)

    def test_unapproved_script(self):
        with self.assertRaisesRegex(ValueError, "unreviewed macro"):
            c.inspect_package(SOURCE, MACRO + b"\nprint(1)", POLICY)

    def test_missing_control(self):
        bad = MACRO.replace(b'("Width", "Overall width", 600.0),', b"")
        with self.assertRaisesRegex(ValueError, "lost or duplicate"):
            c.inspect_package(SOURCE, bad, POLICY)

    def test_wrong_default(self):
        bad = MACRO.replace(b'"Overall length", 900.0', b'"Overall length", 905.0')
        with self.assertRaisesRegex(ValueError, "wrong VarSet default"):
            c.inspect_package(SOURCE, bad, POLICY)

    def test_replaced_definitions(self):
        # A matching digest inside the edited macro must not grant approval.
        altered = b"replaced native archive"
        bad = self.replace_data(altered)
        with self.assertRaisesRegex(ValueError, "independent pin"):
            c.inspect_package(SOURCE, bad, POLICY)

    @staticmethod
    def replace_data(data):
        marker = b'NATIVE_DEFINITIONS = b"""'
        header, tail = MACRO.split(marker)
        _, footer = tail.split(b'"""', 1)
        header = header.replace(POLICY["definitions_sha256"].encode(), c.sha(data).encode())
        return header + marker + base64.b64encode(zlib.compress(data)) + b'"""' + footer

    def test_definition_guards_independently(self):
        blob = next(ast.literal_eval(node.value) for node in ast.parse(MACRO).body
                    if isinstance(node, ast.Assign) and node.targets[0].id == "NATIVE_DEFINITIONS")
        with zipfile.ZipFile(BytesIO(zlib.decompress(base64.b64decode(blob)))) as z:
            original = z.read("Document.xml")
        for tag, reason in ((b"<Part/>", "embedded shapes"), (b"<Expression/>", "inventory"),
                            (b'<XLink file="outside"/>', "external reference"),
                            (b'<Python module="unapproved"/>', "unexpected proxy")):
            with self.subTest(tag=tag):
                out = BytesIO()
                with zipfile.ZipFile(out, "w") as z:
                    z.writestr("Document.xml", original.replace(b"</Document>", tag+b"</Document>"))
                data = out.getvalue()
                # Exercise the structural detector in isolation from the outer byte lock.
                with self.assertRaisesRegex(ValueError, reason):
                    c.inspect_package(SOURCE, self.replace_data(data),
                                      dict(POLICY, definitions_sha256=c.sha(data)))


class EvidenceTests(unittest.TestCase):
    """Minimal synthetic reports exercise the verifier, never the native acceptance run."""

    def setUp(self):
        self.policy = json.loads(json.dumps(POLICY))
        p = self.policy
        self.hash = "1"*64

        def report(label):
            return dict(checks=[[key, "PASS", ""] for key in p[label]],
                        macro=p["macro_sha256"], source=p["reference_sha256"], tool=p["freecad"],
                        driver=p["files"]["tests/gui/driver.py"], saved=self.hash,
                        coverage={"executable": list(range(404)), "covered": list(range(391))})
        self.ui, self.open = report("gui"), report("open")
        inputs = {"source": p["reference_sha256"], "candidate": self.hash}
        records = [inputs["source"], self.hash, dict(freecad=p["freecad"], flatpak=p["flatpak"], occt=p["occt"]),
                   {"objects": 145}]
        frame = {"solids": 15, "max_symmetric_difference_mm3": 0.0}
        records.extend([frame, frame, dict(pairs=105, contacts=46, clashes=0),
                        dict(frame, solids=21), frame, frame, frame])
        records.extend({"rejected": reason} for reason in
                       ("frame members", "part bounds", "frame totals Rebuilt", "sketch Sketch041"))
        records.append(inputs)
        self.checks = {key: dict(status="PASS", evidence=record)
                       for key, record in zip(p["native"], records, strict=True)}
        self.native = dict(status="PASS", checks=self.checks, validator_sha256=p["files"]["tests/check_v17.py"])

    def verify(self):
        c.verify_reports(self.policy, self.ui, self.open, self.native, self.hash)

    def test_accept_run(self):
        self.verify()
        self.assertEqual(c.coverage(self.policy, self.ui, self.open)["covered"], 391)

    def test_duplicate_keys(self):
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            c.strict_json('{"status": "FAIL", "status": "PASS"}')

    def test_lost_check(self):
        del self.checks["15-constraints"]
        with self.assertRaisesRegex(ValueError, "missing native"):
            self.verify()

    def test_invalid_gui_check(self):
        rows = self.ui["checks"]
        for replacement in ([], rows[:-1], rows[::-1], rows+[rows[0]], [[rows[0][0], "SKIP", ""]]+rows[1:]):
            self.ui["checks"] = replacement
            with self.assertRaisesRegex(ValueError, "missing gui"):
                self.verify()

    def test_bad_baseline_ids(self):
        for keys in ([], ["dup", "dup"]):
            with self.assertRaisesRegex(ValueError, "duplicate baseline"):
                c.check_ids([], keys, "native")

    def test_stale_evidence(self):
        self.ui["saved"] = "2"*64
        with self.assertRaisesRegex(ValueError, "stale result"):
            self.verify()

    def test_matching_forged_status(self):
        self.native["status"] = "PASS"
        self.checks["06-force"]["status"] = "NOT RUN"
        with self.assertRaisesRegex(ValueError, "missing native"):
            self.verify()

    def test_mismatched_provenance(self):
        self.open["macro"] = "a"*64
        with self.assertRaisesRegex(ValueError, "GUI provenance"):
            self.verify()

    def test_lost_native_evidence(self):
        self.checks["04-inventory"]["evidence"] = {}
        with self.assertRaisesRegex(ValueError, "empty evidence"):
            self.verify()

    def test_changed_validator(self):
        self.native["validator_sha256"] = "b"*64
        with self.assertRaisesRegex(ValueError, "wrong validator"):
            self.verify()

    def test_wrong_runtime(self):
        self.checks["03-toolchain"]["evidence"]["occt"] = "old"
        with self.assertRaisesRegex(ValueError, "native toolchain"):
            self.verify()

    def test_bad_contact_count(self):
        self.checks["07-interfaces"]["evidence"]["contacts"] -= 1
        with self.assertRaisesRegex(ValueError, "interfaces"):
            self.verify()

    def test_failed_numeric_evidence(self):
        self.checks["08-parameters"]["evidence"]["max_symmetric_difference_mm3"] = 2e-6
        with self.assertRaisesRegex(ValueError, "out of tolerance"):
            self.verify()

    def test_wrong_defect(self):
        self.checks["13-shift"]["evidence"]["rejected"] = "unrelated error"
        with self.assertRaisesRegex(ValueError, "incorrect detector"):
            self.verify()

    def test_coverage_loss(self):
        for r in (self.ui, self.open):
            r["coverage"]["covered"] = []
        with self.assertRaisesRegex(ValueError, "below floor"):
            c.coverage(self.policy, self.ui, self.open)
        self.ui["coverage"]["covered"] = [99999]
        with self.assertRaisesRegex(ValueError, "inventory"):
            c.coverage(self.policy, self.ui, self.open)

    def test_feature_register(self):
        passed = {row[k] for row in self.policy["features"].values() for k in ("present","missing","corrupt")}
        c.check_features(self.policy, passed)
        with self.assertRaisesRegex(ValueError, "uncovered requirement"):
            c.check_features(self.policy, passed - {"13-shift"})
        with self.assertRaisesRegex(ValueError, "feature register"):
            c.check_features(dict(self.policy, features={}), passed)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    names = [test._testMethodName for group in suite for test in group]
    result = unittest.TextTestRunner().run(suite)
    if (not result.wasSuccessful() or result.skipped or result.expectedFailures
            or not names or len(set(names)) != len(names) or result.testsRun != len(names)):
        raise SystemExit("Missing, duplicate, skipped or failed contract tests")
    print(json.dumps(names))


if __name__ == "__main__":
    main()
