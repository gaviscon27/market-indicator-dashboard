from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
from matplotlib import font_manager
import matplotlib.pyplot as plt
import mplfinance as mpf
import pandas as pd

from src.config import CHART_TAIL_DAYS, IndicatorSpec, LOOKBACK_DAYS
from src.kiwoom_investor import format_value_label


def configure_korean_font() -> str:
    """Windows / Linux(GitHub Actions) / macOS 환경에서 사용 가능한 한글 폰트를 자동 선택합니다."""
    preferred = [
        "Malgun Gothic",
        "NanumGothic",
        "NanumBarunGothic",
        "Noto Sans CJK KR",
        "Noto Sans KR",
        "AppleGothic",
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = "DejaVu Sans"
    for name in preferred:
        if name in available:
            chosen = name
            break
    plt.rcParams["font.family"] = chosen
    plt.rcParams["axes.unicode_minus"] = False
    return chosen


FONT_FAMILY = configure_korean_font()

MARKET_COLORS = mpf.make_marketcolors(
    up="#ff5252",
    down="#448aff",
    edge="inherit",
    wick="inherit",
    volume="in",
)
DARK_STYLE = mpf.make_mpf_style(
    base_mpf_style="nightclouds",
    marketcolors=MARKET_COLORS,
    gridcolor="#2a2e39",
    facecolor="#131722",
    figcolor="#131722",
    rc={"font.family": FONT_FAMILY},
)


def _style_date_axis(ax: Any, start_dt: datetime, end_dt: datetime) -> None:
    ax.set_xlim(start_dt, end_dt)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
    ax.tick_params(axis="x", rotation=35, labelsize=9, colors="#333333")
    ax.tick_params(axis="y", labelsize=9.5, colors="#333333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle=":", alpha=0.45, color="#999999")


def render_investor_charts(
    df_18m: pd.DataFrame,
    inv_ref_dt: datetime,
    inv_date_str: str,
    out_dir: Path,
) -> list[dict[str, str]]:
    """'외인순매수 (주)' 및 '주체별 순매수 (주)' 차트 2장을 생성합니다."""
    if df_18m is None or df_18m.empty:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    ref_naive = inv_ref_dt.replace(tzinfo=None)
    start_18m = ref_naive - timedelta(days=LOOKBACK_DAYS)
    created: list[dict[str, str]] = []

    # 1) 외인순매수 (주)
    f_name = f"{inv_date_str}_foreign_net.png"
    f_path = out_dir / f_name

    weekly_f = (
        df_18m.set_index("date")[["foreign_net"]]
        .resample("W-FRI")
        .sum(min_count=1)
        .dropna(subset=["foreign_net"])
    )
    weekly_f["cum_foreign"] = weekly_f["foreign_net"].cumsum()
    weekly_f["ma4"] = weekly_f["cum_foreign"].rolling(window=4, min_periods=1).mean()

    latest_cum = float(df_18m["foreign_net"].sum())
    today_val = float(df_18m["foreign_net"].iloc[-1])
    prev_val = float(df_18m["foreign_net"].iloc[-2]) if len(df_18m) >= 2 else 0.0

    fig, ax = plt.subplots(figsize=(10.5, 5.2), facecolor="white")
    ax.set_facecolor("white")
    ax.plot(
        weekly_f.index,
        weekly_f["cum_foreign"],
        color="#d32f2f",
        marker="s",
        markersize=3.5 if len(weekly_f) > 5 else 5.0,
        linewidth=1.6,
        alpha=0.92,
        label="외국인순매수누적",
    )
    ax.plot(weekly_f.index, weekly_f["ma4"], color="#0d47a1", linewidth=2.0, label="4w ma")
    ax.axhline(0, color="#888888", linewidth=0.9, linestyle="--")
    ax.set_title("외인순매수 (주)", fontsize=15, fontweight="bold", pad=14, color="#111111")
    ax.legend(loc="center left", frameon=False, fontsize=10)
    _style_date_axis(ax, start_18m, ref_naive)

    box1 = (
        f"누적 / {format_value_label(latest_cum)}\n\n"
        f"오늘 / {format_value_label(today_val)}\n"
        f"전일 / {format_value_label(prev_val)}"
    )
    fig.text(
        0.77,
        0.24,
        box1,
        fontsize=10,
        color="#1b365d",
        bbox=dict(boxstyle="square,pad=0.65", facecolor="white", edgecolor="#5c7cfa", linewidth=1.1),
    )
    fig.subplots_adjust(left=0.09, right=0.75, top=0.90, bottom=0.17)
    fig.savefig(f_path, dpi=160, facecolor="white")
    plt.close(fig)
    created.append(
        {
            "id": "foreign_net",
            "title": "외인순매수 (주)",
            "filename": f_name,
        }
    )

    # 2) 주체별 순매수 (주)
    a_name = f"{inv_date_str}_investor_all.png"
    a_path = out_dir / a_name

    weekly_a = (
        df_18m.set_index("date")[["indiv_net", "inst_net", "foreign_net", "pension_net"]]
        .resample("W-FRI")
        .sum(min_count=1)
        .dropna(how="all")
        .fillna(0.0)
        .cumsum()
    )

    fig, ax = plt.subplots(figsize=(10.5, 5.2), facecolor="white")
    ax.set_facecolor("white")
    m_all = "o" if len(weekly_a) <= 3 else None
    ax.plot(
        weekly_a.index,
        weekly_a["pension_net"],
        color="#455a64",
        linewidth=1.4,
        marker=m_all,
        markersize=4,
        label="연기금순매수누적",
    )
    ax.plot(
        weekly_a.index,
        weekly_a["foreign_net"],
        color="#d32f2f",
        linewidth=1.7,
        marker=m_all,
        markersize=4,
        label="외국인순매수누적",
    )
    ax.plot(
        weekly_a.index,
        weekly_a["inst_net"],
        color="#0d47a1",
        linewidth=1.7,
        marker=m_all,
        markersize=4,
        label="기관순매수누적",
    )
    ax.plot(
        weekly_a.index,
        weekly_a["indiv_net"],
        color="#64dd17",
        linewidth=1.7,
        marker=m_all,
        markersize=4,
        label="개인순매수누적",
    )
    ax.axhline(0, color="#888888", linewidth=0.9, linestyle="--")
    ax.set_title("주체별 순매수 (주)", fontsize=15, fontweight="bold", pad=14, color="#111111")
    ax.legend(loc="upper center", ncol=2, frameon=False, fontsize=9.8)
    _style_date_axis(ax, start_18m, ref_naive)

    indiv_cum = float(df_18m["indiv_net"].sum())
    inst_cum = float(df_18m["inst_net"].sum())
    foreign_cum = float(df_18m["foreign_net"].sum())
    indiv_today = float(df_18m["indiv_net"].iloc[-1])
    inst_today = float(df_18m["inst_net"].iloc[-1])

    box2 = (
        f"개인 / {format_value_label(indiv_cum)} ({format_value_label(indiv_today)})\n\n"
        f"기관 / {format_value_label(inst_cum)} ({format_value_label(inst_today)})\n\n"
        f"외국인 / {format_value_label(foreign_cum)}"
    )
    fig.text(
        0.77,
        0.24,
        box2,
        fontsize=9.5,
        color="#1b365d",
        bbox=dict(boxstyle="square,pad=0.65", facecolor="white", edgecolor="#5c7cfa", linewidth=1.1),
    )
    fig.subplots_adjust(left=0.09, right=0.75, top=0.90, bottom=0.17)
    fig.savefig(a_path, dpi=160, facecolor="white")
    plt.close(fig)
    created.append(
        {
            "id": "investor_all",
            "title": "주체별 순매수 (주)",
            "filename": a_name,
        }
    )

    return created


def render_indicator_chart(
    spec: IndicatorSpec,
    df: pd.DataFrame | None,
    used_symbol: str,
    note_date_str: str,
    out_dir: Path,
) -> str | None:
    """개별 지표의 다크 테마 캔들/영역 차트 PNG를 생성하고 파일명을 반환합니다."""
    if df is None or len(df) < 5:
        return None

    out_dir.mkdir(parents=True, exist_ok=True)
    plot_df = df.tail(CHART_TAIL_DAYS).copy()
    dated_filename = f"{note_date_str}_{spec.chart_basename}"
    chart_path = out_dir / dated_filename

    has_volume_data = "Volume" in plot_df.columns and float(plot_df["Volume"].fillna(0).sum()) > 0
    use_volume = bool(spec.show_volume and has_volume_data)

    add_plots = []
    if spec.ma_pair is not None:
        short_w, long_w = spec.ma_pair
        for col_name, line_color in ((f"MA{short_w}", "#ffb74d"), (f"MA{long_w}", "#66bb6a")):
            if col_name in plot_df.columns and not plot_df[col_name].isna().all():
                add_plots.append(mpf.make_addplot(plot_df[col_name], color=line_color, width=1.4))

    has_ohlc = all(col in plot_df.columns for col in ("Open", "High", "Low", "Close"))
    chart_type = "line" if spec.chart_mode == "area" else ("candle" if has_ohlc else "line")

    plot_kwargs: dict[str, Any] = dict(
        type=chart_type,
        style=DARK_STYLE,
        volume=use_volume,
        figsize=(9.5, 5.0),
        datetime_format="%m/%d",
        xrotation=0,
        returnfig=True,
    )
    if chart_type == "line":
        plot_kwargs["linecolor"] = "#4fc3f7"
    if add_plots:
        plot_kwargs["addplot"] = add_plots

    fig, axes = mpf.plot(plot_df, **plot_kwargs)

    if spec.chart_mode == "area":
        y_bottom, y_top = axes[0].get_ylim()
        if spec.id == "fear_greed":
            y_bottom = min(0.0, y_bottom)
            y_top = max(100.0, y_top)
        elif spec.ref_lines:
            ref_vals = [v for v, _, _ in spec.ref_lines]
            y_bottom = min(y_bottom, min(ref_vals) * 0.85)
            y_top = max(y_top, max(ref_vals) * 1.12)
        axes[0].fill_between(
            range(len(plot_df)),
            plot_df["Close"].values,
            y_bottom,
            color="#4fc3f7",
            alpha=0.18,
        )
        for ref_val, ref_label, ref_color in spec.ref_lines:
            axes[0].axhline(ref_val, color=ref_color, linestyle="--", linewidth=1.1, alpha=0.85)
            axes[0].text(
                1,
                ref_val + (y_top - y_bottom) * 0.018,
                ref_label,
                color=ref_color,
                fontsize=8.8,
                fontweight="bold",
            )
        axes[0].set_ylim(y_bottom, y_top)

    if spec.ma_pair is not None:
        short_w, long_w = spec.ma_pair
        title_text = f"{spec.name} ({used_symbol})  |  {short_w}일선(주황) · {long_w}일선(초록)"
    else:
        title_text = f"{spec.name} ({used_symbol})"

    axes[0].set_title(
        title_text,
        fontsize=12.5,
        fontweight="bold",
        color="#e6edf3",
        loc="left",
        pad=12,
    )

    fig.savefig(
        chart_path,
        dpi=160,
        bbox_inches="tight",
        facecolor=fig.get_facecolor(),
    )
    plt.close(fig)
    return dated_filename
