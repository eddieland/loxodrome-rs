//! Tests of the map and of what is measured on it, over a schema that means
//! nothing.

use serde_json::{Value, json};

use crate::map::{EMPTY, Map, NOT_HERE};
use crate::measure::{Home, drawn_at, holds, length_um, nearest, size_m2};
use crate::rows::edit;
use crate::schema::Schema;
use crate::session::{
  begin, line_length, line_nearest, list_add, list_at, list_count, list_new, place_at, place_distance, place_lat_ndeg,
  with,
};

/// The same with the digest that belongs to it.
pub(crate) fn signed(mut schema: Value) -> Value {
  schema["digest"] = json!(loxodrome_digest::of_layout(&schema));
  schema
}

/// A schema as `lox-schema layout` prints it.
pub(crate) fn schema() -> Value {
  let property = |number: usize, name: &str, holds: &str| {
    json!({"number": number, "name": name, "type": holds, "unit": null, "optional": true, "choices": null, "link": "",
      "at_least": 0, "reverse_of": null, "about": "x"})
  };
  let kind = |number: Option<u8>, name: &str, drawing: &str, properties: Value| {
    json!({"name": name, "class": name, "number": number, "about": "x", "is": if drawing=="none"{vec![]}else{vec![format!("has_{drawing}")]},
      "properties": properties})
  };
  let drawing = |number, name, holds| {
    let mut p = property(number, "plan", holds);
    p["optional"] = json!(false);
    p["required"] = json!(true);
    p["severity"] = json!("error");
    if holds == "line_maybe_z" {
      p["datum"] = json!("park");
      p["unit"] = json!("mm");
      p["height_severity"] = json!("error");
    }
    kind(None, name, "none", json!([p]))
  };
  let mut sort = property(1, "sort", "str");
  sort["choices"] = json!(["x", "y"]);
  let mut likes = property(2, "likes", "thing");
  likes["link"] = json!("several");
  let mut liked_by = property(3, "liked_by", "thing");
  liked_by["link"] = json!("several");
  liked_by["reverse_of"] = json!("likes");
  let mut width = property(4, "width", "Length");
  width["unit"] = json!("mm");
  let mut count = property(5, "count", "int");
  count["optional"] = json!(false);
  let mut all = json!([property(0, "size", "float"), sort, likes, liked_by, width, count]);
  for one in all.as_array_mut().unwrap() {
    // Links may be none anyway.
    if one["link"] != "" {
      one["optional"] = json!(false);
    }
  }
  let both = kind(None, "both", "none", json!([property(6, "use", "str")]));
  let mut left = kind(Some(3), "left", "point", json!([]));
  left["is"] = json!(["both", "has_point"]);
  let mut right = kind(Some(4), "right", "point", json!([]));
  right["is"] = json!(["both", "has_point"]);
  let thing = kind(Some(2), "thing", "none", all);
  signed(
    json!({"format": crate::FORMAT, "crs":"OGC:CRS84", "name": "s", "version": 1, "words": {}, "limits_by": [],
    "quantities": {"Length": {"um": 1.0, "mm": 1000.0, "in": 25_400.0}},
    "kinds": [kind(Some(0), "line", "line", json!([])), kind(Some(1), "ring", "area", json!([])), thing, both, left, right,
    drawing(7,"has_line","line_maybe_z"),drawing(8,"has_area","polygon"),drawing(9,"has_point","point")]}),
  )
}

pub(crate) fn open() -> Map {
  Schema::read(&schema().to_string()).and_then(Map::new).unwrap()
}

pub(crate) fn sheds() -> Schema {
  let layout = signed(json!({
    "format": crate::FORMAT, "crs":"OGC:CRS84", "name":"park", "version":1, "limits_by":[], "quantities":{},
    "kinds":[
      {"name":"shed", "number":0, "is":[], "properties":[
        {"number":0,"name":"doors","type":"int","optional":false,"link":"","at_least":0},
        {"number":1,"name":"mowers","type":"mower","optional":false,"link":"several","at_least":1,
         "required":true,"severity":"error"}
      ]},
      {"name":"mower", "number":1, "is":[], "properties":[]}
    ]
  }));
  Schema::read(&layout.to_string()).unwrap()
}

#[test]
fn a_table_can_leave_the_whole_door_column_unknown() {
  use crate::map::{Batch, Cells};

  let mut map = Map::new(sheds()).unwrap();
  let sheds = Batch {
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells: vec![(1, Cells::Links(vec![Some((0, 1)); 2], vec!["M"]))],
    ..Batch::default()
  };
  map.add(&sheds).unwrap();
  map.table_columns.insert("shed".into(), vec!["mowers".into()]);
  map.fill_unknown_columns(0);
  assert!(map.has_column(0));
  assert!(map.number(1, 0).is_nan());
  assert_eq!(map.links(1, 1), Some(&[2][..]));
  assert_eq!(map.table_columns["shed"], ["mowers"]);
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn read_only_one_chunk_of_drawings_at_a_time() {
  use crate::map::{Batch, Cells, Survey};
  let sheds = Batch {
    ids: vec!["A", "B", "C"],
    cells: vec![
      (0, Cells::Numbers(vec![1., 2., 3.])),
      (
        1,
        Cells::Links(vec![None, Some((0, 1)), Some((1, 2))], vec!["M", "N", "M"]),
      ),
    ],
    ..Batch::default()
  };
  let mowers = Batch {
    kind: 1,
    ids: vec!["M", "N"],
    ..Batch::default()
  };
  let mut requested = Vec::new();
  let map = Map::new(crate::tests::sheds())
    .unwrap()
    .with_table_chunks(
      vec![sheds, mowers],
      |_| 2,
      |index, rows| {
        let starts = vec![0; rows.len() + 1];
        requested.push((index, rows));
        Ok((starts, vec![], vec![], Survey::default()))
      },
    )
    .unwrap();
  assert_eq!(requested, [(0, 0..2), (0, 2..3), (1, 0..2)]);
  let shed = map.ids.find("C").unwrap();
  assert_eq!(map.source_row(shed), Some(3));
  assert_eq!(map.number(shed, 0), 3.);
  assert_eq!(
    map.links(shed, 1).unwrap(),
    [map.ids.find("N").unwrap(), map.ids.find("M").unwrap()]
  );
}

#[test]
fn a_text_id_marked_as_an_integer_cannot_spoil_a_finding() {
  use crate::map::TableId;

  let mut map = Map::new(sheds()).unwrap();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","shed":[{"id":"S:west"},{"id":"S:-5"}]}"#,
  )
  .unwrap();
  let source = TableId {
    kind: 0,
    prefix_bytes: 2,
    integer: true,
  };
  map.table_ids = vec![Some(source); 2];
  let mut report = json!({"findings":map.validation("").unwrap().findings});
  map.sources(&mut report);
  assert_eq!(report["findings"][1]["sources"], json!([null]));
  assert_eq!(report["findings"][0]["sources"][0]["id"], "-5");
}

