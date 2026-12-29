#!/bin/bash
# Once on a new machine: the Python packages, in gap_matrix/venv. Needs Python 3.12 or later (PYTHON3=... to name one).
cd "$(dirname "$0")" || exit 1
py=${PYTHON3:-python3}
"$py" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "$py is $("$py" -V 2>&1); 3.12 or later is needed"; exit 1; }
"$py" -m venv venv && venv/bin/pip install -q -r requirements.txt && mkdir -p work && echo "ready; now ./run.sh"
