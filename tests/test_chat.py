"""챗봇 로직 테스트 (가짜 데이터와 가짜 클라이언트만 사용, 실제 API는 호출하지 않는다)."""
from types import SimpleNamespace

import anthropic
import httpx2
import pandas as pd
import pytest

from src import chat
from src.compound import simulate_holdings


def _market():
    dates = pd.to_datetime(["2026-01-02", "2026-01-30", "2026-02-27"])
    return pd.DataFrame({"date": dates, "close": [7100.0, 7000.0, 7200.0], "yield_pct": [4.1, 4.2, float("nan")],
                         "rate": [1400.0, 1410.0, 1420.0]})


def _divs():
    return pd.DataFrame({"date": pd.to_datetime(["2026-01-15"]), "amount": [25.0]})


def _settings(start="2026-11"):
    return {"start_month": pd.Period(start, "M"), "years": 1, "contrib_mode": "월 적립", "contribution": 100_000,
            "month_div": 10.0, "current_price": 1000.0, "price_ranges": {}}


class FakeStream:
    def __init__(self, texts, stop_reason):
        self.text_stream = iter(texts)
        self._final = SimpleNamespace(stop_reason=stop_reason)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get_final_message(self):
        return self._final


class FakeClient:
    def __init__(self, texts=("안녕",), stop_reason="end_turn"):
        self.calls = []
        self.messages = SimpleNamespace(stream=self._stream)
        self._reply = (texts, stop_reason)

    def _stream(self, **kwargs):
        self.calls.append(kwargs)
        return FakeStream(*self._reply)


def test_load_api_key_reads_file_and_handles_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = tmp_path / ".env.local"
    assert chat.load_api_key(env) is None
    env.write_text("ANTHROPIC_API_KEY=\n", encoding="utf-8")
    assert chat.load_api_key(env) is None
    env.write_text('ANTHROPIC_API_KEY="test-key"\n', encoding="utf-8-sig")  # 메모장의 BOM도 처리
    assert chat.load_api_key(env) == "test-key"


def test_load_api_key_falls_back_to_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    assert chat.load_api_key(tmp_path / "none") == "env-key"


def test_yearly_summary_splits_calendar_years_and_counts_last_month_buy():
    sim = simulate_holdings(100, 1000, 0, 1000, 10, 100_000, 4)
    rows = chat.yearly_summary(sim, pd.Period("2026-11", "M"))
    assert [(r["year"], r["months"]) for r in rows] == [(2026, 2), (2027, 2)]
    assert rows[0]["shares"] == pytest.approx(sim["shares"].iloc[2])  # 연말 수량 = 다음 달 시작 수량
    assert rows[-1]["shares"] == pytest.approx(sim["shares"].iloc[-1] + sim["bought"].iloc[-1])
    assert sum(r["dividend"] for r in rows) == pytest.approx(sim["dividend"].sum())
    assert sum(r["contribution"] for r in rows) == 400_000


def test_system_prompt_with_and_without_holdings():
    empty = chat.build_system_prompt(_market(), _divs(), None, None, None, "2026-03-01")
    assert "오늘 날짜: 2026-03-01" in empty and "[보유 정보]\n없음" in empty and "[시뮬레이션]\n없음" in empty
    assert "2026-01 | 7,000 | 4.20 | 1,410.00 | 25" in empty  # 월말 값과 월 분배금
    assert "2026-02 | 7,200 | - | 1,420.00 | -" in empty  # 값이 없으면 '-'
    holdings = {"qty": 100.0, "avg": 1000.0, "pl": -500.0, "rate": -0.5, "created_at": "2026-11-01 09:00:00"}
    sim = simulate_holdings(100, 1000, -500, 1000, 10, 100_000, 12)
    full = chat.build_system_prompt(_market(), _divs(), holdings, sim, _settings(), "2026-11-02")
    assert "보유수량 100좌" in full and "시작 평가금액 99,500원" in full
    assert "\n2026 | 2 |" in full and "\n2027 | 10 |" in full
    assert f"최종 평가금액 {sim['balance'].iloc[-1]:,.0f}원" in full


def test_trim_history_keeps_recent_and_starts_with_user():
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(31)]
    trimmed = chat.trim_history(history, limit=20)
    assert trimmed[0]["role"] == "user" and trimmed[-1]["content"] == "30" and len(trimmed) == 19


def test_stream_reply_sends_expected_request():
    client = FakeClient(texts=("안", "녕"))
    question = [{"role": "user", "content": "질문"}]
    assert "".join(chat.stream_reply(client, "시스템", question)) == "안녕"
    sent = client.calls[0]
    assert sent["model"] == "claude-haiku-5-5" and sent["output_config"] == {"effort": "low"}
    assert sent["system"] == "시스템" and sent["messages"] == question
    assert not {"temperature", "top_p", "top_k", "fallbacks", "thinking"} & set(sent)


@pytest.mark.parametrize("texts, stop_reason", [(("일부",), "refusal"), ((), "end_turn"), ((), "max_tokens")])
def test_stream_reply_raises_when_no_usable_answer(texts, stop_reason):
    with pytest.raises(chat.ChatReplyError):
        list(chat.stream_reply(FakeClient(texts, stop_reason), "s", [{"role": "user", "content": "q"}]))


def test_stream_reply_notes_truncation():
    out = "".join(chat.stream_reply(FakeClient(("긴 답",), "max_tokens"), "s", [{"role": "user", "content": "q"}]))
    assert out.startswith("긴 답") and "끊겼습니다" in out


def _status_error(cls, status, message="error"):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx2.Response(status, request=request), body=None)


def test_error_messages():
    assert "API 키" in chat.error_message(_status_error(anthropic.AuthenticationError, 401))
    assert "한도" in chat.error_message(_status_error(anthropic.RateLimitError, 429))
    low = _status_error(anthropic.BadRequestError, 400, "Your credit balance is too low")
    assert "크레딧" in chat.error_message(low)
    assert "500" in chat.error_message(_status_error(anthropic.InternalServerError, 500))
    assert "끊겼습니다" in chat.error_message(httpx2.ReadError("x"))
    assert chat.error_message(chat.ChatReplyError("안내")) == "안내"


def test_escape_md():
    assert chat.escape_md("$5 ~ 6") == "\\$5 \\~ 6"