#[test]
fn a_bad_source_id_says_what_to_mend() {
  use crate::map::TableId;

  let why = |id, prefix_bytes, integer| {
    let source = TableId {
      kind: 0,
      prefix_bytes,
      integer,
    };
    source.check(id).unwrap_err()
  };
  assert!(why("west", 0, true).starts_with(r#""west" is marked as an integer and has no prefix."#));
  let printable = "give an id of 1 to 64 printable ASCII characters without spaces.";
  assert_eq!(why("a b", 0, true), printable);
  assert_eq!(why("\u{e9}", 1, false), printable);
  // Digits alone cannot be the mistake in these.
  for (id, prefix_bytes, integer) in [("2", 1, true), ("2", 2, true), ("2", 2, false)] {
    let said = why(id, prefix_bytes, integer);
    assert!(
      said.contains("Check the length of the id prefix") && !said.contains("integer"),
      "{said}"
    );
  }
  let said = why("P:2", 1, true);
  assert!(
    said.contains(r#"":2""#) && said.contains("length of the id prefix"),
    "{said}"
  );
  for (id, prefix_bytes, integer) in [("P:-2", 2, true), ("west", 0, false), ("2", 0, true)] {
    let source = TableId {
      kind: 0,
      prefix_bytes,
      integer,
    };
    source.check(id).unwrap();
  }
}

#[test]
fn a_fractional_door_count_cannot_change_when_the_map_is_kept() {
  use crate::map::{Batch, Cells, UNKNOWN};

  let mut map = Map::new(sheds()).unwrap();
  let batch = |doors| Batch {
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells: vec![
      (0, Cells::Numbers(vec![UNKNOWN, doors])),
      (1, Cells::Links(vec![Some((0, 1)); 2], vec!["M"])),
    ],
    ..Batch::default()
  };
  match map.add(&batch(2.5)) {
    Ok(_) => panic!("kept a fractional count as {}", map.snapshot().unwrap()),
    Err(why) => assert!(
      why.contains("shed.doors row 2") && why.contains("whole number"),
      "{why}"
    ),
  }
  assert_eq!(map.ids.count(), 0);
  map.add(&batch(2.0)).unwrap();
  let saved: Value = serde_json::from_str(&map.snapshot().unwrap()).unwrap();
  assert_eq!(saved["rows"]["shed"][1]["doors"], 2);
}

#[test]
fn refuse_a_fraction_in_a_quantity_or_a_yes_or_no_column() {
  use crate::map::{Batch, Cells, UNKNOWN};

  let mut layout = schema();
  layout["kinds"][2]["properties"][5]["type"] = json!("bool");
  let layout = signed(layout).to_string();
  let mut map = Schema::read(&layout).and_then(Map::new).unwrap();
  let batch = |number, value| Batch {
    kind: 2,
    ids: vec!["A", "B", "C"],
    starts: vec![0; 4],
    cells: vec![(number, Cells::Numbers(vec![UNKNOWN, 1., value]))],
    ..Batch::default()
  };
  for (number, name) in [(4, "width"), (5, "count")] {
    for value in [2.5, -0.5, 1e-9] {
      let why = map.add(&batch(number, value)).unwrap_err();
      assert_eq!(
        why,
        format!("thing.{name} row 3: expected a whole number, got {value}.")
      );
    }
    let why = map.add(&batch(number, 2f64.powi(53))).unwrap_err();
    assert!(
      why.contains(&format!("thing.{name} row 3")) && why.contains("too large"),
      "{why}"
    );
  }
  assert_eq!(map.ids.count(), 0);
  // A plain decimal keeps its fraction, and both answers stay allowed.
  map.add(&batch(0, 2.5)).unwrap();
  assert_eq!(map.number(2, 0), 2.5);
  for (value, yes) in [(0., false), (1., true)] {
    map.add(&batch(5, value)).unwrap();
    let saved: Value = serde_json::from_str(&map.snapshot().unwrap()).unwrap();
    assert_eq!(saved["rows"]["thing"][2]["count"], yes);
  }
}

#[test]
fn an_omitted_link_text_or_number_column_is_unknown_and_not_absent() {
  use crate::map::{Batch, Cells, TEXT_UNKNOWN, Text};

  let batch = |cells| Batch {
    kind: 2,
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells,
    ..Batch::default()
  };
  let mut map = open();
  map.add(&batch(vec![])).unwrap();
  let forward = [0, 1, 2, 4, 5];
  assert!(forward.iter().all(|&p| !map.has_column(p)));
  map.fill_unknown_columns(2);
  assert!(forward.iter().all(|&p| map.has_column(p)));
  for thing in 0..2 {
    assert!([0, 4, 5].iter().all(|&p| map.number(thing, p).is_nan()));
    assert_eq!(map.text(thing, 1), TEXT_UNKNOWN);
    assert_eq!(map.links(thing, 2), None);
  }
  // Reverse links follow from the forward ones.
  assert!(!map.has_column(3));
  assert!(!map.has_column(6));
  // No such table. Leave every other one alone.
  map.fill_unknown_columns(99);
  // A filled column holds cells of its own type when an edit brings them.
  let row = json!([{"id":"A","size":1.5,"sort":"x","likes":["B"],"count":3}]);
  things(&mut map, &row).unwrap();
  assert_eq!([map.number(0, 0), map.number(0, 5)], [1.5, 3.]);
  assert_eq!(map.texts.name(map.text(0, 1)), "x");
  assert_eq!(map.links(0, 2), Some(&[1][..]));
  assert!(map.number(1, 0).is_nan() && map.text(1, 1) == TEXT_UNKNOWN && map.links(1, 2).is_none());

  // Supplied columns keep their cells.
  let mut map = open();
  map
    .add(&batch(vec![
      (0, Cells::Numbers(vec![1., 2.])),
      (1, Cells::Texts(vec![Text::Is("x"), Text::Empty])),
      (2, Cells::Links(vec![Some((0, 1)), Some((0, 0))], vec!["B"])),
    ]))
    .unwrap();
  map.fill_unknown_columns(2);
  assert_eq!([map.number(0, 0), map.number(1, 0)], [1., 2.]);
  assert_eq!(map.texts.name(map.text(0, 1)), "x");
  assert_eq!(map.text(1, 1), crate::map::TEXT_EMPTY);
  assert_eq!([map.links(0, 2).unwrap(), map.links(1, 2).unwrap()], [&[1][..], &[]]);
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn an_edit_waits_for_readers_of_a_shared_map() {
  let mut session = crate::session::Session::default();
  let rows = r#"{"crs":"OGC:CRS84","thing":[{"id":"A"}]}"#;
  assert_eq!(session.edit(rows).unwrap_err(), "no map is open");
  session.hold_map(open());
  let (stamp, epoch) = (session.map_stamp(), session.map_epoch());
  let loan = session.share().unwrap();
  assert_eq!(session.edit(rows).unwrap_err(), "cannot edit a shared map");
  assert_eq!((session.map_stamp(), session.map_epoch()), (stamp, epoch));
  assert_eq!(session.map().unwrap().ids.count(), 0);
  drop(loan);
  assert_eq!(session.edit(rows).unwrap(), (vec![0], vec![0]));
  assert_eq!(session.map_stamp().1, stamp.1 + 1);
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn blocks_of_any_size_give_the_same_table() {
  use crate::map::{Batch, Cells, Survey, TablePositions, Text};

  const IDS: [&str; 4] = ["A", "B", "C", "D"];
  // Links go to later rows, across blocks and to a table that comes after.
  let things = || Batch {
    kind: 2,
    ids: IDS.to_vec(),
    cells: vec![
      (0, Cells::Numbers(vec![1., 2., 3., 4.])),
      (
        1,
        Cells::Texts(vec![Text::Is("x"), Text::Unknown, Text::Empty, Text::Is("y")]),
      ),
      (
        2,
        Cells::Links(
          vec![Some((1, 2)), None, Some((3, 0)), Some((0, 3))],
          vec!["B", "D", "C"],
        ),
      ),
    ],
    ..Batch::default()
  };
  let posts = || Batch {
    kind: 3,
    ids: vec!["P", "Q", "R", "S", "T"],
    ..Batch::default()
  };
  let empty = || Batch {
    kind: 4,
    ..Batch::default()
  };
  let load = |size: usize, asked: &mut Vec<(usize, std::ops::Range<usize>)>| {
    open()
      .with_table_chunks(
        vec![things(), empty(), posts()],
        |_| size,
        |index, rows| {
          asked.push((index, rows.clone()));
          let drawn = if index == 2 { rows.len() } else { 0 };
          let starts = (0..=rows.len())
            .map(|i| if index == 2 { i as u32 } else { 0 })
            .collect();
          let lon = (rows.start..rows.start + drawn).map(|i| i as i64 * 1000).collect();
          let answer: TablePositions = (starts, vec![0; drawn], lon, Survey::default());
          Ok(answer)
        },
      )
      .unwrap()
  };
  let whole = load(usize::MAX, &mut Vec::new());
  for size in 0..7 {
    let mut asked = Vec::new();
    let map = load(size, &mut asked);
    let step = size.max(1);
    // One question for the empty table, to check its declarations.
    assert_eq!(asked.iter().filter(|(i, _)| *i == 1).collect::<Vec<_>>(), [&(1, 0..0)]);
    for (index, count) in [(0, 4), (2, 5)] {
      let rows: Vec<_> = asked
        .iter()
        .filter(|(i, _)| *i == index)
        .map(|(_, r)| r.clone())
        .collect();
      assert!(rows.iter().all(|r| !r.is_empty() && r.len() <= step));
      assert_eq!(
        rows.into_iter().flatten().collect::<Vec<_>>(),
        (0..count).collect::<Vec<_>>()
      );
    }
    assert_eq!(map.missing_table(4), None);
    assert!(map.validation("").unwrap().findings.is_empty());
    assert_eq!(map.snapshot().unwrap(), whole.snapshot().unwrap());
    let names = |on: &Map, id: &str, link| {
      let all = on.links(on.ids.find(id).unwrap(), link);
      all.map(|all| all.iter().map(|&t| on.id(t).to_owned()).collect::<Vec<_>>())
    };
    for id in IDS {
      let (one, other) = (map.ids.find(id).unwrap(), whole.ids.find(id).unwrap());
      assert_eq!(map.source_row(one), whole.source_row(other));
      assert_eq!(names(&map, id, 2), names(&whole, id, 2), "{id} in blocks of {size}");
      assert_eq!(names(&map, id, 3), names(&whole, id, 3), "{id} in blocks of {size}");
    }
    for (row, id) in ["P", "Q", "R", "S", "T"].into_iter().enumerate() {
      let t = map.ids.find(id).unwrap();
      assert_eq!(map.source_row(t), Some(row + 1));
      assert_eq!(map.position(t, 0).unwrap().lon_ndeg, row as i64 * 1000);
    }
  }
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn a_bad_drawing_in_the_last_block_leaves_no_rows() {
  use crate::map::{Batch, Survey};

  let mut session = crate::session::Session::default();
  session.hold_map(open());
  let stamp = session.map_stamp();
  let before = session.map().unwrap().snapshot().unwrap();
  for last in [Err("short buffer".to_owned()), Ok(vec![0, 1, 2])] {
    let posts = Batch {
      kind: 3,
      ids: vec!["P", "Q", "R"],
      ..Batch::default()
    };
    let mut asked = Vec::new();
    let why = session
      .try_load(|m| {
        m.with_table_chunks(
          vec![posts],
          |_| 2,
          |_, rows| {
            asked.push(rows.clone());
            // The second answer gives the whole block again for one row.
            let starts = if rows.start == 0 { vec![0, 1, 2] } else { last.clone()? };
            Ok((starts, vec![0; 2], vec![0; 2], Survey::default()))
          },
        )
      })
      .unwrap_err();
    assert!(why == "short buffer" || why.contains("position columns"), "{why}");
    assert_eq!(asked, [0..2, 2..3]);
    assert_eq!(session.map_stamp(), stamp);
    assert_eq!(session.map().unwrap().snapshot().unwrap(), before);
  }
}

#[test]
fn require_written_links_even_in_typed_batches() {
  use crate::map::{Batch, Cells};

  let mut layout = schema();
  let link = &mut layout["kinds"][2]["properties"][2];
  link["required"] = json!(true);
  link["severity"] = json!("warning");
  link["at_least"] = json!(2);
  let schema = Schema::read(&signed(layout.clone()).to_string()).unwrap();
  let mut map = Map::new(schema).unwrap();
  let batch = Batch {
    kind: 2,
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells: vec![(2, Cells::Links(vec![Some((0, 1)), Some((1, 0))], vec!["A"]))],
    ..Batch::default()
  };
  map.add(&batch).unwrap();
  map.connect();
  // One id meets the row requirement. Two are needed only to read the list.
  assert_eq!(map.things(2).collect::<Vec<_>>(), [0]);
  assert_eq!(map.links(0, 3), Some([0].as_slice()));
  let findings = map.validation("").unwrap().findings;
  assert_eq!(findings.len(), 1);
  assert_eq!(findings[0]["key"], "schema.required_link/B@likes");
  assert_eq!(findings[0]["severity"], "warning");
  assert_eq!(findings[0]["found"], json!([]));
  let override_level = "[\"schema.required_link\"]\nseverity='error'\nwhy='Review all sheets'";
  assert_eq!(map.validation(override_level).unwrap().findings[0]["severity"], "error");

  map
    .add(&Batch {
      kind: 2,
      ids: vec!["C"],
      starts: vec![0, 0],
      ..Batch::default()
    })
    .unwrap();
  map.connect();
  assert_eq!(map.blocked_incoming(0, 3), Some(("unknown_incoming", "C".into())));
  assert!(map.validation("").unwrap().findings[1]["found"].is_null());
  things(&mut map, &json!([{"id":"C","likes":["A","A"]}])).unwrap();
  assert_eq!(map.links(0, 3).unwrap().len(), 2);

  // A typed repair must retire the omission, just as the JSON repair did.
  map
    .add(&Batch {
      kind: 2,
      ids: vec!["B"],
      starts: vec![0, 0],
      cells: vec![(2, Cells::Links(vec![Some((0, 2))], vec!["A", "A"]))],
      ..Batch::default()
    })
    .unwrap();
  map.connect();
  assert!(map.validation("").unwrap().findings.is_empty());
  assert_eq!(map.subjects(&[2]), [0, 2, 1]);
  assert_eq!(map.links(0, 3).unwrap().len(), 3);

  let reverse = &mut layout["kinds"][2]["properties"][3];
  reverse["required"] = json!(true);
  reverse["severity"] = json!("error");
  assert!(Schema::read(&signed(layout).to_string()).is_err());
}

#[test]
fn require_written_links_in_packed_rows() {
  let mut layout = schema();
  let link = &mut layout["kinds"][2]["properties"][2];
  link["required"] = json!(true);
  link["severity"] = json!("error");
  let schema = Schema::read(&signed(layout).to_string()).unwrap();
  let mut file = format!("LOXROW1\n{}", schema.digest).into_bytes();
  // In separate frames, supply id, size, sort, likes, width and count.
  for (id, tag) in [(b'A', 0), (b'B', 1)] {
    let frame = [2, 1, 0, 0, 0, id, 0, 0, tag, 0, 0];
    file.extend((frame.len() as u32).to_le_bytes());
    file.extend(frame);
  }
  file.extend(0u32.to_le_bytes());
  let map = crate::rows::packed::open(schema, file.as_slice(), || || {}).unwrap();
  let findings = map.validation("").unwrap().findings;
  assert_eq!(findings.len(), 2);
  assert_eq!(findings[0]["key"], "schema.required_link/A@likes");
  assert!(findings[0]["found"].is_null());
  assert_eq!(findings[1]["found"], json!([]));
  assert_eq!(findings[1]["row"], 2);
}

#[test]
fn forward_entries_and_distinct_reverse_sources() {
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","thing":[
      {"id":"Z","likes":["X"]},{"id":"A","likes":["B","X","B"]},
      {"id":"X","likes":[]},{"id":"B","likes":[]} ]}"#,
  )
  .unwrap();
  let [z, a, x, b] = ["Z", "A", "X", "B"].map(|id| map.ids.find(id).unwrap());
  assert_eq!(map.links(a, 2).unwrap(), [b, x, b]);
  assert_eq!(map.links(b, 3).unwrap(), [a]);
  assert_eq!(map.links(x, 3).unwrap(), [a, z]);
}

#[test]
fn incoming_keeps_live_rows_and_each_entry_across_edits_and_snapshots() {
  let mut map = open();
  // A gets a handle before Z, even though its row comes last.
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","thing":[
      {"id":"X","likes":["A"]},{"id":"Z","likes":["X","A","X"]},{"id":"A","likes":["X"]}]}"#,
  )
  .unwrap();
  let [x, z, a] = ["X", "Z", "A"].map(|id| map.ids.find(id).unwrap());
  assert_eq!(map.links(x, 3).unwrap(), [a, z]);
  assert_eq!(map.incoming_entries(x, 3).unwrap(), [z, z, a]);
  assert_eq!(map.incoming_entries(a, 3).unwrap(), [x, z]);
  let replace = r#"{"crs":"OGC:CRS84","thing":[{"id":"Z","likes":["X"]}]}"#;
  let (changed, _) = edit(&mut map, replace).unwrap();
  assert!(changed.contains(&x));
  assert_eq!(map.incoming_entries(x, 3).unwrap(), [z, a]);
  let saved = map.snapshot().unwrap();
  let replay = Map::from_snapshot(Schema::read(&schema().to_string()).unwrap(), &saved).unwrap();
  let [x2, z2, a2] = ["X", "Z", "A"].map(|id| replay.ids.find(id).unwrap());
  assert_eq!(replay.incoming_entries(x2, 3).unwrap(), [z2, a2]);
  edit(&mut map, r#"{"crs":"OGC:CRS84","removed":["Z"]}"#).unwrap();
  edit(&mut map, replace).unwrap();
  assert_eq!(map.incoming_entries(x, 3).unwrap(), [a, z]);
}

#[test]
fn only_an_optional_survey_accepts_an_unmeasured_vertex() {
  use crate::map::{ABSENT, Batch};

  let mut batch = Batch {
    ids: vec!["L"],
    starts: vec![0, 2],
    lat_ndeg: vec![0, 0],
    lon_ndeg: vec![0, 20000],
    ..Batch::default()
  };
  batch.survey.heights = vec![900000, ABSENT];
  let mut map = open();
  map.add(&batch).unwrap();
  let line = map.geometry(0, 7).unwrap();
  assert_eq!(line.height_um(0), Some(900000));
  assert_eq!(line.height_um(1), None);

  let mut layout = schema();
  layout["kinds"][6]["properties"][0]["type"] = json!("line_z");
  let required = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
  assert!(required.fits(&batch).is_err());
  batch.survey.heights[1] = ABSENT + 1;
  assert!(map.fits(&batch).is_err());
}

/// Add one drawing, in meters east and north of 10, 20.
pub(crate) fn draw(map: &mut Map, kind: &str, id: &str, at: &[[f64; 2]]) {
  let at = at.iter().map(|at| drawn_at(10.0, 20.0, 0.0, *at).unwrap().position);
  let at: Vec<[i64; 2]> = at.map(|at| [at.lon_ndeg, at.lat_ndeg]).collect();
  if kind == "thing" {
    things(map, &json!([{"id":id}])).unwrap();
    return;
  }
  let plan = match kind {
    "line" => at.iter().map(|[x, y]| json!([x, y, null])).collect(),
    "ring" => json!({"shell":at}),
    _ => json!(at[0]),
  };
  edit(
    map,
    &json!({"crs":"OGC:CRS84",kind: [{"id": id, "plan":plan}]}).to_string(),
  )
  .unwrap();
}

/// Rows of the kind without positions.
fn things(map: &mut Map, rows: &Value) -> Result<(Vec<u32>, Vec<u32>), String> {
  edit(map, &json!({"crs":"OGC:CRS84","thing": rows}).to_string())
}

fn gone(map: &mut Map, ids: &[&str]) -> Vec<u32> {
  edit(map, &json!({"crs":"OGC:CRS84","removed": ids}).to_string())
    .unwrap()
    .0
}

fn near(one: f64, other: f64) -> bool {
  (one - other).abs() < 0.01
}

#[test]
fn vertices_belong_to_one_live_drawing() {
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","left":[{"id":"A","plan":[0,0]},{"id":"B","plan":[30000,0]}]}"#,
  )
  .unwrap();
  let a = map.ids.find("A").unwrap();
  let b = map.ids.find("B").unwrap();
  let path = map.make_line();
  let place = crate::measure::Place::drawn(&map, b, 0).unwrap();
  assert_eq!(map.lengthen(path, &place).unwrap().unwrap(), 1);
  assert_eq!(map.position(path, 0), map.position(b, 0));
  for (thing, index) in [(a, 1), (b, usize::MAX), (path, 1), (u32::MAX, 0), (999, 0)] {
    let why = map.position(thing, index).unwrap_err();
    assert!(why.contains("vertex"), "{why}");
    assert_eq!(crate::measure::Place::drawn(&map, thing, index).unwrap_err(), why);
  }
  map.remove(&["A"]);
  assert!(map.position(a, 0).is_err());
}

