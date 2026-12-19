import re
from pathlib import Path

SQL = (Path(__file__).resolve().parents[2] / "supabase/migrations/0001_schema.sql").read_text()


def test_every_table_has_row_level_security():
    tables = set(re.findall(r"^create table (\w+)", SQL, re.M))
    secured = set(re.findall(r"^alter table (\w+)\s+enable row level security", SQL, re.M))
    assert tables, "no tables found"
    assert tables == secured


def test_no_public_policies():
    assert "create policy" not in SQL.lower()


def test_predictions_are_protected_from_changes():
    assert "predictions_insert_guard" in SQL
    assert "before update or delete on predictions" in SQL
    assert "unique (match_id, model_version)" in SQL
