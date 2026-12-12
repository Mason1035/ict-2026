"""Exercise the real release shell in temporary folders. No SSH or live services."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tarfile

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/deploy-web-server.sh"
WEB = Path("apps/geohazard-demo")
CLOUD = WEB / "dist/assets/zhishao-cloud"
SHELL = r"""
systemctl() { echo "$*" >> "$SANDBOX/events"; }
systemd-run() {
    echo run >> "$SANDBOX/events"
    [[ "$*" == *"DynamicUser=yes"* && "$*" == *"IPAddressDeny=any"* ]]
    [[ "$*" == *"GEOHAZARD_CLOUD_PREVIEW=1"* && "$*" == *"GEOHAZARD_DATA_DIR=/run/"* ]]
    if [[ "$mode" == --check-page ]]; then
        [[ "$*" == *"PYTHONPATH=$release/platform_backend/src:$release"* ]]
        [[ "$*" == *"$previous/.venv/bin/python"* && ! -d "$release/.venv" ]]
    fi
    if [[ "$mode" == *-cloud ]]; then
        [[ "$*" == *"EnvironmentFile=$stage/cloud.env"* && "$*" == *"localhost 10.1.1.22/32 10.1.1.23/32"* ]]
    else
        [[ "$*" != *"EnvironmentFile="* ]]
    fi
}
flock() { true; }
sha256sum() { true; }
ss() { true; }
sleep() { true; }
install() {
    if [[ "$1" == '-D' ]]; then
        shift
        mkdir -p "$(dirname "$4")"
    fi
    command install "$@"
}
mv() { python3 -c 'import os,sys;os.replace(*sys.argv[-2:])' "$@"; }
curl() {
    local url="${!#}" target="$current" preview=false
    if [[ "$url" == http://127.0.0.1:18000* ]]; then
        target="$release"; preview=true
    fi
    if [[ "$url" == */api/v1/health ]]; then
        echo '{"status":"ok","cloud":{"state":"connected","mode":"huaweicloud","preview":'"$preview"'}}'
    elif [[ "$url" == */api/v1/dashboard* ]]; then
        cat "$SANDBOX/dashboard"
    elif [[ "$url" == */assets/zhishao-cloud/* ]]; then
        if [[ "$FAULT" == after && "$url" == https:* && "$url" == *.js ]]; then
            echo "wrong asset"
        else
            cat "$target/$web/dist/assets/zhishao-cloud/${url##*/}"
        fi
    elif [[ "$url" == */ ]]; then
        if [[ "$FAULT" == before && "$url" == https:* ]]; then echo "newer frontend"; else cat "$target/$web/dist/index.html"; fi
    else
        return 1
    fi
}
"""


@pytest.mark.parametrize("mode,fault,prior", [
    ("--check-page", "", False), ("--check-page", "before", False), ("--check-cloud", "", True),
    ("--publish-page", "", False), ("--publish-page", "existing", True),
    ("--publish-page", "after", False), ("--publish-cloud", "", False),
    ("--publish-cloud", "before", False), ("--publish-cloud", "after", False),
    ("--publish-cloud", "after", True),
])
def test_release_in_temporary_filesystem(tmp_path, mode, fault, prior):
    stage = tmp_path / "ict-2026-web.abcdef"
    stage.mkdir(mode=0o700)
    base = tmp_path / "opt"
    old = base / "releases/old"
    current = base / "current"
    site = old / WEB
    (site / "dist/assets").mkdir(parents=True)
    (site / "public").mkdir()
    (site / "dist/index.html").write_text("original homepage")
    (site / "dist/assets/current.js").write_text("live")
    (old / ".venv/bin").mkdir(parents=True)
    (old / ".venv/bin/python").symlink_to(sys.executable)
    current.symlink_to(old)
    assets = tmp_path / "built"
    assets.mkdir()
    for name in ("index.html", "main.js", "main.css"):
        (assets / name).write_text("candidate " + name)
    with tarfile.open(stage / "web.tar.gz", "w:gz") as archive:
        archive.add(assets, arcname=str(CLOUD))
        if mode == "--check-page":
            # The live Python environment lacks the optional cloud extra.
            backend = old / "platform_backend"
            backend.mkdir()
            base_requirements = '[project]\nrequires-python=">=3.11"\ndependencies=[]\n'
            (backend / "pyproject.toml").write_text(base_requirements)
            candidate_backend = tmp_path / "new"
            package = candidate_backend / "src/geohazard_platform"
            package.mkdir(parents=True)
            (package / "__init__.py").touch()
            (candidate_backend / "pyproject.toml").write_text(
                base_requirements + '[project.optional-dependencies]\ncloud=["redis"]\n')
            archive.add(candidate_backend, arcname="platform_backend")
    envfile = tmp_path / "etc/ict-2026-cloud.env"
    envfile.parent.mkdir()
    drop = tmp_path / "etc/systemd/system/ict-2026-demo.service.d/90-zhishao-cloud.conf"
    if prior:
        envfile.write_text("old binding")
        drop.parent.mkdir(parents=True)
        drop.write_text("old config")
    if mode.endswith("-cloud"):
        (stage / "cloud.env").write_text("GEOHAZARD_RDS_HOST=10.1.1.22\nGEOHAZARD_DCS_HOST=10.1.1.23\n")
    stations = [{"device_id": f"MOCK-SLOPE-0{i}", "points": list(range(24))} for i in range(1, 5)]
    (tmp_path / "dashboard").write_text(json.dumps({"cloud": {"via": "redis", "stations": stations}}))
    # Only the shell service boundary and virtualenv installation are replaced.
    src = SCRIPT.read_text().replace("^/var/tmp/", "^$SANDBOX/").replace(
        "base=/opt/ict-2026", 'base="$SANDBOX/opt"').replace("=/etc/", "=$SANDBOX/etc/")
    assert "/var/tmp/" not in src and "=/etc/" not in src and "base=/opt/" not in src
    if mode != "--check-page":
        src = src[:src.index("requirements=platform_backend/")] + "python=python3\n" + src[src.index('runtime="ict-2026-preflight-'):]
    outcome = subprocess.run(["bash", "-c", SHELL + src, "simulation", str(stage), mode],
                             cwd=tmp_path, capture_output=True, text=True, timeout=30,
                             env={"PATH": os.environ["PATH"], "SANDBOX": str(tmp_path), "FAULT": fault})
    assert (outcome.returncode == 0) == (not fault), outcome.stderr
    events = (tmp_path / "events").read_text()
    assert not stage.exists() and not (old / CLOUD).exists()
    assert (current / WEB / "dist/index.html").read_text() == "original homepage"
    assert (current / WEB / "dist/assets/current.js").read_text() == "live"
    assert "edge" not in events
    assert ("run" in events.splitlines()) == (fault not in {"before", "existing"}), outcome.stderr
    if mode.startswith("--check-") and not fault:
        assert "候选版检查通过" in outcome.stdout
    if mode.startswith("--publish-") and not fault:
        assert current.resolve() != old and (current / CLOUD / "index.html").is_file()
        assert events.count("restart") == 1
        if mode.endswith("-cloud"):
            assert envfile.stat().st_mode & 0o777 == 0o600 and "10.1.1.22/32" in drop.read_text()
        else:
            assert not envfile.exists() and not drop.exists()
    else:
        assert current.resolve() == old and len(list(old.parent.iterdir())) == 1
        assert events.count("restart") == (2 if fault == "after" else 0)
        if prior:
            assert drop.read_text() == "old config" and envfile.read_text() == "old binding"
        else:
            assert not drop.exists() and not envfile.exists()
        if fault in {"before", "existing"}:
            assert "run" not in events
        if fault == "after":
            assert "上一版已恢复" in outcome.stderr
