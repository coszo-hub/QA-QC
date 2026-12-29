"""Rows that do not come from OOI's bucket. Three kinds:
  segments()  broadband hydrophones: true start and end of each stretch, from the names of the five-minute files
  daily()     a percent for each day: EarthScope's MUSTANG (seismometers), daily files (their size against a usual day's),
              and COVIS / the MARUM sonars (a day with a sweep or scan counts as 100)"""
import csv, json, re
from collections import defaultdict
from datetime import datetime, timezone
import numpy as np
from common import INPUTS, WORK
F = WORK / "files"; DAY = 86400
unix = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()
load = lambda k: json.loads((F / (k + ".json")).read_text())
REF = {"CE02SHBP-LJ01D-HYDBBA106": "CE02SHBP-LJ01D-11-HYDBBA106", "CE04OSBP-LJ01C-HYDBBA105": "CE04OSBP-LJ01C-11-HYDBBA105",
       "CE04OSBP-LJ01C-HYDBBA110": "CE04OSBP-LJ01C-11-HYDBBA110", "RS01SBPS-PC01A-HYDBBA103": "RS01SBPS-PC01A-08-HYDBBA103",
       "RS01SLBS-LJ01A-HYDBBA102": "RS01SLBS-LJ01A-09-HYDBBA102", "RS03AXBS-LJ03A-HYDBBA302": "RS03AXBS-LJ03A-09-HYDBBA302",
       "RS03AXPS-PC03A-HYDBBA303": "RS03AXPS-PC03A-08-HYDBBA303"}
OBS = {"RS01SLBS-MJ01A-05-OBSBBA102": "HYSB1", "RS01SUM1-LJ01B-05-OBSBBA101": "HYS14", "RS03AXBS-MJ03A-05-OBSBBA303": "AXBA1",
       "RS03CCAL-MJ03F-06-OBSBBA301": "AXCC1", "RS03ECAL-MJ03E-09-OBSBBA302": "AXEC2", "RS01SUM1-LJ01B-06-OBSSPA103": "HYS13",
       "RS01SUM1-LJ01B-07-OBSSPA102": "HYS12", "RS01SUM1-LJ01B-08-OBSSPA101": "HYS11", "RS03ASHS-MJ03B-05-OBSSPA302": "AXAS2",
       "RS03ASHS-MJ03B-06-OBSSPA301": "AXAS1", "RS03ECAL-MJ03E-05-OBSSPA303": "AXEC3", "RS03ECAL-MJ03E-08-OBSSPA304": "AXEC1",
       "RS03INT2-MJ03D-05-OBSSPA305": "AXID1", "RS03CCAL-MJ03F-08-SCTAAA301": "AXCC2"}
HYDLF = {"RS01SLBS-MJ01A-05-HYDLFA101": "HYSB1", "RS01SUM1-LJ01B-05-HYDLFA104": "HYS14", "RS03AXBS-MJ03A-05-HYDLFA301": "AXBA1",
         "RS03CCAL-MJ03F-06-HYDLFA305": "AXCC1", "RS03ECAL-MJ03E-09-HYDLFA304": "AXEC2"}

# Which source each row waits for (common.seen)
FROM = {ref: [key] for key, ref in REF.items()} | {ref: ["earthscope"] for ref in OBS | HYDLF} | {
    "RS03CCAL-MJ03F-09-SCPRAA301": ["SCPRAA301_PARO1", "SCPRAA301_PARO2"], "RS03CCAL-MJ03F-07-A0ABPA301": ["A0ABPA301"],
    "RS01SUM2-MJ01B-11-CTDPFA110": ["CTDPFA110"], "RS03INT1-MJ03C-09-THSPHA301": ["RS03INT1-MJ03C-THSPHA301"],
    "RS03ASHS-MJ03B-12-COVISA301": ["COVIS_archive", "COVIS_inbox"], "RS01SUM2-MJ01B-08-OVRSRA101": ["OVRSRA101"], "RS01SUM2-MJ01B-10-QNTSRA101": ["QNTSRA101"]}


