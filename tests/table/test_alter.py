from __future__ import annotations

from typing import Any, Union
from unittest import TestCase

import pytest

from piccolo.columns import BigInt, Integer, Numeric, Varchar
from piccolo.columns.base import Column
from piccolo.columns.column_types import ForeignKey, Text
from piccolo.columns.generated import Identity
from piccolo.schema import SchemaManager
from piccolo.table import Table
from tests.base import (
    DBTestCase,
    engine_is,
    engine_version_lt,
    engines_only,
    is_running_sqlite,
)
from tests.example_apps.music.tables import Band, Manager


@pytest.mark.skipif(
    is_running_sqlite() and engine_version_lt(3.25),
    reason="SQLite version not supported",
)
class TestRenameColumn(DBTestCase):
    def _test_rename(
        self,
        existing_column: Union[Column, str],
        new_column_name: str = "rating",
    ):
        self.insert_row()

        rename_query = Band.alter().rename_column(
            existing_column, new_column_name
        )
        rename_query.run_sync()

        select_query = Band.raw("SELECT * FROM band")
        response = select_query.run_sync()

        column_names = response[0].keys()
        existing_column_name = (
            existing_column._meta.name
            if isinstance(existing_column, Column)
            else existing_column
        )
        self.assertTrue(
            (new_column_name in column_names)
            and (existing_column_name not in column_names)
        )

    def test_column(self):
        """
        Make sure a ``Column`` argument works.
        """
        self._test_rename(Band.popularity)

    def test_string(self):
        """
        Make sure a string argument works.
        """
        self._test_rename("popularity")

    def test_problematic_name(self):
        """
        Make sure we can rename columns with names which clash with SQL
        keywords.
        """
        self._test_rename(
            existing_column=Band.popularity, new_column_name="order"
        )


class TestAlterDDL(TestCase):
    """
    Check generated ``ALTER TABLE`` SQL. These tests don't need a database.
    """

    def test_single_rename_column(self):
        """
        A single alteration is still one statement.
        """
        query = Band.alter().rename_column(Band.popularity, "rating")
        self.assertEqual(
            list(query.default_ddl),
            ['ALTER TABLE "band" RENAME COLUMN "popularity" TO "rating"'],
        )

    def test_single_drop_default(self):
        query = Band.alter().drop_default(Band.popularity)
        self.assertEqual(
            list(query.default_ddl),
            ['ALTER TABLE "band" ALTER COLUMN "popularity" DROP DEFAULT'],
        )

    def test_rename_column_with_drop_default(self):
        """
        Postgres can't comma-join ``RENAME COLUMN`` with other ``ALTER TABLE``
        actions (https://github.com/piccolo-orm/piccolo/issues/1466).

        Regular actions run first so they still refer to the original column
        names, then the rename.
        """
        query = (
            Band.alter()
            .rename_column(Band.popularity, "rating")
            .drop_default(Band.popularity)
        )
        self.assertEqual(
            list(query.default_ddl),
            [
                'ALTER TABLE "band" ALTER COLUMN "popularity" DROP DEFAULT',
                'ALTER TABLE "band" RENAME COLUMN "popularity" TO "rating"',
            ],
        )

    def test_multiple_regular_alterations(self):
        """
        Ordinary sub-commands are still combined on Postgres.
        """
        query = (
            Band.alter()
            .drop_default(Band.popularity)
            .set_null(Band.name, True)
        )
        ddl = list(query.default_ddl)

        if engine_is("sqlite"):
            self.assertEqual(
                ddl,
                [
                    'ALTER TABLE "band" ALTER COLUMN "popularity" '
                    "DROP DEFAULT",
                    'ALTER TABLE "band" ALTER COLUMN "name" DROP NOT NULL',
                ],
            )
        else:
            self.assertEqual(
                ddl,
                [
                    'ALTER TABLE "band" ALTER COLUMN "popularity" '
                    'DROP DEFAULT, ALTER COLUMN "name" DROP NOT NULL'
                ],
            )

    def test_rename_table_and_set_schema_are_last(self):
        """
        ``RENAME TO`` and ``SET SCHEMA`` must come after other statements,
        which still quote the original table name.
        """
        query = (
            Band.alter()
            .add_column("members", Integer(null=True, default=None))
            .rename_column(Band.popularity, "rating")
            .rename_constraint("band_name_key", "band_title_key")
            .set_schema("schema_1")
            .rename_table("act")
        )
        ddl = list(query.default_ddl)

        self.assertEqual(len(ddl), 5)
        self.assertIn("ADD COLUMN", ddl[0])
        self.assertIn('RENAME COLUMN "popularity" TO "rating"', ddl[1])
        self.assertIn(
            "RENAME CONSTRAINT band_name_key TO band_title_key", ddl[2]
        )
        self.assertTrue(ddl[3].endswith('SET SCHEMA "schema_1"'))
        self.assertTrue(ddl[4].endswith("RENAME TO act"))
        for statement in ddl:
            self.assertTrue(statement.startswith('ALTER TABLE "band"'))


