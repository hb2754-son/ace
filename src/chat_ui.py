"""챗봇 팝업 화면."""
import streamlit as st

from . import chat

HISTORY_KEY = "chat_history"  # [{"role": "user"|"assistant", "content": 원문}]


def _clear_history():
    st.session_state[HISTORY_KEY] = []


def _show(role, content):
    with st.chat_message(role):
        st.markdown(chat.escape_md(content))


@st.dialog("챗봇", width="large")
def chat_dialog(system_prompt):
    """system_prompt: 팝업을 연 시점의 앱 데이터가 담긴 프롬프트. 대화는 팝업을 닫아도 남는다."""
    api_key = chat.load_api_key()
    if not api_key:
        st.warning("API 키가 없습니다. 프로젝트 폴더의 .env.local에 ANTHROPIC_API_KEY=... 를 넣고 다시 열어 주세요.")
        return
    st.caption("질문할 때마다 시세, 적용 중인 보유 정보, 시뮬레이션 요약이 Anthropic API로 전송되며 사용량만큼 과금됩니다. "
               "답변은 틀릴 수 있고 투자 조언이 아닙니다.")
    history = st.session_state.setdefault(HISTORY_KEY, [])
    box = st.container(height=420)
    with box:
        for message in history:
            _show(message["role"], message["content"])
    prompt = st.chat_input("질문을 입력하세요 (예: 5년 뒤 연간 분배금은?)", key="chat_prompt", submit_mode="disable")
    if prompt:
        question = {"role": "user", "content": prompt}
        with box:
            _show("user", prompt)
            with st.chat_message("assistant"):
                parts = []

                def shown():  # 원문은 parts에 모으고, 화면에는 마크다운 문자를 처리해 보여 준다
                    for text in chat.stream_reply(chat.make_client(api_key), system_prompt, history + [question]):
                        parts.append(text)
                        yield chat.escape_md(text)

                try:
                    st.write_stream(shown())
                except chat.HANDLED_ERRORS as e:  # 실패한 질문은 대화 기록에 남기지 않는다
                    st.error(chat.error_message(e))
                else:
                    history.extend([question, {"role": "assistant", "content": "".join(parts)}])
    st.button("대화 지우기", on_click=_clear_history, disabled=not history)
