"""Read the two sides of a shadow comparison."""

from __future__ import annotations

import json
from collections.abc import Iterator

from .compare import Record


def lines(result: Record, status: int) -> Iterator[str]:
    """Show missing evidence even when neither rule produced a key."""
    yield f"Shadow exit {status} · Map {result['map_digest']} · Only the active judgement counts."
    if result["incomplete"]:
        yield "Comparison incomplete. Check the evidence below."
    for role in ("active", "candidate"):
        report = result[role]
        yield (
            f"{role} · judge exit {report['cli']['exit']} · findings {len(report['findings'])}"
            f" · gaps {len(report['gaps'])} · stopped {len(report['stopped'])}"
        )
        yield from notices(role, report)
        if "review" in result:
            yield from review_lines(role, result["review"][role])
    for row in result["changes"]:
        trial = "trial " if row["trial"] else ""
        before, after = labels(row)
        yield f"{trial}{row['change']}  {row['key']}  {before} → {after}"


def notices(role: str, report: Record) -> Iterator[str]:
    """Identify refusals and incomplete coverage even without keyed results."""
    for label, part in ((role, report), (role + " trial", report.get("tried", {}))):
        for problem in part.get("problems", []):
            yield f"  {label} refused map · {problem['text']}"
        for stop in part.get("stopped", []):
            yield f"  {label} stopped {stop.get('rule') or stop.get('file')} · {stop['why']}"
        for field in ("missing_tables", "not_in_data", "unmeasured"):
            if part.get(field):
                yield f"  {label} {field} · {json.dumps(part[field], ensure_ascii=False)}"


def review_lines(role: str, review: Record) -> Iterator[str]:
    """Name every occurrence that still counts, even among identical links."""
    yield f"{role} · accepted {len(review['accepted'])} · outstanding {len(review['outstanding'])}"
    for finding in review["outstanding"]:
        yield f"  {role} outstanding  {finding['key']}  {_label(dict(finding, state='finding'))}"
    for unused in review["unused"]:
        yield f"  {role} unused  {unused['key']}  {unused['reading']} × {unused['count']}"


def labels(row: Record) -> tuple[str, str]:
    """Explain a change even when the two readings and limits print alike."""
    before, after = row["active"], row["candidate"]
    left, right = label_for(before), label_for(after)
    if row["change"] == "changed" and left == right:
        a, b = before[0], after[0]
        for name in sorted(a.keys() | b.keys()):
            if a.get(name) != b.get(name):
                left += f" · {name} {json.dumps(a.get(name), ensure_ascii=False)}"
                right += f" · {name} {json.dumps(b.get(name), ensure_ascii=False)}"
    return left, right


def label_for(items: list[Record]) -> str:
    """Keep counts and the literal evidence behind each label."""
    return " / ".join(_label(item) for item in items) or "no record"


def _label(item: Record) -> str:
    state = item["state"]
    count = f" × {item['count']}" if item.get("count", 1) > 1 else ""
    if state in ("pass", "stopped"):
        return state + count
    if state != "finding":
        about = f" ({item['about']})" if "about" in item else ""
        return f"{state} · {item['reason']}{about}{count}"
    where = " · no place" if item.get("no_place") else ""
    if "measured" not in item:
        return f"{item.get('reason') or item.get('detail', state)}{where}{count}"
    limit = item["limit"]
    unit = f" {item['unit']}" if item["unit"] else ""
    bound = f"{item['bound']} bound " if "bound" in item else ""
    upper = f" to {limit['upper']['value']}" if "upper" in limit else ""
    return f"{bound}{item['measured']}{unit} · {limit['name']} {limit['value']}{upper}{unit}{where}{count}"
