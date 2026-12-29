"""Folders, and when each source was last read whole."""
import json, time
from pathlib import Path

HERE = Path(__file__).parent
INPUTS, WORK, RESULTS = HERE / "inputs", HERE / "work", HERE / "results"      # work: what has been read so far, not in git
SEEN = WORK / "seen.json"


def seen():
    return json.loads(SEEN.read_text()) if SEEN.exists() else {}


def mark(sources):
    """These were read whole just now. The matrix calls later days of a source that was not "late", never a gap."""
    SEEN.write_text(json.dumps(seen() | {s: time.time() for s in sources}, indent=1))
