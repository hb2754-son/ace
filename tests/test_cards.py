from src.cards import estimate_card_html, fmt_won_kr, hero, section, stat_card, stat_grid


def _est(fx_r2=0.38, x_min=6690.0, x_max=10265.0, clamped=False):
    return {
        "yield": {"estimate": 4.2518, "std": 0.089, "r2": 0.954, "n": 882, "x_min": x_min, "x_max": x_max},
        "fx": {"estimate": 1351.8, "std": 50.7, "r2": fx_r2, "n": 60, "x_min": 6900.0, "x_max": 7400.0,
               "clamped": clamped},
    }


def test_card_shows_values_errors_and_fit_colors():
    h = estimate_card_html(_est(), 8500)
    assert "4.25" in h and "± 0.09%p" in h and "1,352" in h and "± 51원" in h
    assert "R² 0.95" in h and "R² 0.38" in h
    assert "#22a06b" in h and "#dc2626" in h  # 금리 초록(높음), 환율 빨강(낮음)
    assert "환율은 ETF 가격과 관계가 약해" in h
    assert "최근 60일" in h and "최근 60거래일" in h  # 환율은 최근 구간 기준임을 표시
    assert "밖" not in h.split("est-foot")[1]  # 범위 안이면 범위 경고 없음


def test_card_warns_when_price_out_of_range_or_fx_fit_good():
    out = estimate_card_html(_est(fx_r2=0.9), 12000)
    assert "금리: 데이터 범위(6,690~10,265원) 밖" in out and "환율은 ETF 가격과 관계가 약해" not in out
    fx_clamped = estimate_card_html(_est(fx_r2=0.9, clamped=True), 8500)
    assert "환율: 최근 가격범위(6,900~7,400원) 밖이라 경계값 적용" in fx_clamped


def test_fmt_won_kr():
    assert fmt_won_kr(441_544_147) == "4억 4,154만원"
    assert fmt_won_kr(190_992_844) == "1억 9,099만원"
    assert fmt_won_kr(674_475) == "674,475원"
    assert fmt_won_kr(100_000_000) == "1억원"
    assert fmt_won_kr(199_996_000) == "2억원"  # 반올림으로 1억 10,000만이 되는 경우
    assert fmt_won_kr(-12_345_678) == "-12,345,678원"
    assert fmt_won_kr(-250_000_000) == "-2억 5,000만원"


def test_stat_card_tones_and_accent():
    up = stat_card("수익", "1", chip="수익 +10원", chip_tone="up")
    down = stat_card("수익", "1", chip="수익 -10원", chip_tone="down")
    assert "#e5484d" in up and "#3b82f6" in down  # 한국식: 수익 빨강, 손실 파랑
    assert 'class="scard accent"' in stat_card("a", "1", accent=True)
    assert "chip" not in stat_card("a", "1")  # 알약은 chip 문구가 있을 때만
    g = stat_grid([stat_card("a", "1", "좌"), stat_card("b", "2", "원")])
    assert g.count("scard") == 2 and "sgrid" in g
    assert "hero" in hero("제목", "부제") and "pill" in section("결과", "2026-11") and "pill" not in section("결과")
