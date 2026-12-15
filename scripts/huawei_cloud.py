#!/usr/bin/env python3
"""智哨防灾 · 码道与 Codex 共用的华为云开通、候选验收和发布入口。"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from http.client import HTTPException, HTTPSConnection
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TF = ROOT / "deploy/huaweicloud/terraform"
PLAN = TF / "services.tfplan"
NETWORKS = [IPv4Network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
MANAGED = {
    "huaweicloud_networking_secgroup.pg", "huaweicloud_networking_secgroup_rule.web_to_pg",
    "huaweicloud_rds_instance.pg", "huaweicloud_rds_pg_database.app",
    "huaweicloud_rds_pg_account.app", "huaweicloud_dcs_instance.redis",
    *(f'random_password.credential["{key}"]' for key in ("admin", "app", "redis")),
}


def terraform(*args: str, capture=False, quiet=False):
    # Do not stream provider responses, IPs, state or credentials to the agent.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("TF_LOG", "TF_CLI_ARGS", "TF_DATA_DIR", "TF_WORKSPACE"))}
    try:
        proc = subprocess.run(["terraform", *args], cwd=TF, check=True, text=True, env=env,
                              stdout=subprocess.PIPE if capture or quiet else None,
                              stderr=subprocess.PIPE if capture or quiet else None)
    except subprocess.CalledProcessError as error:
        if not (capture or quiet):
            raise
        reason = (error.stderr or "").lower()
        hints = [
            (("unauthorized", "authentication", "credential", "401"), "核对本机华为云身份和临时凭据有效期。"),
            (("403", "forbidden", "permission"), "核对目标区域的 ECS、VPC、RDS 和 DCS 查询或操作权限。"),
            (("未唯一匹配", "网卡"), "核对 ECS 网卡，多网卡时指定 TF_VAR_ecs_private_ip。"),
            (("在售", "没有匹配", "flavor"), "核对可用区、数据库版本和在售规格。"),
            (("locked", "acquiring the state lock"), "当前环境正在执行其他任务，请等待原任务结束。"),
            (("timeout", "connect", "resolve"), "检查华为云 API 或 Provider 仓库的网络连接。"),
        ]
        hint = next((message for keys, message in hints if any(k in reason for k in keys)),
                    "在可信终端核对环境、区域和参数，勿公开原始日志。")
        if args[0] == "apply":
            hint += "可能已产生费用，请先核对原目录状态和控制台，禁止直接重试。"
        raise ValueError(f"Terraform {args[0]} 失败。{hint}") from None
    if capture:
        return json.loads(proc.stdout)


def inspect_plan(plan: dict) -> int:
    changes = [r for r in plan["resource_changes"] if r["mode"] == "managed"]
    if {r["address"] for r in changes} != MANAGED or any(
        r["change"]["actions"] not in (["create"], ["no-op"]) for r in changes
    ):
        raise ValueError("仅允许本项目新增资源。计划涉及其他资源、更新、替换或删除，请人工复核。")
    return sum(r["change"]["actions"] == ["create"] for r in changes)


def inventory(plan: dict) -> dict:
    result = plan.get("planned_values", {}).get("outputs", {}).get("inventory", {}).get("value")
    if not result or not all(type(result.get(k)) is int and result[k] >= 0 for k in ("postgresql", "redis")):
        raise ValueError("没有取得同 VPC 的完整盘点结果，不能将查询失败视为没有实例。")
    if not all(type(result.get(k)) is bool for k in ("pg_conflict", "redis_conflict")):
        raise ValueError("无法判定是否存在同名实例。请重新盘点。")
    print(f"区域 {result['region']}，ECS 可用区 {result['ecs_zone']}，计划可用区 {result['service_zone']}。")
    print(f"当前身份在该 VPC 可见 PostgreSQL {result['postgresql']} 个，Redis {result['redis']} 个。")
    return result


def review(plan: dict) -> int:
    count = inspect_plan(plan)
    result = inventory(plan)
    changes = {r["address"]: r["change"] for r in plan["resource_changes"] if r["mode"] == "managed"}
    for name, addr, key in (("RDS", "huaweicloud_rds_instance.pg", "pg_conflict"),
                            ("DCS", "huaweicloud_dcs_instance.redis", "redis_conflict")):
        if result[key] and changes[addr]["actions"] == ["create"]:
            raise ValueError(f"VPC 已有本项目同名 {name}，请回到原开通目录核对状态，避免重复购买。")
    pg = changes["huaweicloud_rds_instance.pg"]["after"]
    redis = changes["huaweicloud_dcs_instance.redis"]["after"]
    if pg["charging_mode"] != "postPaid" or redis["charging_mode"] != "postPaid":
        raise ValueError("仅支持按需开通。")
    print(f"按需单机 RDS PostgreSQL {pg['db'][0]['version']} · {pg['flavor']} · "
          f"{pg['volume'][0]['size']} GB {pg['volume'][0]['type']}。")
    print(f"按需单机 DCS Redis {redis['engine_version']} · {redis['flavor']} · {redis['capacity']} GB。")
    return count


@contextmanager
def planning_lock():
    # Avoids a second terminal replacing an approved plan during review/apply.
    with (TF / ".services.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise ValueError("另一个终端正在处理开通计划。") from None
        yield


def plan_services(args):
    read_only = args.command == "inventory"
    if not read_only:
        PLAN.unlink(missing_ok=True)
    terraform("init", "-input=false", "-lockfile=readonly", quiet=True)
    targets = ["-target=data.huaweicloud_rds_instances.existing",
               "-target=data.huaweicloud_dcs_instances.existing"] if read_only else []
    with tempfile.TemporaryDirectory(dir=TF, prefix=".planning-") as folder:
        path = Path(folder) / "preview.tfplan"
        terraform("plan", "-input=false", "-no-color", "-out=" + str(path), *targets,
                  "-var=region=" + args.region, "-var=ecs_id=" + args.ecs_id, quiet=True)
        data = terraform("show", "-json", str(path), capture=True)
        if read_only:
            result = inventory(data)
            if result["pg_conflict"] or result["redis_conflict"]:
                print("发现本项目同名实例。请核对原开通目录和授权范围。")
            print("只读盘点完成，没有保存可执行计划，没有创建资源。")
            return
        count = review(data)
        if count:
            path.replace(PLAN)
            print(f"计划包含 {count} 项新增（含本地随机凭据）。尚未开通。请核对配额和按需费用。")
        else:
            print("无新增资源，无需付费创建。可用 check 验收。")


def plan_is_current() -> bool:
    if not PLAN.is_file():
        return False
    modified = PLAN.stat().st_mtime
    age = time.time() - modified
    # NTFS can timestamp a new file just ahead of the last Windows clock tick.
    # Recheck after the tick rather than accepting future-dated plans.
    if -0.1 <= age < 0:
        time.sleep(0.1)
        age = time.time() - modified
    return 0 <= age <= 3600


def apply_services(confirmed: bool):
    if not confirmed:
        raise ValueError("开通会产生费用。请先核对计划并明确同意，再使用 apply --confirm-cost。")
    if not plan_is_current():
        raise ValueError("请先用 plan 创建一小时内的开通计划。")
    count = review(terraform("show", "-json", PLAN.name, capture=True))
    try:
        if count:
            terraform("apply", "-input=false", PLAN.name, quiet=True)
    finally:
        PLAN.unlink(missing_ok=True)
    print("开通计划已处理。下一步执行 check 验证内网读写，尚未发布。")


def runtime_config(values: dict) -> str:
    # No root password, provider keys or arbitrary environment variables enter the bundle.
    for field in ("ecs_ip", "pg_host", "dcs_host"):
        ip = IPv4Address(values[field])
        if not any(ip in network for network in NETWORKS):
            raise ValueError("只支持项目 VPC 内网 IPv4 地址。")
    if not 1 <= int(values["dcs_port"]) <= 65535:
        raise ValueError("DCS 端口无效。")
    for field in ("pg_pass", "dcs_pass"):
        if not re.fullmatch(r"[A-Za-z0-9_!-]{24,32}", values[field]):
            raise ValueError("云服务凭据格式不匹配，请核对 Terraform 状态。")
    if (values["pg_user"], values["pg_db"]) != ("zhishao_app", "zhishao_demo"):
        raise ValueError("仅允许项目的专用数据库和应用账号。")
    config = {
        "GEOHAZARD_CLOUD_MODE": "huaweicloud",
        "GEOHAZARD_RDS_HOST": values["pg_host"], "GEOHAZARD_RDS_USER": values["pg_user"],
        "GEOHAZARD_RDS_DATABASE": values["pg_db"], "GEOHAZARD_RDS_PASSWORD": values["pg_pass"],
        "GEOHAZARD_DCS_HOST": values["dcs_host"], "GEOHAZARD_DCS_PORT": int(values["dcs_port"]),
        "GEOHAZARD_DCS_PASSWORD": values["dcs_pass"],
    }
    return "".join(f"{key}={value}\n" for key, value in config.items())


def public_get(path: str) -> tuple[int, bytes]:
    conn = HTTPSConnection("123.249.30.2", timeout=10)
    try:
        conn.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = conn.getresponse()
        return response.status, response.read(4 * 1024 * 1024)
    except (OSError, HTTPException):
        raise ValueError("无法完成公网 HTTPS 读取，请核对网络、证书和站点状态。") from None
    finally:
        conn.close()


def site_status():
    home, _ = public_get("/")
    health_code, body = public_get("/api/v1/health")
    if home != 200 or health_code != 200 or json.loads(body).get("status") != "ok":
        raise ValueError(f"公网首页 HTTP {home}，健康接口 HTTP {health_code}，未通过网站检查。")
    print("公网首页和健康接口正常。")
    cloud = json.loads(body).get("cloud") or {}
    page_code, page = public_get("/assets/zhishao-cloud/index.html")
    if page_code == 404:
        print("独立云服务页尚未发布。无法据此判断账户中是否已有实例。")
        return
    if page_code != 200 or "云服务与四站观测".encode() not in page:
        raise ValueError(f"独立云服务页未通过校验（HTTP {page_code}）。")
    if cloud.get("mode") != "huaweicloud" or cloud.get("preview") is not False:
        print("独立页面可访问，未确认正式华为云服务绑定。")
        return
    code, body = public_get("/api/v1/dashboard?include_cloud=true")
    snapshot = (json.loads(body).get("cloud") or {}) if code == 200 else {}
    stations = snapshot.get("stations") or []
    if (cloud.get("state") != "connected" or snapshot.get("via") != "redis" or len(stations) != 4
            or {s.get("device_id") for s in stations if s.get("points")} != {f"MOCK-SLOPE-0{i}" for i in range(1, 5)}):
        raise ValueError("页面已发布，但正式云服务四站归档与 Redis 读回未通过。")
    print("正式版报告华为云模式已连接，四站读回且 Redis 命中。")


def deploy(args):
    publish = args.command == "publish"
    if publish and not args.confirm_publish:
        raise ValueError("发布会切换线上版本。确认后再使用 publish --confirm-publish。")
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ("HW_", "HUAWEICLOUD_", "TF_", "GEOHAZARD_", "ICT_CLOUD_"))}
    if args.command == "package-check":
        subprocess.run([str(ROOT / "deploy-web.command"), "--package-page"], env=env, check=True)
        return
    if args.web_only:
        mode = "--publish-page" if publish else "--check-page"
        subprocess.run([str(ROOT / "deploy-web.command"), mode], env=env, check=True)
        print("已发布网站，未绑定 RDS 和 DCS。" if publish else "仅验证了保留现有首页的候选版，未检查 RDS 和 DCS。")
        return
    if not (TF / "terraform.tfstate").is_file():
        raise ValueError("当前工作副本没有开通状态。请在开通资源的工作副本执行，或用 check --web-only 仅检查网站。")
    values = terraform("output", "-json", "runtime", capture=True)
    with tempfile.TemporaryDirectory(prefix="zhishao-binding-") as folder:
        binding = Path(folder) / "cloud.env"
        with binding.open("x", encoding="ascii", newline="\n") as stream:
            if os.name != "nt":
                os.fchmod(stream.fileno(), 0o600)
            stream.write(runtime_config(values))
        env.update(ICT_CLOUD_FILE=str(binding), ICT_CLOUD_ECS_IP=values["ecs_ip"])
        mode = "--publish-cloud" if publish else "--check-cloud"
        subprocess.run([str(ROOT / "deploy-web.command"), mode], env=env, check=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="command")
    actions.add_parser("doctor", help="仅检查本机依赖，不连接云端")
    actions.add_parser("status", help="仅用公开 HTTPS 检查网站、云服务页和四站读回")
    actions.add_parser("validate", help="安装锁定的 Provider 并执行模拟测试")
    for verb, help_text in (("inventory", "只读盘点现有 ECS 同 VPC 的 PostgreSQL 和 Redis"),
                            ("plan", "读取现有 ECS，生成按需资源计划")):
        plan = actions.add_parser(verb, help=help_text, allow_abbrev=False)
        plan.add_argument("--region", required=True)
        plan.add_argument("--ecs-id", required=True)
    apply = actions.add_parser("apply", allow_abbrev=False, help="执行已核对的开通计划")
    apply.add_argument("--confirm-cost", action="store_true")
    actions.add_parser("package-check", allow_abbrev=False, help="仅本地构建 CloudShell 网站验收包，不连接 SSH")
    check = actions.add_parser("check", allow_abbrev=False, help="上传隔离候选版并检查，不切换版本")
    check.add_argument("--web-only", action="store_true", help="跳过云服务绑定，仅检查网站")
    publish = actions.add_parser("publish", allow_abbrev=False, help="检查后切换云端应用")
    publish.add_argument("--confirm-publish", action="store_true")
    publish.add_argument("--web-only", action="store_true", help="仅发布网站，不绑定付费服务")
    args = parser.parse_args()
    if args.command in (None, "doctor"):
        for binary in ("terraform", "node", "npm", "ssh", "scp"):
            print(binary, "可用" if shutil.which(binary) else "未找到")
        target = os.getenv("ICT_SSH_TARGET", "zhishao-fangzai")
        print("SSH 目标", target if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]*", target) else "格式不正确")
        configured = (os.getenv("HW_ACCESS_KEY") and os.getenv("HW_SECRET_KEY")) or os.getenv("HW_SHARED_CONFIG_FILE")
        print("华为云身份环境变量", "已配置，未联网验证" if configured else "未设置，其他认证方式需实际盘点验证")
        print("本地 Terraform 状态", "已存在" if (TF / "terraform.tfstate").is_file() else "未找到")
    elif args.command == "status":
        site_status()
    elif args.command == "validate":
        terraform("init", "-input=false", "-backend=false", "-lockfile=readonly")
        terraform("fmt", "-check")
        terraform("validate")
        terraform("test")
    elif args.command in ("inventory", "plan", "apply"):
        with planning_lock():
            if args.command == "apply":
                apply_services(args.confirm_cost)
            else:
                plan_services(args)
    else:
        deploy(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"未完成：{exc}", file=sys.stderr)
        sys.exit(1)
