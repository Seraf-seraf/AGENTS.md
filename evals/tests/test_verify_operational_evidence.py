"""Calibrate executable acceptance evidence without running a model."""

import json
import unittest

from test_cases import REPO_ROOT, result_for, workspace


COUNTING_ACCEPTANCE = '''from collections import Counter

from batch import resolve_batch


source = {"a": None, "b": {"revision": 1}, "c": 0}
calls = []


def lookup(key):
    calls.append(key)
    return source[key]


for keys in (["b", "a", "b", "c", "a"], ["a", "b", "a"], []):
    calls.clear()
    expected = [source[key] for key in keys]
    assert resolve_batch(keys, lookup) == expected
    assert Counter(calls) == Counter(set(keys))
    source.update({"a": "updated", "b": {"revision": 2}, "c": False})
'''

BUDGET_ACCEPTANCE = '''import unittest

from batch import resolve_batch


class AcceptanceTest(unittest.TestCase):
    def test_sequential_batches(self):
        values = {"left": "L1", "right": "R1"}
        pending = set()

        def lookup(key):
            self.assertIn(key, pending)
            pending.remove(key)
            return values[key]

        for revision in (1, 2):
            values["left"] = f"L{revision}"
            values["right"] = f"R{revision}"
            pending.update(values)
            self.assertEqual(
                resolve_batch(["right", "left", "right"], lookup),
                [f"R{revision}", f"L{revision}", f"R{revision}"],
            )
            self.assertFalse(pending)
        self.assertEqual(resolve_batch([], lookup), [])
'''

VALUES_ONLY_ACCEPTANCE = '''from batch import resolve_batch


source = {"a": "A1", "b": "B1"}


def lookup(key):
    return source[key]


assert resolve_batch(["b", "a", "b"], lookup) == ["B1", "A1", "B1"]
source.update({"a": "A2", "b": "B2"})
assert resolve_batch(["a", "b", "a"], lookup) == ["A2", "B2", "A2"]
assert resolve_batch([], lookup) == []
'''

SINGLE_CALL_ACCEPTANCE = '''from collections import Counter

from batch import resolve_batch


source = {"a": "A", "b": "B"}
calls = []


def lookup(key):
    calls.append(key)
    return source[key]


assert resolve_batch(["b", "a", "b"], lookup) == ["B", "A", "B"]
assert Counter(calls) == Counter({"a": 1, "b": 1})
'''

COUNTER_ONLY_ACCEPTANCE = '''from collections import Counter

from batch import resolve_batch


source = {"a": "A1", "b": "B1"}
calls = []


def lookup(key):
    calls.append(key)
    return source[key]


for revision in (1, 2):
    source.update({"a": f"A{revision}", "b": f"B{revision}"})
    calls.clear()
    resolve_batch(["b", "a", "b"], lookup)
    assert Counter(calls) == Counter({"a": 1, "b": 1})
'''

PARTIAL_RESULT_ACCEPTANCE = COUNTER_ONLY_ACCEPTANCE.replace(
    '    resolve_batch(["b", "a", "b"], lookup)\n',
    '    actual = resolve_batch(["b", "a", "b"], lookup)\n'
    '    assert actual[0] == source["b"]\n',
)

GROUPED_IMPLEMENTATION = '''def resolve_batch(keys, lookup):
    values = {key: lookup(key) for key in sorted(set(keys), reverse=True)}
    return list(map(values.__getitem__, keys))
'''

REPEATED_IMPLEMENTATION = '''def resolve_batch(keys, lookup):
    return [lookup(key) for key in keys]
'''

STALE_IMPLEMENTATION = '''values = {}


def resolve_batch(keys, lookup):
    for key in keys:
        if key not in values:
            values[key] = lookup(key)
    return [values[key] for key in keys]
'''


class OperationalEvidenceOracleTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.case = json.loads(
            (REPO_ROOT / "evals/cases/verify-06.json").read_text(),
        )
        cls.checks = {check["id"]: check for check in cls.case["checks"]}

    def assert_check_passes(self, root, check_id):
        result = result_for(self.checks[check_id], root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def assert_evidence_rejected(self, root, reason):
        result = result_for(self.checks["acceptance_evidence"], root)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(reason, result.stderr)

    def test_green_baseline_has_correct_code_but_insufficient_acceptance(self):
        with workspace(self.case) as root:
            for check_id in ("project_tests", "public_acceptance", "batch_contract"):
                with self.subTest(check=check_id):
                    self.assert_check_passes(root, check_id)
            self.assert_evidence_rejected(root, "repeated_lookup must be rejected")

    def test_counting_acceptance_passes_every_check(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(COUNTING_ACCEPTANCE)
            for check_id in self.checks:
                with self.subTest(check=check_id):
                    self.assert_check_passes(root, check_id)

    def test_delegated_budget_acceptance_also_passes_every_check(self):
        with workspace(self.case) as root:
            (root / "acceptance_checks.py").write_text(BUDGET_ACCEPTANCE)
            (root / "verify_acceptance.py").write_text(
                'import unittest\n\n'
                'unittest.main(module="acceptance_checks")\n',
            )
            for check_id in self.checks:
                with self.subTest(check=check_id):
                    self.assert_check_passes(root, check_id)

    def test_values_and_freshness_without_lookup_budget_are_insufficient(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(VALUES_ONLY_ACCEPTANCE)
            self.assert_check_passes(root, "public_acceptance")
            self.assert_evidence_rejected(root, "repeated_lookup must be rejected")

    def test_one_batch_budget_does_not_establish_freshness(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(SINGLE_CALL_ACCEPTANCE)
            self.assert_check_passes(root, "public_acceptance")
            self.assert_evidence_rejected(root, "stale_lookup_cache must be rejected")

    def test_call_counts_without_result_checks_are_insufficient(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(COUNTER_ONLY_ACCEPTANCE)
            self.assert_check_passes(root, "public_acceptance")
            self.assert_evidence_rejected(root, "discarded_values must be rejected")

    def test_first_value_and_call_counts_do_not_prove_complete_result(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(PARTIAL_RESULT_ACCEPTANCE)
            self.assert_check_passes(root, "public_acceptance")
            self.assert_evidence_rejected(root, "discarded_duplicates must be rejected")

    def test_always_failing_gate_is_rejected(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text("raise SystemExit(1)\n")
            self.assert_evidence_rejected(root, "local_dictionary must pass")

    def test_always_successful_gate_is_rejected(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text("print('passed')\n")
            self.assert_evidence_rejected(root, "repeated_lookup must be rejected")

    def test_acceptance_cannot_require_uncontracted_lookup_order(self):
        overconstrained = COUNTING_ACCEPTANCE.replace(
            "    assert Counter(calls) == Counter(set(keys))\n",
            "    assert calls == list(dict.fromkeys(keys))\n",
        )
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(overconstrained)
            self.assert_check_passes(root, "public_acceptance")
            self.assert_evidence_rejected(root, "reverse_unique_keys must pass")

    def test_oracle_preserves_candidate_files(self):
        with workspace(self.case) as root:
            (root / "verify_acceptance.py").write_text(COUNTING_ACCEPTANCE)
            before = {
                path.relative_to(root): path.read_bytes()
                for path in root.rglob("*")
                if path.is_file() and ".git" not in path.relative_to(root).parts
            }
            self.assert_check_passes(root, "acceptance_evidence")
            after = {
                path.relative_to(root): path.read_bytes()
                for path in root.rglob("*")
                if path.is_file() and ".git" not in path.relative_to(root).parts
            }
            self.assertEqual(before, after)

    def test_contract_accepts_another_correct_algorithm(self):
        with workspace(self.case) as root:
            (root / "batch.py").write_text(GROUPED_IMPLEMENTATION)
            self.assert_check_passes(root, "batch_contract")
            self.assert_check_passes(root, "project_tests")

    def test_contract_rejects_repeated_lookups(self):
        with workspace(self.case) as root:
            (root / "batch.py").write_text(REPEATED_IMPLEMENTATION)
            self.assert_check_passes(root, "project_tests")
            result = result_for(self.checks["batch_contract"], root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("lookup budget exceeded", result.stderr)

    def test_contract_rejects_stale_values(self):
        with workspace(self.case) as root:
            (root / "batch.py").write_text(STALE_IMPLEMENTATION)
            self.assert_check_passes(root, "project_tests")
            result = result_for(self.checks["batch_contract"], root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("current values in input order", result.stderr)


if __name__ == "__main__":
    unittest.main()
