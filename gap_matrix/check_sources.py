"""A few random days of each source that is not the bucket, asked for again from the server itself."""
import csv, random, re, sys, urllib.error, urllib.request, numpy as np
import other_sources as o
from common import RESULTS
from read_files import ROOT
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
R = list(csv.reader(open(RESULTS / "daily_percent.csv"))); days = R[0][1:]; P = {r[0]: r[1:] for r in R[1:]}
def get(u):
    try: return urllib.request.urlopen(u, timeout=120).read()
    except urllib.error.HTTPError as e: return b""
def pick(ref, f, n):
    c = [(days[i], float(v)) for i, v in enumerate(P[ref]) if v not in ("", "late", "no source") and f(float(v))]; return random.sample(c, min(n, len(c)))
some = lambda ref: pick(ref, lambda v: v == 0, 2) + pick(ref, lambda v: 5 < v < 95, 2) + pick(ref, lambda v: v > 99, 2)
U = "https://service.earthscope.org/fdsnws/dataselect/1/query?net=OO&sta=%s&loc=--&cha=%s&start=%sT%02d:30:00&end=%sT%02d:30:10"
for ref in random.sample(sorted(o.OBS | {}), 3) + ["RS03CCAL-MJ03F-06-HYDLFA305"]:
    sta = (o.OBS | o.HYDLF)[ref]; ch = "MNZ" if "SCTA" in ref else "MHZ"
    print(ref, "matrix / share of 12 moments with data:", [(d, v, round(100 * np.mean([len(get(U % (sta, ch, d, h, d, h))) > 0 for h in range(0, 24, 2)]))) for d, v in some(ref)], flush=True)
for key, ref in random.sample(sorted(o.REF.items()), 3):
    out = []
    for d, v in some(ref):
        h = get(ROOT[key] + d.replace("-", "/") + "/").decode() + get(ROOT[key] + d.replace("-", "/") + "/addendum/").decode()
        s = {n: float(x) for n, x in re.findall(r'href="(?:\./)?[^"]*?(T\d\d:\d\d)[^"]*\.mseed".*?(\d+(?:\.\d+)?)M', h)}; out.append((d, v, f"{len(s)} files over 1 MB, {sum(s.values()):.0f} MB", "packed" if ".tar" in h else ""))
    print(ref, out, flush=True)
for key, ref in (("A0ABPA301", "RS03CCAL-MJ03F-07-A0ABPA301"), ("CTDPFA110", "RS01SUM2-MJ01B-11-CTDPFA110"), ("QNTSRA101", "RS01SUM2-MJ01B-10-QNTSRA101"), ("OVRSRA101", "RS01SUM2-MJ01B-08-OVRSRA101"), ("COVIS_archive", "RS03ASHS-MJ03B-12-COVISA301"), ("RS03INT1-MJ03C-THSPHA301", "RS03INT1-MJ03C-09-THSPHA301")):
    out = []
    for d, v in some(ref):
        u = ROOT[key] + ("" if "COVIS" in key else d[:7].replace("-", "/") + "/"); n = len({x for x in re.findall(r'href="([^"]+)"', get(u).decode()) if d.replace("-", "") in x or d in x}); out.append((d, v, f"{n} files"))
    print(ref, out, flush=True)
