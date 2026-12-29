"""When each instrument was in the water: OOI's asset records on GitHub. results/deployments.csv"""
import csv, io, sys, urllib.request
from common import INPUTS, RESULTS

URL = "https://raw.githubusercontent.com/oceanobservatories/asset-management/master/deployment/%s_Deploy.csv"
KEEP = ["Reference Designator", "deploymentNumber", "startDateTime", "stopDateTime", "CUID_Deploy"]
refs = {r["instrument"] for r in csv.DictReader(open(INPUTS / "instruments.csv"))}; rows = []
for place in sorted({r[:8] for r in refs}):
    text = urllib.request.urlopen(URL % place, timeout=60).read().decode("utf-8-sig")
    rows += [[r[k] for k in KEEP] for r in csv.DictReader(io.StringIO(text)) if r["Reference Designator"] in refs and not r["CUID_Deploy"].startswith("#")]
rows.sort(key=lambda r: (r[0], int(r[1])))
f = RESULTS / "deployments.csv"; old = list(csv.reader(open(f)))[1:] if f.exists() else []
if len(rows) < len(old) or {r[0] for r in rows} != refs:
    sys.exit(f"{len(rows)} deployments of {len({r[0] for r in rows})} instruments, fewer than before: kept the old list")
with open(f, "w", newline="") as h: csv.writer(h).writerows([KEEP] + rows)
new = [r for r in rows if r not in old]
print(len(rows), "deployments;", len(new), "new or changed", *[" ".join(r) for r in new[:20]] if old else "", sep="\n   ")
