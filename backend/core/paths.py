"""Filesystem locations. Everything is relative to the project root so the folder can be moved."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed"            # history shipped with the repository (the public search keeps only 12 months)
DATA = Path(os.environ.get("BERTH_DATA_DIR", ROOT / "data"))
CACHE = DATA / "cache"
LIVE = DATA / "live"                     # observations collected after the seed, one file per day
for p in (CACHE, LIVE):
    p.mkdir(parents=True, exist_ok=True)
