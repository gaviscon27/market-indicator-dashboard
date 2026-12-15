from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from unittest.mock import MagicMock, patch

from src.calendar_manager import (
    add_calendar_event,
    add_past_analysis,
    build_month_calendar_payload,
    build_monthly_calendar_markdown,
)
from src.config import INDICATORS
from src.kiwoom_investor import (
    build_investor_payload,
    fetch_naver_kospi_investor_row,
    format_value_label,
    resolve_investor_business_date,
)
from src.market_fetcher import analyze_indicator_df, classify_sentiment_badge
from src.obsidian_builder import (
    MEMO_MARKER,
    build_obsidian_markdown,
    extract_preserved_memo,
    write_obsidian_note_preserving_memo,
)


def test_format_value_label() -> None:
    assert format_value_label(12500) == "+1.2조원" or format_value_label(12500) == "+1.3조원"
    assert format_value_label(-5446) == "-5,446억원"
    assert format_value_label(1007) == "+1,007억원"
    assert format_value_label(0) == "0억원"


def test_weekend_investor_fallback_to_previous_business_day(tmp_path: Path) -> None:
    csv_path = tmp_path / "kospi_investor_daily.csv"
    pd.DataFrame(
        [
            {"date": "2026-12-03", "inds_nm": "종합(KOSPI)", "foreign_net": 1200, "inst_net": -500, "indiv_net": -700, "pension_net": 100},
            {"date": "2026-12-04", "inds_nm": "종합(KOSPI)", "foreign_net": -3500, "inst_net": 2100, "indiv_net": 1400, "pension_net": 200},
        ]
    ).to_csv(csv_path, index=False, encoding="utf-8-sig")

    # 2026-12-06 is Sunday -> should resolve to Friday 2026-12-04
    sunday = datetime(2026, 12, 6, 10, 0)
    ref_dt, date_str, msg = resolve_investor_business_date(sunday, csv_path=csv_path, skip_api=True)
    assert date_str == "2026-12-04"
    assert ref_dt.strftime("%Y-%m-%d") == "2026-12-04"
    assert "2026-12-04" in msg

    payload, df_18m = build_investor_payload(ref_dt, date_str, msg, csv_path=csv_path)
    assert payload["available"] is True
    assert payload["latest"]["foreign"] == -3500.0
    assert payload["cumulative_18m"]["foreign"] == -2300.0
    assert "Kospi주체별 순매수" in payload["summary_markdown"]
    assert len(df_18m) == 2


def test_analyze_indicator_df_with_moving_averages() -> None:
    kospi_spec = INDICATORS[0]
    dates = pd.bdate_range("2026-06-01", periods=80)
    closes = [2500.0 + i * 2.5 for i in range(80)]
    df = pd.DataFrame(
        {
            "Open": [c - 5 for c in closes],
            "High": [c + 10 for c in closes],
            "Low": [c - 10 for c in closes],
            "Close": closes,
            "Volume": [100000] * 80,
        },
        index=dates,
    )

    rec, out_df = analyze_indicator_df(kospi_spec, df, "KS11")
    assert rec["available"] is True
    assert rec["ma_pair"] == [20, 60]
    assert rec["ma_values"]["20"] is not None
    assert rec["ma_values"]["60"] is not None
    assert rec["trend_label"] == "정배열 상단"
    assert "20일선" in rec["summary_markdown"]
    assert "60일선" in rec["summary_markdown"]
    assert out_df is not None and len(rec["series"]) == 80


