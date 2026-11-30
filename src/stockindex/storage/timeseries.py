"""지표 시계열(날짜→값)을 읽고 쓴다. 저장소는 공용 DB market-data-hub (`storage/hub.py`).

- 야후·FRED·ECOS 지표와 ROIC 는 hub 가 받아 저장하므로 `save_series()` 는 아무것도 하지 않는다(사본을 만들지 않는다).
  hub 로 옮기기 전에 쌓아 둔 값(출처 `stock_index`)은 그보다 오래된 날짜를 채우는 데에만 쓴다.
- 나머지(CoinGecko, 국민연금 등)는 출처 `stock_index` 에 저장한다. 같은 날짜는 최신값으로 덮어쓴다.

`parquet_dir` 인자는 예전 파일 저장 방식의 흔적으로, 지금은 쓰지 않는다.
"""
from __future__ import annotations
from pathlib import Path
from datetime import date
import pandas as pd

from stockindex.storage import hub as _hub


def _stored_key(key: str) -> str:
    return f"roic:{key[5:]}" if key.startswith("roic_") else key


def save_series(parquet_dir: str | Path, key: str, series: pd.Series) -> None:
    """hub 가 받지 않는 지표만 저장한다."""
    if _hub.gateway(key):
        return
    rows = [(str(day)[:10], "value", value) for day, value in series.items()]
    _hub.hub().put("stock_index", _stored_key(key), rows)


def load_series(parquet_dir: str | Path, key: str, start: date | None = None, end: date | None = None) -> pd.Series:
    """저장된 시계열을 읽는다(네트워크 없음). 없으면 빈 Series."""
    db = _hub.hub()
    values = {day: row["value"] for day, row in db.get("stock_index", _stored_key(key)).items() if "value" in row}
    found = _hub.gateway(key)
    if found:
        source, hub_key, field = found
        values.update({day: row[field] for day, row in db.get(source, hub_key).items() if field in row})
    if not values:
        return pd.Series(dtype=float, name=key)
    days = sorted(values)
    series = pd.Series([values[d] for d in days], index=pd.DatetimeIndex(days, name="date"), name=key, dtype=float)
    if start:
        series = series[series.index >= pd.Timestamp(start)]
    if end:
        series = series[series.index <= pd.Timestamp(end)]
    return series


def latest_value(parquet_dir: str | Path, key: str) -> tuple[pd.Timestamp | None, float | None]:
    """가장 최근 (날짜, 값)을 반환한다. 데이터가 없으면 (None, None)."""
    s = load_series(parquet_dir, key)
    if s.empty:
        return None, None
    return s.index[-1], float(s.iloc[-1])


def list_available(parquet_dir: str | Path) -> list[str]:
    """값이 있는 지표 key 목록."""
    db = _hub.hub()
    keys = set()
    for key in db.keys("stock_index"):
        if key.startswith("roic:"):
            keys.add("roic_" + key[5:])
        elif ":" not in key and key != "samsung":
            keys.add(key)
    keys.update("roic_" + key for key in db.keys("yahoo_roic"))
    for key, (source, hub_key, _) in _hub.gateway_keys().items():
        if db.get(source, hub_key):
            keys.add(key)
    return sorted(keys)
