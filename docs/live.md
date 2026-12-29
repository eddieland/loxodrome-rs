# Two minutes with one saved rule

Start in a fresh checkout of this branch. Use a trusted copy. Building a
rule runs code. Install the [build tools](../CONTRIBUTING.md#build-and-test)
once and prepare the checkout from the root. This part can take several
minutes on a cold machine. The first command can stay on **Building**
while Rust compiles the native library.

```sh
uv sync --locked
make measures
```

## The two minutes

**0:00** Open [post_clear.py](../tests/park/rules/post_clear.py) in your
editor. From the root run

```sh
uv run --locked lox watch tests/park/rules/post_clear.py --page
```

Put the page beside the editor. If no browser opened, use the private
address printed in the terminal. Wait for **Watching**. The first run
has ten passing examples, no findings and no gaps.

**0:20** Find `mm(300)` on the line with `near(Post`. Change it to
`mm(300.3)` and save. Leave the examples alone.

**0:35** Look for **2 new**. The two posts on this [map](../tests/park/map.json)
are 300.117 mm apart. Previously the search found only the post itself.
It now finds both and the rule returns zero. The previous 1,659 mm cleared
the 1,500 mm minimum. The new reading fails it. Compare the two marked
lines. The short line on the map is the slide.

**0:55** Click the page. Press ↓ to see West, then ← to go back one
decision. Press → or **First difference** to return. Press ↑ for East.

**1:15** Back in the editor, delete the colon at the end of that `if` line
and save. **Build failed** appears. The two findings are still there,
marked **Old answer**.

**1:35** In one save, restore the colon and change `mm(300.3)` back to
`mm(300)`. Both findings are gone. The before side still has 300.3.
The failed save never became the comparison. Stop watch with Ctrl-C.

## Two other languages

For TypeScript run `npm ci --no-audit --no-fund` once. Use the same command
with `post_clear.ts`. For Rust use `post_clear.rs` and change `mm(300.0)`
to `mm(300.3)`. The Rust watch builds its own Cargo target on startup.
Let it finish before editing. Its optimized builds take seconds per save.

See [what the page can establish](watch.md#beside-the-editor).
