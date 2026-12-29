"""Look in OOI's Gold Copy for the bucket's gaps of 12 hours or more (deep profilers: a day): is the data missing there too?

Writes work/goldcopy_check.json: for each gap ("instrument|start"), the stretches the Gold Copy has inside it, [start, end, samples read]
(an empty list: missing there too; null: a file that could not be read). A gap already looked up is not asked for again unless it
began in the last 60 days; "all" asks for every one."""
import collections, csv, datetime as d, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from common import RESULTS, WORK as O
H = "https://thredds.dataexplorer.oceanobservatories.org/thredds/"
st = json.loads((O / "streams.json").read_text())["streams"]
f = O / "goldcopy_check.json"; old = json.loads(f.read_text()) if f.exists() else {}
ALL = "all" in sys.argv; recent = time.time() - 60 * 86400


def get(u, t=170):
    for i in range(3):
        try: return urllib.request.urlopen(u, timeout=t).read()
        except Exception as e: err = e; time.sleep(1 + i)
    raise err


utc = lambda t, form: d.datetime.strptime(t, form).replace(tzinfo=d.timezone.utc).timestamp()
p = lambda t: utc(t, "%Y%m%dT%H%M%S"); row = lambda s: s[:27] + (" echo sounding" if "echo_s" in s else "")
S = [s for s in st if "horizontal" not in s]; G = collections.defaultdict(list)
for x in csv.DictReader(open(RESULTS / "gaps.csv")):
    k, a, b = x["instrument"], utc(x["start"], "%Y-%m-%d %H:%M"), utc(x["end"], "%Y-%m-%d %H:%M")
    if k in {row(s) for s in S} and float(x["hours"]) >= (24 if "PD-DP0" in k else 11.5) and (ALL or a > recent or f"{k}|{x['start']}" not in old):
        G[k].append((x["start"], a, b))


def files(s):
    try: x = get(H + "catalog/ooigoldcopy/public/" + s + "/catalog.xml").decode()
    except Exception as e: return s, str(e)[:60]
    return s, [(p(a), p(b), u) for u, a, b in set(re.findall(r'urlPath="([^"]+?_(\d{8}T\d{6})(?:\.\d+)?-(\d{8}T\d{6})(?:\.\d+)?\.nc)"', x)) if s[:27] in u.split("/")[-1]]      # not the neighbours' files kept beside them


def times(u):
    """The file's times, thinned to at most 20,000 or so."""
    try:
        n = int(re.search(r"time\[(?:time|obs|row)? ?=? ?(\d+)\]", get(H + "dodsC/" + u + ".dds").decode()).group(1))
        k = max(1, n // 20000); r = get(H + f"dodsC/{u}.dods?time[0:{k}:{n - 1}]"); r = r[r.index(b"Data:\n") + 6:]
        m = int.from_bytes(r[:4], "big"); return u, np.sort(np.frombuffer(r[8:8 + 8 * m], ">f8").astype(float) - 2208988800)
    except Exception as e: return u, str(e)[:80]


with ThreadPoolExecutor(8) as ex: F = dict(ex.map(files, [s for s in S if G[row(s)]]))
need = collections.defaultdict(list); hit = {}
for s, l in F.items():
    for name, a, b in G[row(s)]:
        h = hit.setdefault(f"{row(s)}|{name}", [])
        if isinstance(l, str): h.append(None); continue
        for u, v, x in l:
            if min(v, b) - max(u, a) > 3600: need[x].append((h, a, b, 10800 if "PD-DP0" in s else 0))
t0 = time.time(); bad = 0
with ThreadPoolExecutor(8) as ex:
    for u, t in ex.map(times, list(need)):
        if isinstance(t, str): bad += 1
        for h, a, b, rest in need[u]:
            if isinstance(t, str): h.append(None); continue
            x = t[(t > a + 300) & (t < b - 300)]
            if not len(x): continue
            far = max(3600, rest, 3 * np.median(np.diff(t)))                       # a longer step than this is a gap in the Gold Copy too
            cut = np.flatnonzero(np.diff(x) > far); i = np.r_[0, cut + 1]; j = np.r_[cut, len(x) - 1]
            h += [[float(x[q]), float(x[w]), int(w - q + 1)] for q, w in zip(i, j)]
f.write_text(json.dumps((old if not ALL else {}) | hit))
n = [sum(v[1] - v[0] for v in h if v) / 86400 for h in hit.values()]
print(len(hit), "gaps looked up in", len(need), "files,", bad, "unread;", sum(x > 0 for x in n), "gaps have data there,", round(sum(n)), "days;", round(time.time() - t0), "s")
