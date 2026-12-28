# Choose or build a wheel

```{include} ../../loxodrome/README.md
:start-after: "## Choose a wheel"
:end-before: "## Start an empty project"
```

## Use the wheel

Follow the [tutorial installation steps](tutorial.md#install-the-wheel).
For distances alone, stop after adding the wheel.

For the table examples, install the Arrow and Shapely extras.
For arrays, install the vectorized extra. From a project with the wheel
already installed, add the extras by name.

```bash
uv add 'loxodrome[arrow,shapely,vectorized]'
```
