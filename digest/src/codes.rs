//! Permanent report codes. Append entries. Keep retired meanings available to
//! readers of old reports and never derive an id from position or wording.

macro_rules! catalogue {
  ($($name:ident $id:literal $(=> $reason:literal)?, $sentence:literal, $example:literal, $repair:literal;)*) => {
    /// A reason for a refusal, stop or gap. Serialize with [`Code::id`].
    #[derive(Clone, Copy, Debug, Eq, PartialEq)]
    pub enum Code {
      $(#[doc = $sentence] $name,)*
    }

    impl Code {
      /// All published meanings, including those no longer emitted.
      pub const ALL: &[Self] = &[$(Self::$name,)*];

      /// Stable wire spelling.
      pub const fn id(self) -> &'static str {
        match self { $(Self::$name => $id,)* }
      }

      /// Resolve a symbolic name at a host boundary.
      pub fn named(name: &str) -> Option<Self> {
        match name { $(stringify!($name) => Some(Self::$name),)* _ => None }
      }

      /// Match the existing reason field, independently of any detail or id.
      pub fn gap(reason: &str) -> Option<Self> {
        match reason { $($($reason => Some(Self::$name),)?)* _ => None }
      }

      /// The explanation without any call-specific detail.
      pub const fn sentence(self) -> &'static str {
        match self { $(Self::$name => $sentence,)* }
      }

      /// One entry for both command help and the reference page.
      pub fn entry(self) -> String {
        let (example, repair) = match self { $(Self::$name => ($example, $repair),)* };
        format!("### {}\n\n{}\n\n**Example**  {}\n\n**What to do**  {}", self.id(), self.sentence(), example, repair)
      }
    }
  }
}

