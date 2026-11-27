"""가격으로 금리·환율을 추정하는 단순 선형 회귀 (순수 함수)."""
import numpy as np


def fit_line(x, y):
    """y = slope * x + intercept 최소제곱 회귀.

    반환: dict(slope, intercept, r2, std, n, x_min, x_max)
      std는 잔차 표준편차(예측이 평균적으로 벗어나는 폭)다.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    ss_tot = ((y - y.mean()) ** 2).sum()
    return {
        "slope": float(slope),
        "intercept": float(intercept),
        "r2": float(1 - (resid ** 2).sum() / ss_tot) if ss_tot > 0 else 0.0,
        "std": float(np.sqrt((resid ** 2).sum() / max(len(x) - 2, 1))),
        "n": int(len(x)),
        "x_min": float(x.min()),
        "x_max": float(x.max()),
    }


def predict(fit, x):
    return fit["slope"] * x + fit["intercept"]


FX_WINDOW = 60  # 환율 회귀에 쓰는 최근 거래일 수


def estimate_from_price(market, price, fx_window=FX_WINDOW):
    """market(close, yield_pct, rate 컬럼)의 일별 데이터를 회귀해, 주어진 ETF 가격에 해당하는 금리·환율을 추정한다.

    - 금리: 전체 기간 회귀. ETF 가격과 금리는 관계가 안정적이다(R² 0.95).
    - 환율: **최근 fx_window거래일**만 회귀한다. 환화(H) 상품이라 ETF 가격과 환율의 관계가 시기마다 달라
      (2024년 음의 상관, 2026년 양의 상관) 전체 기간 회귀는 부호부터 틀릴 수 있다. 입력 가격이 그 구간의
      가격 범위 밖이면 가장 가까운 경계 가격의 값을 쓰고(clamped=True), 범위 밖으로 직선을 늘려 엉뚱한 값을 내지 않는다.

    반환: {'yield': fit + estimate, 'fx': fit + estimate + clamped}. 데이터가 30행 미만이면 None.
    """
    df = market.dropna(subset=["close", "yield_pct", "rate"])
    if len(df) < 30:
        return None
    price = float(price)
    fy = fit_line(df["close"], df["yield_pct"])
    fy["estimate"] = predict(fy, price)
    recent = df.tail(max(int(fx_window), 10))
    ff = fit_line(recent["close"], recent["rate"])
    used = min(max(price, ff["x_min"]), ff["x_max"])
    ff["clamped"] = used != price
    ff["estimate"] = predict(ff, used)
    return {"yield": fy, "fx": ff}
