"""프로젝트 설정값 모음. 값을 바꿀 때는 이 파일만 수정한다."""
from pathlib import Path

# --- 경로 ---
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "etf.db"

# --- 데이터 소스 ---
ETF_TICKER = "453850.KS"  # ACE 미국30년국채액티브(H) (yfinance 티커)
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRED_FX_SERIES = "DEXKOUS"  # 원/달러 환율
FRED_UST30_SERIES = "DGS30"  # 미국 30년물 국채금리(%)
FX_YF_TICKER = "KRW=X"  # FRED 갱신 지연 구간을 채우는 보조 소스
UST30_YF_TICKER = "^TYX"
REQUEST_TIMEOUT = 30  # 초

# --- 수집 시작일: ACE 미국30년국채액티브(H) 상장일 (모든 데이터를 이 날짜부터 보관) ---
DATA_START_DATE = "2023-03-14"

# --- 증분 수집 ---
REFETCH_DAYS = 7  # 마지막 저장일 기준 이만큼 앞에서부터 다시 받아 정정 데이터를 반영

# --- 챗봇 (Claude API) ---
ENV_PATH = BASE_DIR / ".env.local"  # ANTHROPIC_API_KEY를 넣는 파일 (git에 올리지 않음)
CHAT_MODEL = "claude-haiku-5-5"
CHAT_EFFORT = "low"  # 모델이 생각하는 양 (low가 가장 빠르고 저렴)
CHAT_MAX_TOKENS = 8000  # 답변 1회의 상한 (모델의 사고 토큰 포함)
CHAT_HISTORY_LIMIT = 20  # API에 보내는 최근 대화 메시지 수 (비용 제한)
