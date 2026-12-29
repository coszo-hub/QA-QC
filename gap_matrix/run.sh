#!/bin/bash
# The daily run: update the matrix, then commit and push results/. For cron. The log of the last run is work/update.log.
cd "$(dirname "$0")" || exit 1
export GIT_AUTHOR_NAME="Maleen Kidiwela" GIT_AUTHOR_EMAIL=seismic@uw.edu GIT_COMMITTER_NAME="Maleen Kidiwela" GIT_COMMITTER_EMAIL=seismic@uw.edu
mkdir -p work; exec 8> work/.run.lock; flock -n 8 || exit 0
git pull -q --rebase --autostash || { echo "$(date -u +%FT%TZ) git pull failed"; exit 1; }
PYTHON=venv/bin/python ./update.sh > work/update.log 2>&1; code=$?
if [ $code != 2 ]; then
    [ $(date -u +%u) = 1 ] || git checkout -q -- results/matrix.png    # the picture only on Mondays: it would swell the history
    git add results
    if ! git diff --cached --quiet; then git commit -q -m "Gap matrix $(date -u +%F)"; fi
    [ "$NOPUSH" = true ] || git push -q || { echo "$(date -u +%FT%TZ) git push failed"; exit 1; }
fi
echo "$(date -u +%FT%TZ) $(case $code in 0) echo "all well";; *) grep -v '^$' work/report.txt | tail -1;; esac)"; exit $code