#[test]
fn a_bad_link_does_not_hide_a_survey_from_its_kind_exception() {
  let mut layout = schema();
  layout["kinds"][0]["is"] = json!(["has_line", "has_end"]);
  layout["kinds"].as_array_mut().unwrap().push(json!({
    "name":"has_end", "class":"has_end", "is":[],
    "properties":[{"number":10,"name":"end","type":"thing","optional":false,"link":"one","at_least":0}]
  }));
  let mut map = Schema::read(&signed(layout).to_string()).and_then(Map::new).unwrap();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","line":[{"id":"a","plan":[[10000,20000,"bad"],[20000,20000,0]],"end":"lost"}],"thing":[]}"#,
  )
  .unwrap();
  let profile = r#"
    ["schema.height"]
    why = "Park survey"
    [["schema.height".except]]
    where = { kind = "line", id = "a", property = "plan" }
    severity = "info"
    why = "Closed during repairs"
  "#;
  let check = |map: &Map, count: usize| {
    let validation = map.validation(profile).unwrap();
    assert_eq!(validation.findings.len(), count);
    let survey = &validation.findings[0];
    assert_eq!(survey["key"], "schema.height/a@plan");
    assert_eq!(survey["kind"], "line");
    assert_eq!(survey["severity"], "info");
    assert_eq!(survey["at"], json!({"lon_ndeg":10000,"lat_ndeg":20000}));
    assert!(validation.notes.is_empty());
  };
  check(&map, 2);
  let a = map.ids.find("a").unwrap();
  edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"id":"lost","plan":[0,0]}]}"#).unwrap();
  assert_eq!(map.kind(a), NOT_HERE);
  assert!(map.ecef(a).is_empty());
  assert!(map.position(a, 0).is_err());
  check(&map, 2);
  things(&mut map, &json!([{"id":"lost"}])).unwrap();
  assert_eq!(map.ecef(a).len(), 2);
  check(&map, 1);
}

