"""Load cleaned history into Supabase through its REST API (needs only SUPABASE_URL and the
secret key). Safe to run again: matches are upserted on their unique key."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from collections import Counter
from typing import Callable, Iterable

import requests

from .cleaning import CleanMatch, Rejection

BATCH = 1000


class RestApi:
    """Minimal PostgREST client with retries."""

    def __init__(self, url: str, service_key: str):
        self.base = url.rstrip("/") + "/rest/v1"
        self.s = requests.Session()
        self.s.headers.update({"apikey": service_key, "Authorization": f"Bearer {service_key}",
                               "Content-Type": "application/json"})

    def _send(self, method, path, **kw):
        for attempt in range(5):
            try:
                r = self.s.request(method, self.base + path, timeout=60, **kw)
            except requests.RequestException:
                r = None
            if r is not None and r.status_code < 400:
                return r
            if r is not None and r.status_code < 500 and r.status_code != 429:
                raise RuntimeError(f"{method} {path} failed: {r.status_code} {r.text[:300]}")
            time.sleep(2 ** attempt)
        raise RuntimeError(f"{method} {path} failed after retries")

    def select_all(self, table: str, columns: str) -> list[dict]:
        rows, start = [], 0
        while True:
            r = self._send("GET", f"/{table}?select={columns}",
                           headers={"Range-Unit": "items", "Range": f"{start}-{start + 999}"})
            page = r.json()
            rows += page
            if len(page) < 1000:
                return rows
            start += 1000

    def insert(self, table: str, rows: list[dict], on_conflict: str | None = None,
               returning: bool = False) -> list[dict] | None:
        prefer = ["return=representation" if returning else "return=minimal"]
        path = f"/{table}"
        if on_conflict:
            prefer.append("resolution=merge-duplicates")
            path += f"?on_conflict={on_conflict}"
        r = self._send("POST", path, json=rows, headers={"Prefer": ",".join(prefer)})
        return r.json() if returning else None

    def update(self, table: str, where: str, values: dict) -> None:
        self._send("PATCH", f"/{table}?{where}", json=values, headers={"Prefer": "return=minimal"})


def _chunks(items: list, n: int = BATCH):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def _team_key(name, country, is_national):
    return (name, country or "", bool(is_national))


def load_history(api, matches: list[CleanMatch], aliases: Iterable[tuple],
                 rejections: list[Rejection], source_label: str, rows_read: int,
                 progress: Callable[[str], None] = print) -> dict:
    run = api.insert("import_runs", [{"source": source_label}], returning=True)[0]

    # competitions
    wanted = {(m.competition, m.competition_country or ""): m for m in matches}
    existing = {(r["name"], r["country"] or ""): r["id"]
                for r in api.select_all("competitions", "id,name,country")}
    new = [{"name": k[0], "country": k[1] or None, "type": m.competition_type,
            "is_international": m.is_national} for k, m in wanted.items() if k not in existing]
    for chunk in _chunks(new):
        for r in api.insert("competitions", chunk, returning=True):
            existing[(r["name"], r["country"] or "")] = r["id"]
    comp_id = existing
    progress(f"competitions: {len(new)} new, {len(wanted)} used")

    # teams
    team_ids = {_team_key(r["name"], r["country"], r["is_national"]): r["id"]
                for r in api.select_all("teams", "id,name,country,is_national")}
    needed = {}
    for m in matches:
        for n, c in ((m.home_name, m.home_country), (m.away_name, m.away_country)):
            needed[_team_key(n, c, m.is_national)] = (n, c)
    new_teams = [{"name": n, "country": c, "is_national": k[2]}
                 for k, (n, c) in needed.items() if k not in team_ids]
    for chunk in _chunks(new_teams):
        for r in api.insert("teams", chunk, returning=True):
            team_ids[_team_key(r["name"], r["country"], r["is_national"])] = r["id"]
    progress(f"teams: {len(new_teams)} new, {len(needed)} used")

    # aliases (only for teams that were loaded)
    alias_rows = []
    for alias, src, name, country, is_national in aliases:
        tid = team_ids.get(_team_key(name, country, is_national))
        if tid:
            alias_rows.append({"alias": alias, "source": src, "team_id": tid})
    for chunk in _chunks(alias_rows):
        api.insert("team_aliases", chunk, on_conflict="alias,source")
    progress(f"aliases: {len(alias_rows)}")

    # matches
    payload = [{
        "competition_id": comp_id[(m.competition, m.competition_country or "")],
        "match_date": m.match_date.isoformat(),
        "home_team_id": team_ids[_team_key(m.home_name, m.home_country, m.is_national)],
        "away_team_id": team_ids[_team_key(m.away_name, m.away_country, m.is_national)],
        "neutral": m.neutral, "status": "finished",
        "home_score": m.home_score, "away_score": m.away_score,
        "home_score_90": m.home_score_90, "away_score_90": m.away_score_90,
        "went_beyond_90": m.went_beyond_90, "source": m.source,
    } for m in matches]
    done = 0
    for chunk in _chunks(payload):
        api.insert("matches", chunk,
                   on_conflict="competition_id,match_date,home_team_id,away_team_id")
        done += len(chunk)
        if done % 50_000 < BATCH:
            progress(f"matches: {done:,} / {len(payload):,}")

    for chunk in _chunks([{"run_id": run["id"], "row_data": r.row, "reason": r.reason}
                          for r in rejections]):
        api.insert("import_rejections", chunk)
    api.update("import_runs", f"id=eq.{run['id']}", {
        "finished_at": datetime.now(timezone.utc).isoformat(), "rows_read": rows_read,
        "rows_loaded": len(payload), "rows_rejected": len(rejections)})
    progress(f"matches: {len(payload):,} loaded")
    return {"matches": len(payload), "rejected": len(rejections), "teams_new": len(new_teams)}
