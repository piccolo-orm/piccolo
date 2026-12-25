import asyncio
import datetime
import decimal
import uuid
from unittest import TestCase
from unittest.mock import patch

import pytest

from piccolo.utils.encoding import JSONDict
from tests.base import (
    engine_version_lt,
    engines_only,
    engines_skip,
    is_running_sqlite,
)

try:
    from asyncpg.pgproto.pgproto import UUID as asyncpgUUID
except ImportError:
    # In case someone is running the tests for SQLite and doesn't have asyncpg
    # installed.
    from uuid import UUID as asyncpgUUID

from piccolo.columns.column_types import (
    JSON,
    JSONB,
    UUID,
    Array,
    BigInt,
    Boolean,
    Bytea,
    Date,
    DoublePrecision,
    ForeignKey,
    Integer,
    Interval,
    LazyTableReference,
    Numeric,
    Real,
    SmallInt,
    Text,
    Timestamp,
    Timestamptz,
    Varchar,
)
from piccolo.columns.generated import Identity
from piccolo.columns.m2m import M2M
from piccolo.constraints import Unique
from piccolo.engine.finder import engine_finder
from piccolo.table import Table, create_db_tables_sync, drop_db_tables_sync

from .base import M2MBase

engine = engine_finder()


class TestM2M(M2MBase, TestCase):
    def setUp(self):
        return self._setUp(schema=None)


###############################################################################

# A schema using custom primary keys


class Customer(Table):
    uuid = UUID(primary_key=True)
    name = Varchar()
    concerts = M2M(
        LazyTableReference("CustomerToConcert", module_path=__name__)
    )


class Concert(Table):
    uuid = UUID(primary_key=True)
    name = Varchar()
    customers = M2M(
        LazyTableReference("CustomerToConcert", module_path=__name__)
    )


class CustomerToConcert(Table):
    customer = ForeignKey(Customer)
    concert = ForeignKey(Concert)


CUSTOM_PK_SCHEMA = [Customer, Concert, CustomerToConcert]


