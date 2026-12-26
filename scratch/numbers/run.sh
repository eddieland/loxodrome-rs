#!/usr/bin/env bash
# Run after setup.sh. The comparisons print observed differences.
set -euo pipefail
source "$(dirname "$0")/env.sh"
python -V
rustc -V
node -v
python -c 'import mpmath as m; print("mpmath", m.__version__)'
for test in pieces earth maps rebind limits units compare compiler; do
    echo
    echo "=== $test.py ==="
    python "$NUMBERS/$test.py"
done
for name in rebind binding; do
    file="target/$name/rules/test.py"
    PYTHONPATH="$W/checks:$PYTHONPATH" python -m mypy --strict "$file"
    "$W/checks/bin/ruff" check "$file"
done
