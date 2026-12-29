# The salmon and the bear

The command is `lox`, so the mark is a salmon. It leaps over water cut like the contour lines of a map. Studies describe how salmon find their way with a kind of map in the Earth's magnetic field ([Putman and others, 2014](https://tethys.pnnl.gov/publications/inherited-magnetic-map-guides-ocean-navigation-juvenile-pacific-salmon), [Scanlan and others, 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC6205487)).

| File | For |
| --- | --- |
| [`logo.svg`](logo.svg), [`logo-dark.svg`](logo-dark.svg) | The README and the wiki, on a light and a dark ground |
| [`icon.svg`](icon.svg), [`icon-dark.svg`](icon-dark.svg) | Reports, tabs and avatars, down to 16 px |

At a small size the whole salmon is lost, so the small mark shows it in the mouth of a bear.

Two inks: navy `#02243d` and red `#ee3b20`. The white is the ground showing through. On dark the navy of the large logo turns cream `#f7f1e6`. The small mark keeps its navy there and stands on a cream ground with a thin rim. In a report the red stays inside the icon, since red means an error there. Leave the words of the tool alone: no fish and no bear in messages or names.

The pictures were made with an image generator from a description, then traced into two flat layers.

## The posts

Run the [post example](../../README.md#run-it) through the command that writes
`run.json`. From that project, run [posts.py](posts.py) with Python 3.12.
It reads both positions from the finding and looks up the post with the gap
in the survey. The drawing shows a strip along the equator. The shaded area
ends at the eastern edge of `covers.shell`. The dashed circle shows C’s
one-metre search. Both SVGs are written beside the script.

## The trees

Use the [Python exercise](../../loxodrome/README.md#rules-on-a-map-of-your-own)
and save the JSON output of its judge command as `run.json`.
From that project, run [trees.py](trees.py) with Python 3.12. It reads
the map and report, checks the pin, gap and passing key, and writes both SVGs
beside the script. The horizontal scale is 50 nanodegrees per drawing unit.
