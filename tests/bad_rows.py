"""Run the same raw maps as the page and the command."""

import json
import sys
from pathlib import Path

from loxodrome.rules.load import Use

from example.judge import judge

if __name__ == "__main__":
    rule = "net_tested" if "--net" in sys.argv else "post_near"
    park = Use(Path("tests/park"), only=Path(f"tests/park/rules/{rule}.py"))
    if "--repeat" in sys.argv:
        park.rules *= 2
    print(json.dumps([judge(park, text) for text in json.load(sys.stdin)]))
