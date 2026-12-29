"""List the files of the instruments kept as plain files (names, sizes, times only; no data are downloaded).

work/files/<instrument>.json  {day: [[name, size, written], ...]}; finished days are kept and
the last 90 are listed again; once a week every day is, since the Navy can return pieces of any day."""
import json, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from common import WORK, mark, seen

OUT = WORK / "files"; OUT.mkdir(parents=True, exist_ok=True)
RAW = "https://rawdata.oceanobservatories.org/files/"; PI = "http://piweb.ooirsn.uw.edu/"
ROOT = {p.replace("/", "-"): RAW + p + "/" for p in
        ["CE02SHBP/LJ01D/HYDBBA106", "CE04OSBP/LJ01C/HYDBBA105", "CE04OSBP/LJ01C/HYDBBA110", "RS01SBPS/PC01A/HYDBBA103",
         "RS01SLBS/LJ01A/HYDBBA102", "RS03AXBS/LJ03A/HYDBBA302", "RS03AXPS/PC03A/HYDBBA303", "RS03INT1/MJ03C/THSPHA301"]}
ROOT |= {"SCPRAA301_SCPR": PI + "scpr/data/SCPRAA301_SCPR/", "SCPRAA301_PARO1": PI + "scpr/data/SCPRAA301_PARO1/",
         "SCPRAA301_PARO2": PI + "scpr/data/SCPRAA301_PARO2/", "A0ABPA301": PI + "a0a/data/A0ABPA301_data/",
         "COVIS_archive": PI + "covis/data/COVIS/", "COVIS_inbox": PI + "covis/data/INBOX/",
         "OVRSRA101": PI + "marum/data/OVRSRA101/", "QNTSRA101": PI + "marum/data/QNTSRA101/", "CTDPFA110": PI + "marum/data/CTDPFA110/"}


def page(url):
    for k in range(4):
        try:
            return urllib.request.urlopen(url, timeout=90).read().decode("utf8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404: return ""
        except Exception: pass
        time.sleep(3 * (k + 1))
    return None                                                   # could not be read


def links(html):
    """(name, written, size) of each entry; folders end in /."""
    out = []
    for m in re.finditer(r'<a href="(?:\./)?([^"?/][^"/]*/?)"[^>]*>.*?</a>(.*?)(?=<a |$)', html, re.S):
        t = re.sub(r"<[^>]*>", " ", m[2]); d = re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", t)
        z = re.match(r"\s*(\d+(?:\.\d+)?)\s*([KMG]?)(?=\s|$)", t.split(d[0])[1]) if d else None
        out.append((m[1], d[0] if d else "", float(z[1]) * {"": 1, "K": 1e3, "M": 1e6, "G": 1e9}[z[2]] if z else None))
    return out


def walk(url, depth, pool, keep):
    """Every folder under url down to `depth` levels of numbers; returns {path: entries} for the last level, and whether all could be read."""
    level, ok = [""], True
    for _ in range(depth):
        pages = list(pool.map(lambda p: page(url + p), level)); ok = ok and all(h is not None for h in pages)
        level = [p + n for p, h in zip(level, pages) if h for n, _, _ in links(h) if re.fullmatch(r"\d{2,4}/", n)]
    todo = [p for p in level if p not in keep]
    out = {p: (links(h) if h is not None else None) for p, h in zip(todo, pool.map(lambda p: page(url + p), todo))}
    return out, ok and bool(level) and None not in out.values()


if __name__ == "__main__":
    want = re.compile(sys.argv[1] if len(sys.argv) > 1 else ".")
    failed = []
    with ThreadPoolExecutor(8) as pool:
        for key, url in ROOT.items():
            if not want.search(key): continue
            t0 = time.time(); f = OUT / (key + ".json"); old = json.loads(f.read_text()) if f.exists() else {}
            depth = 3 if key[2:4].isdigit() and "HYDBB" in key else 0 if key in ("COVIS_archive", "COVIS_inbox") else 2
            whole = depth == 3 and time.time() - seen().get(key + " every day", 0) > 6.5 * 86400
            recent = [p for p in sorted(old) if not p.endswith('addendum')][-90 if depth == 3 else -2:]
            keep = {p for p, v in old.items() if p not in recent and v is not None} if depth and not whole else set()
            if depth: new, ok = walk(url, depth, pool, keep)
            else:
                h = page(url); new = {"": links(h)} if h else {}; ok = bool(new)      # unreadable: keep the list we have
            n = old | {p: v for p, v in new.items() if v is not None or p not in old}
            more = [p for p, v in n.items() if v and (p in new or p + "addendum" not in n) and any(x[0] == "addendum/" for x in v)]
            n |= {p + "addendum": links(h) if h is not None else None for p, h in zip(more, pool.map(lambda p: page(url + p + "addendum/"), more))}
            f.write_text(json.dumps(n))                            # addendum: stretches the Navy reviewed, returned later
            print(key, len(n), "folders", sum(len(v or []) for v in n.values()), "entries; unread", sum(v is None for v in n.values()),
                  min(n, default=""), max(n, default=""), f"{time.time()-t0:.0f} s", "" if ok else "NOT ALL READ", flush=True)
            if ok: mark([key] + [key + " every day"] * whole)
            else: failed.append(key)
    sys.exit("not all read: " + " ".join(failed) if failed else 0)
