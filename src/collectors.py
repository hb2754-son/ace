"""외부 데이터 수집. 각 함수는 db.TABLES 컬럼과 같은 DataFrame을 반환한다.

- ETF 가격/분배금: yfinance (pykrx는 KRX 로그인이 필요해 사용하지 않음)
- 환율/미국 30년 금리: FRED CSV (키 불필요)
"""
import io

import pandas as pd
import requests

from .config import (DATA_START_DATE, ETF_TICKER, FRED_FX_SERIES, FRED_UST30_SERIES,
                     FRED_URL, FX_YF_TICKER, REQUEST_TIMEOUT, UST30_YF_TICKER)


def _fred(series_id, start=None):
    r = requests.get(FRED_URL, params={"id": series_id}, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = ["date", "value"]
    df["value"] = pd.to_numeric(df["value"], errors="coerce")  # 휴일은 '.' 또는 빈 값
    df = df.dropna()
    if start:
        df = df[df["date"] >= start]
    return df.reset_index(drop=True)


def _yf_history(start=None):
    import yfinance as yf

    t = yf.Ticker(ETF_TICKER)
    kw = {"start": start} if start else {"period": "max"}
    return t.history(auto_adjust=False, **kw)


def fetch_etf(start=None):
    """ETF 일별 종가/거래량. NAV는 yfinance에 없어 비워 둔다."""
    h = _yf_history(start)
    if h.empty:
        return pd.DataFrame(columns=["date", "close", "nav", "volume"])
    h = h[h["Close"] > 0]
    return pd.DataFrame({
        "date": h.index.tz_localize(None).normalize(),
        "close": h["Close"].values,
        "nav": float("nan"),
        "volume": h["Volume"].astype("int64").values,
    })


def fetch_dividends(start=None):
    """ETF 분배금(1좌당, 원)."""
    h = _yf_history(start)
    d = h["Dividends"]
    d = d[d > 0]
    return pd.DataFrame({
        "date": d.index.tz_localize(None).normalize(),
        "amount": d.values,
    })


def _fill_recent_with_yf(df, ticker, start):
    """FRED는 며칠 늦게 갱신되므로, FRED 마지막 날짜 이후 구간만 yfinance 종가로 보충한다.

    FRED 값이 나중에 올라오면 증분 수집(재수집 구간)에서 같은 날짜가 FRED 값으로 덮어써진다.
    보조 소스 실패는 무시하고 FRED 결과만 반환한다.
    """
    import yfinance as yf

    try:
        last = pd.to_datetime(df["date"]).max() if len(df) else None
        begin = last.strftime("%Y-%m-%d") if last is not None else start
        h = yf.Ticker(ticker).history(start=begin, auto_adjust=False)
        extra = pd.DataFrame({"date": h.index.tz_localize(None).normalize(), "value": h["Close"].values})
        extra = extra[extra["value"] > 0]
        if last is not None:
            extra = extra[extra["date"] > last]
        if extra.empty:
            return df
        return extra.reset_index(drop=True) if df.empty else pd.concat([df, extra], ignore_index=True)
    except Exception:
        return df


def fetch_fx(start=None):
    start = start or DATA_START_DATE
    df = _fill_recent_with_yf(_fred(FRED_FX_SERIES, start), FX_YF_TICKER, start)
    return df.rename(columns={"value": "rate"})


def fetch_ust30(start=None):
    start = start or DATA_START_DATE
    df = _fill_recent_with_yf(_fred(FRED_UST30_SERIES, start), UST30_YF_TICKER, start)
    return df.rename(columns={"value": "yield_pct"})
