from __future__ import annotations
from datetime import date
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_fixed

from stockindex.storage import hub as _hub
from .base import Provider


class EcosProvider(Provider):
    """한국은행 ECOS Open API provider.

    symbol format: "{stat_code}/{item_code1}[/{item_code2}[/{item_code3}...]]"
    e.g. "722Y001/0101000" → 기준금리
    e.g. "402Y016/30911203AA/D" → 수출물가지수(품목별) 시스템반도체, 달러기준
         (이 통계표는 품목코드 외에 통화기준(C/D/W) 등 2단계 분류코드가 추가로 필요하다.
         item_code2를 생략하면 여러 통화기준이 뒤섞여 반환되므로 반드시 명시해야 한다.)
    Free API key required from https://ecos.bok.or.kr
    """
    name = "ecos"

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(5))
    def fetch(self, symbol: str, start: date, end: date) -> pd.Series:
        """월별 통계값. 받는 일은 hub 가 한다(`ECOS_API_KEY` 필요). 새로 받지 못하면 예외."""
        found = _hub.request(*_hub.reference("ecos", symbol)[:2])
        month = start.replace(day=1)
        values = {r["date"]: r["value"] for r in found.rows if str(month) <= r["date"] <= str(end)}
        if not values:
            return pd.Series(dtype=float, name=symbol)
        return pd.Series(list(values.values()), index=pd.DatetimeIndex(list(values)), name=symbol).sort_index()