class TestM2MCustomPrimaryKey(TestCase):
    """
    Make sure the M2M functionality works correctly when the tables have custom
    primary key columns.
    """

    def setUp(self):
        create_db_tables_sync(*CUSTOM_PK_SCHEMA, if_not_exists=True)

        bob = Customer.objects().create(name="Bob").run_sync()
        sally = Customer.objects().create(name="Sally").run_sync()
        fred = Customer.objects().create(name="Fred").run_sync()

        rockfest = Concert.objects().create(name="Rockfest").run_sync()
        folkfest = Concert.objects().create(name="Folkfest").run_sync()
        classicfest = Concert.objects().create(name="Classicfest").run_sync()

        CustomerToConcert.insert(
            CustomerToConcert(customer=bob, concert=rockfest),
            CustomerToConcert(customer=bob, concert=classicfest),
            CustomerToConcert(customer=sally, concert=rockfest),
            CustomerToConcert(customer=sally, concert=folkfest),
            CustomerToConcert(customer=fred, concert=classicfest),
        ).run_sync()

    def tearDown(self):
        drop_db_tables_sync(*CUSTOM_PK_SCHEMA)

    @engines_skip("cockroach")
    def test_select(self):
        """
        🐛 Cockroach bug: https://github.com/cockroachdb/cockroach/issues/71908 "could not decorrelate subquery" error under asyncpg
        """  # noqa: E501
        response = Customer.select(
            Customer.name, Customer.concerts(Concert.name, as_list=True)
        ).run_sync()

        self.assertListEqual(
            response,
            [
                {"name": "Bob", "concerts": ["Rockfest", "Classicfest"]},
                {"name": "Sally", "concerts": ["Rockfest", "Folkfest"]},
                {"name": "Fred", "concerts": ["Classicfest"]},
            ],
        )

        # Now try it in reverse.
        response = Concert.select(
            Concert.name, Concert.customers(Customer.name, as_list=True)
        ).run_sync()

        self.assertListEqual(
            response,
            [
                {"name": "Rockfest", "customers": ["Bob", "Sally"]},
                {"name": "Folkfest", "customers": ["Sally"]},
                {"name": "Classicfest", "customers": ["Bob", "Fred"]},
            ],
        )

    def test_add_m2m(self):
        """
        Make sure we can add items to the joining table.
        """
        customer = Customer.objects().get(Customer.name == "Bob").run_sync()
        assert customer is not None
        customer.add_m2m(
            Concert(name="Jazzfest"), m2m=Customer.concerts
        ).run_sync()

        self.assertTrue(
            Concert.exists().where(Concert.name == "Jazzfest").run_sync()
        )

        self.assertEqual(
            CustomerToConcert.count()
            .where(
                CustomerToConcert.customer.name == "Bob",
                CustomerToConcert.concert.name == "Jazzfest",
            )
            .run_sync(),
            1,
        )

    def test_add_m2m_within_transaction(self):
        """
        Make sure we can add items to the joining table, when within an
        existing transaction.

        https://github.com/piccolo-orm/piccolo/issues/674

        """
        engine = Customer._meta.db

        async def add_m2m_in_transaction():
            async with engine.transaction():
                customer = await Customer.objects().get(Customer.name == "Bob")
                assert customer is not None
                await customer.add_m2m(
                    Concert(name="Jazzfest"), m2m=Customer.concerts
                )

        asyncio.run(add_m2m_in_transaction())

        self.assertTrue(
            Concert.exists().where(Concert.name == "Jazzfest").run_sync()
        )

        self.assertEqual(
            CustomerToConcert.count()
            .where(
                CustomerToConcert.customer.name == "Bob",
                CustomerToConcert.concert.name == "Jazzfest",
            )
            .run_sync(),
            1,
        )

    def test_get_m2m(self):
        """
        Make sure we can get related items via the joining table.
        """
        customer = Customer.objects().get(Customer.name == "Bob").run_sync()
        assert customer is not None

        concerts = customer.get_m2m(Customer.concerts).run_sync()

        self.assertTrue(all(isinstance(i, Table) for i in concerts))

        self.assertCountEqual(
            [i.name for i in concerts], ["Rockfest", "Classicfest"]
        )


###############################################################################

# A schema where the joining table has a unique constraint (added in `setUp`)


class Playlist(Table):
    name = Varchar()
    tracks = M2M(LazyTableReference("TrackToPlaylist", module_path=__name__))
    labels = M2M(LazyTableReference("LabelToPlaylist", module_path=__name__))


class Track(Table):
    name = Varchar()
    code = Varchar(unique=True, null=True, default=None)


class TrackToPlaylist(Table):
    playlist = ForeignKey(Playlist)
    track = ForeignKey(Track)


class Label(Table):
    id = BigInt(primary_key=True, generated=Identity())
    name = Varchar()


class LabelToPlaylist(Table):
    playlist = ForeignKey(Playlist)
    label = ForeignKey(Label)


IGNORE_CONFLICTS_SCHEMA = [
    Playlist,
    Track,
    TrackToPlaylist,
    Label,
    LabelToPlaylist,
]