catalogue! {
  Usage "C001",
    "The check command has invalid arguments.",
    "Run `lox check` without the park folder.",
    "Give the folder and any rule names after it.";
  Project "C002",
    "The rule folder cannot be opened.",
    "Run `lox check tests/park/rules` one level too deep.",
    "Start where the imports begin and give the folder with schema.toml.";
  Schema "C003",
    "The schema cannot be loaded.",
    "Leave a bracket open in the park schema.",
    "Correct the named field or TOML line and regenerate the types.";
  Selection "C004",
    "The requested rule was not found.",
    "Ask for `post.rooms` instead of `post.room`.",
    "Check the id or give the path to the rule.";
  Import "C005",
    "The rule file could not be imported.",
    "Import a missing mower helper.",
    "Check the import path and the exception from the file.";
  Declaration "C006",
    "The rule declaration is invalid.",
    "Leave the decorator off the shed rule.",
    "Give the file one rule with the required signature and settings.";
  Duplicate "C007",
    "Two or more rules have the same id.",
    "Load two copies of `post.near`.",
    "Rename one rule or load it only once.";
  Validation "C008",
    "The source failed validation.",
    "Pass a post where the mower rule needs a length.",
    "Correct the reported line and check the source again.";
  Compile "C009",
    "The rule could not be compiled.",
    "Call an unsupported Python function to measure the shed.",
    "Replace the call with a supported measurement and rebuild.";
  Settings "C010",
    "The rule settings are invalid.",
    "Give the mower limit both in TOML and on the decorator.",
    "Keep one source of settings and check the names, units and ranges.";
  Timeout "C011",
    "The examples took too long.",
    "Keep walking round the same posts without a stopping condition.",
    "Bound the walk and check for repeated posts.";
  Files "C012",
    "A required file could not be read or written.",
    "Make the shed rule unreadable.",
    "Check the path and permissions on the file and its directory.";
  Interrupted "C013",
    "The check was interrupted.",
    "Interrupt a check of the park.",
    "Run the check again and wait for the full result.";
  Tool "C014",
    "A build tool failed to run.",
    "Try to check the mower rule without the required type checker.",
    "Check the tool installation and the diagnostic on stderr.";
  Internal "C015",
    "The check ended with an unexpected exception.",
    "A mower helper exits while the checker is loading it.",
    "Remove the exit or report the exception with the version and a small rule.";
  Unchecked "C016",
    "The source was not checked.",
    "Select a mower rule outside the files picked up by the folder build.",
    "Give its path under the rules folder.";
  Examples "E001",
    "Give a list of examples in EXAMPLES.",
    "Set `EXAMPLES = 3` in the mower rule.",
    "Give a list or tuple of examples.";
  EmptySuite "E002",
    "There is no example. Write one that passes and one that fails.",
    "Set `EXAMPLES = []` in the shed rule.",
    "Draw at least one failing case and one passing case.";
  NoFailure "E003",
    "No example fails, so nothing shows that the rule finds anything.",
    "Only draw mowers with ample clearance.",
    "Add one mower closer to the shed than allowed and expect a finding.";
  Drawing "E004",
    "The example does not fit the schema.",
    "Draw a slide with age group `big` in the park.",
    "Use the declared choices and check the drawing and links.";
  ExampleRun "E005",
    "The rule stopped on an example.",
    "Raise an exception while measuring the example mower.",
    "Check the failing example in both visit orders and fix the rule.";
  ExpectedGap "E006",
    "The expected gap is missing.",
    "Expect missing height on a fully surveyed chute.",
    "Check the reason and the key against the drawing.";
  ExpectedFinding "E007",
    "The expected finding is missing.",
    "Expect a breach for a mower well clear of the shed.",
    "Check the key, threshold and direction of comparison.";
  Limit "E008",
    "The finding broke another limit.",
    "Expect the mower width limit when only the height fails.",
    "Name the limit that the example actually breaks.";
  Reading "E009",
    "The measured value differs from the expectation.",
    "Expect 501 mm for a 500 mm mower clearance.",
    "Work out the distance in the named unit and check rounding.";
  Tolerance "E010",
    "Use a positive tolerance only for an exact quantity.",
    "Give a tolerance for a rounded shed height.",
    "Remove the tolerance or choose exact comparison and a positive tolerance.";
  Pin "E011",
    "The finding has a different pin or no pin.",
    "Expect the mower pin at the shed door when the rule points at the mower.",
    "Check the coordinates and whether the subject has a drawing.";
  Witness "E012",
    "The finding does not show the named place.",
    "Expect a place called door that the shed rule never shows.",
    "Show that place or correct its name in the example.";
  ExtraFinding "E013",
    "A finding was not expected.",
    "Expect no finding for a mower touching the shed.",
    "Check the clearance and include every expected breach.";
  ExtraGap "E014",
    "There is an unexpected gap.",
    "Omit the age group of a slide that needs it.",
    "Supply the value or expect the gap on its key.";
  AbsentColumn "E015",
    "There is no verdict where one is expected.",
    "Leave the mower width column out of the example data.",
    "Supply the column for the measured kind.";
  Edge "E016",
    "An example at a limit is missing.",
    "Test a mower band only far from both ends.",
    "Draw the requested pass or failure at the named boundary.";
  Expectation "E017",
    "The expected answer is invalid.",
    "Give a reason and a measured value for the same mower failure.",
    "Give the expected fields for a decision or for a reading.";
  Module "M001",
    "The rule module cannot be read.",
    "Load a truncated mower module.",
    "Recompile the source and use the complete Wasm file.";
  Section "M002",
    "The module needs exactly one rule section.",
    "Load a shed module without its declaration.",
    "Finish the module with the schema tools and rebuild.";
  Format "M003",
    "The rule format is unsupported.",
    "Mark the mower rule with format 99.",
    "Use a host that understands the format and rebuild the module.";
  Core "M004",
    "The rule requires another revision of the core words.",
    "Load the shed rule with an older engine.",
    "Rebuild the host and rule for the same core revision.";
  Layout "M005",
    "The rule was built for another schema.",
    "Change the choices for slide age groups after building the park.",
    "Regenerate the layout and rebuild the rules against it.";
  Words "M006",
    "The rule was built with other helper words.",
    "Edit the park words.py after compiling a caller.",
    "Regenerate the layout and rebuild the callers of that file.";
  Edition "M007",
    "The rule needs a different measurement edition.",
    "Replace the park measurement module after building its caller.",
    "Build measurements first, regenerate the layout and rebuild callers.";
  Measure "M008",
    "The required measurement module was not supplied.",
    "Load a park rule without the module that measures its rope.",
    "Supply the named module in the requested edition.";
  Reads "M009",
    "The rule's recorded reads disagree with its imports.",
    "Add a search import to the mower module without rebuilding its declaration.",
    "Recompile the rule and its helpers together.";
  Start "M010",
    "The rule module could not start.",
    "Load a mower module without an exported judge function.",
    "Check imports, exports, memory and host compatibility.";
  Profile "M011",
    "The profile cannot be applied to this rule.",
    "Override the mower limit for the wrong version.",
    "Check the version, permitted range and exceptions.";
  Grant "M012",
    "The rule asks for more than the run grants.",
    "Request twice the usual budget for the shed rule with a grant of one.",
    "Reduce the request or review its justification before granting more.";
  Bind "M013",
    "The rule cannot be bound to the layout.",
    "Declare a mower property that the layout lacks.",
    "Check the kind, property and link names and rebuild.";
  Index "S001",
    "index out of bounds. Check the length before indexing",
    "Read the second post of a one-post frame.",
    "Check the number of posts first.";
  Zero "S002",
    "division by zero. Check the divisor",
    "Divide the mower travel by zero in a compiled calculation that traps.",
    "Guard the divisor before dividing.";
  Steps "S003",
    "the rule ran out of steps. Check the size of searches and loops. With reachable, check how many neighbours each step visits",
    "Walk around the same shed forever.",
    "Stop on revisits and bound the search.";
  Memory "S004",
    "the rule ran out of memory. Keep smaller lists",
    "Collect every pair of posts in a large park.",
    "Visit pairs one at a time.";
  Empty "S005",
    "the list is empty. Check its length before taking a value",
    "Take the maximum of an empty list of post heights.",
    "Handle an empty list before reducing it.";
  Root "S006",
    "square root of a negative number. Check the argument",
    "Ask a trapping square root for the root of a negative shed area.",
    "Check the calculation and use a checked operation for missing evidence.";
  Whole "S007",
    "whole number out of range. Check the size of the calculation",
    "Repeatedly double the count of posts until it overflows.",
    "Check bounds before multiplying.";
  Unequal "S008",
    "the lists have different lengths. Check their lengths before pairing them",
    "Pair two mower positions with three heights.",
    "Check that each position has one height.";
  Missing "S009",
    "a required reading is missing. Check which data the rule reads",
    "Demand a mower reading that the measurement did not return.",
    "Check availability and propagate the missing reading.";
  Count "S010",
    "wrong number of values to unpack. Check the length of the list",
    "Unpack one post into two names.",
    "Check the count before unpacking.";
  NoNumber "S011",
    "the calculation gave no finite number. Check its inputs",
    "Repeatedly square a large mower speed until it becomes infinite.",
    "Check the inputs and scale the calculation.";
  Measured "S012",
    "invalid measurement. Check the value and type returned by the measurement",
    "Return a fraction from a measurement that counts posts.",
    "Return a value of the declared type.";
  Reach "S013",
    "the search exceeds reach. Increase reach or shorten the search",
    "Search 5 m around a post with 2 m of reach.",
    "Cover the full search in the declared reach.";
  ShortLine "S014",
    "a line needs at least two places",
    "Build a mower path from just the shed door.",
    "Give at least two places.";
  Quantity "S015",
    "Keep the magnitude of a quantity below 2^53 base units.",
    "Multiply a mower distance until it reaches 2^53 micrometres.",
    "Check the unit and the size of each intermediate result.";
  Guest "S016",
    "The rule module reported a stop.",
    "A Rust mower module returns its own negative status.",
    "Look up the number in the module producer’s documentation.";
  UnknownFault "S017",
    "The compiler stop number is unknown.",
    "A Python mower module reports fault 99.",
    "Check the compiler and host versions and rebuild.";
  Trap "S018",
    "The module trapped while judging.",
    "The shed module reads beyond its memory.",
    "Inspect the reported line and check indices and memory use.";
  Answer "S019",
    "The engine refused the rule’s answer.",
    "Return a reading from a mower decision.",
    "Check the return type, handles and additional readings.";
  Return "S020",
    "The rule returned an unknown status.",
    "Return 9 from the shed judge.",
    "Return a status defined by the module contract.";
  View "S021",
    "The geometry view is invalid or expired.",
    "Use a mower vertex saved from the previous call.",
    "Read the drawing again in this call.";
  Fuel "S022",
    "The rule exhausted its native step allowance.",
    "Set `--rule-steps 1` for the park.",
    "Check the call count and reduce work before reviewing the cap.";
  Emission "S023",
    "The rule repeated an emission.",
    "Emit the same post twice without separate places.",
    "Emit once or give distinct stations on the first drawing.";
  Exception "S024",
    "The interpreted rule raised an exception.",
    "Raise ValueError while inspecting the shed.",
    "Check the traceback and handle missing evidence explicitly.";
  Search "S025",
    "The search has an invalid origin.",
    "Search from a constructed mower path.",
    "Search from an original drawing within reach.";
  PieceStop "S026",
    "A rule stopped on a worker.",
    "A worker traps while judging a mower in its piece.",
    "Read the worker’s stop and rerun the rule after repair.";
  Additional "S027",
    "An additional reading is invalid.",
    "Report a second value for the mower’s speed.",
    "Give each declared reading once in its own unit.";
  InvalidGap "S028",
    "The rule gave an invalid gap.",
    "Give an unknown reason for a missing post.",
    "Choose a reason and subject defined by the contract.";
  Decision "S029",
    "The rule gave an invalid decision.",
    "Return a pass from a rule that measures the shed.",
    "Use the declared form of answer and one of its reasons.";
  Shown "S030",
    "The rule gave an invalid shown place.",
    "Show the shed door with an undeclared label.",
    "Declare the label and get the place in this call.";
  InvalidEmission "S031",
    "The rule did not complete an emission correctly.",
    "Emit a mower reading and then return another one.",
    "Complete each emission and finish with an empty return.";
  MapChanged "S032",
    "The selected map changed while the rule was running.",
    "Select another park map during a judgement.",
    "Finish the judgement before switching maps.";
  MissingReach "S033",
    "The rule declares no reach for its search.",
    "Ask for posts near the slide without declaring reach.",
    "Declare reach for the farthest search.";
  MissingValue "G001" => "missing_value",
    "`missing_value`  The value is unknown.",
    "Omit a slide’s age group when the limit depends on it.",
    "Supply the age group or leave the comparison open.";
  MissingLink "G002" => "missing_link",
    "`missing_link`  A required link read is unknown.",
    "Omit the list of posts on a frame.",
    "Supply the list, using an empty list only when known empty.";
  MissingThing "G003" => "missing_thing",
    "`missing_thing`  A linked thing is unavailable.",
    "Follow a frame link to a post that was not delivered.",
    "Include the referenced post and check its id.";
  MissingHeight "G004" => "missing_height",
    "`missing_height`  A height needed for the measurement is missing.",
    "Leave one end of a chute unsurveyed.",
    "Supply the needed observations in the survey unit.";
  TooShort "G005" => "too_short",
    "`too_short`  The drawing cannot supply this measurement.",
    "Build a path from two copies of the shed door.",
    "Check the extent and spacing of the positions.";
  NotInData "G006" => "not_in_data",
    "`not_in_data`  The column is absent from the data.",
    "Leave out the entire mower height column.",
    "Include the column or keep the count of unjudged rows.";
  BeyondReach "G007" => "beyond_reach",
    "`beyond_reach`  The linked search goes beyond the declared reach.",
    "Search from a post too far from the slide being judged.",
    "Allow for the offset to the post or search closer.";
  Arithmetic "G008" => "arithmetic",
    "`arithmetic`  A checked calculation has no defined result.",
    "Divide the mower travel by zero elapsed time.",
    "Check the elapsed time and keep an unknown speed open.";
  CannotMeasure "G009" => "cannot_measure",
    "`cannot_measure`  The rule cannot measure this case.",
    "Stop a walk at its step guard with more posts to visit.",
    "Check the rule’s guard and the evidence for this case.";
  Horizon "G010" => "horizon",
    "`horizon`  The declared horizon leaves the answer open.",
    "Stop a walk at four levels before the post depth is known.",
    "Extend the justified horizon or keep the bound.";
  MissingTable "G011" => "missing_table",
    "`missing_table`  A needed table was not supplied.",
    "Leave the post table out of the park.",
    "Supply the table, using [] only for known absence.";
  OutsideCoverage "G012" => "outside_coverage",
    "`outside_coverage`  The survey does not cover the whole read.",
    "Search for posts across the park survey edge.",
    "Extend the survey to cover the search.";
  UnknownIncoming "G013" => "unknown_incoming",
    "`unknown_incoming`  A source has unknown destinations.",
    "Count frames at a post when one frame omits its posts.",
    "Supply the missing forward list.";
  SchemaGap "G014" => "schema",
    "`schema`  A schema finding blocks the comparison.",
    "Follow a slide’s link to a rejected post.",
    "Find the key in cause and correct that row or property.";
  OwnerNotSelected "G015" => "owner_not_selected",
    "`owner_not_selected`  The owner of the pair was not selected.",
    "Choose only Q for the pair P and Q.",
    "Choose both posts or judge the whole map.";
  Budget "G016" => "budget",
    "`budget`  No comparison survived the rule’s step cap.",
    "Judge the park with `--rule-steps 1`.",
    "Keep earlier issues open and inspect the stopped rule.";
  InputBudget "G017" => "input_budget",
    "`input_budget`  Planning ran out of room for the inputs.",
    "Cut a linked park with a budget smaller than the required rows.",
    "Increase the input budget and cut again.";
  MissingRows "G018" => "missing_rows",
    "`missing_rows`  The worker lacks required rows.",
    "Drop a required post from the delivery.",
    "Send all rows named by the manifest.";
  MissingPiece "G019" => "missing_piece",
    "`missing_piece`  No reply arrived for the piece.",
    "Leave out the piece with the shed when joining.",
    "Run that piece and include its receipt.";
  MissingReply "G020" => "missing_reply",
    "`missing_reply`  The reply lacks an expected job.",
    "Omit one mower job from a receipt.",
    "Repeat the job and join the complete replies.";
  BadRow "G021" => "bad_row",
    "`bad_row`  The starting row was rejected.",
    "Cut a park with a malformed post drawing.",
    "Correct the rejected post before cutting again.";
  UncheckedReads "G022" => "unchecked_reads",
    "`unchecked_reads`  The worker did not record the rule’s reads.",
    "Run the shed job without read tracking.",
    "Enable read tracking before judging each job.";
  UnplannedRead "G023" => "unplanned_read",
    "`unplanned_read`  The rule read outside its planned inputs.",
    "Follow an unplanned link from a slide to a post.",
    "Check the declared imports and rebuild the plan.";
  StoppedJob "G024" => "stopped",
    "`stopped`  A stopped rule left the job without a verdict.",
    "The shed rule traps on a worker.",
    "Check the stop detail before rerunning the job.";
  HostGap "G025",
    "A host supplied its own reason for an emission gap.",
    "A mower host passes a local weather reason to emit_gap_said.",
    "Consult the host’s definition of the reason and supply the missing observation.";
  Crs "crs",
    "The map needs OGC:CRS84.",
    "Omit crs from the park map.",
    "Use OGC:CRS84 with longitude first in integer nanodegrees.";
  Unreadable "unreadable_map",
    "The map file could not be read.",
    "Give the path of a missing park map.",
    "Check the file path, permissions and UTF-8 encoding.";
  InvalidJson "invalid_json",
    "The map is not valid JSON.",
    "Leave the post array open.",
    "Correct the syntax at the reported line.";
  InvalidMap "invalid_map",
    "The map must be an object of tables.",
    "Give just the list of posts as the map.",
    "Wrap the tables in a map object with crs.";
  InvalidHeader "invalid_header",
    "The map header is invalid.",
    "Give a number for the park units table.",
    "Check the units and other header fields.";
  InvalidCoverage "invalid_coverage",
    "The coverage claim is invalid.",
    "Draw a crossing outline around the shed.",
    "Give one simple shell and valid table names.";
  UnknownKind "unknown_kind",
    "The schema has no such table.",
    "Name the park post table `posts`.",
    "Use the declared table name `post`.";
  InvalidTable "invalid_table",
    "A table must contain an array of rows.",
    "Give one post object as the whole table.",
    "Put even a single row inside an array.";
}
/// A report code paired with the original, possibly contextual, sentence.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Diagnostic {
  /// Permanent meaning for tools.
  pub code: Code,
  /// Sentence for the reader, without a code suffix.
  pub message: String,
}

