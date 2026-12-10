from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from src.config import (
    INVESTOR_CSV,
    KIWOOM_APP_KEY,
    KIWOOM_BASE_URL,
    KIWOOM_SECRET_KEY,
    KIWOOM_SECT_PATH,
    KIWOOM_TOKEN_PATH,
    LOOKBACK_DAYS,
)


def to_int(val: Any) -> int:
    if val is None:
        return 0
    cleaned = str(val).replace(",", "").strip()
    if cleaned in ("", "+0", "-0", "nan", "None"):
        return 0
    return int(float(cleaned))


def format_value_label(val: float) -> str:
    """억 원 단위 수치를 가독성 있게 포맷합니다 (+1.2조원 / -5,446억원)."""
    if abs(val) >= 10_000:
        jo = val / 10_000
        sign = "+" if jo > 0 else ""
        return f"{sign}{jo:.1f}조원"
    uk = int(round(val))
    sign = "+" if uk > 0 else ""
    return f"{sign}{uk:,}억원"


def get_kiwoom_token(
    app_key: str = KIWOOM_APP_KEY,
    secret_key: str = KIWOOM_SECRET_KEY,
    base_url: str = KIWOOM_BASE_URL,
) -> str | None:
    if not app_key or not secret_key or "여기에_" in app_key:
        print("ℹ️ KIWOOM_APP_KEY / KIWOOM_SECRET_KEY 미설정 → CSV 폴백 사용")
        return None
    try:
        resp = requests.post(
            f"{base_url}{KIWOOM_TOKEN_PATH}",
            headers={"Content-Type": "application/json;charset=UTF-8"},
            data=json.dumps(
                {
                    "grant_type": "client_credentials",
                    "appkey": app_key,
                    "secretkey": secret_key,
                }
            ),
            timeout=10,
        )
        if resp.status_code != 200:
            print(f"⚠️ 키움 토큰 발급 실패 (HTTP {resp.status_code}): {resp.text[:160]}")
            return None
        data = resp.json()
        token = data.get("token") or data.get("access_token")
        if not token:
            print(f"⚠️ 키움 토큰 응답에 token 없음: return_code={data.get('return_code')} msg={data.get('return_msg')}")
            return None
        print("✅ 키움 REST API 토큰 발급 성공")
        return token
    except Exception as exc:
        print(f"⚠️ 키움 토큰 발급 예외: {exc}")
        return None


def fetch_kiwoom_investor_row(
    token: str,
    dt_str: str,
    base_url: str = KIWOOM_BASE_URL,
) -> dict[str, Any] | None:
    """특정 날짜(YYYYMMDD)의 코스피 업종 주체별 순매수(ka10051)를 조회합니다."""
    try:
        resp = requests.post(
            f"{base_url}{KIWOOM_SECT_PATH}",
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "authorization": f"Bearer {token}",
                "api-id": "ka10051",
            },
            data=json.dumps(
                {
                    "mrkt_tp": "0",
                    "amt_qty_tp": "0",
                    "base_dt": dt_str,
                    "stex_tp": "1",
                }
            ),
            timeout=10,
        )
        if resp.status_code != 200:
            print(f"⚠️ 키움 ka10051 조회 실패 ({dt_str}, HTTP {resp.status_code}): {resp.text[:160]}")
            return None

        payload = resp.json()
        rows = payload.get("inds_netprps", [])
        if not rows and payload.get("return_msg"):
            print(f"⚠️ 키움 ka10051 응답 ({dt_str}): code={payload.get('return_code')} msg={payload.get('return_msg')}")
        target = None
        for item in rows:
            if "KOSPI" in str(item.get("inds_nm", "")) or str(item.get("inds_cd", "")) == "001":
                target = item
                break
        if not target:
            return None

        f_val = to_int(target.get("frgnr_netprps"))
        o_val = to_int(target.get("orgn_netprps"))
        i_val = to_int(target.get("ind_netprps"))
        n_val = to_int(target.get("natn_netprps"))

        if f_val == 0 and o_val == 0 and i_val == 0 and n_val == 0:
            return None

        return {
            "date": f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}",
            "inds_nm": target.get("inds_nm", "종합(KOSPI)"),
            "foreign_net": f_val,
            "inst_net": o_val,
            "indiv_net": i_val,
            "pension_net": n_val,
        }
    except Exception:
        return None


