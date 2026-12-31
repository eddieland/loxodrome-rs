# Diagnostic codes

<!-- Generated with cargo run -q -p loxodrome-digest --example codes > docs/codes.md -->

Run `lox help E009` for one entry. Match the string in `code`. A code keeps its meaning forever. Messages can include the file, rule, subject or values from this run.

Read `cli.problems` for check, and `stopped` and `gaps` in both parts of a [judge report](results.md). Keep the original gap `reason` and follow `cause` to a schema finding. Older reports can lack codes.

## Checking and building source

### C001

The check command has invalid arguments.

**Example**  Run `lox check` without the park folder.

**What to do**  Give the folder and any rule names after it.

### C002

The rule folder cannot be opened.

**Example**  Run `lox check tests/park/rules` one level too deep.

**What to do**  Start where the imports begin and give the folder with schema.toml.

### C003

The schema cannot be loaded.

**Example**  Leave a bracket open in the park schema.

**What to do**  Correct the named field or TOML line and regenerate the types.

### C004

The requested rule was not found.

**Example**  Ask for `post.rooms` instead of `post.room`.

**What to do**  Check the id or give the path to the rule.

### C005

The rule file could not be imported.

**Example**  Import a missing mower helper.

**What to do**  Check the import path and the exception from the file.

### C006

The rule declaration is invalid.

**Example**  Leave the decorator off the shed rule.

**What to do**  Give the file one rule with the required signature and settings.

### C007

Two or more rules have the same id.

**Example**  Load two copies of `post.near`.

**What to do**  Rename one rule or load it only once.

### C008

The source failed validation.

**Example**  Pass a post where the mower rule needs a length.

**What to do**  Correct the reported line and check the source again.

### C009

The rule could not be compiled.

**Example**  Call an unsupported Python function to measure the shed.

**What to do**  Replace the call with a supported measurement and rebuild.

### C010

The rule settings are invalid.

**Example**  Give the mower limit both in TOML and on the decorator.

**What to do**  Keep one source of settings and check the names, units and ranges.

### C011

The examples took too long.

**Example**  Keep walking round the same posts without a stopping condition.

**What to do**  Bound the walk and check for repeated posts.

### C012

A required file could not be read or written.

**Example**  Make the shed rule unreadable.

**What to do**  Check the path and permissions on the file and its directory.

### C013

The check was interrupted.

**Example**  Interrupt a check of the park.

**What to do**  Run the check again and wait for the full result.

### C014

A build tool failed to run.

**Example**  Try to check the mower rule without the required type checker.

**What to do**  Check the tool installation and the diagnostic on stderr.

### C015

The check ended with an unexpected exception.

**Example**  A mower helper exits while the checker is loading it.

**What to do**  Remove the exit or report the exception with the version and a small rule.

### C016

The source was not checked.

**Example**  Select a mower rule outside the files picked up by the folder build.

**What to do**  Give its path under the rules folder.

## Examples

### E001

Give a list of examples in EXAMPLES.

**Example**  Set `EXAMPLES = 3` in the mower rule.

**What to do**  Give a list or tuple of examples.

### E002

There is no example. Write one that passes and one that fails.

**Example**  Set `EXAMPLES = []` in the shed rule.

**What to do**  Draw at least one failing case and one passing case.

### E003

No example fails, so nothing shows that the rule finds anything.

**Example**  Only draw mowers with ample clearance.

**What to do**  Add one mower closer to the shed than allowed and expect a finding.

### E004

The example does not fit the schema.

**Example**  Draw a slide with age group `big` in the park.

**What to do**  Use the declared choices and check the drawing and links.

### E005

The rule stopped on an example.

**Example**  Raise an exception while measuring the example mower.

**What to do**  Check the failing example in both visit orders and fix the rule.

### E006

The expected gap is missing.

**Example**  Expect missing height on a fully surveyed chute.

**What to do**  Check the reason and the key against the drawing.

### E007

The expected finding is missing.

**Example**  Expect a breach for a mower well clear of the shed.

**What to do**  Check the key, threshold and direction of comparison.

### E008

The finding broke another limit.

**Example**  Expect the mower width limit when only the height fails.

**What to do**  Name the limit that the example actually breaks.

### E009

The measured value differs from the expectation.

**Example**  Expect 501 mm for a 500 mm mower clearance.

**What to do**  Work out the distance in the named unit and check rounding.

### E010

Use a positive tolerance only for an exact quantity.

**Example**  Give a tolerance for a rounded shed height.

**What to do**  Remove the tolerance or choose exact comparison and a positive tolerance.

### E011