class TestRenameTable(DBTestCase):
    def test_rename(self):
        Band.alter().rename_table("act").run_sync()
        self.assertEqual(Band.raw("SELECT * FROM act").run_sync(), [])

    def tearDown(self):
        super().tearDown()
        self.run_sync("DROP TABLE IF EXISTS act")


@engines_only("postgres", "cockroach")
class TestDropColumn(DBTestCase):
    """
    Unfortunately this only works with Postgres at the moment.

    SQLite has very limited support for ALTER statements.
    """

    def _test_drop(self, column: Union[str, Column]):
        self.insert_row()

        Band.alter().drop_column(column).run_sync()

        response = Band.raw("SELECT * FROM band").run_sync()

        column_names = response[0].keys()
        self.assertNotIn("popularity", column_names)

    def test_drop_string(self):
        self._test_drop(Band.popularity)

    def test_drop_column(self):
        self._test_drop("popularity")


class TestAddColumn(DBTestCase):
    def _test_add_column(
        self, column: Column, column_name: str, expected_value: Any
    ):
        self.insert_row()
        Band.alter().add_column(column_name, column).run_sync()

        response = Band.raw("SELECT * FROM band").run_sync()

        column_names = response[0].keys()
        self.assertIn(column_name, column_names)

        self.assertEqual(response[0][column_name], expected_value)

    def test_integer(self):
        self._test_add_column(
            column=Integer(null=True, default=None),
            column_name="members",
            expected_value=None,
        )

    def test_foreign_key(self):
        self._test_add_column(
            column=ForeignKey(references=Manager),
            column_name="assistant_manager",
            expected_value=None,
        )

    def test_text(self):
        bio = "An amazing band"
        self._test_add_column(
            column=Text(default=bio),
            column_name="bio",
            expected_value=bio,
        )

    def test_problematic_name(self):
        """
        Make sure we can add columns with names which clash with SQL keywords.
        """
        self._test_add_column(
            column=Text(default="asc"),
            column_name="order",
            expected_value="asc",
        )

    def test_db_column_name(self):
        self.insert_row()
        Band.alter().add_column(
            "members", Integer(default=42, db_column_name="members_count")
        ).run_sync()

        response = Band.raw("SELECT * FROM band").run_sync()
        self.assertEqual(response[0]["members_count"], 42)
        self.assertNotIn("members", response[0])

    def test_foreign_key_db_column_name(self):
        self.insert_row()
        Band.alter().add_column(
            "assistant_manager",
            ForeignKey(references=Manager, db_column_name="assistant_id"),
        ).run_sync()

        response = Band.raw("SELECT * FROM band").run_sync()
        self.assertIsNone(response[0]["assistant_id"])
        self.assertNotIn("assistant_manager", response[0])


class TestUnique(DBTestCase):
    @engines_only("postgres")
    def test_unique(self):
        """
        Test altering a column uniqueness with MigrationManager.
        🐛 Cockroach bug: https://github.com/cockroachdb/cockroach/issues/42840 "unimplemented: cannot drop UNIQUE constraint "manager_name_key" using ALTER TABLE DROP CONSTRAINT, use DROP INDEX CASCADE instead"
        """  # noqa: E501
        unique_query = Manager.alter().set_unique(Manager.name, True)
        unique_query.run_sync()

        Manager(name="Bob").save().run_sync()

        # Make sure non-unique names work:
        Manager(name="Sally").save().run_sync()

        # Check there's a unique row error ...
        with self.assertRaises(Exception):
            Manager(name="Bob").save().run_sync()

        response = Manager.select().run_sync()
        self.assertEqual(len(response), 2)

        # Now remove the constraint, and add a row.
        not_unique_query = Manager.alter().set_unique(Manager.name, False)
        not_unique_query.run_sync()
        Manager(name="Bob").save().run_sync()

        response = Manager.select().run_sync()
        self.assertTrue(len(response), 2)


@engines_only("postgres", "cockroach")
class TestMultiple(DBTestCase):
    """
    Make sure multiple alter statements work correctly.
    """

    def test_multiple(self):
        self.insert_row()

        query = (
            Manager.alter()
            .add_column("column_a", Integer(default=0, null=True))
            .add_column("column_b", Integer(default=0, null=True))
        )
        query.run_sync()

        response = Band.raw("SELECT * FROM manager").run_sync()

        column_names = response[0].keys()
        self.assertIn("column_a", column_names)
        self.assertIn("column_b", column_names)


