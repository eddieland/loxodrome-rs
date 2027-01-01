# Accepted findings are not ready

This branch keeps `judge --accepted FILE` and `shadow --accepted FILE` as
they were when they left `feat/shadow`. How they are meant to work is
[in the page on results](results.md#count-only-findings-outside-a-reviewed-list).
Do not merge them before these three are mended. Each one lets exit 0 hide
something that nobody has accepted.

1. **A rejected row can be accepted.** The page on results says that schema
   findings always count. But such a finding has `measured` 0 and the limit
   `required` 1 in `values`, so an entry with these numbers matches it. Then
   the row was left out, no rule judged it, and the exit says nothing of it.
2. **A second broken limit can get worse unseen.** A finding has the reading of
   one limit. The others are only names in `limit.alternatives`. An entry with
   the same first reading still matches, however far the second one moves.
3. **A raised severity stays accepted.** An entry does not hold the severity, so
   a finding accepted as a `warning` is still accepted once it is an `error`.

For the first, never match a rule that starts with `schema.`. For the third, put
the severity into the entry. The second needs every broken limit with its
reading in the report, which is a change to the [contract](../contract.md).
