"""일일 결과 보고(HTML 메일) 테스트 — 메일은 보내지 않는다."""
from stockindex.notify import report
from stockindex.storage import db as _db


def test_mask_secrets(monkeypatch):
    monkeypatch.setenv("KRX_PW", "s3cret-value")
    monkeypatch.setenv("KRX_ID", "someuser")
    monkeypatch.setenv("PSNCS_PORT", "2222")                # 비밀 이름이 아니면 그대로 둔다
    out = report.mask_secrets("id=someuser pw=s3cret-value port=2222")
    assert out == "id=*** pw=*** port=2222"


def test_pwd_variables_are_not_secrets(monkeypatch):
    # cron 에서는 OLDPWD 가 홈 폴더라, PW 가 이름에 들었다고 가리면 메일의 경로가 ***로 바뀐다
    monkeypatch.setenv("OLDPWD", "/home/someone")
    monkeypatch.setenv("PWD", "/home/someone/project")
    monkeypatch.setenv("KRX_PW", "s3cret-value")
    assert report.mask_secrets("/home/someone/project s3cret-value") == "/home/someone/project ***"


def test_home_link_follows_the_dashboard_server(monkeypatch):
    from stockindex.config.loader import load_settings

    monkeypatch.delenv("STOCK_INDEX_HOME_URL", raising=False)
    monkeypatch.setenv("STOCK_INDEX_SITE_URL", "http://example.test:8080/stock_index/")
    assert load_settings().home_url == "http://example.test:8080/"
    monkeypatch.setenv("STOCK_INDEX_SITE_URL", "http://localhost:8501")      # 대시보드만 있는 주소
    assert load_settings().home_url == ""
    monkeypatch.setenv("STOCK_INDEX_HOME_URL", "http://home.test/")
    assert load_settings().home_url == "http://home.test/"


def test_screen_diff_added_removed(tmp_path):
    db = str(tmp_path / "m.db")
    _db.init_db(db)
    import sqlite3
    with sqlite3.connect(db) as c:
        for d, tickers in (("2026-01-01", ["A", "B"]), ("2026-01-02", ["B", "C"])):
            c.execute("INSERT INTO screen_runs(snapshot_date, universe_size, is_full_kospi200) VALUES (?,?,?)", (d, 201, 1))
            for t in tickers:
                c.execute("INSERT INTO investor_flow_screen(ticker, name, snapshot_date) VALUES (?,?,?)", (t, t, d))
    diff = report._screen_diff(db, "screen_runs", "investor_flow_screen")
    assert [r["name"] for r in diff["added"]] == ["C"]
    assert [r["name"] for r in diff["removed"]] == ["A"]
    assert diff["prev_date"] == "2026-01-01" and diff["count"] == 2


def test_render_has_dark_and_light_theme_and_escapes():
    ctx = dict(ok=False, now="n", host="h", elapsed_min=1.0, indicators=[], alerts=[], flow=None, own=None,
               problems=["Traceback <boom>"], krx_calls=0, openapi_calls=0, krx_stop=None, head="abc",
               commits=[], dirty=[], site_url="")
    html = report.render_html(ctx)
    assert "prefers-color-scheme: dark" in html and 'content="light dark"' in html
    assert "실패" in html and "&lt;boom&gt;" in html


def test_krx_block_is_shown_in_subject_and_title():
    reason = "KRX 접속이 차단됨 — 2026-12-01 21:51까지 호출하지 않습니다"
    assert report._krx_blocked(reason, "")
    assert report._krx_blocked(None, f"[screener] ⚠️ KRX 조회 중단 — {reason}")   # 실행 중에만 차단이었던 경우
    assert not report._krx_blocked("하루 KRX 호출 상한(1500회)에 도달", "[done]")
    assert not report._krx_blocked("Open API 사용 불가", "")
    ctx = dict(ok=True, now="n", host="h", elapsed_min=1.0, indicators=[], alerts=[], flow=None, own=None,
               problems=[], krx_calls=0, openapi_calls=0, krx_stop=reason, krx_blocked=True, head="abc",
               commits=[], dirty=[], site_url="")
    assert "일일 수집 성공 · KRX 차단 —" in report._subject(ctx)
    assert ">KRX 차단</span></h1>" in report.render_html(ctx)
    assert "KRX 차단" not in report._subject({**ctx, "krx_blocked": False})


def test_environment_items_in_mail(monkeypatch):
    from stockindex.notify import sysinfo

    monkeypatch.setenv("STOCK_INDEX_ROLE", "service")
    items = dict(sysinfo.collect("http://localhost/x", [], backup_dir=report._ROOT / "no-such-dir"))
    assert list(items) == ["시스템", "역할", "IP 주소", "접속 주소의 IP", "작업 폴더(cwd)", "git (소스)",
                           "git (DB 백업)", "실행 계정(id)", "프로세스"]
    assert items["역할"][0].startswith("service") and items["git (DB 백업)"] == [sysinfo.UNKNOWN]
    assert sysinfo.clean_url("https://tok@github.com/a/b.git") == "https://github.com/a/b.git"
    ctx = dict(ok=True, now="n", host="h", elapsed_min=1.0, indicators=[], alerts=[], flow=None, own=None,
               problems=[], krx_calls=0, openapi_calls=0, krx_stop=None, head="abc", commits=[], dirty=[],
               site_url="", environment=list(items.items()))
    assert "실행 환경" in report.render_html(ctx)
    # 계정 이름은 실행 환경 칸에서만 보이고, 비밀번호는 거기서도 가린다
    monkeypatch.setenv("SOME_ID", "account-name")
    monkeypatch.setenv("SOME_PW", "pass-word-1")
    html = report.render_html({**ctx, "head": "account-name",
                               "environment": [("프로세스", ["account-name pass-word-1"])]})
    assert "account-name ***" in html and "현재 *** ·" in html and "pass-word-1" not in html


def test_report_is_built_without_hub(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("market-data-hub 가 필요합니다")

    monkeypatch.setattr(report, "load_all_series", broken)
    monkeypatch.setattr(report.foreign_flow, "cached_net", broken)
    ctx = report.build_context("Traceback (most recent call last):", False, 1.0)
    assert ctx["indicators"] == [] and ctx["foreign"] is None
    assert "지표" in ctx["problems"][0] and "market-data-hub" in ctx["problems"][0]
    assert "실패" in report.render_html(ctx)


def test_monthly_indicators_compare_one_month():
    from stockindex.config.loader import load_thresholds

    _, thresholds = load_thresholds()
    for key in ("us_fed_rate", "jp_10y_rate", "eu_10y_rate", "kr_base_rate", "us_unemployment"):
        assert [lv.condition.window for lv in thresholds[key] if lv.condition.op == "pct_change"] in ([1, 1], [1])
    assert [lv.condition.window for lv in thresholds["us_10y_rate"] if lv.condition.op == "pct_change"] == [30, 30]


def test_problem_lines_name_the_indicator():
    log = """[collector] fetching gold (GC=F) via yfinance...
  -> 12 rows, latest=1.0
[collector] fetching nps_portfolio (nps) via portfolio...
  -> empty (no data returned)
[mailer] SMTP password env 'SMTP_PASSWORD' not set — skipping mail
"""
    assert report._problem_lines(log) == [
        "nps_portfolio: -> empty (no data returned)",
    ]
