"""Multi-station MOCK/TEST_ONLY showcase station tests."""
from contextlib import contextmanager
import math

from fastapi.testclient import TestClient
import pytest

from geohazard_platform.demo import DEVICE, SHOWCASE_HISTORY_POINTS, SHOWCASE_SITE, SHOWCASE_STATIONS, SHOWCASE_TICK_STRIDE
from geohazard_platform.main import create_app
from geohazard_platform.settings import Settings


API = "/api/v1"


@contextmanager
def opened(data_dir, *, demo=True):
    settings = Settings(data_dir=data_dir, demo_enabled=demo, demo_interval=100, acl_mode="off")
    with TestClient(create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client


def test_showcase_stations_seeded_with_live_curves_and_strict_mock_isolation(tmp_path):
    with opened(tmp_path, demo=True) as client:
        devices = client.get(API + "/devices").json()["items"]
        showcase = [d for d in devices if d["site_id"] == SHOWCASE_SITE]
        assert len(showcase) == len(SHOWCASE_STATIONS)
        assert all(d["source"] == "MOCK" and d["scope"] == "TEST_ONLY" for d in showcase)
        # Formal operational alarms must remain completely empty.
        assert client.get(API + "/alarms").json()["items"] == []

        expected_bands = {
            "MOCK-SLOPE-01": (14, 26),
            "MOCK-SLOPE-02": (40, 58),
            "MOCK-SLOPE-03": (64, 82),
            "MOCK-SLOPE-04": (84, 98),
        }
        for station in SHOWCASE_STATIONS:
            device_id = station["device_id"]
            dash = client.get(
                API + "/dashboard",
                params={"site_id": SHOWCASE_SITE, "device_id": device_id, "source": "MOCK"},
            ).json()
            assert dash["source"] == "MOCK" and dash["scope"] == "TEST_ONLY"
            assert len(dash["history"]) == SHOWCASE_HISTORY_POINTS
            scores = [pt["score"] for pt in dash["history"]]
            assert max(scores) - min(scores) > 0.5, f"{device_id} should have non-flat curve"
            low, high = expected_bands[device_id]
            assert low <= dash["latest"]["risk"]["final_score"] <= high
            assert dash["latest"]["stale"] is False
            # Verify physically coherent 3-axis IMU gravity magnitude and stratified soil profile.
            imu_top = dash["latest"]["payload"]["imu"][0]
            assert math.hypot(imu_top["ax"], imu_top["ay"], imu_top["az"]) == pytest.approx(9.80665, abs=0.01)
            soil = dash["latest"]["payload"]["soil"]
            assert soil["top_pct"] <= soil["middle_pct"] <= soil["toe_pct"]
            assert soil["top_raw"] >= soil["middle_raw"] >= soil["toe_raw"]
            if station["alarms"]:
                assert len(dash["alarms"]) == len(station["alarms"])
                assert all(a["source"] == "MOCK" and a["scope"] == "TEST_ONLY" for a in dash["alarms"])


def test_showcase_disabled_when_demo_off_and_idempotent_across_restarts(tmp_path):
    with opened(tmp_path / "off", demo=False) as client:
        assert client.get(API + "/devices").json()["items"] == []
        assert client.get(API + "/health").json()["counts"]["telemetry"] == 0

    with opened(tmp_path / "restart", demo=True) as client:
        before = client.get(
            API + "/dashboard",
            params={"site_id": SHOWCASE_SITE, "device_id": "MOCK-SLOPE-02", "source": "MOCK"},
        ).json()["stats"]["telemetry_count"]
        assert before == SHOWCASE_HISTORY_POINTS
    with opened(tmp_path / "restart", demo=True) as client:
        after = client.get(
            API + "/dashboard",
            params={"site_id": SHOWCASE_SITE, "device_id": "MOCK-SLOPE-02", "source": "MOCK"},
        ).json()["stats"]["telemetry_count"]
        assert after == before


def test_background_tick_advances_showcase_without_breaking_demo_node_contracts(tmp_path):
    with opened(tmp_path, demo=True) as client:
        demo = client.app.state.demo
        for _ in range(SHOWCASE_TICK_STRIDE):
            demo.tick()
        dash_demo = client.get(API + "/dashboard", params={"site_id": "DEMO", "device_id": DEVICE, "source": "MOCK"}).json()
        assert 18.0 <= dash_demo["latest"]["risk"]["final_score"] < 19.0
        dash_s2 = client.get(
            API + "/dashboard",
            params={"site_id": SHOWCASE_SITE, "device_id": "MOCK-SLOPE-02", "source": "MOCK"},
        ).json()
        assert dash_s2["stats"]["telemetry_count"] == SHOWCASE_HISTORY_POINTS + 1
        # Explicit /demo/scenario remains exact for existing contract tests.
        for scenario, expected in zip("ABCD", (18, 46, 72, 91)):
            assert client.post(API + "/demo/scenario", json={"scenario": scenario}).status_code == 200
            score = client.get(API + "/dashboard").json()["latest"]["risk"]["final_score"]
            assert score == pytest.approx(expected)
