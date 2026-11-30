"""주식 수치는 공용 DB market-data-hub(`~/market-data-hub/data/hub.db`) 한 곳에 둔다.

- 야후·FRED·ECOS 지표: **hub 가 받는다.** 이 프로젝트는 (출처, 기호)를 말해 요청하고 읽기만 한다 — 같은 값을 따로 저장하지 않는다.
- KRX Open API (전종목 일별 시세·종목명): **hub 가 받는다** (호출 간격·하루 상한·차단 시 중지도 hub).
- CoinGecko: hub 가 받는다.
- pykrx 로 받는 KRX 자료: 받는 코드는 이 프로젝트에 있고, 모든 요청이 hub 의 공용 관문을 지나며 저장은 hub 에 한다.
- 국민연금: 받는 코드는 이 프로젝트에 있고, 저장만 hub 에 한다.

hub 위치는 `MARKET_DATA_HUB_DIR`(기본 `~/market-data-hub`), DB 위치는 hub 의 `MARKET_DATA_HUB_DB` 설정을 따른다.
"""
from __future__ import annotations

import os
import re
import sys
import threading
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

PROJECT = "stock_index"
MAX_AGE = timedelta(hours=1)   # 이보다 최근에 (어느 프로젝트든) 받았으면 다시 받지 않는다
_local = threading.local()     # sqlite 연결은 스레드마다 하나


def _module():
    folder = Path(os.environ.get("MARKET_DATA_HUB_DIR") or Path.home() / "market-data-hub")
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    try:
        import market_data_hub
    except ImportError as error:
        raise RuntimeError(f"market-data-hub 가 필요합니다: {folder} 에 clone 하거나 MARKET_DATA_HUB_DIR 를 지정하세요") from error
    return market_data_hub


def __getattr__(name):
    if name == "HubError":
        return _module().HubError
    raise AttributeError(name)


def krx():
    """KRX Open API 를 대신 받는 hub 모듈."""
    _module()
    from market_data_hub import krx_openapi

    return krx_openapi


def krx_web():
    """data.krx.co.kr (pykrx) 요청의 공용 관문."""
    _module()
    from market_data_hub import krx as gate

    return gate


def sources():
    _module()
    from market_data_hub import sources as found

    return found


def hub():
    module = _module()
    path = str(module.default_db())
    cache = _local.__dict__.setdefault("hubs", {})
    if path not in cache:
        cache[path] = module.Hub(PROJECT, path)
    return cache[path]


def reference(provider: str, symbol: str):
    """hub 가 대신 받는 지표의 (hub 출처, hub key, 값 필드). 직접 받는 지표면 None."""
    if provider == "yfinance":
        if re.fullmatch(r"[A-Z]{1,5}(-[A-Z])?", symbol):         # 주식·ETF: 배당 조정 종가
            return "yahoo", f"US:{symbol}", "adj_close"
        return "yahoo_index", symbol, "value"
    if provider == "coingecko":
        return "coingecko", symbol, "value"
    if provider == "fred":
        return "fred", symbol, "value"
    if provider == "ecos":
        stat, items = symbol.split("/", 1)
        return "ecos", f"{stat}/M/{items}", "value"
    return None


@lru_cache(maxsize=1)
def _configured():
    from stockindex.config.loader import load_indicators

    return {key: reference(cfg.provider, cfg.symbol) for key, cfg in load_indicators().items()}


def gateway(key: str):
    """지표 key 가 hub 가 받는 자료면 (출처, key, 필드)."""
    if key.startswith("roic_"):
        return "yahoo_roic", key[5:], "value"
    return _configured().get(key)


def gateway_keys():
    return {key: ref for key, ref in _configured().items() if ref}


def request(source: str, key: str, max_age: timedelta = MAX_AGE, kind: str = "macro"):
    """hub 에 요청한다: 최신이면 DB 에서, 아니면 hub 가 받아 저장한다. 새로 받지 못했으면 예외."""
    found = hub().price(*key.split(":", 1), max_age) if source == "yahoo" else hub().series(source, key, max_age, kind=kind)
    if found.stale:
        raise _module().HubError(f"{source} {key}: 새로 받지 못했습니다 (저장분 {found.fetched_at} 유지)")
    return found
