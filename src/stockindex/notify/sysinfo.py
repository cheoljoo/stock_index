"""결과 메일에 붙이는 '실행 환경': 컴퓨터, 역할, IP, 작업 폴더, git, 실행 계정, 프로세스.

yt-watcher-later 의 `sysinfo.py` 와 같은 항목이다. 외부 서비스에 묻지 않으며, 공인 IP 는
대시보드 주소의 이름을 DNS 로 찾아 적는다. 못 얻은 항목은 '확인 못함' 으로 적고 메일은 보낸다.

    python -m stockindex.notify.sysinfo     # (src 를 PYTHONPATH 로) 메일에 들어갈 내용을 출력
"""
from __future__ import annotations

import datetime
import grp
import os
import platform
import pwd
import re
import socket
import subprocess
import sys
import urllib.parse
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
UNKNOWN = "확인 못함"


def _run(*cmd: str) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return p.stdout.strip() if p.returncode == 0 else ""
    except Exception:
        return ""


def clean_url(url: str) -> str:
    """주소에 든 계정·토큰(https://토큰@호스트/…)을 지운다."""
    return re.sub(r"^(\w+://)[^/@]*@", r"\1", url or "")


def role(service_hostnames: list[str]) -> str:
    """서비스(service)·개발(dev) 구분과 판단 근거. 환경변수 STOCK_INDEX_ROLE 이 우선한다."""
    forced = os.environ.get("STOCK_INDEX_ROLE", "").strip().lower()
    if forced in ("service", "dev"):
        return f"{forced} — 환경변수 STOCK_INDEX_ROLE={forced}"
    host = socket.gethostname()
    if host in service_hostnames:
        return f"service — 컴퓨터 이름 {host} 이(가) settings.yaml report.service_hostnames 에 있음"
    return f"dev — 컴퓨터 이름 {host} 이(가) settings.yaml report.service_hostnames 에 없음"


def addresses() -> list[str]:
    """루프백을 뺀 모든 인터페이스의 주소."""
    out = []
    for line in _run("ip", "-o", "addr", "show").splitlines():
        parts = line.split()
        if len(parts) > 3 and parts[1] != "lo" and parts[2] in ("inet", "inet6"):
            out.append(f"{parts[1]} {parts[3]}")
    return out or [f"(인터페이스 이름 모름) {a}" for a in _run("hostname", "-I").split()]


def resolved(url: str) -> str | None:
    host = urllib.parse.urlsplit(url or "").hostname
    if not host:
        return None
    ips = sorted({a[4][0] for a in socket.getaddrinfo(host, None)})
    return f"{host} → {', '.join(ips)}"


def git_info(folder: Path) -> list[str] | None:
    def git(*args: str) -> str:
        return _run("git", "-C", str(folder), *args)

    if not git("rev-parse", "--git-dir"):
        return None
    tags = git("tag", "--points-at", "HEAD").split()
    changed = len(git("status", "--porcelain", "--untracked-files=no").splitlines())
    return [str(folder),
            f"브랜치 {git('rev-parse', '--abbrev-ref', 'HEAD')} · 커밋 {git('log', '-1', '--format=%h (%H)')}"
            + (f" · 태그 {', '.join(tags)}" if tags else ""),
            git("log", "-1", "--format=%ad %an: %s", "--date=iso"),
            f"원격 {clean_url(git('remote', 'get-url', 'origin')) or '없음'}",
            f"커밋하지 않은 수정 {changed}개"]


def account() -> list[str]:
    user = pwd.getpwuid(os.getuid())
    groups = ", ".join(f"{g}({grp.getgrgid(g).gr_name})" for g in os.getgroups())
    return [f"{user.pw_name} · uid {os.getuid()} · gid {os.getgid()}({grp.getgrgid(os.getgid()).gr_name})",
            f"그룹 {groups}", f"홈 {user.pw_dir}"]


def collect(site_url: str = "", service_hostnames: list[str] | None = None,
            backup_dir: Path | None = None) -> list[tuple[str, list[str]]]:
    """[(항목, [줄, …])]. DB 백업은 공용 DB market-data-hub 저장소(backup/ 을 commit·push)다."""
    backup = backup_dir or Path(os.environ.get("MARKET_DATA_HUB_DIR") or Path.home() / "market-data-hub")
    items = [
        ("시스템", lambda: [f"{socket.gethostname()} (FQDN {socket.getfqdn()})", platform.platform(),
                          f"Python {platform.python_version()}"]),
        ("역할", lambda: role(service_hostnames or [])),
        ("IP 주소", addresses),
        ("접속 주소의 IP", lambda: resolved(site_url)),
        ("작업 폴더(cwd)", lambda: [os.getcwd()] + ([] if os.getcwd() == str(_ROOT) else [f"프로젝트 {_ROOT}"])),
        ("git (소스)", lambda: git_info(_ROOT)),
        ("git (DB 백업)", lambda: git_info(backup)),
        ("실행 계정(id)", account),
        ("프로세스", lambda: [f"PID {os.getpid()} · 부모 {os.getppid()}", " ".join(sys.argv),
                           f"{datetime.datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z (UTC%z)}"]),
    ]
    out = []
    for name, make in items:
        try:
            value = make() or UNKNOWN
        except Exception:
            value = UNKNOWN
        out.append((name, value if isinstance(value, list) else [value]))
    return out


if __name__ == "__main__":
    from stockindex.config.loader import load_settings

    s = load_settings()
    for name, lines in collect(s.site_url, s.report.service_hostnames):
        print(name)
        print(*(f"  {line}" for line in lines), sep="\n")
