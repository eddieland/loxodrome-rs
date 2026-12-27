# A salmon for lox

Open [the comparison sheet](index.html) offline to see the three proposals in use and [all twelve sketches](sketches.svg) at 200 and 16 px.

| Mark | What holds up |
| --- | --- |
| [<img src="wake/avatar.png" width="60" alt="Wake">](wake/) | **Wake** draws the course out of the salmon’s tail. It shows the spiral most clearly, though in a tab the coil takes over and recalls Debian’s swirl. |
| [<img src="bend/avatar.png" width="60" alt="Bend">](bend/) | **Bend** curves the fish around the pole with its lateral line tracing the course. The hooked jaw and spots stand out in one ink, though the circular silhouette recalls Firefox. |
| [<img src="scout/avatar.png" width="60" alt="Scout">](scout/) | **Scout** turns the course into a gill behind one small smile. Its rising profile may remind people of the Glitch fish. |

**I’d pick Scout.** The forked tail and raised jaw still read as a fish at 16 px. Its weakness is that the gill can look ornamental and the spots that say salmon disappear.

**What I dropped.** The pin, needle and check looked like map symbols or verdicts. The letters lost the fish, the school and tail loops tangled, and the dotted course vanished.

## Proposed README line

> Salmon can use Earth’s magnetic field as a map to find their way, so we chose one for `lox`, the command that checks maps.

Putman et al., *Current Biology* (2014) and Scanlan et al., *PNAS* (2018) are **both unchecked**. The spiral illustrates the name, without implying salmon follow a constant bearing.

## Artwork

Run `python3 docs/brand/course.py` to print the projected courses. Each folder includes light, dark, 16 px, 32 px and one-ink SVGs plus a 512 px avatar.

Use `report.svg` inline at 20 px, its encoding in `report.uri` for the favicon and `report-print.svg` on paper. Adoption needs a title icon width override and `img-src data:`. These icons use shell and deep sea because salmon is too close to the dark theme’s error red.