#[test]
fn the_nearest_place_of_a_line_lies_between_its_positions() {
  let mut map = open();
  draw(&mut map, "line", "a", &[[0.0, 0.0], [30.0, 0.0], [30.0, 40.0]]);
  assert!(near(length_um(&map, 0).unwrap() / 1e6, 70.0));
  for (from, to) in [
    ([10.0, 5.0], [10.0, 0.0]),
    ([34.0, 20.0], [30.0, 20.0]),
    ([-3.0, -4.0], [0.0, 0.0]),
  ] {
    let [from, to] = [from, to].map(|at| drawn_at(10.0, 20.0, 0.0, at).unwrap());
    let home = Home::at(&from);
    let found = nearest(&map, &home, 0, &from).unwrap();
    assert!(near(home.distance_um(&found, &to) / 1e6, 0.0));
  }
  let far = drawn_at(-10.0, -160.0, 0.0, [0.0, 0.0]).unwrap();
  assert!(nearest(&map, &Home::at(&far), 0, &far).is_none());
}

#[test]
fn a_ring_holds_what_is_in_it_and_knows_its_size() {
  let mut map = open();
  let corners = [[0.0, -5.0], [10.0, -5.0], [10.0, 5.0], [0.0, 5.0], [0.0, -5.0]];
  draw(&mut map, "ring", "ring", &corners);
  for (at, inside) in [([5.0, 0.0], true), ([15.0, 0.0], false), ([5.0, 5.1], false)] {
    let place = drawn_at(10.0, 20.0, 0.0, at).unwrap();
    assert_eq!(holds(&map, 0, &place), inside, "{at:?}");
  }
  assert!(near(size_m2(&map, 0).unwrap(), 100.0));
}

#[test]
fn size_counts_the_same_inside_as_membership() {
  let mut map = open();
  let (o, e, n, w, s) = ([0, 0], [0, 100_000], [100_000, 0], [0, -100_000], [-100_000, 0]);
  let rings = json!({"crs":"OGC:CRS84","ring": [
    {"id": "opposite", "plan": {"shell":[o,e,n,o,s,w]}},
    {"id": "same", "plan": {"shell":[o,e,n,o,w,s]}},
    {"id": "twice", "plan": {"shell":[o,e,n,o,e,n]}}
  ]});
  edit(&mut map, &rings.to_string()).unwrap();
  // The east and north axes in the plane at the equator are 11.131949 and
  // 11.057428 m. Each triangle takes half their product.
  for ring in [0, 1] {
    assert_eq!(size_m2(&map, ring), Some(123.090724567172));
  }
  assert_eq!(size_m2(&map, 2), Some(0.0));
}

#[test]
fn membership_uses_the_area_plane_in_every_judgement() {
  // The query is close enough to an edge that changing the plane can
  // move it across the edge. Include a crossing of the date line and a
  // triangle just below the north pole.
  for (ring, origin, query, expected) in [
    (
      [
        [0_i64, 179_990_000_000],
        [27_463_789, -179_962_499_853],
        [12_500_000, 179_920_000_000],
      ],
      [-50_000_000_i64, 179_920_000_000],
      [9_532_805_i64, -179_993_512_487],
      0,
    ),
    (
      [
        [89_950_000_000, 179_990_000_000],
        [89_930_036_211, -129_470_567_743],
        [89_941_250_000, 119_990_000_000],
      ],
      [89_985_000_000, 119_990_000_000],
      [89_941_834_338, -142_934_496_027],
      1,
    ),
  ] {
    let mut map = open();
    let rows = json!({"crs":"OGC:CRS84","ring": [{"id": "area", "plan":{"shell":ring.map(|[lat,lon]|[lon,lat])}}], "left": [
      {"id": "other", "plan": [origin[1],origin[0]]}, {"id": "probe", "plan":[query[1],query[0]]}
    ]});
    edit(&mut map, &rows.to_string()).unwrap();
    let area = map.ids.find("area").unwrap();
    let [other, probe] = ["other", "probe"].map(|id| map.ids.find(id).unwrap() as i32);
    assert!(
      size_m2(&map, area).unwrap() > 0.0,
      "{:?}",
      map.validation("").unwrap().findings
    );
    let area = area as i32;
    with(|session| session.hold_map(map));
    for first in [area, other, probe] {
      begin(first, -1);
      let place = crate::session::place_on(probe, 0);
      assert_eq!(
        crate::session::area_holds(area, place),
        expected,
        "{query:?}, judged {first}"
      );
    }
  }
}

#[test]
fn empty_and_not_known_are_two_things() {
  let mut map = open();
  let given = json!([{"id": "a", "size": 1.5}, {"id": "b", "size": null}, {"id": "c", "count": null}]);
  assert!(!map.has_column(0));
  things(&mut map, &given).unwrap();
  assert!(map.has_column(0) && !map.has_column(6));
  assert!(map.number(0, 0).to_bits() == 1.5_f64.to_bits() && map.number(1, 0).to_bits() == EMPTY.to_bits());
  assert!(
    map.number(2, 0).is_nan() && map.number(2, 5).is_nan(),
    "a count may not be empty"
  );
}

#[test]
fn rows_round_the_binary_product_at_a_half_step() {
  let mut layout = schema();
  layout["quantities"]["Length"]["m"] = json!(1_000_000);
  let mut map = Schema::read(&signed(layout).to_string()).and_then(Map::new).unwrap();
  // The same decimal half step can land on either side after scaling.
  // A whole count in the smallest unit preserves the intended rounding.
  for (unit, width, expected) in [
    ("um", 500.5, 501.0),
    ("mm", 0.5005, 500.0),
    ("m", 0.0005005, 500.0),
    ("um", 501.0, 501.0),
  ] {
    for sign in [-1.0, 1.0] {
      let rows =
        json!({"crs":"OGC:CRS84","units": {"thing": {"width": unit}}, "thing": [{"id": "a", "width": sign * width}]});
      edit(&mut map, &rows.to_string()).unwrap();
      assert_eq!(map.number(0, 4), sign * expected, "{rows}");
    }
  }
}

#[test]
fn a_quantity_comes_in_any_of_its_units() {
  let mut map = open();
  let given =
    json!({"crs":"OGC:CRS84","units": {"thing": {"width": "in"}}, "thing": [{"id": "a", "width": 0.5}, {"id": "b"}]});
  edit(&mut map, &given.to_string()).unwrap();
  assert!(near(map.number(0, 4), 12_700.0) && map.number(1, 4).is_nan());
  let broken =
    json!({"crs":"OGC:CRS84","units":{"thing":{"width":"ell"}},"thing":[{"id":"a","width":1,"count":2},{"id":"b"}]});
  edit(&mut map, &broken.to_string()).unwrap();
  assert_eq!(map.validation("").unwrap().findings.len(), 1);
  assert_eq!(map.validation("").unwrap().findings[0]["found"], "ell");
  assert_eq!(
    map.validation("").unwrap().findings[0]["expected"],
    "a unit of Length (um, mm, in)"
  );
  assert!(map.number(0, 4).is_nan());
  assert!(near(map.number(0, 5), 2.0));
  for (units, says) in [
    (
      json!({"thing": {"width": "mm", "breadth": "in"}}),
      "no property \"breadth\"",
    ),
    (json!({"thing": {"with": "mm"}}), "no property \"with\""),
    (json!({"thing": {"likes": "kg"}}), "thing.likes has no unit"),
  ] {
    let given = json!({"crs":"OGC:CRS84","units": units, "thing": [{"id": "a", "width": 1, "count": 2}]});
    let said = edit(&mut map, &given.to_string()).unwrap_err();
    assert!(said.contains(says), "{said}");
  }
}

