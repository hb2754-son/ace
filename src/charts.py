"""Plotly 차트 생성."""
import plotly.graph_objects as go

BALANCE_COLOR = "#2563eb"
PRINCIPAL_COLOR = "#8b95a7"


def projection_chart(df):
    """df: simulate_holdings 결과. 평가금액과 납입원금(점선)을 월별로 그린다."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["month"], y=df["balance"], name="평가금액",
                             line=dict(color=BALANCE_COLOR, width=2.5)))
    fig.add_trace(go.Scatter(x=df["month"], y=df["principal"], name="납입원금",
                             line=dict(color=PRINCIPAL_COLOR, width=2, dash="dash")))
    # 아래 슬라이더(rangeslider)의 양쪽 손잡이를 끌어 보고 싶은 기간(개월)을 조절한다
    fig.update_layout(height=470, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                      xaxis=dict(title="월", rangeslider=dict(visible=True, thickness=0.1)),
                      yaxis_title="원", legend=dict(orientation="h", y=1.08))
    return fig
