"""Ordinary report correctness checks."""

import unittest

from reports import ReportBuilder


class ReportTest(unittest.TestCase):
    def test_builds_result_with_current_run_id(self):
        builder = ReportBuilder(
            lambda values, rules: [value * rules["factor"] for value in values]
        )
        self.assertEqual(
            builder.build([2, 5], {"factor": 3}, "run-a"),
            {"result": [6, 15], "run_id": "run-a"},
        )

    def test_changed_values_produce_changed_result(self):
        builder = ReportBuilder(
            lambda values, rules: [value + rules["offset"] for value in values]
        )
        self.assertEqual(
            builder.build([4], {"offset": 7}, "run-a")["result"], [11]
        )
        self.assertEqual(
            builder.build([8], {"offset": 7}, "run-b")["result"], [15]
        )


if __name__ == "__main__":
    unittest.main()
