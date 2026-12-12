#!/usr/bin/env python3
"""CodeArts entry point for the project's existing Huawei Cloud ECS."""
from __future__ import annotations

import argparse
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


def terraform(*args: str, capture=False):
    proc = subprocess.run(["terraform", *args], cwd=TF, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None)
    if capture:
        return json.loads(proc.stdout)


def inspect_plan(plan: dict) -> int:
    changes = [r for r in plan["resource_changes"] if r["mode"] == "managed"]
    if {r["address"] for r in changes} != MANAGED or any(
        r["change"]["actions"] not in (["create"], ["no-op"]) for r in changes
    ):
        raise ValueError("仅允许本项目新增资源。计划涉及其他资源、更新、替换或删除，请人工复核。")
    return sum(r["change"]["actions"] == ["create"] for r in changes)


def plan_services(args):
    PLAN.unlink(missing_ok=True)
    terraform("init", "-input=false", "-lockfile=readonly")
    terraform("plan", "-input=false", "-out=" + PLAN.name,
              "-var=region=" + args.region, "-var=ecs_id=" + args.ecs_id)
    count = inspect_plan(terraform("show", "-json", PLAN.name, capture=True))
    print(f"计划包含 {count} 项新增（含本地随机凭据）。尚未开通。请核对区域、规格、配额和按需费用。")


def apply_services(confirmed: bool):
    if not confirmed:
        raise ValueError("开通会产生费用。请先核对计划并明确同意，再使用 apply --confirm-cost。")
    if not PLAN.is_file() or time.time() - PLAN.stat().st_mtime > 3600:
        raise ValueError("请先用 plan 创建一小时内的开通计划。")
    count = inspect_plan(terraform("show", "-json", PLAN.name, capture=True))
    if count:
        terraform("apply", "-input=false", PLAN.name)
    PLAN.unlink()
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


def deploy(args):
    publish = args.command == "publish"
    if publish and not args.confirm_publish:
        raise ValueError("发布会切换线上版本。确认后再使用 publish --confirm-publish。")
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ("HW_", "HUAWEICLOUD_", "TF_", "GEOHAZARD_", "ICT_CLOUD_"))}
    if args.web_only:
        subprocess.run([str(ROOT / "deploy-web.command"), "--check-page"], env=env, check=True)
        print("仅验证了保留现有首页的候选版，未检查 RDS 和 DCS。")
        return
    if not (TF / "terraform.tfstate").is_file():
        raise ValueError("当前工作副本没有开通状态。请在开通资源的工作副本执行，或用 check --web-only 仅检查网站。")
    values = terraform("output", "-json", "runtime", capture=True)
    with tempfile.TemporaryDirectory(prefix="zhishao-binding-") as folder:
        binding = Path(folder) / "cloud.env"
        binding.write_text(runtime_config(values), encoding="ascii")
        binding.chmod(0o600)
        env.update(ICT_CLOUD_FILE=str(binding), ICT_CLOUD_ECS_IP=values["ecs_ip"])
        mode = "--publish-cloud" if publish else "--check-cloud"
        subprocess.run([str(ROOT / "deploy-web.command"), mode], env=env, check=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="command")
    actions.add_parser("doctor", help="仅检查本机依赖，不连接云端")
    actions.add_parser("validate", help="安装锁定的 Provider 并执行模拟测试")
    plan = actions.add_parser("plan", help="读取现有 ECS，生成按需资源计划")
    plan.add_argument("--region", required=True)
    plan.add_argument("--ecs-id", required=True)
    apply = actions.add_parser("apply", allow_abbrev=False, help="执行已核对的开通计划")
    apply.add_argument("--confirm-cost", action="store_true")
    check = actions.add_parser("check", help="上传隔离候选版并检查，不切换版本")
    check.add_argument("--web-only", action="store_true", help="跳过云服务绑定，仅检查网站")
    publish = actions.add_parser("publish", allow_abbrev=False, help="检查后切换云端应用")
    publish.add_argument("--confirm-publish", action="store_true")
    publish.set_defaults(web_only=False)
    args = parser.parse_args()
    if args.command in (None, "doctor"):
        for binary in ("terraform", "node", "npm", "ssh", "scp"):
            print(binary, "可用" if shutil.which(binary) else "未找到")
        print("SSH 目标", os.getenv("ICT_SSH_TARGET", "zhishao-fangzai"))
        print("本地 Terraform 状态", "已存在" if (TF / "terraform.tfstate").is_file() else "未找到")
    elif args.command == "validate":
        terraform("init", "-input=false", "-backend=false", "-lockfile=readonly")
        terraform("fmt", "-check")
        terraform("validate")
        terraform("test")
    elif args.command == "plan":
        plan_services(args)
    elif args.command == "apply":
        apply_services(args.confirm_cost)
    else:
        deploy(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"未完成：{exc}", file=sys.stderr)
        sys.exit(1)
