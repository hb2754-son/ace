import pytest

import pandas as pd

from src.compound import monthly_prices_from_ranges, simulate_holdings


def test_monthly_prices_from_ranges_rising_and_falling():
    jan_dec = [pd.Period("2027-01") + i for i in range(12)]
    up = monthly_prices_from_ranges(jan_dec, {2027: (6000.0, 7100.0, "상승")})
    assert up[0] == pytest.approx(6000) and up[11] == pytest.approx(7100)
    assert up[1] == pytest.approx(6100) and up[5] == pytest.approx(6500)  # 11등분: 월마다 +100
    down = monthly_prices_from_ranges(jan_dec, {2027: (6000.0, 7100.0, "하락")})
    assert down[0] == pytest.approx(7100) and down[11] == pytest.approx(6000)


def test_monthly_prices_from_ranges_flat_trend_keeps_same_price():
    jan_dec = [pd.Period("2027-01") + i for i in range(12)]
    flat = monthly_prices_from_ranges(jan_dec, {2027: (7000.0, 7000.0, "보합")})
    assert flat == [7000.0] * 12


def test_monthly_prices_from_ranges_partial_year_and_missing_year():
    periods = [pd.Period("2026-11"), pd.Period("2026-12"), pd.Period("2027-01")]
    r = monthly_prices_from_ranges(periods, {2026: (6000.0, 7100.0, "상승")})
    assert r[0] == pytest.approx(6000 + 1100 * 10 / 11)  # 11월 = 달력 기준 11번째 달
    assert r[1] == pytest.approx(7100)
    assert r[2] is None  # 입력하지 않은 연도는 현재 시세


def test_first_row_is_current_holdings():
    r = simulate_holdings(1000, 7500, -420_000, 7080, 25, 1_000_000, 3)
    assert r["month"].tolist() == [1, 2, 3]
    assert r["shares"].iloc[0] == 1000
    assert r["dividend"].iloc[0] == 25_000
    assert r["contribution"].tolist() == [1_000_000] * 3


def test_next_month_shares_add_contribution_and_dividend_at_current_price():
    r = simulate_holdings(1000, 5000, 0, 5000, 25, 100_000, 3)
    # 1행: (분배금 25,000 + 적립금 100,000) / 5,000 = 25좌 추가 -> 2행 수량 1,025좌
    assert r["shares"].iloc[1] == pytest.approx(1025)
    assert r["dividend"].iloc[1] == pytest.approx(1025 * 25)
    assert r["shares"].iloc[2] == pytest.approx(1025 + (1025 * 25 + 100_000) / 5000)


def test_balance_principal_and_profit():
    # 매입 750만원, 평가손익 -42만원 -> 시작 평가금액 708만원
    r = simulate_holdings(1000, 7500, -420_000, 7080, 25, 1_000_000, 2)
    assert r["principal"].tolist() == pytest.approx([8_500_000, 9_500_000])  # 매입금액 + 적립금 누계 (분배금 제외)
    first_div = 1000 * 25
    assert r["balance"].iloc[0] == pytest.approx(7_080_000 + 1_000_000 + first_div)
    assert r["profit"].iloc[0] == pytest.approx(-420_000 + first_div)  # 수익 = 평가손익 + 누적 분배금


def test_balance_equals_shares_times_price_when_pl_matches_price():
    # 평가손익이 현재 시세와 일치하면 평가금액 = 다음 달 보유수량 × 현재 시세
    price = 7080
    r = simulate_holdings(1000, 7500, (price - 7500) * 1000, price, 25, 1_000_000, 4)
    for i in range(3):
        assert r["balance"].iloc[i] == pytest.approx(r["shares"].iloc[i + 1] * price)


def test_bought_is_contribution_plus_dividend_over_price_and_feeds_next_shares():
    r = simulate_holdings(1000, 5000, 0, 5000, 25, [100_000, 0, 50_000], 3, prices=[5000, 4000, None])
    assert r["bought"].iloc[0] == pytest.approx((100_000 + 25_000) / 5000)  # 25좌
    assert r["bought"].iloc[1] == pytest.approx((0 + 1025 * 25) / 4000)  # 분배금만으로 매수
    # 다음 달 보유수량 = 이번 달 보유수량 + 이번 달 매수량
    for i in range(2):
        assert r["shares"].iloc[i + 1] == pytest.approx(r["shares"].iloc[i] + r["bought"].iloc[i])


