from datetime import date

from app.history.cleaning import CleanMatch, Rejection
from app.history.loader import load_history


class FakeApi:
    """In-memory stand-in for Supabase with the same unique keys as the schema."""

    def __init__(self):
        self.t = {k: [] for k in ("competitions", "teams", "team_aliases", "matches",
                                  "import_runs", "import_rejections")}
        self.next_id = 1

    def select_all(self, table, columns):
        return list(self.t[table])

    def insert(self, table, rows, on_conflict=None, returning=False):
        out = []
        for r in rows:
            r = dict(r)
            if table == "matches" and on_conflict:
                keys = on_conflict.split(",")
                hit = next((x for x in self.t[table] if all(x[k] == r[k] for k in keys)), None)
                if hit:
                    hit.update(r)
                    continue
            if table in ("competitions", "teams", "import_runs"):
                r["id"] = self.next_id
                self.next_id += 1
            self.t[table].append(r)
            out.append(r)
        return out if returning else None

    def update(self, table, where, values):
        self.t[table][0].update(values)


def m(h="A", a="B", d=date(2001, 1, 1), comp="Friendly"):
    return CleanMatch("martj42", comp, None, "national_teams", d, h, None, a, None, True, False,
                      1, 0, 1, 0, None)


def run(api, matches):
    return load_history(api, matches, [("Old", "martj42", "A", None, True)],
                        [Rejection("martj42", "missing score", {"x": 1})], "test", 10, progress=lambda s: None)


def test_load_creates_rows_with_ids():
    api = FakeApi()
    res = run(api, [m(), m("A", "C")])
    assert res["matches"] == 2 and len(api.t["teams"]) == 3 and len(api.t["competitions"]) == 1
    assert api.t["team_aliases"][0]["alias"] == "Old"
    assert api.t["import_rejections"][0]["reason"] == "missing score"
    assert api.t["import_runs"][0]["rows_loaded"] == 2 and api.t["import_runs"][0]["finished_at"]


def test_running_twice_does_not_duplicate():
    api = FakeApi()
    run(api, [m()])
    run(api, [m()])
    assert len(api.t["matches"]) == 1 and len(api.t["teams"]) == 2 and len(api.t["competitions"]) == 1
