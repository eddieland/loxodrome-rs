"""Compare complete reports, including severity, locations and gaps."""

from probes import Path, Use, json, judge, compile_py, native, short


def compare(name, rows):
    if name == "swing":
        use = Use(Path("example/playground"))
    else:
        base = Path("tests/park")
        use = Use(base, base / f"rules/{name}.py")

    def wasm(lang):
        return Path(f"target/{name}.{lang}.wasm")

    compile_py(use, wasm("py"))
    reference = judge(use, rows)
    print(name, short(reference))
    assert not reference["stopped"]
    for reverse in [False, True]:
        here = {k: v[::-1] if reverse and isinstance(v, list) else v for k, v in rows.items()}
        assert judge(use, here) == reference
        for lang in ["py", "rs", "ts"]:
            report = native(use, wasm(lang), here)
            assert reference == report, (lang, report)
    print("  complete reports equal, both orders")
    return reference


compare("swing", json.loads(Path("example/data/playground.json").read_text()))
O = [0, 0]


def line(n):
    return [O, [0, n]]


rows = [dict(id=str(n), at=line(n), seats=1, age_group="all") for n in (0, 1, 10775, 10776, 10780, 179000000)]
rows += [
    dict(id="pole", at=[[89950000000, 0], [89950000000, -180000000000]], seats=1),
    dict(id="date", at=[[0, 179999999999], [0, -179999999999]], seats=2),
    dict(id="unassigned", at=line(9000), seats=1),
    dict(id="none", at=line(9000), seats=1, age_group=None),
    dict(id="toddler", at=line(9000), seats=1, age_group="toddlers"),
]
compare("swing", dict(swing=rows))
E, N, W, S = [0, 100000], [100000, 0], [0, -100000], [-100000, 0]
compare("pit_size", dict(pit=[dict(id="opposite", at=[O, E, N, O, S, W]), dict(id="same", at=[O, E, N, O, W, S])]))


def net(unit, scale):
    return dict(
        units={"net": {"tested_with": unit}},
        net=[
            dict(id=str(x), at=line(1), age_group="all", corner=None, tested_with=x / scale)
            for x in [199499, 199500, 199501, 200000]
        ],
    )


g = compare("net_tested", net("g", 1))
assert g == compare("net_tested", net("kg", 1000))
compare(
    "post_near",
    dict(
        post=[dict(id="P", at=[[6000, 0]], age_group="all")],
        slide=[
            dict(id="S", at=line(0), posts=["P"], age_group="all"),
            dict(id="T", at=line(10000), posts=["P"], age_group="all"),
        ],
    ),
)
