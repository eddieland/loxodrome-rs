# `exact` or `round_to` on a count or a setting
# line 9: crowded_at: only a limit on a quantity takes exact or round_to
# seen by mypy: yes
from tests.park.kinds import Post
from words import Below, Result, check, limit, rule


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = limit(2, exact=True, why="They climb on both at once")) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return check(count < crowded_at)
