"""Turn the stretches with samples (OOI's bucket, broadband hydrophone files) and the daily percents (EarthScope,
daily files) into a daily matrix, a gap list and a picture.

results/daily_percent.csv  percent of each day with samples (blank: not deployed; "late": not delivered yet; "no source": deployed, but the server starts later)
results/gaps.csv           each gap of an hour or more while deployed (whole days only where the source is daily), with what else stopped at the same moment
results/summary.csv        one line per instrument"""
import csv, json, time
import other_sources
from datetime import datetime, timezone
import numpy as np
from common import INPUTS, RESULTS, WORK, seen

OUT = WORK; DAY = 86400
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")
unix = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()

J = json.loads((OUT / "streams.json").read_text()); CHECKED = J["checked"]; S = J["streams"]
names = {r["instrument"]: r["name"] for r in csv.DictReader(open(INPUTS / "instruments.csv"))}
dep = {}
for r in csv.DictReader(open(RESULTS / "deployments.csv")):
    dep.setdefault(r["Reference Designator"], []).append((unix(r["startDateTime"]), unix(r["stopDateTime"]) if r["stopDateTime"] else np.inf))
SEEN = seen(); known_to = lambda ref: min([CHECKED] + [SEEN.get(k, 0) for k in other_sources.FROM[ref]])      # nothing is said about days after a source was last read


def union(parts, least=0):
    out = []
    for a, b in sorted(map(tuple, np.concatenate(parts))):
        if out and a - out[-1][1] <= least: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return np.array(out)


def clip(seg, a, b):
    s = np.clip(seg, a, b); return s[s[:, 1] > s[:, 0]]


rows = {}                                    # one row per instrument; the HPIES has a second for its sounding
for s, x in S.items():
    key = x["instrument"] + (" echo sounding" if "echo_sounding" in s else "")
    if "horizontal_electric" in s: continue
    rows.setdefault(key, []).append(s)
GC = json.loads((OUT / "goldcopy_check.json").read_text()) if (OUT / "goldcopy_check.json").exists() else {}    # what the Gold Copy has inside the bucket's gaps
R = {}
for key, streams in rows.items():
    ref = key[:27]; least = max(S[s]["least_gap"] for s in streams)
    seg = union([np.load(OUT / "segments" / (s + ".npy")) for s in streams], least)
    late = "PD-DP0" in ref
    extra = [v[:2] for g, l in GC.items() if g.split("|")[0] == key for v in l if v]
    bucket_last = seg[-1, 1]
    unread = {g.split("|")[1] for g, l in GC.items() if g.split("|")[0] == key and any(v is None for v in l) and not any(l)}
    if extra: seg = union([seg, np.array(extra)], 3600)
    out = union([np.array(sorted(dep[ref]), float)])                       # stretches in the water
    end = CHECKED if not late else min(CHECKED, seg[-1, 1])
    if CHECKED - seg[-1, 1] < 3 * DAY: end = seg[-1, 1]                    # the last days may still be on their way
    R[key] = {"ref": ref, "to": CHECKED, "seg": seg, "dep": np.minimum(out, CHECKED), "late": late, "least": least,
              "last": seg[-1, 1], "written": max(S[s]["last_written"] for s in streams), "end": end, "filled": sum(b - a for a, b in extra) / DAY, "unread": unread}

for r in R.values(): r |= {"source": "OOI bucket", "begin": 0.0, "review": np.inf}
SEG = other_sources.segments(); DAILY, NOTIME = other_sources.daily()
for ref, (seg, begin, review) in SEG.items():                               # broadband hydrophones
    out = np.minimum(union([np.array(sorted(dep[ref]), float)]), CHECKED)
    R[ref] = {"ref": ref, "to": (to := known_to(ref)), "seg": seg, "dep": out, "late": False, "least": 2, "last": seg[-1, 1], "end": min(out[-1, 1], review, to), "filled": 0, "unread": set(),
              "source": "names and sizes of the five-minute files", "begin": begin, "review": review}
