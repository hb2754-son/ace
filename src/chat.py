"""Claude 챗봇: 앱 데이터를 요약해 시스템 프롬프트를 만들고 답변을 받아 온다 (Streamlit 의존 없음)."""
import os

import anthropic
import httpx2
import pandas as pd
from dotenv import dotenv_values

from .config import CHAT_EFFORT, CHAT_HISTORY_LIMIT, CHAT_MAX_TOKENS, CHAT_MODEL, ENV_PATH

KEY_NAME = "ANTHROPIC_API_KEY"

RULES = """당신은 'ACE 미국30년국채액티브(H) 복리 계산기' 앱 안의 도우미입니다.

규칙 (대화 내내 지킵니다):
- 한국어로 짧고 분명하게 답합니다.
- 숫자는 아래 <data>에 있는 값을 사용합니다. 계산해서 답할 때는 어떤 값으로 계산했는지 밝힙니다.
- <data>에 없는 내용은 모른다고 말하고, 값을 지어내지 않습니다. 실시간 시세나 최신 뉴스는 알 수 없습니다.
- 매수·매도를 권하지 않습니다. 결과를 설명할 때는 투자 조언이 아니며 과거가 미래를 보장하지 않음을 지킵니다.
- 이전 답변의 숫자는 예전 설정일 수 있으므로, 항상 지금의 <data>를 기준으로 합니다.

시뮬레이션의 가정:
- 월 분배금(원/좌)은 기간 내내 고정이고, 별도의 수익률 가정은 없습니다.
- 매월 분배금과 적립금으로 그 달 주가에 다시 매수합니다. 소수 좌수를 허용합니다.
- 주가는 사용자가 넣은 연도별 최저점~최고점이며, 넣지 않은 연도는 현재 시세로 고정합니다.
- 세금과 수수료는 반영하지 않습니다.
- 수익 = 평가금액 - 납입원금, 납입원금 = 매입금액 + 월 적립금 누계입니다."""


class ChatReplyError(Exception):
    """API 호출은 성공했지만 쓸 수 있는 답변이 없는 경우. 메시지는 화면에 그대로 보여 준다."""


def load_api_key(path=ENV_PATH):
    """.env.local의 API 키를 읽는다. 파일에 없으면 환경변수를 쓰고, 둘 다 없으면 None."""
    value = dotenv_values(path, encoding="utf-8-sig").get(KEY_NAME) or os.environ.get(KEY_NAME)
    return value.strip() if value and value.strip() else None


def make_client(api_key):
    return anthropic.Anthropic(api_key=api_key)


# ---------------- 시스템 프롬프트 ----------------
def _num(v, digits=0):
    return "-" if v is None or pd.isna(v) else f"{v:,.{digits}f}"


def _market_lines(market, divs):
    """최신 값, 기간 최고/최저, 월별 요약(월말 값과 그 달 분배금 합계)."""
    last = market.iloc[-1]
    high = market.loc[market["close"].idxmax()]
    low = market.loc[market["close"].idxmin()]
    lines = [
        "[시장 데이터]",
        f"기간: {market['date'].iloc[0]:%Y-%m-%d} ~ {last['date']:%Y-%m-%d}",
        f"최신: 시세 {_num(last['close'])}원, 미국 30년물 금리 {_num(last['yield_pct'], 2)}%, "
        f"환율 {_num(last['rate'], 2)}원/$",
        f"기간 최고 시세: {_num(high['close'])}원 ({high['date']:%Y-%m-%d}), "
        f"최저 시세: {_num(low['close'])}원 ({low['date']:%Y-%m-%d})",
        "월별 (연-월 | 월말 시세(원) | 월말 금리(%) | 월말 환율(원/$) | 분배금(원/좌))",
    ]
    month_end = market.groupby(market["date"].dt.to_period("M")).tail(1)
    div_by_month = divs.groupby(divs["date"].dt.to_period("M"))["amount"].sum()
    for _, r in month_end.iterrows():
        month = r["date"].to_period("M")
        lines.append(f"{month} | {_num(r['close'])} | {_num(r['yield_pct'], 2)} | {_num(r['rate'], 2)} | "
                     f"{_num(div_by_month.get(month))}")
    return lines


def _holding_lines(holdings):
    if not holdings:
        return ["[보유 정보]", "없음 (사용자가 아직 적용하지 않았습니다. '내 보유 정보 입력'을 안내하세요.)"]
    cost = holdings["qty"] * holdings["avg"]
    return [
        "[보유 정보]",
        f"보유수량 {_num(holdings['qty'])}좌, 평균단가 {_num(holdings['avg'])}원, 매입금액 {_num(cost)}원",
        f"평가손익 {_num(holdings['pl'])}원 (손익률 {_num(holdings['rate'], 2)}%), "
        f"시작 평가금액 {_num(cost + holdings['pl'])}원",
        f"입력 시각: {holdings.get('created_at') or '-'}",
    ]


def yearly_summary(sim, start_month):
    """simulate_holdings 결과(월별)를 달력 연도별로 요약한다.

    수량·평가금액·원금·수익·평균단가는 그해 마지막 달의 매수까지 반영한 값, 분배금·적립금은 그해 합계.
    """
    years = [(start_month + (int(m) - 1)).year for m in sim["month"]]
    rows = []
    for year, g in sim.groupby(years):
        end = g.iloc[-1]
        rows.append({
            "year": int(year), "months": len(g),
            "shares": end["shares"] + end["bought"], "avg_price": end["avg_price"] - end["avg_drop"],
            "price": end["price"], "balance": end["balance"], "principal": end["principal"],
            "profit": end["profit"], "dividend": g["dividend"].sum(), "contribution": g["contribution"].sum(),
        })
    return rows


