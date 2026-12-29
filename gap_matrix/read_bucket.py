"""Find when each instrument's data in OOI's public bucket (ooi-data) have samples.

Reads only the time array of each stream, one block at a time, and keeps for each block the stretches of time
that have samples, and for each day the number of samples and their usual spacing. A block already read is read again only if OOI has changed it (its ETag).
Writes work/streams.json, work/segments/<stream>.npy (start, end of each stretch, seconds since 1970, UTC) and
work/counts/<stream>.npy (day since 1970, samples, median spacing)."""
import csv, json, re, sys, time, urllib.request, urllib.parse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numcodecs, numpy as np
from common import INPUTS, WORK

BUCKET = "https://ooi-data.s3.us-west-2.amazonaws.com/"
TO_UNIX = 2208988800          # seconds from 1900-01-01 to 1970-01-01


def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            err = e
        except Exception as e:
            err = e
        time.sleep(2 ** i)
    raise err


def listing(prefix, delimiter=""):
    """Every key under a prefix (or, with a delimiter, every folder)."""
    out, token = [], ""
    while True:
        q = {"list-type": 2, "prefix": prefix}
        if delimiter: q["delimiter"] = delimiter
        if token: q["continuation-token"] = token
        x = get(BUCKET + "?" + urllib.parse.urlencode(q)).decode()
        if delimiter:
            out += [p.rstrip("/") for p in re.findall(r"<CommonPrefixes><Prefix>([^<]+)<", x)]
        else:
            for c in re.findall(r"<Contents>(.*?)</Contents>", x, re.S):
                f = lambda t: re.search(rf"<{t}>([^<]*)<", c).group(1)
                out.append((f("Key"), f("ETag").replace("&quot;", ""), int(f("Size")), f("LastModified")))
        token = (re.search(r"<NextContinuationToken>([^<]+)<", x) or [None, ""])[1]
        if not token:
            return out


def least_gap(stream):
    """Seconds without a sample that count as a gap: a minute, or longer where the instrument samples in turns."""
    if "echo_sounding" in stream: return 1800      # one every 10 minutes
    if "HPIES" in stream: return 900                # the electric field stops for minutes at a time while it sounds
    if "PD-DP0" in stream: return 10800            # deep profilers rest an hour or two between profiles
    return 60


def describe(stream):
    try:
        m = json.loads(get(BUCKET + stream + "/time/zarr.json"))
        codecs = [c["name"] for c in m["codecs"]]
        assert codecs == ["bytes", "zstd"] and m["data_type"] == "float64", codecs
        units, chunk, sep = m["attributes"]["units"], m["chunk_grid"]["configuration"]["chunk_shape"][0], "/time/c/"
        codec, dtype = {"id": "zstd"}, "<f8"
    except urllib.error.HTTPError:
        m = json.loads(get(BUCKET + stream + "/time/.zarray"))
        assert not m["filters"], m["filters"]
        units = json.loads(get(BUCKET + stream + "/time/.zattrs"))["units"]
        chunk, sep, codec, dtype = m["chunks"][0], "/time/", m["compressor"], m["dtype"]
    assert units.startswith("seconds since 1900-01-01"), units
    blocks = {}
    for key, etag, size, when in listing(stream + sep):
        name = key[len(stream + sep):]
        if name.isdigit():
            blocks[int(name)] = (key, etag, size, when)
    n = m["shape"][0]
    want = (n - 1) // chunk + 1 if n else 0
    missing = [k for k in range(want) if k not in blocks]
    return {"stream": stream, "samples": n, "chunk": chunk, "codec": codec, "dtype": dtype, "least_gap": least_gap(stream),
            "blocks": {k: blocks[k] for k in range(want) if k in blocks}, "missing_blocks": missing}