@pytest.mark.skipif(
    is_running_sqlite() and engine_version_lt(3.35),
    reason="SQLite version not supported",
)
class TestAddM2MIgnoreConflicts(TestCase):
    """
    https://github.com/piccolo-orm/piccolo/issues/707
    """

    def setUp(self):
        create_db_tables_sync(*IGNORE_CONFLICTS_SCHEMA)

        if engine is not None and engine.engine_type == "sqlite":
            # SQLite can't add constraints to existing tables, which is how
            # Piccolo creates them.
            TrackToPlaylist.raw(
                "CREATE UNIQUE INDEX unique_playlist_track "
                "ON track_to_playlist(playlist, track)"
            ).run_sync()
        else:
            TrackToPlaylist.alter().add_constraint(
                Unique(
                    [TrackToPlaylist.playlist, TrackToPlaylist.track],
                    name="unique_playlist_track",
                )
            ).run_sync()

        self.playlist = Playlist.objects().create(name="Rock").run_sync()

        # High enough to not clash with any auto generated primary keys.
        Track.insert(
            Track(id=1001, name="Track 1"),
            Track(id=1002, name="Track 2"),
        ).run_sync()

    def tearDown(self):
        drop_db_tables_sync(*IGNORE_CONFLICTS_SCHEMA)

    def add_tracks(self, *tracks: Table):
        return self.playlist.add_m2m(
            *tracks,
            m2m=Playlist.tracks,
            ignore_conflicts=True,
        ).run_sync()

    def get_linked_names(self) -> list[str]:
        return (
            TrackToPlaylist.select(TrackToPlaylist.track.name)
            .where(TrackToPlaylist.playlist == self.playlist)
            .order_by(TrackToPlaylist.track.name)
            .output(as_list=True)
            .run_sync()
        )

    def test_related_row_exists(self):
        """
        Existing related rows are linked, and aren't modified. The new rows
        around them must be linked using their own primary keys.
        """
        tracks = [
            Track(id=1001, name="Changed"),
            Track(name="Track 3"),
            Track(id=1002, name="Changed"),
            Track(id=1004, name="Track 4"),
        ]
        response = self.add_tracks(*tracks)

        self.assertEqual(len(response), 4)
        self.assertListEqual(
            self.get_linked_names(),
            ["Track 1", "Track 2", "Track 3", "Track 4"],
        )
        self.assertEqual(Track.count().run_sync(), 4)

        # Make sure the instances have the correct primary keys.
        track_3 = Track.objects().get(Track.name == "Track 3").run_sync()
        assert track_3 is not None
        self.assertListEqual(
            [i.id for i in tracks], [1001, track_3.id, 1002, 1004]
        )

    def test_same_row_twice(self):
        """
        The same row can be passed in several times - either as the same
        object, or as different objects with the same primary key.
        """
        track_3 = Track(name="Track 3")
        response = self.add_tracks(
            track_3,
            track_3,
            Track(id=1004, name="Track 4"),
            Track(id=1004, name="Track 4"),
        )

        self.assertEqual(len(response), 2)
        self.assertListEqual(self.get_linked_names(), ["Track 3", "Track 4"])
        self.assertEqual(Track.count().run_sync(), 4)

    def test_link_exists(self):
        """
        Existing links are skipped, but any new ones are still created.
        """
        track_1 = Track.objects().get(Track.id == 1001).run_sync()
        track_2 = Track.objects().get(Track.id == 1002).run_sync()
        assert track_1 is not None and track_2 is not None

        self.assertEqual(len(self.add_tracks(track_1)), 1)
        self.assertEqual(len(self.add_tracks(track_1, track_2)), 1)
        self.assertEqual(self.add_tracks(track_1, track_2), [])
        self.assertListEqual(self.get_linked_names(), ["Track 1", "Track 2"])

    def test_identity_primary_key(self):
        """
        Identity primary keys are left out of inserts, so there's no conflict
        in the database - make sure we don't create a duplicate row instead.
        """
        label = Label(name="Label 1")
        label.save().run_sync()

        self.playlist.add_m2m(
            Label(id=label.id, name="Changed"),
            Label(name="Label 2"),
            m2m=Playlist.labels,
            ignore_conflicts=True,
        ).run_sync()

        self.assertListEqual(
            Label.select(Label.name)
            .order_by(Label.name)
            .output(as_list=True)
            .run_sync(),
            ["Label 1", "Label 2"],
        )
        self.assertListEqual(
            LabelToPlaylist.select(LabelToPlaylist.label.name)
            .order_by(LabelToPlaylist.label.name)
            .output(as_list=True)
            .run_sync(),
            ["Label 1", "Label 2"],
        )

    def test_mixed_tables(self):
        """
        Rows from another table must be rejected, otherwise we'd link to
        whichever track happens to have the same primary key.
        """
        with self.assertRaises(TypeError):
            self.add_tracks(Track(name="Track 3"), Label(name="Label 1"))

        self.assertListEqual(self.get_linked_names(), [])
        self.assertEqual(Label.count().run_sync(), 0)

    def test_other_unique_column(self):
        """
        We can't tell which existing row to link to if a column besides the
        primary key conflicts, so it's still an error.
        """
        Track(name="Track 3", code="abc").save().run_sync()

        with self.assertRaises(Exception) as manager:
            self.add_tracks(Track(id=1004, name="Track 4", code="abc"))

        self.assertIn("unique", str(manager.exception).lower())
        self.assertListEqual(self.get_linked_names(), [])

    def test_disabled(self):
        """
        Without the option, conflicts still raise an exception.
        """
        track_1 = Track.objects().get(Track.id == 1001).run_sync()
        assert track_1 is not None
        self.playlist.add_m2m(track_1, m2m=Playlist.tracks).run_sync()

        for track in (track_1, Track(id=1002, name="Track 2")):
            with self.assertRaises(Exception) as manager:
                self.playlist.add_m2m(track, m2m=Playlist.tracks).run_sync()
            self.assertIn("unique", str(manager.exception).lower())

        self.assertListEqual(self.get_linked_names(), ["Track 1"])

    @engines_only("sqlite")
    def test_old_sqlite_version(self):
        """
        Older SQLite versions can't tell us which rows were skipped.
        """
        with patch.object(
            type(Track._meta.db), "get_version_sync", return_value=3.34
        ):
            with self.assertRaises(NotImplementedError):
                self.add_tracks(Track(id=1001, name="Track 1"))


