//! Invented maps near the equator. One grid step is about 1.1 metres.
use serde_json::{Value, json};

use crate::pieces::{Cuts, Rows};

pub struct Random(pub u64);

pub fn at(y: i64, x: i64) -> [i64; 2] {
  [y * 10_000, x * 10_000]
}

impl Random {
  fn below(&mut self, n: i64) -> i64 {
    self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1);
    (self.0 >> 32) as i64 % n
  }

  fn point(&mut self) -> [i64; 2] {
    at(self.below(101), self.below(101))
  }

  pub fn cuts(&mut self) -> Cuts {
    [0, 1].map(|_| {
      let mut cuts: Vec<_> = (0..1 + self.below(3)).map(|_| (10 + self.below(81)) * 10_000).collect();
      cuts.sort_unstable();
      cuts.dedup();
      cuts
    })
  }

  pub fn map(&mut self, cuts: &Cuts) -> Rows {
    let mut rows = Rows::new();
    let mut add = |kind, row: Value| {
      let id = row["id"].as_str().unwrap().to_owned();
      assert!(rows.insert(id, (kind, row)).is_none());
    };
    let (y, x) = (cuts[0][0] / 10_000, cuts[1][0] / 10_000);
    let n = 25 + self.below(26);
    for i in 0..n {
      // Four owners at a corner, including a point on both boundaries.
      let point = match i {
        0 => at(y, x),
        1 => at(y - 1, x),
        2 => at(y, x - 1),
        3 => at(y - 1, x - 1),
        _ => self.point(),
      };
      let next = match i {
        0 => vec!["m1".to_owned(), "m1".to_owned()],
        1..=5 => vec![format!("m{}", (i + 1) % 6)],
        _ => (0..self.below(3)).map(|_| format!("m{}", self.below(n))).collect(),
      };
      let mut mark = json!({"id":format!("m{i}"), "at":[point], "next":next});
      if i != 4 && self.below(12) > 0 {
        mark["score"] = json!(self.below(11));
      }
      add("mark", mark);
    }
    add("path", json!({"id":"horizontal", "at":[at(y,0), at(y,100)]}));
    add("path", json!({"id":"vertical", "at":[at(0,x), at(100,x)]}));
    for i in 0..5 {
      add("path", json!({"id":format!("p{i}"), "at":[self.point(), self.point()]}));
    }
    for i in 0..3 {
      let (a, b) = (self.below(70), self.below(70));
      let (c, d) = (a + 10 + self.below(30), b + 10 + self.below(30));
      add(
        "zone",
        json!({"id":format!("z{i}"), "at":[at(a,b), at(a,d), at(c,d), at(c,b)]}),
      );
    }
    add("group", json!({"id":"g", "members":["m0","m5",format!("m{}", n-1)]}));
    rows
  }

  pub fn edit(&mut self, rows: &mut Rows, i: usize) {
    let id = format!("m{}", self.below(25));
    match i % 6 {
      0 => rows.get_mut(&id).unwrap().1["at"] = json!([self.point()]),
      1 => rows.get_mut(&id).unwrap().1["next"] = json!(["m6", "m7"]),
      2 => {
        rows.insert(
          "new".into(),
          (
            "mark",
            json!({"id":"new", "at":rows[&id].1["at"], "next":[id], "score":9}),
          ),
        );
      }
      3 => {
        rows.remove("horizontal");
      }
      4 => rows.get_mut(&id).unwrap().1["score"] = json!(self.below(11)),
      _ => rows.get_mut("p0").unwrap().1["at"] = json!([self.point(), self.point()]),
    }
  }
}
