"""ACE 미국30년국채액티브(H) 일별 데이터 + 보유 종목 복리 시뮬레이션 — 실행: streamlit run app.py"""
import pandas as pd
import streamlit as st

from src import charts, db
from src.chat import build_system_prompt
from src.chat_ui import chat_dialog
from src.compound import monthly_prices_from_ranges, simulate_holdings
from src.cards import STAT_CSS, estimate_card_html, fmt_won_kr, hero, section, stat_card, stat_grid
from src.regression import estimate_from_price
from src.tables import sortable_table_html
from src.update import update_all

st.set_page_config(page_title="ACE 미국30년국채 복리 계산기", layout="wide")
db.init_db()

won = lambda v: f"{v:,.0f}원"


@st.cache_data
def load_market():
    return db.load_market()


@st.cache_data
def load_dividends():
    return db.load_dividends()


@st.dialog("내 보유 정보 입력")
def holdings_dialog(last_close, prefill=None):
    """증권사 앱에 표시되는 보유 정보 4가지를 입력받아 시뮬레이션의 시작점으로 사용하고 DB에 저장한다.

    prefill: 저장된 기록을 고쳐서 새로 저장할 때 처음 채워 둘 값(없으면 현재 적용 중인 값).
    """
    h = prefill or st.session_state.get("holdings")
    qty = st.number_input("보유수량 (좌)", min_value=0, value=int(h["qty"]) if h else 1000, step=10)
    avg = st.number_input("평균단가 (원)", min_value=0.0, value=float(h["avg"]) if h else 7000.0, step=10.0)
    pl_default = h["pl"] if h else (last_close - 7000.0) * 1000
    rate_default = h["rate"] if h else (last_close / 7000.0 - 1) * 100
    pl = st.number_input("평가손익 (원)", value=float(pl_default), step=10_000.0)
    rate = st.number_input("손익률 (%)", value=float(rate_default), step=0.1, format="%.2f")
    cost = qty * avg
    st.caption(f"참고: 최신 종가 {last_close:,.0f}원 기준이면 평가손익 {(last_close - avg) * qty:+,.0f}원, "
               f"손익률 {(last_close / avg - 1) * 100 if avg else 0:+.2f}% 입니다.")
    if st.button("시뮬레이션 적용", type="primary", width="stretch"):
        if qty <= 0 or avg <= 0:
            st.error("보유수량과 평균단가는 0보다 커야 합니다.")
        elif cost + pl <= 0:
            st.error("평가손익이 너무 작아 평가금액이 0 이하입니다.")
        else:
            if abs(pl / cost * 100 - rate) > 0.5:
                st.toast("입력한 손익률이 평가손익/매입금액과 달라 평가손익 기준으로 계산합니다.", icon="⚠️")
            rate = pl / cost * 100
            db.save_holding(qty, avg, pl, rate)  # 입력 시각과 함께 SQLite에 저장
            created_at = db.list_holdings(1)[0]["created_at"]  # 방금 저장된 행의 입력 시각 = 시뮬레이션 시작 시점
            st.session_state["holdings"] = {"qty": qty, "avg": avg, "pl": pl, "rate": rate, "created_at": created_at}
            st.rerun()


def start_month_of(h):
    """시뮬레이션 시작월 = 선택한(저장된) 보유 정보의 입력 시점이 속한 달. 입력 시각이 없으면 오늘이 속한 달."""
    return pd.Timestamp((h or {}).get("created_at") or pd.Timestamp.now()).to_period("M")


