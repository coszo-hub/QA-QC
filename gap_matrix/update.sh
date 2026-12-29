#!/bin/bash
# Bring the gap matrix up to date; what was read before is kept in work/. A step that fails leaves its older data in place.
# Exit 0: all well. 1: saved, but a source could not be read whole (its last days say "late"). 2: nothing new to save.
cd "$(dirname "$0")" || exit 2
mkdir -p work results; exec 9> work/.lock; flock -n 9 || { echo "already running"; exit 2; }
py=${PYTHON:-python}; failed=""
step() { local t=$SECONDS; echo "== $*"; "$py" "$@"; local c=$?; echo "   $((SECONDS - t)) s"; [ $c = 0 ] || { echo "FAILED: $*"; failed="$failed $1"; return 1; }; }
keep=$(mktemp -d); trap 'rm -rf "$keep"' EXIT; cp -p results/* "$keep"/ 2>/dev/null
undo() { cp -p "$keep"/* results/ 2>/dev/null; echo "NOT SAVED: $1"; echo "Not saved: $1" >> work/report.txt; exit 2; }

date -u; : > work/report.txt
step read_deployments.py
step read_bucket.py
step read_earthscope.py
step read_files.py
step read_sizes.py
step read_lines.py
step read_packed.py
step build_matrix.py || undo "the matrix could not be built"
step check_goldcopy.py                      # only gaps not looked up before, and those of the last 60 days
step build_matrix.py || undo "the matrix could not be built"          # again, with what the Gold Copy had
if [ -f "$keep/daily_percent.csv" ] && ! step check_change.py "$keep/daily_percent.csv" && [ "$ACCEPT" != true ]; then
    undo "old data have gone missing (see check_change.py in the log). If that is right, run ACCEPT=true ./run.sh once"
fi
echo "total $SECONDS s"
[ -z "$failed" ] || { echo "Saved, but not whole:$failed" | tee -a work/report.txt; exit 1; }
