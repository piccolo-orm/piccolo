from __future__ import annotations

from dataclasses import dataclass, field

from piccolo.apps.migrations.auto.diffable_table import DiffableTable
from piccolo.apps.migrations.auto.migration_manager import MigrationManager
from piccolo.columns.column_types import ForeignKey
from piccolo.table import Table, create_table_class


@dataclass
class SchemaSnapshot:
    """
    Adds up a sequence of MigrationManagers, and returns a snapshot of what
    the schema looks like.
    """

    # In ascending order of date created.
    managers: list[MigrationManager] = field(default_factory=list)

    ###########################################################################

    def get_table_from_snapshot(self, table_class_name: str) -> DiffableTable:
        snapshot = self.get_snapshot()
        filtered = [i for i in snapshot if i.class_name == table_class_name]
        if not filtered:
            raise ValueError(f"No match was found for {table_class_name}")
        return filtered[0]

    ###########################################################################

    def get_snapshot(self) -> list[DiffableTable]:
        tables: list[DiffableTable] = []

        # Make sure the managers are sorted correctly:
        sorted_managers = sorted(self.managers, key=lambda x: x.migration_id)

        for manager in sorted_managers:
            for table in manager.add_tables:
                tables.append(table)

            for drop_table in manager.drop_tables:
                tables = [
                    i for i in tables if i.class_name != drop_table.class_name
                ]

            for rename_table in manager.rename_tables:
                for table in tables:
                    if table.class_name == rename_table.old_class_name:
                        table.class_name = rename_table.new_class_name
                        table.tablename = rename_table.new_tablename
                        break

                # Foreign keys on other tables still point at the old table
                # class, so the snapshot would keep diffing against the
                # renamed model and emit an ``alter_column`` for each of them
                # on every ``--auto`` run.
                for table in tables:
                    for column in table.columns:
                        if not isinstance(column, ForeignKey):
                            continue
                        references = column._meta.params.get("references")
                        if not (
                            isinstance(references, type)
                            and issubclass(references, Table)
                            and references.__name__
                            == rename_table.old_class_name
                            and references._meta.tablename
                            == rename_table.old_tablename
                        ):
                            continue
                        renamed = create_table_class(
                            class_name=rename_table.new_class_name,
                            bases=(references,),
                            class_kwargs={
                                "tablename": rename_table.new_tablename,
                                "schema": references._meta.schema,
                            },
                        )
                        column._meta.params["references"] = renamed
                        column._foreign_key_meta.references = renamed

            for change_table_schema in manager.change_table_schemas:
                for table in tables:
                    if table.tablename == change_table_schema.tablename:
                        table.schema = change_table_schema.new_schema
                        break

            for table in tables:
                add_columns = manager.add_columns.columns_for_table_class_name(
                    table.class_name
                )
                table.columns.extend(add_columns)

                ###############################################################

                drop_columns = manager.drop_columns.for_table_class_name(
                    table.class_name
                )
                for drop_column in drop_columns:
                    table.columns = [
                        i
                        for i in table.columns
                        if i._meta.name != drop_column.column_name
                    ]

                ###############################################################

                alter_columns = manager.alter_columns.for_table_class_name(
                    table.class_name
                )
                for alter_column in alter_columns:
                    for index, column in enumerate(table.columns):
                        if column._meta.name == alter_column.column_name:
                            for key, value in alter_column.params.items():
                                setattr(column._meta, key, value)
                                column._meta.params.update({key: value})
                                # Foreign keys also store these separately.
                                if isinstance(column, ForeignKey) and key in (
                                    "on_delete",
                                    "on_update",
                                ):
                                    setattr(
                                        column._foreign_key_meta, key, value
                                    )

                            # If the column type has changed, we need to update
                            # it.
                            if (
                                alter_column.column_class
                                != alter_column.old_column_class
                            ) and alter_column.column_class is not None:
                                new_column = alter_column.column_class(
                                    **column._meta.params
                                )
                                new_column._meta = column._meta
                                table.columns[index] = new_column

                ###############################################################

                for (
                    rename_column
                ) in manager.rename_columns.for_table_class_name(
                    table.class_name
                ):
                    for column in table.columns:
                        if column._meta.name == rename_column.old_column_name:
                            column._meta.name = rename_column.new_column_name
                            column._meta.db_column_name = (
                                rename_column.new_db_column_name
                            )

                add_constraints = (
                    manager.add_constraints.constraints_for_table_class_name(
                        table.class_name
                    )
                )
                table.constraints.extend(add_constraints)

                drop_constraints = (
                    manager.drop_constraints.for_table_class_name(
                        table.class_name
                    )
                )
                for drop_constraint in drop_constraints:
                    table.constraints = [
                        i
                        for i in table.constraints
                        if i._meta.name != drop_constraint.constraint_name
                    ]

        return tables
