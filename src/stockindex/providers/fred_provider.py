from __future__ import annotations
from datetime import date
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_fixed

from stockindex.storage import hub as _hub
from .base import Provider


class FredProvider(Provider):
    """미국 연준(FRED) 경제 데이터. 금리·CPI·실업률 등 거시지표에 사용.

    symbol은 FRED series ID (예: "DGS10" = 미국 10년 국채금리). 받는 일은 hub 가 한다(키 없는 CSV, 최근 10년).
    """
    name = "fred"

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(5))
    def fetch(self, symbol: str, start: date, end: date) -> pd.Series:
        """FRED series의 관측값. 새로 받지 못하면 예외 — 저장분은 그대로 남는다."""
        found = _hub.request("fred", symbol)
        values = {r["date"]: r["value"] for r in found.rows if str(start) <= r["date"] <= str(end)}
        if not values:
            return pd.Series(dtype=float, name=symbol)
        return pd.Series(list(values.values()), index=pd.DatetimeIndex(list(values)), name=symbol).sort_index()
