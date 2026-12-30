# What transfers to a map rule?

These are API trade-offs and reported trouble spots. The links to question
lists are leads for an owner interview, not counts of dissatisfied people.
The package checks below used published source. Public documentation and
discussion links are for follow-up under this checkout's network limits.

| Precedent | What reads well | Where people get stuck | Try here |
| --- | --- | --- | --- |
| [Pint](https://pint.readthedocs.io/en/stable/getting/tutorial.html) | `5 * ureg.m`, compatible sums, `.to_compact()` | [Two registries](https://pint.readthedocs.io/en/stable/getting/pint-in-your-projects.html) can both call it a metre and still refuse to add. | Resolve the schema at build time. No process-wide registry. |
| [Astropy](https://docs.astropy.org/en/stable/units/quantity.html) | `5 * u.m`, ordinary comparisons and array reductions | [Copies](https://docs.astropy.org/en/stable/units/index.html#performance-tips) cost time. Even `m / km` can leave a scale on a dimensionless result. Reading off the coefficient loses it. | Divide the base values. Make conversion to a number visible. |
| [F#](https://learn.microsoft.com/en-us/dotnet/fsharp/language-reference/units-of-measure) | `5.0<m>`, inferred products and quotients, erased checks | [Conversion questions](https://stackoverflow.com/search?q=%5Bf%23%5D+units+of+measure+conversion). Defining both m and cm gives no implicit conversion. Erasure leaves no unit for printing. | One type per kind. Keep display units on the host. |
| [Rust uom](https://docs.rs/uom/latest/uom/) | `Length::new::<meter>(5.0)`, checked derived kinds | [Storage limits](https://docs.rs/crate/uom/0.37.0/source/README.md) rule out 1 cm in integer metres. [Diagnostic questions](https://github.com/iliekturtles/uom/issues?q=is%3Aissue+error+message) concern types far longer than “Length”. | Generate a small table of legal operations. Name both operands on failure. |
| [Swift Measurement](https://developer.apple.com/documentation/foundation/measurement) | Compatible units convert and compare. [Formatting](https://developer.apple.com/documentation/foundation/measurement/formatstyle) can respect local usage. | [Formatter questions](https://stackoverflow.com/search?q=%5Bswift%5D+MeasurementFormatter+providedUnit) about a distance changing units. A generic dimension alone does not derive speed. | Offer a compact label beside the exact reported unit. Locale must never choose a comparison. |
| [Kotlin Duration](https://kotlinlang.org/docs/time-measurement.html) | `5.seconds`, `Duration.ZERO`, duration / duration gives Double | [Whole seconds](https://kotlinlang.org/api/core/kotlin-stdlib/kotlin.time/-duration/in-whole-seconds.html) discard a remainder. Precision changes with magnitude. [Conversion questions](https://stackoverflow.com/search?q=%5Bkotlin%5D+Duration+inWholeSeconds) | Separate a fractional count, an explicit step and a whole count. |

Source checks in Pint 0.26.2 `pint/util.py` (registry check), Astropy
8.0.3 `docs/units/quantity.rst` (scaled dimensionless example and copies),
uom 0.37.0 README (integer centimetre) and Kotlin stdlib 2.2.21
`Duration.kt` (division and storage). No live survey of complaints.

**A Python choice.** `5 * m` is familiar and works by reverse multiplication,
but `5 / 2 * m` invites a question about the moment of construction.
`5.m` does not parse and Python numbers have no such attribute.
`m(5)` pairs with existing `mm(5)`. The same object can answer
`height.count(m)`. A bare `5` still counts five things.

**Operations.** Sort by full base value, retaining input order on ties.
Use natural `min`, `max`, `abs` and an ordered sum. For `between`
include both ends, for `clamp` return the nearer end when outside. Reject
reversed ends. These are calculations in the rule. Only the engine decides
a limit, including a forbidden open band and all its exceptions.
