from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> None:
    """python-dotenv가 있으면 사용하고, 없어도 .env를 안전하게 로드합니다."""
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path)
        return
    except Exception:
        pass

    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv_file(PROJECT_ROOT / ".env")
DATA_DIR = PROJECT_ROOT / "data"
HISTORY_DIR = DATA_DIR / "history"
DOCS_DIR = PROJECT_ROOT / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"
DOCS_CHARTS_DIR = DOCS_DIR / "charts"
VAULT_DIR = PROJECT_ROOT / "vault" / "지표노트"

INVESTOR_CSV = DATA_DIR / "kospi_investor_daily.csv"
CALENDAR_JSON = DATA_DIR / "economic_calendar.json"

KST = ZoneInfo("Asia/Seoul")
LOOKBACK_DAYS = 548  # 최근 1년 반 (약 18개월)
CHART_TAIL_DAYS = 120  # 캔들/영역 차트 표시 거래일 수

# 키움 REST API 설정 (환경변수/GitHub Secrets 주입)
KIWOOM_APP_KEY = os.getenv("KIWOOM_APP_KEY", "").strip()
KIWOOM_SECRET_KEY = os.getenv("KIWOOM_SECRET_KEY", "").strip()
KIWOOM_BASE_URL = os.getenv("KIWOOM_BASE_URL", "https://api.kiwoom.com").strip().rstrip("/")
KIWOOM_TOKEN_PATH = "/oauth2/token"
KIWOOM_SECT_PATH = "/api/dostk/sect"

# Gemini AI 경제일정/사전가설 자동 복기 설정 (선택 · 미설정 시 기존 JSON 사용)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

# GitHub Pages 공개 URL (GitHub Actions에서는 GITHUB_REPOSITORY 기반으로 자동 추론 가능)
def resolve_public_base_url() -> str:
    explicit = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    gh_repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if "/" in gh_repo:
        owner, repo = gh_repo.split("/", 1)
        return f"https://{owner}.github.io/{repo}"
    return ""


OBSIDIAN_VAULT_PATH = os.getenv("OBSIDIAN_VAULT_PATH", "").strip()


@dataclass(frozen=True)
class IndicatorSpec:
    id: str
    symbol: str
    fallback_symbols: tuple[str, ...]
    name: str
    group: str  # "kr" | "us" | "macro" | "sentiment"
    group_label: str
    chart_basename: str
    show_volume: bool
    ma_pair: tuple[int, int] | None
    chart_mode: str  # "candle" | "area"
    unit: str = ""
    ref_lines: tuple[tuple[float, str, str], ...] = ()  # (value, label, hex_color)


INDICATORS: tuple[IndicatorSpec, ...] = (
    IndicatorSpec(
        id="kospi",
        symbol="KS11",
        fallback_symbols=("^KS11",),
        name="코스피",
        group="kr",
        group_label="국내 지수",
        chart_basename="kospi_chart.png",
        show_volume=False,
        ma_pair=(20, 60),
        chart_mode="candle",
        unit="pt",
    ),
    IndicatorSpec(
        id="kosdaq",
        symbol="KQ11",
        fallback_symbols=("^KQ11",),
        name="코스닥",
        group="kr",
        group_label="국내 지수",
        chart_basename="kosdaq_chart.png",
        show_volume=False,
        ma_pair=(20, 60),
        chart_mode="candle",
        unit="pt",
    ),
    IndicatorSpec(
        id="nasdaq",
        symbol="IXIC",
        fallback_symbols=("^IXIC",),
        name="나스닥",
        group="us",
        group_label="미국 지수",
        chart_basename="nasdaq_chart.png",
        show_volume=False,
        ma_pair=(50, 100),
        chart_mode="candle",
        unit="pt",
    ),
    IndicatorSpec(
        id="sp500",
        symbol="US500",
        fallback_symbols=("^GSPC", "S&P500"),
        name="S&P 500",
        group="us",
        group_label="미국 지수",
        chart_basename="sp500_chart.png",
        show_volume=False,
        ma_pair=(50, 100),
        chart_mode="candle",
        unit="pt",
    ),
    IndicatorSpec(
        id="russell2000",
        symbol="RUT",
        fallback_symbols=("^RUT",),
        name="러셀2000",
        group="us",
        group_label="미국 지수",
        chart_basename="russell2000_chart.png",
        show_volume=False,
        ma_pair=(50, 100),
        chart_mode="candle",
        unit="pt",
    ),
    IndicatorSpec(
        id="usdkrw",
        symbol="USD/KRW",
        fallback_symbols=("KRW=X",),
        name="원달러환율",
        group="macro",
        group_label="환율·금리·원자재",
        chart_basename="usdkrw_chart.png",
        show_volume=True,
        ma_pair=None,
        chart_mode="candle",
        unit="원",
    ),
    IndicatorSpec(
        id="us10yt",
        symbol="US10YT",
        fallback_symbols=("DGS10", "^TNX"),
        name="미국10년물국채금리",
        group="macro",
        group_label="환율·금리·원자재",
        chart_basename="us10yt_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="%",
    ),
    IndicatorSpec(
        id="wti",
        symbol="CL=F",
        fallback_symbols=("WTI",),
        name="WTI 원유",
        group="macro",
        group_label="환율·금리·원자재",
        chart_basename="wti_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="USD",
    ),
    IndicatorSpec(
        id="fear_greed",
        symbol="CNN_FG",
        fallback_symbols=(),
        name="공포탐욕지수 (CNN)",
        group="sentiment",
        group_label="공포탐욕 · 변동성(VIX)",
        chart_basename="fear_greed_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="점",
        ref_lines=((25.0, "공포(25)", "#ff5252"), (75.0, "탐욕(75)", "#66bb6a")),
    ),
    IndicatorSpec(
        id="vkospi",
        symbol="^VKOSPI",
        fallback_symbols=("KOSPI_HV20",),
        name="코스피 변동성 (VKOSPI)",
        group="sentiment",
        group_label="공포탐욕 · 변동성(VIX)",
        chart_basename="vkospi_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="pt",
        ref_lines=((20.0, "경계(20)", "#ffb74d"), (30.0, "공포(30)", "#ff5252")),
    ),
    IndicatorSpec(
        id="vix",
        symbol="^VIX",
        fallback_symbols=("VIX",),
        name="S&P 500 변동성 (VIX)",
        group="sentiment",
        group_label="공포탐욕 · 변동성(VIX)",
        chart_basename="vix_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="pt",
        ref_lines=((20.0, "경계(20)", "#ffb74d"), (30.0, "공포(30)", "#ff5252")),
    ),
    IndicatorSpec(
        id="vxn",
        symbol="^VXN",
        fallback_symbols=("VXN",),
        name="나스닥100 변동성 (VXN)",
        group="sentiment",
        group_label="공포탐욕 · 변동성(VIX)",
        chart_basename="vxn_chart.png",
        show_volume=False,
        ma_pair=None,
        chart_mode="area",
        unit="pt",
        ref_lines=((25.0, "경계(25)", "#ffb74d"), (35.0, "공포(35)", "#ff5252")),
    ),
)
