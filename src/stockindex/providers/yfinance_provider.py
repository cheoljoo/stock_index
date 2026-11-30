from __future__ import annotations
from datetime import date, timedelta
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_fixed

from stockindex.storage import hub as _hub
from .base import Provider

MAX_AGE = timedelta(hours=1)


class YFinanceProvider(Provider):
    """야후 파이낸스 종가 (주가지수·ETF·환율·원자재·VIX 등). 받는 일은 hub 가 하고 여기서는 요청만 한다."""
    name = "yfinance"

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(5))
    def fetch(self, symbol: str, start: date, end: date) -> pd.Series:
        """일별 종가 시계열(주식·ETF 는 배당·분할 조정). 새로 받지 못하면 예외 — 저장분은 그대로 남는다."""
        source, key, field = _hub.reference("yfinance", symbol)
        found = _hub.request(source, key, MAX_AGE, kind="price" if source == "yahoo" else "index")
        values = {r["date"]: r[field] for r in found.rows if field in r and str(start) <= r["date"] <= str(end)}
        if not values:
            return pd.Series(dtype=float, name=symbol)
        return pd.Series(list(values.values()), index=pd.DatetimeIndex(list(values)), name=symbol).sort_index()


@retry(stop=stop_after_attempt(3), wait=wait_fixed(5))
def fetch_ohlcv(symbol: str, start: date, end: date) -> pd.DataFrame:
    """미국 등 해외 종목의 일별 시가/고가/저가/종가/거래량 (배당 조정). 받는 일과 저장은 hub 가 한다.

    `krx_provider.get_price_volume()`과 같은 컬럼명(시가/고가/저가/종가/거래량)을 써서,
    데드캣·상승추세 분석의 신호 계산 함수들을 KRX 종목과 동일하게 재사용할 수 있게 한다.
    공매도·투자자별 수급은 해외 종목에 대해 제공되지 않으므로 호출부에서 빈 DataFrame으로 채운다.
    """
    found = _hub.hub().price("US", symbol, timedelta(minutes=30))
    rows, days = [], []
    for r in found.rows:
        if not (str(start) <= r["date"] <= str(end)) or "open" not in r or not r.get("close"):
            continue
        factor = r.get("adj_close", r["close"]) / r["close"]
        rows.append({"시가": r["open"] * factor, "고가": r["high"] * factor, "저가": r["low"] * factor,
                     "종가": r["close"] * factor, "거래량": int(r.get("volume", 0))})
        days.append(r["date"])
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows, index=pd.DatetimeIndex(days, name="date"))


def fetch_roic_series(symbol: str) -> pd.Series:
    """연도별 ROIC(투하자본이익률, %). 계산과 저장은 hub(`yahoo_roic`)가 한다.

    ROIC = EBIT × (1 − 유효세율) ÷ Invested Capital. yfinance 무료 재무제표는 최근 4~5개년치만 준다.
    받지 못하고 저장분도 없으면 빈 Series.
    """
    try:
        found = _hub.hub().series("yahoo_roic", symbol, timedelta(days=7), kind="fundamental")
    except _hub.HubError:
        return pd.Series(dtype=float, name=symbol)
    return pd.Series([r["value"] for r in found.rows], index=pd.DatetimeIndex([r["date"] for r in found.rows]), name=symbol)


def fetch_eps_estimates(symbol: str) -> dict:
    """애널리스트 컨센서스 기준 이번 회계연도(0y)·선행(내년, +1y) EPS 추정치를 가져온다.

    "선행 EPS"는 아직 발표되지 않은 향후 실적에 대한 애널리스트들의 평균 추정치로,
    이미 발표된 실적 기반의 trailing EPS(예: `krx_provider.get_fundamental`의 EPS)와는
    다른 값이다. yfinance의 `Ticker.eps_trend`는 시계열이 아니라 "현재 시점의 추정치
    스냅샷"만 제공하므로, 과거 추이가 아니라 최신 컨센서스 값만 반환한다.

    Returns:
        {"current_year_eps": float | None, "forward_eps": float | None,
         "forward_eps_90d_ago": float | None, "currency": str | None}
        데이터가 없으면 빈 dict.
    """
    try:
        found = _hub.hub().series("yahoo_eps", symbol, timedelta(hours=12), kind="estimate")
    except _hub.HubError:
        return {}
    latest = {k: v for k, v in found.rows[-1].items() if k != "date"}
    return {**latest, "currency": found.unit or None}
