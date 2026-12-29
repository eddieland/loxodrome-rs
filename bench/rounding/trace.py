"""Build a diagnostic native judge in target. No change to the checkout's engine."""

import subprocess
from pathlib import Path

root = Path("target/rounding-src")
root.mkdir(parents=True, exist_ok=True)
with subprocess.Popen(["git", "archive", "HEAD"], stdout=subprocess.PIPE) as source:
    subprocess.run(["tar", "-x", "-C", root], stdin=source.stdout, check=True)
    assert source.wait() == 0

path = root / "engine/src/judge.rs"
needle = "let verdict = self.verdict(&readings, bound.as_ref());"
probe = """
    let raw = Self::readings(rule, &self.unit, own, Some(value))?;
    let key = with(|s| Self::key(s, &rule.id, first, second, emitted));
    let slots: Vec<_> = readings.iter().zip(raw.iter()).map(|(r, x)| {
        serde_json::json!([r.name, r.unit, r.direction, r.break_at, r.exact, x.value, x.scale])
    }).collect();
    let ends: Vec<Vec<Vec<_>>> = self.ends.iter().map(|e| {
        (0..e.can.len()).map(|i| (0..slots.len()).map(|s|
            e.choices(s)[i].map(|h| (h.limit, h.upper.map(|u| u.0)))
        ).collect()).collect()
    }).collect();
    eprintln!("TRACE {}", serde_json::json!([drawn, key, slots, ends,
        bound.as_ref().map_or(0,|b| b.direction),
        match &verdict { Ok(None) => "P", Ok(Some(_)) => "F", Err(_) => "G" }]));
"""
code = path.read_text()
assert code.count(needle) == 1
start = code.index("  fn readings<'a>")
end = code.index("  fn compare(", start)
copy = (
    code[start:end]
    .replace("fn readings", "fn raw_readings")
    .replace("let scale = if exact", "let exact = true; let scale = if exact")
)
path.write_text(
    (code[:end] + copy + code[end:]).replace(needle, needle + probe.replace("Self::readings", "Self::raw_readings"))
)
subprocess.run(["cargo", "build", "--locked", "--bin", "lox-judge"], cwd=root, check=True)
