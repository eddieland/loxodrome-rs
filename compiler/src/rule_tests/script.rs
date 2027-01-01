//! Rules in TypeScript come as a tree, and ask some things that Python has
//! not. The lines above each case say what the tree is of.

use serde_json::{Value, json};

use super::yard::{KINDS, Yard, section};
use crate::compile_tree;

/// An expression or a statement, with its parts.
fn part<const N: usize>(what: &str, parts: [Value; N]) -> Value {
  let mut all = vec![json!(2), json!(3), json!(4), json!(what)];
  all.extend(parts);
  Value::Array(all)
}

fn name(name: &str) -> Value {
  part("name", [json!(name)])
}

fn int(count: i64) -> Value {
  part("int", [json!(count)])
}

fn call(function: &str, values: Vec<Value>) -> Value {
  part("call", [name(function), json!(values), json!([])])
}

fn ints(all: &[i64]) -> Value {
  part("list", [all.iter().map(|one| int(*one)).collect()])
}

/// `one > least` for each of the list, or the value itself.
fn each(list: Value, condition: Value) -> Value {
  part("each", [name("one"), name("one"), list, condition])
}

fn compare(sign: &str, one: Value, other: Value) -> Value {
  part("compare", [one, json!([[sign, other]])])
}

/// What a rule answers whose body is these statements.
fn answer(body: Vec<Value>) -> Result<String, String> {
  Ok(Yard::open(&compiled(body, &said())?).judge(0))
}

fn said() -> Value {
  json!({
    "id": "post.some", "version": 1, "kind": "post", "link": null, "numbers": [],
    "limit": {"name": "most", "stricter": 1, "break_at": false},
  })
}

/// Such a rule, if this was said about it.
fn compiled(body: Vec<Value>, said: &Value) -> Result<Vec<u8>, String> {
  let words = ["$at", "$first", "$found", "$maybe_at", "$maybe_at_end", "$or", "$round"];
  let mut imports: Vec<Value> = words.iter().map(|word| json!(["$typescript", word, word])).collect();
  imports.push(json!(["$typescript", "$round", "%$round"]));
  imports.push(json!(["loxodrome.rules", "Measured", "Measured"]));
  imports.push(json!(["loxodrome.rules", "mm", "mm"]));
  imports.push(json!(["kinds", "Post", "Post"]));
  let judge = json!({
    "name": "judge", "at": [1, 1, 1], "returns": name("Measured"), "body": body,
    "parameters": [["post", 1, 1, 1, name("Post")]],
  });
  let tree = json!({
    "files": [{"name": "rules.some.ts", "imports": imports, "functions": [judge]}],
    "rule": {"at": [1, 1, 1], "class": "Post"},
  });
  let said = json!({"rule": said, "examples": [], "words": {}});
  compile_tree(&tree, KINDS, &said, 1, false).map_err(|problem| problem.text)
}

fn measured(value: Value) -> Vec<Value> {
  vec![part("return", [call("Measured", vec![value])])]
}

#[track_caller]
fn gives(value: Value, wanted: &str) {
  assert_eq!(answer(measured(value.clone())).as_deref(), Ok(wanted), "{value}");
}

#[track_caller]
fn refused(value: Value, words: &str) {
  let text = answer(measured(value)).unwrap_err();
  assert!(super::tells(&text, words), "{text}");
}

#[test]
fn a_place_outside_a_list_stops_and_a_negative_one_does_not_count_back() {
  let at = |place: i64| call("$at", vec![ints(&[4, 5]), int(place)]);
  gives(at(0), "4");
  gives(at(1), "5");
  gives(at(2), "stops: index");
  gives(at(-1), "stops: index");
  refused(call("$at", vec![int(4), int(0)]), "list; whole number");
}

#[test]
fn a_part_of_a_list_can_be_turned() {
  // `[4, 5, 6].slice(1)[0]`, and the same of a list from its end.
  let first = |slice: Value| part("index", [part("index", [ints(&[4, 5, 6]), slice]), int(0)]);
  gives(first(part("slice", [int(1), Value::Null, json!(false)])), "5");
  gives(first(part("slice", [Value::Null, Value::Null, json!(true)])), "6");
}

#[test]
fn what_may_be_missing_takes_the_other_value() {
  // `[4, 5].at(place) ?? 9`
  let or = |word: &str, place: i64| call("$or", vec![call(word, vec![ints(&[4, 5]), int(place)]), int(9)]);
  gives(or("$maybe_at", 1), "5");
  gives(or("$maybe_at", 2), "9");
  gives(or("$maybe_at", -1), "9");
  gives(or("$maybe_at_end", -1), "5");
  gives(or("$maybe_at_end", -2), "4");
  gives(or("$maybe_at_end", -3), "9");
  gives(or("$maybe_at_end", 2), "9");
  // 0 is a value.
  gives(
    call("$or", vec![call("$maybe_at", vec![ints(&[0]), int(0)]), int(9)]),
    "0",
  );
  gives(call("$or", vec![part("nothing", []), int(9)]), "9");
  gives(call("$or", vec![int(3), int(9)]), "3");
}

#[test]
fn the_first_that_fits_is_found() {
  let more = |least: i64| each(ints(&[4, 5, 6]), compare(">", name("one"), int(least)));
  gives(call("$found", vec![more(4)]), "5");
  gives(call("$found", vec![more(6)]), "stops: index");
  gives(call("$or", vec![call("$first", vec![more(3)]), int(9)]), "4");
  gives(call("$or", vec![call("$first", vec![more(6)]), int(9)]), "9");
}