@st.dialog("연도별 주가 입력", width="large")
def prices_dialog(start_month, months, default_price, session_n):
    """연도별 월 주가의 최저점/최고점을 입력하면, 월 비율에 맞춰 월 주가를 만들어 시뮬레이션에 반영한다.

    st.data_editor는 헤더 정렬을 바꿀 수 없어서, 가운데 정렬이 되도록 위젯으로 직접 표를 만든다.
    session_n: 팝업을 열 때마다 바뀌는 번호. 위젯 key에 넣어 이전에 열었을 때의 값이 남지 않게 한다.
    """
    saved = db.load_price_ranges()
    years = sorted({(start_month + i).year for i in range(months)})
    TRENDS = ["상승", "보합", "하락"]
    st.markdown(
        """<style>
        div[role="dialog"] input {text-align:center}
        div[role="dialog"] [data-baseweb="select"] > div > div {justify-content:center; text-align:center}
        div[role="dialog"] .ctr {text-align:center}
        </style>""", unsafe_allow_html=True)
    st.caption("연도마다 월 주가의 **최저점**과 **최고점**만 넣으세요. 달력 1~12월에 비율대로 직선으로 나눠 월 주가가 됩니다. "
               "추세 '상승': 1월 최저점 → 12월 최고점, '하락': 1월 최고점 → 12월 최저점, '보합': 최저점 = 최고점(주가 변동 없음). "
               "예: 6,000~7,100 상승이면 한 달에 약 100원씩 오릅니다. "
               f"비워 둔 연도는 현재 시세({default_price:,.0f}원)로 계산합니다.")
    widths = [1, 2, 2, 1.5]
    head = st.columns(widths, vertical_alignment="center")
    for col, label in zip(head, ["년도", "월 주가 최저점 (원)", "월 주가 최고점 (원)", "추세"]):
        col.markdown(f"<div class='ctr'><b>{label}</b></div>", unsafe_allow_html=True)
    rows = {}
    for y in years:
        s = saved.get(y)
        k = f"pr{session_n}_"
        c = st.columns(widths, vertical_alignment="center")
        c[0].markdown(f"<div class='ctr'>{y}</div>", unsafe_allow_html=True)
        # 추세를 먼저 만들어야 '보합'일 때 최고점 칸을 최저점과 같게 맞출 수 있다 (화면 순서는 columns가 정한다)
        trend = c[3].selectbox("추세", TRENDS, index=TRENDS.index(s[2]) if s and s[2] in TRENDS else 0,
                               key=k + f"tr{y}", label_visibility="collapsed")
        lo = c[1].number_input("최저점", min_value=0, value=int(s[0]) if s else None, step=10,
                               key=k + f"lo{y}", label_visibility="collapsed", placeholder="최저점")
        hk = k + f"hi{y}"
        if hk not in st.session_state:
            st.session_state[hk] = int(s[1]) if s else None
        if trend == "보합":
            st.session_state[hk] = lo  # 보합: 최고점 = 최저점
        hi = c[2].number_input("최고점", min_value=0, step=10, key=hk, disabled=(trend == "보합"),
                               label_visibility="collapsed", placeholder="최고점")
        rows[y] = (lo, hi, trend)
    c1, c2 = st.columns(2)
    if c1.button("저장", type="primary", width="stretch"):
        ranges, remove, bad = {}, [], []
        for y, (lo, hi, tr) in rows.items():
            if tr == "보합":
                v = lo if lo is not None else hi
                if v is None:
                    remove.append(y)
                else:
                    ranges[y] = (float(v), float(v), tr)
            elif lo is None and hi is None:
                remove.append(y)
            elif lo is None or hi is None or lo > hi:
                bad.append(y)
            else:
                ranges[y] = (float(lo), float(hi), tr)
        if bad:
            st.error(f"{', '.join(map(str, bad))}년: 최저점과 최고점을 모두 입력하고, 최저점이 최고점보다 크지 않게 해 주세요.")
        else:
            db.set_price_ranges(ranges, remove_years=remove)
            st.rerun()
    if c2.button("전체 초기화", width="stretch"):
        db.clear_price_ranges()
        st.rerun()


def csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8-sig")  # 엑셀에서 한글 깨짐 방지


market = load_market()
divs = load_dividends()
latest_div = float(divs["amount"].iloc[-1]) if len(divs) else 0.0  # 가장 최근 월 분배금(원/좌)을 기본값으로
try:
    theme = st.context.theme.type or "light"  # 직접 그리는 HTML 표의 색상용
except Exception:
    theme = "light"

