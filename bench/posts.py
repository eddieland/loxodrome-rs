"""The map of Experiment 1 on the branch design/next-compiler: one slide beside each post.

python bench/posts.py 10000 > posts.json
"""

import json
import sys

COLUMNS = 400
APART = 100_000
NORTH = [15_000, 10_000, 17_800, 18_500, 15_800, 16_800, 17_000, 7_000, 21_000, 16_000]


def draw(count: int) -> dict[str, object]:
    """One slide beside each post, and every tenth names the post it stands at."""
    posts, slides = [], []
    for at in range(count):
        east, north = at % COLUMNS * APART, at // COLUMNS * APART
        beside = north + NORTH[at % len(NORTH)]
        # Those that name their own post are the ones that need no room.
        carried = at if at % 10 == 7 else (at + 1) % count
        posts.append({"id": f"P{at}", "geometry": [east, north]})
        slides.append(
            {"id": f"S{at}", "geometry": [[east - 9_000, beside], [east + 9_000, beside]], "posts": [f"P{carried}"]}
        )
    return {"crs": "OGC:CRS84", "net": [], "post": posts, "slide": slides}


if __name__ == "__main__":
    json.dump(draw(int(sys.argv[1])), sys.stdout, separators=(",", ":"))
