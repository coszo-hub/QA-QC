"""EarthScope's percent of each day with data (MUSTANG percent_availability), a file a year. work/earthscope/pa_<year>.csv
Every year is read each time: the percents are sometimes worked out again. MHZ and MNZ are the 8 Hz channels."""
import sys, time, urllib.request
from common import WORK, mark

URL = ("https://service.earthscope.org/mustang/measurements/1/query?metric=percent_availability&net=OO&cha=HHZ,EHZ,BNZ,HDH,HNZ,MHZ,MNZ"
       "&format=csv&timewindow=%d-01-01,%d-01-01")
now = time.gmtime(); year = now.tm_year; ok = True
D = WORK / "earthscope"; D.mkdir(parents=True, exist_ok=True)
for y in range(2014, year + 1):
    f = D / f"pa_{y}.csv"; old = f.stat().st_size if f.exists() else 0; new = b""
    for i in range(4):
        try: new = urllib.request.urlopen(URL % (y, y + 1), timeout=600).read(); break
        except Exception as e: print(y, e); time.sleep(5 * (i + 1))
    if len(new) >= max(.95 * old, 200): f.write_bytes(new); print(y, len(new), "bytes")
    elif y == year and now.tm_yday <= 7: print(y, "nothing yet")
    else: ok = False; print(y, len(new), "bytes, shorter than the", old, "we have: kept the old file")
if ok: mark(["earthscope"])
sys.exit(not ok)
