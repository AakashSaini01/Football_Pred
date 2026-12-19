"""Download the raw historical datasets into data/raw (not committed to Git).

    python scripts/download_history.py          # skips files you already have
    python scripts/download_history.py --force  # download again

Sources and licences:
  martj42/international_results  CC0
  schochastics/football-data     ODC-BY (credit required)
"""
import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
MARTJ = "https://raw.githubusercontent.com/martj42/international_results/master/"
SCHO = "https://raw.githubusercontent.com/schochastics/football-data/master/data/results/"
FILES = {
    "results.csv": MARTJ + "results.csv",
    "shootouts.csv": MARTJ + "shootouts.csv",
    "former_names.csv": MARTJ + "former_names.csv",
    "games.parquet": SCHO + "games.parquet",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    log = []
    for name, url in FILES.items():
        path = RAW / name
        if path.exists() and not args.force:
            print(f"have {name}")
        else:
            print(f"downloading {name} ...")
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        log.append(f"{name}\t{path.stat().st_size} bytes\tsha256:{digest}\t{url}")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (RAW / "SOURCES.txt").write_text(f"Checked {stamp}\n" + "\n".join(log) + "\n", encoding="utf-8")
    print("done. See data/raw/SOURCES.txt")


if __name__ == "__main__":
    main()
