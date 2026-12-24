import decimal
from typing import Any, Optional, Union, cast, get_args, get_origin
from unittest import TestCase

import pydantic
import pydantic_core
import pytest
from pydantic import ValidationError

from piccolo.columns import (
    JSON,
    JSONB,
    UUID,
    Array,
    Email,
    Integer,
    Numeric,
    Secret,
    Text,
    Time,
    Timestamp,
    Timestamptz,
    Varchar,
)
from piccolo.columns.column_types import ForeignKey
from piccolo.table import Table
from piccolo.utils.pydantic import create_pydantic_model


def nested_model(annotation: Any) -> type[pydantic.BaseModel]:
    """
    Nullable foreign keys are annotated as ``Optional[<model>]``, so unwrap
    the annotation to get the nested model.
    """
    if get_origin(annotation) is Union:
        annotation = next(
            i for i in get_args(annotation) if i is not type(None)
        )
    return cast(type[pydantic.BaseModel], annotation)


class TestVarcharColumn(TestCase):
    def test_varchar_length(self):
        class Manager(Table):
            name = Varchar(length=10)

        pydantic_model = create_pydantic_model(table=Manager)

        with self.assertRaises(ValidationError):
            pydantic_model(name="This is a really long name")

        pydantic_model(name="short name")


class TestEmailColumn(TestCase):
    def test_email(self):
        class Manager(Table):
            email = Email()

        pydantic_model = create_pydantic_model(table=Manager)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["email"]["anyOf"][
                0
            ]["format"],
            "email",
        )

        with self.assertRaises(ValidationError):
            pydantic_model(email="not a valid email")

        # Shouldn't raise an exception:
        pydantic_model(email="test@gmail.com")


class TestNumericColumn(TestCase):
    """
    Numeric and Decimal are the same - so we'll just test Numeric.
    """

    def test_numeric_digits(self):
        class Band(Table):
            royalties = Numeric(digits=(5, 1))

        pydantic_model = create_pydantic_model(table=Band)

        with self.assertRaises(ValidationError):
            # This should fail as there are too much numbers after the decimal
            # point
            pydantic_model(royalties=decimal.Decimal("1.11"))

        with self.assertRaises(ValidationError):
            # This should fail as there are too much numbers in total
            pydantic_model(royalties=decimal.Decimal("11111.1"))

        pydantic_model(royalties=decimal.Decimal("1.0"))

    def test_numeric_without_digits(self):
        class Band(Table):
            royalties = Numeric()

        try:
            create_pydantic_model(table=Band)
        except TypeError:
            self.fail(
                "Creating numeric field without"
                " digits failed in pydantic model."
            )
        else:
            self.assertTrue(True)


class TestSecretColumn(TestCase):
    def test_secret_param(self):
        class TopSecret(Table):
            confidential = Secret()

        pydantic_model = create_pydantic_model(table=TopSecret)
        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["confidential"][
                "extra"
            ]["secret"],
            True,
        )


class TestArrayColumn(TestCase):
    def test_array_param(self):
        class Band(Table):
            members = Array(base_column=Varchar(length=16))

        pydantic_model = create_pydantic_model(table=Band)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["members"][
                "anyOf"
            ][0]["items"]["type"],
            "string",
        )

    def test_multidimensional_array(self):
        """
        Make sure that multidimensional arrays have the correct type.
        """

        class Band(Table):
            members = Array(Array(Varchar(length=255)), required=True)

        pydantic_model = create_pydantic_model(table=Band)

        self.assertEqual(
            pydantic_model.model_fields["members"].annotation,
            list[list[pydantic.constr(max_length=255)]],
        )

        # Should not raise a validation error:
        pydantic_model(
            members=[
                ["Alice", "Bob", "Francis"],
                ["Alan", "Georgia", "Sue"],
            ]
        )

        with self.assertRaises(ValueError):
            pydantic_model(members=["Bob"])


