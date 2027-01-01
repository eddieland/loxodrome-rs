"""Find rules by use or wording, and measurements by what they do."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from shlex import quote

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.expectations import Schema
from loxodrome.rules.files import Files
from loxodrome.rules.find import alike, index, measurements, words
from loxodrome.rules.find.uses import Use, dependencies, inventory
from loxodrome.rules.fuzz.maps import Record

_LIMITS = (
    "Possible uses include computed operands, drawing pins and ambiguous paths. No map or external profile was run."
)


def arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register find with the installed CLI."""
    parser = commands.add_parser(
        "find",
        help=__doc__,
        description=__doc__,
        allow_abbrev=False,
        epilog=(
            "Try direct:Swing.seats, via:Pit.depth, forward:Frame.posts, reverse:Frame.posts, required:Walk.kerb, "
            "judge:Post, report:Slide, measure:sand, search:near, search:Frame, geometry:point, "
            "height, angle, setting:passage_mm or limit:min_room_mm. See docs/find.md."
        ),
    )
    parser.set_defaults(structured=False)
    parser.add_argument(
        "folder", nargs="?", type=Path, metavar="FOLDER", help="trusted rule sources or a compiled build"
    )
    parser.add_argument(
        "terms",
        nargs="*",
        metavar="TERM",
        help="require each use, e.g. Swing, Swing.seats, judge:Swing, required:link, angle, measure:turns "
        "or search:near_drawn. For text fields and choices, use text:contains, text:starts_with or text:ends_with",
    )
    parser.add_argument("--any", nargs="+", default=[], metavar="TERM", help="also require at least one of these uses")
    parser.add_argument("--without", action="append", default=[], metavar="TERM", help="exclude this use (repeatable)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--only", nargs="+", metavar="TERM", help="allow only these map fields, links or kinds")
    group.add_argument(
        "--words",
        metavar="TEXT",
        help='rank rule text and look up measurements like is_drawn, near_drawn, angle_between or "crosses itself"',
    )
    group.add_argument("--measurements", action="store_true", help="list all Python measurements for this schema")
    group.add_argument("--like", type=Path, metavar="RULE", help="five nearest rules by compiled use and words")
    group.add_argument("--unused", action="store_true", help="list kinds, links and fields no rule can use")
    parser.add_argument("--json", action="store_true", help="print structured matches with paths and evidence")