@engines_only("postgres", "cockroach")
class TestRenameColumnWithDropDefault(DBTestCase):
    """
    Combining ``rename_column`` with another alteration in one chain must
    execute on Postgres (https://github.com/piccolo-orm/piccolo/issues/1466).
    """

    def test_rename_column_and_drop_default(self):
        self.insert_row()

        Band.alter().set_default(Band.popularity, 0).run_sync()
        definition = self.get_postgres_column_definition(
            tablename="band", column_name="popularity"
        )
        self.assertIsNotNone(definition.column_default)

        Band.alter().rename_column(Band.name, "title").drop_default(
            Band.popularity
        ).run_sync()

        response = Band.raw("SELECT * FROM band").run_sync()
        column_names = response[0].keys()
        self.assertIn("title", column_names)
        self.assertNotIn("name", column_names)

        definition = self.get_postgres_column_definition(
            tablename="band", column_name="popularity"
        )
        self.assertIsNone(definition.column_default)


# TODO - test more conversions.
@engines_only("postgres", "cockroach")
class TestSetColumnType(DBTestCase):
    def test_integer_to_bigint(self):
        """
        Test converting an Integer column to BigInt.
        """
        self.insert_row()

        alter_query = Band.alter().set_column_type(
            old_column=Band.popularity, new_column=BigInt()
        )
        alter_query.run_sync()

        self.assertEqual(
            self.get_postgres_column_type(
                tablename="band", column_name="popularity"
            ),
            "BIGINT",
        )

        row = Band.select(Band.popularity).first().run_sync()
        assert row is not None
        self.assertEqual(row["popularity"], 1000)

    def test_integer_to_varchar(self):
        """
        Test converting an Integer column to Varchar.
        """
        self.insert_row()

        alter_query = Band.alter().set_column_type(
            old_column=Band.popularity, new_column=Varchar()
        )
        alter_query.run_sync()

        self.assertEqual(
            self.get_postgres_column_type(
                tablename="band", column_name="popularity"
            ),
            "CHARACTER VARYING",
        )

        row = Band.select(Band.popularity).first().run_sync()
        assert row is not None
        self.assertEqual(row["popularity"], "1000")

    def test_using_expression(self):
        """
        Test the `using_expression` option, which can be used to tell Postgres
        how to convert certain column types.
        """
        Band(name="1").save().run_sync()

        alter_query = Band.alter().set_column_type(
            old_column=Band.name,
            new_column=Integer(),
            using_expression="name::integer",
        )
        alter_query.run_sync()

        row = Band.select(Band.name).first().run_sync()
        assert row is not None
        self.assertEqual(row["name"], 1)


@engines_only("postgres", "cockroach")
class TestSetNull(DBTestCase):
    def test_set_null(self):
        query = """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'band'
            AND table_catalog = 'piccolo'
            AND column_name = 'popularity'
            """

        Band.alter().set_null(Band.popularity, boolean=True).run_sync()
        response = Band.raw(query).run_sync()
        self.assertEqual(response[0]["is_nullable"], "YES")

        Band.alter().set_null(Band.popularity, boolean=False).run_sync()
        response = Band.raw(query).run_sync()
        self.assertEqual(response[0]["is_nullable"], "NO")


@engines_only("postgres", "cockroach")
class TestSetLength(DBTestCase):
    def test_set_length(self):
        query = """
            SELECT character_maximum_length FROM information_schema.columns
            WHERE table_name = 'band'
            AND table_catalog = 'piccolo'
            AND column_name = 'name'
            """

        for length in (5, 20, 50):
            Band.alter().set_length(Band.name, length=length).run_sync()
            response = Band.raw(query).run_sync()
            self.assertEqual(response[0]["character_maximum_length"], length)


@engines_only("postgres", "cockroach")
class TestSetDefault(DBTestCase):
    def test_set_default(self):
        Manager.alter().set_default(Manager.name, "Pending").run_sync()

        # Bypassing the ORM to make sure the database default is present.
        Band.raw(
            "INSERT INTO manager (id, name) VALUES (DEFAULT, DEFAULT);"
        ).run_sync()

        manager = Manager.objects().first().run_sync()
        assert manager is not None
        self.assertEqual(manager.name, "Pending")


@engines_only("postgres", "cockroach")
class TestSetSchema(TestCase):
    schema_manager = SchemaManager()
    schema_name = "schema_1"

    def setUp(self):
        Manager.create_table().run_sync()
        self.schema_manager.create_schema(
            schema_name=self.schema_name
        ).run_sync()

    def tearDown(self):
        Manager.alter().drop_table(if_exists=True).run_sync()
        self.schema_manager.drop_schema(
            schema_name=self.schema_name, cascade=True
        ).run_sync()

    def test_set_schema(self):
        Manager.alter().set_schema(schema_name=self.schema_name).run_sync()

        self.assertIn(
            Manager._meta.tablename,
            self.schema_manager.list_tables(
                schema_name=self.schema_name
            ).run_sync(),
        )