def segments():
    """{instrument: (stretches, first time on the server, end of the last day the Navy's review has returned)}"""
    packed, out = json.loads((F / "packed.json").read_text()), {}
    for key, ref in REF.items():
        folders, best = load(key), {}
        for p, v in folders.items():
            for n, _, size in v or []:
                m = re.search(r"(20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?Z?\.mseed$", n)
                if m: k = unix(m[1]); best[k] = max(best.get(k, 0), size or 0)       # the same five minutes can be in both folders
        t = np.array(sorted(best)); z = np.array([best[x] for x in t])
        big = np.flatnonzero(z > 1e7); near = np.array([np.median(z[big[max(0, i - 200):i + 200]]) for i in range(0, len(big), 100)]).repeat(100)[:len(big)]
        near = near[np.minimum(np.searchsorted(big, np.arange(len(z))), len(big) - 1)]    # the usual size of a full file near that date
        part = z / near; part[part > .85] = 1                      # size follows the time recorded within a point or two (checked on 60 files)
        end = np.minimum(t + 300 * part, np.append(t[1:], np.inf)); parts = [np.column_stack([t, end])]
        mine = {unix(k.split("|")[1].strip("/").replace("/", "-")): by for k, by in packed.items() if k.split("|")[0] == key and by}
        full = {d: np.percentile(list(by.values()), 75) for d, by in mine.items()}
        for d, by in mine.items():                                 # five minutes in small pieces: their bytes against a full five minutes of the packed days within three months (or of ordinary files, if there are few)
            by3 = [v for x, v in full.items() if abs(x - d) <= 90 * DAY]
            usual = np.percentile(by3, 75) if len(by3) >= 5 else near[min(np.searchsorted(t, d), len(t) - 1)]
            u = np.array([[d + 3600 * int(h[:2]) + 60 * int(h[3:]), n / usual] for h, n in sorted(by.items())]); u[u[:, 1] > .85, 1] = 1
            parts.append(np.column_stack([u[:, 0], u[:, 0] + 300 * u[:, 1]]))
        seg = []
        for x, y in sorted(map(tuple, np.concatenate(parts))):
            if y <= x: continue
            if seg and x - seg[-1][1] <= 2: seg[-1][1] = max(y, seg[-1][1])
            else: seg.append([x, y])
        back = [p for p, v in folders.items() if p.endswith("addendum") and v]
        out[ref] = (np.array(seg, float), seg[0][0], max((unix(p[:10].replace("/", "-")) + DAY for p in back), default=np.inf))
    return out


CHANNELS = {"BB": ("MHZ", "HHZ"), "SP": ("MHZ", "EHZ"), "AA": ("MNZ", "BNZ")}       # the 8 Hz channel first


