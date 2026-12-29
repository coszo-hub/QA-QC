"""Size of each daily file on piweb (headers only), since its listings show none. work/files/sizes.json"""
import json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from read_files import OUT, ROOT

f = OUT / "sizes.json"; old = json.loads(f.read_text()) if f.exists() else {}
todo = []
for key in ("SCPRAA301_SCPR", "SCPRAA301_PARO1", "SCPRAA301_PARO2", "A0ABPA301", "CTDPFA110"):
    d = json.loads((OUT / (key + ".json")).read_text()); last = sorted(d)[-2:]
    todo += [key + "|" + p + n for p, l in d.items() for n, _, _ in l or [] if not n.endswith("/") and (p in last or old.get(key + "|" + p + n) is None)]


def head(k):
    key, p = k.split("|")
    for i in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(ROOT[key] + p, method="HEAD"), timeout=60)
            return k, int(r.headers["Content-Length"])
        except Exception: time.sleep(2 * (i + 1))
    return k, None


with ThreadPoolExecutor(8) as pool: new = dict(pool.map(head, todo))
f.write_text(json.dumps(old | {k: v for k, v in new.items() if v or not old.get(k)})); print(len(new), "asked;", sum(v is None for v in new.values()), "no answer")