KIWOOM_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
NAVER_KOSPI_TREND_URL = "https://m.stock.naver.com/api/index/KOSPI/trend"


def fetch_naver_kospi_investor_row(
    max_date: datetime | None = None,
    url: str = NAVER_KOSPI_TREND_URL,
) -> dict[str, Any] | None:
    """
    IP 제한이 없는 네이버 증권(Npay 증권) 공개 API에서 최신 영업일 코스피 주체별 순매수(억원)를 조회합니다.
    GitHub Actions처럼 키움 고정 IP 등록이 어려운 클라우드 환경의 자동 폴백 소스로 사용됩니다.
    """
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": KIWOOM_USER_AGENT},
            timeout=10,
        )
        if resp.status_code != 200:
            print(f"⚠️ 네이버 증권 수급 조회 실패 (HTTP {resp.status_code})")
            return None

        data = resp.json()
        bizdate = str(data.get("bizdate", "")).strip()
        if len(bizdate) != 8 or not bizdate.isdigit():
            print(f"⚠️ 네이버 증권 수급 응답에 유효한 bizdate 없음: {data}")
            return None

        dt_obj = datetime.strptime(bizdate, "%Y%m%d")
        if max_date is not None and dt_obj.date() > max_date.date():
            return None

        f_val = to_int(data.get("foreignValue"))
        o_val = to_int(data.get("institutionalValue"))
        i_val = to_int(data.get("personalValue"))

        if f_val == 0 and o_val == 0 and i_val == 0:
            return None

        return {
            "date": dt_obj.strftime("%Y-%m-%d"),
            "inds_nm": "종합(KOSPI)",
            "foreign_net": f_val,
            "inst_net": o_val,
            "indiv_net": i_val,
            "pension_net": 0,
        }
    except Exception as exc:
        print(f"⚠️ 네이버 증권 수급 조회 예외: {exc}")
        return None


def save_investor_row_to_csv(row_dict: dict[str, Any], csv_path: Path = INVESTOR_CSV) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    new_df = pd.DataFrame([row_dict])
    if csv_path.exists():
        old_df = pd.read_csv(csv_path, encoding="utf-8-sig")
        combined = pd.concat([old_df, new_df], ignore_index=True)
        combined = (
            combined.drop_duplicates(subset=["date"], keep="last")
            .sort_values("date")
            .reset_index(drop=True)
        )
    else:
        combined = new_df
    combined.to_csv(csv_path, index=False, encoding="utf-8-sig")


def load_investor_df(csv_path: Path = INVESTOR_CSV) -> pd.DataFrame:
    if not csv_path.exists():
        return pd.DataFrame(
            columns=["date", "inds_nm", "foreign_net", "inst_net", "indiv_net", "pension_net"]
        )

    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    if df.empty or "date" not in df.columns:
        return pd.DataFrame(
            columns=["date", "inds_nm", "foreign_net", "inst_net", "indiv_net", "pension_net"]
        )

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = (
        df.dropna(subset=["date"])
        .sort_values("date")
        .drop_duplicates(subset=["date"], keep="last")
        .reset_index(drop=True)
    )
    for col in ["foreign_net", "inst_net", "indiv_net", "pension_net"]:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return df