The finding has a different pin or no pin.

**Example**  Expect the mower pin at the shed door when the rule points at the mower.

**What to do**  Check the coordinates and whether the subject has a drawing.

### E012

The finding does not show the named place.

**Example**  Expect a place called door that the shed rule never shows.

**What to do**  Show that place or correct its name in the example.

### E013

A finding was not expected.

**Example**  Expect no finding for a mower touching the shed.

**What to do**  Check the clearance and include every expected breach.

### E014

There is an unexpected gap.

**Example**  Omit the age group of a slide that needs it.

**What to do**  Supply the value or expect the gap on its key.

### E015

There is no verdict where one is expected.

**Example**  Leave the mower width column out of the example data.

**What to do**  Supply the column for the measured kind.

### E016

An example at a limit is missing.

**Example**  Test a mower band only far from both ends.

**What to do**  Draw the requested pass or failure at the named boundary.

### E017

The expected answer is invalid.

**Example**  Give a reason and a measured value for the same mower failure.

**What to do**  Give the expected fields for a decision or for a reading.

## Opening modules

### M001

The rule module cannot be read.

**Example**  Load a truncated mower module.

**What to do**  Recompile the source and use the complete Wasm file.

### M002

The module needs exactly one rule section.

**Example**  Load a shed module without its declaration.

**What to do**  Finish the module with the schema tools and rebuild.

### M003

The rule format is unsupported.

**Example**  Mark the mower rule with format 99.

**What to do**  Use a host that understands the format and rebuild the module.

### M004

The rule requires another revision of the core words.

**Example**  Load the shed rule with an older engine.

**What to do**  Rebuild the host and rule for the same core revision.

### M005

The rule was built for another schema.

**Example**  Change the choices for slide age groups after building the park.

**What to do**  Regenerate the layout and rebuild the rules against it.

### M006

The rule was built with other helper words.

**Example**  Edit the park words.py after compiling a caller.

**What to do**  Regenerate the layout and rebuild the callers of that file.

### M007

The rule needs a different measurement edition.

**Example**  Replace the park measurement module after building its caller.

**What to do**  Build measurements first, regenerate the layout and rebuild callers.

### M008

The required measurement module was not supplied.

**Example**  Load a park rule without the module that measures its rope.

**What to do**  Supply the named module in the requested edition.

### M009

The rule's recorded reads disagree with its imports.

**Example**  Add a search import to the mower module without rebuilding its declaration.

**What to do**  Recompile the rule and its helpers together.

### M010

The rule module could not start.

**Example**  Load a mower module without an exported judge function.

**What to do**  Check imports, exports, memory and host compatibility.

### M011

The profile cannot be applied to this rule.

**Example**  Override the mower limit for the wrong version.

**What to do**  Check the version, permitted range and exceptions.

### M012

The rule asks for more than the run grants.

**Example**  Request twice the usual budget for the shed rule with a grant of one.

**What to do**  Reduce the request or review its justification before granting more.

### M013

The rule cannot be bound to the layout.

**Example**  Declare a mower property that the layout lacks.

**What to do**  Check the kind, property and link names and rebuild.

## Running rules

### S001

index out of bounds. Check the length before indexing

**Example**  Read the second post of a one-post frame.

**What to do**  Check the number of posts first.

### S002

division by zero. Check the divisor

**Example**  Divide the mower travel by zero in a compiled calculation that traps.

**What to do**  Guard the divisor before dividing.

### S003

the rule ran out of steps. Check the size of searches and loops. With reachable, check how many neighbours each step visits

**Example**  Walk around the same shed forever.

**What to do**  Stop on revisits and bound the search.

### S004

the rule ran out of memory. Keep smaller lists

**Example**  Collect every pair of posts in a large park.

**What to do**  Visit pairs one at a time.

### S005

the list is empty. Check its length before taking a value

**Example**  Take the maximum of an empty list of post heights.

**What to do**  Handle an empty list before reducing it.

### S006

square root of a negative number. Check the argument

**Example**  Ask a trapping square root for the root of a negative shed area.

**What to do**  Check the calculation and use a checked operation for missing evidence.

### S007

whole number out of range. Check the size of the calculation

**Example**  Repeatedly double the count of posts until it overflows.

**What to do**  Check bounds before multiplying.

### S008

the lists have different lengths. Check their lengths before pairing them

**Example**  Pair two mower positions with three heights.

**What to do**  Check that each position has one height.

### S009

a required reading is missing. Check which data the rule reads

**Example**  Demand a mower reading that the measurement did not return.

**What to do**  Check availability and propagate the missing reading.

### S010

