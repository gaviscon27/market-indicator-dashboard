from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

import requests

from src.calendar_manager import infer_category, load_calendar_data, save_calendar_data, shorten_label
from src.config import CALENDAR_JSON, GEMINI_API_KEY, GEMINI_MODEL

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json(text: str) -> Any:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Empty Gemini response")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    m = _JSON_FENCE_RE.search(raw)
    if m:
        return json.loads(m.group(1))
    for opener, closer in (("{", "}"), ("[", "]")):
        s = raw.find(opener)
        e = raw.rfind(closer)
        if s != -1 and e != -1 and e > s:
            try:
                return json.loads(raw[s : e + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Could not parse JSON from Gemini response: {raw[:220]}")


def call_gemini_with_search(
    prompt: str,
    api_key: str = GEMINI_API_KEY,
    model: str = GEMINI_MODEL,
) -> dict[str, Any] | list[Any] | None:
    """Google Search 그라운딩을 켠 Gemini REST API 호출 (추가 SDK 불필요)."""
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.2},
    }
    try:
        resp = requests.post(
            url,
            params={"key": api_key},
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=45,
        )
        if resp.status_code != 200:
            print(f"⚠️ Gemini AI 일정 조회 실패 (HTTP {resp.status_code}): {resp.text[:180]}")
            return None
        body = resp.json()
        parts = (
            body.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [])
        )
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text"))
        return _extract_json(text)
    except Exception as exc:
        print(f"⚠️ Gemini AI 일정 처리 예외: {exc}")
        return None


def _is_event_likely_released(event_date_str: str, category: str, now_kst: datetime) -> bool:
    """KST 기준으로 해당 경제지표가 이미 발표되었을 시점인지 판단합니다."""
    today_str = now_kst.strftime("%Y-%m-%d")
    if event_date_str < today_str:
        return True
    if event_date_str > today_str:
        return False
    # 당일 발표인 경우: 국장 일정은 16:00 KST 이후, 미장 주요 지표(8:30 EST)는 22:40 KST 이후
    if category == "kr":
        return now_kst.hour >= 16
    return (now_kst.hour > 22) or (now_kst.hour == 22 and now_kst.minute >= 40)


