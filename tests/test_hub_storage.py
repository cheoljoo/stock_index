"""수치는 hub.db 에서 읽고, 없으면 hub 가 받아 저장한다 — 네트워크 대신 가짜 받기 함수를 쓴다."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from stockindex.providers import krx_openapi as oa
from stockindex.providers import krx_provider as krx
from stockindex.providers import yfinance_provider as yfp
from stockindex.providers import get_provider
from stockindex.storage import db as _db
from stockindex.storage import hub as H
from stockindex.storage import timeseries as ts


@pytest.fixture
def fetched(monkeypatch):
    """H.sources() 의 받기 함수를 가짜로 바꾸고, 무엇을 받았는지 기록한다."""
    calls = []

    def fake(source, rows, unit=""):
        def fetch(hub, key):
            calls.append((source, key))
            return {"rows": list(rows), "unit": unit}

        monkeypatch.setitem(H.sources().FETCHERS, source, fetch)

    fake.calls = calls
    return fake


def days(n):
    return [(date.today() - timedelta(days=n - i)).isoformat() for i in range(n)]


def test_indicator_is_downloaded_once_by_the_hub_and_stored_once(fetched):
    d = days(3)
    fetched("yahoo_index", [(day, "value", 100.0 + i) for i, day in enumerate(d)])
    series = get_provider("yfinance").fetch("^KS11", date.today() - timedelta(days=10), date.today())
    get_provider("yfinance").fetch("^KS11", date.today() - timedelta(days=10), date.today())
    assert fetched.calls == [("yahoo_index", "^KS11")]
    ts.save_series("unused", "kospi", series)                      # 수집기가 불러도 사본을 만들지 않는다
    assert list(ts.load_series("unused", "kospi")) == [100.0, 101.0, 102.0]
    assert H.hub().get("stock_index", "kospi") == {}
    assert "kospi" in ts.list_available("unused")


def test_older_values_already_in_the_hub_fill_the_gap(fetched):
    H.hub().put("stock_index", "us_cpi", [("2011-07-01", "value", 225.0)])
    fetched("fred", [("2026-10-01", "value", 337.5)])
    get_provider("fred").fetch("CPIAUCSL", date(2000, 1, 1), date.today())
    assert list(ts.load_series("unused", "us_cpi")) == [225.0, 337.5]


def test_ecos_symbol_is_monthly_in_the_hub(fetched):
    fetched("ecos", [("2026-10-01", "value", 3.0)])
    get_provider("ecos").fetch("722Y001/0101000", date(2026, 1, 1), date.today())
    assert fetched.calls == [("ecos", "722Y001/M/0101000")]


def test_failed_refresh_is_an_error_not_a_silent_old_value(fetched, monkeypatch):
    d = days(1)
    fetched("yahoo_index", [(d[0], "value", 1.0)])
    H.hub().series("yahoo_index", "^VIX")

    def broken(hub, key):
        raise H.HubError("down")

    monkeypatch.setitem(H.sources().FETCHERS, "yahoo_index", broken)
    monkeypatch.setattr(yfp, "MAX_AGE", timedelta(0))
    monkeypatch.setattr(yfp.YFinanceProvider.fetch.retry, "sleep", lambda s: None)
    with pytest.raises(Exception):
        get_provider("yfinance").fetch("^VIX", date.today() - timedelta(days=5), date.today())
    assert list(ts.load_series("unused", "vix")) == [1.0]


def test_us_ohlcv_is_adjusted_for_dividends(fetched):
    d = days(2)
    fetched("yahoo", [(day, f, v) for day in d for f, v in (("open", 100.0), ("high", 110.0), ("low", 90.0), ("close", 100.0), ("volume", 5.0))]
            + [(d[0], "adj_close", 50.0), (d[1], "adj_close", 100.0)])
    df = yfp.fetch_ohlcv("MMM", date.today() - timedelta(days=5), date.today())
    assert list(df.columns) == ["시가", "고가", "저가", "종가", "거래량"]
    assert list(df["종가"]) == [50.0, 100.0] and list(df["고가"]) == [55.0, 110.0]


def test_eps_and_roic_come_from_the_hub(fetched):
    fetched("yahoo_eps", [(date.today().isoformat(), "forward_eps", 7.0), (date.today().isoformat(), "current_year_eps", 5.0)], "KRW")
    fetched("yahoo_roic", [("2025-12-31", "value", 30.0)])
    assert yfp.fetch_eps_estimates("005930.KS") == {"current_year_eps": 5.0, "forward_eps": 7.0, "currency": "KRW"}
    H.hub().put("stock_index", "roic:AAPL", [("2022-09-30", "value", 20.0)])
    assert list(yfp.fetch_roic_series("AAPL")) == [30.0]
    assert list(ts.load_series("unused", "roic_AAPL")) == [20.0, 30.0]
    assert "roic_AAPL" in ts.list_available("unused")


def test_krx_cache_lives_in_the_hub(monkeypatch, tmp_path):
    monkeypatch.setenv("KRX_CACHE_DIR", str(tmp_path / "krx"))
    index = pd.DatetimeIndex(["2026-01-02", "2026-01-05"])
    frame = pd.DataFrame({"institution": [1, 2], "individual": [-3, -4], "foreign": [2, 2]}, index=index)
    got = krx._cached_fetch("investor_trading", "005930", date(2026, 1, 1), date(2026, 1, 6), lambda s, e: frame)
    again = krx._cached_fetch("investor_trading", "005930", date(2026, 1, 1), date(2026, 1, 6), lambda s, e: pytest.fail("no call"))
    assert again.equals(got.set_axis(again.index)) and list(again.columns) == ["institution", "individual", "foreign"]
    assert again["foreign"].dtype == "int64"
    assert H.hub().get("stock_index", "investor:KR:005930")["2026-01-05"]["individual"] == -4.0
    assert H.hub().coverage("stock_index", "investor_trading:005930") == {"from": "2026-01-01", "to": "2026-01-06"}
    assert not list((tmp_path / "krx").rglob("*.parquet"))


def test_openapi_days_live_in_the_hub(monkeypatch, tmp_path):
    monkeypatch.setenv("KRX_CACHE_DIR", str(tmp_path / "krx"))
    monkeypatch.setenv("KRX_OPENAPI_KEY", "test-key")
    monkeypatch.setattr(oa, "_days", {})
    row = {"ISU_CD": "005930", "TDD_OPNPRC": "1", "TDD_HGPRC": "2", "TDD_LWPRC": "1", "TDD_CLSPRC": "2", "ACC_TRDVOL": "100", "FLUC_RT": "-1.5", "CMPPREVDD_PRC": "-5"}
    monkeypatch.setattr(H.krx(), "_get", lambda url, key: (200, json.dumps({"OutBlock_1": [row]}).encode()))
    first = oa.daily_trades(date(2026, 1, 5))
    monkeypatch.setattr(oa, "_days", {})
    monkeypatch.setattr(H.krx(), "_get", lambda url, key: pytest.fail("no call"))
    again = oa.daily_trades(date(2026, 1, 5))
    assert list(again.columns) == list(first.columns) and again.loc["005930"].tolist() == first.loc["005930"].tolist()
    assert not list((tmp_path / "krx").rglob("*.parquet"))


def test_nps_snapshots_live_in_the_hub(tmp_path):
    db = str(tmp_path / "meta.db")
    _db.init_db(db)
    _db.save_portfolio_snapshot(db, "nps", date(2026, 3, 31), [{"asset_class": "국내주식", "weight_pct": 17.8, "amount_bn": 100.0}])
    _db.save_portfolio_snapshot(db, "nps", date(2025, 12, 31), [{"asset_class": "국내주식", "weight_pct": 15.0, "amount_bn": None}])
    rows = _db.get_portfolio_history(db, "nps")
    assert [(r["snapshot_date"], r["weight_pct"], r["amount_bn"]) for r in rows] == [("2025-12-31", 15.0, None), ("2026-03-31", 17.8, 100.0)]
    assert H.hub().get("stock_index", "portfolio:nps:국내주식")["2026-03-31"]["weight_pct"] == 17.8
