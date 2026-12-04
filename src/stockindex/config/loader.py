"""프로젝트 루트의 `config/*.yaml` 파일을 읽어 pydantic 모델(`schema.py`)로 검증·반환한다.

모든 loader는 `path`를 생략하면 `<repo_root>/config/<파일명>.yaml`을 기본으로 사용하며,
테스트에서는 임시 파일 경로를 넘겨 격리할 수 있다.
"""
from __future__ import annotations
import os
from urllib.parse import urlsplit
from pathlib import Path
import yaml
from .schema import (
    IndicatorConfig, GroupConfig, ThresholdLevel, Settings,
)

_BASE = Path(__file__).parents[3] / "config"


def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings(path: Path | None = None) -> Settings:
    """`settings.yaml` (SMTP, 저장 경로, 수집 주기 등 전역 설정)을 로드한다.

    메일의 대시보드 링크는 서버마다 다르므로 환경변수 `STOCK_INDEX_SITE_URL`이 있으면 `site_url` 대신 쓴다.
    홈 링크는 `STOCK_INDEX_HOME_URL`, 없으면 대시보드가 하위 경로(`/stock_index/`)에 있을 때 그 서버의 첫 화면이다.
    """
    p = path or (_BASE / "settings.yaml")
    raw = _load_yaml(p)
    if os.environ.get("STOCK_INDEX_SITE_URL"):
        raw["site_url"] = os.environ["STOCK_INDEX_SITE_URL"]
    if os.environ.get("STOCK_INDEX_HOME_URL"):
        raw["home_url"] = os.environ["STOCK_INDEX_HOME_URL"]
    settings = Settings.model_validate(raw)
    if not settings.home_url:
        url = urlsplit(settings.site_url)
        if url.netloc and url.path.strip("/"):
            settings.home_url = f"{url.scheme}://{url.netloc}/"
    return settings


def load_indicators(path: Path | None = None) -> dict[str, IndicatorConfig]:
    """`indicators.yaml`의 모든 지표 정의를 {key: IndicatorConfig}로 로드한다 (on/off 무관)."""
    p = path or (_BASE / "indicators.yaml")
    raw = _load_yaml(p).get("indicators", {})
    return {k: IndicatorConfig.model_validate(v) for k, v in raw.items()}


def load_groups(path: Path | None = None) -> dict[str, GroupConfig]:
    """`groups.yaml`의 지표 묶음 정의를 {key: GroupConfig}로 로드한다."""
    p = path or (_BASE / "groups.yaml")
    raw = _load_yaml(p).get("groups", {})
    return {k: GroupConfig.model_validate(v) for k, v in raw.items()}


def load_thresholds(path: Path | None = None) -> tuple[dict[str, list[str]], dict[str, list[ThresholdLevel]]]:
    """`thresholds.yaml`을 로드해 (수신자 그룹, 지표별 임계치 목록)을 반환한다.

    Returns:
        recipients: {수신자그룹key: 이메일 목록} (예: "default", "risk_team").
        thresholds: {지표key: [ThresholdLevel, ...]}.
    """
    p = path or (_BASE / "thresholds.yaml")
    raw = _load_yaml(p)
    recipients: dict[str, list[str]] = raw.get("recipients", {})
    thresholds: dict[str, list[ThresholdLevel]] = {
        k: [ThresholdLevel.model_validate(item) for item in v]
        for k, v in raw.get("thresholds", {}).items()
    }
    return recipients, thresholds


def enabled_indicators(path: Path | None = None) -> dict[str, IndicatorConfig]:
    """`load_indicators()` 중 `enabled: true`인 지표만 걸러서 반환한다."""
    return {k: v for k, v in load_indicators(path).items() if v.enabled}