def run(args: argparse.Namespace) -> int:
    """Search the whole build. Empty answers are successful."""
    if not args.folder:
        if not args.like:
            raise SchemaError("give a rule folder or --like RULE")
        parent = args.like.resolve().parent if args.like.is_file() else Path.cwd()
        args.folder = parent.parent if parent.name == "rules" else parent
    if not args.folder.is_dir():
        raise SchemaError(f"give a folder with a schema, got {args.folder}")
    schema = index.schema_at(args.folder)
    query = _Query(schema, args)
    # Keep the 0.1.0 grammar for rules. Only measurement search can
    # read plain positional terms as part of an unquoted question.
    text = args.words or ""
    if text and len(text.split()) == 1:
        for term in args.terms:
            if ":" in term or "." in term:
                break
            text += " " + term
    if args.words is not None and not measurements.terms(text):
        raise SchemaError("give --words some words to search for")
    reference = None
    if args.like:
        options = [args.like, args.folder / args.like, args.folder / "rules" / args.like]
        reference = next((file.resolve() for file in options if file.is_file()), None)
        if not reference:
            raise SchemaError(f"no rule file {args.like}")
    table = Files(args.folder)
    entries = list(index.sections(schema, reference, table))
    searched = {file: section["rule"]["id"] for file, section in entries}
    if reference:
        # It was resolved above, and can be a link in this folder.
        searched.update({file: searched[reference] for file in table.all if file.resolve() == reference})
    left = table.left_out(searched)
    unread = table.unread_ids(searched)
    corpus = None
    draft = None
    if args.words or reference:
        documents = {}
        if reference:
            _, section = entries.pop(0)
            documents[""] = words.lines(reference, section, schema.file)
            draft = dependencies(schema, reference, section)
        for file, section in entries:
            documents[section["rule"]["id"]] = words.lines(file, section, schema.file)
        corpus = words.Corpus(documents)
    hits: list[Record] = []
    examples: dict[str, str] = {}
    exact = None
    if len(args.terms) == 1 and not (
        args.any or args.without or args.only or args.unused or reference or text or args.measurements
    ):
        prefix, _, name = args.terms[0].rpartition(":")
        if prefix == "text":
            exact = "text_" + name
        elif prefix in ("", "measure", "search"):
            exact = name
    used: set[str] = set()
    for file, section in entries:
        facts = dependencies(schema, file, section)
        if args.unused:
            used.update(u.name for u in facts if u.type in {"kind", "field", "link"})
            for fact in facts:
                if fact.type == "kind":
                    used.update(query.related[fact.name])
            continue
        if args.words or args.measurements or exact:
            measurements.remember(examples, schema, section)
        if args.measurements:
            continue
        matched = query.select(facts)
        if matched is None:
            continue
        rule = section["rule"]
        first = matched[0] if matched else None
        source = first.file if first and first.line else str(file)
        line = first.line if first and first.line else _line(file, rule["id"])
        title = rule["text"].splitlines()[0] if rule["text"] else rule["id"]
        reasons = _reasons(matched, only=bool(args.only))
        score, excerpt = None, None
        similarity = None
        if corpus and draft is not None:
            similarity = alike.compare(corpus, draft, facts, rule["id"])
            score = similarity.score()
            if not score:
                continue
            reasons.insert(0, similarity.reason())
        elif corpus:
            result = corpus.search(args.words, rule["id"])
            if not result:
                continue
            score, excerpt = result
            source, line = excerpt.file, excerpt.line
            reasons.insert(0, excerpt.text)
        hits.append(
            dict(
                id=rule["id"],
                title=title,
                file=source,
                line=line,
                reason=" / ".join(reasons) or title,
                score=score,
                similarity=asdict(similarity) if similarity else None,
                excerpt=asdict(excerpt) if excerpt else None,
                matches=[asdict(u) for u in matched],
                uses=[asdict(u) for u in facts],
            )
        )
    hits.sort(key=lambda hit: (-(hit["score"] or 0), hit["id"]))
    if reference:
        hits = hits[:5]
    unused = []
    if args.unused:
        unused = [asdict(u) for u in inventory(schema) if u.name not in used and query.includes(u)]
    found = []
    if args.words or args.measurements or exact:
        found = measurements.search(schema, text, examples)
        if exact:
            found = [word for word in found if word.name == exact]
    if args.json:
        response: dict[str, object] = dict(
            format=1,
            rules=hits,
            measurements=[asdict(word) for word in found],
            unused=unused,
            limitations=_LIMITS,
        )
        if left:
            response["left_out"] = left
        if unread:
            response["unread_ids"] = unread
        if args.structured:
            args.result = response
        else:
            print(json.dumps(response, ensure_ascii=False, allow_nan=False))
        return 0
    if unused:
        _table(["NAME", "UNUSED", "OPEN"], [(str(u["name"]), str(u["type"]), _at(u)) for u in unused])
    if hits:
        _table(["RULE", "WHY", "OPEN"], [(str(r["id"]), str(r["reason"]), _at(r)) for r in hits])
    if found:
        print("MEASUREMENTS")
        if args.words:
            print("  closest matches, read what each does")
        for word in found:
            source = "kinds.py (custom, measures/)" if word.source == "measures/" else word.source
            print(f"  {word.signature}  [{source}]")
            print(f"    {word.about}")
            kinds = ", ".join(word.kinds)
            example = f"  Rule: {word.rule}" if word.rule else ""
            print(f"    Unit: {word.unit}  Kinds: {kinds}{example}")
    elif args.words and hits:
        print(f"No matching measurements for {text!r}. Try lox find {quote(str(args.folder))} --measurements.")
    if not (hits or unused or found):
        _empty(args, text, len(entries), reference, exact)
    if left:
        print("Warning · " + left["why"])
    if unread:
        print("Warning · " + unread["why"])
    return 0