for ref, (pct, note) in DAILY.items():
    out = np.minimum(union([np.array(sorted(dep[ref]), float)]), CHECKED); d = sorted(x for x, v in pct.items() if v > 0)
    seg = []
    for x in d:                                                            # whole days with data
        if seg and x * DAY == seg[-1][1]: seg[-1][1] += DAY
        else: seg.append([x * DAY, (x + 1) * DAY])
    known, to = (max(pct) + 1) * DAY, known_to(ref); end = min(to, known) if to - known < 4 * DAY else to
    R[ref] = {"ref": ref, "to": to, "seg": np.array(seg, float), "dep": out, "late": False, "least": DAY, "last": seg[-1][1], "end": end, "filled": 0, "unread": set(),
              "source": note, "begin": d[0] * DAY if "EarthScope" in note and d[0] * DAY < unix("2015-02-01") else 0.0, "review": np.inf, "daily": pct}


def short_losses(key):
    """{day: share of its covered time that has samples}: the samples against the instrument's usual spacing, which is
    taken from the nearest clean days on either side, since a day with losses or doubled records gives a wrong one."""
    if "HPIES" in "".join(rows[key]) or "PD-DP0" in key: return {}
    best = {}
    for s in rows[key]:
        seg, c = np.load(OUT / "segments" / (s + ".npy")), np.load(OUT / "counts" / (s + ".npy"))
        cover = np.array([np.clip(np.minimum(seg[a:b, 1], (d + 1) * DAY) - np.maximum(seg[a:b, 0], d * DAY), 0, None).sum()
                          for d, a, b in zip(c[:, 0], np.searchsorted(seg[:, 1], c[:, 0] * DAY), np.searchsorted(seg[:, 0], (c[:, 0] + 1) * DAY))])
        clean = np.flatnonzero((abs(c[:, 1] * c[:, 2] / np.maximum(cover, 1) - 1) < .02) & (cover > 3600))
        if not len(clean): continue
        j = np.searchsorted(clean, np.arange(len(c))); before, after = clean[np.maximum(j - 1, 0)], clean[np.minimum(j, len(clean) - 1)]
        share = c[:, 1] * np.maximum(c[before, 2], c[after, 2]) / np.maximum(cover, 1)
        for d, v, n in zip(c[:, 0], share, cover):
            if n > 3600: best[int(d)] = max(best.get(int(d), 0), v)
    return {d: v for d, v in best.items() if v < .99}


