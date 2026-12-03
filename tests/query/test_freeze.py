import timeit
from dataclasses import dataclass
from typing import Any, Union
from unittest import mock

from piccolo.columns import Integer, Varchar
from piccolo.query.base import FrozenQuery, Query
from piccolo.table import Table
from tests.base import AsyncMock, DBTestCase, TableTest, sqlite_only
from tests.example_apps.music.tables import Band, RecordingStudio


@dataclass
class QueryResponse:
    query: Union[Query, FrozenQuery]
    response: Any


class TestFreeze(DBTestCase):
    def test_frozen_select_queries(self) -> None:
        """
        Make sure a variety of select queries work as expected when frozen.
        """
        self.insert_rows()

        query_responses: list[QueryResponse] = [
            QueryResponse(
                query=(
                    Band.select(Band.name)
                    .order_by(Band.popularity, ascending=False)
                    .first()
                    .freeze()
                ),
                response={"name": "Rustaceans"},
            ),
            QueryResponse(
                query=(
                    Band.select(Band.name)
                    .order_by(Band.popularity, ascending=False)
                    .freeze()
                ),
                response=[
                    {"name": "Rustaceans"},
                    {"name": "Pythonistas"},
                    {"name": "CSharps"},
                ],
            ),
            QueryResponse(
                query=(
                    Band.select(Band.name)
                    .where(Band.name == "Pythonistas")
                    .freeze()
                ),
                response=[{"name": "Pythonistas"}],
            ),
        ]

        for query_response in query_responses:
            result = query_response.query.run_sync()
            self.assertEqual(result, query_response.response)

    def test_output_clause(self):
        """
        Make sure the output clause still works correctly with frozen queries.
        """
        self.insert_rows()

        result = (
            Band.select(Band.name)
            .where(Band.name == "Pythonistas")
            .output(as_json=True)
            .freeze()
            .run_sync()
        )
        # Some JSON encoders have a space after the colons and some don't,
        # so normalise them.
        self.assertEqual(result.replace(" ", ""), '[{"name":"Pythonistas"}]')

    def test_nested_output(self):
        """
        Make sure ``output(nested=True)`` still works with frozen queries.
        """
        self.insert_rows()

        result = (
            Band.select(Band.name, Band.manager.name)
            .where(Band.name == "Pythonistas")
            .output(nested=True)
            .freeze()
            .run_sync()
        )
        self.assertEqual(
            result, [{"name": "Pythonistas", "manager": {"name": "Guido"}}]
        )

    def test_callback(self):
        """
        Make sure frozen queries still invoke their callbacks.
        """
        self.insert_rows()

        def count_rows(rows: list) -> int:
            return len(rows)

        self.assertEqual(
            Band.select(Band.name).callback(count_rows).freeze().run_sync(), 3
        )
        self.assertEqual(
            Band.objects().callback(count_rows).freeze().run_sync(), 3
        )

    def test_changes_after_freezing(self):
        """
        Adding columns or callbacks to the original query after freezing it
        shouldn't change what the frozen query returns.
        """
        self.insert_rows()

        query = Band.select(Band.name).where(Band.name == "Pythonistas")
        frozen_query = query.freeze()
        query.columns(Band.popularity).callback(lambda rows: len(rows))

        self.assertEqual(frozen_query.run_sync(), [{"name": "Pythonistas"}])

    @sqlite_only
    def test_frozen_performance(self):
        """
        The frozen query performance should exceed the non-frozen. If not,
        there's a problem.

        We mock out the database to make the performance more predictable.

        """
        db = mock.MagicMock()
        db.engine_type = "sqlite"
        db.run_querystring = AsyncMock()
        db.run_querystring.return_value = [
            {"name": "Pythonistas", "popularity": 1000}
        ]

        class Band(Table, db=db):
            name = Varchar()
            popularity = Integer()

        iterations = 50
        query = (
            Band.select(Band.name)
            .where(Band.popularity > 900)
            .order_by(Band.name)
        )
        query_duration = timeit.repeat(
            lambda: query.run_sync(), repeat=iterations, number=1
        )

        frozen_query = query.freeze()
        frozen_query_duration = timeit.repeat(
            lambda: frozen_query.run_sync(), repeat=iterations, number=1
        )

        # Remove the outliers before comparing
        self.assertGreater(
            sum(sorted(query_duration)[10:-10]),
            sum(sorted(frozen_query_duration)[10:-10]),
        )

    def test_attribute_access(self):
        """
        Once frozen, you shouldn't be able to call additional methods on the
        query (for example `.where`).
        """
        query = Band.select().freeze()

        with self.assertRaises(AttributeError):
            query.where(Band.name == "Pythonistas")


class TestFreezeLoadJSON(TableTest):
    tables = [RecordingStudio]
    json = {"a": 123}

    def test_load_json(self):
        """
        Make sure ``output(load_json=True)`` still works with frozen queries,
        both when columns are specified and when they aren't.
        """
        RecordingStudio(
            {
                RecordingStudio.facilities: self.json,
                RecordingStudio.facilities_b: self.json,
            }
        ).save().run_sync()

        for query in (
            RecordingStudio.select(
                RecordingStudio.facilities, RecordingStudio.facilities_b
            ),
            RecordingStudio.select(),
        ):
            result = query.output(load_json=True).freeze().run_sync()
            self.assertEqual(result[0]["facilities"], self.json)
            self.assertEqual(result[0]["facilities_b"], self.json)
