from typing import Any
from unittest import TestCase
from unittest.mock import patch

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.quantities import Length, mm
from loxodrome.rules.rule import AtMost, Input, _numbers, also


class TestLimitHint(TestCase):
    def test_readings(self) -> None:
        def reject(key: str, value: Any, message: str = "Declare it in numbers") -> None:
            with self.assertRaises(SchemaError) as caught:
                also(key, value)
            self.assertEqual(str(caught.exception), f"no number named {key!r}. {message}")

        gap = AtMost("max_gap_mm", Length)
        token = _numbers.set((AtMost("pears"), gap))
        try:
            with patch.object(core, "rule_also", return_value=0) as send:
                for bad in (False, True, None, 2.5, "2"):
                    reject("pers", bad)
                for number in ("nan", "inf", "-inf"):
                    with self.assertRaisesRegex(OverflowError, "below 2\\^53"):
                        Length.of_base(float(number))
                    # Simulate a broken reading from outside the constructors.
                    bad_gap = mm(0)
                    bad_gap._base = float(number)
                    reject("max_gpa_mm", bad_gap)
                reject("pers", 0, "Did you mean 'pears'?")
                reject("max_gpa_mm", mm(3), "Did you mean 'max_gap_mm'?")
                reject("pers", mm(3))
                reject("far_away", 2)
                with self.assertRaisesRegex(SchemaError, "^Supply a whole number for the additional reading pears$"):
                    also("pears", False)
                with self.assertRaisesRegex(
                    SchemaError, "^Supply a finite number for the additional reading max_gap_mm$"
                ):
                    bad_gap = mm(0)
                    bad_gap._base = float("nan")
                    also("max_gap_mm", bad_gap)
                _numbers.set((gap, AtMost("max_gas_mm", Length), Input("pears")))
                reject("max_gaa_mm", mm(3))
                reject("pers", 2)
                _numbers.set((AtMost("p" * 101),))
                reject("p" * 100 + "s", 1)
                _numbers.set((gap, AtMost("max_gas_mm", Length), Input("pears")))
                send.assert_not_called()
                also("max_gap_mm", mm(3))
                send.assert_called_once_with(0, 3000.0)
        finally:
            _numbers.reset(token)