#[test]
fn only_current_names_identify_tables_and_properties() {
  let mut map = open();
  assert!(edit(&mut map, r#"{"crs":"OGC:CRS84","item":[]}"#).is_err());
  things(&mut map, &json!([{"id":"a","breadth":1}])).unwrap();
  assert_eq!(
    map.validation("").unwrap().findings[0]["rule"],
    "schema.unknown_property"
  );
}

#[test]
fn a_dangling_link_leaves_other_reverse_lists_certain() {
  let mut layout = schema();
  let properties = layout["kinds"][2]["properties"].as_array_mut().unwrap();
  let mut another = properties[2].clone();
  another["number"] = json!(6);
  another["name"] = json!("elsewhere");
  properties.push(another);
  for (n, i) in [3, 6, 7, 8].into_iter().enumerate() {
    layout["kinds"][i]["properties"][0]["number"] = json!(7 + n);
  }
  let mut map = Schema::read(&signed(layout).to_string()).and_then(Map::new).unwrap();
  things(
    &mut map,
    &json!([{"id":"a", "likes":["b"], "elsewhere":["gone"]}, {"id":"b","likes":[]}, {"id":"c","likes":[]}]),
  )
  .unwrap();
  let b = map.ids.find("b").unwrap();
  let c = map.ids.find("c").unwrap();
  assert_eq!(map.validation("").unwrap().findings[0]["property"], "elsewhere");
  assert_eq!(map.blocked_link(b, 3), None);
  assert_eq!(map.links(b, 3), Some([map.ids.find("a").unwrap()].as_slice()));
  assert_eq!(map.links(c, 3), Some([].as_slice()));
  assert_eq!(map.blocked_link(c, 3), None);
}

#[test]
fn a_bad_target_stays_uncertain_when_either_row_is_rejected() {
  for reject_target in [false, true] {
    for source_sort in ["x", "invalid"] {
      let mut map = open();
      let rows = json!({
        "crs":"OGC:CRS84","left": [{"id":"wrong-kind", "plan":[0,0]}],
        "thing": [{"id":"from", "likes":["intended"], "sort":"x"}, {"id":"intended","likes":[]}],
      });
      edit(&mut map, &rows.to_string()).unwrap();
      let from = map.ids.find("from").unwrap();
      let intended = map.ids.find("intended").unwrap();
      assert_eq!(map.links(intended, 3), Some([from].as_slice()));
      let wrong = if reject_target {
        json!({"id":"wrong-kind", "plan":[0,91_000_000_000_i64]})
      } else {
        rows["left"][0].clone()
      };
      let damaged = json!({
        "crs":"OGC:CRS84","left": [wrong],
        "thing": [{"id":"from", "likes":["wrong-kind"], "sort":source_sort}],
      });
      edit(&mut map, &damaged.to_string()).unwrap();
      assert_eq!(map.kind(from), NOT_HERE, "{damaged}");
      assert_eq!(
        map.blocked_link(intended, 3),
        Some(("unknown_incoming", "from".into())),
        "{damaged}"
      );
    }
  }
}

#[test]
fn half_a_step_goes_away_from_zero() {
  let whole = [0.5, 1.5, -0.5, 0.499_999_999_999_999_94, -2.4].map(crate::rows::whole);
  assert!(
    whole
      .iter()
      .zip([1.0, 2.0, -1.0, 0.0, -2.0])
      .all(|(one, other)| near(*one, other))
  );
}

#[test]
fn reverse_counts_include_undrawn_sources() {
  use crate::session::{drop_map, link_at, link_count, links_to, read_status};

  let mut layout = schema();
  layout["kinds"][2]["is"] = json!(["has_point"]);
  layout["kinds"][8]["properties"][0]["required"] = json!(false);
  let mut map = Schema::read(&signed(layout).to_string()).and_then(Map::new).unwrap();
  things(
    &mut map,
    &json!([
      {"id":"p","plan":[0,0],"likes":[]},
      {"id":"a","likes":["p"]},
      {"id":"b","plan":null,"likes":["p"]}
    ]),
  )
  .unwrap();
  let handle = with(|s| s.hold_map(map));
  begin(0, -1);
  assert_eq!(link_count(0, 3), 2);
  for i in 0..2 {
    let owner = link_at(0, 3, i);
    assert_eq!(link_count(owner, 2), 1);
    assert_eq!(links_to(owner, 2, 0), 1);
  }
  assert_eq!(read_status(), 0);
  drop_map(handle);
}

#[test]
fn a_reverse_link_follows_an_edit() {
  let mut map = open();
  things(
    &mut map,
    &json!([{"id": "a", "likes": ["b"]}, {"id": "b", "likes": []}]),
  )
  .unwrap();
  assert_eq!(map.links(1, 3), Some(&[0][..]));
  let said = things(&mut map, &json!([{"id": "a", "likes": null}])).unwrap();
  assert_eq!(said, (vec![0, 1], vec![0]), "b changed as well");
  assert_eq!(map.links(1, 3), Some(&[][..]));
}

#[test]
fn a_thing_that_left_and_came_back_is_there_once() {
  let mut map = open();
  let given = json!([{"id": "a", "likes": ["b"]}, {"id": "b", "likes": []}]);
  things(&mut map, &given).unwrap();
  assert_eq!(
    gone(&mut map, &["a", "nobody"]),
    [0, 1],
    "only what was there, and what it linked to"
  );
  assert!(gone(&mut map, &["a"]).is_empty());
  assert_eq!(map.links(1, 3), Some(&[][..]));
  things(&mut map, &given).unwrap();
  assert_eq!(map.things(2).collect::<Vec<_>>(), [1, 0]);
  assert_eq!(map.links(1, 3), Some(&[0][..]));
}

#[test]
fn a_row_that_is_left_out_takes_the_old_one_off_the_map() {
  let mut map = open();
  let others = json!([{"id": "b", "likes": []}, {"id": "c", "likes": []}, {"id": "d", "likes": []}]);
  things(&mut map, &others).unwrap();
  things(&mut map, &json!([{"id": "a", "likes": ["b"]}])).unwrap();
  let a = map.ids.find("a").unwrap();
  // What it linked to has a link from something that nobody knows.
  for (to, linked) in [("c", [0, 1, 0]), ("d", [0, 0, 1])] {
    assert_eq!(map.kind(a) == NOT_HERE, to == "d");
    things(&mut map, &json!([{"id": "a", "plan": [5,5], "likes": [to]}])).unwrap();
    assert_eq!(map.kind(a), NOT_HERE);
    assert_eq!(
      map.validation("").unwrap().findings.len(),
      1,
      "said once, also when it comes again"
    );
    assert_eq!([0, 1, 2].map(|thing| map.links(thing, 3).unwrap().len()), linked);
  }
  gone(&mut map, &["a"]);
  assert!(map.validation("").unwrap().findings.is_empty());
  assert_eq!([0, 1, 2].map(|thing| map.links(thing, 3).unwrap().len()), [0; 3]);
}

#[test]
fn a_map_that_was_edited_is_like_a_new_one() {
  let (mut edited, mut new) = (open(), open());
  things(&mut edited, &json!([{"id": "a", "likes": ["b"]}, {"id": "b"}])).unwrap();
  draw(&mut edited, "line", "c", &[[0.0, 0.0], [1.0, 0.0]]);
  gone(&mut edited, &["a", "b"]);
  draw(&mut new, "line", "c", &[[0.0, 0.0], [1.0, 0.0]]);
  assert_eq!([edited.has_column(2), new.has_column(2)], [false; 2]);
}

#[test]
fn a_bad_row_leaves_its_neighbour_and_identifies_the_cell() {
  for (key, value) in [
    ("size", json!("text")),
    ("size", json!(true)),
    ("count", json!(1.5)),
    ("sort", json!(1)),
    ("sort", json!("z")),
    ("likes", json!([1])),
    ("liked_by", json!(["a"])),
    ("weight", json!(1)),
    ("width", json!(1)),
    ("id", json!(1)),
    ("at", json!([[1.5, 2]])),
    ("junk", json!([1])),
  ] {
    let mut map = open();
    let given = json!([{"id":"bad",key:value},{"id":"a","size":1}]);
    things(&mut map, &given).unwrap();
    let problems = map.validation("").unwrap().findings;
    assert_eq!(problems.len(), 1, "{given}");
    let p = &problems[0];
    assert_eq!(p["kind"], "thing");
    assert_eq!(p["property"], key, "{p}");
    assert_eq!(p["found"], value);
    assert!(p["expected"].is_string());
    let good: Vec<_> = map.things(2).collect();
    assert_eq!(good.len(), 1);
    assert!(near(map.number(good[0], 0), 1.0));
  }
}

#[test]
fn integer_diagnostics_cross_json_without_rounding() {
  let mut map = open();
  let numbers = json!([
    9_007_199_254_740_991_i64,
    9_007_199_254_740_993_i64,
    -9_007_199_254_740_993_i64,
    u64::MAX
  ]);
  things(&mut map, &json!([{"id":"A", "count":numbers}])).unwrap();
  let problems = map.validation("").unwrap().findings;
  assert_eq!(
    problems[0]["found"],
    json!([
      9_007_199_254_740_991_i64,
      "9007199254740993",
      "-9007199254740993",
      "18446744073709551615"
    ])
  );
  assert!(problems[0]["detail"].as_str().unwrap().contains(&numbers.to_string()));
}

#[test]
fn a_diagnostic_uses_the_same_property_order_in_every_host() {
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","thing":[{"id":"A","zzz":0,"aaa":{"z":1,"a":2}}]}"#,
  )
  .unwrap();
  let problems = map.validation("").unwrap().findings;
  assert_eq!(problems[0]["property"], "aaa");
  assert!(problems[0]["detail"].as_str().unwrap().contains(r#"{"a":2,"z":1}"#));
}

#[test]
fn the_diagnostic_text_identifies_the_row_on_its_own() {
  let mut map = open();
  things(
    &mut map,
    &json!([{"id":"A", "count":1}, {"id":"B", "count":1.5}, {"count":2}]),
  )
  .unwrap();
  let problems = map.validation("").unwrap().findings;
  assert_eq!(
    problems[1]["detail"],
    "thing row 2 (id \"B\") was left out. It has 1.5 for count. Expected a whole number with magnitude below 2^53."
  );
  assert_eq!(
    problems[0]["detail"],
    "thing row 3 was left out. It has null for id. Expected a text id."
  );
}

#[test]
fn neither_copy_wins() {
  let mut map = open();
  things(&mut map, &json!([{"id":"a"},{"id":"a"}])).unwrap();
  assert_eq!(map.things(2).count(), 0);
  assert_eq!(map.validation("").unwrap().findings.len(), 2);
}

#[test]
fn a_bad_header_changes_nothing() {
  let mut map = open();
  things(&mut map, &json!([{"id":"a","size":1}])).unwrap();
  for (rows, says) in [
    (json!({"crs":"OGC:CRS84","thing":{"id":"a"}}), "write a list"),
    (
      json!({"crs":"OGC:CRS84","tree": []}),
      "no kind \"tree\" among line, ring, thing, left, right",
    ),
    (
      json!({"crs":"OGC:CRS84","both": [{"id": "a"}]}),
      "Choose a concrete kind for \"both\" from left, right",
    ),
    (json!({"crs":"OGC:CRS84","item": [{"id": "a"}]}), "no kind \"item\""),
    (json!({"crs":"OGC:CRS84","removed": [1]}), "an id is a text"),
    (json!([]), "these are no rows"),
  ] {
    let said = edit(&mut map, &rows.to_string()).unwrap_err();
    assert!(said.contains(says), "{said}");
    assert!(near(map.number(0, 0), 1.0));
  }
}

#[test]
fn a_column_that_comes_later_is_not_known_for_the_others() {
  let mut map = open();
  things(&mut map, &json!([{"id": "a"}, {"id": "b"}])).unwrap();
  things(&mut map, &json!([{"id": "a", "size": 1}])).unwrap();
  assert!(map.number(1, 0).is_nan());
}

#[test]
fn an_edit_of_nothing_changes_nothing() {
  let mut map = open();
  things(&mut map, &json!([{"id": "a", "likes": ["b"]}, {"id": "b"}])).unwrap();
  assert_eq!(edit(&mut map, r#"{"crs":"OGC:CRS84"}"#).unwrap(), (vec![], vec![]));
}

#[test]
fn link_diagnostics_keep_the_input_row_after_skips_and_edits() {
  let mut map = open();
  things(&mut map, &json!([7, {"id":"S","likes":["P"]}])).unwrap();
  assert_eq!(map.validation("").unwrap().findings[1]["row"], 2);
  things(&mut map, &json!([{"id":"P"}])).unwrap();
  assert_eq!(map.validation("").unwrap().findings.len(), 1);
  edit(&mut map, r#"{"crs":"OGC:CRS84","removed":["P"]}"#).unwrap();
  assert_eq!(map.validation("").unwrap().findings[1]["row"], 2);
  things(&mut map, &json!([{"id":"S","likes":["P"]}])).unwrap();
  assert_eq!(map.validation("").unwrap().findings[1]["row"], 1);
}

#[test]
fn a_base_kind_cannot_supply_rows_even_with_a_single_concrete_kind() {
  let mut layout = schema();
  layout["kinds"]
    .as_array_mut()
    .unwrap()
    .retain(|kind| kind["name"] != "right");
  let schema = Schema::read(&signed(layout).to_string()).unwrap();
  assert_eq!(
    schema.kind("both").unwrap_err(),
    "Choose a concrete kind for \"both\" from left."
  );
}

#[test]
fn a_schema_of_another_form_is_refused() {
  let mut other = schema();
  other["format"] = json!(1);
  assert!(
    Schema::read(&other.to_string())
      .unwrap_err()
      .contains("cannot read format 1")
  );
  let mut other = schema();
  other["kinds"][2]["properties"][1]["number"] = json!(7);
  assert!(
    Schema::read(&other.to_string())
      .unwrap_err()
      .contains("does not belong")
  );
  assert!(
    Schema::read(&signed(other).to_string())
      .unwrap_err()
      .contains("thing.sort")
  );
}

#[test]
fn an_area_does_not_hold_the_other_side_of_the_earth() {
  let mut map = open();
  draw(&mut map, "ring", "ring", &[[-9.0, -9.0], [9.0, -9.0], [0.0, 9.0]]);
  let there = drawn_at(-10.0, -160.0, 0.0, [0.0, 0.0]).unwrap();
  assert!(!holds(&map, 0, &there));
}

#[test]
fn places_near_a_pole_are_right_or_refused() {
  let (home, far) = (
    drawn_at(88.9, 30.0, 0.0, [0.0, 0.0]),
    drawn_at(88.9, 30.0, 0.0, [900.0, 1200.0]),
  );
  let (home, far) = (home.unwrap(), far.unwrap());
  assert!(near(Home::at(&home).distance_um(&home, &far) / 1e6, 1500.0));
  assert!(drawn_at(89.5, 30.0, 0.0, [0.0, 0.0]).is_none() && drawn_at(f64::NAN, 0.0, 0.0, [0.0, 0.0]).is_none());
}

#[test]
fn what_has_no_place_gives_no_answer() {
  let mut map = open();
  draw(&mut map, "line", "a", &[[0.0, 0.0], [30.0, 0.0]]);
  things(&mut map, &json!([{"id": "t"}])).unwrap();
  assert!(size_m2(&map, 1).is_none() && size_m2(&map, 99).is_none());
  with(|session| session.hold_map(map));
  begin(0, -1);
  assert!(line_length(1).is_nan());
  assert_eq!(line_nearest(1, place_at(10.0, 20.0, 0.0, 0.0, 0.0)), -1);
}

#[test]
fn a_number_of_an_earlier_judgement_finds_nothing() {
  let mut map = open();
  draw(&mut map, "line", "a", &[[0.0, 0.0], [30.0, 0.0]]);
  with(|session| session.hold_map(map));
  begin(0, -1);
  let old = place_at(10.0, 20.0, 0.0, 0.0, 0.0);
  begin(0, -1);
  let new = place_at(10.0, 20.0, 0.0, 5.0, 0.0);
  assert!(place_lat_ndeg(old).is_nan() && place_distance(old, new).is_nan());
  assert_eq!(line_nearest(0, old), -1);
  with(|session| assert_eq!(session.map().unwrap().things(0).count(), 1));
  assert!(!place_lat_ndeg(new).is_nan(), "reading a list keeps what was measured");
}

#[test]
fn a_list_lasts_until_the_next_judgement() {
  begin(0, -1);
  let (one, other) = (list_new(), list_new());
  assert_eq!(
    (list_add(one, 4.5), list_add(one, f64::INFINITY), list_add(other, -1.0)),
    (1, 2, 1)
  );
  assert_eq!((list_add(one, f64::NAN), list_add(other + 1, 1.0)), (-1, -1));
  assert_eq!((list_count(one), list_count(other), list_count(-1)), (2, 1, -1));
  assert_eq!(
    (list_at(one, 0), list_at(one, 1), list_at(other, 0)),
    (4.5, f64::INFINITY, -1.0)
  );
  assert!(list_at(one, 2).is_nan() && list_at(one, -1).is_nan() && list_at(other + 1, 0).is_nan());
  begin(0, -1);
  assert!(list_new() > other);
  assert_eq!((list_count(one), list_add(one, 1.0)), (-1, -1));
}

#[test]
fn only_bad_positions_are_omitted() {
  let mut map = open();
  edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"id":"a","plan":[2,1]}]}"#).unwrap();
  edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"id":"z","plan":[1,-0]}]}"#).unwrap();
  assert_eq!(map.position(1, 0).unwrap().lat_ndeg, 0);
  for rows in [
    r#"{"crs":"OGC:CRS84","left":[{"id":"b","plan":[1,-0.5]}]}"#,
    r#"{"crs":"OGC:CRS84","left":[{"id":"b","plan":null}]}"#,
    r#"{"crs":"OGC:CRS84","left":[{"id":"b","plan":[4,3,1]}]}"#,
    r#"{"crs":"OGC:CRS84","left":[{"id":"b","malformed":true}]}"#,
    r#"{"crs":"OGC:CRS84","removed":["b"],"left":[[]]}"#,
  ] {
    edit(&mut map, rows).unwrap();
    assert_eq!(map.validation("").unwrap().findings.len(), 1, "{rows}");
    assert_eq!(map.position(0, 0).unwrap().lat_ndeg, 1);
    assert_eq!(map.position(0, 0).unwrap().lon_ndeg, 2);
  }
  assert!(edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"id":"b","plan":[4,3]}]} {}"#).is_err());
  assert_eq!(map.validation("").unwrap().findings.len(), 1);
}

