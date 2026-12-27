"""Run the same raw maps as the page and the command."""

import json
import sys
from pathlib import Path

from loxodrome.rules.load import Use

from example.judge import judge

if __name__ == "__main__":
    park = Use(Path("tests/park"), only=Path("tests/park/rules/post_near.py"))
    if "--repeat" in sys.argv:
        park.rules *= 2
    print(json.dumps([judge(park, text) for text in json.load(sys.stdin)]))
