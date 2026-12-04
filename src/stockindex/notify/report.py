"""`run_daily.py` 실행 결과를 HTML 메일(로그 첨부)로 보고한다.

"변경된 것"의 기준
- 지표: 직전 관측값 대비 등락, 지난 보고 이후 새 데이터가 들어왔는지(`data/last_report.json`)
- 스크리너: 직전 실행일 대비 새로 들어온 종목 / 빠진 종목
- 임계치 알림: 오늘 새로 도달한 항목
- 코드: 지난 보고 이후 커밋

메일/첨부에 들어가는 모든 텍스트는 `.env`의 비밀값을 `***`로 가린다.
"""
from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import subprocess
from datetime import date, datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from stockindex.config.loader import load_indicators, load_settings
from stockindex.core import foreign_flow
from stockindex.core.collector import load_all_series
from stockindex.storage import hub as _hub
from stockindex.notify import mailer, sysinfo
from stockindex.providers import krx_openapi, krx_provider

_ROOT = Path(__file__).resolve().parents[3]
_TMPL_DIR = Path(__file__).parent / "templates"
# PW 는 이름의 한 토큰일 때만 (KRX_PW). PWD·OLDPWD(cron 에서는 홈 폴더)까지 가리면 경로가 가려진다.
_PW = r"(?:^|_)PW(?:_|$)"
_SECRET_NAME = re.compile(rf"PASS|{_PW}|KEY|TOKEN|SECRET|_ID$|USERNAME|SENDER")
# "실행 환경" 칸에서는 계정 이름은 보여 주고(요청한 항목이다) 비밀번호·키·토큰만 가린다.
_CREDENTIAL_NAME = re.compile(rf"PASS|{_PW}|KEY|TOKEN|SECRET")
_ENV_CARD = re.compile(r"(<!--env-->.*?<!--/env-->)", re.S)
_PROBLEM = re.compile(r"⚠|⛔|Traceback|Error|ERROR|실패|FAIL|empty \(no data|not set")


# 확인 목록에서 뺄 줄. 메일 비밀번호가 없으면 이 보고 메일 자체를 보낼 수 없으므로,
# 보고서에 이 줄이 남는 것은 지난 로그를 다시 보낼 때뿐이다.
_IGNORED = ("[mailer] SMTP password env", "[mailer] Would send to")


def mask_secrets(text: str, names: re.Pattern = _SECRET_NAME) -> str:
    """이름이 비밀번호·키·토큰·계정으로 보이는 환경변수의 값을 가린다."""
    values = {v for k, v in os.environ.items() if names.search(k) and len(v) >= 4}
    for v in sorted(values, key=len, reverse=True):
        text = text.replace(v, "***")
    return text