wrong number of values to unpack. Check the length of the list

**Example**  Unpack one post into two names.

**What to do**  Check the count before unpacking.

### S011

the calculation gave no finite number. Check its inputs

**Example**  Repeatedly square a large mower speed until it becomes infinite.

**What to do**  Check the inputs and scale the calculation.

### S012

invalid measurement. Check the value and type returned by the measurement

**Example**  Return a fraction from a measurement that counts posts.

**What to do**  Return a value of the declared type.

### S013

the search exceeds reach. Increase reach or shorten the search

**Example**  Search 5 m around a post with 2 m of reach.

**What to do**  Cover the full search in the declared reach.

### S014

a line needs at least two places

**Example**  Build a mower path from just the shed door.

**What to do**  Give at least two places.

### S015

Keep the magnitude of a quantity below 2^53 base units.

**Example**  Multiply a mower distance until it reaches 2^53 micrometres.

**What to do**  Check the unit and the size of each intermediate result.

### S016

The rule module reported a stop.

**Example**  A Rust mower module returns its own negative status.

**What to do**  Look up the number in the module producer’s documentation.

### S017

The compiler stop number is unknown.

**Example**  A Python mower module reports fault 99.

**What to do**  Check the compiler and host versions and rebuild.

### S018

The module trapped while judging.

**Example**  The shed module reads beyond its memory.

**What to do**  Inspect the reported line and check indices and memory use.

### S019

The engine refused the rule’s answer.

**Example**  Return a reading from a mower decision.

**What to do**  Check the return type, handles and additional readings.

### S020

The rule returned an unknown status.

**Example**  Return 9 from the shed judge.

**What to do**  Return a status defined by the module contract.

### S021

The geometry view is invalid or expired.

**Example**  Use a mower vertex saved from the previous call.

**What to do**  Read the drawing again in this call.

### S022

The rule exhausted its native step allowance.

**Example**  Set `--rule-steps 1` for the park.

**What to do**  Check the call count and reduce work before reviewing the cap.

### S023

The rule repeated an emission.

**Example**  Emit the same post twice without separate places.

**What to do**  Emit once or give distinct stations on the first drawing.

### S024

The interpreted rule raised an exception.

**Example**  Raise ValueError while inspecting the shed.

**What to do**  Check the traceback and handle missing evidence explicitly.

### S025

The search has an invalid origin.

**Example**  Search from a constructed mower path.

**What to do**  Search from an original drawing within reach.

### S026

A rule stopped on a worker.

**Example**  A worker traps while judging a mower in its piece.

**What to do**  Read the worker’s stop and rerun the rule after repair.

### S027

An additional reading is invalid.

**Example**  Report a second value for the mower’s speed.

**What to do**  Give each declared reading once in its own unit.

### S028

The rule gave an invalid gap.

**Example**  Give an unknown reason for a missing post.

**What to do**  Choose a reason and subject defined by the contract.

### S029

The rule gave an invalid decision.

**Example**  Return a pass from a rule that measures the shed.

**What to do**  Use the declared form of answer and one of its reasons.

### S030

The rule gave an invalid shown place.

**Example**  Show the shed door with an undeclared label.

**What to do**  Declare the label and get the place in this call.

### S031

The rule did not complete an emission correctly.

**Example**  Emit a mower reading and then return another one.

**What to do**  Complete each emission and finish with an empty return.

### S032

The selected map changed while the rule was running.

**Example**  Select another park map during a judgement.

**What to do**  Finish the judgement before switching maps.

### S033

The rule declares no reach for its search.

**Example**  Ask for posts near the slide without declaring reach.

**What to do**  Declare reach for the farthest search.

## Gaps and incomplete jobs

### G001

`missing_value`  The value is unknown.

**Example**  Omit a slide’s age group when the limit depends on it.

**What to do**  Supply the age group or leave the comparison open.

### G002

`missing_link`  A required link read is unknown.

**Example**  Omit the list of posts on a frame.

**What to do**  Supply the list, using an empty list only when known empty.

### G003

`missing_thing`  A linked thing is unavailable.

**Example**  Follow a frame link to a post that was not delivered.

**What to do**  Include the referenced post and check its id.

### G004

`missing_height`  A height needed for the measurement is missing.

**Example**  Leave one end of a chute unsurveyed.

**What to do**  Supply the needed observations in the survey unit.

### G005

`too_short`  The drawing cannot supply this measurement.

**Example**  Build a path from two copies of the shed door.

**What to do**  Check the extent and spacing of the positions.

### G006

`not_in_data`  The column is absent from the data.