def resolve_investor_business_date(
    now: datetime,
    csv_path: Path = INVESTOR_CSV,
    skip_api: bool = False,
    allow_public_fallback: bool = True,
) -> tuple[datetime, str, str]:
    """
    코스피 순매수 기준 직전 영업일을 찾고 최신 행을 CSV에 누적합니다.
    조회 우선순위:
      1) 키움 REST API (ka10051) — 등록 IP 로컬 환경
      2) 네이버 증권 공개 API (m.stock.naver.com) — GitHub Actions 등 클라우드 환경 자동 폴백
      3) 기존 누적 CSV 마지막 영업일 — 오프라인/장애 폴백
    반환: (기준 datetime, YYYY-MM-DD 문자열, 상태 메시지)
    """
    ref_naive = now.replace(tzinfo=None)

    if not skip_api:
        # 1) 키움 REST API 우선 시도
        token = get_kiwoom_token()
        if token:
            for offset in range(0, 12):
                cand_dt = ref_naive - timedelta(days=offset)
                if cand_dt.weekday() >= 5:
                    continue
                cand_str = cand_dt.strftime("%Y%m%d")
                row = fetch_kiwoom_investor_row(token, cand_str)
                if row is not None:
                    save_investor_row_to_csv(row, csv_path=csv_path)
                    if offset > 0:
                        msg = f"휴장/주말 감지 → 키움 API 직전 영업일({row['date']}) 기준 반영"
                    else:
                        msg = f"키움 API 영업일({row['date']}) 수급 반영 완료"
                    return cand_dt, row["date"], msg

        # 2) 네이버 증권 공개 API 자동 폴백 (IP 제한 없음)
        if allow_public_fallback:
            naver_row = fetch_naver_kospi_investor_row(max_date=ref_naive)
            if naver_row is not None:
                save_investor_row_to_csv(naver_row, csv_path=csv_path)
                dt_obj = datetime.strptime(naver_row["date"], "%Y-%m-%d")
                if dt_obj.date() < ref_naive.date():
                    msg = f"휴장/주말 감지 → 네이버 증권 공개 API 직전 영업일({naver_row['date']}) 기준 반영"
                else:
                    msg = f"네이버 증권 공개 API 영업일({naver_row['date']}) 수급 자동 반영 완료"
                return dt_obj, naver_row["date"], msg

    df = load_investor_df(csv_path)
    if not df.empty:
        # 기준일 이하의 가장 최근 영업일 선택 (과거 날짜 재생성 지원)
        valid = df[df["date"] <= pd.Timestamp(ref_naive.date())]
        target_df = valid if not valid.empty else df
        last_dt = target_df["date"].max().to_pydatetime()
        return (
            last_dt,
            last_dt.strftime("%Y-%m-%d"),
            f"누적 CSV 마지막 영업일({last_dt.strftime('%Y-%m-%d')}) 기준 표시",
        )

    fallback = ref_naive
    while fallback.weekday() >= 5:
        fallback -= timedelta(days=1)
    return fallback, fallback.strftime("%Y-%m-%d"), "수급 CSV 데이터 없음"


