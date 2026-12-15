import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "scripts/huawei_cloud.py"
spec = importlib.util.spec_from_file_location("huawei_cloud", CLI)
cloud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cloud)


def test_plan_limits_actions_to_new_project_resources():
    changes = [{"mode": "managed", "address": addr, "change": {"actions": ["create"]}} for addr in cloud.MANAGED]
    plan = {"resource_changes": changes}
    assert cloud.inspect_plan(plan) == len(changes)
    for actions in (["update"], ["delete", "create"], ["delete"]):
        changes[0]["change"]["actions"] = actions
        with pytest.raises(ValueError):
            cloud.inspect_plan(plan)
    changes[0]["change"]["actions"] = ["create"]
    changes.append({"mode": "managed", "address": "huaweicloud_compute_instance.web", "change": {"actions": ["create"]}})
    with pytest.raises(ValueError):
        cloud.inspect_plan(plan)


@pytest.mark.parametrize("command", ["apply", "publish", "publish --confirm", "apply --confirm"])
def test_approval_required_before_any_external_action(command):
    result = subprocess.run([sys.executable, str(CLI), *command.split()], capture_output=True, text=True)
    assert result.returncode != 0
    assert "--confirm" in result.stderr


def test_plan_lock_rejects_a_second_writer_then_releases(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "TF", tmp_path)
    with cloud.planning_lock():
        with pytest.raises(ValueError, match="另一个终端"):
            with cloud.planning_lock():
                pytest.fail("concurrent writer acquired the plan lock")
    with cloud.planning_lock():
        assert (tmp_path / ".services.lock").is_file()


def binding():
    return dict(ecs_ip="192.168.8.1", pg_host="192.168.8.2", pg_user="zhishao_app", pg_db="zhishao_demo",
                pg_pass="A4_bx!" * 4, dcs_pass="T3-em!" * 4, dcs_host="192.168.8.3", dcs_port=6379)


def test_binding_is_an_allowlist_not_a_shell_file():
    values = binding()
    env = cloud.runtime_config(dict(values, admin_password="never-export", HW_ACCESS_KEY="never-export"))
    assert "never-export" not in env and "GEOHAZARD_RDS_USER=zhishao_app" in env
    assert "GEOHAZARD_DCS_PORT=6379" in env and values["ecs_ip"] not in env
    for invalid in ({"pg_user": "root"}, {"pg_host": "8.8.8.8"}, {"dcs_host": "127.0.0.1"},
                    {"pg_pass": "password\nGEOHAZARD_HOST=0.0.0.0"}, {"dcs_port": 0}):
        with pytest.raises(ValueError):
            cloud.runtime_config(dict(values, **invalid))


def test_check_keeps_credentials_out_of_arguments_and_removes_temporary_file(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "TF", tmp_path)
    monkeypatch.setenv("HW_SECRET_KEY", "not-for-deploy")
    (tmp_path / "terraform.tfstate").write_text("{}")
    observed = []
    run_local = subprocess.run

    def fake_run(args, **kwargs):
        if args[0] == "terraform":
            assert args[1:] == ["output", "-json", "runtime"]
            assert kwargs["stdout"] == subprocess.PIPE
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(binding()))
        assert args[1:] == ["--check-cloud"]
        assert "HW_SECRET_KEY" not in kwargs["env"]
        path = Path(kwargs["env"]["ICT_CLOUD_FILE"])
        if os.name == "nt":
            # Windows inherits the private temporary directory's ACL, not POSIX mode bits.
            acl = run_local(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference = 'Stop'\n"
                 "$rules = [System.IO.File]::GetAccessControl($env:ICT_CLOUD_FILE).GetAccessRules("
                 "$true, $true, [System.Security.Principal.SecurityIdentifier])\n"
                 "$rules | Where-Object AccessControlType -eq Allow | "
                 "ForEach-Object { $_.IdentityReference.Value }"],
                env=kwargs["env"], capture_output=True, text=True,
            )
            assert acl.returncode == 0, acl.stderr
            allowed = set(acl.stdout.split())
            assert allowed and allowed <= {"S-1-5-18", "S-1-5-32-544", "S-1-3-4"}
        else:
            assert path.stat().st_mode & 0o777 == 0o600
        assert path.read_bytes() == cloud.runtime_config(binding()).encode("ascii")
        assert binding()["pg_pass"] not in repr(args)
        observed.append(path)
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(cloud.subprocess, "run", fake_run)
    with pytest.raises(subprocess.CalledProcessError):
        cloud.deploy(cloud.argparse.Namespace(command="check", web_only=False))
    assert len(observed) == 1 and not observed[0].exists()
