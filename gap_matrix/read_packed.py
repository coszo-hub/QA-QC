"""Days whose five-minute files were packed into one tar: read the small index beside it (a list of names and sizes). work/files/packed.json"""
import bz2, json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from read_files import OUT, ROOT
f = OUT / "packed.json"; done = json.loads(f.read_text()) if f.exists() else {}
todo = [(k.stem, p, x[0]) for k in OUT.glob("*HYDBB*.json") for p, v in json.loads(k.read_text()).items() for x in v or []
        if x[0].endswith("index.bz2") and done.get(k.stem + "|" + p) is None]
def get(t):
    try: s = bz2.decompress(urllib.request.urlopen(ROOT[t[0]] + t[1] + t[2], timeout=90).read()).decode("utf8", "replace")
    except Exception as e: return t[0] + "|" + t[1], None
    by = {}                                                    # bytes in each five minutes of the day: the pieces are small and many
    for size, h, m in re.findall(r"(\d+) \d{4}-\d\d-\d\d \d\d:\d\d \S+T(\d\d):(\d\d):\d\d(?:\.\d+)?Z?\.mseed", s):
        k = f"{h}:{int(m) // 5 * 5:02d}"; by[k] = by.get(k, 0) + int(size)
    return t[0] + "|" + t[1], by
with ThreadPoolExecutor(6) as pool: new = dict(pool.map(get, todo))
f.write_text(json.dumps(done | new)); ok = [v for v in new.values() if v is not None]
print(len(new), "indexes; unread", len(new) - len(ok), "; days with data in", sum(bool(v) for v in ok), "; median GB", sorted(sum(v.values()) for v in ok)[len(ok) // 2] / 1e9 if ok else 0)
