#!/bin/sh
# Rehearse one lowering in scratch with the current compiler, from repository root.
set -eu
root=$PWD
mkdir -p target/quantities
work=$(mktemp -d "$root/target/quantities/grade_XXXXXXXX")
echo "$work"
cd "$work"
cat > schema.toml <<'EOF'
name = "grade"
version = 1
crs = "OGC:CRS84"

[quantity.Slope]
units = { "mm/m" = 1, pct = 10 }

[kind.Chute]
about = "A playground chute."
[kind.Chute.geometry]
holds = "line_maybe_z"
required = true
unit = "mm"
datum = "park-bench-1"
about = "Survey from top to bottom."
[kind.Chute.is_wet]
holds = "yes or no"
about = "Whether water runs down it."
EOF
cat > map.json <<'EOF'
{"crs":"OGC:CRS84","chute":[
  {"id":"low","geometry":[[0,0,100],[10000,0,0]],"is_wet":false},
  {"id":"high","geometry":[[0,0,1000],[10000,0,0]],"is_wet":false},
  {"id":"wet","geometry":[[0,0,1000],[10000,0,0]],"is_wet":true},
  {"id":"missing","geometry":[[0,0,null],[10000,0,0]],"is_wet":false}
]}
EOF
mkdir rules
file=rules/chute_grade
src=$root/tests/park/$file
sed 's/tests.park.kinds/kinds/' "$src.py" > "$file.py"
cp "$src.toml" "$file.toml"
run_grade() {
  lox compile "$file.py" --out "$1.wasm"
  lox try "$file.py" --map map.json
  lox judge . --map map.json --record-passes --json > "$1.json" || test "$?" = 4
}
run_grade old
sed -e 's/from tests.park.kinds import Chute/from kinds import Chute, Slope/' \
    -e 's/version=1, limit=AtMost("max_fall_mm_for_each_m")/version=2, limit=AtMost("max_grade_mm_per_m", Slope, exact=False)/' \
    -e '/return Measured(round/c\    grade = (fall.count("um") * 1000) / chute.length().count("um")\n    return Measured(Slope(1, "mm/m") * grade)' \
    -e 's/fails("C", 501,/fails("C", Slope(501, "mm\/m"),/' "$src.py" > "$file.py"
sed 's/max_fall_mm_for_each_m/max_grade_mm_per_m/' "$src.toml" > "$file.toml"
run_grade new
wc -c old.wasm new.wasm
python - <<'PY'
import json
for version in ["old", "new"]:
    result = json.load(open(version + ".json"))
    print(version, result)
    assert not result["stopped"]
    assert result["passed"] == ["chute.grade/low"]
    assert sorted(g["reason"] for g in result["gaps"]) == ["cannot_measure", "missing_height"]
    finding, = result["findings"]
    assert (finding["key"], finding["measured"]) == ("chute.grade/high", 898)
    if version == "new":
        assert finding["unit"] == "mm/m"
PY
lox watch "$file.py" --map map.json --once --json > watch.json
lox fuzz "$file.py" --seed 17 > fuzz.txt