def test_average_price_is_moving_average_of_purchases():
    r = simulate_holdings(1000, 7500, 0, 7000, 0, 1_000_000, 3, prices=[7000, 6000, 8000])
    assert r["avg_price"].iloc[0] == 7500  # 1행은 입력한 평균단가
    # 1월 매수: 1,000,000/7,000 = 142.857좌 -> (1000×7500 + 1,000,000) / 1142.857
    a1 = (1000 * 7500 + 1_000_000) / (1000 + 1_000_000 / 7000)
    assert r["avg_price"].iloc[1] == pytest.approx(a1)
    n1 = 1000 + 1_000_000 / 7000
    assert r["avg_price"].iloc[2] == pytest.approx((n1 * a1 + 1_000_000) / (n1 + 1_000_000 / 6000))
    # 하락(원) = 그 달 매수로 내려간 평균단가 = 다음 행 평균단가와의 차이
    assert r["avg_drop"].iloc[0] == pytest.approx(7500 - a1)
    assert r["avg_drop"].iloc[1] == pytest.approx(r["avg_price"].iloc[1] - r["avg_price"].iloc[2])
    # 시세가 평균단가보다 높은 가격에 사면 평균단가가 올라 하락은 음수
    up = simulate_holdings(1000, 5000, 0, 8000, 0, 1_000_000, 1)
    assert up["avg_drop"].iloc[0] < 0
    # 매수가 없으면 평균단가 유지
    k = simulate_holdings(1000, 7500, 0, 7000, 0, 0, 3)
    assert (k["avg_price"] == 7500).all() and (k["avg_drop"] == 0).all()


def test_monthly_prices_drive_purchases_and_valuation():
    # 1월 주가 5,000, 2월 주가 6,000, 3월은 미입력(현재 시세 5,000)
    r = simulate_holdings(1000, 5000, 0, 5000, 0, 600_000, 3, prices=[5000, 6000, None])
    assert r["price"].tolist() == [5000, 6000, 5000]
    assert r["shares"].tolist() == pytest.approx([1000, 1120, 1220])  # 120좌(60만/5000), 100좌(60만/6000)
    # 평가금액 = 그 달 말 보유수량 × 그 달 주가
    assert r["balance"].iloc[0] == pytest.approx(1120 * 5000)
    assert r["balance"].iloc[1] == pytest.approx(1220 * 6000)
    assert r["balance"].iloc[2] == pytest.approx(1340 * 5000)


def test_contribution_schedule_lump_sum_in_december_only():
    # 년 1회 적립: 12월(월차 3)에만 1,200만원, 나머지 달은 0
    r = simulate_holdings(1000, 5000, 0, 5000, 0, [0, 0, 12_000_000, 0], 4)
    assert r["contribution"].tolist() == [0, 0, 12_000_000, 0]
    assert r["shares"].tolist() == pytest.approx([1000, 1000, 1000, 3400])  # 3월 말 2,400좌 매수 -> 4월 3,400좌
    assert r["principal"].iloc[-1] == 5_000_000 + 12_000_000
    # 월 적립 숫자 하나와 같은 길이의 리스트는 같은 결과
    a = simulate_holdings(1000, 5000, 0, 5000, 25, 1_000_000, 5)
    b = simulate_holdings(1000, 5000, 0, 5000, 25, [1_000_000] * 5, 5)
    assert a["balance"].tolist() == pytest.approx(b["balance"].tolist())


def test_prices_none_matches_flat_current_price():
    a = simulate_holdings(1000, 7500, -420_000, 7080, 25, 1_000_000, 6)
    b = simulate_holdings(1000, 7500, -420_000, 7080, 25, 1_000_000, 6, prices=[7080] * 6)
    assert a["balance"].tolist() == pytest.approx(b["balance"].tolist())
    assert a["shares"].tolist() == pytest.approx(b["shares"].tolist())


def test_no_dividend_no_contribution_keeps_everything():
    r = simulate_holdings(500, 7000, 100_000, 7000, 0, 0, 3)
    assert (r["shares"] == 500).all() and (r["dividend"] == 0).all()
    assert (r["balance"] == 3_600_000).all() and (r["profit"] == 100_000).all()
