//! Modules of measurements, which rules in every language call.
//!
//! A schema declares each one, and says which edition of its module there is.
//! That is the digest of its bytes, so this takes the bytes and not what
//! somebody read out of them.

use std::cell::RefCell;

use serde::Deserialize;
use serde_json::{Value, json};

use crate::judge::{globals, numbers_of};
use crate::rule::{FORMAT, WORDS};
use crate::schema::Schema;

/// What such a module says about itself, in its section `measures`. What it
/// measures is compared by [`loxodrome_digest::module::fits`].
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Section {
  format: u32,
  words_of_core: u32,
  #[serde(rename = "schema")]
  _schema: Option<String>,
  #[serde(default)]
  properties: Vec<(String, String)>,
  #[serde(default)]
  kinds: Vec<String>,
  #[serde(default)]
  texts: Vec<String>,
  #[serde(default)]
  files: Vec<String>,
  #[serde(rename = "quantities", default)]
  _quantities: Value,
  measures: serde_json::Map<String, Value>,
}

struct Module {
  schema: Schema,
  edition: String,
  section: Section,
}

thread_local! {
  static MODULES: RefCell<Vec<Option<Module>>> = RefCell::default();
}

fn on<T>(number: i32, call: impl FnOnce(&Module) -> Result<T, String>) -> Result<T, String> {
  MODULES.with_borrow(|all| {
    let one = usize::try_from(number)
      .ok()
      .and_then(|number| all.get(number)?.as_ref());
    call(one.ok_or("these measurements are not open")?)
  })
}

/// Take the bytes of a module with measurements, for maps on this schema. Gives
/// its number.
///
/// # Errors
/// Says why it is none, or that the schema has another edition of it.
pub fn open_measures(layout: &str, module: &[u8]) -> Result<i32, String> {
  let schema = Schema::read(layout)?;
  let wrong = |error: serde_json::Error| format!("this does not say what is measured: {error}");
  let text =
    loxodrome_digest::module::section(module, "measures").ok_or("this module does not say what it measures")?;
  let said: Value = serde_json::from_slice(text).map_err(wrong)?;
  if said["format"] != FORMAT {
    return Err(format!(
      "these measurements have the form {}, and only {FORMAT} is known",
      said["format"]
    ));
  }
  let section: Section = serde_json::from_value(said.clone()).map_err(wrong)?;
  let names = section.measures.keys().cloned().collect::<Vec<_>>().join(", ");
  if section.format != FORMAT || section.words_of_core != WORDS {
    return Err(format!(
      "{names} was built for a core with other words ({}, and here they are {WORDS}). Build it again",
      section.words_of_core
    ));
  }
  loxodrome_digest::module::fits(&serde_json::from_str(layout).map_err(wrong)?, &said)?;
  let edition = loxodrome_digest::digest(module);
  for name in section.measures.keys() {
    if schema.measures[name].edition.as_ref() != Some(&edition) {
      return Err(format!(
        "{name} is another edition here than the schema has. Print the schema again, with the module beside it"
      ));
    }
  }
  MODULES.with_borrow_mut(|all| {
    all.push(Some(Module {
      schema,
      edition,
      section,
    }));
    Ok(all.len() as i32 - 1)
  })
}

/// What a host needs to start the module: as
/// [`rule_facts`](crate::judge::rule_facts), and in `measures` the edition of
/// each one in it. A rule calls only one whose name and edition are both those
/// of its own facts.
///
/// # Errors
/// Says what the schema has not got.
pub fn measures_facts(number: i32) -> Result<Value, String> {
  on(
    number,
    |Module {
       schema,
       edition,
       section,
     }| {
      let (properties, covers) = globals(schema, &section.properties, &section.kinds)?;
      Ok(json!({
        "measures": section.measures.keys().map(|name| (name.clone(), json!(edition))).collect::<serde_json::Map<_, _>>(),
        "properties": properties,
        "covers": covers,
        "texts": section.texts.len(),
        "files": section.files,
      }))
    },
  )
}

/// Number of each of its texts on the selected map, as
/// [`rule_texts`](crate::judge::rule_texts). Whether the map is on this schema
/// is for the rule to say.
///
/// # Errors
/// Says that they are not open.
pub fn measures_texts(number: i32) -> Result<Vec<i32>, String> {
  on(number, |module| Ok(numbers_of(&module.section.texts)))
}

/// Free them.
pub fn drop_measures(number: i32) -> i32 {
  MODULES.with_borrow_mut(|all| {
    if let Some(one) = usize::try_from(number).ok().and_then(|number| all.get_mut(number)) {
      *one = None;
    }
    0
  })
}
