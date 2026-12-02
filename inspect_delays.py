"""Shows which column names each downloaded TTC delay file uses, with one example row.
Run from the project folder:   python inspect_delays.py
(Reads the files get_data.py already saved in data/raw/delays, nothing is downloaded.)"""
import glob
from pathlib import Path

import pandas as pd

from get_data import read_any

groups = {}
files = sorted(glob.glob(str(Path("data") / "raw" / "delays" / "*")))
if not files:
    raise SystemExit("No files in data/raw/delays. Run this from the project folder (the one with get_data.py).")
for f in files:
    for sheet in read_any(f):
        cols = tuple(str(c).strip() for c in sheet.columns)
        g = groups.setdefault(cols, {"files": set(), "rows": 0, "example": None, "dates": []})
        g["files"].add(Path(f).name)
        g["rows"] += len(sheet)
        if g["example"] is None and len(sheet):
            g["example"] = {str(k).strip(): str(v)[:40] for k, v in sheet.iloc[0].items()}
        date_col = next((c for c in sheet.columns if "date" in str(c).lower()), None)
        if date_col is not None:
            d = pd.to_datetime(sheet[date_col], errors="coerce").dropna()
            if len(d):
                g["dates"] += [d.min(), d.max()]

for i, (cols, g) in enumerate(groups.items(), 1):
    span = f"{min(g['dates']).date()} to {max(g['dates']).date()}" if g["dates"] else "no dates found"
    print(f"\n=== Column set {i}: {g['rows']:,} rows, {len(g['files'])} file(s), {span}")
    print("columns:", list(cols))
    print("example:", g["example"])