def _query(db_path: str, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            return conn.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def _indicator_rows(previous: dict) -> list[dict]:
    names = {k: c.display_name for k, c in load_indicators().items()}
    rows = []
    for key, s in load_all_series().items():
        if key not in names:        # ROIC 종목별 시계열 등 등록 지표가 아닌 것은 제외
            continue
        s = s.dropna()
        if s.empty:
            continue
        last, last_date = float(s.iloc[-1]), str(s.index[-1])[:10]
        prev = float(s.iloc[-2]) if len(s) > 1 else None
        pct = (last - prev) / abs(prev) * 100 if prev else None
        rows.append({"key": key, "name": names[key], "date": last_date, "value": last,
                     "pct": pct, "is_new": bool(previous) and previous.get(key) != [last_date, last]})
    return sorted(rows, key=lambda r: abs(r["pct"] or 0), reverse=True)


def _screen_diff(db_path: str, runs_table: str, rows_table: str) -> dict | None:
    """직전 실행일과 비교한 스크리너 변화."""
    runs = _query(db_path, f"SELECT * FROM {runs_table} ORDER BY snapshot_date DESC LIMIT 2")
    if not runs:
        return None

    def rows_of(d):
        return {r["ticker"]: dict(r) for r in
                _query(db_path, f"SELECT * FROM {rows_table} WHERE snapshot_date = ?", (d,))}

    cur = rows_of(runs[0]["snapshot_date"])
    prev = rows_of(runs[1]["snapshot_date"]) if len(runs) > 1 else {}
    return {
        "date": runs[0]["snapshot_date"],
        "prev_date": runs[1]["snapshot_date"] if len(runs) > 1 else None,
        "universe": runs[0]["universe_size"],
        "full": bool(runs[0]["is_full_kospi200"]),
        "count": len(cur), "prev_count": len(prev),
        "added": [cur[t] for t in cur if t not in prev],
        "removed": [prev[t] for t in prev if t not in cur],
        "rows": list(cur.values()),
    }


def _problem_lines(log_text: str) -> list[str]:
    """로그에서 확인이 필요한 줄. 수집 결과 줄에는 지표 이름이 없으므로 바로 앞 지표를 붙인다."""
    found, key = [], None
    for line in (ln.strip() for ln in log_text.splitlines()):
        m = re.match(r"\[collector\] fetching (\S+)", line)
        if m:
            key = m.group(1)
        elif _PROBLEM.search(line) and not line.startswith(_IGNORED):
            found.append(f"{key}: {line}" if key and line.startswith("->") else line)
    return list(dict.fromkeys(found))[:30]


def _foreign_flow(min_days: int) -> dict | None:
    """외국인 매매 시작점: KOSPI 전체 상태와 가장 최근 거래일에 새로 시작한 종목."""
    market = foreign_flow.current_state(foreign_flow.cached_net(foreign_flow.MARKET), min_days)
    rows = foreign_flow.scan_cached(krx_provider.cached_kospi200(), min_days)
    if not market and not rows:
        return None
    latest = max((r["as_of"] for r in rows), default=None)
    new = sorted((r for r in rows if r["new"] and r["as_of"] == latest), key=lambda r: abs(r["total"]), reverse=True)
    return {"market": market, "as_of": latest, "min_days": min_days, "count": len(rows),
            "buy": [r for r in new if r["state"] == foreign_flow.BUYING],
            "sell": [r for r in new if r["state"] == foreign_flow.SELLING]}


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(_ROOT), *args], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:
        return ""


def _state_path() -> Path:
    return _ROOT / "data" / "last_report.json"


def _calls(path: Path) -> int:
    try:
        st = json.loads(path.read_text())
        return st["calls"] if st["date"] == date.today().isoformat() else 0
    except Exception:
        return 0


def _krx_blocked(stop: str | None, log_text: str) -> bool:
    """KRX 웹(data.krx.co.kr)이 차단됐는지. 지금 차단 중이거나, 이번 실행 로그에 차단이 찍혔으면 참."""
    return "차단" in (stop or "") or "KRX 접속이 차단됨" in log_text or "접속 제한 감지" in log_text


def _subject(ctx: dict) -> str:
    status = "성공" if ctx["ok"] else "실패"
    if ctx["krx_blocked"]:
        status += " · KRX 차단"
    if any("코드 점검 필요" in line for line in ctx["problems"]):
        status += " · 코드 점검 필요"
    return (f"[stock_index] {date.today()} 일일 수집 {status} — 알림 {len(ctx['alerts'])}건"
            + (f", 확인 필요 {len(ctx['problems'])}줄" if ctx["problems"] else ""))


def _safe(errors: list[str], what: str, make, default):
    """보고서의 한 부분을 만들지 못해도 메일은 보낸다 (공용 DB hub 가 없거나 고장난 경우 등)."""
    try:
        return make()
    except Exception as error:
        errors.append(f"⚠ 보고서의 {what} 부분을 만들지 못했습니다: {type(error).__name__}: {str(error)[:200]}")
        return default


