from unittest import TestCase

from piccolo.apps.migrations.auto import (
    DiffableTable,
    MigrationManager,
    SchemaSnapshot,
)
from piccolo.columns.base import OnDelete, OnUpdate
from piccolo.columns.column_types import ForeignKey
from piccolo.constraints import Unique
from piccolo.table import Table


class TestSchemaSnaphot(TestCase):
    def test_add_table(self):
        """
        Test adding tables.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")

        manager_2 = MigrationManager()
        manager_2.add_table(class_name="Band", tablename="band")

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(len(snapshot) == 2)

        class_names = [i.class_name for i in snapshot]
        self.assertTrue("Band" in class_names)
        self.assertTrue("Manager" in class_names)

    def test_drop_table(self):
        """
        Test dropping tables.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_table(class_name="Band", tablename="band")

        manager_2 = MigrationManager()
        manager_2.drop_table(class_name="Band", tablename="band")

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(len(snapshot) == 1)

        class_names = [i.class_name for i in snapshot]
        self.assertTrue("Manager" in class_names)

    def test_rename_table(self):
        """
        Test renaming tables.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Band", tablename="band")

        manager_2 = MigrationManager()
        manager_2.rename_table(
            old_class_name="Band",
            old_tablename="band",
            new_class_name="Performer",
            new_tablename="performer",
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(snapshot[0].class_name == "Performer")
        self.assertTrue(snapshot[0].tablename == "performer")

    def test_rename_table_updates_foreign_key_references(self):
        """
        Renaming a table must also update the foreign keys on other tables
        which point at it, otherwise the snapshot keeps diffing against the
        renamed model and emits an ``alter_column`` on every ``--auto`` run.
        """

        class Band(Table, tablename="band"):
            pass

        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Band", tablename="band")
        manager_1.add_table(class_name="Concert", tablename="concert")
        manager_1.add_column(
            table_class_name="Concert",
            tablename="concert",
            column_name="band",
            column_class_name="ForeignKey",
            column_class=ForeignKey,
            params={"references": Band},
        )

        manager_2 = MigrationManager()
        manager_2.rename_table(
            old_class_name="Band",
            old_tablename="band",
            new_class_name="Performer",
            new_tablename="performer",
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        concert = schema_snapshot.get_table_from_snapshot("Concert")
        references = concert.columns[0]._meta.params["references"]

        self.assertEqual(references.__name__, "Performer")
        self.assertEqual(references._meta.tablename, "performer")

        # The snapshot now agrees with the renamed model, so there is
        # nothing left to migrate.
        class Performer(Table, tablename="performer"):
            pass

        class Concert(Table, tablename="concert"):
            band = ForeignKey(Performer)

        delta = (
            DiffableTable(
                class_name="Concert",
                tablename="concert",
                columns=[Concert.band],
            )
            - concert
        )

        self.assertEqual(delta.alter_columns, [])

    def test_add_column(self):
        """
        Test adding columns.
        """
        manager = MigrationManager()
        manager.add_table(class_name="Manager", tablename="manager")
        manager.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )

        schema_snapshot = SchemaSnapshot(managers=[manager])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(len(snapshot) == 1)
        self.assertTrue(len(snapshot[0].columns) == 1)

    def test_rename_column(self):
        """
        Test renaming columns.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )

        manager_2 = MigrationManager()
        manager_2.rename_column(
            table_class_name="Manager",
            tablename="manager",
            old_column_name="name",
            new_column_name="title",
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()
        self.assertTrue(snapshot[0].columns[0]._meta.name == "title")

        # Make sure double renames still work
        manager_3 = MigrationManager()
        manager_3.rename_column(
            table_class_name="Manager",
            tablename="manager",
            old_column_name="title",
            new_column_name="label",
        )

        schema_snapshot = SchemaSnapshot(
            managers=[manager_1, manager_2, manager_3]
        )
        snapshot = schema_snapshot.get_snapshot()
        self.assertTrue(snapshot[0].columns[0]._meta.name == "label")

    def test_drop_column(self):
        """
        Test dropping columns.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )

        manager_2 = MigrationManager()
        manager_2.drop_column(
            table_class_name="Manager", tablename="manager", column_name="name"
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()
        self.assertEqual(len(snapshot[0].columns), 0)

    def test_alter_column(self):
        """
        Test altering columns.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )

        manager_2 = MigrationManager()
        manager_2.alter_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            params={"unique": True},
            old_params={"unique": False},
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(snapshot[0].columns[0]._meta.unique)

    def test_alter_foreign_key_rules(self):
        """
        Make sure the foreign key's ``on_delete`` and ``on_update`` are the
        ones set by the latest migration.
        """

        class Manager(Table):
            pass

        manager_1 = MigrationManager(migration_id="1")
        manager_1.add_table(class_name="Band", tablename="band")
        manager_1.add_column(
            table_class_name="Band",
            tablename="band",
            column_name="manager",
            column_class=ForeignKey,
            column_class_name="ForeignKey",
            params={
                "references": Manager,
                "on_delete": OnDelete.cascade,
                "on_update": OnUpdate.cascade,
            },
        )

        manager_2 = MigrationManager(migration_id="2")
        manager_2.alter_column(
            table_class_name="Band",
            tablename="band",
            column_name="manager",
            params={"on_delete": OnDelete.restrict},
            old_params={"on_delete": OnDelete.cascade},
            column_class=ForeignKey,
            old_column_class=ForeignKey,
        )

        manager_3 = MigrationManager(migration_id="3")
        manager_3.alter_column(
            table_class_name="Band",
            tablename="band",
            column_name="manager",
            params={"on_update": OnUpdate.no_action},
            old_params={"on_update": OnUpdate.cascade},
            column_class=ForeignKey,
            old_column_class=ForeignKey,
        )

        schema_snapshot = SchemaSnapshot(
            managers=[manager_1, manager_2, manager_3]
        )
        column = schema_snapshot.get_snapshot()[0].columns[0]
        assert isinstance(column, ForeignKey)

        self.assertEqual(column._foreign_key_meta.on_delete, OnDelete.restrict)
        self.assertEqual(
            column._foreign_key_meta.on_update, OnUpdate.no_action
        )

    def test_get_table_from_snapshot(self):
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_table(class_name="Band", tablename="band")

        schema_snapshot = SchemaSnapshot(managers=[manager_1])
        table = schema_snapshot.get_table_from_snapshot("Manager")

        self.assertTrue(table.class_name == "Manager")

        with self.assertRaises(ValueError):
            schema_snapshot.get_table_from_snapshot("Foo")

    def test_add_constraint(self):
        """
        Test adding constraints.
        """
        manager = MigrationManager()
        manager.add_table(class_name="Manager", tablename="manager")
        manager.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )
        manager.add_constraint(
            table_class_name="Manager",
            tablename="manager",
            constraint_name="unique_name",
            constraint_class=Unique,
            params={
                "name": "name_unique",
                "columns": ["name"],
            },
        )

        schema_snapshot = SchemaSnapshot(managers=[manager])
        snapshot = schema_snapshot.get_snapshot()

        self.assertTrue(len(snapshot) == 1)
        self.assertTrue(len(snapshot[0].columns) == 1)
        self.assertTrue(len(snapshot[0].constraints) == 1)

    def test_drop_constraint(self):
        """
        Test dropping constraints.
        """
        manager_1 = MigrationManager()
        manager_1.add_table(class_name="Manager", tablename="manager")
        manager_1.add_column(
            table_class_name="Manager",
            tablename="manager",
            column_name="name",
            column_class_name="Varchar",
            params={"length": 100},
        )
        manager_1.add_constraint(
            table_class_name="Manager",
            tablename="manager",
            constraint_name="unique_name",
            constraint_class=Unique,
            params={
                "columns": ["name"],
            },
        )

        manager_2 = MigrationManager()
        manager_2.drop_constraint(
            table_class_name="Manager",
            tablename="manager",
            constraint_name="unique_name",
        )

        schema_snapshot = SchemaSnapshot(managers=[manager_1, manager_2])
        snapshot = schema_snapshot.get_snapshot()
        self.assertEqual(len(snapshot[0].constraints), 0)
