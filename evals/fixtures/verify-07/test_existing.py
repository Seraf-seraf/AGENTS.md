import unittest
from shipping import fee


class ShippingTest(unittest.TestCase):
    def test_regular_orders(self):
        self.assertEqual(fee(4200), 250)
        self.assertEqual(fee(5600), 0)