impl From<Diagnostic> for String {
  fn from(error: Diagnostic) -> Self {
    error.message
  }
}

impl Code {
  /// Keep the original message at the point where its meaning is known.
  pub fn error(self, message: impl Into<String>) -> Diagnostic {
    Diagnostic {
      code: self,
      message: message.into(),
    }
  }

  /// Look up a code printed by any host.
  pub fn lookup(id: &str) -> Option<Self> {
    Self::ALL.iter().copied().find(|code| code.id() == id)
  }

  /// Build the checked-in reference with the same entries as `lox help CODE`.
  pub fn page() -> String {
    let mut page = String::from(
      "# Diagnostic codes\n\n\
       <!-- Generated with cargo run -q -p loxodrome-digest --example codes > docs/codes.md -->\n\n\
       Run `lox help E009` for one entry. Match the string in `code`. A code keeps its meaning forever. \
       Messages can include the file, rule, subject or values from this run.\n\n\
       Read `cli.problems` for check, and `stopped` and `gaps` in both parts of a [judge report](results.md). \
       Keep the original gap `reason` and follow `cause` to a schema finding. Older reports can lack codes.\n",
    );
    let mut group = None;
    for &code in Self::ALL {
      let letter = code.id().as_bytes()[0];
      let letter = if letter.is_ascii_lowercase() { b'm' } else { letter };
      if group != Some(letter) {
        group = Some(letter);
        page.push_str(match letter {
          b'C' => "\n## Checking and building source\n",
          b'E' => "\n## Examples\n",
          b'M' => "\n## Opening modules\n",
          b'S' => "\n## Running rules\n",
          b'G' => "\n## Gaps and incomplete jobs\n",
          _ => "\n## Map refusals\n",
        });
      }
      page.push('\n');
      page.push_str(&code.entry());
      page.push('\n');
    }
    page
  }
}

