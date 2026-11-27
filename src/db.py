"""SQLite 연결, 스키마 생성, upsert, 조회."""
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import DB_PATH

# 테이블명 -> 컬럼 (첫 컬럼 date가 PK)
TABLES = {
    "etf_price": ["date", "close", "nav", "volume"],
    "etf_dividend": ["date", "amount"],
    "fx_usdkrw": ["date", "rate"],
    "ust30y": ["date", "yield_pct"],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS etf_price (
    date TEXT PRIMARY KEY, close REAL, nav REAL, volume INTEGER
);
CREATE TABLE IF NOT EXISTS etf_dividend (
    date TEXT PRIMARY KEY, amount REAL
);
CREATE TABLE IF NOT EXISTS fx_usdkrw (
    date TEXT PRIMARY KEY, rate REAL
);
CREATE TABLE IF NOT EXISTS ust30y (
    date TEXT PRIMARY KEY, yield_pct REAL
);
CREATE TABLE IF NOT EXISTS price_range (
    year INTEGER PRIMARY KEY,
    low REAL NOT NULL,    -- 그 해 월 주가의 최저점(원/좌)
    high REAL NOT NULL,   -- 그 해 월 주가의 최고점(원/좌)
    trend TEXT NOT NULL   -- '상승'(1월 최저점 -> 12월 최고점), '하락'(1월 최고점 -> 12월 최저점), '보합'(최저점 = 최고점)
);
CREATE TABLE IF NOT EXISTS holdings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,  -- 입력한 시각 (로컬, YYYY-MM-DD HH:MM:SS)
    qty REAL NOT NULL, avg REAL NOT NULL, pl REAL NOT NULL, rate REAL NOT NULL
);
"""


def connect(path=DB_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def init_db(path=DB_PATH):
    with connect(path) as conn:
        conn.executescript(SCHEMA)


def upsert(table, df, path=DB_PATH):
    """DataFrame(컬럼이 테이블 컬럼과 같아야 함)을 INSERT OR REPLACE. 저장한 행 수를 반환."""
    if table not in TABLES:
        raise ValueError(f"알 수 없는 테이블: {table}")
    cols = TABLES[table]
    if df is None or df.empty:
        return 0
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"{table}에 필요한 컬럼 누락: {missing}")
    data = df[cols].copy()
    data["date"] = pd.to_datetime(data["date"]).dt.strftime("%Y-%m-%d")
    data = data.astype(object).where(data.notna(), None)
    sql = f"INSERT OR REPLACE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    with connect(path) as conn:
        conn.executemany(sql, data.values.tolist())
    return len(data)


def last_date(table, path=DB_PATH):
    """테이블의 가장 최근 날짜(YYYY-MM-DD). 비어 있으면 None."""
    with connect(path) as conn:
        row = conn.execute(f"SELECT MAX(date) FROM {table}").fetchone()
    return row[0]


def save_holding(qty, avg, pl, rate, path=DB_PATH):
    """보유 정보를 현재 시각과 함께 저장하고 새 행의 id를 반환."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with connect(path) as conn:
        cur = conn.execute(
            "INSERT INTO holdings (created_at, qty, avg, pl, rate) VALUES (?,?,?,?,?)",
            (now, qty, avg, pl, rate))
        return cur.lastrowid


def list_holdings(limit=30, path=DB_PATH):
    """저장된 보유 정보를 최신 입력순으로 반환 (dict 리스트)."""
    with connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, created_at, qty, avg, pl, rate FROM holdings ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def load_price_ranges(path=DB_PATH):
    """사용자가 입력한 연도별 주가 범위 {연도: (최저점, 최고점, 추세)}."""
    with connect(path) as conn:
        rows = conn.execute("SELECT year, low, high, trend FROM price_range").fetchall()
    return {y: (lo, hi, tr) for y, lo, hi, tr in rows}


def set_price_ranges(ranges, remove_years=(), path=DB_PATH):
    """ranges({연도: (최저점, 최고점, 추세)})를 저장하고, remove_years에 있는 연도는 삭제한다."""
    with connect(path) as conn:
        conn.executemany("DELETE FROM price_range WHERE year = ?", [(y,) for y in remove_years])
        conn.executemany("INSERT OR REPLACE INTO price_range (year, low, high, trend) VALUES (?,?,?,?)",
                         [(y, lo, hi, tr) for y, (lo, hi, tr) in ranges.items()])


def clear_price_ranges(path=DB_PATH):
    with connect(path) as conn:
        conn.execute("DELETE FROM price_range")


def delete_holding(holding_id, path=DB_PATH):
    with connect(path) as conn:
        conn.execute("DELETE FROM holdings WHERE id = ?", (holding_id,))


def delete_before(table, date_str, path=DB_PATH):
    """date_str(YYYY-MM-DD)보다 이전 행을 삭제하고 삭제한 행 수를 반환."""
    with connect(path) as conn:
        return conn.execute(f"DELETE FROM {table} WHERE date < ?", (date_str,)).rowcount


def count(table, path=DB_PATH):
    with connect(path) as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def load_market(path=DB_PATH):
    """ETF 거래일 기준으로 환율·금리를 forward-fill해 합친 일별 DataFrame."""
    with connect(path) as conn:
        df = pd.read_sql("SELECT date, close, nav, volume FROM etf_price ORDER BY date", conn)
        fx = pd.read_sql("SELECT date, rate FROM fx_usdkrw ORDER BY date", conn)
        ust = pd.read_sql("SELECT date, yield_pct FROM ust30y ORDER BY date", conn)
    for d in (df, fx, ust):
        d["date"] = pd.to_datetime(d["date"])
    # 비거래일 환율/금리 값이 직전 값으로 이어지도록 asof 병합
    df = pd.merge_asof(df, fx, on="date")
    df = pd.merge_asof(df, ust, on="date")
    return df


def load_dividends(path=DB_PATH):
    with connect(path) as conn:
        df = pd.read_sql("SELECT date, amount FROM etf_dividend ORDER BY date", conn)
    df["date"] = pd.to_datetime(df["date"])
    return df
