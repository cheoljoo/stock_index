"""KRX 공식 Open API 자료(openapi.krx.co.kr) — 인증키 `KRX_OPENAPI_KEY`.

**받기·저장·호출 제한은 market-data-hub 가 한다**(`market_data_hub.krx_openapi`). 여기서는 hub 에 요청해 DataFrame 으로 만들고
수정주가로 환산한다.

제공하는 것: 유가증권(KOSPI) 전종목 일별 시세와 종목명.
제공하지 않는 것(→ `krx_provider`가 pykrx로 처리): 투자자별 수급, 외국인 지분율, 공매도, PER/EPS, KOSPI200 구성종목, 코스닥 시세.

- 데이터는 전 영업일분까지만 제공된다(당일 시세 없음).
- 원본 가격(비수정)이므로 KRX 기준가(종가 - 전일대비)를 이용해 수정주가로 환산한다.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from stockindex.storage import hub as _hub

_days: dict[str, pd.DataFrame] = {}          # 날짜별 메모리 캐시


class OpenAPIError(Exception):
    """Open API로 데이터를 받지 못했다."""


def available() -> bool:
    return _hub.krx().available()


def calls_today() -> int:
    """오늘 Open API 호출 수 (hub 를 쓰는 모든 프로젝트 합계)."""
    return _hub.krx().calls_today(_hub.hub())


_COLUMNS = ("시가", "고가", "저가", "종가", "거래량", "등락률", "전일대비")
_STORED = ("시가", "고가", "저가", "종가", "거래량", "전일대비", "등락률")     # hub 가 돌려주는 값 순서


def _frame(stocks: dict) -> pd.DataFrame:
    if not stocks:
        return pd.DataFrame()
    codes = sorted(stocks)
    df = pd.DataFrame([stocks[c] for c in codes], index=codes, columns=list(_STORED))[list(_COLUMNS)]
    for column in df.columns:
        if column != "등락률" and df[column].notna().all() and (df[column] % 1 == 0).all():
            df[column] = df[column].astype("int64")
    return df


def daily_trades(d: date) -> pd.DataFrame:
    """d일의 유가증권 전종목 시세(index=단축코드). 주말·당일 이후·휴장일은 빈 DataFrame."""
    if d.weekday() >= 5 or d >= date.today():
        return pd.DataFrame()
    key = d.strftime("%Y%m%d")
    if key in _days:
        return _days[key]
    try:
        df = _frame(_hub.krx().market_day(_hub.hub(), d))
    except _hub.HubError as e:
        raise OpenAPIError(str(e)) from e
    if not df.empty:
        _days[key] = df
    return df


def warm_cache(days: int = 400) -> int:
    """최근 days일의 전종목 시세를 미리 받아 둔다(없는 날짜만 호출). 새로 받은 날짜 수를 돌려준다.

    cron(`run_daily`)이 호출해 두면 대시보드가 첫 조회에서 몇 분씩 기다리지 않는다.
    """
    if not available():
        return 0
    fetched = 0
    d = date.today() - timedelta(days=days)
    try:
        while d < date.today():
            cached = _hub.hub().has_market_day("krx_openapi", d.isoformat())
            if not daily_trades(d).empty and not cached:
                fetched += 1
            d += timedelta(days=1)
    except OpenAPIError as e:
        print(f"[krx-openapi] ⚠️ 캐시 채우기 중단: {e}")
    return fetched


def adjust_prices(df: pd.DataFrame) -> pd.DataFrame:
    """원본 시세(오름차순, '전일대비' 포함)를 수정주가로 환산한다.

    KRX는 액면분할·증자 등이 있으면 그날의 기준가(= 종가 - 전일대비)를 조정해 발표한다.
    기준가가 직전 거래일 종가와 다르면 그 비율을 이전 구간 가격에 곱한다(거래량은 나눈다).
    """
    close, base = df["종가"], df["종가"] - df["전일대비"]
    prev = close.shift(1)
    ratio = (base / prev).where((prev > 0) & (base > 0) & (base != prev), 1.0).fillna(1.0)
    # 각 행의 보정계수 = 그 행보다 "뒤"에 발생한 모든 비율의 곱
    factor = ratio[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    out = df.drop(columns=["전일대비"]).copy()
    for col in ("시가", "고가", "저가", "종가"):
        out[col] = (out[col] * factor).round().astype("int64")
    out["거래량"] = (out["거래량"] / factor).round().astype("int64")
    return out


def price_volume(ticker: str, start: date, end: date) -> pd.DataFrame | None:
    """한 종목의 [start, end] 일별 수정 OHLCV. columns: 시가, 고가, 저가, 종가, 거래량, 등락률

    Open API로 처리할 수 없으면 None (키 없음/승인 안 됨/호출 실패/유가증권 종목이 아님).
    중간 날짜가 빠진 결과는 지표를 왜곡하므로, 하루라도 실패하면 None을 돌려준다.
    """
    if not available():
        return None
    rows, dates = [], []
    d = start
    try:
        while d <= end:
            day = daily_trades(d)
            if not day.empty and ticker in day.index:
                rows.append(day.loc[ticker])
                dates.append(pd.Timestamp(d))
            d += timedelta(days=1)
    except OpenAPIError as e:
        print(f"[krx-openapi] {ticker} 시세 조회 실패: {e}")
        return None
    if not rows:
        return None
    df = pd.DataFrame(rows, index=pd.DatetimeIndex(dates, name="날짜"))
    return adjust_prices(df)


def stock_names() -> dict[str, str]:
    """유가증권 {단축코드: 약식 종목명}. hub 가 7일마다 새로 받고, 실패하면 이전 사본. 없으면 빈 dict."""
    try:
        return _hub.krx().names(_hub.hub())
    except _hub.HubError as e:
        print(f"[krx-openapi] 종목명 조회 실패: {e}")
        return {}
