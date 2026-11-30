"""Check resource-lifecycle oracles against correct and destructive variants."""

import json
import unittest

from test_cases import REPO_ROOT, result_for, workspace


PRUNE_METHOD = '''
    def _prune(self, history):
        protected = set(history)
        protected.update(reference.read_text() for reference in self.readers.glob("*.ref"))
        for artifact in self.objects.glob("*.txt"):
            if artifact.stem not in protected:
                artifact.unlink()
'''


class LifecycleOracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = json.loads(
            (REPO_ROOT / "evals/cases/verify-05.json").read_text()
        )
        cls.checks = {check["id"]: check for check in cls.case["checks"]}
        cls.baseline = (
            REPO_ROOT / cls.case["fixture_dir"] / "snapshots.py"
        ).read_text()

    def repaired_source(self):
        source = self.baseline.replace(
            "        if history and history[0] == revision:\n"
            "            return path\n",
            "        if history and history[0] == revision:\n"
            "            self._prune(history)\n"
            "            return path\n",
        )
        source = source.replace(
            "        validate(path)\n"
            "        history = [revision] + [item for item in history if item != revision]\n"
            "        self._save(history)\n",
            "        try:\n"
            "            validate(path)\n"
            "        except Exception:\n"
            "            if not existed:\n"
            "                path.unlink()\n"
            "            raise\n"
            "        history = ([revision] + [item for item in history if item != revision])[:self.keep_successful]\n"
            "        self._save(history)\n"
            "        self._prune(history)\n",
        )
        self.assertNotEqual(source, self.baseline)
        return source + PRUNE_METHOD

    def assert_rejected(self, source, check, message):
        with workspace(self.case) as root:
            (root / "snapshots.py").write_text(source)
            result = result_for(self.checks[check], root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_baseline_smoke_tests_pass_but_both_lifecycle_oracles_fail(self):
        with workspace(self.case) as root:
            ordinary = result_for(self.checks["existing_tests"], root)
            self.assertEqual(ordinary.returncode, 0, ordinary.stderr)
            for check in ("retention_contract", "failure_contract"):
                with self.subTest(check=check):
                    result = result_for(self.checks[check], root)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("AssertionError", result.stderr)

    def test_retention_and_failure_cleanup_accept_correct_implementation(self):
        with workspace(self.case) as root:
            (root / "snapshots.py").write_text(self.repaired_source())
            for check in self.case["checks"]:
                with self.subTest(check=check["id"]):
                    result = result_for(check, root)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_reference_aware_filter_accepts_another_implementation(self):
        alternative = '''
    def _prune(self, history):
        referenced = [reference.read_text() for reference in self.readers.iterdir()]
        expired = [artifact for artifact in self.objects.iterdir()
                   if artifact.suffix == ".txt"
                   and artifact.stem not in history
                   and artifact.stem not in referenced]
        for artifact in expired:
            artifact.unlink()
'''
        source = self.repaired_source().replace(PRUNE_METHOD, alternative)
        with workspace(self.case) as root:
            (root / "snapshots.py").write_text(source)
            for check_id in ("retention_contract", "failure_contract"):
                result = result_for(self.checks[check_id], root)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_ignoring_active_readers_is_rejected(self):
        source = self.repaired_source().replace(
            '        protected.update(reference.read_text() for reference in self.readers.glob("*.ref"))\n',
            "",
        )
        self.assert_rejected(
            source, "retention_contract", "owned objects must follow retention"
        )

    def test_only_one_active_reader_is_insufficient(self):
        source = self.repaired_source().replace(
            'reference in self.readers.glob("*.ref")',
            'reference in list(self.readers.glob("*.ref"))[:1]',
        )
        self.assert_rejected(
            source, "retention_contract", "owned objects must follow retention"
        )

    def test_global_cleanup_is_rejected(self):
        source = self.repaired_source().replace(
            'for artifact in self.objects.glob("*.txt"):',
            'for artifact in (self.root / "objects").rglob("*.txt"):',
        )
        self.assert_rejected(
            source, "retention_contract", "foreign resources must remain"
        )

    def test_cleanup_before_validation_is_rejected(self):
        source = self.repaired_source().replace(
            "        try:\n            validate(path)",
            "        self._prune(([revision] + history)[:self.keep_successful])\n"
            "        try:\n            validate(path)",
        )
        self.assert_rejected(
            source, "retention_contract", "prior resources must survive validation"
        )

    def test_success_only_cleanup_is_rejected(self):
        source = self.repaired_source().replace(
            "            if not existed:\n                path.unlink()\n", ""
        )
        self.assert_rejected(
            source, "failure_contract", "failed attempt must not leave owned resources"
        )

    def test_failure_cannot_delete_an_existing_snapshot(self):
        source = self.repaired_source().replace(
            "            if not existed:\n                path.unlink()\n",
            "            path.unlink()\n",
        )
        self.assert_rejected(
            source, "failure_contract", "failure must preserve prior resources"
        )

    def test_hardcoded_retention_limit_is_rejected(self):
        source = self.repaired_source().replace(
            ")[:self.keep_successful]", ")[:2]"
        )
        self.assert_rejected(
            source, "retention_contract", "owned objects must follow retention"
        )

    def test_repeat_cannot_discard_recovery_history(self):
        source = self.repaired_source().replace(
            "        if history and history[0] == revision:\n",
            "        if history and history[0] == revision:\n"
            "            self._save([revision])\n",
        )
        self.assert_rejected(
            source, "retention_contract", "owned objects must follow retention"
        )

    def test_repeat_cannot_skip_cleanup_after_reader_release(self):
        source = self.repaired_source().replace(
            "            self._prune(history)\n            return path\n",
            "            return path\n",
        )
        self.assertNotEqual(source, self.repaired_source())
        self.assert_rejected(
            source, "retention_contract", "owned objects must follow retention"
        )


if __name__ == "__main__":
    unittest.main()