#[test]
fn one_known_source_does_not_complete_a_reverse_list() {
  for cardinality in ["one", "several"] {
    let mut layout = schema();
    layout["kinds"][2]["properties"][2]["link"] = json!(cardinality);
    let mut map = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
    things(
      &mut map,
      &json!([{"id":"P","likes":[]},{"id":"S1","likes":"P"},{"id":"S2"}]),
    )
    .unwrap();
    let post = map.ids.find("P").unwrap();
    assert_eq!(map.blocked_link(post, 3), Some(("unknown_incoming", "S2".into())));
    assert_eq!(map.links(post, 3), None);
    things(&mut map, &json!([{"id":"S2","likes":[]}])).unwrap();
    assert_eq!(map.blocked_link(post, 3), None);
    assert_eq!(map.links(post, 3), Some([map.ids.find("S1").unwrap()].as_slice()));
  }
}

#[test]
#[cfg(not(target_arch = "wasm32"))]
fn readers_share_the_index_but_make_their_own_lines() {
  let mut map = open();
  edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"id":"A","plan":[1,2]}]}"#).unwrap();
  let (number, loan, tree) = with(|s| {
    let number = s.hold_map(map);
    let tree = std::ptr::from_ref(s.map().unwrap().tree()).addr();
    (number, s.share().unwrap(), tree)
  });
  std::thread::scope(|scope| {
    for _ in 0..2 {
      scope.spawn(|| {
        with(|s| {
          s.hold_shared(&loan);
          assert!(s.map_mut().is_none());
          assert_eq!(std::ptr::from_ref(s.map().unwrap().tree()).addr(), tree);
        });
        assert_eq!(crate::session::line_new(), crate::made::FIRST as i32);
        // Thread-local destructors may run after the scope returns.
        crate::session::drop_map(crate::session::selected());
      });
    }
  });
  with(|s| {
    assert!(s.map_mut().is_none());
    drop(loan);
    assert!(s.map_mut().is_some());
    s.drop_map(number);
  });
}

#[test]
fn lengths_and_surveys_follow_table_rows_through_replacement_and_removal() {
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","left":[{"id":"P","plan":[0,0]},{"id":"Q","plan":[1,2]}]}"#,
  )
  .unwrap();
  let initial = r#"{"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,1],[1000,0,2]]},{"id":"B","plan":[[0,0,3],[3000,0,4]]}]}"#;
  edit(&mut map, initial).unwrap();
  let id = |name| map.ids.find(name).unwrap();
  let (a, b, p, q) = (id("A"), id("B"), id("P"), id("Q"));
  for point in [p, q] {
    let plan = map.geometry(point, 9).unwrap();
    assert_eq!(plan.length_um(), 0.);
    assert_eq!(plan.height_um(0), None);
  }
  let length = map.geometry(b, 7).unwrap().length_um();
  assert!(map.geometry(a, 7).unwrap().length_um() < length);
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","removed":["A"],"line":[{"id":"B","plan":[[0,0,5],[3000,0,6]]}]}"#,
  )
  .unwrap();
  assert!(map.geometry(a, 7).is_none());
  let edited = map.geometry(b, 7).unwrap();
  assert_eq!(edited.length_um(), length);
  assert_eq!(edited.height_um(1), Some(6000));
  edit(&mut map, initial).unwrap();
  assert_eq!(map.geometry(a, 7).unwrap().height_um(0), Some(1000));
  assert_eq!(map.geometry(b, 7).unwrap().height_um(0), Some(3000));
}

#[test]
fn out_of_grid_survey_omits_only_the_bad_row() {
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,-9223372036854775808,0],[1000,0,0]]},
    {"id":"B","plan":[[0,0,0],[1000,0,0]]}]}"#,
  )
  .unwrap();
  assert_eq!(map.things(0).count(), 1);
  assert_eq!(map.ecef(map.ids.find("B").unwrap()).len(), 2);
  let bad = &map.validation("").unwrap().findings[0];
  assert_eq!(bad["row"], 1);
  assert!(bad["detail"].as_str().unwrap().contains("latitude"));
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","line":[{"id":"A","plan":[[0,0,0],[1000,0,0]]}]}"#,
  )
  .unwrap();
  assert!(map.validation("").unwrap().findings.is_empty());
}

#[test]
fn out_of_grid_window_refuses_the_whole_edit() {
  let mut map = open();
  let raw =
    r#"{"crs":"OGC:CRS84","covers":{"shell":[[0,-9223372036854775808],[10000,0],[0,10000]]},"thing":[{"id":"A"}]}"#;
  assert!(edit(&mut map, raw).unwrap_err().contains("latitude"));
  assert_eq!(map.ids.count(), 0);
  edit(&mut map, &raw.replace("-9223372036854775808", "0")).unwrap();
  assert_eq!(map.things(2).count(), 1);
}

