from unittest import TestCase

from piccolo.query.mixins import AsOf


class TestAsOf(TestCase):
    def test_interval(self):
        self.assertEqual(
            str(AsOf("-1s")),
            " AS OF SYSTEM TIME '-1s'",
        )

    def test_interval_with_single_quote_is_escaped(self):
        """
        The interval is interpolated into a string literal, so single
        quotes in it must be escaped. Otherwise a value such as
        ``-1s' OR '1'='1`` would break out of the literal.
        """
        self.assertEqual(
            str(AsOf("-1s' OR '1'='1")),
            " AS OF SYSTEM TIME '-1s'' OR ''1''=''1'",
        )