def build_context(log_text: str, ok: bool, elapsed: float | None) -> dict:
    settings = load_settings()
    db = settings.storage.db_path
    try:
        previous = json.loads(_state_path().read_text(encoding="utf-8"))
    except Exception:
        previous = {}

    flow = _screen_diff(db, "screen_runs", "investor_flow_screen")
    if flow:
        for key in ("rows", "added", "removed"):
            flow[key].sort(key=lambda r: max(r["twin_buy_streak"], r["twin_sell_streak"], r["foreign_only_buy_streak"]),
                           reverse=True)
    own = _screen_diff(db, "ownership_screen_runs", "ownership_screen")
    if own:
        for key in ("rows", "added", "removed"):
            own[key].sort(key=lambda r: r["change_pct_points"], reverse=True)

    head = _git("rev-parse", "--short", "HEAD")
    old_head = previous.get("head")
    commits = _git("log", "--oneline", f"{old_head}..HEAD") if old_head else _git("log", "--oneline", "-3")
    cache = _ROOT / "data" / "krx_cache"
    errors: list[str] = []
    indicators = _safe(errors, "지표", lambda: _indicator_rows(previous.get("series", {})), [])
    foreign = _safe(errors, "외국인 매매 시작점", lambda: _foreign_flow(settings.screener.foreign_start_days), None)
    krx_stop = _safe(errors, "KRX 상태", lambda: krx_provider.stop_reason()
                     or (None if krx_openapi.available() else "Open API 사용 불가"), None)
    environment = _safe(errors, "실행 환경",
                        lambda: sysinfo.collect(settings.site_url, settings.report.service_hostnames), [])
    return {
        "ok": ok,
        "now": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "host": socket.gethostname(),
        "elapsed_min": None if elapsed is None else round(elapsed / 60, 1),
        "indicators": indicators,
        "previous_series": previous.get("series", {}),
        "alerts": [dict(r) for r in _query(
            db, "SELECT indicator, level, value FROM alert_history WHERE triggered_date = ?",
            (date.today().isoformat(),))],
        "flow": flow,
        "foreign": foreign,
        "own": own,
        "krx_calls": _safe(errors, "KRX 호출 수", lambda: _hub.krx_web().calls_today(), 0),
        "openapi_calls": _safe(errors, "Open API 호출 수", krx_openapi.calls_today, 0),
        "krx_stop": krx_stop,
        "krx_blocked": _krx_blocked(krx_stop, log_text),
        "problems": errors + _problem_lines(log_text),       # errors 가 다 모인 뒤에
        "head": head,
        "commits": commits.splitlines()[:15],
        "dirty": [ln for ln in _git("status", "--porcelain").splitlines()][:15],
        "site_url": settings.site_url,
        "home_url": settings.home_url,
        "environment": environment,
    }


def render_html(ctx: dict) -> str:
    env = Environment(loader=FileSystemLoader(str(_TMPL_DIR)), autoescape=True)
    parts = _ENV_CARD.split(env.get_template("daily_report.html.j2").render(**ctx))
    # split 의 홀수 번째 조각이 실행 환경 칸이다
    return "".join(mask_secrets(p, _CREDENTIAL_NAME if i % 2 else _SECRET_NAME) for i, p in enumerate(parts))


def _save_state(ctx: dict) -> None:
    _state_path().write_text(json.dumps({
        "head": ctx["head"],
        # 지표를 읽지 못한 날에는 직전 값을 남겨 다음 보고의 "새 데이터" 비교가 이어지게 한다
        "series": {r["key"]: [r["date"], r["value"]] for r in ctx["indicators"]} or ctx.get("previous_series", {}),
    }), encoding="utf-8")


def send_report(log_text: str, ok: bool = True, elapsed: float | None = None, send: bool = True) -> Path:
    """보고서를 만들어 메일로 보낸다. 만든 HTML은 `logs/last_report.html`에도 남긴다.

    `send=False`면 파일만 만든다. 발송에 실패하면 예외를 던진다.
    """
    settings = load_settings()
    log_text = mask_secrets(log_text)
    ctx = build_context(log_text, ok, elapsed)
    html = render_html(ctx)
    out = _ROOT / "logs" / "last_report.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    if not (send and settings.report.enabled and settings.report.to):
        return out

    password = mailer.smtp_password(settings.smtp)
    if not password:
        raise RuntimeError("SMTP 비밀번호가 없습니다 (SMTP_PASSWORD 또는 GMAIL_APP_PASSWORD)")

    msg = MIMEMultipart("mixed")
    msg["Subject"] = _subject(ctx)
    msg["From"] = settings.smtp.from_
    msg["To"] = ", ".join(settings.report.to)
    msg.attach(MIMEText(html, "html", "utf-8"))
    att = MIMEApplication(log_text.encode("utf-8"), _subtype="octet-stream")
    att.add_header("Content-Disposition", "attachment", filename=f"run_daily_{date.today():%Y%m%d}.log")
    msg.attach(att)
    mailer.deliver(settings.smtp, password, settings.report.to, msg)
    _save_state(ctx)
    print(f"[report] 결과 메일 발송: {msg['Subject']}")
    return out