**Example**  Leave out the entire mower height column.

**What to do**  Include the column or keep the count of unjudged rows.

### G007

`beyond_reach`  The linked search goes beyond the declared reach.

**Example**  Search from a post too far from the slide being judged.

**What to do**  Allow for the offset to the post or search closer.

### G008

`arithmetic`  A checked calculation has no defined result.

**Example**  Divide the mower travel by zero elapsed time.

**What to do**  Check the elapsed time and keep an unknown speed open.

### G009

`cannot_measure`  The rule cannot measure this case.

**Example**  Stop a walk at its step guard with more posts to visit.

**What to do**  Check the rule’s guard and the evidence for this case.

### G010

`horizon`  The declared horizon leaves the answer open.

**Example**  Stop a walk at four levels before the post depth is known.

**What to do**  Extend the justified horizon or keep the bound.

### G011

`missing_table`  A needed table was not supplied.

**Example**  Leave the post table out of the park.

**What to do**  Supply the table, using [] only for known absence.

### G012

`outside_coverage`  The survey does not cover the whole read.

**Example**  Search for posts across the park survey edge.

**What to do**  Extend the survey to cover the search.

### G013

`unknown_incoming`  A source has unknown destinations.

**Example**  Count frames at a post when one frame omits its posts.

**What to do**  Supply the missing forward list.

### G014

`schema`  A schema finding blocks the comparison.

**Example**  Follow a slide’s link to a rejected post.

**What to do**  Find the key in cause and correct that row or property.

### G015

`owner_not_selected`  The owner of the pair was not selected.

**Example**  Choose only Q for the pair P and Q.

**What to do**  Choose both posts or judge the whole map.

### G016

`budget`  No comparison survived the rule’s step cap.

**Example**  Judge the park with `--rule-steps 1`.

**What to do**  Keep earlier issues open and inspect the stopped rule.

### G017

`input_budget`  Planning ran out of room for the inputs.

**Example**  Cut a linked park with a budget smaller than the required rows.

**What to do**  Increase the input budget and cut again.

### G018

`missing_rows`  The worker lacks required rows.

**Example**  Drop a required post from the delivery.

**What to do**  Send all rows named by the manifest.

### G019

`missing_piece`  No reply arrived for the piece.

**Example**  Leave out the piece with the shed when joining.

**What to do**  Run that piece and include its receipt.

### G020

`missing_reply`  The reply lacks an expected job.

**Example**  Omit one mower job from a receipt.

**What to do**  Repeat the job and join the complete replies.

### G021

`bad_row`  The starting row was rejected.

**Example**  Cut a park with a malformed post drawing.

**What to do**  Correct the rejected post before cutting again.

### G022

`unchecked_reads`  The worker did not record the rule’s reads.

**Example**  Run the shed job without read tracking.

**What to do**  Enable read tracking before judging each job.

### G023

`unplanned_read`  The rule read outside its planned inputs.

**Example**  Follow an unplanned link from a slide to a post.

**What to do**  Check the declared imports and rebuild the plan.

### G024

`stopped`  A stopped rule left the job without a verdict.

**Example**  The shed rule traps on a worker.

**What to do**  Check the stop detail before rerunning the job.

### G025

A host supplied its own reason for an emission gap.

**Example**  A mower host passes a local weather reason to emit_gap_said.

**What to do**  Consult the host’s definition of the reason and supply the missing observation.

## Map refusals

### crs

The map needs OGC:CRS84.

**Example**  Omit crs from the park map.

**What to do**  Use OGC:CRS84 with longitude first in integer nanodegrees.

## Map refusals

### unreadable_map

The map file could not be read.

**Example**  Give the path of a missing park map.

**What to do**  Check the file path, permissions and UTF-8 encoding.

## Map refusals

### invalid_json

The map is not valid JSON.

**Example**  Leave the post array open.

**What to do**  Correct the syntax at the reported line.

### invalid_map

The map must be an object of tables.

**Example**  Give just the list of posts as the map.

**What to do**  Wrap the tables in a map object with crs.

### invalid_header

The map header is invalid.

**Example**  Give a number for the park units table.

**What to do**  Check the units and other header fields.

### invalid_coverage

The coverage claim is invalid.

**Example**  Draw a crossing outline around the shed.

**What to do**  Give one simple shell and valid table names.

## Map refusals

### unknown_kind

The schema has no such table.

**Example**  Name the park post table `posts`.

**What to do**  Use the declared table name `post`.

## Map refusals

### invalid_table

A table must contain an array of rows.

**Example**  Give one post object as the whole table.

**What to do**  Put even a single row inside an array.
