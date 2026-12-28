# What the map promises

A schema sets out what each row promises. The engine checks those
promises before a rule asks for a value. A problem in a header can
invalidate the whole map. A missing observation can leave other checks
free to run.

## When the data breaks a promise

```{include} ../bad-rows.md
:start-after: "# Judge what the park can tell us"
:end-before: "Run `make test-native`"
```

```{include} ../bad-rows.md
:start-after: "## Where to stop"
:end-before: "Give each rejected occurrence"
```

## When the survey ends

```{include} ../coverage.md
:start-after: "# How far does the map go?"
:end-before: "## What if a slide names a missing post?"
```

```{include} ../../contract.md
:start-after: "The outline can cross the antimeridian or contain a pole."
:end-before: "* Membership and outline validation"
```

[What is a gap?](gaps.md)