#[test]
fn a_half_goes_up_in_typescript() {
  let round = |count: f64| call("$round", vec![part("float", [json!(count)])]);
  gives(round(0.5), "1");
  gives(round(-0.5), "0");
  gives(round(-1.5), "-1");
  gives(round(2.5), "3");
  gives(round(0.499_999_999_999_999_94), "0");
  gives(round(-2.6), "-3");
  gives(call("$round", vec![int(3)]), "3");
  refused(call("$round", vec![name("post")]), "`Math.round`; Post");
}

#[test]
fn a_reduction_begins_with_its_start_or_with_the_first() {
  // `list.reduce((sum, one) => sum - one, start)`
  let reduce = |list: &[i64], start: Value| {
    let next = part("math", [json!("-"), name("sum"), name("one")]);
    part(
      "fold",
      [json!("sum"), name("int"), name("one"), ints(list), start, next],
    )
  };
  gives(reduce(&[4, 5, 6], int(100)), "85");
  gives(reduce(&[4, 5, 6], Value::Null), "-7");
  gives(reduce(&[4], Value::Null), "4");
}

#[test]
fn statements_of_a_tree_mean_what_they_mean_in_python() {
  let assign = |value: Value| part("assign", [name("a"), value, Value::Null]);
  let plus = |count: i64| part("math", [json!("+"), name("a"), int(count)]);
  let body = vec![
    assign(int(0)),
    part(
      "for",
      [
        name("one"),
        ints(&[1, 2, 3, 4]),
        json!([
          part(
            "if",
            [
              compare("==", name("one"), int(2)),
              json!([part("continue", [])]),
              Value::Null
            ]
          ),
          part(
            "if",
            [
              compare(">", name("one"), int(3)),
              json!([part("break", [])]),
              json!([part("pass", [])])
            ]
          ),
          assign(part("math", [json!("+"), name("a"), name("one")])),
        ]),
      ],
    ),
    part("while", [compare("<", name("a"), int(9)), json!([assign(plus(3))])]),
    part("return", [call("Measured", vec![name("a")])]),
  ];
  // 1 and 3, then 7 and 10.
  assert_eq!(answer(body).as_deref(), Ok("10"));
}

#[test]
fn what_is_wrong_is_said_in_the_words_of_typescript() {
  refused(
    part(
      "attribute",
      [part("attribute", [name("post"), json!("pit")]), json!("depth")],
    ),
    "| null",
  );
  refused(call("$or", vec![call("$maybe_at", vec![ints(&[1]), int(0)])]), "`$or`");
}

#[test]
fn a_tree_that_cannot_be_read_is_refused() {
  for (statement, words) in [
    (part("goto", []), "goto"),
    (part("return", [part("sum", [])]), "sum"),
    (part("return", [part("math", [json!("**"), int(1), int(2)])]), "\"**\""),
    (part("return", [part("int", [json!(1.5)])]), "no whole number"),
    (json!([1, 2]), "no place"),
    (json!("return"), "no list: \"return\""),
  ] {
    let text = answer(vec![statement]).unwrap_err();
    assert!(
      text.starts_with("this tree cannot be read: ") && text.ends_with(words),
      "{text}"
    );
  }
}

#[test]
fn what_a_rule_declares_reaches_its_module() {
  for (part, value) in [
    ("limit", json!({"name": "most", "stricter": 1, "break_at": true})),
    ("limit", json!({"name": "most", "stricter": -1, "break_at": true})),
    ("limit", json!({"name": "most", "stricter": -1, "break_at": false})),
    (
      "limit",
      json!({"name": "low", "stricter": 1, "break_at": false, "upper": "high"}),
    ),
    ("reach", json!({"count": 3000.0, "unit": "um", "of": "Length"})),
    ("horizon", json!(4)),
    (
      "numbers",
      json!([
        {"name": "some", "stricter": 0, "break_at": false, "of": "Weight"},
        {"name": "more", "stricter": -1, "break_at": false, "of": null},
      ]),
    ),
  ] {
    let mut all = said();
    all[part] = value.clone();
    // Both sides are compared, so another declaration would be refused.
    let module = compiled(measured(int(1)), &all).unwrap_or_else(|text| panic!("{value}: {text}"));
    assert_eq!(section(&module, "rule").unwrap()["rule"][part], value);
  }
  let mut all = said();
  all["version"] = Value::Null;
  assert!(compiled(measured(int(1)), &all).unwrap_err().ends_with("no version"));
}

#[test]
fn a_typescript_count_guides_the_drawing_in_its_own_unit() {
  let length = part("attribute", [name("post"), json!("lost")]);
  let count = part("attribute", [length, json!("count")]);
  let read = part("call", [count, json!([part("text", [json!("um")])]), json!([])]);
  let twice = part("math", [json!("*"), int(2), read]);
  let small = compare("<", call("%$round", vec![twice]), int(900000));
  let mut body = vec![part("assign", [name("small"), small, Value::Null])];
  body.extend(measured(int(1)));
  let module = compiled(body, &said()).unwrap();
  let sites = section(&module, "lox.literals").unwrap();
  let target = &sites
    .as_array()
    .unwrap()
    .iter()
    .find(|n| n["count"] == 900000.)
    .unwrap()["target"];
  assert_eq!(target["unit"], "um");
  assert_eq!(target["count"], 450000.);
}
