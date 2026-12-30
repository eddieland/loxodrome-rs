"""Compare the compiled uses and words of two rules."""

from __future__ import annotations

from dataclasses import dataclass

from loxodrome.rules.find.uses import Use
from loxodrome.rules.find.words import Corpus


@dataclass(frozen=True)
class Similarity:
    """Weighted overlap, with the strongest evidence in each dimension."""

    use_score: float
    word_score: float
    uses: list[str]
    words: list[str]

    def score(self) -> float:
        """A shared operation is a stronger clue than a repeated phrase."""
        return round(0.6 * self.use_score + 0.4 * self.word_score, 5)

    def reason(self) -> str:
        """Name what was shared even when just one dimension matched."""
        parts = []
        if self.uses:
            parts.append("both use " + ", ".join(self.uses[:3]))
        if self.words:
            parts.append("both say " + ", ".join(self.words[:3]))
        return " / ".join(parts)


def compare(corpus: Corpus, a: list[Use], b: list[Use], other: str) -> Similarity:
    """Compare to a separate draft, even if an existing rule has the same id."""
    use_score, uses = _overlap(_features(a), _features(b))
    word_score, words = _overlap(corpus.vector(""), corpus.vector(other))
    return Similarity(use_score, word_score, uses, [corpus.spelling(other, w) for w in words])


def _features(facts: list[Use]) -> dict[str, float]:
    result: dict[str, float] = {}
    for u in facts:
        if u.type in {"field", "link"}:
            if u.direction == "reverse" and u.path[-1] != u.name.partition(".")[2]:
                continue  # backing column of the reverse link
            result[u.name] = 0.5 if u.via == "drawing or pin" else 3
        elif u.type == "search":
            result[f"{u.name}({u.target})"] = 3
        elif u.type in {"judge", "height", "measure", "text", "limit", "report"}:
            result[u.type + " " + u.name] = 2 if u.type in {"measure", "text", "judge", "height"} else 1
    return result


def _overlap(a: dict[str, float], b: dict[str, float]) -> tuple[float, list[str]]:
    # Weighted Jaccard. One rule asking ten more questions is a weaker match.
    common = sorted(a.keys() & b.keys(), key=lambda k: (-min(a[k], b[k]), k))
    shared = sum(min(a[k], b[k]) for k in common)
    total = sum(max(a.get(k, 0), b.get(k, 0)) for k in sorted(a.keys() | b.keys()))
    return round(shared / total, 5) if total else 0.0, common
