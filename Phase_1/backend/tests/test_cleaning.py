from datetime import date

from app.history import cleaning as c

FORMER = [{"current": "Benin", "former": "Dahomey", "start_date": "1959-11-08", "end_date": "1975-11-30"}]


def intl(rows, shootouts=(), since=date(1970, 1, 1)):
    return c.clean_internationals(rows, shootouts, FORMER, since)


def row(d="1980-01-01", h="A", a="B", hs="1", as_="0", t="Friendly", n="FALSE"):
    return {"date": d, "home_team": h, "away_team": a, "home_score": hs, "away_score": as_,
            "tournament": t, "neutral": n}


def test_former_name_is_merged_only_inside_its_dates():
    res = intl([row("1972-01-01", "Dahomey", "B"), row("1980-01-01", "Dahomey", "B")])
    assert res.matches[0].home_name == "Benin"
    assert res.matches[1].home_name == "Dahomey"
    assert ("Dahomey", "martj42", "Benin", None, True) in res.aliases


def test_matches_before_cutoff_are_skipped_not_rejected():
    res = intl([row("1969-12-31"), row("1970-01-01")])
    assert len(res.matches) == 1 and not res.rejections
    assert res.stats["before_cutoff"] == 1


def test_bad_rows_are_rejected_with_reasons():
    res = intl([row(hs="NA"), row(hs="-1"), row(hs="99"), row(h="A", a="A"), row(d="oops"), row(h="")])
    assert [r.reason for r in res.rejections] == [
        c.R_MISSING_SCORE, c.R_NEGATIVE, c.R_IMPLAUSIBLE, c.R_SAME_TEAM, c.R_DATE, c.R_TEAM]
    assert not res.matches


def test_duplicates():
    res = intl([row(), row(), row(hs="2")])
    assert len(res.matches) == 1
    assert [r.reason for r in res.rejections] == [c.R_DUP, c.R_DUP_CONFLICT]


def test_shootout_means_90_minute_score_unknown():
    res = intl([row(hs="1", as_="1")], [{"date": "1980-01-01", "home_team": "A", "away_team": "B"}])
    m = res.matches[0]
    assert m.went_beyond_90 is True and m.home_score_90 is None


def test_normal_international_keeps_scores_and_unknown_flag():
    m = intl([row(hs="2", as_="1", n="TRUE")]).matches[0]
    assert (m.home_score_90, m.away_score_90) == (2, 1)
    assert m.went_beyond_90 is None and m.neutral is True


def club(h="Real Madrid", a="Sevilla", gh=2, ga=1, ft="F", comp="spain", level="national", d="2001-05-05",
         hc="spain", ac="spain"):
    return {"home": h, "away": a, "date": date.fromisoformat(d), "gh": gh, "ga": ga, "full_time": ft,
            "competition": comp, "home_country": hc, "away_country": ac, "level": level}


def test_club_extra_time_and_penalties_have_no_90_minute_result():
    res = c.clean_clubs([club(ft="F"), club(a="Betis", ft="E"), club(a="Valencia", ft="P")])
    f, e, p = res.matches
    assert f.home_score_90 == 2 and f.went_beyond_90 is False
    assert e.home_score_90 is None and e.went_beyond_90 is True
    assert p.home_score_90 is None and p.went_beyond_90 is True


def test_club_name_variants_are_merged():
    res = c.clean_clubs([club(h="Atlético Madrid"), club(h="Atletico  Madrid", a="Betis")])
    assert {m.home_name for m in res.matches} == {"Atlético Madrid"}
    assert ("Atletico Madrid", "schochastics", "Atlético Madrid", "Spain", False) in res.aliases


def test_same_name_in_different_countries_stays_separate():
    res = c.clean_clubs([club(h="Olympic", hc="belgium"), club(h="Olympic", hc="egypt", a="Zamalek", ac="egypt")])
    assert len({(m.home_name, m.home_country) for m in res.matches}) == 2


def test_club_competition_names_and_missing_competition():
    res = c.clean_clubs([club(comp="UEFA CL", level="international"), club(comp=None, a="Betis")])
    assert res.matches[0].competition == "UEFA Champions League"
    assert res.matches[1].competition == "Spain top division"
    assert res.stats["competition_filled_from_team_country"] == 1


def test_club_rejections():
    res = c.clean_clubs([club(h=None), club(gh=None), club(h="X", a="X"), club(), club(), club(gh=3),
                         club(comp=None, hc="spain", ac="france")])
    assert [r.reason for r in res.rejections] == [
        c.R_TEAM, c.R_MISSING_SCORE, c.R_SAME_TEAM, c.R_DUP, c.R_DUP_CONFLICT, c.R_LEVEL]
    assert len(res.matches) == 1


def test_coverage_and_gaps():
    res = c.clean_clubs([club(d="2001-05-05"), club(d="2004-05-05", a="Betis", ft="E")])
    cov = c.coverage_rows(res.matches)
    assert cov == [("Spain top division", 2001, 1, 1), ("Spain top division", 2004, 1, 0)]
    s = c.competition_summary(cov)[0]
    assert s["missing_years"] == [2002, 2003] and s["matches"] == 2
