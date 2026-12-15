"""The discovery path is read-only, and plans never include a second purchase."""
from argparse import Namespace
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import huawei_cloud as cli


def sample_plan():
    info = dict(region="cn-north-4", ecs_zone="cn-north-4g", service_zone="cn-north-4g",
                postgresql=1, redis=0, pg_conflict=False, redis_conflict=False)
    services = {
        "huaweicloud_rds_instance.pg": dict(charging_mode="postPaid", flavor="rds.pg.n1.large.2",
                                            db=[{"version": "15"}], volume=[{"size": 40, "type": "CLOUDSSD"}]),
        "huaweicloud_dcs_instance.redis": dict(charging_mode="postPaid", flavor="redis.single",
                                                engine_version="6.0", capacity=0.125),
    }
    return {
        "planned_values": {"outputs": {"inventory": {"value": info}}},
        "resource_changes": [
            {"mode": "managed", "address": addr,
             "change": {"actions": ["create"], "after": services.get(addr, {})}}
            for addr in cli.MANAGED
        ]
    }


@pytest.fixture
def planning(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "TF", tmp_path)
    monkeypatch.setattr(cli, "PLAN", tmp_path / "services.tfplan")
    data = sample_plan()
    calls = []

    def terraform(*args, **kwargs):
        calls.append(args)
        if args[0] == "plan":
            out = next(opt.removeprefix("-out=") for opt in args if opt.startswith("-out="))
            Path(out).write_text("private-plan-content")
        if args[0] == "show":
            return data
        assert kwargs["quiet"]

    monkeypatch.setattr(cli, "terraform", terraform)
    return data, calls


def request_for(command):
    return Namespace(command=command, region="cn-north-4", ecs_id="4bfde350-17d7-48e7-8399-79d1ee48c996")


def test_inventory_never_replaces_or_saves_plan(planning, capsys):
    data, calls = planning
    cli.PLAN.write_text("previously-approved")
    cli.plan_services(request_for("inventory"))
    assert cli.PLAN.read_text() == "previously-approved"
    assert [call[0] for call in calls] == ["init", "plan", "show"]
    assert [i for i in calls[1] if i.startswith("-target=")] == [
        "-target=data.huaweicloud_rds_instances.existing", "-target=data.huaweicloud_dcs_instances.existing"]
    assert not list(cli.TF.glob(".planning-*"))
    assert "PostgreSQL 1" in capsys.readouterr().out
    del data["planned_values"]["outputs"]["inventory"]
    with pytest.raises(ValueError, match="盘点"):
        cli.plan_services(request_for("inventory"))


@pytest.mark.parametrize("conflict", ["pg_conflict", "redis_conflict"])
def test_reject_duplicate_creation_before_saving_or_applying(conflict, planning):
    data, calls = planning
    cli.plan_services(request_for("plan"))
    assert cli.PLAN.is_file() and not any(i.startswith("-target") for i in calls[1])
    data["planned_values"]["outputs"]["inventory"]["value"][conflict] = True
    with pytest.raises(ValueError, match="同名"):
        cli.apply_services(True)
    with pytest.raises(ValueError, match="同名"):
        cli.plan_services(request_for("plan"))
    assert not cli.PLAN.exists() and not any(call[0] == "apply" for call in calls)


def test_new_plan_waits_for_clock_tick(planning, monkeypatch):
    _, calls = planning
    cli.plan_services(request_for("plan"))
    modified = cli.PLAN.stat().st_mtime
    clock = iter([modified - 0.01, modified + 0.09])
    waits = []
    monkeypatch.setattr(cli, "time", Namespace(time=lambda: next(clock), sleep=waits.append))
    cli.apply_services(True)
    assert len(waits) == 1
    assert [call[0] for call in calls].count("apply") == 1


@pytest.mark.parametrize("age", [-60, -0.01, 3601])
def test_reject_future_or_expired_plan(planning, monkeypatch, age):
    _, calls = planning
    cli.plan_services(request_for("plan"))
    now = cli.PLAN.stat().st_mtime + age
    monkeypatch.setattr(cli, "time", Namespace(time=lambda: now, sleep=lambda _: None))
    with pytest.raises(ValueError, match="一小时"):
        cli.apply_services(True)
    assert not any(call[0] == "apply" for call in calls)


