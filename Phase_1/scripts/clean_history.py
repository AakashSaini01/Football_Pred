"""Clean the raw history and write data/clean/*.

    python scripts/clean_history.py [--since 1970-01-01]

Outputs (all in data/clean, not committed to Git):
  matches_international.csv, matches_clubs.csv, aliases.csv,
  rejected.csv (every rejected row with its reason),
  coverage.csv (competition x year), coverage_report.md (read this one)
"""
import argparse
import csv
import json
import sys
from collections import Counter
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.history.cleaning import (  # noqa: E402
    CleanMatch, CleanResult, clean_clubs, clean_internationals, competition_summary,
    coverage_rows, parse_date,
)

RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"
MATCH_COLUMNS = [f.name for f in fields(CleanMatch)]
CLUB_COLUMNS = ["home", "away", "date", "gh", "ga", "full_time", "competition",
                "home_country", "away_country", "level"]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def read_clubs(path):
    import pyarrow.parquet as pq

    for batch in pq.ParquetFile(path).iter_batches(batch_size=100_000, columns=CLUB_COLUMNS):
        yield from batch.to_pylist()


def write_matches(path, matches):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(MATCH_COLUMNS)
        for m in matches:
            w.writerow(["" if getattr(m, c) is None else getattr(m, c) for c in MATCH_COLUMNS])


def report(results: dict[str, CleanResult], coverage, since) -> str:
    lines = ["# History coverage report", "", f"Data from {since} onwards.", ""]
    for name, res in results.items():
        s = res.stats
        lines += [f"## {name}", "",
                  f"- Rows read: {s['rows_read']:,}",
                  f"- Before {since} (skipped): {s['before_cutoff']:,}",
                  f"- Kept: {s['kept']:,}",
                  f"- Rejected: {len(res.rejections):,}"]
        if s["competition_filled_from_team_country"]:
            lines.append(f"- Competition name filled in from the teams' country: "
                         f"{s['competition_filled_from_team_country']:,}")
        lines.append("")
        reasons = Counter(r.reason for r in res.rejections)
        for reason, n in reasons.most_common():
            lines.append(f"  - {reason}: {n:,}")
        no90 = sum(1 for m in res.matches if m.home_score_90 is None)
        lines += ["", f"- Kept matches without a known 90-minute result: {no90:,} "
                      "(excluded from model training and accuracy)", ""]

    lines += ["## Matches per year", "", "| Year | International | Clubs |", "|---|---|---|"]
    per = {n: Counter(m.match_date.year for m in r.matches) for n, r in results.items()}
    names = list(results)
    years = sorted(set().union(*[set(c) for c in per.values()]))
    for y in years:
        lines.append(f"| {y} | {per[names[0]].get(y, 0):,} | {per[names[1]].get(y, 0):,} |")

    lines += ["", "## Coverage by competition", "",
              "Years missing = years between the first and last match with no matches at all.", "",
              "| Competition | First | Last | Matches | Years missing |", "|---|---|---|---|---|"]
    for s in competition_summary(coverage):
        miss = ", ".join(map(str, s["missing_years"][:8])) + (" ..." if len(s["missing_years"]) > 8 else "")
        lines.append(f"| {s['competition']} | {s['first_year']} | {s['last_year']} | "
                     f"{s['matches']:,} | {miss or '-'} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="1970-01-01")
    args = ap.parse_args()
    since = parse_date(args.since)
    for needed in ("results.csv", "shootouts.csv", "former_names.csv", "games.parquet"):
        if not (RAW / needed).exists():
            sys.exit(f"Missing data/raw/{needed}. Run: python scripts/download_history.py")
    CLEAN.mkdir(parents=True, exist_ok=True)

    print("cleaning internationals ...")
    intl = clean_internationals(read_csv(RAW / "results.csv"), read_csv(RAW / "shootouts.csv"),
                                read_csv(RAW / "former_names.csv"), since)
    print("cleaning clubs (about a minute) ...")
    clubs = clean_clubs(read_clubs(RAW / "games.parquet"), since)
    results = {"International teams (martj42)": intl, "Clubs (schochastics)": clubs}

    write_matches(CLEAN / "matches_international.csv", intl.matches)
    write_matches(CLEAN / "matches_clubs.csv", clubs.matches)
    with open(CLEAN / "aliases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["alias", "source", "team_name", "team_country", "is_national"])
        for a in sorted(intl.aliases | clubs.aliases, key=lambda x: tuple(str(i) for i in x)):
            w.writerow(["" if v is None else v for v in a])
    with open(CLEAN / "rejected.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source", "reason", "row"])
        for res in results.values():
            for r in res.rejections:
                w.writerow([r.source, r.reason, json.dumps(r.row, default=str, ensure_ascii=False)])
    coverage = coverage_rows(intl.matches + clubs.matches)
    with open(CLEAN / "coverage.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["competition", "year", "matches", "matches_with_90min_result"])
        w.writerows(coverage)
    (CLEAN / "coverage_report.md").write_text(report(results, coverage, since), encoding="utf-8")
    for name, res in results.items():
        print(f"{name}: kept {res.stats['kept']:,}, rejected {len(res.rejections):,}")
    print("Read data/clean/coverage_report.md")


if __name__ == "__main__":
    main()
