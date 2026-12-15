from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from src.calendar_manager import (
    build_hypotheses_markdown,
    build_monthly_calendar_markdown,
    build_past_analyses_markdown,
    build_upcoming_alerts_markdown,
)

MEMO_MARKER = "## 4. 주간 체크 & 내 메모"
LEGACY_MARKERS = (
    "## 3. 주체별 순매수 & 주간 체크",
    "## 3. 내 메모 (태블릿에서 작성)",
)


def default_memo_section() -> str:
    return f"""{MEMO_MARKER}
- **주간 흐름 & 4주선 / 이벤트 체크:**
- **내 메모 (태블릿/모바일에서 작성):**

### 📝 [사전 가설] 발표 D-1 ~ D-2 작성
- **대상 지표 / 발표일:**
- **예상 상회 시 시나리오 (금리·미주·한주·ETF):**
- **예상 하회 시 시나리오 (금리·미주·한주·ETF):**
- **핵심 세부항목 & 내 계좌 대응:**

### 🤖 [AI 점검 · 복기] 발표 후 자동 첨삭
- *(발표 완료 후 파이프라인 실행 시 실제 결과·시장 반응·피드백이 자동으로 기록됩니다)*
"""


def extract_preserved_memo(existing_text: str) -> str:
    """기존 노트의 '## 4. 주간 체크 & 내 메모' 이하 내용을 안전하게 보존합니다."""
    if MEMO_MARKER in existing_text:
        return existing_text[existing_text.index(MEMO_MARKER) :].lstrip()
    for legacy in LEGACY_MARKERS:
        if legacy in existing_text:
            return f"{MEMO_MARKER}\n" + existing_text[existing_text.index(legacy) :].lstrip()
    return default_memo_section().lstrip()


def format_chart_embed(
    title: str,
    rel_chart_path: str,
    image_mode: str = "remote",
    public_base_url: str = "",
) -> str:
    """
    옵시디언 이미지 임베드 문법을 생성합니다.
    - remote: GitHub Pages URL이 있으면 원격 마크다운 이미지 `![제목](https://...)` 사용 (모바일·PC 깨짐 없음)
    - wikilink: 로컬 볼트 `![[charts/파일명]]` 사용
    """
    filename = Path(rel_chart_path).name
    if image_mode == "remote" and public_base_url:
        base = public_base_url.rstrip("/")
        clean_rel = rel_chart_path.lstrip("./")
        return f"### {title}\n![{title}]({base}/{clean_rel})"
    return f"### {title}\n![[charts/{filename}]]"


def build_obsidian_markdown(
    snapshot: dict[str, Any],
    image_mode: str = "remote",
    public_base_url: str = "",
    memo_section: str | None = None,
) -> str:
    """일별 스냅샷 JSON으로부터 완성된 옵시디언 데일리 노트를 생성합니다."""
    date_str = snapshot["date"]
    indicators = snapshot.get("indicators", [])
    investor = snapshot.get("investor", {})
    cal_payload = snapshot.get("calendar", {})

    summary_lines = [ind["summary_markdown"] for ind in indicators]
    if investor.get("summary_markdown"):
        summary_lines.append(investor["summary_markdown"])

    chart_blocks: list[str] = []
    # 수급 차트 2장을 최상단에 배치
    for ch in investor.get("charts", []):
        if ch.get("rel_path"):
            chart_blocks.append(
                format_chart_embed(
                    ch["title"],
                    ch["rel_path"],
                    image_mode=image_mode,
                    public_base_url=public_base_url,
                )
            )
    # 8개 지수/환율/금리/원유 차트 세로 1행 1개 배치
    for ind in indicators:
        if ind.get("chart_image"):
            chart_blocks.append(
                format_chart_embed(
                    ind["name"],
                    ind["chart_image"],
                    image_mode=image_mode,
                    public_base_url=public_base_url,
                )
            )

    calendar_md = build_monthly_calendar_markdown(cal_payload)
    past_md = build_past_analyses_markdown(cal_payload)
    hyp_md = build_hypotheses_markdown(cal_payload)
    alert_md = build_upcoming_alerts_markdown(cal_payload)
    bottom = (memo_section or default_memo_section()).lstrip()

    frontmatter = f"""---
date: {date_str}
tags:
  - 지표추적
  - 시장분석
  - 코스피수급
investor_date: {investor.get('business_date', date_str)}
---"""

    extra_blocks = []
    if hyp_md:
        extra_blocks.append(f"### 📝 사전 가설 & 🤖 AI 점검 · 복기\n{hyp_md}")
    if alert_md:
        extra_blocks.append(alert_md)
    extra_section = ("\n\n" + "\n\n".join(extra_blocks)) if extra_blocks else ""

    return f"""{frontmatter}

# 📊 {date_str} 지표 추적 노트

## 1. 주요 지표 요약
{chr(10).join(summary_lines)}

## 2. 시장 · 수급 차트 보기
{chr(10).join(chart_blocks)}

## 3. 주요일정
{calendar_md}

### 지나간 주요 일정 결과 분석
{past_md}{extra_section}

{bottom.rstrip()}
"""


def write_obsidian_note_preserving_memo(
    snapshot: dict[str, Any],
    target_dir: Path,
    image_mode: str = "remote",
    public_base_url: str = "",
    copy_charts_from: Path | None = None,
) -> Path:
    """
    옵시디언 노트를 저장하되, 같은 날짜 파일이 이미 있으면 하단 '## 4. 주간 체크 & 내 메모'를 보존합니다.
    로컬 위키링크 모드에서 copy_charts_from을 지정하면 target_dir/charts/로 PNG도 함께 복사합니다.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    date_str = snapshot["date"]
    note_file = target_dir / f"{date_str}_지표추적.md"

    preserved = default_memo_section()
    if note_file.exists():
        preserved = extract_preserved_memo(note_file.read_text(encoding="utf-8"))

    content = build_obsidian_markdown(
        snapshot,
        image_mode=image_mode,
        public_base_url=public_base_url,
        memo_section=preserved,
    )
    note_file.write_text(content, encoding="utf-8")

    if copy_charts_from and copy_charts_from.exists():
        dst_charts = target_dir / "charts"
        dst_charts.mkdir(parents=True, exist_ok=True)
        for png in copy_charts_from.glob("*.png"):
            shutil.copy2(png, dst_charts / png.name)

    return note_file