# ---------------- 사이드바 ----------------
with st.sidebar:
    st.header("설정")
    if st.button("데이터 업데이트", width="stretch"):
        with st.spinner("수집 중..."):
            report = update_all()
        load_market.clear()
        load_dividends.clear()
        for table, result in report.items():
            if isinstance(result, int):
                st.success(f"{table}: {result}행 갱신")
            else:
                st.error(f"{table}: {result}")
    st.subheader("시뮬레이션 설정")
    contrib_mode = st.radio("적립 방식", ["월 적립", "년 1회 적립"],
                            help="월 적립: 매월 적립금이 반영됩니다. 년 1회 적립: 각 년도 12월에 한 번에 반영됩니다.")
    if contrib_mode == "월 적립":
        monthly = st.number_input("월 적립금 (원)", 0, value=1_000_000, step=100_000)
    else:  # 라벨이 달라 별도 위젯이므로 방식을 바꿔도 값이 서로 섞이지 않는다
        monthly = st.number_input("년 적립금 (원, 매년 12월 1회)", 0, value=12_000_000, step=1_000_000)
    years = st.number_input("기간 (년)", 1, 60, 10)
    month_div = st.number_input("월 분배금 (원/좌)", 0.0, value=latest_div, step=1.0,
                                help="1좌당 한 달 분배금. 기본값은 DB의 가장 최근 분배금입니다.")
    price_btn = st.button("연도별 주가 입력", width="stretch", disabled=market.empty,
                          help="연도별 월 주가의 최저점/최고점을 팝업에서 입력하면 월 비율에 맞춰 월 주가가 만들어집니다. 입력하지 않은 연도는 현재 시세로 계산합니다.")
    saved_ranges = db.load_price_ranges()
    st.caption(f"입력된 연도별 주가 범위 {len(saved_ranges)}건" if saved_ranges else "입력된 주가 범위 없음 (현재 시세로 계산)")

    # ---- 사이드바 맨 아래: 가격 -> 금리·환율 추정 (DB의 일별 데이터를 회귀 분석) ----
    st.divider()
    st.markdown("#### 📈 가격 → 금리·환율 추정")
    if market.empty:
        st.caption("데이터가 없습니다. '데이터 업데이트'를 먼저 눌러 주세요.")
    else:
        reg_price = st.number_input("ETF 가격 (원)", min_value=1, value=int(market["close"].iloc[-1]), step=10, key="reg_price")
        est = estimate_from_price(market, reg_price)
        if est is None:
            st.caption("회귀에 쓸 데이터가 부족합니다.")
        else:
            st.markdown(estimate_card_html(est, reg_price), unsafe_allow_html=True)
    if price_btn:
        st.session_state["price_dlg_n"] = st.session_state.get("price_dlg_n", 0) + 1  # 열 때마다 새 입력칸
        prices_dialog(start_month_of(st.session_state.get("holdings")), int(years) * 12, float(market["close"].iloc[-1]),
                      st.session_state["price_dlg_n"])

st.markdown(STAT_CSS + hero("ACE 미국30년국채액티브(H) 복리 계산기",
                            "과거 수익률은 미래를 보장하지 않으며, 이 프로그램은 투자 조언이 아닙니다."), unsafe_allow_html=True)

# ---------------- 보유 정보 시뮬레이션 ----------------
holdings = st.session_state.get("holdings")
b1, b2, b3, _ = st.columns([1.3, 1.3, 1.3, 4.7])
if b1.button("내 보유 정보 입력", type="primary", disabled=market.empty):
    holdings_dialog(float(market["close"].iloc[-1]))
chat_btn = b3.button("챗봇 열기", disabled=market.empty, help="시세와 시뮬레이션 결과를 Claude에게 물어봅니다.")
sim, sim_settings = None, None  # 보유 정보가 있으면 아래에서 채워 챗봇에 전달한다

