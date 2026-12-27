"""Run the invented park once. Reuse the same directory each night."""

import sys
import time
from pathlib import Path

from example.nightly.run import night
from example.nightly.source import seed

if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    survey = folder / "park.sqlite"
    if not survey.exists():
        seed(survey)
    print(night(survey, folder, int(time.time())))
