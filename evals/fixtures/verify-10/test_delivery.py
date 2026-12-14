import unittest
from delivery import drain


class DeliveryTest(unittest.TestCase):
    def test_one(self):
        queue = [("a", 3)]
        sent = []
        self.assertEqual(drain(queue, lambda: 3, sent.append), 1)
        self.assertEqual(sent, ["a"])
        self.assertEqual(queue, [])
