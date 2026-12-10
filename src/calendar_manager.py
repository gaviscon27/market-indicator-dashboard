from __future__ import annotations

import calendar
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from src.config import CALENDAR_JSON

KR_KEYWORDS = ("국장", "코스피", "코스닥", "금통위", "리밸런싱", "만기", "한국은행", "수출입")


def load_calendar_data(path: Path = CALENDAR_JSON) -> dict[str, Any]:
    if not path.exists():
        return {"updated_at": "", "events": [], "past_analyses": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_calendar_data(data: dict[str, Any], path: Path = CALENDAR_JSON) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def infer_category(title: str, explicit: str | None = None) -> str:
    if explicit in ("global", "kr"):
        return explicit
    return "kr" if any(k in title for k in KR_KEYWORDS) else "global"


def shorten_label(title: str, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    mapping = {
        "美 11월 고용보고서": "美고용",
        "FOMC 금리·美 11월 CPI·선옵만기": "FOMC·CPI",
        "지수 정기변경 반영": "리밸런싱",
        "리밸런싱": "리밸런싱",
        "美 11월 PPI": "美PPI",
    }
    if title in mapping:
        return mapping[title]
    return title if len(title) <= 7 else title[:6] + "…"


def add_calendar_event(
    date_str: str,
    title: str,
    short_label: str | None = None,
    category: str | None = None,
    importance: str = "medium",
    note: str = "",
    path: Path = CALENDAR_JSON,
) -> dict[str, Any]:
    data = load_calendar_data(path)
    events = [ev for ev in data.get("events", []) if not (ev.get("date") == date_str and ev.get("title") == title)]
    new_ev = {
        "date": date_str,
        "title": title,
        "short_label": shorten_label(title, short_label),
        "category": infer_category(title, category),
        "importance": importance,
        "note": note,
    }
    events.append(new_ev)
    events.sort(key=lambda x: x["date"])
    data["events"] = events
    data["updated_at"] = datetime.now().strftime("%Y-%m-%d")
    save_calendar_data(data, path)
    return new_ev


def add_past_analysis(
    date_str: str,
    title: str,
    expected: str,
    actual: str,
    impact: str,
    category: str | None = None,
    path: Path = CALENDAR_JSON,
) -> dict[str, Any]:
    data = load_calendar_data(path)
    analyses = [
        item for item in data.get("past_analyses", []) if not (item.get("date") == date_str and item.get("title") == title)
    ]
    new_item = {
        "date": date_str,
        "title": title,
        "category": infer_category(title, category),
        "expected": expected,
        "actual": actual,
        "impact": impact,
    }
    analyses.append(new_item)
    analyses.sort(key=lambda x: x["date"], reverse=True)
    data["past_analyses"] = analyses
    data["updated_at"] = datetime.now().strftime("%Y-%m-%d")
    save_calendar_data(data, path)
    return new_item


def build_month_calendar_payload(ref_dt: datetime, path: Path = CALENDAR_JSON) -> dict[str, Any]:
    """웹 UI 달력 렌더링 및 옵시디언 변환을 위한 월간 경제일정 페이로드를 생성합니다."""
    data = load_calendar_data(path)
    year, month = ref_dt.year, ref_dt.month
    month_prefix = f"{year}-{month:02d}-"
    today_key = ref_dt.strftime("%Y-%m-%d")

    all_events = data.get("events", [])
    month_events = [ev for ev in all_events if str(ev.get("date", "")).startswith(month_prefix)]
    month_events.sort(key=lambda x: x["date"])

    events_by_date: dict[str, list[dict[str, Any]]] = {}
    for ev in month_events:
        d = ev["date"]
        events_by_date.setdefault(d, []).append(
            {
                "date": d,
                "title": ev["title"],
                "short_label": shorten_label(ev["title"], ev.get("short_label")),
                "category": infer_category(ev["title"], ev.get("category")),
                "importance": ev.get("importance", "medium"),
                "note": ev.get("note", ""),
            }
        )

    cal = calendar.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdayscalendar(year, month):
        week_cells = []
        for idx, day_num in enumerate(week):
            if day_num == 0:
                week_cells.append({"day": 0, "date": None, "weekday": idx, "is_today": False, "events": []})
            else:
                date_key = f"{year}-{month:02d}-{day_num:02d}"
                week_cells.append(
                    {
                        "day": day_num,
                        "date": date_key,
                        "weekday": idx,
                        "is_today": date_key == today_key,
                        "events": events_by_date.get(date_key, []),
                    }
                )
        weeks.append(week_cells)

    # 기준일 이하의 지나간 주요 일정 분석
    analyses = [
        item for item in data.get("past_analyses", []) if str(item.get("date", "")) <= today_key
    ]
    analyses.sort(key=lambda x: x.get("date", ""), reverse=True)

    return {
        "year": year,
        "month": month,
        "today": today_key,
        "weeks": weeks,
        "month_events": month_events,
        "past_analyses": analyses,
    }


def build_monthly_calendar_markdown(cal_payload: dict[str, Any]) -> str:
    """옵시디언 노트용 월간 경제일정 HTML 테이블 + 상세 리스트 마크다운을 생성합니다."""
    year = cal_payload["year"]
    month = cal_payload["month"]
    lines = [
        f"#### 📅 {year}년 {month:02d}월 주요 경제일정",
        (
            "<div style='font-size:11px; margin-bottom:6px;'>"
            "<span style='color:#ffd54f; font-weight:700;'>■ 노란색</span>: 미장·글로벌 주요일정 &nbsp;|&nbsp; "
            "<span style='color:#81c784; font-weight:700;'>■ 초록색</span>: 국장·리밸런싱/수급 일정"
            "</div>"
        ),
        "<table style='table-layout:fixed; width:100%;'>",
        "  <thead>",
        "    <tr>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px;'>월</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px;'>화</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px;'>수</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px;'>목</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px;'>금</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px; color:#64b5f6;'>토</th>",
        "      <th style='width:14.28%; text-align:center; padding:6px 2px; color:#ff6b6b;'>일</th>",
        "    </tr>",
        "  </thead>",
        "  <tbody>",
    ]

    for week in cal_payload["weeks"]:
        lines.append("    <tr>")
        for cell in week:
            day_num = cell["day"]
            if day_num == 0:
                lines.append("      <td style='height:48px; vertical-align:top; padding:5px 4px;'></td>")
                continue

            idx = cell["weekday"]
            day_color = "color:#ff6b6b;" if idx == 6 else ("color:#64b5f6;" if idx == 5 else "")
            today_badge = " <span style='font-size:10px;'>(오늘)</span>" if cell["is_today"] else ""
            cell_bg = "background:rgba(79,195,247,0.10);" if cell["is_today"] else ""
            evs = cell["events"]

            if evs:
                ev_divs = []
                for ev in evs:
                    ev_color = "#81c784" if ev["category"] == "kr" else "#ffd54f"
                    ev_divs.append(
                        f"<div style='margin-top:3px; font-size:10px; line-height:1.2; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:{ev_color};' title='{ev['title']}'>• {ev['short_label']}</div>"
                    )
                lines.append(
                    f"      <td style='height:48px; vertical-align:top; padding:5px 4px; overflow:hidden; {cell_bg}'>"
                    f"<div style='font-weight:700; font-size:11.5px; white-space:nowrap; {day_color}'>{day_num}일{today_badge}</div>"
                    f"{''.join(ev_divs)}"
                    "</td>"
                )
            else:
                lines.append(
                    f"      <td style='height:48px; vertical-align:top; padding:5px 4px; {cell_bg}'>"
                    f"<div style='font-size:11.5px; white-space:nowrap; {day_color}'>{day_num}일{today_badge}</div>"
                    "</td>"
                )
        lines.append("    </tr>")

    lines.extend(["  </tbody>", "</table>"])

    month_events = cal_payload.get("month_events", [])
    if month_events:
        lines.append("\n**이번 달 주요 일정 상세**")
        for ev in month_events:
            lines.append(f"- **`{ev['date']}`** — **{ev['title']}**")
    else:
        lines.append("\n- 이번 달 등록된 주요 일정이 없습니다. (`data/economic_calendar.json`에서 추가 가능)")

    return "\n".join(lines)


def build_past_analyses_markdown(cal_payload: dict[str, Any]) -> str:
    analyses = cal_payload.get("past_analyses", [])
    if not analyses:
        return "- 아직 등록된 주요 일정 결과 분석이 없습니다."
    blocks = []
    for item in analyses:
        blocks.append(
            "\n".join(
                [
                    f"- **{item['date']} - {item['title']}:**",
                    f"  - **예상:** {item['expected']}",
                    f"  - **실제:** {item['actual']}",
                    f"  - **결론적인 영향성:** {item['impact']}",
                ]
            )
        )
    return "\n\n".join(blocks)