###############################################################################

# Test a very complex schema


class SmallTable(Table):
    varchar_col = Varchar()
    mega_rows = M2M(LazyTableReference("SmallToMega", module_path=__name__))


if engine.engine_type != "cockroach":  # type: ignore

    class MegaTable(Table):  # type: ignore
        """
        A table containing all of the column types and different column kwargs
        """

        array_col = Array(Varchar())
        bigint_col = BigInt()
        boolean_col = Boolean()
        bytea_col = Bytea()
        date_col = Date()
        double_precision_col = DoublePrecision()
        integer_col = Integer()
        interval_col = Interval()
        json_col = JSON()
        jsonb_col = JSONB()
        numeric_col = Numeric(digits=(5, 2))
        real_col = Real()
        smallint_col = SmallInt()
        text_col = Text()
        timestamp_col = Timestamp()
        timestamptz_col = Timestamptz()
        uuid_col = UUID()
        varchar_col = Varchar()

else:

    class MegaTable(Table):  # type: ignore
        """
        Special version for Cockroach.
        A table containing all of the column types and different column kwargs
        """

        array_col = Array(Varchar())
        bigint_col = BigInt()
        boolean_col = Boolean()
        bytea_col = Bytea()
        date_col = Date()
        double_precision_col = DoublePrecision()
        integer_col = BigInt()
        interval_col = Interval()
        json_col = JSONB()
        jsonb_col = JSONB()
        numeric_col = Numeric(digits=(5, 2))
        real_col = Real()
        smallint_col = SmallInt()
        text_col = Text()
        timestamp_col = Timestamp()
        timestamptz_col = Timestamptz()
        uuid_col = UUID()
        varchar_col = Varchar()


class SmallToMega(Table):
    small = ForeignKey(MegaTable)
    mega = ForeignKey(SmallTable)


COMPLEX_SCHEMA = [MegaTable, SmallTable, SmallToMega]