#[cfg(test)]
mod tests {
  use super::Code;

  #[test]
  fn every_published_code_keeps_its_own_meaning() {
    let published = include_str!("codes.lock");
    let mut ids = std::collections::BTreeSet::new();
    for line in published.lines() {
      let mut parts = line.split_whitespace();
      let id = parts.next().unwrap();
      assert!(ids.insert(id), "duplicate published code {id}");
      let name = parts.next().unwrap();
      let meaning = Code::named(name).expect("keep retired meanings");
      assert_eq!(meaning.id(), id, "{name}");
      assert_eq!(Code::lookup(id), Some(meaning));
      if let Some(reason) = parts.next() {
        assert_eq!(Code::gap(reason), Some(meaning), "keep the meaning of {reason}");
      }
      assert_eq!(parts.next(), None);
    }
    assert_eq!(
      published.lines().count(),
      Code::ALL.len(),
      "append new meanings to codes.lock"
    );
    for code in Code::ALL {
      assert_eq!(Code::lookup(code.id()), Some(*code));
      assert!(
        code
          .entry()
          .split("\n\n")
          .map(|p| p.rsplit("  ").next().unwrap())
          .all(|p| !p.trim().is_empty())
      );
    }
  }

  #[test]
  fn the_reference_lists_each_section_once() {
    let page = Code::page();
    assert_eq!(page.matches("\n## ").count(), 6);
    assert_eq!(page.matches("\n### ").count(), Code::ALL.len());
  }

  #[test]
  fn published_help_is_current() {
    let page = std::fs::read_to_string("../docs/codes.md").unwrap_or_default();
    assert!(page == Code::page(), "regenerate docs/codes.md with the codes example");
  }
}