def _empty(args: argparse.Namespace, text: str, count: int, reference: Path | None, exact: str | None) -> None:
    folder = quote(str(args.folder))
    if reference and not count:
        print(f"No other rules in {args.folder} to compare with {reference.name}.")
    elif not count and not args.unused:
        print(f"No rules to search in '{args.folder}'. Check the folder or add the first rule under rules/.")
    else:
        print("No matches.")
    if args.words:
        if count:
            print(f"Searched {count} rules and the measurements in {folder} for {text!r}.")
        else:
            print(f"No matching measurements for {text!r} in {folder}.")
    elif args.unused:
        print(f"Checked kinds, fields and links against {count} rules in {folder}.")
    else:
        scope = " and measurement names" if exact else ""
        filters = " ".join(args.terms) or (reference.name if reference else "the given filters")
        print(f"Searched {count} rules{scope} in {folder} for {filters}.")
    print(f"Try fewer terms or list available words with lox find {folder} --measurements.")


def _line(file: Path, text: str) -> int | None:
    if file.suffix == ".wasm":
        return None
    return next((i for i, s in enumerate(file.read_text(encoding="utf-8").splitlines(), 1) if text in s), 1)


def _at(hit: Record) -> str:
    return str(hit["file"]) + (f":{hit['line']}" if hit["line"] else "")


def _table(columns: list[str], rows: list[tuple[str, str, str]]) -> None:
    width = max(len(row[0]) for row in [*rows, columns])
    why = min(72, max(len(row[1]) for row in [*rows, columns]))
    for a, b, c in [columns, *rows]:
        print(f"{a:<{width}}  {b:<{why}}  {c}")


_WHEN = {"always": "always", "branch": "on a branch", "possible": "possible"}


def _reasons(matches: list[Use], *, only: bool) -> list[str]:
    """Show a sample path for a cycle and keep every route in matches."""
    if only:
        inputs: dict[str, list[str]] = {}
        for u in matches:
            if u.type in {"field", "link"} and u.on:
                inputs.setdefault(u.when, []).append(u.name)
        if inputs:
            return [", ".join(dict.fromkeys(names)) + f" ({_WHEN[when]})" for when, names in inputs.items()]
    examples: dict[tuple[str, str, str, bool], str] = {}
    for u in matches:
        key = u.type, u.name, u.direction, len(u.path) <= 2
        examples.setdefault(key, _reason(u))
    reasons = list(dict.fromkeys(examples.values()))
    if len(reasons) > 2:
        return [*reasons[:2], f"+{len(reasons) - 2} more"]
    return reasons


def _reason(u: Use) -> str:
    path = " -> ".join(u.path)
    reason = path or u.name
    if u.type == "link":
        reason += f" ({u.direction})"
    elif u.type in {"judge", "report"}:
        reason = ("judges " if u.type == "judge" else "can report on ") + reason
    elif u.type in {"field", "height", "geometry"}:
        reason = "can read " + reason
    elif u.type == "kind":
        if u.via == "judgement":
            reason = "judges " + reason
    elif u.type != "search":
        reason = u.type + " " + reason
    if u.via not in {"judge", "judgement"} and u.type not in {"setting", "limit"}:
        reason += " via " + u.via
    return reason + f" ({_WHEN[u.when]})"


