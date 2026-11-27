import numpy as np
import pandas as pd
import pytest

from src.regression import estimate_from_price, fit_line, predict


def test_fit_line_recovers_exact_line():
    x = np.arange(100, 200, dtype=float)
    f = fit_line(x, -0.5 * x + 1000)
    assert f["slope"] == pytest.approx(-0.5) and f["intercept"] == pytest.approx(1000)
    assert f["r2"] == pytest.approx(1.0) and f["std"] == pytest.approx(0, abs=1e-9)
    assert predict(f, 150.0) == pytest.approx(925.0)
    assert (f["x_min"], f["x_max"], f["n"]) == (100.0, 199.0, 100)


def test_estimate_from_price_uses_both_series_and_needs_enough_rows():
    close = np.linspace(7000, 10000, 60)
    df = pd.DataFrame({"close": close, "yield_pct": 9.0 - 0.0005 * close, "rate": 1800 - 0.05 * close})
    e = estimate_from_price(df, 8500)
    assert e["yield"]["estimate"] == pytest.approx(9.0 - 0.0005 * 8500)
    assert e["fx"]["estimate"] == pytest.approx(1800 - 0.05 * 8500) and not e["fx"]["clamped"]
    assert estimate_from_price(df.head(10), 8500) is None
    # 결측이 있는 행은 제외
    df.loc[0, "rate"] = np.nan
    assert estimate_from_price(df, 8500)["fx"]["n"] == 59


def test_fx_uses_only_recent_window_and_clamps_outside_its_price_range():
    # 앞 200일은 가격↓ 환율↑(음의 관계), 최근 60일은 가격↑ 환율↑(양의 관계)로 시기가 바뀐 데이터
    old_close = np.linspace(10000, 7000, 200)
    new_close = np.linspace(6800, 7400, 60)
    close = np.concatenate([old_close, new_close])
    rate = np.concatenate([1300 + (10000 - old_close) * 0.1, 1330 + (new_close - 6800) * 0.1])
    df = pd.DataFrame({"close": close, "yield_pct": 5.0, "rate": rate})
    e = estimate_from_price(df, 7100, fx_window=60)
    assert e["fx"]["slope"] == pytest.approx(0.1) and e["fx"]["n"] == 60  # 최근 구간의 부호(양수)를 따른다
    assert e["fx"]["estimate"] == pytest.approx(1330 + 30) and not e["fx"]["clamped"]
    # 최근 구간의 가격 범위(6,800~7,400) 밖이면 경계값을 쓴다 (직선을 무한히 늘리지 않는다)
    low = estimate_from_price(df, 6000, fx_window=60)["fx"]
    high = estimate_from_price(df, 9000, fx_window=60)["fx"]
    assert low["clamped"] and low["estimate"] == pytest.approx(1330)
    assert high["clamped"] and high["estimate"] == pytest.approx(1330 + 60)
    # 전체 기간을 쓰면 부호가 반대라 값이 크게 달라진다 (이전 방식의 문제)
    assert estimate_from_price(df, 6595, fx_window=len(df))["fx"]["slope"] < 0
