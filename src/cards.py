"""사이드바 등에 쓰는 카드형 HTML 조각 (색은 라이트/다크 테마 모두에서 보이도록 반투명 회색 + 글자색 상속)."""

CARD_CSS = """
<style>
.est-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:4px 0 8px}
.est-tile{background:rgba(128,128,128,.10);border:1px solid rgba(128,128,128,.28);border-radius:14px;padding:12px 12px 10px}
.est-label{font-size:12px;opacity:.7;letter-spacing:.2px}
.est-val{font-size:25px;font-weight:700;line-height:1.2;margin:3px 0 1px;white-space:nowrap}
.est-unit{font-size:13px;font-weight:500;opacity:.65;margin-left:2px}
.est-err{font-size:12px;opacity:.7}
.est-bar{height:5px;border-radius:3px;background:rgba(128,128,128,.25);margin-top:9px;overflow:hidden}
.est-bar>span{display:block;height:100%;border-radius:3px}
.est-fit{font-size:11px;opacity:.7;margin-top:4px}
.est-foot{font-size:11.5px;opacity:.65;line-height:1.5;margin:2px 2px 6px}
.est-badge{display:inline-block;padding:3px 9px;border-radius:999px;font-size:11px;line-height:1.4;margin:2px 4px 2px 0;
  background:rgba(245,158,11,.20);border:1px solid rgba(245,158,11,.45)}
</style>
"""


UP, DOWN, MUTED = "#e5484d", "#3b82f6", "rgba(128,128,128,.9)"  # 한국식: 수익=빨강, 손실=파랑

STAT_CSS = """
<style>
.hero{margin:0 0 6px}
.hero h1{font-size:30px;font-weight:800;letter-spacing:-.5px;margin:0;padding:0;line-height:1.25}
.hero .sub{font-size:13px;opacity:.6;margin-top:4px}
.sec{display:flex;align-items:center;gap:8px;margin:20px 0 8px;font-size:14px;font-weight:700;letter-spacing:.2px}
.sec:before{content:"";width:4px;height:16px;border-radius:2px;background:#2563eb}
.sec .pill{font-size:11px;font-weight:600;padding:2px 9px;border-radius:999px;background:rgba(37,99,235,.14);
  border:1px solid rgba(37,99,235,.35)}
.sgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.scard{background:rgba(128,128,128,.07);border:1px solid rgba(128,128,128,.22);border-radius:16px;padding:15px 18px 14px}
.scard.accent{background:linear-gradient(135deg,rgba(37,99,235,.16),rgba(37,99,235,.05));border-color:rgba(37,99,235,.45)}
.scard .lb{font-size:12.5px;opacity:.68}
.scard .vl{font-size:27px;font-weight:750;line-height:1.25;margin:4px 0 2px;letter-spacing:-.3px;white-space:nowrap}
.scard.accent .vl{font-size:30px}
.scard .un{font-size:14px;font-weight:500;opacity:.65;margin-left:2px}
.scard .sb{font-size:12px;opacity:.62;margin-top:1px}
.scard .chip{display:inline-block;font-size:12px;font-weight:600;padding:2px 10px;border-radius:999px;margin-top:6px}
</style>
"""


def fmt_won_kr(n):
    """1억 이상은 '4억 4,154만원'처럼 억·만 단위로, 그보다 작으면 '674,475원'처럼 전체 숫자로 표시."""
    sign = "-" if n < 0 else ""
    n = abs(round(n))
    if n < 100_000_000:
        return f"{sign}{n:,}원"
    eok, rest = divmod(n, 100_000_000)
    man = round(rest / 10_000)
    if man == 10_000:  # 반올림으로 1억이 넘어가는 경우
        eok, man = eok + 1, 0
    return f"{sign}{eok:,}억 {man:,}만원" if man else f"{sign}{eok:,}억원"


def hero(title, subtitle):
    return f'<div class="hero"><h1>{title}</h1><div class="sub">{subtitle}</div></div>'


def section(title, pill=None):
    pill_html = f'<span class="pill">{pill}</span>' if pill else ""
    return f'<div class="sec">{title}{pill_html}</div>'


def _tone_color(tone):
    return {"up": UP, "down": DOWN}.get(tone)


def stat_card(label, value, unit="", sub="", chip="", chip_tone=None, accent=False):
    """값 카드 1개. chip은 값 아래 알약 문구(chip_tone: 'up' 빨강 / 'down' 파랑 / None 회색)."""
    color = _tone_color(chip_tone)
    chip_style = (f"color:{color};background:{color}1f;border:1px solid {color}55" if color
                  else "background:rgba(128,128,128,.15);border:1px solid rgba(128,128,128,.3)")
    chip_html = f'<div class="chip" style="{chip_style}">{chip}</div>' if chip else ""
    sub_html = f'<div class="sb">{sub}</div>' if sub else ""
    unit_html = f'<span class="un">{unit}</span>' if unit else ""
    return (f'<div class="scard{" accent" if accent else ""}"><div class="lb">{label}</div>'
            f'<div class="vl">{value}{unit_html}</div>{sub_html}{chip_html}</div>')


def stat_grid(cards):
    return '<div class="sgrid">' + "".join(cards) + "</div>"


def _fit_color(r2):
    """설명력(R²)에 따른 막대 색: 높으면 초록, 보통이면 주황, 낮으면 빨강."""
    return "#22a06b" if r2 >= 0.8 else "#d97706" if r2 >= 0.5 else "#dc2626"


def _tile(label, value, unit, err_text, r2):
    pct = max(0.0, min(1.0, r2)) * 100
    return (
        f'<div class="est-tile"><div class="est-label">{label}</div>'
        f'<div class="est-val">{value}<span class="est-unit">{unit}</span></div>'
        f'<div class="est-err">{err_text}</div>'
        f'<div class="est-bar"><span style="width:{pct:.0f}%;background:{_fit_color(r2)}"></span></div>'
        f'<div class="est-fit">설명력 R² {r2:.2f}</div></div>'
    )


def estimate_card_html(est, price):
    """estimate_from_price 결과(est)와 입력 가격으로 '금리/환율 추정' 카드 HTML을 만든다."""
    y, fx = est["yield"], est["fx"]
    html = CARD_CSS + '<div class="est-grid">'
    html += _tile("30년물 금리", f"{y['estimate']:.2f}", "%", f"± {y['std']:.2f}%p", y["r2"])
    html += _tile(f"환율 (원/$) · 최근 {fx['n']}일", f"{fx['estimate']:,.0f}", "원", f"± {fx['std']:,.0f}원", fx["r2"])
    html += "</div>"
    html += (f'<div class="est-foot">금리: 일별 {y["n"]:,}개 전체, 환율: 최근 {fx["n"]}거래일의 단순 선형 회귀 · '
             "±는 평균적인 오차 폭</div>")
    badges = []
    if fx["r2"] < 0.5:
        badges.append("⚠ 환율은 ETF 가격과 관계가 약해 참고용")
    if fx.get("clamped"):
        badges.append(f"⚠ 환율: 최근 가격범위({fx['x_min']:,.0f}~{fx['x_max']:,.0f}원) 밖이라 경계값 적용")
    if not (y["x_min"] <= price <= y["x_max"]):
        badges.append(f"⚠ 금리: 데이터 범위({y['x_min']:,.0f}~{y['x_max']:,.0f}원) 밖")
    html += "".join(f'<span class="est-badge">{b}</span>' for b in badges)
    return html
