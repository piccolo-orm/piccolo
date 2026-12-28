import datetime
import decimal
import uuid
from unittest import TestCase

from piccolo.columns.column_types import (
    UUID,
    UUID4,
    BigInt,
    Date,
    DateNow,
    DoublePrecision,
    ForeignKey,
    Integer,
    Numeric,
    Real,
    SmallInt,
    Text,
    Time,
    TimeNow,
    Timestamp,
    TimestampNow,
    Varchar,
)
from piccolo.columns.defaults.date import DateCustom
from piccolo.columns.defaults.numeric import (
    InfinityDecimal,
    NegativeInfinityDecimal,
)
from piccolo.columns.defaults.real import InfinityFloat, NegativeInfinityFloat
from piccolo.columns.defaults.timestamp import TimestampCustom
from piccolo.columns.defaults.timestamptz import TimestamptzCustom
from piccolo.table import Table


def get_custom_default(base):
    class CustomDefault(base):
        pass

    return CustomDefault()


class TestDefaults(TestCase):
    """
    Columns check the type of the default argument.
    """

    def test_int(self):
        for _type in (Integer, BigInt, SmallInt):
            _type(default=0)
            _type(default=None, null=True)
            with self.assertRaises(ValueError):
                _type(default="hello world")  # type: ignore

    def test_text(self):
        for _type in (Text, Varchar):
            _type(default="")
            _type(default=None, null=True)
            with self.assertRaises(ValueError):
                _type(default=123)  # type: ignore

    def test_real(self):
        Real(default=0.0)
        Real(default=None, null=True)
        Real(default=InfinityFloat(), null=True)
        Real(default=NegativeInfinityFloat(), null=True)
        with self.assertRaises(ValueError):
            Real(default="hello world")  # type: ignore

    def test_double_precision(self):
        DoublePrecision(default=0.0)
        DoublePrecision(default=None, null=True)
        with self.assertRaises(ValueError):
            DoublePrecision(default="hello world")  # type: ignore

    def test_numeric(self):
        Numeric(default=decimal.Decimal(1.0))
        Numeric(default=None, null=True)
        Numeric(default=InfinityDecimal())
        Numeric(default=NegativeInfinityDecimal())
        with self.assertRaises(ValueError):
            Numeric(default="hello world")  # type: ignore

    def test_uuid(self):
        UUID(default=None, null=True)
        UUID(default=UUID4())
        UUID(default=uuid.uuid4())
        UUID(default=get_custom_default(UUID4))
        with self.assertRaises(ValueError):
            UUID(default="hello world")

    def test_time(self):
        Time(default=None, null=True)
        Time(default=TimeNow())
        Time(default=datetime.datetime.now().time())
        Time(default=get_custom_default(TimeNow))
        with self.assertRaises(ValueError):
            Time(default="hello world")  # type: ignore

    def test_date(self):
        Date(default=None, null=True)
        Date(default=DateNow())
        Date(default=datetime.datetime.now().date())
        Date(default=get_custom_default(DateNow))
        with self.assertRaises(ValueError):
            Date(default="hello world")  # type: ignore

    def test_timestamp(self):
        Timestamp(default=None, null=True)
        Timestamp(default=TimestampNow())
        Timestamp(default=datetime.datetime.now())
        Timestamp(default=get_custom_default(TimestampNow))
        with self.assertRaises(ValueError):
            Timestamp(default="hello world")  # type: ignore

    def test_foreignkey(self):
        class MyTable(Table):
            pass

        ForeignKey(references=MyTable, default=None, null=True)
        ForeignKey(references=MyTable, default=1)
        with self.assertRaises(ValueError):
            ForeignKey(references=MyTable, default="hello world")


class TestDatetime(TestCase):

    def test_datetime(self):
        """
        Make sure we can create a `TimestampCustom` / `TimestamptzCustom` from
        a datetime, and then convert it back into the same datetime again.

        https://github.com/piccolo-orm/piccolo/issues/1169

        """
        datetime_obj = datetime.datetime(
            year=2025,
            month=1,
            day=30,
            hour=12,
            minute=10,
            second=15,
            microsecond=100,
        )

        self.assertEqual(
            TimestampCustom.from_datetime(datetime_obj).datetime,
            datetime_obj,
        )

        datetime_obj = datetime_obj.astimezone(tz=datetime.timezone.utc)
        self.assertEqual(
            TimestamptzCustom.from_datetime(datetime_obj).datetime,
            datetime_obj,
        )


class TestDate(TestCase):

    def test_date(self):
        """
        Make sure we can create a `DateCustom` from a date, and then convert it
        back into the same date again.
        """
        date_obj = datetime.date(year=2025, month=3, day=30)

        self.assertEqual(DateCustom.from_date(date_obj).date, date_obj)

        column = Date(default=date_obj)
        self.assertEqual(column.default.python(), date_obj)
        self.assertEqual(column.default.postgres, "'2025-03-30'")
