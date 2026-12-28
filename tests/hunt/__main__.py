"""Look for a false pass. Build the three hosts with make hunt [long=1]."""

import argparse

from . import check, data, maps, windows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long", action="store_true", help="Run every whole degree and a 4096-point walk")
    long = parser.parse_args().long
    data.check()
    windows.check(long)
    check.projection_cases(long)
    check.cases(long)
    check.long_lines(4096 if long else 64)
    maps.run(long)


if __name__ == "__main__":
    main()