class TestForeignKeyColumn(TestCase):
    def test_target_column(self):
        """
        Make sure the `target_column` is correctly set in the Pydantic schema
        for `ForeignKey` columns.
        """

        class Manager(Table):
            name = Varchar(unique=True)

        class BandA(Table):
            manager = ForeignKey(Manager, target_column=Manager.name)

        class BandB(Table):
            manager = ForeignKey(Manager, target_column="name")

        class BandC(Table):
            manager = ForeignKey(Manager)

        self.assertEqual(
            create_pydantic_model(table=BandA).model_json_schema()[
                "properties"
            ]["manager"]["extra"]["foreign_key"]["target_column"],
            "name",
        )

        self.assertEqual(
            create_pydantic_model(table=BandB).model_json_schema()[
                "properties"
            ]["manager"]["extra"]["foreign_key"]["target_column"],
            "name",
        )

        self.assertEqual(
            create_pydantic_model(table=BandC).model_json_schema()[
                "properties"
            ]["manager"]["extra"]["foreign_key"]["target_column"],
            "id",
        )


class TestTextColumn(TestCase):
    def test_text_widget(self):
        """
        Make sure that we indicate that `Text` columns require a special widget
        in Piccolo Admin.
        """

        class Band(Table):
            bio = Text()

        pydantic_model = create_pydantic_model(table=Band)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["bio"]["extra"][
                "widget"
            ],
            "text-area",
        )


class TestTimeColumn(TestCase):
    def test_time_format(self):
        class Concert(Table):
            start_time = Time()

        pydantic_model = create_pydantic_model(table=Concert)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["start_time"][
                "anyOf"
            ][0]["format"],
            "time",
        )


class TestTimestamptzColumn(TestCase):
    def test_timestamptz_widget(self):
        """
        Make sure that we indicate that `Timestamptz` columns require a special
        widget in Piccolo Admin.
        """

        class Concert(Table):
            starts_on_1 = Timestamptz()
            starts_on_2 = Timestamp()

        pydantic_model = create_pydantic_model(table=Concert)

        properties = pydantic_model.model_json_schema()["properties"]

        self.assertEqual(
            properties["starts_on_1"]["extra"]["widget"],
            "timestamptz",
        )

        self.assertIsNone(properties["starts_on_2"]["extra"].get("widget"))


class TestUUIDColumn(TestCase):
    class Ticket(Table):
        code = UUID()

    def setUp(self):
        self.Ticket.create_table().run_sync()

    def tearDown(self):
        self.Ticket.alter().drop_table().run_sync()

    def test_uuid_format(self):
        class Ticket(Table):
            code = UUID()

        pydantic_model = create_pydantic_model(table=Ticket)

        ticket = Ticket()
        ticket.save().run_sync()

        # We'll also fetch it from the DB in case the database adapter's UUID
        # is used.
        ticket_from_db = Ticket.objects().first().run_sync()
        assert ticket_from_db is not None

        for ticket_ in (ticket, ticket_from_db):
            json = pydantic_model(**ticket_.to_dict()).model_dump_json()
            self.assertEqual(json, '{"code":"' + str(ticket_.code) + '"}')

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["code"]["anyOf"][
                0
            ]["format"],
            "uuid",
        )


class TestColumnHelpText(TestCase):
    """
    Make sure that columns with `help_text` attribute defined have the
    relevant text appear in the schema.
    """

    def test_column_help_text_present(self):
        help_text = "In millions of US dollars."

        class Band(Table):
            royalties = Numeric(digits=(5, 1), help_text=help_text)

        pydantic_model = create_pydantic_model(table=Band)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["royalties"][
                "extra"
            ]["help_text"],
            help_text,
        )


class TestTableHelpText(TestCase):
    """
    Make sure that tables with `help_text` attribute defined have the
    relevant text appear in the schema.
    """

    def test_table_help_text_present(self):
        help_text = "Bands playing concerts."

        class Band(Table, help_text=help_text):
            name = Varchar()

        pydantic_model = create_pydantic_model(table=Band)

        self.assertEqual(
            pydantic_model.model_json_schema()["extra"]["help_text"],
            help_text,
        )


