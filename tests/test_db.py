import re

from src import db


def test_price_ranges_save_overwrite_remove_clear(tmp_path):
    p = tmp_path / "t.db"
    db.init_db(p)
    assert db.load_price_ranges(path=p) == {}
    db.set_price_ranges({2026: (6500.0, 7500.0, "상승"), 2027: (6000.0, 8000.0, "하락")}, path=p)
    db.set_price_ranges({2027: (6100.0, 8100.0, "상승")}, remove_years=[2026], path=p)
    assert db.load_price_ranges(path=p) == {2027: (6100.0, 8100.0, "상승")}
    db.clear_price_ranges(path=p)
    assert db.load_price_ranges(path=p) == {}


def test_holdings_saved_with_timestamp_and_listed_latest_first(tmp_path):
    p = tmp_path / "t.db"
    db.init_db(p)
    assert db.list_holdings(path=p) == []
    a = db.save_holding(1000, 7500.0, -420000.0, -5.6, path=p)
    b = db.save_holding(500, 7000.0, 40000.0, 1.14, path=p)
    rows = db.list_holdings(path=p)
    assert [r["id"] for r in rows] == [b, a]  # 최신 입력이 먼저
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", rows[0]["created_at"])
    assert (rows[1]["qty"], rows[1]["avg"], rows[1]["pl"], rows[1]["rate"]) == (1000, 7500.0, -420000.0, -5.6)
    db.delete_holding(a, path=p)
    assert [r["id"] for r in db.list_holdings(path=p)] == [b]