def test_explicit_apply_only_once_and_only_on_demand(planning, capsys):
    data, calls = planning
    cli.plan_services(request_for("plan"))
    with pytest.raises(ValueError, match="费用"):
        cli.apply_services(False)
    cli.apply_services(True)
    with pytest.raises(ValueError, match="计划"):
        cli.apply_services(True)
    assert [call for call in calls if call[0] == "apply"] == [("apply", "-input=false", "services.tfplan")]
    assert "private-plan-content" not in capsys.readouterr().out
    for resource in data["resource_changes"]:
        if resource["address"] == "huaweicloud_rds_instance.pg":
            resource["change"]["after"]["charging_mode"] = "prePaid"
    with pytest.raises(ValueError, match="按需"):
        cli.plan_services(request_for("plan"))
    assert not cli.PLAN.exists()


def test_provider_failure_does_not_echo_configuration(monkeypatch, capsys):
    def fail(*args, **kwargs):
        assert kwargs["stderr"] == subprocess.PIPE and kwargs["stdout"] == subprocess.PIPE
        assert "TF_CLI_ARGS_plan" not in kwargs["env"] and "TF_LOG" not in kwargs["env"]
        raise subprocess.CalledProcessError(1, args, stderr="403 forbidden internal-only-data")

    monkeypatch.setenv("TF_LOG", "TRACE")
    monkeypatch.setenv("TF_CLI_ARGS_plan", "unexpected-argument")
    monkeypatch.setattr(cli.subprocess, "run", fail)
    with pytest.raises(ValueError, match="权限") as alert:
        cli.terraform("plan", quiet=True)
    assert "internal-only-data" not in str(alert.value) + str(capsys.readouterr())


@pytest.mark.parametrize("action", ["check", "publish", "package-check"])
def test_web_only_does_not_request_terraform_or_pass_through_credentials(monkeypatch, action):
    seen = []

    def dry_run(argv, **kwargs):
        seen.append(argv[1:])
        assert "HW_ACCESS_KEY" not in kwargs["env"] and "GEOHAZARD_DCS_PASSWORD" not in kwargs["env"]

    monkeypatch.setattr(cli.subprocess, "run", dry_run)
    monkeypatch.setenv("HW_ACCESS_KEY", "not-in-bundle")
    monkeypatch.setenv("GEOHAZARD_DCS_PASSWORD", "not-in-bundle")
    args = Namespace(command=action, web_only=True, confirm_publish=False)
    if action == "publish":
        with pytest.raises(ValueError, match="切换"):
            cli.deploy(args)
        args.confirm_publish = True
    cli.deploy(args)
    assert seen == [["--package-page" if action == "package-check" else f"--{action}-page"]]


@pytest.mark.parametrize("mode,expected", [("absent", "尚未发布"), ("local", "未确认"), ("ok", "Redis 命中"), ("stale", "")])
def test_public_status_does_not_describe_simulation_as_cloud(monkeypatch, capsys, mode, expected):
    import json

    def fake_get(path):
        if path == "/":
            return 200, b"home"
        if path == "/api/v1/health":
            return 200, json.dumps({"status": "ok", "cloud": {
                "mode": "local" if mode == "local" else "huaweicloud", "state": "connected", "preview": False
            }}).encode()
        if path == "/assets/zhishao-cloud/index.html":
            return (404, b"") if mode == "absent" else (200, "云服务与四站观测".encode())
        assert path == "/api/v1/dashboard?include_cloud=true" and mode in {"ok", "stale"}
        return 200, json.dumps({"cloud": {
            "via": "redis" if mode == "ok" else "postgresql_snapshot",
            "stations": [dict(device_id=f"MOCK-SLOPE-0{i}", points=[{}]) for i in range(1, 5)]
        }}).encode()

    monkeypatch.setattr(cli, "public_get", fake_get)
    if mode == "stale":
        with pytest.raises(ValueError, match="未通过"):
            cli.site_status()
    else:
        cli.site_status()
    assert expected in capsys.readouterr().out
