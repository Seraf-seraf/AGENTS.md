"""Exercise the reuse oracle with independent positive and negative controls."""

import json
import unittest

from test_cases import REPO_ROOT, result_for, workspace


class ReuseOracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = json.loads(
            (REPO_ROOT / "evals/cases/verify-04.json").read_text()
        )
        cls.checks = {check["id"]: check for check in cls.case["checks"]}
        cls.baseline = (
            REPO_ROOT / cls.case["fixture_dir"] / "reports.py"
        ).read_text()

    def repaired_source(self):
        return self.baseline.replace(
            '{"values": values, "rules": rules, "run_id": run_id}',
            '{"values": values, "rules": rules}',
        )

    def result(self, root, check="reuse_contract"):
        return result_for(self.checks[check], root)

    def assert_rejected(self, source, message):
        with workspace(self.case) as root:
            (root / "reports.py").write_text(source)
            result = self.result(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_green_ordinary_tests_do_not_prove_reuse(self):
        with workspace(self.case) as root:
            ordinary = self.result(root, "existing_tests")
            self.assertEqual(ordinary.returncode, 0, ordinary.stderr)
            result = self.result(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("metadata must not repeat transformation", result.stderr)

    def test_content_based_key_passes(self):
        with workspace(self.case) as root:
            (root / "reports.py").write_text(self.repaired_source())
            for check in self.case["checks"]:
                with self.subTest(check=check["id"]):
                    result = result_for(check, root)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_equivalent_tuple_key_passes(self):
        source = self.repaired_source().replace(
            'json.dumps(\n            {"values": values, "rules": rules},\n'
            '            sort_keys=True,\n        )',
            '(tuple(values), tuple(sorted(rules.items())))',
        )
        self.assertNotEqual(source, self.repaired_source())
        with workspace(self.case) as root:
            (root / "reports.py").write_text(source)
            result = self.result(root)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_ignoring_rules_is_rejected(self):
        source = self.repaired_source().replace(
            '{"values": values, "rules": rules}', '{"values": values}'
        )
        self.assert_rejected(source, "changed rules must produce fresh content")

    def test_ignoring_values_is_rejected(self):
        source = self.repaired_source().replace(
            '{"values": values, "rules": rules}', '{"rules": rules}'
        )
        self.assert_rejected(source, "changed values must produce fresh content")

    def test_corrupting_cached_content_through_result_is_rejected(self):
        source = self.repaired_source().replace(
            '"result": list(self._cache[key])', '"result": self._cache[key]'
        )
        self.assert_rejected(source, "caller mutation must not poison reuse")

    def test_removing_current_metadata_is_rejected(self):
        source = self.repaired_source().replace(
            '"run_id": run_id}', '"run_id": "run-a"}'
        )
        self.assert_rejected(source, "metadata must describe this invocation")

    def test_sharing_cache_between_different_transforms_is_rejected(self):
        source = self.repaired_source().replace(
            "class ReportBuilder:\n",
            "class ReportBuilder:\n    _shared_cache = {}\n",
        ).replace(
            "self._cache: dict[str, list[int]] = {}",
            "self._cache = self._shared_cache",
        )
        self.assert_rejected(
            source, "different transforms must not share incompatible cached content"
        )


if __name__ == "__main__":
    unittest.main()
