import unittest
from datetime import timedelta

from tests.example_apps.music.tables import Band, Concert


class TestWhere(unittest.TestCase):
    def test_equals(self):
        _where = Band.name == "Pythonistas"
        sql = _where.__str__()
        self.assertEqual(sql, '"band"."name" = \'Pythonistas\'')

    def test_not_equal(self):
        _where = Band.name != "CSharps"
        sql = _where.__str__()
        self.assertEqual(sql, '"band"."name" != \'CSharps\'')

    def test_like(self):
        _where = Band.name.like("Python%")
        sql = _where.__str__()
        self.assertEqual(sql, '"band"."name" LIKE \'Python%\'')

    def test_is_in(self):
        _where = Band.name.is_in(["Pythonistas", "Rustaceans"])
        sql = _where.__str__()
        self.assertEqual(
            sql, "\"band\".\"name\" IN ('Pythonistas', 'Rustaceans')"
        )

        with self.assertRaises(ValueError):
            Band.name.is_in([])

    def test_is_in_subquery(self):
        _where = Band.id.is_in(
            Concert.select(Concert.band_1).where(Concert.band_1 == 1)
        )
        sql = _where.__str__()
        self.assertEqual(
            sql,
            '"band"."id" IN (SELECT ALL "concert"."band_1" AS "band_1" FROM "concert" WHERE "concert"."band_1" = 1)',  # noqa: E501
        )

        # a sub select must only return a single column
        with self.assertRaises(ValueError):
            Band.id.is_in(Concert.select().where(Concert.band_1 == 1))

    def test_not_in(self):
        _where = Band.name.not_in(["CSharps"])
        sql = _where.__str__()
        self.assertEqual(sql, '"band"."name" NOT IN (\'CSharps\')')

        with self.assertRaises(ValueError):
            Band.name.not_in([])

    def test_not_in_subquery(self):
        _where = Band.id.not_in(
            Concert.select(Concert.band_1).where(Concert.band_1 == 1)
        )
        sql = _where.__str__()
        self.assertEqual(
            sql,
            '"band"."id" NOT IN (SELECT ALL "concert"."band_1" AS "band_1" FROM "concert" WHERE "concert"."band_1" = 1)',  # noqa: E501
        )

        # a sub select must only return a single column
        with self.assertRaises(ValueError):
            Band.id.not_in(Concert.select().where(Concert.band_1 == 1))

    def test_is_in_constraint(self):
        """
        Make sure each of the values is used in an `is_in` check constraint.

        https://github.com/piccolo-orm/piccolo/issues/1485

        """
        _where = Concert.band_1.is_in([1, Concert.band_2])
        self.assertEqual(
            _where.querystring_for_constraint.__str__(),
            '"band_1" IN (1, "band_2")',
        )

    def test_not_in_constraint(self):
        """
        Make sure each of the values is used in a `not_in` check constraint.

        https://github.com/piccolo-orm/piccolo/issues/1485

        """
        _where = Concert.band_1.not_in([1, Concert.band_2])
        self.assertEqual(
            _where.querystring_for_constraint.__str__(),
            '"band_1" NOT IN (1, "band_2")',
        )

    def test_bytes_constraint(self):
        """
        Bytes values in a check constraint should be rendered as a valid
        SQL literal for the engine, not as a Python ``bytes`` repr.
        """
        from piccolo.columns import Bytea
        from piccolo.engine.finder import engine_finder
        from piccolo.table import Table

        class File(Table):
            data = Bytea()

        engine = engine_finder()
        expected = (
            "\"data\" != x''"
            if engine and engine.engine_type == "sqlite"
            else "\"data\" != '\\x'"
        )
        _where = File.data != b""
        self.assertEqual(_where.querystring_for_constraint.__str__(), expected)

        expected = (
            "\"data\" IN (x'dead', x'beef')"
            if engine and engine.engine_type == "sqlite"
            else "\"data\" IN ('\\xdead', '\\xbeef')"
        )
        _where = File.data.is_in([b"\xde\xad", b"\xbe\xef"])
        self.assertEqual(_where.querystring_for_constraint.__str__(), expected)

    def test_timedelta_constraint(self):
        """
        Timedelta values in a check constraint should be rendered as a
        valid SQL literal for the engine, not as a Python ``timedelta``
        repr.
        """
        from piccolo.columns import Interval
        from piccolo.engine.finder import engine_finder
        from piccolo.table import Table

        class Event(Table):
            duration = Interval()

        engine = engine_finder()
        expected = (
            '"duration" > 86400.0'
            if engine and engine.engine_type == "sqlite"
            else "\"duration\" > '1 day, 0:00:00'"
        )
        _where = Event.duration > timedelta(days=1)
        self.assertEqual(_where.querystring_for_constraint.__str__(), expected)


class TestAnd(unittest.TestCase):
    def test_get_column_values(self):
        """
        Make sure that we can extract the column values from an ``And``.

        There was a bug with ``None`` values not working:

        https://github.com/piccolo-orm/piccolo/issues/715

        """
        And_ = (Band.manager.is_null()) & (Band.name == "Pythonistas")
        column_values = And_.get_column_values()

        self.assertDictEqual(
            column_values, {Band.name: "Pythonistas", Band.manager: None}
        )
