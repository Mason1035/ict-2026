#!/usr/bin/env python3
"""Start an isolated four-station demo using real local PostgreSQL and Redis."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from importlib.util import find_spec
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PAGE = "/assets/zhishao-cloud/index.html"
STATIONS = {f"MOCK-SLOPE-0{i}" for i in range(1, 5)}


def postgres_bin() -> Path:
    initdb = shutil.which("initdb")
    if initdb and Path(initdb).with_name("postgres").is_file():
        return Path(initdb).parent
    pgserver = find_spec("pgserver")
    if pgserver and pgserver.origin:
        folder = Path(pgserver.origin).parent / "pginstall/bin"
        if (folder / "postgres").is_file() and (folder / "initdb").is_file():
            return folder
    raise RuntimeError("找不到 PostgreSQL，请把 initdb 和 postgres 放入 PATH 或安装 pgserver。")


def local_ports(web_port: int) -> tuple[int, int, int]:
    # Reserve three distinct loopback ports before starting any subprocess.
    with ExitStack() as stack:
        ports = []
        for requested in (web_port, 0, 0):
            sock = stack.enter_context(socket.socket())
            sock.bind((HOST, requested))
            ports.append(sock.getsockname()[1])
        return tuple(ports)


def stop(child: subprocess.Popen) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def ready(status: dict, snapshot: dict) -> bool:
    stations = snapshot.get("stations", [])
    return (
        status.get("mode") == "local" and status.get("state") == "connected"
        and status.get("preview") is True and snapshot.get("via") == "redis"
        and len(stations) == 4 and {s.get("device_id") for s in stations} == STATIONS
        and all(len(s.get("points", [])) == 24 for s in stations)
    )


def run(folder: Path, args: argparse.Namespace) -> None:
    page = ROOT / "apps/geohazard-demo/dist" / PAGE.lstrip("/")
    if not page.is_file():
        raise RuntimeError("请先在 apps/geohazard-demo 运行 npm ci 和 npm run build。")
    if not all(find_spec(pkg) for pkg in ("redis", "psycopg", "uvicorn", "geohazard_platform")):
        raise RuntimeError("请先在当前虚拟环境安装 './platform_backend[cloud]'。")
    pg_bin = postgres_bin()
    redis_bin = shutil.which("redis-server")
    if not redis_bin:
        raise RuntimeError("找不到 redis-server，请将 Redis 可执行文件加入 PATH。")
    port, pg_port, cache_port = local_ports(args.port)
    pg_password, cache_password = secrets.token_hex(18), secrets.token_hex(18)
    password_file = folder / "init.pass"
    password_file.write_text(pg_password + "\n")
    redis_config = folder / "redis.conf"
    redis_config.write_text(f'bind {HOST}\nport {cache_port}\nrequirepass {cache_password}\nsave ""\nappendonly no\n')
    # Inherit neither production database settings nor cloud identity.
    env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "LC_ALL") if k in os.environ}
    pg = folder / "postgres"
    subprocess.run([pg_bin / "initdb", "-D", pg, "-A", "scram-sha-256", "-U", "demo",
                    "--pwfile=" + str(password_file), "--encoding=UTF8", "--locale=C"],
                   cwd=folder, env=env, stdout=subprocess.DEVNULL, check=True, timeout=60)
    password_file.unlink()
    app_env = dict(env, GEOHAZARD_CLOUD_MODE="local", GEOHAZARD_CLOUD_PREVIEW="1",
                   GEOHAZARD_DATA_DIR=str(folder / "platform"), GEOHAZARD_PORT=str(port),
                   GEOHAZARD_RESEARCH_REGISTRY=str(folder / "research.sqlite3"),
                   GEOHAZARD_DEMO="1", GEOHAZARD_ACL="off", GEOHAZARD_HOST=HOST,
                   GEOHAZARD_RDS_HOST=HOST, GEOHAZARD_RDS_PORT=str(pg_port),
                   GEOHAZARD_RDS_USER="demo", GEOHAZARD_RDS_DATABASE="postgres",
                   GEOHAZARD_RDS_PASSWORD=pg_password, GEOHAZARD_DCS_HOST=HOST,
                   GEOHAZARD_DCS_PORT=str(cache_port), GEOHAZARD_DCS_PASSWORD=cache_password,
                   PYTHONPATH=str(ROOT / "platform_backend/src") + os.pathsep + str(ROOT))
    with ExitStack() as stack:
        children = {}
        for name, cmd, child_env in (
            ("PostgreSQL", [pg_bin / "postgres", "-D", pg, "-h", HOST, "-p", str(pg_port),
                             "-c", "unix_socket_directories="], env),
            ("Redis", [redis_bin, redis_config], env),
            ("演示后端", [sys.executable, "-m", "uvicorn", "geohazard_platform.main:app",
                         "--host", HOST, "--port", str(port), "--no-proxy-headers", "--no-access-log"], app_env),
        ):
            log = stack.enter_context((folder / f"{name}.log").open("wb"))
            child = subprocess.Popen(cmd, env=child_env, cwd=folder, stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=log, start_new_session=True)
            children[name] = child
            stack.callback(stop, child)
        base = f"http://{HOST}:{port}"
        http = build_opener(ProxyHandler({}))

        def get(path):
            with http.open(base + path, timeout=3) as response:
                return response.read()

        def check_processes():
            for name, proc in children.items():
                if proc.poll() is not None:
                    raise RuntimeError(f"{name} 意外退出，请检查依赖版本和端口。")

        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            check_processes()
            try:
                status = json.loads(get("/api/v1/health"))["cloud"]
                snapshot = json.loads(get("/api/v1/dashboard?include_cloud=true"))["cloud"]
                if ready(status, snapshot) and get(PAGE) == page.read_bytes():
                    break
            except (OSError, KeyError, ValueError):
                pass
            time.sleep(0.4)
        else:
            raise RuntimeError("未能验证四站归档、缓存命中与页面，请检查本机服务。")
        print("本机联调通过 · PostgreSQL 已归档 · Redis 命中 · 4 站各 24 条摘要", flush=True)
        print("仅使用临时演示数据，未连接华为云托管实例。", flush=True)
        if args.check:
            return
        print(f"演示页面 {base}{PAGE}\n按 Ctrl+C 停止并清理本次临时数据。", flush=True)
        if args.open:
            import webbrowser
            webbrowser.open(base + PAGE)
        while True:
            check_processes()
            time.sleep(1)


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="网页端口，默认自动选择")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="验收通过后立即关闭")
    mode.add_argument("--open", action="store_true", help="就绪后打开默认浏览器")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")
    os.umask(0o077)
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    try:
        with tempfile.TemporaryDirectory(prefix="zhishao-demo-") as temp:
            run(Path(temp), args)
    except KeyboardInterrupt:
        print("演示已结束。")
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"本机演示未完成：{error}")
