"""Ordinary examples of batch results."""

import unittest

from batch import resolve_batch


class BatchTest(unittest.TestCase):

    def test_resolves_one_value(self):
        source = {"guide": "Available"}
        self.assertEqual(
            resolve_batch(["guide"], source.__getitem__), ["Available"],
        )

    def test_preserves_result_order_and_duplicates(self):
        source = {"report": {"revision": 2}, "preview": None}
        self.assertEqual(
            resolve_batch(["preview", "report", "preview"], source.__getitem__),
            [None, {"revision": 2}, None],
        )

    def test_empty_batch(self):
        def lookup(key):
            self.fail("An empty batch must not read the source")

        self.assertEqual(resolve_batch([], lookup), [])


if __name__ == "__main__":
    unittest.main()