def test_calendar_and_obsidian_memo_preservation(tmp_path: Path) -> None:
    cal_path = tmp_path / "economic_calendar.json"
    add_calendar_event("2026-12-10", "FOMC 금리·美 11월 CPI", short_label="FOMC·CPI", category="global", path=cal_path)
    add_past_analysis(
        "2026-12-04",
        "11월 고용보고서",
        expected="8.6만명",
        actual="-6,000명",
        impact="금리 하방 압력",
        path=cal_path,
    )

    cal_payload = build_month_calendar_payload(datetime(2026, 12, 10), path=cal_path)
    assert len(cal_payload["month_events"]) == 1
    assert len(cal_payload["past_analyses"]) == 1
    cal_md = build_monthly_calendar_markdown(cal_payload)
    assert "FOMC·CPI" in cal_md

    snapshot = {
        "date": "2026-12-10",
        "investor": {
            "business_date": "2026-12-10",
            "summary_markdown": "- **Kospi주체별 순매수** (`2026-12-10`): 외인 `-5,446억원`",
            "charts": [{"id": "foreign_net", "title": "외인순매수 (주)", "rel_path": "charts/2026-12-10/2026-12-10_foreign_net.png"}],
        },
        "indicators": [
            {
                "name": "코스피",
                "summary_markdown": "- **코스피**: 종가 `2,600.00` | 20일선 `2,550.00` | 60일선 `2,500.00`",
                "chart_image": "charts/2026-12-10/2026-12-10_kospi_chart.png",
            }
        ],
        "calendar": cal_payload,
    }

    # Remote URL mode for mobile Obsidian
    md_remote = build_obsidian_markdown(
        snapshot,
        image_mode="remote",
        public_base_url="https://demo.github.io/market-indicator-dashboard",
    )
    assert "![코스피](https://demo.github.io/market-indicator-dashboard/charts/2026-12-10/2026-12-10_kospi_chart.png)" in md_remote
    assert "Kospi주체별 순매수" in md_remote

    # Write once, add user memo, re-write and verify memo is preserved
    vault_dir = tmp_path / "vault"
    note_file = write_obsidian_note_preserving_memo(snapshot, vault_dir, image_mode="wikilink")
    original = note_file.read_text(encoding="utf-8")
    edited = original + "\n- 오늘 태블릿에서 적은 소중한 투자 메모!\n"
    note_file.write_text(edited, encoding="utf-8")

    # Re-run update on same date
    write_obsidian_note_preserving_memo(snapshot, vault_dir, image_mode="wikilink")
    updated = note_file.read_text(encoding="utf-8")
    assert "오늘 태블릿에서 적은 소중한 투자 메모!" in updated
    assert extract_preserved_memo(updated).startswith(MEMO_MARKER)


def test_naver_public_investor_fallback(tmp_path: Path) -> None:
    csv_path = tmp_path / "kospi_investor_daily.csv"
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "bizdate": "20261211",
        "personalValue": "-3,100",
        "foreignValue": "+4,250",
        "institutionalValue": "-1,150",
    }

    with patch("src.kiwoom_investor.requests.get", return_value=mock_resp):
        row = fetch_naver_kospi_investor_row(max_date=datetime(2026, 12, 11, 17, 0))
        assert row is not None
        assert row["date"] == "2026-12-11"
        assert row["foreign_net"] == 4250
        assert row["inst_net"] == -1150
        assert row["indiv_net"] == -3100

    with (
        patch("src.kiwoom_investor.get_kiwoom_token", return_value=None),
        patch("src.kiwoom_investor.requests.get", return_value=mock_resp),
    ):
        ref_dt, date_str, msg = resolve_investor_business_date(
            datetime(2026, 12, 12, 9, 0),  # Saturday -> previous Friday 12/11
            csv_path=csv_path,
            skip_api=False,
        )
        assert date_str == "2026-12-11"
        assert ref_dt.strftime("%Y-%m-%d") == "2026-12-11"
        assert "네이버 증권" in msg
        saved = pd.read_csv(csv_path, encoding="utf-8-sig")
        assert len(saved) == 1
        assert int(saved.iloc[0]["foreign_net"]) == 4250


def test_sentiment_and_vix_badges() -> None:
    assert classify_sentiment_badge("fear_greed", 23.8) == "극단적 공포"
    assert classify_sentiment_badge("fear_greed", 50.0) == "중립"
    assert classify_sentiment_badge("fear_greed", 82.0) == "극단적 탐욕"
    assert classify_sentiment_badge("vix", 13.5) == "안정 구간"
    assert classify_sentiment_badge("vix", 23.7) == "경계 구간"
    assert classify_sentiment_badge("vkospi", 34.0) == "공포·고변동"
    assert classify_sentiment_badge("vxn", 31.7) == "경계 구간"


