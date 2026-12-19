"""Load cleaned history into Supabase.

    python scripts/load_history.py --dry-run          # counts only, nothing is sent
    python scripts/load_history.py                    # internationals from 1970, clubs from 2000
    python scripts/load_history.py --clubs-from 2010  # smaller, if you run out of space

Needs SUPABASE_URL and SUPABASE_SERVICE_KEY in .env. Running it twice is safe.
Check your database size afterwards (see README).
"""
import argparse
import csv
import os
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
load_dotenv(ROOT / ".env")

from app.history.cleaning import CleanMatch, Rejection, parse_bool  # noqa: E402
from app.history.loader import RestApi, load_history  # noqa: E402

CLEAN = ROOT / "data" / "clean"


def opt_int(v):
    return None if v == "" else int(v)


def read_matches(path, from_year):
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = date.fromisoformat(r["match_date"])
            if d.year < from_year:
                continue
            out.append(CleanMatch(
                source=r["source"], competition=r["competition"],
                competition_country=r["competition_country"] or None,
                competition_type=r["competition_type"], match_date=d,
                home_name=r["home_name"], home_country=r["home_country"] or None,
                away_name=r["away_name"], away_country=r["away_country"] or None,
                is_national=parse_bool(r["is_national"]), neutral=parse_bool(r["neutral"]),
                home_score=int(r["home_score"]), away_score=int(r["away_score"]),
                home_score_90=opt_int(r["home_score_90"]), away_score_90=opt_int(r["away_score_90"]),
                went_beyond_90=None if r["went_beyond_90"] == "" else parse_bool(r["went_beyond_90"])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--international-from", type=int, default=1970)
    ap.add_argument("--clubs-from", type=int, default=2000)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not (CLEAN / "matches_clubs.csv").exists():
        sys.exit("Run python scripts/clean_history.py first.")

    matches = (read_matches(CLEAN / "matches_international.csv", args.international_from)
               + read_matches(CLEAN / "matches_clubs.csv", args.clubs_from))
    aliases = set()
    with open(CLEAN / "aliases.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            aliases.add((r["alias"], r["source"], r["team_name"], r["team_country"] or None,
                         parse_bool(r["is_national"])))
    rejections = []
    csv.field_size_limit(10**7)
    import json
    with open(CLEAN / "rejected.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rejections.append(Rejection(r["source"], r["reason"], json.loads(r["row"])))

    print(f"{len(matches):,} matches to load "
          f"(internationals from {args.international_from}, clubs from {args.clubs_from}); "
          f"{len(rejections):,} rejected rows to log")
    if args.dry_run:
        print("dry run: nothing sent")
        return
    url, key = os.environ.get("SUPABASE_URL", ""), os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not url or not key:
        sys.exit("SUPABASE_URL and SUPABASE_SERVICE_KEY are required in .env")
    result = load_history(RestApi(url, key), matches, aliases, rejections,
                          "martj42 + schochastics", len(matches) + len(rejections))
    print("done:", result)


if __name__ == "__main__":
    main()
