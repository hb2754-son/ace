"""증분 수집: 마지막 저장일 이후 데이터만 가져와 DB에 저장.

실행: python -m src.update
"""
from datetime import date, timedelta

from . import collectors, db
from .config import DATA_START_DATE, DB_PATH, REFETCH_DAYS

# (테이블, 수집 함수)
JOBS = [
    ("etf_price", collectors.fetch_etf),
    ("etf_dividend", collectors.fetch_dividends),
    ("fx_usdkrw", collectors.fetch_fx),
    ("ust30y", collectors.fetch_ust30),
]


def update_all(path=DB_PATH):
    """모든 테이블을 갱신하고 {테이블: (저장 행 수 또는 오류 메시지)} 를 반환."""
    db.init_db(path)
    report = {}
    for table, fetch in JOBS:
        try:
            last = db.last_date(table, path)
            # 정정 데이터 반영을 위해 마지막 날짜 REFETCH_DAYS일 전부터 다시 받는다
            start = (date.fromisoformat(last) - timedelta(days=REFETCH_DAYS)).isoformat() if last else None
            report[table] = db.upsert(table, fetch(start), path)
            db.delete_before(table, DATA_START_DATE, path)  # 상장일 이전 데이터는 보관하지 않음
        except Exception as e:  # 한 소스가 실패해도 나머지는 계속
            report[table] = f"실패: {e}"
    return report


if __name__ == "__main__":
    for table, result in update_all().items():
        print(f"{table}: {result}")
        if isinstance(result, int):
            print(f"  총 {db.count(table)}행, 최근 {db.last_date(table)}")