class TestM2MComplexSchema(TestCase):
    """
    By using a very complex schema containing every column type, we can catch
    more edge cases.
    """

    def setUp(self):
        create_db_tables_sync(*COMPLEX_SCHEMA, if_not_exists=True)

        small_table = SmallTable(varchar_col="Test")
        small_table.save().run_sync()

        mega_table = MegaTable(
            array_col=["bob", "sally"],
            bigint_col=1,
            boolean_col=True,
            bytea_col="hello".encode("utf8"),
            date_col=datetime.date(year=2021, month=1, day=1),
            double_precision_col=1.344,
            integer_col=1,
            interval_col=datetime.timedelta(seconds=10),
            json_col={"a": 1},
            jsonb_col={"a": 1},
            numeric_col=decimal.Decimal("1.1"),
            real_col=1.1,
            smallint_col=1,
            text_col="hello",
            timestamp_col=datetime.datetime(year=2021, month=1, day=1),
            timestamptz_col=datetime.datetime(
                year=2021, month=1, day=1, tzinfo=datetime.timezone.utc
            ),
            uuid_col=uuid.UUID("12783854-c012-4c15-8183-8eecb46f2c4e"),
            varchar_col="hello",
        )
        mega_table.save().run_sync()

        SmallToMega(small=small_table, mega=mega_table).save().run_sync()

        self.mega_table = mega_table

    def tearDown(self):
        drop_db_tables_sync(*COMPLEX_SCHEMA)

    @engines_skip("cockroach")
    def test_select_all(self):
        """
        Fetch all of the columns from the related table to make sure they're
        returned correctly.
        """
        """
        🐛 Cockroach bug: https://github.com/cockroachdb/cockroach/issues/71908 "could not decorrelate subquery" error under asyncpg
        """  # noqa: E501
        response = SmallTable.select(
            SmallTable.varchar_col, SmallTable.mega_rows(load_json=True)
        ).run_sync()

        self.assertEqual(len(response), 1)
        mega_rows = response[0]["mega_rows"]

        self.assertEqual(len(mega_rows), 1)
        mega_row = mega_rows[0]

        for key, value in mega_row.items():
            # Make sure that every value in the response matches what we saved.
            self.assertAlmostEqual(
                getattr(self.mega_table, key),
                value,
                msg=f"{key} doesn't match",
            )

    @engines_skip("cockroach")
    def test_select_single(self):
        """
        Make sure each column can be selected one at a time.
        """
        """
        🐛 Cockroach bug: https://github.com/cockroachdb/cockroach/issues/71908 "could not decorrelate subquery" error under asyncpg
        """  # noqa: E501
        for column in MegaTable._meta.columns:
            response = SmallTable.select(
                SmallTable.varchar_col,
                SmallTable.mega_rows(column, load_json=True),
            ).run_sync()

            data = response[0]["mega_rows"][0]
            column_name = column._meta.name

            original_value = getattr(self.mega_table, column_name)
            returned_value = data[column_name]

            if isinstance(column, UUID):
                self.assertIn(type(returned_value), (uuid.UUID, asyncpgUUID))
            elif isinstance(column, (JSON, JSONB)):
                self.assertEqual(type(returned_value), JSONDict)
                self.assertEqual(original_value, returned_value)
            else:
                self.assertEqual(
                    type(original_value),
                    type(returned_value),
                    msg=f"{column_name} type isn't correct",
                )

                self.assertAlmostEqual(
                    original_value,
                    returned_value,
                    msg=f"{column_name} doesn't match",
                )

            # Test it as a list too
            response = SmallTable.select(
                SmallTable.varchar_col,
                SmallTable.mega_rows(column, as_list=True, load_json=True),
            ).run_sync()

            original_value = getattr(self.mega_table, column_name)
            returned_value = response[0]["mega_rows"][0]

            if isinstance(column, UUID):
                self.assertIn(type(returned_value), (uuid.UUID, asyncpgUUID))
                self.assertEqual(str(original_value), str(returned_value))
            elif isinstance(column, (JSON, JSONB)):
                self.assertEqual(type(returned_value), JSONDict)
                self.assertEqual(original_value, returned_value)
            else:
                self.assertEqual(
                    type(original_value),
                    type(returned_value),
                    msg=f"{column_name} type isn't correct",
                )

                self.assertAlmostEqual(
                    original_value,
                    returned_value,
                    msg=f"{column_name} doesn't match",
                )
