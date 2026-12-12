"""Offline regression tests for the optional public demo projection."""
import json

from fastapi.testclient import TestClient

from geohazard_platform.cloud import CloudShowcase, DEVICES, TTL
from geohazard_platform.database import Database
from geohazard_platform.demo import BackendDemo, SHOWCASE_HISTORY_POINTS
from geohazard_platform.main import create_app
from geohazard_platform.settings import Settings


def test_offline_default_keeps_local_contract_and_auth(tmp_path, monkeypatch):
    monkeypatch.delenv("GEOHAZARD_CLOUD_MODE", raising=False)
    app = create_app(Settings(data_dir=tmp_path, api_token="local-demo", acl_mode="off"))
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/v1/dashboard?include_cloud=true").status_code == 401
        client.headers["Authorization"] = "Bearer local-demo"
        assert client.get("/api/v1/health").json()["cloud"]["state"] == "not_connected"
        assert "cloud" not in client.get("/api/v1/dashboard").json()
        assert client.get("/api/v1/dashboard?include_cloud=true").json()["cloud"]["stations"] == []


def test_only_builtin_public_stations_are_copied(monkeypatch):
    monkeypatch.setenv("GEOHAZARD_CLOUD_MODE", "local")
    db = Database(":memory:")
    demo = BackendDemo(db, True)
    demo.sample()
    demo.ensure_showcase()
    cloud = CloudShowcase(db, True)
    assert not CloudShowcase(db, False).enabled
    samples = list(cloud._samples())
    assert len(samples) == len(DEVICES) * SHOWCASE_HISTORY_POINTS
    assert {s[1] for s in samples} == set(DEVICES)
    with db.connection() as c:
        for key, value, row in zip(("scope", "source", "transport", "context_json"),
                                   ("OPERATIONAL", "REAL", "mqtt", "{}"), samples):
            c.execute(f"UPDATE telemetry SET {key}=? WHERE id=?", (value, row[0]))
    assert len(list(cloud._samples())) == len(samples) - 4
    db.close()


def test_faults_do_not_publish_uncommitted_or_stale_cache(monkeypatch, caplog):
    monkeypatch.setenv("GEOHAZARD_CLOUD_MODE", "local")
    db = Database(":memory:")
    cloud = CloudShowcase(db, True)
    fake = {"stations": [{"device_id": DEVICES[0]}], "synced_at": "test"}

    def unavailable(*args):
        raise OSError("private.internal:6379 / password=example-private")

    monkeypatch.setattr(cloud, "_archive", unavailable)
    cloud.sync()
    assert cloud.status()["error"] == "postgresql"
    assert cloud.read()["via"] == "none"
    monkeypatch.setattr(cloud, "_archive", lambda rows: json.dumps(fake))
    monkeypatch.setattr(cloud, "_cache", unavailable)
    cloud.sync()
    assert cloud.status()["error"] == "redis"
    assert cloud.read()["via"] == "postgresql_snapshot"
    cloud._synced -= TTL + 1
    assert cloud.read()["stations"] == []
    assert "example-private" not in caplog.text + json.dumps(cloud.status())
    db.close()