day0, day1 = int(unix("2014-08-01") // DAY), int(CHECKED // DAY)
days = np.arange(day0, day1)                 # whole days only
P = np.full((len(R), len(days)), np.nan); LATE = np.zeros_like(P, bool); NOSRC = np.zeros_like(P, bool); short = {}
gaps = []
for i, (key, r) in enumerate(R.items()):
    lose = short_losses(key) if key in rows else {}; short[key] = []
    if lose: mine = union([np.load(OUT / "segments" / (s + ".npy")) for s in rows[key]], r["least"])
    for j, d in enumerate(days * DAY):
        w = clip(r["dep"], d, d + DAY); inw = (w[:, 1] - w[:, 0]).sum()
        if inw < 3600: continue
        if r["late"] and d > r["last"] and r["dep"][-1, 1] > r["last"]: LATE[i, j] = True; continue
        if d < r["begin"]: NOSRC[i, j] = True; continue
        if d + DAY > r["to"]: LATE[i, j] = True; continue
        if "daily" in r:
            if d >= r["end"]: LATE[i, j] = True
            else: P[i, j] = min(100, r["daily"].get(d // DAY, 0) * (DAY / inw if inw < DAY else 1))
            continue
        lo, hi = np.searchsorted(r["seg"][:, 1], d), np.searchsorted(r["seg"][:, 0], d + DAY)
        have = sum((np.minimum(r["seg"][lo:hi, 1], b) - np.maximum(r["seg"][lo:hi, 0], a)).clip(0).sum() for a, b in w)
        P[i, j] = min(100, 100 * have / inw)
        if d // DAY in lose and P[i, j]:
            a, b = np.searchsorted(mine[:, 1], d), np.searchsorted(mine[:, 0], d + DAY)
            got = np.clip(np.minimum(mine[a:b, 1], d + DAY) - np.maximum(mine[a:b, 0], d), 0, None).sum()      # only the bucket's part of the day
            P[i, j] = max(0, P[i, j] - 100 * min(got, have) * (1 - lose[d // DAY]) / inw); short[key].append(int(d // DAY))
        if d + DAY > r["review"] and P[i, j] < 99: P[i, j] = np.nan; LATE[i, j] = True                         # may still come back from the Navy's review
        if r["late"] and have: P[i, j] = 100                               # deep profilers: a day with a profile
        if not r["late"] and d + DAY > r["end"] and CHECKED - r["end"] < 3 * DAY: P[i, j] = np.nan; LATE[i, j] = True
    first, step = max(r["dep"][0, 0], r["begin"], day0 * DAY), DAY if r["late"] or "daily" in r else 3600
    edges = np.concatenate([[[first, first]], r["seg"], [[r["end"], r["end"]]]])
    for (_, a), (b, _) in zip(edges[:-1], edges[1:]):
        for u, v in clip(r["dep"], a, b) if b > a else []:                 # only while deployed
            if v - u >= step:
                gaps.append({"row": key, "start": u, "end": v, "still": v >= r["end"] - 60 and not r["late"]})

# What else stopped within 15 minutes: of the instruments that were recording just before.
def recording(r, t):
    k = np.searchsorted(r["seg"][:, 0], t, "right") - 1
    return k >= 0 and r["seg"][k, 1] >= t
live = [k for k, r in R.items() if not r["late"] and "echo" not in k and "daily" not in r and k not in SEG]   # with true start times, and no review by the Navy
ends = {k: R[k]["seg"][:, 1] for k in live}
starts_dep = {k: R[k]["dep"] for k in R}
for g in gaps:
    t, me = g["start"], g["row"]
    on = [k for k in live if k[:27] != me[:27] and (recording(R[k], t - 1800) )]
    # stopped: the stretch being recorded half an hour before ends within 15 minutes of t and data stay away 30 minutes
    stop = []
    for k in on:
        j = np.searchsorted(R[k]["seg"][:, 0], t - 1800, "right") - 1; e = R[k]["seg"][j, 1]
        nxt = R[k]["seg"][j + 1, 0] if j + 1 < len(R[k]["seg"]) else np.inf
        if abs(e - t) <= 900 and nxt - e >= 1800: stop.append(k)
    node = lambda k: k[:14]
    same = [k for k in on if node(k) == node(me)]; samestop = [k for k in stop if node(k) == node(me)]
    g.update(others_recording=len(on), others_stopped=len(stop), same_node=f"{len(samestop)}/{len(same)}",
             stopped=" ".join(k[9:] if False else k for k in stop))
    d = starts_dep[me]
    changed = any(abs(t - x) < 1.5 * DAY or abs(g["end"] - x) < 1.5 * DAY for x in d[:, 0]) and len(dep[me[:27]]) > 1 or \
              any(g["start"] - DAY <= s <= g["end"] + DAY for s, _ in dep[me[:27]][1:])
    if on and len(stop) >= .6 * len(on) and len(on) >= 5: g["pattern"] = "most of the array stopped together"
    elif samestop and len(samestop) == len(same) and len(stop) == len(samestop): g["pattern"] = "its junction box stopped"
    elif len(stop) >= 2: g["pattern"] = "several instruments stopped together"
    elif len(stop) == 1: g["pattern"] = "one other stopped with it"
    else: g["pattern"] = "only this instrument"
    if changed: g["pattern"] += "; around a change of instrument"
    if me in SEG: g["pattern"] += " (hydrophone: the Navy's review also leaves gaps)" if g["pattern"].startswith("only") else ""
    if "daily" in R[me]: g["pattern"] = "whole days, start time not known" + ("; around a change of instrument" if changed else "")
    if R[me]["late"]: g["pattern"] = "profiler record" + ("; around a change of instrument" if changed else "")

with open(RESULTS / "daily_percent.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["instrument"] + [iso(d * DAY)[:10] for d in days])
    for i, k in enumerate(R):
        w.writerow([k] + ["late" if LATE[i, j] else "no source" if NOSRC[i, j] else "" if np.isnan(P[i, j]) else f"{P[i, j]:.1f}" for j in range(len(days))])
gaps.sort(key=lambda g: (g["row"], g["start"]))
with open(RESULTS / "gaps.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["instrument", "name", "start", "end", "hours", "still_open", "pattern", "others_recording", "others_stopped", "same_junction_box", "which_stopped", "gold_copy", "times"])
    for g in gaps:
        w.writerow([g["row"], names.get(g["row"][:27], ""), iso(g["start"]), iso(g["end"]), round((g["end"] - g["start"]) / 3600, 1), "yes" if g["still"] else "",
                    g["pattern"], g["others_recording"], g["others_stopped"], g["same_node"], g["stopped"],
                    "" if g["end"] - g["start"] < 11.5 * 3600 or g["row"] not in rows else "could not be read" if iso(g["start"]) in R[g["row"]]["unread"] else "missing there too",
                    "whole days" if "daily" in R[g["row"]] else "within five minutes" if g["row"] in SEG else "within a minute"])
with open(RESULTS / "summary.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["instrument", "name", "deployed_days", "mean_percent", "days_without_data", "gaps_1h_or_more", "longest_gap_days", "last_sample", "days_only_in_gold_copy", "days_with_short_losses", "days_before_the_server_starts", "days_late", "source", "note"])
    for i, (k, r) in enumerate(R.items()):
        mine = [g for g in gaps if g["row"] == k]; p = P[i][~np.isnan(P[i])]
        w.writerow([k, names.get(k[:27], ""), len(p), round(p.mean(), 1), int((p == 0).sum()), len(mine), round(max((g["end"] - g["start"]) / DAY for g in mine), 1) if mine else 0, iso(r["last"] - DAY)[:10] if "daily" in r else iso(r["last"]), round(r["filled"], 1), len(short[k]), int(NOSRC[i].sum()), int(LATE[i].sum()), r["source"],
                    f"{len(NOTIME)} days have samples without time stamps: " + " ".join(iso(x * DAY)[:10] for x in NOTIME) if "SCPR" in k else ""])
np.savez_compressed(OUT / "matrix.npz", percent=P, late=LATE, nosource=NOSRC, rows=np.array(list(R)), days=days)

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
order = sorted(range(len(R)), key=lambda i: list(R)[i]); keys = list(R)
n = len(days) // 7; img = np.full((len(R), n), np.nan)
import warnings; warnings.simplefilter("ignore")
for a, i in enumerate(order): img[a] = np.nanmean(P[i, :n * 7].reshape(n, 7), axis=1)
fig, ax = plt.subplots(figsize=(18, 12)); cm = plt.get_cmap("RdYlBu").copy(); cm.set_bad("0.88")
im = ax.imshow(np.ma.masked_invalid(img), aspect="auto", cmap=cm, vmin=0, vmax=100, interpolation="nearest")
for a, i in enumerate(order):
    for w_ in np.flatnonzero(NOSRC[i, :n * 7].reshape(n, 7).all(1)): ax.add_patch(plt.Rectangle((w_ - .5, a - .5), 1, 1, color="#8f8f8f", lw=0))
    for w_ in np.flatnonzero(LATE[i, :n * 7].reshape(n, 7).any(1)): ax.add_patch(plt.Rectangle((w_ - .5, a - .5), 1, 1, color="#c9b6e4", lw=0))
ax.set_yticks(range(len(R)), [f"{names.get(keys[i][:27], '')}{keys[i][27:]}  {keys[i][:27]}" for i in order], fontsize=7)
yrs = range(2015, time.gmtime(CHECKED).tm_year + 1); ax.set_xticks([(unix(f"{y}-01-01") / DAY - day0) / 7 for y in yrs], yrs)
fig.colorbar(im, ax=ax, label="% of the time in the water with samples (weekly mean)", pad=.01)
ax.set_title(f"Data from the cabled array's geophysical instruments, checked {iso(CHECKED)} UTC", fontsize=13)
for x, (c, t) in zip((0, .13, .43), (("0.88", "not deployed"), ("#8f8f8f", "deployed, but before the server's first data"), ("#c9b6e4", "not delivered yet"))):
    ax.add_patch(plt.Rectangle((x, -.052), .012, .014, color=c, transform=ax.transAxes, clip_on=False)); ax.text(x + .016, -.045, t, transform=ax.transAxes, va="center", fontsize=9)
fig.savefig(OUT / "matrix.png", dpi=110, bbox_inches="tight")
from PIL import Image; Image.open(OUT / "matrix.png").convert("RGB").quantize(128).save(RESULTS / "matrix.png", optimize=True)      # a third of the size: it is saved every day
print(len(R), "rows,", len(days), "days,", len(gaps), "gaps")
