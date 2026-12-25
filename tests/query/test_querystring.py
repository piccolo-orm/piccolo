from datetime import time
from unittest import TestCase

from piccolo.querystring import QueryString


# TODO - add more extensive tests (increased nesting and argument count).
class TestQueryString(TestCase):

    qs = QueryString(
        "SELECT id FROM band {}", QueryString("WHERE name = {}", "Pythonistas")
    )

    def test_compile_string(self):
        compiled_string, args = self.qs.compile_string()

        self.assertEqual(
            compiled_string, "SELECT id FROM band WHERE name = $1"
        )

        self.assertEqual(args, ["Pythonistas"])

    def test_string(self):
        string = self.qs.__str__()
        self.assertEqual(
            string, "SELECT id FROM band WHERE name = 'Pythonistas'"
        )

    def test_querystring_with_no_args(self):
        qs = QueryString("SELECT name FROM band")
        self.assertEqual(qs.compile_string(), ("SELECT name FROM band", []))

    def test_string_escapes_quotes(self):
        """
        ``Check`` constraints use ``__str__``, so the output must be valid SQL.
        """
        qs = QueryString("SELECT id FROM band WHERE genre = {}", "rock'n'roll")
        self.assertEqual(
            qs.__str__(), "SELECT id FROM band WHERE genre = 'rock''n''roll'"
        )

    def test_string_time(self):
        qs = QueryString("SELECT id FROM shop WHERE opens >= {}", time(9, 0))
        self.assertEqual(
            qs.__str__(), "SELECT id FROM shop WHERE opens >= '09:00:00'"
        )


class TestQueryStringOperators(TestCase):
    """
    Make sure basic operations can be used on ``QueryString``.
    """

    def test_add(self):
        query = QueryString("SELECT price") + 1
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price + $1", [1]),
        )

    def test_multiply(self):
        query = QueryString("SELECT price") * 2
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price * $1", [2]),
        )

    def test_divide(self):
        query = QueryString("SELECT price") / 1
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price / $1", [1]),
        )

    def test_power(self):
        query = QueryString("SELECT price") ** 2
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price ^ $1", [2]),
        )

    def test_subtract(self):
        query = QueryString("SELECT price") - 1
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price - $1", [1]),
        )

    def test_modulus(self):
        query = QueryString("SELECT price") % 1
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price % $1", [1]),
        )

    def test_nested_operations(self):
        """
        Make sure the order of operations is the same as in Python.
        """
        a, b = QueryString("a"), QueryString("b")

        for query, expected in (
            ((a + 1) * 2, ("(a + $1) * $2", [1, 2])),
            ((a - 1) / 2, ("(a - $1) / $2", [1, 2])),
            ((a + 1) % 2, ("(a + $1) % $2", [1, 2])),
            ((a * 2) ** 3, ("(a * $1) ^ $2", [2, 3])),
            (a - (b - 1), ("a - (b - $1)", [1])),
            (a / (b * 2), ("a / (b * $1)", [2])),
            (((a + 1) * 2) - 3, ("((a + $1) * $2) - $3", [1, 2, 3])),
            # Brackets aren't required here:
            (a + b, ("a + b", [])),
            ((a + 1) > 2, ("a + $1 > $2", [1, 2])),
        ):
            with self.subTest(expected=expected[0]):
                self.assertEqual(query.compile_string(), expected)

    def test_like(self):
        query = QueryString("strip(name)").like("Python%")
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("strip(name) LIKE $1", ["Python%"]),
        )

    def test_ilike(self):
        query = QueryString("strip(name)").ilike("Python%")
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("strip(name) ILIKE $1", ["Python%"]),
        )

    def test_greater_than(self):
        query = QueryString("SELECT price") > 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price > $1", [10]),
        )

    def test_greater_equal_than(self):
        query = QueryString("SELECT price") >= 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price >= $1", [10]),
        )

    def test_less_than(self):
        query = QueryString("SELECT price") < 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price < $1", [10]),
        )

    def test_less_equal_than(self):
        query = QueryString("SELECT price") <= 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price <= $1", [10]),
        )

    def test_equals(self):
        query = QueryString("SELECT price") == 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price = $1", [10]),
        )

    def test_not_equals(self):
        query = QueryString("SELECT price") != 10
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price != $1", [10]),
        )

    def test_expression_comparisons(self):
        expression = QueryString("NULLIF(name, {})", "")
        for engine_type, first, second in (
            ("sqlite", "?", "?"),
            ("postgres", "$1", "$2"),
            ("cockroach", "$1", "$2"),
        ):
            sql = f"NULLIF(name, {first})"
            comparisons = (
                ("ne(None)", expression.ne(None), f"{sql} IS NOT NULL", [""]),
                (
                    "!= None",
                    expression != None,  # noqa: E711
                    f"{sql} IS NOT NULL",
                    [""],
                ),
                ("eq(None)", expression.eq(None), f"{sql} IS NULL", [""]),
                (
                    'ne("a")',
                    expression.ne("a"),
                    f"{sql} != {second}",
                    ["", "a"],
                ),
            )
            for comparison, query, expected_sql, parameters in comparisons:
                with self.subTest(engine=engine_type, comparison=comparison):
                    self.assertEqual(
                        query.compile_string(engine_type),
                        (expected_sql, parameters),
                    )

    def test_is_in(self):
        query = QueryString("SELECT price").is_in([10, 20, 30])
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price IN $1", [[10, 20, 30]]),
        )

    def test_not_in(self):
        query = QueryString("SELECT price").not_in([10, 20, 30])
        self.assertIsInstance(query, QueryString)
        self.assertEqual(
            query.compile_string(),
            ("SELECT price NOT IN $1", [[10, 20, 30]]),
        )