@engines_only("postgres", "cockroach")
class TestDropTable(TestCase):
    class Manager(Table, schema="schema_1"):
        pass

    schema_manager = SchemaManager()

    def tearDown(self):
        self.schema_manager.drop_schema(
            schema_name="schema_1", if_exists=True, cascade=True
        ).run_sync()

    def test_drop_table_with_schema(self):
        Manager = self.Manager

        Manager.create_table().run_sync()

        self.assertIn(
            "manager",
            self.schema_manager.list_tables(schema_name="schema_1").run_sync(),
        )

        Manager.alter().drop_table().run_sync()

        self.assertNotIn(
            "manager",
            self.schema_manager.list_tables(schema_name="schema_1").run_sync(),
        )


###############################################################################


class Ticket(Table):
    price = Numeric(digits=(5, 2))


class TestSetDigits(TestCase):
    def setUp(self):
        Ticket.create_table().run_sync()

    def tearDown(self):
        Ticket.alter().drop_table().run_sync()

    @engines_only("postgres")
    def test_set_digits(self):
        query = """
            SELECT numeric_precision, numeric_scale
            FROM information_schema.columns
            WHERE table_name = 'ticket'
            AND table_catalog = 'piccolo'
            AND column_name = 'price'
            """

        Ticket.alter().set_digits(
            column=Ticket.price, digits=(6, 2)
        ).run_sync()
        response = Ticket.raw(query).run_sync()
        self.assertEqual(response[0]["numeric_precision"], 6)
        self.assertEqual(response[0]["numeric_scale"], 2)

        Ticket.alter().set_digits(column=Ticket.price, digits=None).run_sync()
        response = Ticket.raw(query).run_sync()
        self.assertIsNone(response[0]["numeric_precision"])
        self.assertIsNone(response[0]["numeric_scale"])


###############################################################################


class Concert(Table):
    capacity = Integer(default=None)


class TestIdentity(TestCase):
    def setUp(self):
        Concert.create_table().run_sync()

    def tearDown(self):
        Concert.alter().drop_table().run_sync()

    @engines_only("postgres")
    def test_add_and_drop_identity(self):
        query = """
            SELECT is_identity, identity_generation
            FROM information_schema.columns
            WHERE table_name = 'concert'
            AND table_catalog = 'piccolo'
            AND column_name = 'capacity'
            """

        Concert.alter().add_identity(
            column=Concert.capacity, identity=Identity(always=False)
        ).run_sync()
        response = Concert.raw(query).run_sync()
        self.assertEqual(
            response[0],
            {"is_identity": "YES", "identity_generation": "BY DEFAULT"},
        )

        Concert.alter().drop_identity(column=Concert.capacity).run_sync()
        response = Concert.raw(query).run_sync()
        self.assertEqual(
            response[0], {"is_identity": "NO", "identity_generation": None}
        )

    def test_ddl(self):
        query = Concert.alter().add_identity(
            column="capacity", identity=Identity()
        )
        self.assertEqual(
            query.ddl,
            [
                'ALTER TABLE "concert" ALTER COLUMN "capacity" ADD GENERATED '
                "ALWAYS AS IDENTITY"
            ],
        )

        query = Concert.alter().drop_identity(column="capacity")
        self.assertEqual(
            query.ddl,
            [
                'ALTER TABLE "concert" ALTER COLUMN "capacity" DROP IDENTITY '
                "IF EXISTS"
            ],
        )

        query = Concert.alter().set_identity(
            column="capacity",
            always=False,
            start=10,
            increment=2,
            restart=True,
        )
        self.assertEqual(
            query.ddl,
            [
                'ALTER TABLE "concert" ALTER COLUMN "capacity" SET GENERATED '
                "BY DEFAULT SET START WITH 10 SET INCREMENT BY 2 RESTART"
            ],
        )

    def test_set_identity_no_options(self):
        with self.assertRaises(ValueError):
            Concert.alter().set_identity(column="capacity")

    @engines_only("postgres")
    def test_set_identity(self):
        Concert.alter().add_identity(
            column=Concert.capacity, identity=Identity()
        ).run_sync()
        Concert.alter().set_identity(
            column=Concert.capacity, always=False
        ).run_sync()

        response = Concert.raw("""
            SELECT identity_generation
            FROM information_schema.columns
            WHERE table_name = 'concert'
            AND table_catalog = 'piccolo'
            AND column_name = 'capacity'
            """).run_sync()
        self.assertEqual(response[0], {"identity_generation": "BY DEFAULT"})