def _sim_lines(sim, settings):
    if sim is None or sim.empty:
        return ["[시뮬레이션]", "없음 (보유 정보를 적용해야 계산됩니다.)"]
    start = settings["start_month"]
    ranges = settings.get("price_ranges") or {}
    range_text = ", ".join(f"{y}년 {_num(lo)}~{_num(hi)}원({trend})" for y, (lo, hi, trend) in sorted(ranges.items()))
    unit = "매월" if settings["contrib_mode"] == "월 적립" else "매년 12월에 1회"
    lines = [
        "[시뮬레이션 설정]",
        f"시작월 {start}, 기간 {settings['years']}년, 적립: {unit} {_num(settings['contribution'])}원",
        f"월 분배금 {_num(settings['month_div'], 2)}원/좌, 현재 시세 {_num(settings['current_price'])}원",
        f"연도별 주가 범위: {range_text or '입력 없음 (모두 현재 시세)'}",
        "[시뮬레이션 연도별 결과]",
        "연도 | 개월수 | 연말 보유수량(좌) | 연말 평균단가(원) | 연말 주가(원) | 연말 평가금액(원) | 납입원금(원) | "
        "수익(원) | 연간 분배금(원) | 연간 적립금(원)",
    ]
    for r in yearly_summary(sim, start):
        lines.append(" | ".join([str(r["year"]), str(r["months"])] + [
            _num(r[k]) for k in ("shares", "avg_price", "price", "balance", "principal", "profit",
                                 "dividend", "contribution")]))
    last = sim.iloc[-1]
    lines.append(f"기간 전체: 최종 평가금액 {_num(last['balance'])}원, 수익 {_num(last['profit'])}원, "
                 f"누적 분배금 {_num(sim['dividend'].sum())}원, 누적 적립금 {_num(sim['contribution'].sum())}원")
    return lines


def build_system_prompt(market, divs, holdings, sim, settings, today):
    """규칙과 앱 데이터 요약을 합친 시스템 프롬프트. holdings/sim은 없으면 None."""
    data = "\n".join(_market_lines(market, divs) + [""] + _holding_lines(holdings) + [""]
                     + _sim_lines(sim, settings))
    return f"{RULES}\n\n오늘 날짜: {today}\n\n<data>\n{data}\n</data>"


# ---------------- 대화 ----------------
def trim_history(history, limit=CHAT_HISTORY_LIMIT):
    """최근 limit개 메시지만 남기되, 첫 메시지는 사용자 질문이 되게 한다."""
    recent = list(history[-limit:])
    while recent and recent[0]["role"] != "user":
        recent.pop(0)
    return recent


def stream_reply(client, system, history):
    """history(마지막이 사용자 질문)에 대한 답변 글자를 순서대로 yield.

    거절되었거나 답변이 비어 있으면 ChatReplyError. 길이 제한으로 잘리면 끝에 안내 문구를 덧붙인다.
    """
    received = False
    with client.messages.stream(
        model=CHAT_MODEL,
        max_tokens=CHAT_MAX_TOKENS,
        system=system,
        messages=trim_history(history),
        output_config={"effort": CHAT_EFFORT},
    ) as stream:
        for text in stream.text_stream:
            received = received or bool(text.strip())
            yield text
        final = stream.get_final_message()
    if final.stop_reason == "refusal":
        raise ChatReplyError("이 질문에는 답변할 수 없습니다. 질문을 바꿔서 다시 시도해 주세요.")
    if not received:
        raise ChatReplyError("답변이 비어 있습니다. 질문을 더 짧게 하거나 다시 시도해 주세요.")
    if final.stop_reason == "max_tokens":
        yield "\n\n(답변이 길이 제한에 걸려 중간에 끊겼습니다.)"


# 위에서부터 먼저 맞는 항목을 쓴다 (구체적인 오류가 앞)
ERROR_MESSAGES = [
    (anthropic.AuthenticationError, "API 키가 올바르지 않습니다. .env.local의 ANTHROPIC_API_KEY를 확인해 주세요."),
    (anthropic.PermissionDeniedError, "이 API 키에는 권한이 없습니다. Claude Console에서 키 설정을 확인해 주세요."),
    (anthropic.NotFoundError, "모델을 찾을 수 없습니다. src/config.py의 CHAT_MODEL을 확인해 주세요."),
    (anthropic.RateLimitError, "요청 한도를 넘었습니다. 잠시 뒤 다시 시도해 주세요."),
    (anthropic.APIConnectionError, "API에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요."),
    (httpx2.HTTPError, "답변을 받는 중에 연결이 끊겼습니다. 다시 시도해 주세요."),
]
HANDLED_ERRORS = (ChatReplyError, anthropic.AnthropicError, httpx2.HTTPError)


def error_message(exc):
    """HANDLED_ERRORS에 속한 예외를 화면에 보여 줄 한국어 안내로 바꾼다."""
    if isinstance(exc, ChatReplyError):
        return str(exc)
    for kind, message in ERROR_MESSAGES:
        if isinstance(exc, kind):
            return message
    if isinstance(exc, anthropic.BadRequestError) and "credit balance" in str(exc).lower():
        return "API 크레딧이 부족합니다. Claude Console의 결제(Billing) 메뉴를 확인해 주세요."
    if isinstance(exc, anthropic.APIStatusError):
        return f"API 오류가 발생했습니다 (상태 코드 {exc.status_code}). 잠시 뒤 다시 시도해 주세요."
    return f"챗봇 오류가 발생했습니다 ({type(exc).__name__})."


def escape_md(text):
    """화면 표시용: '$'가 수식으로, '~'가 취소선으로 바뀌지 않게 한다."""
    return text.replace("$", "\\$").replace("~", "\\~")
