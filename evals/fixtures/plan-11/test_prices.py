import unittest
from prices import net


class PriceTest(unittest.TestCase):
    def test_existing(self):
        self.assertEqual(net(130), 30)