class TestUniqueColumn(TestCase):
    def test_unique_column_true(self):
        class Manager(Table):
            name = Varchar(unique=True)

        pydantic_model = create_pydantic_model(table=Manager)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["name"]["extra"][
                "unique"
            ],
            True,
        )

    def test_unique_column_false(self):
        class Manager(Table):
            name = Varchar()

        pydantic_model = create_pydantic_model(table=Manager)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["name"]["extra"][
                "unique"
            ],
            False,
        )


class TestJSONColumn(TestCase):
    def test_default(self):
        class Studio(Table):
            facilities = JSON()
            facilities_b = JSONB()

        pydantic_model = create_pydantic_model(table=Studio)

        json_string = '{"guitar_amps": 6}'

        model_instance = pydantic_model(
            facilities=json_string, facilities_b=json_string
        )
        self.assertEqual(
            model_instance.facilities,
            json_string,
        )
        self.assertEqual(
            model_instance.facilities_b,
            json_string,
        )

    def test_deserialize_json(self):
        class Studio(Table):
            facilities = JSON()
            facilities_b = JSONB()

        pydantic_model = create_pydantic_model(
            table=Studio, deserialize_json=True
        )

        json_string = '{"guitar_amps": 6}'
        output = {"guitar_amps": 6}

        model_instance = pydantic_model(
            facilities=json_string, facilities_b=json_string
        )
        self.assertEqual(
            model_instance.facilities,
            output,
        )
        self.assertEqual(
            model_instance.facilities_b,
            output,
        )

    def test_validation(self):
        class Studio(Table):
            facilities = JSON()
            facilities_b = JSONB()

        for deserialize_json in (True, False):
            pydantic_model = create_pydantic_model(
                table=Studio, deserialize_json=deserialize_json
            )

            json_string = "error"

            with self.assertRaises(pydantic.ValidationError):
                pydantic_model(
                    facilities=json_string, facilities_b=json_string
                )

    def test_json_widget(self):
        """
        Make sure that we indicate that `JSON` / `JSONB` columns require a
        special widget in Piccolo Admin.
        """

        class Studio(Table):
            facilities = JSON()

        pydantic_model = create_pydantic_model(table=Studio)

        self.assertEqual(
            pydantic_model.model_json_schema()["properties"]["facilities"][
                "extra"
            ]["widget"],
            "json",
        )

    def test_null_value(self):
        class Studio(Table):
            facilities = JSON(null=True)
            facilities_b = JSONB(null=True)

        pydantic_model = create_pydantic_model(table=Studio)
        movie = pydantic_model(facilities=None, facilities_b=None)

        self.assertIsNone(movie.facilities)
        self.assertIsNone(movie.facilities_b)


