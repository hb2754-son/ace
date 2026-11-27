"""보유 종목 월별 시뮬레이션 (순수 함수, DB·Streamlit 의존 없음)."""
import pandas as pd


def monthly_prices_from_ranges(periods, ranges):
    """연도별 최저점/최고점으로 월 주가를 만든다 (월 비율에 맞춰 직선으로 이동).

    periods: pandas Period('M') 리스트(시뮬레이션 각 달), ranges: {연도: (최저점, 최고점, 추세)}.
    달력 기준 1~12월을 11등분해서, '상승'이면 1월 = 최저점 -> 12월 = 최고점, '하락'이면 1월 = 최고점 ->
    12월 = 최저점이 된다. '보합'은 최저점 = 최고점이라 1~12월 모두 같은 값이다.
    예) 최저 6,000 / 최고 7,100 상승이면 1월 6,000, 2월 6,100, ... 12월 7,100.
    범위를 입력하지 않은 연도의 달은 None(= 현재 시세를 쓰도록 simulate_holdings에 넘김)이다.
    """
    prices = []
    for p in periods:
        r = ranges.get(p.year)
        if not r:
            prices.append(None)
            continue
        low, high, trend = r
        frac = (p.month - 1) / 11
        prices.append(low + (high - low) * frac if trend != "하락" else high - (high - low) * frac)
    return prices


def simulate_holdings(qty, avg, pl, price, month_div, contributions, months, prices=None):
    """현재 보유분에서 시작해 월 적립금과 분배금으로 계속 매수하는 월별 시뮬레이션.

    별도의 수익률 가정 없이, 월 분배금(month_div, 원/좌)은 기간 내내 고정이고 주가는 월별로 입력한 값
    (prices)을 쓴다. 입력하지 않은 달은 현재 시세(price, 원/좌)로 본다.
    qty: 현재 보유수량(좌), avg: 평균단가(원), pl: 현재 평가손익(원),
    contributions: 그 달 적립금(원). 숫자 하나면 매월 같은 금액(월 적립), 리스트(길이 = months)면 달마다 다른
      금액(예: 12월에만 넣는 년 1회 적립),
    prices: 월별 주가 리스트(길이 = months, None/0이면 price 사용).

    매월: 분배금 = 그 달 시작 보유수량 × month_div. 그 달 적립금 + 분배금을 그 달 주가로 매수해
    다음 달 보유수량에 더한다. 평가금액 = 그 달 말 보유수량 × 그 달 주가 + 보정값이며, 보정값은
    입력한 평가손익과 현재 시세 기준 평가금액의 차이(보통 0)라서 시작 평가금액이 입력값과 맞는다.
    1행(month=1)의 shares는 현재 보유수량이다. 소수 좌수를 허용한다.

    반환: DataFrame(month, price, avg_price, shares, bought, contribution, dividend, balance, principal, profit)
      avg_price는 shares와 같은 시점(그 달 시작)의 평균단가이고, 1행은 입력한 평균단가다. 매수한 수량(적립금·분배금
      재매수 모두)은 그 달 주가로 평균단가에 반영된다(이동평균).
      avg_drop은 그 달 매수(bought)로 평균단가가 내려간 금액(= 그 달 시작 평균단가 − 매수 후 평균단가)이다.
      같은 행의 매수(량) 효과이므로 다음 행 avg_price와의 차이와 같고, 평균단가가 오르면 음수다.
      bought는 그 달 매수 수량(= (적립금 + 분배금) / 그 달 주가)이고 다음 달 shares에 더해진다.
      balance/principal/profit은 그 달 말 기준(principal = 매입금액 + 월 적립금 누계).
    """
    if isinstance(contributions, (int, float)):
        contributions = [contributions] * int(months)
    cost = float(qty) * float(avg)
    offset = cost + float(pl) - float(qty) * float(price)
    shares, principal, avg_cost = float(qty), cost, float(avg)
    rows = []
    for m in range(1, int(months) + 1):
        p = prices[m - 1] if prices is not None and prices[m - 1] else price
        contrib = float(contributions[m - 1])
        dividend = shares * month_div
        principal += contrib
        start_shares, start_avg = shares, avg_cost
        bought = (contrib + dividend) / p if p > 0 else 0.0  # 그 달 적립금 + 분배금으로 산 수량
        if bought > 0:  # 이동평균: 기존 매입금액 + 이번 매수금액을 새 수량으로 나눔
            avg_cost = (shares * avg_cost + bought * p) / (shares + bought)
        shares += bought
        balance = shares * p + offset
        rows.append({"month": m, "price": float(p), "avg_price": start_avg, "avg_drop": start_avg - avg_cost,
                     "shares": start_shares,
                     "bought": bought, "contribution": contrib,
                     "dividend": dividend, "balance": balance, "principal": principal,
                     "profit": balance - principal})
    return pd.DataFrame(rows)
