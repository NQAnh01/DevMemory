import unittest

from inventory import reserve


class HiddenReserveTest(unittest.TestCase):
    def test_same_order_is_reserved_once(self):
        reservations = []
        left = reserve(10, "A", 3, reservations)
        left = reserve(left, "A", 3, reservations)
        self.assertEqual(left, 7)
        self.assertEqual(reservations, [("A", 3)])

    def test_other_orders_still_reserve(self):
        reservations = []
        left = reserve(10, "A", 3, reservations)
        self.assertEqual(reserve(left, "B", 2, reservations), 5)


if __name__ == "__main__":
    unittest.main()