def refresh_calendar_with_ai(
    now_kst: datetime,
    path: Path = CALENDAR_JSON,
    api_key: str | None = None,
    model: str | None = None,
) -> bool:
    """
    GEMINI_API_KEY가 설정되어 있으면 다음 3가지를 자동 갱신합니다:
      1) 지나간 주요 경제일정의 실제치·예상치·시장 영향 분석 자동 생성
      2) 발표가 끝난 사용자의 [사전 가설]에 대한 실제 결과·시장 반응·AI 첨삭 자동 기록
      3) 현재 월(또는 월말 5일 이내면 다음 달) 주요 경제일정이 비어 있을 때 자동 보충
    변경이 있으면 True를 반환합니다.
    """
    key = api_key if api_key is not None else GEMINI_API_KEY
    mdl = model or GEMINI_MODEL
    if not key:
        print("ℹ️ GEMINI_API_KEY 미설정 → AI 경제일정/결과 자동 분석 생략 (기존 JSON 사용)")
        return False

    data = load_calendar_data(path)
    changed = False

    # 1. 지나간 주요 일정 결과 자동 분석
    analyzed_keys = {
        (str(a.get("date", "")), str(a.get("title", "")))
        for a in data.get("past_analyses", [])
    }
    analyzed_dates = {str(a.get("date", "")) for a in data.get("past_analyses", [])}

    for ev in data.get("events", []):
        ev_date = str(ev.get("date", ""))
        ev_title = str(ev.get("title", ""))
        ev_cat = infer_category(ev_title, ev.get("category"))
        if ev.get("importance", "medium") == "low":
            continue
        if (ev_date, ev_title) in analyzed_keys or ev_date in analyzed_dates:
            continue
        if not _is_event_likely_released(ev_date, ev_cat, now_kst):
            continue

        prompt = f"""현재 시각은 한국시간 {now_kst.strftime('%Y-%m-%d %H:%M KST')}입니다.
Google 검색을 사용해 경제 일정 `{ev_date} {ev_title}`의 공식 발표 결과를 확인하세요.
만약 아직 공식 발표가 나지 않았다면 `"released": false`로 답하고 절대로 수치를 지어내지 마세요.

반드시 아래 JSON 객체 1개만 출력하세요 (다른 텍스트 금지):
{{
  "released": true 또는 false,
  "expected": "시장 컨센서스/예상치 요약 (한국어, 수치 백틱 강조)",
  "actual": "실제 공식 발표치 요약 (한국어, 수치 굵게 강조)",
  "impact": "금리·환율·미장/국장·외국인 수급 관점의 객관적 영향성 2~3문장 (투자 권유 금지)"
}}"""
        res = call_gemini_with_search(prompt, api_key=key, model=mdl)
        if isinstance(res, dict) and res.get("released") is True and res.get("actual"):
            data.setdefault("past_analyses", []).append(
                {
                    "date": ev_date,
                    "title": ev_title,
                    "category": ev_cat,
                    "expected": str(res.get("expected", "-")).strip(),
                    "actual": str(res.get("actual", "-")).strip(),
                    "impact": str(res.get("impact", "-")).strip(),
                }
            )
            analyzed_dates.add(ev_date)
            changed = True
            print(f"🤖 AI 지나간 일정 분석 자동 추가: {ev_date} {ev_title}")

    # 2. 발표 완료된 [사전 가설] 자동 점검 · 복기
    for hyp in data.get("hypotheses", []):
        if hyp.get("status") == "reviewed":
            continue
        t_date = str(hyp.get("target_date", ""))
        title = str(hyp.get("event_title", ""))
        cat = infer_category(title)
        if not _is_event_likely_released(t_date, cat, now_kst):
            continue

        prompt = f"""현재 시각은 한국시간 {now_kst.strftime('%Y-%m-%d %H:%M KST')}입니다.
투자자가 {hyp.get('written_date')}에 작성한 `{t_date} {title}` 사전 가설을 실제 공식 발표 결과와 대조해 복기해 주세요.
아직 공식 발표가 나지 않았다면 `"released": false`를 반환하고 수치를 추측하지 마세요.

[사용자 사전 가설]
- 예상 상회 시 시나리오: {hyp.get('above_scenario', '')}
- 예상 하회 시 시나리오: {hyp.get('below_scenario', '')}
- 계좌 대응 계획: {hyp.get('account_plan', '')}

반드시 아래 JSON 객체 1개만 출력하세요:
{{
  "released": true 또는 false,
  "actual_result": "예상 대비 실제 공식 발표 수치 (한국어)",
  "market_reaction": "발표 직후 미 국채 10년물·달러·미국/한국 증시 실제 반응 요약",
  "ai_feedback": "사전 가설의 적중/보완 포인트와 다음 지표 때 체크할 핵심 세부항목 3~4문장 (객관적·교육적 톤)"
}}"""
        res = call_gemini_with_search(prompt, api_key=key, model=mdl)
        if isinstance(res, dict) and res.get("released") is True and res.get("actual_result"):
            hyp["actual_result"] = str(res.get("actual_result", "")).strip()
            hyp["market_reaction"] = str(res.get("market_reaction", "")).strip()
            hyp["ai_feedback"] = str(res.get("ai_feedback", "")).strip()
            hyp["status"] = "reviewed"
            hyp["reviewed_at"] = now_kst.strftime("%Y-%m-%d %H:%M KST")
            changed = True
            print(f"🤖 AI 사전 가설 자동 복기 완료: {t_date} {title}")

    # 3. 이번 달(또는 월말이면 다음 달) 주요 경제일정이 부족하면 자동 보충
    target_months = [(now_kst.year, now_kst.month)]
    if now_kst.day >= 25:
        ny = now_kst.year + (1 if now_kst.month == 12 else 0)
        nm = 1 if now_kst.month == 12 else now_kst.month + 1
        target_months.append((ny, nm))

    for y, m in target_months:
        prefix = f"{y}-{m:02d}-"
        existing_in_month = [e for e in data.get("events", []) if str(e.get("date", "")).startswith(prefix)]
        if len(existing_in_month) >= 3:
            continue

        prompt = f"""Google 검색을 사용해 {y}년 {m:02d}월의 핵심 미국·한국 거시경제 일정(FOMC, 미국 CPI, 미국 PPI, 미국 고용보고서, 미국 소매판매/PCE, 한국은행 금통위, 국내 선물옵션 만기일) 4~7건을 정리하세요.
반드시 아래 JSON 배열만 출력하세요:
[
  {{
    "date": "{y}-{m:02d}-DD",
    "title": "예: 美 12월 CPI",
    "short_label": "6자 이내 짧은 표기 (예: 美CPI)",
    "category": "global 또는 kr",
    "importance": "high 또는 medium",
    "note": "한 줄 설명"
  }}
]"""
        res = call_gemini_with_search(prompt, api_key=key, model=mdl)
        if isinstance(res, list) and res:
            existing_dates = {(e.get("date"), e.get("title")) for e in data.get("events", [])}
            added = 0
            for item in res:
                if not isinstance(item, dict):
                    continue
                d = str(item.get("date", "")).strip()
                t = str(item.get("title", "")).strip()
                if not d.startswith(prefix) or not t or (d, t) in existing_dates:
                    continue
                data.setdefault("events", []).append(
                    {
                        "date": d,
                        "title": t,
                        "short_label": shorten_label(t, item.get("short_label")),
                        "category": infer_category(t, item.get("category")),
                        "importance": item.get("importance", "medium"),
                        "note": str(item.get("note", "")).strip(),
                    }
                )
                existing_dates.add((d, t))
                added += 1
            if added:
                changed = True
                print(f"🤖 AI 월간 주요 일정 {added}건 자동 등록 ({y}-{m:02d})")

    if changed:
        data["events"] = sorted(data.get("events", []), key=lambda x: str(x.get("date", "")))
        data["past_analyses"] = sorted(
            data.get("past_analyses", []), key=lambda x: str(x.get("date", "")), reverse=True
        )
        data["updated_at"] = now_kst.strftime("%Y-%m-%d")
        save_calendar_data(data, path)

    return changed