if holdings:
    cost = holdings["qty"] * holdings["avg"]
    start_value = cost + holdings["pl"]
    if b2.button("보유 정보 해제"):
        del st.session_state["holdings"]
        st.rerun()

    pl_tone = "up" if holdings["pl"] > 0 else "down" if holdings["pl"] < 0 else None
    st.markdown(section("보유 현황") + stat_grid([
        stat_card("보유수량", f"{holdings['qty']:,.0f}", "좌"),
        stat_card("평균단가", f"{holdings['avg']:,.0f}", "원"),
        stat_card("매입금액", fmt_won_kr(cost), sub=f"{cost:,.0f}원" if cost >= 1e8 else ""),
        stat_card("시작 평가금액", fmt_won_kr(start_value), sub=f"{start_value:,.0f}원" if start_value >= 1e8 else ""),
        stat_card("평가손익", f"{holdings['pl']:+,.0f}", "원", chip=f"손익률 {holdings['rate']:+.2f}%", chip_tone=pl_tone),
    ]), unsafe_allow_html=True)

    # 현재 보유 수량 기준 분배금 (월 분배금 × 보유수량)
    month_total = month_div * holdings["qty"]
    st.markdown(section("분배금") + stat_grid([
        stat_card("월 분배금 (좌당)", f"{month_div:,.0f}", "원"),
        stat_card("월 분배금 합계", f"{month_total:,.0f}", "원", sub=f"{holdings['qty']:,.0f}좌 기준"),
        stat_card("연 분배금 합계", f"{month_total * 12:,.0f}", "원", sub="월 분배금 × 12"),
        stat_card("연 분배율", f"{month_total * 12 / start_value * 100:.2f}", "%", sub="시작 평가금액 대비"),
    ]), unsafe_allow_html=True)

    # 별도의 수익률 가정 없이 월 분배금은 고정, 주가는 팝업에서 입력한 월별 값(없으면 현재 시세=최신 종가)으로 계산한다.
    buy_price = float(market["close"].iloc[-1])
    start_month = start_month_of(holdings)
    month_prices = monthly_prices_from_ranges([start_month + i for i in range(int(years) * 12)], saved_ranges)
    # 월 적립: 매월 monthly. 년 1회 적립: 달력상 12월에만 monthly(= 년 적립금)를 한 번에 넣는다.
    n_months = int(years) * 12
    if contrib_mode == "월 적립":
        contribs = [monthly] * n_months
    else:
        contribs = [monthly if (start_month + i).month == 12 else 0 for i in range(n_months)]
    sim = simulate_holdings(holdings["qty"], holdings["avg"], holdings["pl"], buy_price, month_div, contribs,
                            n_months, prices=month_prices)
    sim_settings = {"start_month": start_month, "years": int(years), "contrib_mode": contrib_mode,
                    "contribution": monthly, "month_div": month_div, "current_price": buy_price,
                    "price_ranges": {y: r for y, r in saved_ranges.items()
                                     if start_month.year <= y <= (start_month + n_months - 1).year}}
    last = sim.iloc[-1]
    profit_tone = "up" if last["profit"] > 0 else "down" if last["profit"] < 0 else None
    div_total = sim["dividend"].sum()
    st.markdown(section("시뮬레이션 결과", f"{start_month.year}-{start_month.month:02d} 시작 · {int(years)}년") + stat_grid([
        stat_card("최종 평가금액", fmt_won_kr(last["balance"]), sub=f"{last['balance']:,.0f}원",
                  chip=f"수익 {last['profit']:+,.0f}원", chip_tone=profit_tone, accent=True),
        stat_card("최종 보유수량", f"{last['shares']:,.1f}", "좌",
                  chip=f"현재 대비 {last['shares'] - holdings['qty']:+,.1f}좌", chip_tone="up" if last["shares"] > holdings["qty"] else None),
        stat_card("기간 누적 분배금", fmt_won_kr(div_total), sub=f"{div_total:,.0f}원" if div_total >= 1e8 else ""),
    ]), unsafe_allow_html=True)
    st.plotly_chart(charts.projection_chart(sim), width="stretch")

    st.subheader("월별 표")
    csv_df = sim.rename(columns={"month": "월차", "avg_price": "평균단가", "avg_drop": "하락(원)", "price": "월 주가", "shares": "보유수량",
                                 "bought": "매수(량)",
                                 "contribution": "월 적립금", "dividend": "분배금", "balance": "평가금액",
                                 "profit": "수익"}).drop(columns="principal")  # 납입원금은 표/CSV에서 제외
    # 월차 1이 시작월(선택한 보유 정보의 입력 시점이 속한 달)이고 이후 한 달씩 증가
    periods = [start_month + (m - 1) for m in csv_df["월차"]]
    csv_df.insert(0, "월", [p.month for p in periods])
    csv_df.insert(0, "년도", [p.year for p in periods])
    csv_df = csv_df[["년도", "월", "월차", "평균단가", "하락(원)", "평가금액", "수익", "보유수량", "매수(량)", "월 주가", "월 적립금", "분배금"]]
    # 표는 천만원 단위로 축약해서 보여 준다 (예: 165,160,077원 → 16.52). CSV는 원 단위 원본 그대로.
    UNIT = 10_000_000
    view = csv_df.copy()
    money_cols = ["평가금액", "수익"]
    view[money_cols] = view[money_cols] / UNIT
    view = view.rename(columns={c: f"{c} (천만원)" for c in money_cols})
    # st.dataframe은 헤더 정렬을 바꿀 수 없어 일별 데이터 표와 같은 HTML 표로 그린다 (헤더·값 모두 가운데 정렬)
    st.iframe(sortable_table_html(view, [
        ("년도", "년도", lambda v: f"{v:d}"),
        ("월", "월", lambda v: f"{v:d}"),
        ("월차", "월차", lambda v: f"{v:d}"),
        ("평균단가", "평균단가 (원)", lambda v: f"{v:,.0f}"),
        ("하락(원)", "하락(원)", lambda v: f"{v:,.1f}"),
        ("평가금액 (천만원)", "평가금액 (천만원)", lambda v: f"{v:,.2f}"),
        ("수익 (천만원)", "수익 (천만원)", lambda v: f"{v:,.2f}"),
        ("보유수량", "보유수량 (좌)", lambda v: f"{v:,.1f}"),
        ("매수(량)", "매수(량)", lambda v: f"{v:,.1f}"),
        ("월 주가", "월 주가 (원)", lambda v: f"{v:,.0f}"),
        ("월 적립금", "월 적립금 (원/월)", lambda v: f"{v:,.0f}"),
        ("분배금", "분배금 (원/월)", lambda v: f"{v:,.0f}"),
    ], theme=theme, sort_col=2, descending=False, height=420), height=424)
    st.caption(f"시작월은 선택한 보유 정보의 입력 시점인 {start_month.year}-{start_month.month:02d}입니다(월차 1). "
               "금액은 천만원 단위입니다 (16.52 = 1억 6,520만원). CSV 다운로드는 원 단위입니다. "
               f"분배금 = 월 분배금 × 그 달 보유수량이며, 그 달 월 적립금과 분배금을 그 달 '월 주가'로 매수한 수량이 "
               f"매수(량)이며 다음 달 보유수량에 더해지고, 평균단가에도 이동평균으로 반영됩니다(1행은 입력한 평균단가). 하락(원)은 그 달 매수(량)로 내려간 평균단가 금액이라 같은 행의 매수가 반영된 값이 다음 행 평균단가입니다(음수면 평균단가가 오른 것). 월 주가는 사이드바 '연도별 주가 입력'에서 넣은 연도별 최저점~최고점을 월 비율로 나눈 값이고, 입력하지 않은 연도는 "
               f"현재 시세 {buy_price:,.0f}원입니다(월 분배금은 고정, 수익률 가정 없음).")
    st.download_button("시뮬레이션 CSV 다운로드", csv_bytes(csv_df), "simulation.csv", "text/csv")