class _Query:
    def __init__(self, schema: Schema, args: argparse.Namespace) -> None:
        self.args = args
        self.names: dict[str, str] = {
            key.lower(): v["class"] for k, v in schema.kinds.items() for key in (k, v["class"])
        }
        tables = {kind["class"]: schema.below(key) for key, kind in schema.kinds.items()}
        self.related = {a: {b for b in tables if tables[a] & tables[b]} for a in tables}
        self.included = {a: {b for b in tables if tables[b] <= tables[a]} for a in tables}
        self.fields: dict[str, str] = {
            schema.kinds[k]["class"] + "." + n: schema.kinds[p["owner"]]["class"] + "." + n
            for k, props in schema.fields.items()
            for n, p in props.items()
        }
        self.required_links = {
            schema.kinds[p["owner"]]["class"] + "." + p["name"]
            for p in schema.slots.values()
            if p["link"] and p.get("required")
        }
        for term in [*args.terms, *args.any, *args.without, *(args.only or [])]:
            prefix, colon, key = term.partition(":")
            if colon and (
                not key
                or prefix
                not in {
                    "judge",
                    "report",
                    "kind",
                    "field",
                    "link",
                    "forward",
                    "required",
                    "reverse",
                    "direct",
                    "via",
                    "geometry",
                    "height",
                    "angle",
                    "measure",
                    "text",
                    "search",
                    "setting",
                    "limit",
                }
            ):
                raise SchemaError(f"unknown find term {term}")

    def matches(self, term: str, u: Use) -> bool:
        cat, _, name = term.rpartition(":")
        if u.type == "text" and cat == "measure":
            return name == "text_" + u.name
        owner, dot, field = name.partition(".")
        one = self.names.get(owner.lower(), owner)
        key = one + dot + field
        if not cat:
            if dot:
                cat = "link" if u.direction else "field"
            elif one in self.related:
                cat = "kind"
        if cat == "required":
            if u.type != "link" or u.name not in self.required_links:
                return False
            if name == "link":
                return True
        elif cat in {"forward", "reverse"}:
            if u.direction != cat:
                return False
        elif cat in {"direct", "via"}:
            if u.type not in {"field", "link"} or (cat == "direct") != (len(u.path) == 2):
                return False
        elif cat and cat != u.type:
            return False
        if u.type in {"kind", "judge", "report"} and not dot:
            return key in self.related.get(u.name, set())
        if u.type in {"field", "link"} or (cat == "judge" and dot):
            return self.fields.get(key, key) == u.name and (not u.on or one in self.related[u.on])
        if u.type == "search":
            return name == u.name or key in self.related.get(u.target, set())
        if u.type == "angle":
            return name == "angle" or (cat == "angle" and name == u.name)
        if u.type == "height":
            return (
                name == "height"
                or cat == "height"
                and (name == u.datum or self.fields.get(key, key) == u.name or key in self.related[u.on])
            )
        return name == u.name

    def covers(self, term: str, u: Use) -> bool:
        return self.matches(term, u) or self.names.get(term.lower()) in self.related.get(
            u.name.partition(".")[0], set()
        )

    def includes(self, u: Use) -> bool:
        return (
            all(self.covers(t, u) for t in self.args.terms)
            and (not self.args.any or any(self.covers(t, u) for t in self.args.any))
            and not any(self.covers(t, u) for t in self.args.without)
        )

    def select(self, facts: list[Use]) -> list[Use] | None:
        if any(self.matches(t, u) for t in self.args.without for u in facts):
            return None
        matched = []
        for term in self.args.terms:
            part = [u for u in facts if self.matches(term, u)]
            if not part:
                return None
            matched.extend(part)
        if self.args.any:
            any_of = [u for u in facts if any(self.matches(t, u) for t in self.args.any)]
            if not any_of:
                return None
            matched.extend(any_of)
        if self.args.only:
            inputs = [u for u in facts if u.type in {"field", "link"}]
            # The two names for a reverse traversal describe one input.
            allowed = set()
            for u in inputs:
                for term in self.args.only:
                    owner = u.on or u.name.partition(".")[0]
                    if self.matches(term, u) or owner in self.included.get(self.names.get(term.lower(), ""), set()):
                        allowed.add((u.path, u.direction))
            if any((u.path, u.direction) not in allowed for u in inputs):
                return None
            matched.extend(inputs)
        return list(dict.fromkeys(matched))
