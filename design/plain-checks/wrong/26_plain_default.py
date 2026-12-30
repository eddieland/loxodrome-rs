# a default that is no `limit(…)` or `setting(…)`
# line 9: crowded_at: write its default as limit(…), with a reason
# seen by mypy: yes
from tests.park.kinds import Post
from words import Below, Result, check, rule


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = 2) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return check(count < crowded_at)