else:
    b2.caption("보유수량·평균단가·평가손익·손익률을 입력하면 현재 보유분에서 시작하는 월별 시뮬레이션을 보여 줍니다.")

if chat_btn:
    chat_dialog(build_system_prompt(market, divs, holdings, sim, sim_settings, pd.Timestamp.now().strftime("%Y-%m-%d")))

# 저장된 보유 정보: 누르면 불러와서 시뮬레이션에 반영
saved = db.list_holdings()
with st.expander(f"저장된 보유 정보 ({len(saved)}건) — 누르면 불러옵니다", expanded=bool(saved) and not holdings):
    if not saved:
        st.caption("아직 저장된 정보가 없습니다. '내 보유 정보 입력'으로 입력하면 입력 시각과 함께 저장됩니다.")
    if saved:
        checked = [h["id"] for h in saved if st.session_state.get(f"sel_holding_{h['id']}")]
        if st.button(f"선택 삭제 ({len(checked)}건)", disabled=not checked, key="del_holdings"):
            for hid in checked:
                db.delete_holding(hid)
                st.session_state.pop(f"sel_holding_{hid}", None)
            st.rerun()
    for h in saved:
        label = (f"{h['created_at']}  ·  {h['qty']:,.0f}좌  ·  평균단가 {h['avg']:,.0f}원  ·  "
                 f"평가손익 {h['pl']:+,.0f}원 ({h['rate']:+.2f}%)")
        c_sel, c_btn, c_edit = st.columns([0.05, 0.80, 0.15], vertical_alignment="center")
        c_sel.checkbox("삭제 선택", key=f"sel_holding_{h['id']}", label_visibility="collapsed")
        if c_btn.button(label, key=f"load_holding_{h['id']}", width="stretch"):
            st.session_state["holdings"] = {k: h[k] for k in ("qty", "avg", "pl", "rate", "created_at")}
            st.rerun()
        if c_edit.button("수정/새로 저장", key=f"edit_holding_{h['id']}", width="stretch", disabled=market.empty,
                         help="이 값을 팝업에 채워 열고, 고쳐서 적용하면 새 기록으로 DB에 저장됩니다."):
            holdings_dialog(float(market["close"].iloc[-1]), prefill=h)

