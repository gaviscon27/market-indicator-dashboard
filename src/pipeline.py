from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from src.calendar_manager import (
    add_calendar_event,
    add_past_analysis,
    build_month_calendar_payload,
)
from src.chart_renderer import render_indicator_chart, render_investor_charts
from src.config import (
    DOCS_CHARTS_DIR,
    DOCS_DATA_DIR,
    HISTORY_DIR,
    INDICATORS,
    KST,
    OBSIDIAN_VAULT_PATH,
    VAULT_DIR,
    resolve_public_base_url,
)
from src.kiwoom_investor import build_investor_payload, resolve_investor_business_date
from src.market_fetcher import analyze_indicator_df, fetch_indicator_df
from src.obsidian_builder import write_obsidian_note_preserving_memo


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rebuild_manifest() -> dict[str, Any]:
    """docs/data/*.json 파일들을 스캔해 웹 대시보드용 manifest.json을 갱신합니다."""
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    dates = sorted(
        (p.stem for p in DOCS_DATA_DIR.glob("????-??-??.json")),
        reverse=True,
    )
    latest_summary: dict[str, Any] = {}
    if dates:
        latest_doc = json.loads((DOCS_DATA_DIR / f"{dates[0]}.json").read_text(encoding="utf-8"))
        latest_summary = {
            "date": dates[0],
            "updated_at": latest_doc.get("updated_at"),
            "investor_business_date": latest_doc.get("investor", {}).get("business_date"),
        }

    manifest = {
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "dates": dates,
        "latest": dates[0] if dates else None,
        "latest_summary": latest_summary,
        "public_base_url": resolve_public_base_url(),
    }
    write_json(DOCS_DATA_DIR / "manifest.json", manifest)
    return manifest


def run_daily_pipeline(
    target_date: str | None = None,
    skip_kiwoom: bool = False,
    sync_obsidian: bool = False,
    obsidian_path: str | None = None,
) -> dict[str, Any]:
    now_kst = datetime.now(KST)
    if target_date:
        ref_dt = datetime.strptime(target_date, "%Y-%m-%d").replace(tzinfo=KST)
    else:
        ref_dt = now_kst

    note_date_str = ref_dt.strftime("%Y-%m-%d")
    day_chart_dir = DOCS_CHARTS_DIR / note_date_str
    day_chart_dir.mkdir(parents=True, exist_ok=True)

    print(f"📊 [{note_date_str}] 시장 지표 · 코스피 수급 파이프라인 시작")

    # 1. 코스피 주체별 수급 조회 (주말·공휴일 직전 영업일 자동 반영) & 차트 2종 생성
    inv_ref_dt, inv_date_str, inv_status = resolve_investor_business_date(
        ref_dt,
        skip_api=skip_kiwoom,
    )
    print(f"ℹ️ 코스피 수급: {inv_status}")
    investor_payload, df_18m = build_investor_payload(inv_ref_dt, inv_date_str, inv_status)
    investor_charts = render_investor_charts(df_18m, inv_ref_dt, inv_date_str, day_chart_dir)
    for ch in investor_charts:
        ch["rel_path"] = f"charts/{note_date_str}/{ch['filename']}"
    investor_payload["charts"] = investor_charts

    # 2. 8개 시장 지표 수집·분석 & 차트 생성
    indicator_records: list[dict[str, Any]] = []
    for spec in INDICATORS:
        df, used_sym = fetch_indicator_df(spec, ref_dt.replace(tzinfo=None))
        record, analyzed_df = analyze_indicator_df(spec, df, used_sym)
        chart_fname = render_indicator_chart(
            spec,
            analyzed_df,
            used_sym,
            note_date_str,
            day_chart_dir,
        )
        if chart_fname:
            record["chart_image"] = f"charts/{note_date_str}/{chart_fname}"
            print(f"  ✅ {spec.name} ({used_sym}): {record['close']} ({record['change_pct']:+.2f}%)")
        else:
            print(f"  ⚠️ {spec.name} ({used_sym}): 데이터 조회 실패")
        indicator_records.append(record)

    # 3. 월간 주요 경제일정 & 지나간 일정 결과 분석
    calendar_payload = build_month_calendar_payload(ref_dt.replace(tzinfo=None))

    snapshot = {
        "date": note_date_str,
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "lookback_days": 548,
        "investor": investor_payload,
        "indicators": indicator_records,
        "calendar": calendar_payload,
    }

    # 4. 원본 히스토리 & GitHub Pages 웹 데이터 저장
    write_json(HISTORY_DIR / f"{note_date_str}.json", snapshot)
    write_json(DOCS_DATA_DIR / f"{note_date_str}.json", snapshot)
    rebuild_manifest()

    # 5. 저장소 내 vault/지표노트/ 옵시디언 노트 생성 (Git 동기화용 — 원격 이미지 URL 우선)
    public_url = resolve_public_base_url()
    vault_note = write_obsidian_note_preserving_memo(
        snapshot,
        target_dir=VAULT_DIR,
        image_mode="remote" if public_url else "wikilink",
        public_base_url=public_url,
    )
    print(f"📝 저장소 옵시디언 노트 갱신: {vault_note}")

    # 6. (선택) 로컬 PC 옵시디언 볼트 직접 동기화 (--sync-obsidian)
    local_vault = obsidian_path or OBSIDIAN_VAULT_PATH
    if sync_obsidian and local_vault:
        local_note = write_obsidian_note_preserving_memo(
            snapshot,
            target_dir=Path(local_vault),
            image_mode="wikilink",
            copy_charts_from=day_chart_dir,
        )
        print(f"🟣 로컬 옵시디언 볼트 동기화 완료: {local_note}")

    print(f"🎉 [{note_date_str}] 대시보드 데이터 & 차트 생성 완료!")
    return snapshot


