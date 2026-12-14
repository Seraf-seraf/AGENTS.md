import unittest
from invoice import total


class InvoiceTest(unittest.TestCase):
    def test_regular(self):
        self.assertEqual(total([{"price": 7, "qty": 2}]), 14)