st.divider()

# ---------------- 일별 데이터 표 ----------------
if market.empty:
    st.info("데이터가 없습니다. 사이드바의 '데이터 업데이트'를 눌러 주세요.")
else:
    # 해당월 분배금: 그 달에 지급된 분배금(1좌당) 합계. 분배가 없는 달은 '-'
    div_by_month = divs.groupby(divs["date"].dt.to_period("M"))["amount"].sum()
    out = pd.DataFrame({
        "일별": market["date"].dt.strftime("%Y-%m-%d"),
        "시세": market["close"],
        "30년물": market["yield_pct"],
        "환율": market["rate"],
        "분배금": market["date"].dt.to_period("M").map(div_by_month),
    }).sort_values("일별", ascending=False)
    st.subheader(f"일별 시세 · 30년물 금리 · 환율 · 분배금 ({out['일별'].min()} ~ {out['일별'].max()}, {len(out):,}일)")
    html_table = sortable_table_html(out, [
        ("일별", "일별", str),
        ("시세", "시세 (원)", lambda v: f"{v:,.0f}"),
        ("30년물", "30년물 (%)", lambda v: f"{v:.2f}"),
        ("환율", "환율 (원/$)", lambda v: f"{v:,.2f}"),
        ("분배금", "해당월 분배금 (원/좌)", lambda v: f"{v:,.0f}"),
    ], theme=theme, sort_col=0, descending=True, height=520)
    st.iframe(html_table, height=524)  # 직접 만든 HTML(값은 모두 escape)이라 JS 정렬 허용
    st.download_button("CSV 다운로드", csv_bytes(out), "daily_data.csv", "text/csv")
    st.caption("컬럼 이름을 누르면 오름차순/내림차순으로 정렬됩니다. ETF 거래일 기준이며, 환율·금리는 해당일 값이 없으면 직전 값으로 "
               "채우고 최신 며칠은 FRED 공식 값이 올라오기 전까지 yfinance 값입니다. 해당월 분배금은 그 달에 지급된 1좌당 분배금입니다.")