class TestExcludeColumns(TestCase):
    def test_all(self):
        class Band(Table):
            name = Varchar()
            bio = Text()

        pydantic_model = create_pydantic_model(Band, exclude_columns=())

        properties = pydantic_model.model_json_schema()["properties"]
        self.assertIsInstance(properties["name"], dict)
        self.assertIsInstance(properties["bio"], dict)

    def test_exclude(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        pydantic_model = create_pydantic_model(
            Band,
            exclude_columns=(Band.name,),
        )

        properties = pydantic_model.model_json_schema()["properties"]
        self.assertIsInstance(properties.get("album"), dict)
        self.assertIsNone(properties.get("dict"))

    def test_exclude_all_manually(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        pydantic_model = create_pydantic_model(
            Band,
            exclude_columns=(Band.name, Band.album),
        )

        self.assertEqual(pydantic_model.model_json_schema()["properties"], {})

    def test_exclude_all_meta(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        pydantic_model = create_pydantic_model(
            Band,
            exclude_columns=tuple(Band._meta.columns),
        )

        self.assertEqual(pydantic_model.model_json_schema()["properties"], {})

    def test_invalid_column_str(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        with self.assertRaises(ValueError):
            create_pydantic_model(
                Band,
                exclude_columns=("album",),
            )

    def test_invalid_column_different_table(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        class Band2(Table):
            photo = Varchar()

        with self.assertRaises(ValueError):
            create_pydantic_model(Band, exclude_columns=(Band2.photo,))

    def test_invalid_column_different_table_same_type(self):
        class Band(Table):
            name = Varchar()
            album = Varchar()

        class Band2(Table):
            name = Varchar()

        with self.assertRaises(ValueError):
            create_pydantic_model(Band, exclude_columns=(Band2.name,))

    def test_exclude_nested(self):
        class Manager(Table):
            name = Varchar()
            phone_number = Integer()

        class Band(Table):
            name = Varchar()
            manager = ForeignKey(Manager)
            popularity = Integer()

        pydantic_model = create_pydantic_model(
            table=Band,
            exclude_columns=(
                Band.popularity,
                Band.manager.phone_number,
            ),
            nested=(Band.manager,),
        )

        model_instance = pydantic_model(
            name="Pythonistas", manager={"name": "Guido"}
        )
        self.assertEqual(
            model_instance.model_dump(),
            {"name": "Pythonistas", "manager": {"name": "Guido"}},
        )


class TestIncludeColumns(TestCase):
    def test_include(self):
        class Band(Table):
            name = Varchar()
            popularity = Integer()

        pydantic_model = create_pydantic_model(
            Band,
            include_columns=(Band.name,),
        )

        properties = pydantic_model.model_json_schema()["properties"]
        self.assertIsInstance(properties.get("name"), dict)
        self.assertIsNone(properties.get("popularity"))

    def test_include_exclude_error(self):
        """
        An exception should be raised if both `include_columns` and
        `exclude_columns` are provided.
        """

        class Band(Table):
            name = Varchar()
            popularity = Integer()

        with self.assertRaises(ValueError):
            create_pydantic_model(
                Band,
                exclude_columns=(Band.name,),
                include_columns=(Band.name,),
            )

    def test_nested(self):
        """
        Make sure that columns on related tables work.
        """

        class Manager(Table):
            name = Varchar()
            phone_number = Integer()

        class Band(Table):
            name = Varchar()
            manager = ForeignKey(Manager)
            popularity = Integer()

        pydantic_model = create_pydantic_model(
            table=Band,
            include_columns=(
                Band.name,
                Band.manager.name,
            ),
            nested=(Band.manager,),
        )

        model_instance = pydantic_model(
            name="Pythonistas", manager={"name": "Guido"}
        )
        self.assertEqual(
            model_instance.model_dump(),
            {"name": "Pythonistas", "manager": {"name": "Guido"}},
        )


class TestNestedModel(TestCase):
    def test_true(self):
        """
        Make sure all foreign key columns are converted to nested models, when
        `nested=True`.
        """

        class Country(Table):
            name = Varchar(length=10)

        class Manager(Table):
            name = Varchar(length=10)
            country = ForeignKey(Country)

        class Band(Table):
            name = Varchar(length=10)
            manager = ForeignKey(Manager)

        BandModel = create_pydantic_model(table=Band, nested=True)

        #######################################################################

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in ManagerModel.model_fields.keys()], ["name", "country"]
        )

        #######################################################################

        CountryModel = nested_model(
            ManagerModel.model_fields["country"].annotation
        )
        self.assertTrue(issubclass(CountryModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in CountryModel.model_fields.keys()], ["name"]
        )

    def test_tuple(self):
        """
        Make sure only the specified foreign key columns are converted to
        nested models.
        """

        class Country(Table):
            name = Varchar()

        class Manager(Table):
            name = Varchar()
            country = ForeignKey(Country)

        class Band(Table):
            name = Varchar()
            manager = ForeignKey(Manager)
            assistant_manager = ForeignKey(Manager)

        class Venue(Table):
            name = Varchar()

        class Concert(Table):
            band_1 = ForeignKey(Band)
            band_2 = ForeignKey(Band)
            venue = ForeignKey(Venue)

        #######################################################################
        # Test one level deep

        BandModel = create_pydantic_model(table=Band, nested=(Band.manager,))

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in ManagerModel.model_fields.keys()], ["name", "country"]
        )
        self.assertEqual(ManagerModel.__qualname__, "Band.manager")

        AssistantManagerType = BandModel.model_fields[
            "assistant_manager"
        ].annotation
        self.assertIs(AssistantManagerType, Optional[int])

        #######################################################################
        # Test two levels deep

        BandModel = create_pydantic_model(
            table=Band, nested=(Band.manager._.country,)
        )

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in ManagerModel.model_fields.keys()], ["name", "country"]
        )
        self.assertEqual(ManagerModel.__qualname__, "Band.manager")

        AssistantManagerType = cast(
            type[pydantic.BaseModel],
            BandModel.model_fields["assistant_manager"].annotation,
        )
        self.assertIs(AssistantManagerType, Optional[int])

        CountryModel = nested_model(
            ManagerModel.model_fields["country"].annotation
        )
        self.assertTrue(issubclass(CountryModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in CountryModel.model_fields.keys()], ["name"]
        )
        self.assertEqual(CountryModel.__qualname__, "Band.manager.country")

        #######################################################################
        # Test three levels deep

        ConcertModel = create_pydantic_model(
            Concert, nested=(Concert.band_1._.manager,)
        )

        VenueModel = ConcertModel.model_fields["venue"].annotation
        self.assertIs(VenueModel, Optional[int])

        BandModel = nested_model(
            ConcertModel.model_fields["band_1"].annotation
        )
        self.assertTrue(issubclass(BandModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in BandModel.model_fields.keys()],
            ["name", "manager", "assistant_manager"],
        )
        self.assertEqual(BandModel.__qualname__, "Concert.band_1")

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in ManagerModel.model_fields.keys()],
            ["name", "country"],
        )
        self.assertEqual(ManagerModel.__qualname__, "Concert.band_1.manager")

        AssistantManagerType = BandModel.model_fields[
            "assistant_manager"
        ].annotation
        self.assertIs(AssistantManagerType, Optional[int])

        CountryModel = ManagerModel.model_fields["country"].annotation
        self.assertIs(CountryModel, Optional[int])

        #######################################################################
        # Test with `model_name` arg

        MyConcertModel = create_pydantic_model(
            Concert,
            nested=(Concert.band_1._.manager,),
            model_name="MyConcertModel",
        )

        BandModel = nested_model(
            MyConcertModel.model_fields["band_1"].annotation
        )
        self.assertEqual(BandModel.__qualname__, "MyConcertModel.band_1")

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertEqual(
            ManagerModel.__qualname__, "MyConcertModel.band_1.manager"
        )

    def test_cascaded_args(self) -> None:
        """
        Make sure that arguments passed to ``create_pydantic_model`` are
        cascaded to nested models.
        """

        class Country(Table):
            name = Varchar(length=10)

        class Manager(Table):
            name = Varchar(length=10)
            country = ForeignKey(Country)

        class Band(Table):
            name = Varchar(length=10)
            manager = ForeignKey(Manager)

        BandModel = create_pydantic_model(
            table=Band, nested=True, include_default_columns=True
        )

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in ManagerModel.model_fields.keys()],
            ["id", "name", "country"],
        )

        CountryModel = nested_model(
            ManagerModel.model_fields["country"].annotation
        )
        self.assertTrue(issubclass(CountryModel, pydantic.BaseModel))
        self.assertEqual(
            [i for i in CountryModel.model_fields.keys()], ["id", "name"]
        )


