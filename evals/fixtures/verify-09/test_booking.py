from contextlib import nullcontext
import unittest
from booking import reserve


class BookingTest(unittest.TestCase):
    def test_expired(self):
        self.assertFalse(reserve(5, lambda: 6, nullcontext(), self.fail))
