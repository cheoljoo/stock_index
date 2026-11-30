"""테스트는 실제 hub.db 에 쓰지 않는다: 테스트마다 빈 DB 를 쓴다."""
import pytest

from stockindex.storage import hub as _hub


@pytest.fixture(autouse=True)
def isolated_hub(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_DATA_HUB_DB", str(tmp_path / "hub" / "hub.db"))
    monkeypatch.setenv("MARKET_DATA_HUB_KRX_DIR", str(tmp_path / "krx-gate"))     # 실제 KRX 호출 기록을 건드리지 않는다
    # hub 가 PC 의 env 파일에서 실제 키를 읽어 네트워크를 호출하지 않게 한다
    try:
        _hub.krx()
    except RuntimeError:        # hub 가 없어도 hub 와 무관한 테스트는 돌 수 있게
        return
    from market_data_hub import core, krx_openapi

    monkeypatch.setattr(core, "ENV_FILES", [])
    monkeypatch.setattr(krx_openapi, "_stop", None)
    monkeypatch.setattr(krx_openapi, "_empty_seen", {})
    monkeypatch.setattr(krx_openapi, "_denied", {}, raising=False)
    monkeypatch.setattr(krx_openapi, "_worked", False, raising=False)

    def no_network(url, key):
        raise AssertionError("테스트에서 Open API 를 호출했습니다")

    monkeypatch.setattr(krx_openapi, "_get", no_network)
