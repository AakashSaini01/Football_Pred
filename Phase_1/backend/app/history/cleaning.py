"""Cleaning rules for historical match data. Pure functions: no file or network access,
so every rule can be tested. Scripts in /scripts do the reading and writing.

Rules in short:
  * rows before the cutoff are skipped (counted, not "rejected")
  * rows with a missing/invalid date, team or score, impossible scores, a team playing
    itself, or duplicates are rejected, with a reason, and logged
  * team name variants are merged (former national names, accents/punctuation in club names)
  * extra time / penalties are flagged, and the 90-minute score is only filled when known
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterable

SINCE_DEFAULT = date(1970, 1, 1)
MAX_GOALS = 30  # above this, a score is treated as a data error

# Reasons (also shown in the coverage report)
R_DATE = "missing or invalid date"
R_TEAM = "missing team name"
R_MISSING_SCORE = "missing score"
R_NEGATIVE = "negative score"
R_IMPLAUSIBLE = f"implausible score (over {MAX_GOALS} goals)"
R_SAME_TEAM = "team plays itself"
R_DUP = "duplicate match"
R_DUP_CONFLICT = "duplicate match with a different score"
R_LEVEL = "unknown competition"

# Only names that are certain are expanded; anything else keeps the dataset's own label.
CLUB_CUP_NAMES = {
    "UEFA CL": "UEFA Champions League",
    "UEFA EL": "UEFA Europa League",
    "UEFA CONF L": "UEFA Conference League",
    "UEFA SC": "UEFA Super Cup",
    "UEFA ITC": "UEFA Intertoto Cup",
    "Copa Lib": "Copa Libertadores",
    "Copa Sud": "Copa Sudamericana",
    "CAF CL": "CAF Champions League",
    "CAF CC": "CAF Confederation Cup",
    "CAF SC": "CAF Super Cup",
    "AFC CL": "AFC Champions League",
    "Fifa Club": "FIFA Club World Cup",
}


@dataclass(slots=True)
class CleanMatch:
    source: str
    competition: str
    competition_country: str | None
    competition_type: str  # national_teams | league | club_cup
    match_date: date
    home_name: str
    home_country: str | None
    away_name: str
    away_country: str | None
    is_national: bool
    neutral: bool
    home_score: int
    away_score: int
    home_score_90: int | None
    away_score_90: int | None
    went_beyond_90: bool | None  # None = unknown


@dataclass(slots=True)
class Rejection:
    source: str
    reason: str
    row: dict


@dataclass
class CleanResult:
    matches: list[CleanMatch] = field(default_factory=list)
    rejections: list[Rejection] = field(default_factory=list)
    # (alias, source, canonical name, canonical country, is_national)
    aliases: set = field(default_factory=set)
    stats: Counter = field(default_factory=Counter)


# ---------- small helpers ----------

def normalise_name(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(value))).strip()


def match_key(name: str) -> str:
    """Key used to spot spelling variants: ignores case, accents, spaces and punctuation."""
    decomposed = unicodedata.normalize("NFKD", name)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    key = re.sub(r"[^a-z0-9]", "", stripped.casefold())
    return key or name.casefold()


def parse_int(value) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.upper() == "NA" or text.lower() == "nan":
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except (ValueError, TypeError):
        return None


def parse_bool(value) -> bool:
    return str(value).strip().upper() in ("TRUE", "1", "YES")


def score_problem(home: int | None, away: int | None) -> str | None:
    if home is None or away is None:
        return R_MISSING_SCORE
    if home < 0 or away < 0:
        return R_NEGATIVE
    if home > MAX_GOALS or away > MAX_GOALS:
        return R_IMPLAUSIBLE
    return None


def _jsonable(row: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in row.items()}


# ---------- internationals (martj42) ----------

@dataclass(frozen=True)
class FormerName:
    current: str
    former: str
    start: date
    end: date


def parse_former_names(rows: Iterable[dict]) -> dict[str, list[FormerName]]:
    index: dict[str, list[FormerName]] = defaultdict(list)
    for r in rows:
        start, end = parse_date(r.get("start_date")), parse_date(r.get("end_date"))
        if start and end:
            fn = FormerName(normalise_name(r["current"]), normalise_name(r["former"]), start, end)
            index[fn.former].append(fn)
    return index


def canonical_national(name: str, on: date, former: dict[str, list[FormerName]]) -> str:
    """A former name is replaced by the current one only inside the years it was used."""
    for fn in former.get(name, ()):
        if fn.start <= on <= fn.end:
            return fn.current
    return name


def clean_internationals(results: Iterable[dict], shootouts: Iterable[dict],
                         former_names: Iterable[dict], since: date = SINCE_DEFAULT) -> CleanResult:
    out = CleanResult()
    former = parse_former_names(former_names)
    source = "martj42"

    shootout_keys = set()
    for s in shootouts:
        d = parse_date(s.get("date"))
        if d:
            h = canonical_national(normalise_name(s.get("home_team")), d, former)
            a = canonical_national(normalise_name(s.get("away_team")), d, former)
            shootout_keys.add((d, h, a))

    seen: dict[tuple, tuple[int, int]] = {}
    for row in results:
        out.stats["rows_read"] += 1
        d = parse_date(row.get("date"))
        if d is None:
            out.rejections.append(Rejection(source, R_DATE, _jsonable(row)))
            continue
        if d < since:
            out.stats["before_cutoff"] += 1
            continue
        raw_home, raw_away = normalise_name(row.get("home_team")), normalise_name(row.get("away_team"))
        if not raw_home or not raw_away:
            out.rejections.append(Rejection(source, R_TEAM, _jsonable(row)))
            continue
        home = canonical_national(raw_home, d, former)
        away = canonical_national(raw_away, d, former)
        for raw, canon in ((raw_home, home), (raw_away, away)):
            if raw != canon:
                out.aliases.add((raw, source, canon, None, True))
        hs, as_ = parse_int(row.get("home_score")), parse_int(row.get("away_score"))
        problem = score_problem(hs, as_)
        if problem:
            out.rejections.append(Rejection(source, problem, _jsonable(row)))
            continue
        if home == away:
            out.rejections.append(Rejection(source, R_SAME_TEAM, _jsonable(row)))
            continue
        key = (d, home, away, normalise_name(row.get("tournament")))
        if key in seen:
            reason = R_DUP if seen[key] == (hs, as_) else R_DUP_CONFLICT
            out.rejections.append(Rejection(source, reason, _jsonable(row)))
            continue
        seen[key] = (hs, as_)

        penalties = (d, home, away) in shootout_keys
        out.matches.append(CleanMatch(
            source=source,
            competition=normalise_name(row.get("tournament")) or "Unknown",
            competition_country=None,
            competition_type="national_teams",
            match_date=d,
            home_name=home, home_country=None,
            away_name=away, away_country=None,
            is_national=True,
            neutral=parse_bool(row.get("neutral")),
            home_score=hs, away_score=as_,
            # The file may include extra-time goals without saying so. A shoot-out proves
            # the game went beyond 90 minutes, so its 90-minute score is unknown.
            home_score_90=None if penalties else hs,
            away_score_90=None if penalties else as_,
            went_beyond_90=True if penalties else None,
        ))
    out.stats["kept"] = len(out.matches)
    return out


# ---------- clubs (schochastics) ----------

def _title_country(value) -> str | None:
    text = normalise_name(value)
    return text.title() if text else None


def clean_clubs(rows: Iterable[dict], since: date = SINCE_DEFAULT) -> CleanResult:
    out = CleanResult()
    source = "schochastics"
    display: dict[tuple, str] = {}  # (country, key) -> first-seen name
    seen: dict[tuple, tuple[int, int]] = {}

    def team(name_raw, country_raw):
        name = normalise_name(name_raw)
        country = _title_country(country_raw)
        ident = (country, match_key(name))
        shown = display.setdefault(ident, name)
        if name != shown:
            out.aliases.add((name, source, shown, country, False))
        return ident, shown, country

    for row in rows:
        out.stats["rows_read"] += 1
        d = parse_date(row.get("date"))
        if d is None:
            out.rejections.append(Rejection(source, R_DATE, _jsonable(row)))
            continue
        if d < since:
            out.stats["before_cutoff"] += 1
            continue
        if not normalise_name(row.get("home")) or not normalise_name(row.get("away")):
            out.rejections.append(Rejection(source, R_TEAM, _jsonable(row)))
            continue
        level = row.get("level")
        raw_comp = normalise_name(row.get("competition"))
        if level == "national" and not raw_comp:
            # Some league rows lack the competition but both teams share a country.
            home_c, away_c = normalise_name(row.get("home_country")), normalise_name(row.get("away_country"))
            if home_c and home_c == away_c:
                raw_comp = home_c
                out.stats["competition_filled_from_team_country"] += 1
        if level not in ("national", "international") or not raw_comp:
            out.rejections.append(Rejection(source, R_LEVEL, _jsonable(row)))
            continue
        if level == "national":
            comp_country = _title_country(raw_comp)
            competition, comp_type = f"{comp_country} top division", "league"
        else:
            comp_country, comp_type = None, "club_cup"
            competition = CLUB_CUP_NAMES.get(raw_comp, raw_comp)

        gh, ga = parse_int(row.get("gh")), parse_int(row.get("ga"))
        problem = score_problem(gh, ga)
        if problem:
            out.rejections.append(Rejection(source, problem, _jsonable(row)))
            continue
        h_id, h_name, h_country = team(row["home"], row.get("home_country"))
        a_id, a_name, a_country = team(row["away"], row.get("away_country"))
        if h_id == a_id:
            out.rejections.append(Rejection(source, R_SAME_TEAM, _jsonable(row)))
            continue
        key = (competition, d, h_id, a_id)
        if key in seen:
            reason = R_DUP if seen[key] == (gh, ga) else R_DUP_CONFLICT
            out.rejections.append(Rejection(source, reason, _jsonable(row)))
            continue
        seen[key] = (gh, ga)

        beyond = row.get("full_time") in ("E", "P")
        known_90 = row.get("full_time") == "F"
        out.matches.append(CleanMatch(
            source=source, competition=competition, competition_country=comp_country,
            competition_type=comp_type, match_date=d,
            home_name=h_name, home_country=h_country,
            away_name=a_name, away_country=a_country,
            is_national=False, neutral=False,
            home_score=gh, away_score=ga,
            home_score_90=gh if known_90 else None,
            away_score_90=ga if known_90 else None,
            went_beyond_90=True if beyond else (False if known_90 else None),
        ))
    out.stats["kept"] = len(out.matches)
    return out


# ---------- coverage ----------

def coverage_rows(matches: Iterable[CleanMatch]) -> list[tuple]:
    """(competition, year, matches, matches with a known 90-minute result)"""
    total: Counter = Counter()
    known: Counter = Counter()
    for m in matches:
        k = (m.competition, m.match_date.year)
        total[k] += 1
        if m.home_score_90 is not None:
            known[k] += 1
    return sorted((c, y, n, known[(c, y)]) for (c, y), n in total.items())


def competition_summary(coverage: list[tuple]) -> list[dict]:
    years: dict[str, dict[int, int]] = defaultdict(dict)
    for comp, year, n, _ in coverage:
        years[comp][year] = n
    summary = []
    for comp, by_year in years.items():
        first, last = min(by_year), max(by_year)
        missing = [y for y in range(first, last + 1) if y not in by_year]
        summary.append({"competition": comp, "first_year": first, "last_year": last,
                        "matches": sum(by_year.values()), "missing_years": missing})
    return sorted(summary, key=lambda s: -s["matches"])
