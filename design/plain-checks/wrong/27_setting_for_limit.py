# `setting(…)` for a limit, or `limit(…)` for a setting
# line 9: crowded_at is a limit, so write limit(…)
# seen by mypy: yes
from tests.park.kinds import Post
from words import Below, Result, check, rule, setting


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = setting(2, why="They climb on both at once")) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return check(count < crowded_at)