def rebuild_web_from_history(target_date: str | None = None) -> None:
    """저장된 data/history/*.json에 최신 경제일정을 반영해 웹 JSON과 vault 노트를 재생성합니다."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    files = (
        [HISTORY_DIR / f"{target_date}.json"]
        if target_date
        else sorted(HISTORY_DIR.glob("????-??-??.json"))
    )
    public_url = resolve_public_base_url()
    for fpath in files:
        if not fpath.exists():
            continue
        snap = json.loads(fpath.read_text(encoding="utf-8"))
        dt = datetime.strptime(snap["date"], "%Y-%m-%d")
        snap["calendar"] = build_month_calendar_payload(dt)
        write_json(fpath, snap)
        write_json(DOCS_DATA_DIR / f"{snap['date']}.json", snap)
        write_obsidian_note_preserving_memo(
            snap,
            target_dir=VAULT_DIR,
            image_mode="remote" if public_url else "wikilink",
            public_base_url=public_url,
        )
    rebuild_manifest()
    print("✅ 히스토리 기반 웹 데이터 및 옵시디언 노트 재생성 완료")


def main() -> None:
    parser = argparse.ArgumentParser(description="시장 지표 · 코스피 수급 대시보드 파이프라인")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="지표·수급 수집, 차트 생성, 웹 JSON 및 옵시디언 노트 갱신")
    p_run.add_argument("--date", type=str, default=None, help="기준 날짜 YYYY-MM-DD (기본: 오늘 KST)")
    p_run.add_argument("--skip-kiwoom", action="store_true", help="키움 API 호출 생략하고 기존 CSV 사용")
    p_run.add_argument("--sync-obsidian", action="store_true", help="로컬 PC 옵시디언 볼트에도 직접 저장")
    p_run.add_argument("--obsidian-path", type=str, default=None, help="로컬 옵시디언 볼트 폴더 경로")

    p_build = sub.add_parser("build-web", help="기존 히스토리 JSON으로 웹 데이터/달력/노트 재생성")
    p_build.add_argument("--date", type=str, default=None, help="특정 날짜만 재생성")

    p_ev = sub.add_parser("add-event", help="월간 주요 경제일정 추가")
    p_ev.add_argument("--date", required=True, help="일정 날짜 YYYY-MM-DD")
    p_ev.add_argument("--title", required=True, help="일정 제목")
    p_ev.add_argument("--short", default=None, help="달력 셀 표시용 짧은 이름")
    p_ev.add_argument("--category", choices=["global", "kr"], default=None)
    p_ev.add_argument("--importance", choices=["high", "medium", "low"], default="medium")
    p_ev.add_argument("--note", default="", help="상세 설명")

    p_an = sub.add_parser("add-analysis", help="지나간 주요 일정 결과 분석 추가")
    p_an.add_argument("--date", required=True, help="발표 날짜 YYYY-MM-DD")
    p_an.add_argument("--title", required=True, help="일정명")
    p_an.add_argument("--expected", required=True, help="예상치")
    p_an.add_argument("--actual", required=True, help="실제치")
    p_an.add_argument("--impact", required=True, help="결론적인 영향성")
    p_an.add_argument("--category", choices=["global", "kr"], default=None)

    args = parser.parse_args()
    cmd = args.command or "run"

    if cmd == "run":
        run_daily_pipeline(
            target_date=getattr(args, "date", None),
            skip_kiwoom=getattr(args, "skip_kiwoom", False),
            sync_obsidian=getattr(args, "sync_obsidian", False),
            obsidian_path=getattr(args, "obsidian_path", None),
        )
    elif cmd == "build-web":
        rebuild_web_from_history(target_date=args.date)
    elif cmd == "add-event":
        ev = add_calendar_event(
            date_str=args.date,
            title=args.title,
            short_label=args.short,
            category=args.category,
            importance=args.importance,
            note=args.note,
        )
        print("✅ 일정 추가 완료:", ev)
        rebuild_web_from_history()
    elif cmd == "add-analysis":
        an = add_past_analysis(
            date_str=args.date,
            title=args.title,
            expected=args.expected,
            actual=args.actual,
            impact=args.impact,
            category=args.category,
        )
        print("✅ 결과 분석 추가 완료:", an["title"])
        rebuild_web_from_history()


if __name__ == "__main__":
    main()
