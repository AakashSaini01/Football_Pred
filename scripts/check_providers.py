"""Phase 1 check: make one real call to each provider and report what the free
plan actually returns (season access, rate-limit headers, fields).

Run:  python scripts/check_providers.py
Uses 1-2 requests per provider. Keys are read from .env and never printed.
"""
import os
import sys
from datetime import date

import requests
from dotenv import load_dotenv

load_dotenv()
TODAY = date.today().isoformat()


def limit_headers(resp):
    return {k: v for k, v in resp.headers.items()
            if any(w in k.lower() for w in ("limit", "remaining", "request", "reset"))}


def summarise(resp):
    print(f"  status: {resp.status_code}")
    print(f"  quota headers: {limit_headers(resp) or 'none found'}")
    try:
        data = resp.json()
    except ValueError:
        print("  body is not JSON")
        return None
    return data


def check_highlightly():
    print("\nHighlightly (soccer.highlightly.net)")
    key = os.environ.get("HIGHLIGHTLY_API_KEY", "")
    if not key:
        print("  HIGHLIGHTLY_API_KEY missing in .env; skipped")
        return
    resp = requests.get("https://soccer.highlightly.net/matches",
                        params={"date": TODAY},
                        headers={"x-rapidapi-key": key}, timeout=15)
    data = summarise(resp)
    if isinstance(data, dict):
        print(f"  top-level keys: {list(data.keys())}")
        items = data.get("data") if isinstance(data.get("data"), list) else None
        if items is not None:
            print(f"  matches returned for {TODAY}: {len(items)}")
            if items:
                print(f"  first match fields: {sorted(items[0].keys())}")
        if data.get("pagination") is not None:
            print(f"  pagination: {data['pagination']}")
    print("  Check: today's date is in the CURRENT season, and note the page size.")


def check_football_data_org():
    print("\nfootball-data.org (v4)")
    key = os.environ.get("FOOTBALL_DATA_ORG_KEY", "")
    if not key:
        print("  FOOTBALL_DATA_ORG_KEY missing in .env; skipped")
        return
    resp = requests.get("https://api.football-data.org/v4/matches",
                        headers={"X-Auth-Token": key}, timeout=15)
    data = summarise(resp)
    if isinstance(data, dict):
        print(f"  top-level keys: {list(data.keys())}")
        matches = data.get("matches")
        if isinstance(matches, list):
            print(f"  matches returned: {len(matches)}")


if __name__ == "__main__":
    check_highlightly()
    check_football_data_org()
    sys.exit(0)
