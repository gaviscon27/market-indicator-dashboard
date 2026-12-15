from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import FinanceDataReader as fdr
import numpy as np
import pandas as pd
import requests

from src.config import CHART_TAIL_DAYS, IndicatorSpec, LOOKBACK_DAYS

CNN_FEAR_GREED_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Referer": "https://edition.cnn.com/",
    "Accept": "application/json, text/plain, */*",
}


def fetch_cnn_fear_greed_df(end_dt: datetime) -> tuple[pd.DataFrame | None, str]:
    """CNN 공식 공포탐욕지수(Fear & Greed Index, 0~100) 일별 시계열을 조회합니다."""
    try:
        resp = requests.get(CNN_FEAR_GREED_URL, headers=BROWSER_HEADERS, timeout=15)
        if resp.status_code != 200:
            return None, "CNN_FG"
        payload = resp.json()
        hist = payload.get("fear_and_greed_historical", {}).get("data", [])
        rows = []
        for item in hist:
            x_ms = item.get("x")
            y_val = item.get("y")
            if x_ms is None or y_val is None:
                continue
            dt = pd.to_datetime(x_ms, unit="ms").normalize()
            rows.append((dt, float(y_val)))

        fg_now = payload.get("fear_and_greed", {})
        if fg_now.get("score") is not None and fg_now.get("timestamp"):
            now_dt = pd.to_datetime(fg_now["timestamp"]).tz_localize(None).normalize()
            rows.append((now_dt, float(fg_now["score"])))

        if len(rows) < 5:
            return None, "CNN_FG"

        df = pd.DataFrame(rows, columns=["Date", "Close"]).set_index("Date")
        df = df[~df.index.duplicated(keep="last")].sort_index()
        df = df[df.index <= pd.Timestamp(end_dt.date())]
        if len(df) < 5:
            return None, "CNN_FG"
        df["Open"] = df["Close"]
        df["High"] = df["Close"]
        df["Low"] = df["Close"]
        df["Volume"] = 0.0
        return df, "CNN F&G"
    except Exception:
        return None, "CNN_FG"


def fetch_kospi_hv20_df(end_dt: datetime, lookback_days: int = LOOKBACK_DAYS) -> tuple[pd.DataFrame | None, str]:
    """공식 VKOSPI 미제공 시 코스피(KS11) 20일 연환산 실현변동성(HV20, VKOSPI 대체)을 산출합니다."""
    try:
        start_date = (end_dt - timedelta(days=lookback_days + 45)).strftime("%Y-%m-%d")
        end_date = end_dt.strftime("%Y-%m-%d")
        ks = fdr.DataReader("KS11", start_date, end_date)
        if ks is None or ks.empty or "Close" not in ks.columns:
            return None, "KOSPI_HV20"
        ks = ks.dropna(subset=["Close"]).sort_index()
        log_ret = np.log(ks["Close"] / ks["Close"].shift(1))
        hv20 = (log_ret.rolling(window=20).std() * np.sqrt(252) * 100.0).dropna()
        if len(hv20) < 5:
            return None, "KOSPI_HV20"
        cutoff = pd.Timestamp((end_dt - timedelta(days=lookback_days)).date())
        hv20 = hv20[hv20.index >= cutoff]
        df = pd.DataFrame({"Close": hv20})
        df["Open"] = df["Close"]
        df["High"] = df["Close"]
        df["Low"] = df["Close"]
        df["Volume"] = 0.0
        return df, "KOSPI HV20(대체)"
    except Exception:
        return None, "KOSPI_HV20"


def classify_sentiment_badge(indicator_id: str, value: float) -> str | None:
    """공포탐욕지수 및 VIX/VXN/VKOSPI 수치의 직관적인 구간 라벨을 반환합니다."""
    if indicator_id == "fear_greed":
        if value < 25:
            return "극단적 공포"
        if value < 45:
            return "공포"
        if value <= 55:
            return "중립"
        if value <= 75:
            return "탐욕"
        return "극단적 탐욕"
    if indicator_id in ("vix", "vkospi"):
        if value < 15:
            return "안정 구간"
        if value < 20:
            return "보통 구간"
        if value < 30:
            return "경계 구간"
        return "공포·고변동"
    if indicator_id == "vxn":
        if value < 20:
            return "안정 구간"
        if value < 25:
            return "보통 구간"
        if value < 35:
            return "경계 구간"
        return "공포·고변동"
    return None