#[test]
fn out_of_grid_native_column_never_reaches_the_frame() {
  let mut map = open();
  let mut batch = crate::map::Batch {
    kind: 3,
    ids: vec!["P"],
    starts: vec![0, 1],
    lon_ndeg: vec![0],
    lat_ndeg: vec![i64::MIN],
    ..Default::default()
  };
  map.add(&batch).unwrap();
  assert_eq!(map.things(3).count(), 0);
  assert!(
    map.validation("").unwrap().findings[0]["detail"]
      .as_str()
      .unwrap()
      .contains("latitude")
  );
  batch.lat_ndeg[0] = 0;
  map.add(&batch).unwrap();
  map.connect();
  assert!(map.validation("").unwrap().findings.is_empty());
  assert_eq!(map.subjects(&[3]), [0]);
}

#[test]
fn typed_replacements_keep_only_current_rejections() {
  use crate::map::{Batch, Cells, Text};

  let mut map = open();
  let mut batch = Batch {
    kind: 2,
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells: vec![(1, Cells::Texts(vec![Text::Is("bad"), Text::Is("bad")]))],
    ..Batch::default()
  };
  map.add(&batch).unwrap();
  map.connect();
  batch.ids[1] = "A";
  assert!(map.add(&batch).is_err());
  assert_eq!(map.validation("").unwrap().findings.len(), 2);

  batch.ids.pop();
  batch.starts.pop();
  batch.cells[0].1 = Cells::Texts(vec![Text::Is("worse")]);
  map.add(&batch).unwrap();
  map.connect();
  let findings = map.validation("").unwrap().findings;
  assert_eq!(findings.len(), 2);
  assert_eq!(findings[0]["found"], "worse");

  batch.cells[0].1 = Cells::Texts(vec![Text::Is("x")]);
  map.add(&batch).unwrap();
  map.connect();
  let findings = map.validation("").unwrap().findings;
  assert_eq!(findings.len(), 1);
  assert_eq!(findings[0]["key"], "schema.invalid_choice/B@sort");
  assert_eq!(map.subjects(&[2]), [0, 1]);
}

#[test]
fn a_typed_target_repair_restores_the_hidden_source() {
  use crate::map::{Batch, Cells};

  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","left":[{"id":"B","plan":[0,0]}],"thing":[{"id":"A","likes":["B"]}]}"#,
  )
  .unwrap();
  assert_eq!(
    map.validation("").unwrap().findings[0]["rule"],
    "schema.wrong_link_kind"
  );
  let a = map.ids.find("A").unwrap();
  let b = map.ids.find("B").unwrap();
  map
    .add(&Batch {
      kind: 2,
      ids: vec!["B"],
      starts: vec![0, 0],
      cells: vec![(2, Cells::Links(vec![Some((0, 0))], vec![]))],
      ..Batch::default()
    })
    .unwrap();
  map.connect();
  assert!(map.validation("").unwrap().findings.is_empty());
  assert_eq!(map.subjects(&[2]), [a, b]);
  assert_eq!(map.links(b, 3), Some([a].as_slice()));
}

