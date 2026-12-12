"""Run against loopback PostgreSQL and Redis only. No cloud account required."""
import os
import time

import pytest
from fastapi.testclient import TestClient

from geohazard_platform.cloud import DEVICES, TTL
from geohazard_platform.demo import SHOWCASE_HISTORY_POINTS, SHOWCASE_TICK_STRIDE
from geohazard_platform.main import create_app
from geohazard_platform.settings import Settings


def test_postgresql_redis_and_candidate_isolation(tmp_path, monkeypatch):
    if not os.environ.get("GEOHAZARD_RDS_HOST") or not os.environ.get("GEOHAZARD_DCS_HOST"):
        pytest.skip("Set up the loopback databases in deploy/huaweicloud/README.md to run this integration test")
    assert os.environ["GEOHAZARD_RDS_HOST"] == os.environ["GEOHAZARD_DCS_HOST"] == "127.0.0.1"
    monkeypatch.setenv("GEOHAZARD_CLOUD_MODE", "local")
    monkeypatch.setenv("GEOHAZARD_CLOUD_PREVIEW", "1")
    monkeypatch.setattr("geohazard_platform.main.MQTTManager.start",
                        lambda _: pytest.fail("a preview must not start MQTT"))
    monkeypatch.setattr("geohazard_platform.main.CLOUD_INTERVAL", 600)
    app = create_app(Settings(data_dir=tmp_path, demo_interval=600, acl_mode="off"))
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 1234)) as client:
        cloud = app.state.cloud
        for _ in range(100):
            if cloud.status()["state"] != "starting":
                break
            time.sleep(0.05)
        assert client.get("/api/v1/health").json()["cloud"]["state"] == "connected"
        assert client.post("/api/v1/demo/reset").status_code == 405
        assert cloud.preview and ":check-" in cloud.key
        assert 0 < cloud.cache.ttl(cloud.key) <= TTL
        public = client.get("/api/v1/dashboard?include_cloud=true").json()["cloud"]
        assert public["via"] == "redis"
        assert [s["device_id"] for s in public["stations"]] == list(DEVICES)
        assert all(len(s["points"]) == 24 for s in public["stations"])
        assert {p["seq"] for s in public["stations"] for p in s["points"]} == set(
            range(SHOWCASE_HISTORY_POINTS - 23, SHOWCASE_HISTORY_POINTS + 1))
        assert not any(k in str(public) for k in ("payload", "password", "127.0.0.1"))

        # An expired or foreign value must not become public telemetry.
        cloud.cache.set(cloud.key, "foreign", ex=10)
        archived = cloud.read()
        assert archived["via"] == "postgresql_snapshot"
        assert archived["stations"] == public["stations"]
        for _ in range(SHOWCASE_TICK_STRIDE):
            app.state.demo.tick()
        cloud.sync()
        cloud.sync()
        assert cloud.read()["via"] == "redis"
        with cloud.pg.transaction():
            n = cloud.pg.execute("SELECT count(*) AS n FROM pg_temp.zhishao_showcase_v1").fetchone()["n"]
        assert n == (SHOWCASE_HISTORY_POINTS + 1) * len(DEVICES)
        assert all(s["points"][-1]["seq"] == SHOWCASE_HISTORY_POINTS + 1 for s in cloud.read()["stations"])
        previous = cloud.pg
        previous.close()
        cloud.sync()
        assert cloud.pg is not previous and cloud.read()["via"] == "redis"
        assert all(len(s["points"]) == 24 for s in cloud.read()["stations"])
        with cloud.pg.transaction():
            count = cloud.pg.execute("SELECT count(*) AS n FROM pg_temp.zhishao_showcase_v1").fetchone()["n"]
            assert count == n
    assert cloud.pg.closed
