from unittest import TestCase

from piccolo.query.mixins import Limit, Offset


class TestLimit(TestCase):
    def test_valid(self):
        self.assertEqual(str(Limit(0)), " LIMIT 0")
        self.assertEqual(str(Limit(5)), " LIMIT 5")

    def test_negative(self):
        # Postgres rejects a negative LIMIT, and SQLite silently treats
        # it as no limit at all, so reject it up front.
        with self.assertRaises(ValueError):
            Limit(-1)

    def test_bool(self):
        # bool is a subclass of int, but renders as ``LIMIT True``.
        with self.assertRaises(TypeError):
            Limit(True)


class TestOffset(TestCase):
    def test_valid(self):
        self.assertEqual(str(Offset(0)), " OFFSET 0")
        self.assertEqual(str(Offset(5)), " OFFSET 5")

    def test_negative(self):
        with self.assertRaises(ValueError):
            Offset(-1)

    def test_bool(self):
        with self.assertRaises(TypeError):
            Offset(True)