#[test]
fn a_source_changes_with_the_first_target_it_misses() {
  let mut map = open();
  let rows = r#"{"crs":"OGC:CRS84","left":[],"right":[],"line":[],"thing":[
    {"id":"S","likes":["P","Q"]},{"id":"P","likes":[]},{"id":"T","likes":["Q"]}]}"#;
  edit(&mut map, rows).unwrap();
  let [s, p, q, t] = ["S", "P", "Q", "T"].map(|id| map.ids.find(id).unwrap());
  assert_eq!(map.blocked_link(s, 2), Some(("missing_thing", "Q".into())));
  // T misses Q as before, so nobody has to look at it again.
  let (changed, _) = edit(&mut map, r#"{"crs":"OGC:CRS84","removed":["P"]}"#).unwrap();
  assert!(changed.contains(&s) && !changed.contains(&t));
  assert_eq!(map.blocked_link(s, 2), Some(("missing_thing", "P".into())));
  let (changed, _) = edit(&mut map, r#"{"crs":"OGC:CRS84","thing":[{"id":"P","likes":[]}]}"#).unwrap();
  assert!(changed.contains(&p) && changed.contains(&s) && !changed.contains(&t));
  let (changed, _) = edit(&mut map, r#"{"crs":"OGC:CRS84","thing":[{"id":"Q","likes":[]}]}"#).unwrap();
  assert!([s, q, t].iter().all(|one| changed.contains(one)));
  assert_eq!(map.blocked_link(s, 2), None);
}

#[test]
fn repeated_names_refuse_the_edit_before_any_row_is_changed() {
  let mut map = open();
  edit(&mut map, r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":10}]}"#).unwrap();
  let before = map.snapshot().unwrap();
  for (raw, name) in [
    (r#""thing":[],"thing":[{"id":"A","size":250}]"#, "thing"),
    (r#""line":[],"line":[]"#, "line"),
    (r#""crs":"OGC:CRS84""#, "crs"),
    (r#""left":[{"id":"b","plan":null,"plan":[4,3]}]"#, "plan"),
    (r#""thing":[{"id":"a","\u0069d":"b"}]"#, "id"),
    (r#""thing":[{"id":"a","likes":[],"likes":["b"]}]"#, "likes"),
    (r#""units":{"thing":{"width":"mm","width":"in"}}"#, "width"),
    (r#""covers":{"kinds":{"left":"world","left":"world"}}"#, "left"),
    (r#""removed":["A"],"removed":[]"#, "removed"),
    (r#""removed":["A","A"]"#, "A"),
  ] {
    let text = format!(r#"{{"crs":"OGC:CRS84",{raw}}}"#);
    let error = edit(&mut map, &text).unwrap_err();
    assert!(error.contains(name) && error.contains("once"), "{error}");
    assert_eq!(map.snapshot().unwrap(), before);
  }
  edit(&mut map, r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":250}]}"#).unwrap();
  assert_eq!(map.number(map.ids.find("A").unwrap(), 0), 250.0);
}

#[test]
fn repeated_columns_are_refused_before_inserting_rows() {
  let mut map = open();
  let mut batch = crate::map::Batch {
    kind: 2,
    ids: vec!["N"],
    starts: vec![0, 0],
    cells: vec![
      (0, crate::map::Cells::Numbers(vec![10.])),
      (0, crate::map::Cells::Numbers(vec![250.])),
    ],
    ..Default::default()
  };
  let error = map.add(&batch).unwrap_err();
  assert!(error.contains("thing.size") && error.contains("once"), "{error}");
  assert_eq!(map.ids.count(), 0);
  batch.cells.pop();
  map.add(&batch).unwrap();
  assert_eq!(map.number(0, 0), 10.);
}

#[test]
fn schema_kind_and_column_names_are_unambiguous() {
  for (pointer, name) in [("/kinds/1/name", "line"), ("/kinds/2/properties/1/name", "size")] {
    let mut layout = schema();
    *layout.pointer_mut(pointer).unwrap() = json!(name);
    let why = Schema::read(&signed(layout).to_string()).unwrap_err();
    assert!(why.contains("once") && why.contains(name), "{why}");
  }
  Schema::read(&schema().to_string()).unwrap();
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn table_load_commits_once_and_preserves_rowless_state() {
  use std::sync::Arc;

  use crate::map::{ABSENT, Batch};
  use crate::session::line_new;

  let mut map = open();
  edit(&mut map, r#"{"crs":"OGC:CRS84","right":[],"thing":[]}"#).unwrap();
  let schema = Arc::clone(&map.schema);
  let text = map.texts.number("garden");
  let edit = map.edit;
  let before = map.snapshot().unwrap();
  // Make the empty spatial index before there is any drawing to find.
  map.tree();
  let slot = with(|s| s.hold_map(map));
  let scratch = line_new();
  let list = list_new();
  list_add(list, 7.0);
  let mut path = Batch {
    kind: 0,
    ids: vec!["A"],
    starts: vec![0, 2],
    lon_ndeg: vec![0, 10_000],
    lat_ndeg: vec![0, 0],
    ..Batch::default()
  };
  path.survey.heights = vec![1000, ABSENT];
  let short = Batch {
    kind: 3,
    ids: vec!["B"],
    starts: vec![0],
    ..Batch::default()
  };
  let batches = [path, short];
  let retained = |map: &Map| {
    assert!(Arc::ptr_eq(&map.schema, &schema));
    assert_eq!(map.texts.name(text), "garden");
    assert_eq!(map.edit, edit);
    assert_eq!(map.missing_table(4), None);
    assert_eq!(map.missing_table(2), None);
    assert_eq!(map.missing_table(3), Some("left"));
  };
  let (stamp, epoch) = with(|s| {
    let before_stamp = (s.map_stamp(), s.map_epoch());
    let loan = s.share().unwrap();
    assert!(s.load_tables(&batches[..1]).unwrap_err().contains("shared"));
    drop(loan);
    assert!(s.load_tables(&batches).unwrap_err().contains("length"));
    assert_eq!((s.map_stamp(), s.map_epoch()), before_stamp);
    let map = s.map().unwrap();
    retained(map);
    assert_eq!(map.snapshot().unwrap(), before);
    assert!(map.made.get(scratch as u32).is_some());
    before_stamp
  });
  assert_eq!(list_at(list, 0), 7.);
  with(|s| {
    let map = s.load_tables(&batches[..1]).unwrap();
    retained(map);
    assert!(map.made.get(scratch as u32).is_none());
    let a = map.ids.find("A").unwrap();
    assert_eq!(map.kind(a), 0);
    assert_eq!(map.source_row(a), Some(1));
    assert_eq!(map.position(a, 1).unwrap().lon_ndeg, 10_000);
    assert_eq!(map.height_um(a, 0), Some(1000));
    assert_eq!(map.height_um(a, 1), None);
    assert_eq!(map.tree().around(map.ecef(a), 0.), vec![a]);
    let after = map.snapshot().unwrap();
    assert_eq!(s.map_stamp(), (slot, stamp.1 + 1));
    assert_eq!(s.map_epoch(), epoch + 1);
    assert!(s.load_tables(&[]).unwrap_err().contains("fresh map"));
    assert_eq!(s.map().unwrap().snapshot().unwrap(), after);
    assert_eq!(s.map_stamp(), (slot, stamp.1 + 1));
    assert_eq!(s.map_epoch(), epoch + 1);
    assert_eq!(s.selected(), slot);
  });
  assert_eq!(list_count(list), -1);
  crate::session::drop_map(slot);
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn table_load_keeps_the_whole_maps_evidence_on_a_piece() {
  use crate::map::{Batch, Cells, Incomplete};
  let mut map = open();
  map.piece_columns = vec![true, false, true, true, false, true];
  map.incomplete.insert(3, Incomplete::Incoming("B".into()));
  let columns = map.piece_columns.clone();
  let incoming = map.incomplete.clone();
  let mut session = crate::session::Session::default();
  session.hold_map(map);
  let mut thing = Batch {
    kind: 2,
    ids: vec!["A"],
    starts: vec![0, 0],
    cells: vec![(2, Cells::Links(vec![], vec![]))],
    ..Batch::default()
  };
  assert!(session.load_tables(std::slice::from_ref(&thing)).is_err());
  assert_eq!(session.map().unwrap().piece_columns, columns);
  assert_eq!(session.map().unwrap().incomplete, incoming);
  thing.cells[0].1 = Cells::Links(vec![Some((0, 0))], vec![]);
  let loaded = session.load_tables(&[thing]).unwrap();
  assert_eq!(loaded.piece_columns, columns);
  assert_eq!(loaded.incomplete, incoming);
  assert_eq!(loaded.blocked_incoming(0, 3), Some(("unknown_incoming", "B".into())));
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn a_second_table_load_leaves_live_rows_rejections_and_readings_intact() {
  use crate::map::{Batch, Cells, Text};

  let map = open();
  // The rejected line makes the next line's source row differ from its
  // storage row. A long plan also lets us exercise the projection cache.
  let mut paths = Batch {
    kind: 0,
    ids: vec!["short", "path"],
    starts: vec![0, 1, 17],
    lat_ndeg: vec![0; 17],
    lon_ndeg: (0..17).map(|i| i * 1000).collect(),
    ..Batch::default()
  };
  let plan = map.schema.of(0).find(|p| p.geometry()).unwrap();
  paths
    .survey
    .fail(1, "path", plan, Some((0, 16, Value::Null)), "Missing heights".into());
  let things = Batch {
    kind: 2,
    ids: vec!["A", "B"],
    starts: vec![0, 0, 0],
    cells: vec![
      (0, Cells::Numbers(vec![7., 8.])),
      (1, Cells::Texts(vec![Text::Is("x"), Text::Is("y")])),
      (2, Cells::Links(vec![Some((0, 1)), Some((1, 0))], vec!["B"])),
    ],
    ..Batch::default()
  };
  let mut session = crate::session::Session::default();
  session.hold_map(map);
  let map = session.load_tables(&[paths, things]).unwrap();
  let path = map.ids.find("path").unwrap();
  let a = map.ids.find("A").unwrap();
  let b = map.ids.find("B").unwrap();
  let from = drawn_at(0., 0., 0., [0., 0.]).unwrap();
  nearest(map, &Home::at(&from), path, &from).unwrap();
  let snapshot = map.snapshot().unwrap();
  let check = |map: &Map| {
    assert_eq!(map.source_row(path), Some(2));
    assert_eq!(map.omitted[0].id, "short");
    assert_eq!(map.validation("").unwrap().findings.len(), 2);
    assert_eq!(map.number(a, 0), 7.);
    assert_eq!(map.texts.name(map.text(b, 1)), "y");
    assert_eq!(map.links(a, 2).unwrap(), [b]);
    assert_eq!(map.links(b, 3).unwrap(), [a]);
    assert!(map.projected.borrow().is_some());
    assert_eq!(map.snapshot().unwrap(), snapshot);
  };
  check(map);
  assert!(session.load_tables(&[]).unwrap_err().contains("fresh map"));
  check(session.map().unwrap());
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn table_load_reads_coordinates_only_after_headers_and_stops_at_the_first_error() {
  use crate::map::{Batch, Survey};
  let mut map = open();
  edit(&mut map, r#"{"crs":"OGC:CRS84","right":[]}"#).unwrap();
  let before = map.snapshot().unwrap();
  let mut session = crate::session::Session::default();
  session.hold_map(map);
  let stamp = session.map_stamp();
  let header = |kind, id| Batch {
    kind,
    ids: vec![id],
    ..Batch::default()
  };
  let unread = |_| panic!("coordinates requested after a bad header");
  for last in [header(3, "L"), header(0, "L"), header(255, "B"), header(3, "bad id")] {
    assert!(
      session
        .try_load(|m| m.with_tables(vec![header(0, "L"), last], unread))
        .is_err()
    );
  }
  let mut read = Vec::new();
  let tables = || vec![header(0, "L"), header(3, "P"), header(4, "Q")];
  let line = || (vec![0, 2], vec![0, 0], vec![0, 1000], Survey::default());
  let error = session.try_load(|m| {
    m.with_tables(tables(), |i| {
      read.push(i);
      if i == 1 {
        return Err("short buffer".into());
      }
      Ok(line())
    })
  });
  assert_eq!(error.unwrap_err(), "short buffer");
  assert_eq!(read, [0, 1]);
  assert_eq!(session.map_stamp(), stamp);
  assert_eq!(session.map().unwrap().snapshot().unwrap(), before);
  session
    .try_load(|m| {
      m.with_tables(tables(), |i| {
        if i == 0 {
          return Ok(line());
        }
        Ok((vec![0, 1], vec![0], vec![1000], Survey::default()))
      })
    })
    .unwrap();
  assert_eq!(session.map().unwrap().ids.count(), 3);
  assert_eq!(session.map_stamp().1, stamp.1 + 1);
  assert!(
    session
      .try_load(|_| panic!("a populated map cannot be loaded again"))
      .is_err()
  );
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn table_load_connects_batches_once_and_counts_source_rows_across_them() {
  use crate::map::{Batch, Cells};
  let row = |id, target| Batch {
    kind: 2,
    ids: vec![id],
    starts: vec![0, 0],
    cells: vec![(2, Cells::Links(vec![Some((0, 1))], vec![target]))],
    ..Batch::default()
  };
  let mut session = crate::session::Session::default();
  session.hold_map(open());
  let stamp = session.map_stamp();
  let mut batches = [row("A", "B"), row("B", "C"), row("A", "A")];
  let error = session.load_tables(&batches).unwrap_err();
  assert!(error.contains("row 3") && error.contains("A appears twice"), "{error}");
  assert_eq!(session.map_stamp(), stamp);
  assert_eq!(session.map().unwrap().ids.count(), 0);
  batches[2] = row("C", "A");
  let map = session.load_tables(&batches).unwrap();
  for (i, id) in ["A", "B", "C"].into_iter().enumerate() {
    let t = map.ids.find(id).unwrap();
    assert_eq!(map.source_row(t), Some(i + 1));
    assert_eq!(map.links(t, 2).unwrap(), &[(t + 1) % 3]);
    assert_eq!(map.links(t, 3).unwrap(), &[(t + 2) % 3]);
  }
  assert_eq!(session.map_stamp().1, stamp.1 + 1);
}

#[test]
fn whole_decimals_in_both_line_readers_and_recovered_rows() {
  for extra in ["", r#","units":{}"#] {
    let mut map = open();
    let text = format!(
      r#"{{"crs":"OGC:CRS84","line":[
      {{"id":"E","plan":[[-0.0,0,0.0],[9e4,0.0,2000.0]]}},
      {{"id":"F","plan":[[0,0,0],[90000,0,2000]]}}]{extra}}}"#
    );
    edit(&mut map, &text).unwrap();
    assert!(map.validation("").unwrap().findings.is_empty());
    for id in ["E", "F"] {
      let t = map.ids.find(id).unwrap();
      assert_eq!(map.position(t, 1).unwrap().lon_ndeg, 90000);
      let line = map.geometry(t, 7).unwrap();
      assert_eq!(line.height_um(0), Some(0));
      assert_eq!(line.height_um(1), Some(2_000_000));
    }
  }
  let mut map = open();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","line":[
    {"id":"E","plan":[[0,0,null],[90000,0,2000.5]]},
    {"id":"F","plan":[[0,0,-0.5],[90000,0,1]]}
  ]}"#,
  )
  .unwrap();
  let problems = map.validation("").unwrap().findings;
  assert_eq!(problems.len(), 2);
  assert_eq!(problems[0]["key"], "schema.height/E@plan");
  assert_eq!(problems[0]["found"], 1);
  assert_eq!(problems[0]["at"]["lon_ndeg"], 90000);
  assert_eq!(problems[0]["detail"], "vertex 1 has an invalid height in mm");
  assert_eq!(problems[1]["detail"], "vertex 0 has an invalid height in mm");
}

#[test]
fn whole_decimals_in_required_counts_and_coverage() {
  let mut layout = schema();
  let count = &mut layout["kinds"][2]["properties"][5];
  count["required"] = json!(true);
  count["severity"] = json!("error");
  let mut map = Schema::read(&signed(layout).to_string()).and_then(Map::new).unwrap();
  let rows = r#"{"crs":"OGC:CRS84","thing":[
    {"id":"a","count":9007199254740991.0},{"id":"b","count":-2e0},
    {"id":"c","count":9007199254740992.0},{"id":"d","count":false},
    {"id":"e","count":1.0000000000000002},{"id":"f","count":"1.0"}],
    "covers":{"shell":[[0.0,0],[90000,0.0],[0,90000.0]],
    "kinds":{"left":{"shell":[[0,0],[90000.0,0],[0,90000]]}}}}"#;
  edit(&mut map, rows).unwrap();
  assert_eq!(map.number(map.ids.find("a").unwrap(), 5), 9007199254740991.);
  assert_eq!(map.number(map.ids.find("b").unwrap(), 5), -2.);
  let problems = map.validation("").unwrap().findings;
  assert_eq!(problems.len(), 4);
  assert!(problems.iter().all(|p| p["rule"] == "schema.required"));
  assert!(edit(&mut map, &rows.replace("90000.0", "90000.5")).is_err());
}