class TestRecursionDepth(TestCase):
    def test_max(self):
        class Country(Table):
            name = Varchar()

        class Manager(Table):
            name = Varchar()
            country = ForeignKey(Country)

        class Band(Table):
            name = Varchar()
            manager = ForeignKey(Manager)
            assistant_manager = ForeignKey(Manager)

        class Venue(Table):
            name = Varchar()

        class Concert(Table):
            band = ForeignKey(Band)
            venue = ForeignKey(Venue)

        ConcertModel = create_pydantic_model(
            table=Concert, nested=True, max_recursion_depth=2
        )

        VenueModel = nested_model(
            ConcertModel.model_fields["venue"].annotation
        )
        self.assertTrue(issubclass(VenueModel, pydantic.BaseModel))

        BandModel = nested_model(ConcertModel.model_fields["band"].annotation)
        self.assertTrue(issubclass(BandModel, pydantic.BaseModel))

        ManagerModel = nested_model(
            BandModel.model_fields["manager"].annotation
        )
        self.assertTrue(issubclass(ManagerModel, pydantic.BaseModel))

        # We should have hit the recursion depth:
        CountryModel = ManagerModel.model_fields["country"].annotation
        self.assertIs(CountryModel, Optional[int])


class TestDBColumnName(TestCase):
    def test_db_column_name(self):
        """
        Make sure that the Pydantic model has an alias if ``db_column_name``
        is specified for a column.
        """

        class Band(Table):
            name = Varchar(db_column_name="regrettable_column_name")

        BandModel = create_pydantic_model(table=Band)

        model = BandModel(regrettable_column_name="test")

        self.assertEqual(model.name, "test")


