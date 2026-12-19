# Football Predictor

Portfolio project: football match predictions with live scores, built with React (Vite), Flask and Supabase.
Status: **Phase 2 of 7 (history import and cleaning)**.

## Setup

1. Create a Supabase project. Copy `.env.example` to `.env` and fill in the Supabase values
   (Project Settings > API). Keep `.env` out of Git (it is already in `.gitignore`).
2. Run `supabase/migrations/0001_schema.sql` in the Supabase SQL editor.
3. In Supabase, Authentication > Providers, make sure Email is enabled.
4. Create free keys at Highlightly and football-data.org and add them to `.env`.

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd backend && python -m pytest          # tests
cd .. && python scripts/check_providers.py   # real provider calls (1-2 requests each)
flask --app api/index run --port 5000   # backend
cd frontend && npm install && npm run dev    # frontend, in a second terminal
```

## How to check Phase 1

- All backend tests pass.
- In Supabase Table Editor you see 14 tables, each marked "RLS enabled".
- `check_providers.py` prints status 200 for both providers. Read the output: does Highlightly return
  today's matches, and what is the page size and daily quota? Tell me what it shows before Phase 4.
- Open the frontend, sign up, confirm your email, sign in. The page says your session is accepted by the Flask API.
- Signed out, `GET /api/me` returns 401.

## Data sources and attribution (so far)

- International results: martj42/international_results (CC0).
- Club history: schochastics/football-data (ODC-BY; credit required).
- Live and upcoming: Highlightly free plan, with football-data.org as backup. Check their current terms before launch.

## Notes

- The Supabase anon key in the frontend is public by design; Row Level Security blocks all direct table access.
  The secret key and provider keys exist only on the backend.
- Vercel deployment config is added in Phase 7.

## Phase 2: historical data

Run from the project root, in this order:

```
pip install -r requirements.txt            # adds pyarrow
python scripts/download_history.py         # raw files to data/raw (about 20 MB)
python scripts/clean_history.py            # cleaned files + coverage report to data/clean (about 30 s)
python scripts/load_history.py --dry-run   # counts only
python scripts/load_history.py             # sends to Supabase (internationals from 1970, clubs from 2000)
```

If `pip install pyarrow` fails on Python 3.14, create the virtual environment with Python 3.12 or 3.13 instead.

What cleaning does: skips matches before 1970, merges team name variants, rejects rows with missing
dates, teams or scores, impossible scores, a team playing itself, or duplicates, and logs every rejected row
with its reason (`data/clean/rejected.csv`, and the `import_rejections` table). Read
`data/clean/coverage_report.md` for coverage by competition and year.

Matches that went to extra time or penalties have no 90-minute result and are excluded from model training
and accuracy. For internationals the source does not flag extra time, so only shoot-outs are detected; a few
extra-time results without a shoot-out are counted as 90-minute results.

Database size: the planned subset measured about 306 MB on a local Postgres (matches 297 MB including
indexes), against the 500 MB free limit. After loading, check yours in the Supabase SQL editor:

```sql
select pg_size_pretty(pg_database_size(current_database()));
```

If it is too big, delete the clubs and reload with `--clubs-from 2010`. The full history stays in `data/clean`
for model training in Phase 3.

### Data limitations

- Club competition names are country-level, for example "England top division", not "Premier League".
  International club cups use readable names only where the abbreviation was certain.
- The club file has no data for many recent matches where team names are missing, and ends in September 2025.
- Historical rows have dates but no kickoff times.

### Attribution

- International results: martj42/international_results (CC0).
- Club results: schochastics/football-data, Open Data Commons Attribution License. Credit is required.
