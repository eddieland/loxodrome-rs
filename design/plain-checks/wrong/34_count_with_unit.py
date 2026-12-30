# a count with a unit
# line 11: crowded_at is a count, so mm(2) does not fit. Write a bare number
# seen by mypy: yes
from loxodrome.rules import mm

from tests.park.kinds import Post
from words import Below, Result, check, limit, rule


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = limit(mm(2), why="They climb on both at once")) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return check(count < crowded_at)