def daily():
    """{instrument: ({day: percent}, note)}, and the SCPR days written without time stamps.
    A seismometer's percent is that of its 8 Hz channel, which the Navy does not hold back; the fast channel counts where it
    has more (the 8 Hz channels began some weeks after the fast ones)."""
    out, pa = {}, defaultdict(dict)
    for f in sorted((WORK / "earthscope").glob("pa_*.csv")):
        for r in csv.reader(open(f)):
            if len(r) == 5 and r[0] != "value":
                _, sta, loc, cha, _ = r[1].split("."); d = int(unix(r[2][:10].replace("/", "-")) // DAY)
                pa[sta, cha][d] = max(float(r[0]), pa[sta, cha].get(d, 0))
    for ref, sta in OBS.items():
        slow, fast = (pa[sta, c] for c in CHANNELS[ref[21:23]])
        out[ref] = ({d: max(slow.get(d, 0), fast.get(d, 0)) for d in slow.keys() | fast.keys()}, "EarthScope daily percent, 8 Hz channel")
    begin, package = json.loads((INPUTS / "hydlf_first.json").read_text()), {sta: ref for ref, sta in OBS.items()}
    for ref, sta in HYDLF.items():
        out[ref] = ({d: v for d, v in out[package[sta]][0].items() if d >= unix(begin[sta]) // DAY}, "EarthScope daily percent, taken from the seismometer in the same package")
    size = json.loads((F / "sizes.json").read_text()); tot = defaultdict(lambda: defaultdict(float))
    lines = json.loads((F / "scpr_lines.json").read_text()); notime = set()
    stamp = lambda n: int(unix(f"{n[:4]}-{n[4:6]}-{n[6:8]}") // DAY)
    for k, v in size.items():
        m = re.search(r"_(20\d{6})T(\d{4})_UTC", k)
        if m and v and "PARO" in k and lines.get(k, [0, ""])[1] == "bare":         # its lines begin without time stamps: 47 characters in place of 80, one a second
            left = 86400 - 3600 * int(m[2][:2]) - 60 * int(m[2][2:]); n = min(v / 47, left); x = stamp(m[1])
            if n * 47 > .8 * v and n > 43200: notime.add(x)
            v = 80 * n
        if m and v and "purgatory" not in k: tot[k.split("|")[0]][stamp(m[1])] += v
    for v in load("RS03INT1-MJ03C-THSPHA301").values():
        for n, _, z in v or []:
            m = re.search(r"_(20\d{6})(T\d{4})?_UTC", n)
            if m and z: tot["THSPHA301"][stamp(m[1])] += z
    pct = {}
    for k, t in tot.items():
        d = np.array(sorted(t)); v = np.array([t[x] for x in d]); p = {}
        most = np.array([np.percentile(v[abs(d - x) <= 30], 75) for x in d])
        steady = np.flatnonzero([(abs(v[(abs(d - x) <= 10)] / y - 1) < .01).sum() > 3 and y > .04 * u for x, y, u in zip(d, v, most)])
        for i, (x, y) in enumerate(zip(d, v)):                     # a full day: the size of the nearest steady days before or after (a slower setting makes smaller files)
            j = np.searchsorted(steady, i); near = [z for z in v[steady[max(j - 1, 0):j + 1]] if z >= .99 * y]
            p[int(x)] = min(100, 100 * y / (min(near) if near else most[i]))
        if "PARO" in k: p = {int(x): min(100, y / 69120) for x, y in zip(d, v)}      # 80 characters a second
        for x in p: p[x] = 100.0 if p[x] > 99 else round(p[x], 1)
        pct[k] = p
    a, b = pct["SCPRAA301_PARO1"], pct["SCPRAA301_PARO2"]
    out["RS03CCAL-MJ03F-09-SCPRAA301"] = ({x: max(a.get(x, 0), b.get(x, 0)) for x in set(a) | set(b)}, "size of the daily files")
    out["RS03CCAL-MJ03F-07-A0ABPA301"] = (pct["A0ABPA301"], "size of the daily files")
    out["RS01SUM2-MJ01B-11-CTDPFA110"] = (pct["CTDPFA110"], "size of the daily files")
    out["RS03INT1-MJ03C-09-THSPHA301"] = (pct["THSPHA301"], "size of the daily files")
    seen = lambda keys: {int(unix(f"{m[1]}-{m[2]}-{m[3]}") // DAY): 100.0 for k in keys for v in load(k).values() for n, _, _ in v or []
                         if (m := re.search(r"(20\d\d)-?(\d\d)-?(\d\d)[T_]", n))}
    out["RS03ASHS-MJ03B-12-COVISA301"] = (seen(["COVIS_archive", "COVIS_inbox"]), "days with a sweep")
    out["RS01SUM2-MJ01B-08-OVRSRA101"] = (seen(["OVRSRA101"]), "days with a scan")
    out["RS01SUM2-MJ01B-10-QNTSRA101"] = (seen(["QNTSRA101"]), "days with a scan")
    return out, sorted(notime)
