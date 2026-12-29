"""SCPR days whose size could mean lines without time stamps (47 characters in place of 80): read the first line and see. work/files/scpr_lines.json {file: [size, bare or stamped]}"""
import json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from read_files import OUT, ROOT
f = OUT / "scpr_lines.json"; old = json.loads(f.read_text()) if f.exists() else {}
size = json.loads((OUT / "sizes.json").read_text())
todo = [k for k, v in size.items() if "PARO" in k and "purgatory" not in k and v and v < 6.7e6 and old.get(k, [0])[0] != v]


def first(k):
    key, p = k.split("|")
    try: b = urllib.request.urlopen(ROOT[key] + p, timeout=60).read(400).lstrip(b"\0").decode("ascii", "replace")
    except Exception: return k, None
    return k, [size[k], "bare" if b.lstrip().startswith("*") else "stamped"]


with ThreadPoolExecutor(8) as pool: new = {k: v for k, v in pool.map(first, todo) if v}
f.write_text(json.dumps(old | new)); print(len(todo), "asked;", len(todo) - len(new), "no answer")
