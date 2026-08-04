#!/usr/bin/env bash

set -euo pipefail

tools_dir=$(cd "$(dirname "$0")" && pwd)
project_dir=$(cd "$tools_dir/.." && pwd)
venv_dir="$project_dir/.venv-mac-app"
python_bin=${PYTHON_BIN:-python3}

if [[ ! -x "$venv_dir/bin/python" ]]; then
    "$python_bin" -m venv "$venv_dir"
fi

"$venv_dir/bin/python" -m pip install --disable-pip-version-check \
    -r "$tools_dir/requirements-mac-app.txt"

"$venv_dir/bin/pyinstaller" \
    --noconfirm \
    --clean \
    --distpath "$project_dir/dist" \
    --workpath "$project_dir/build/mac-monitor-app" \
    "$tools_dir/ESP32Monitor.spec"

echo "Built: $project_dir/dist/ESP32 Monitor.app"
