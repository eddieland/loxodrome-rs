"""The engine, which is a part of the one native module of this package. `core.pyi` says what it has."""

import sys

from loxodrome import _loxodrome_rs

sys.modules[__name__] = _loxodrome_rs.rules
