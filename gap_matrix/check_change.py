"""Before a new matrix is saved: has data from long ago gone missing? OOI sometimes rewrites a whole stream, and until it is
done the stream looks empty; that is not a gap. Compares results/daily_percent.csv with the copy given and fails when an
instrument has lost more than 30 days that are over 90 days old, or its row is gone."""
import csv, sys
from common import RESULTS

read = lambda f: {r[0]: r[1:] for r in csv.reader(open(f))}
old, new = read(sys.argv[1]), read(RESULTS / "daily_percent.csv")
num = lambda v: float(v) if v and v[0].isdigit() else None
days = old.pop("instrument"); at = {d: i for i, d in enumerate(new.pop("instrument"))}; bad = []
for k, row in old.items():
    if k not in new: bad.append(f"{k}: the row is gone"); continue
    pairs = [(d, num(v), num(new[k][at[d]])) for d, v in zip(days[:-90], row) if d in at]
    lost = [d for d, a, b in pairs if a is not None and a >= 50 and (b is None or b < 10)]
    more = sum(a is not None and b is not None and b - a > 5 for _, a, b in pairs)
    if len(lost) > 30: bad.append(f"{k}: {len(lost)} days that had data no longer do ({lost[0]} to {lost[-1]})")
    elif lost or more: print(f"{k}: {len(lost)} old days lost, {more} have more data than before")
print(*bad, sep="\n"); sys.exit(bool(bad))
