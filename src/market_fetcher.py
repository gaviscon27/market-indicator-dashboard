from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import FinanceDataReader as fdr
import pandas as pd

from src.config import CHART_TAIL_DAYS, IndicatorSpec, LOOKBACK_DAYS


def fetch_indicator_df(
    spec: IndicatorSpec,
    end_dt: datetime,
    lookback_days: int = LOOKBACK_DAYS,
) -> tuple[pd.DataFrame | None, str]:
    """지정 심볼과 대체 심볼을 순차 조회하여 최근 1년 반(548일) 데이터를 반환합니다."""
    start_date = (end_dt - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    end_date = end_dt.strftime("%Y-%m-%d")
    candidates = (spec.symbol, *spec.fallback_symbols)

    last_sym = spec.symbol
    for cand in candidates:
        last_sym = cand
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
        "summary_markdown": summary_md,
        "chart_image": None,
        "series": series,
    }
    return record, work