def fetch_indicator_df(
    spec: IndicatorSpec,
    end_dt: datetime,
    lookback_days: int = LOOKBACK_DAYS,
) -> tuple[pd.DataFrame | None, str]:
    """지정 심볼과 대체 심볼을 순차 조회하여 최근 1년 반(548일) 데이터를 반환합니다."""
    if spec.symbol == "CNN_FG":
        return fetch_cnn_fear_greed_df(end_dt)

    start_date = (end_dt - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    end_date = end_dt.strftime("%Y-%m-%d")
    candidates = (spec.symbol, *spec.fallback_symbols)

    last_sym = spec.symbol
    for cand in candidates:
        last_sym = cand
        if cand == "KOSPI_HV20":
            return fetch_kospi_hv20_df(end_dt, lookback_days=lookback_days)
        try:
            df = fdr.DataReader(cand, start_date, end_date)
            if df is not None and not df.empty and "Close" in df.columns:
                cleaned = df.dropna(subset=["Close"]).copy()
                cleaned = cleaned[~cleaned.index.duplicated(keep="last")].sort_index()
                if len(cleaned) >= 5:
                    # Yahoo ^TNX는 금리*10(예: 42.5 -> 4.25%)으로 내려오는 경우 보정
                    if cand == "^TNX" and float(cleaned["Close"].median()) > 20.0:
                        for col in ("Open", "High", "Low", "Close"):
                            if col in cleaned.columns:
                                cleaned[col] = cleaned[col] / 10.0
                    return cleaned, cand
        except Exception:
            continue
    return None, last_sym


def analyze_indicator_df(
    spec: IndicatorSpec,
    df: pd.DataFrame | None,
    used_symbol: str,
) -> tuple[dict[str, Any], pd.DataFrame | None]:
    """수집된 지표 DataFrame에서 요약 수치, 이평선, 등락률, 웹 인터랙티브용 시계열을 추출합니다."""
    if df is None or len(df) < 5:
        return {
            "id": spec.id,
            "symbol": spec.symbol,
            "used_symbol": used_symbol,
            "name": spec.name,
            "group": spec.group,
            "group_label": spec.group_label,
            "chart_mode": spec.chart_mode,
            "show_volume": spec.show_volume,
            "unit": spec.unit,
            "available": False,
            "as_of": None,
            "close": None,
            "prev_close": None,
            "change": None,
            "change_pct": None,
            "ma_pair": list(spec.ma_pair) if spec.ma_pair else None,
            "ma_values": {},
            "trend_label": None,
            "high_52w": None,
            "low_52w": None,
            "from_high_52w_pct": None,
            "summary_markdown": f"- **{spec.name}** (`{spec.symbol}`): 데이터 없음 또는 부족",
            "chart_image": None,
            "series": [],
        }, None

    work = df.copy()
    last_close = float(work["Close"].iloc[-1])
    prev_close = float(work["Close"].iloc[-2]) if len(work) >= 2 else last_close
    change = last_close - prev_close
    change_pct = (change / prev_close * 100.0) if prev_close != 0 else 0.0
    as_of = work.index[-1].strftime("%Y-%m-%d")

    # 52주(약 252거래일) 고저점 대비
    tail_1y = work.tail(252)
    high_52w = float(tail_1y["High"].max()) if "High" in tail_1y.columns else float(tail_1y["Close"].max())
    low_52w = float(tail_1y["Low"].min()) if "Low" in tail_1y.columns else float(tail_1y["Close"].min())
    from_high_pct = ((last_close - high_52w) / high_52w * 100.0) if high_52w > 0 else 0.0

    ma_values: dict[str, float | None] = {}
    trend_label: str | None = None

    if spec.ma_pair is not None:
        short_w, long_w = spec.ma_pair
        parts = [f"종가 `{last_close:,.2f}`"]

        if len(work) >= short_w:
            col_short = f"MA{short_w}"
            work[col_short] = work["Close"].rolling(window=short_w).mean()
            last_short = float(work[col_short].iloc[-1])
            ma_values[str(short_w)] = round(last_short, 2)
            parts.append(f"{short_w}일선 `{last_short:,.2f}`")
        else:
            ma_values[str(short_w)] = None
            parts.append(f"{short_w}일선 `-`")

        if len(work) >= long_w:
            col_long = f"MA{long_w}"
            work[col_long] = work["Close"].rolling(window=long_w).mean()
            last_long = float(work[col_long].iloc[-1])
            ma_values[str(long_w)] = round(last_long, 2)
            parts.append(f"{long_w}일선 `{last_long:,.2f}`")
        else:
            ma_values[str(long_w)] = None
            parts.append(f"{long_w}일선 `-`")

        s_val = ma_values.get(str(short_w))
        l_val = ma_values.get(str(long_w))
        if s_val is not None and l_val is not None:
            if last_close >= s_val >= l_val:
                trend_label = "정배열 상단"
            elif s_val >= l_val:
                trend_label = "이평 정배열"
            elif last_close <= s_val <= l_val:
                trend_label = "역배열 하단"
            else:
                trend_label = "이평 역배열"

        summary_md = f"- **{spec.name}**: " + " | ".join(parts)
    else:
        sentiment_badge = classify_sentiment_badge(spec.id, last_close)
        if sentiment_badge:
            trend_label = sentiment_badge
            suffix = f" *(전일대비 `{change:+.2f}` · {sentiment_badge})*"
            if spec.id == "vkospi" and "HV20" in used_symbol:
                summary_md = f"- **{spec.name}** (`{used_symbol}`): `{last_close:,.2f}`{suffix}"
            else:
                summary_md = f"- **{spec.name}**: `{last_close:,.2f}`{suffix}"
        else:
            summary_md = f"- **{spec.name}**: `{last_close:,.2f}`"

    # 인터랙티브 웹 차트용 최근 120거래일 직렬화
    plot_df = work.tail(CHART_TAIL_DAYS).copy()
    series = []
    short_col = f"MA{spec.ma_pair[0]}" if spec.ma_pair else None
    long_col = f"MA{spec.ma_pair[1]}" if spec.ma_pair else None

    for idx, row in plot_df.iterrows():
        c_val = float(row["Close"])
        o_val = float(row["Open"]) if "Open" in plot_df.columns and pd.notna(row.get("Open")) else c_val
        h_val = float(row["High"]) if "High" in plot_df.columns and pd.notna(row.get("High")) else max(o_val, c_val)
        l_val = float(row["Low"]) if "Low" in plot_df.columns and pd.notna(row.get("Low")) else min(o_val, c_val)
        v_val = float(row["Volume"]) if "Volume" in plot_df.columns and pd.notna(row.get("Volume")) else 0.0

        item: dict[str, Any] = {
            "date": idx.strftime("%Y-%m-%d"),
            "open": round(o_val, 3),
            "high": round(h_val, 3),
            "low": round(l_val, 3),
            "close": round(c_val, 3),
            "volume": round(v_val, 1),
        }
        if short_col and short_col in plot_df.columns and pd.notna(row.get(short_col)):
            item["ma_short"] = round(float(row[short_col]), 3)
        if long_col and long_col in plot_df.columns and pd.notna(row.get(long_col)):
            item["ma_long"] = round(float(row[long_col]), 3)
        series.append(item)

    record = {
        "id": spec.id,
        "symbol": spec.symbol,
        "used_symbol": used_symbol,
        "name": spec.name,
        "group": spec.group,
        "group_label": spec.group_label,
        "chart_mode": spec.chart_mode,
        "show_volume": spec.show_volume,
        "unit": spec.unit,
        "available": True,
        "as_of": as_of,
        "close": round(last_close, 3),
        "prev_close": round(prev_close, 3),
        "change": round(change, 3),
        "change_pct": round(change_pct, 2),
        "ma_pair": list(spec.ma_pair) if spec.ma_pair else None,
        "ma_values": ma_values,
        "trend_label": trend_label,
        "high_52w": round(high_52w, 3),
        "low_52w": round(low_52w, 3),
        "from_high_52w_pct": round(from_high_pct, 2),
        "ref_lines": [
            {"value": v, "label": lbl, "color": clr}
            for v, lbl, clr in spec.ref_lines
        ],
        "summary_markdown": summary_md,
        "chart_image": None,
        "series": series,
    }
    return record, work
