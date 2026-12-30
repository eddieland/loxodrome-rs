# `Done()` without `emit`
# line 19: Done() says that answers were sent with emit(…), and none were
# seen by mypy: no
from tests.park.kinds import Post
from words import Below, Done, Result, limit, rule


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = limit(2, why="They climb on both at once")) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return Done()