def read_block(job):
    stream, k, etag, key, codec, dtype, keep, least = job
    kept = WORK / "cache" / f"{stream}__{k}.npz"
    if kept.exists():
        z = np.load(kept)
        if "counts" in z and str(z["etag"]) == etag and int(z["keep"]) == keep and int(z["least"]) == least:
            return stream, k, z["segments"], z["info"], z["counts"], 0
    raw = get(BUCKET + key)
    t = np.frombuffer(numcodecs.get_codec(codec).decode(raw), dtype)[:keep].astype("f8")
    empty = int((~np.isfinite(t)).sum())
    t = t[np.isfinite(t)] - TO_UNIX
    odd = (t < 1356998400) | (t > time.time() + 86400)      # before 2013 or in the future
    t, bad = t[~odd], int(odd.sum())
    back = int((np.diff(t) < 0).sum())
    if back: t = np.sort(t)
    d = np.diff(t)
    step = float(np.median(d[d > 0])) if (d > 0).any() else 0.0
    cut = np.flatnonzero(d > least)
    seg = np.column_stack([t[np.r_[0, cut + 1]], t[np.r_[cut, len(t) - 1]]]) if len(t) else np.zeros((0, 2))
    info = np.array([len(t), step, back, int((d == 0).sum()), empty, bad], float)
    day = np.floor(t / 86400).astype("i8"); first = np.flatnonzero(np.r_[True, np.diff(day) > 0]) if len(t) else np.zeros(0, int)
    counts = np.array([[day[a], len(u := np.unique(t[a:b])), np.median(np.diff(u)) if len(u) > 1 else 0]
                       for a, b in zip(first, np.r_[first[1:], len(t)])], float).reshape(-1, 3)
    np.savez(kept, etag=etag, keep=keep, least=least, segments=seg, info=info, counts=counts)
    return stream, k, seg, info, counts, len(raw)


def main():
    t0 = time.time()
    refs = sorted(r["instrument"] for r in csv.DictReader(open(INPUTS / "instruments.csv")))
    (WORK / "cache").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as ex:
        streams = [s for r in ex.map(lambda r: listing(r + "-", "/"), refs) for s in r]
        if len(sys.argv) > 1: streams = [s for s in streams if re.search(sys.argv[1], s)]
        info = {d["stream"]: d for d in ex.map(describe, streams)}
    jobs = [(s, k, b[1], b[0], d["codec"], d["dtype"], min(d["chunk"], d["samples"] - k * d["chunk"]), d["least_gap"])
            for s, d in info.items() for k, b in d["blocks"].items()]
    print(len(refs), "instruments,", len(info), "streams,", len(jobs), "blocks,",
          round(sum(b[2] for d in info.values() for b in d["blocks"].values()) / 1e9, 1), "GB in all", flush=True)
    got, read, n_read = {s: [] for s in info}, 0, 0
    with ProcessPoolExecutor(8) as ex:
        for i, (s, k, seg, x, counts, size) in enumerate(ex.map(read_block, jobs)):
            got[s].append((k, seg, x, counts)); read += size; n_read += size > 0
            if i % 200 == 199: print(i + 1, "blocks", round(read / 1e9, 1), "GB", round(time.time() - t0), "s", flush=True)
    (WORK / "segments").mkdir(parents=True, exist_ok=True)
    (WORK / "counts").mkdir(exist_ok=True)
    out = {}
    for s, parts in got.items():
        seg = np.concatenate([p[1] for p in parts]); seg = seg[np.argsort(seg[:, 0])]
        merged = []                                        # blocks can touch, overlap or be out of order
        for a, b in seg:
            if merged and a - merged[-1][1] <= info[s]["least_gap"]: merged[-1][1] = max(merged[-1][1], b)
            else: merged.append([a, b])
        np.save(WORK / "segments" / (s + ".npy"), np.array(merged))
        c = np.concatenate([p[3] for p in parts]); days, at = np.unique(c[:, 0], return_inverse=True)
        n = np.bincount(at, c[:, 1])                       # a day split over two blocks: add, and keep the longer part's spacing
        big = np.lexsort((c[:, 1], c[:, 0])); spacing = c[big][np.searchsorted(c[big][:, 0], days, "right") - 1, 2]
        np.save(WORK / "counts" / (s + ".npy"), np.column_stack([days, n, spacing]))
        x = np.array([p[2] for p in parts])
        out[s] = {"instrument": s[:27], "samples": info[s]["samples"], "least_gap": info[s]["least_gap"],
                  "steps": sorted({round(v, 2) for v in x[:, 1]}), "backward": int(x[:, 2].sum()),
                  "repeated": int(x[:, 3].sum()), "empty_times": int(x[:, 4].sum()), "impossible_times": int(x[:, 5].sum()),
                  "missing_blocks": info[s]["missing_blocks"], "stretches": len(merged),
                  "first": merged[0][0], "last": merged[-1][1], "last_written": max(b[3] for b in info[s]["blocks"].values())}
    (WORK / "streams.json").write_text(json.dumps({"checked": time.time(), "streams": out}, indent=1))
    print("read", n_read, "blocks,", round(read / 1e9, 2), "GB in", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
