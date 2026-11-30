from __future__ import annotations
from datetime import date
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_fixed

from stockindex.storage import hub as _hub
from .base import Provider


class CoinGeckoProvider(Provider):
    """CoinGecko 코인 가격(USD). symbol은 CoinGecko coin id (예: "bitcoin"). 받는 일은 hub 가 한다."""
    name = "coingecko"

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(10))
    def fetch(self, symbol: str, start: date, end: date) -> pd.Series:
        """일별 종가(USD). 무료 티어 제한으로 최근 364일만 새로 받는다. 새로 받지 못하면 예외 — 저장분은 남는다."""
        found = _hub.request("coingecko", symbol, kind="price")
        values = {r["date"]: r["value"] for r in found.rows if str(start) <= r["date"] <= str(end)}
        if not values:
            return pd.Series(dtype=float, name=symbol)
        return pd.Series(list(values.values()), index=pd.DatetimeIndex(list(values)), name=symbol).sort_index()
