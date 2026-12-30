//! Check the links actually resolved on a partial delivery. The source
//! supplies the reverse evidence once per piece, shared across jobs.
use std::cell::RefCell;
use std::collections::{BTreeSet, HashMap};

use super::{Inputs, Inventory, Manifest, stamp};
use crate::map::{Map, Thing};

impl Manifest {
  pub(super) fn index_reverse(&mut self, map: &Map, rules: &[Inputs]) {
    let mut reverse = BTreeSet::new();
    for rule in self.jobs.chunk_by(|a, b| a.rule == b.rule) {
      for &p in &rules[rule[0].rule].links {
        if map.schema.properties.get(p).is_some_and(|one| one.reverse_of.is_some()) {
          reverse.insert(p);
        }
      }
    }
    if reverse.is_empty() {
      return;
    }
    let rows: Vec<_> = self.expected.keys().map(|id| map.ids.find(id).unwrap()).collect();
    let positions: HashMap<_, _> = rows.iter().enumerate().map(|(i, &t)| (t, i)).collect();
    for (i, &t) in rows.iter().enumerate() {
      for &p in &reverse {
        for source in map.links(t, p).unwrap_or_default() {
          if let Some(&j) = positions.get(source) {
            self.reverse.push((i, p, j));
          }
        }
      }
    }
  }

  pub(super) fn delivery_tag(&self, have: &Inventory) -> Option<String> {
    (have.len() < self.expected.len()).then(|| stamp(&(&self.tag, have)))
  }
}

#[derive(Debug)]
pub(crate) struct Delivery {
  pub(super) tag: String,
  lost: HashMap<(Thing, usize), BTreeSet<String>>,
  pub(super) read: RefCell<BTreeSet<String>>,
}

impl Delivery {
  pub(super) fn for_piece(map: &Map, piece: &Manifest, have: &Inventory) -> Option<Box<Self>> {
    let tag = piece.delivery_tag(have)?;
    let mut lost: HashMap<_, BTreeSet<String>> = HashMap::new();
    // Forward lists retain their written ids even if a target was lost.
    // Distinguish that from an id already absent at the source.
    for id in have.keys() {
      let Some(t) = map.ids.find(id) else { continue };
      for p in map
        .schema
        .of(map.kind(t))
        .filter(|p| !p.link.is_empty() && p.reverse_of.is_none())
      {
        for &target in map.recorded_links(t, p.number).unwrap_or_default() {
          let name = map.id(target);
          if piece.expected.contains_key(name) && !have.contains_key(name) {
            lost.entry((t, p.number)).or_default().insert(name.to_owned());
          }
        }
      }
    }
    let ids: Vec<_> = piece.expected.keys().collect();
    for &(i, p, j) in &piece.reverse {
      if !have.contains_key(ids[j])
        && have.contains_key(ids[i])
        && let Some(t) = map.ids.find(ids[i])
      {
        lost.entry((t, p)).or_default().insert(ids[j].clone());
      }
    }
    Some(Box::new(Self {
      tag,
      lost,
      read: RefCell::default(),
    }))
  }

  pub(crate) fn missing(&self, t: Thing, p: usize) -> Option<String> {
    let ids = self.lost.get(&(t, p))?;
    self.read.borrow_mut().extend(ids.iter().cloned());
    ids.first().cloned()
  }
}