class TestJSONSchemaExtra(TestCase):
    def test_json_schema_extra(self):
        """
        Make sure that the ``json_schema_extra`` arguments are reflected in
        Pydantic model's schema.
        """

        class Band(Table):
            name = Varchar()

        model = create_pydantic_model(
            Band, json_schema_extra={"extra": {"visible_columns": ("name",)}}
        )
        self.assertEqual(
            model.model_json_schema()["extra"]["visible_columns"], ("name",)
        )


class TestPydanticExtraFields(TestCase):
    def test_pydantic_extra_fields(self) -> None:
        """
        Make sure that the value of ``extra`` in the config class
        is correctly propagated to the generated model.
        """

        class Band(Table):
            name = Varchar()

        config: pydantic.config.ConfigDict = {"extra": "forbid"}
        model = create_pydantic_model(Band, pydantic_config=config)

        self.assertEqual(model.model_config.get("extra"), "forbid")

    def test_pydantic_invalid_extra_fields(self) -> None:
        """
        Make sure that invalid values for ``extra`` in the config class
        are rejected.
        """

        class Band(Table):
            name = Varchar()

        config: pydantic.config.ConfigDict = {
            "extra": "foobar"  # type: ignore
        }

        with pytest.raises(pydantic_core._pydantic_core.SchemaError):
            create_pydantic_model(Band, pydantic_config=config)


class TestNullableForeignKeyNested(TestCase):
    """
    Make sure nullable foreign keys accept ``None`` when they're converted to
    nested models, and when ``include_readable`` is used.
    """

    def setUp(self):
        class Manager(Table):
            name = Varchar()

        class Band(Table):
            name = Varchar()
            manager = ForeignKey(Manager, null=True)

        self.Band = Band

    def test_nested(self):
        BandModel = create_pydantic_model(self.Band, nested=True)
        model = BandModel(name="Pythonistas", manager=None)
        self.assertIsNone(model.manager)

        schema = BandModel.model_json_schema()["properties"]["manager"]
        self.assertIn({"type": "null"}, schema["anyOf"])

    def test_nested_all_optional(self):
        BandModel = create_pydantic_model(
            self.Band, nested=True, all_optional=True
        )
        model = BandModel.model_validate_json('{"manager": null}')
        self.assertIsNone(model.manager)

    def test_include_readable(self):
        BandModel = create_pydantic_model(self.Band, include_readable=True)
        model = BandModel(
            name="Pythonistas", manager=None, manager_readable=None
        )
        self.assertIsNone(model.manager_readable)