def build_investor_payload(
    inv_ref_dt: datetime,
    inv_date_str: str,
    status_note: str,
    csv_path: Path = INVESTOR_CSV,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """웹 대시보드 JSON 및 옵시디언 요약에 필요한 수급 통계와 18개월 주간 시계열을 계산합니다."""
    df = load_investor_df(csv_path)
    if df.empty:
        return {
            "available": False,
            "business_date": inv_date_str,
            "status_note": status_note,
            "summary_markdown": "- **Kospi주체별 순매수**: CSV 데이터 없음",
            "latest": {},
            "cumulative_18m": {},
            "weekly_series": [],
            "charts": [],
        }, df

    ref_ts = pd.Timestamp(inv_ref_dt.date())
    df_upto = df[df["date"] <= ref_ts].copy()
    if df_upto.empty:
        df_upto = df.copy()

    start_18m = ref_ts - pd.Timedelta(days=LOOKBACK_DAYS)
    df_18m = df_upto[df_upto["date"] >= start_18m].copy()
    if df_18m.empty:
        df_18m = df_upto.copy()

    # 요약 수치는 chart.py와 동일하게 전체/18개월 일관성 있게 제공
    last_row = df_18m.iloc[-1]
    prev_row = df_18m.iloc[-2] if len(df_18m) >= 2 else last_row
    last_dt_str = last_row["date"].strftime("%Y-%m-%d")

    f_today = float(last_row["foreign_net"])
    f_prev = float(prev_row["foreign_net"]) if len(df_18m) >= 2 else 0.0
    o_today = float(last_row["inst_net"])
    i_today = float(last_row["indiv_net"])
    p_today = float(last_row["pension_net"])

    f_cum_18m = float(df_18m["foreign_net"].sum())
    o_cum_18m = float(df_18m["inst_net"].sum())
    i_cum_18m = float(df_18m["indiv_net"].sum())
    p_cum_18m = float(df_18m["pension_net"].sum())

    # 주간 집계 (금요일 기준)
    weekly = (
        df_18m.set_index("date")[["foreign_net", "inst_net", "indiv_net", "pension_net"]]
        .resample("W-FRI")
        .sum(min_count=1)
        .dropna(how="all")
        .fillna(0.0)
    )
    weekly["foreign_cum"] = weekly["foreign_net"].cumsum()
    weekly["foreign_ma4"] = weekly["foreign_cum"].rolling(window=4, min_periods=1).mean()
    weekly["inst_cum"] = weekly["inst_net"].cumsum()
    weekly["indiv_cum"] = weekly["indiv_net"].cumsum()
    weekly["pension_cum"] = weekly["pension_net"].cumsum()

    weekly_series = [
        {
            "date": idx.strftime("%Y-%m-%d"),
            "foreign_week": round(float(r["foreign_net"]), 1),
            "foreign_cum": round(float(r["foreign_cum"]), 1),
            "foreign_ma4": round(float(r["foreign_ma4"]), 1),
            "inst_cum": round(float(r["inst_cum"]), 1),
            "indiv_cum": round(float(r["indiv_cum"]), 1),
            "pension_cum": round(float(r["pension_cum"]), 1),
        }
        for idx, r in weekly.iterrows()
    ]

    latest_ma4 = float(weekly["foreign_ma4"].iloc[-1]) if not weekly.empty else 0.0
    foreign_vs_ma4 = "4주선 상회 (개선)" if f_cum_18m >= latest_ma4 else "4주선 하회 (약세)"

    summary_md = (
        f"- **Kospi주체별 순매수** (`{last_dt_str}`): "
        f"외인 `{format_value_label(f_today)}` (누적 `{format_value_label(f_cum_18m)}`) | "
        f"기관 `{format_value_label(o_today)}` | "
        f"개인 `{format_value_label(i_today)}`"
    )

    payload = {
        "available": True,
        "business_date": last_dt_str,
        "lookback_days": LOOKBACK_DAYS,
        "status_note": status_note,
        "foreign_ma4_signal": foreign_vs_ma4,
        "summary_markdown": summary_md,
        "latest": {
            "foreign": round(f_today, 1),
            "foreign_prev": round(f_prev, 1),
            "inst": round(o_today, 1),
            "indiv": round(i_today, 1),
            "pension": round(p_today, 1),
            "foreign_label": format_value_label(f_today),
            "foreign_prev_label": format_value_label(f_prev),
            "inst_label": format_value_label(o_today),
            "indiv_label": format_value_label(i_today),
            "pension_label": format_value_label(p_today),
        },
        "cumulative_18m": {
            "foreign": round(f_cum_18m, 1),
            "inst": round(o_cum_18m, 1),
            "indiv": round(i_cum_18m, 1),
            "pension": round(p_cum_18m, 1),
            "foreign_label": format_value_label(f_cum_18m),
            "inst_label": format_value_label(o_cum_18m),
            "indiv_label": format_value_label(i_cum_18m),
            "pension_label": format_value_label(p_cum_18m),
        },
        "weekly_series": weekly_series,
        "charts": [],
    }
    return payload, df_18m
