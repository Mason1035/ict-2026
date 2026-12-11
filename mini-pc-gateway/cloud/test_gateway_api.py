import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from gateway_api import make_app, real_test
from field_keys import FieldStore


def test_intake(tmp_path):
    db = tmp_path / "real_test.sqlite3"
    token = "test-only-" * 4
    payload = json.loads(
        (Path(__file__).parents[1] / "windows/software-probe.json").read_bytes()
    )
    url = "/api/v1/edge/telemetry"
    status = "/api/v1/edge/status"
    auth = {"Authorization": "Bearer " + token}
    sample = {
        "topic": real_test.TOPIC,
        "edge_received_at": "2026-12-05T12:34:56Z",
        "payload": payload,
    }
    with TestClient(make_app(db, token)) as c:
        assert c.get(status).status_code == c.post(url, json=sample).status_code == 401
        bad = copy.deepcopy(sample)
        bad["payload"]["site_id"] = "OTHER"
        assert c.post(url, headers=auth, json=bad).status_code == 422
        assert (
            c.post(
                url,
                headers={**auth, "Content-Type": "application/json"},
                content=b"x" * 34000,
            ).status_code
            == 413
        )
        assert (
            c.post(url + "?probe=true", headers=auth, json=sample).json()["store"]
            == "software_probe"
        )
        assert c.get(status, headers=auth).json()["count"] == 0

        def send(_):
            r = c.post(url, headers=auth, json=sample)
            assert r.status_code == 200
            return r.json()

        with ThreadPoolExecutor(4) as pool:
            receipts = list(pool.map(send, range(4)))
        assert [r["status"] for r in receipts].count("accepted") == 1
        assert all(
            r["durable"] and r["store"] == "device" and not r["node_cleanup_authorized"]
            for r in receipts
        )
        bad = copy.deepcopy(sample)
        bad["payload"]["soil"]["top_raw"] = None
        assert c.post(url, headers=auth, json=bad).status_code == 409
    with TestClient(make_app(db, token)) as c:
        s = c.get(status, headers=auth).json()
        assert s["count"] == 1 and s["last_uploaded"]["payload"] == payload


def test_field_buzzer_mute_lifecycle(tmp_path):
    admin_password = "local-buzzer-admin"
    admin = {"Authorization": "Bearer " + admin_password}
    base = "/api/v1/edge/"
    path = "field-alarms"
    gateway = "field-gw"
    device = "NODE-01"
    episode = "1" * 32
    second = "2" * 32
    mute = f"{path}/{gateway}/{device}/mute"
    store = FieldStore(tmp_path / "field_gateways.sqlite3")

    def alarm(state, token=episode):
        return {"device": device, "state": state, "episode": token}

    with TestClient(make_app(tmp_path / "data.db", "legacy-" * 8, admin_password)) as c:
        def post(route, body, auth=admin, status=200):
            res = c.post(base + route, json=body, headers=auth)
            assert res.status_code == status, res.text
            return res.json()

        def list_alerts(auth=admin):
            return c.get(base + path, headers=auth).json()

        def issue(name, permissions):
            token = post("keys", dict(gateway=name, site="FIELD-A", permissions=permissions))["key"]
            return {"Authorization": "Bearer " + token}

        def sync(alarms, auth=None, name=gateway, status=200, events=()):
            return post(path + "/sync", dict(gateway=name, alarms=alarms, events=list(events)), auth or key, status)

        post("sites", dict(site="FIELD-A", name="现场"))
        key = issue(gateway, ["alarm"])
        old = issue(gateway, ["upload", "heartbeat", "read"])
        other = issue("other-gateway", ["alarm"])
        users = {}
        for role in ("ops", "guest", "member"):
            post("users", dict(name=role, password=admin_password, role=role))
            token = post("login", dict(name=role, password=admin_password), {})["token"]
            users[role] = {"Authorization": "Bearer " + token}
        assert c.get(base + path).status_code == 401
        for role in ("guest", "member"):
            assert c.get(base + path, headers=users[role]).status_code == 403
            post(mute, {"episode": episode}, users[role], 403)
        sync([alarm("A")], old, status=403)
        sync([alarm("A")], other, status=403)
        sync([alarm("A", "bad")], status=422)
        assert sync([alarm("A")], events=[alarm("A")]) == {"commands": []}
        assert list_alerts(users["ops"])["items"][0]["status"] == "sounding"
        assert len(list_alerts()["events"]) == 1
        assert post(mute, {"episode": episode}, users["ops"], 202)["status"] == "pending"
        post(mute, {"episode": episode}, admin, 202)
        assert list_alerts()["items"][0]["status"] == "pending"
        assert sync([], other, "other-gateway") == {"commands": []}
        (command,) = sync([alarm("A")])["commands"]
        assert command["episode"] == episode and 0 < command["ttl_ms"] <= 8000

        with store.connection() as db:
            db.execute("UPDATE field_alarms SET mute_until=1")
        assert list_alerts()["items"][0]["status"] == "timeout"
        assert sync([alarm("A")]) == {"commands": []}
        assert sync([alarm("M")]) == {"commands": []}
        sync([alarm("A")])
        assert list_alerts()["items"][0]["status"] == "muted"
        assert len(list_alerts()["events"]) == 1

        assert sync([alarm("A", second)]) == {"commands": []}
        post(mute, {"episode": episode}, admin, 409)
        sync([])
        assert list_alerts()["items"][0]["status"] == "offline"
        post(mute, {"episode": second}, admin, 409)
        sync([alarm("I", "")], events=[alarm("A", "3" * 32)])
        assert list_alerts()["items"] == []
        assert len(list_alerts()["events"]) == 3
        audit = c.get(base + "console", headers=admin).json()["audit"]
        assert sum(e["action"] == "field_mute_requested" for e in audit) == 1
        assert sum(e["action"] == "field_buzzer_muted" for e in audit) == 1


def test_issued_keys_rotation_isolation_multiple_boards(tmp_path):
    db = tmp_path / "real_test.sqlite3"
    admin = "secret-admin-" * 4
    manager = {"Authorization": "Bearer " + admin}
    path = "/api/v1/edge/keys"
    base = "/api/v1/edge"
    payload = json.loads(
        (Path(__file__).parents[1] / "windows/software-probe.json").read_text()
    )
    payload["site_id"] = "FIELD-A"

    def send(c, auth, device, probe=False):
        p = {**payload, "device_id": device}
        topic = f"zhifang/v2/FIELD-A/{device}/telemetry"
        return c.post(
            base + "/telemetry",
            params={"probe": probe},
            headers=auth,
            json={
                "topic": topic,
                "edge_received_at": "2026-12-06T12:10:00Z",
                "payload": p,
            },
        )

    with TestClient(make_app(db, "legacy-" * 8, admin)) as c:
        assert c.get("/gateway-keys").status_code == 200
        assert c.get(path).status_code == 401
        assert (
            c.post(
                path,
                headers={"Authorization": "Bearer " + "legacy-" * 8},
                json={"gateway": "field-a"},
            ).status_code
            == 401
        )

        def issue(group):
            data = c.post(path, headers=manager, json={"gateway": group}).json()
            return data["id"], {"Authorization": "Bearer " + data["key"]}

        kid, a = issue("mini-a")
        _, b = issue("mini-b")
        _, other = issue("mini-a")
        assert c.get(path, headers=a).status_code == 401
        assert send(c, a, "NODE-01").json()["status"] == "accepted"
        assert send(c, a, "NODE-02").json()["status"] == "accepted"
        assert send(c, other, "NODE-02").json()["status"] == "duplicate"
        assert send(c, b, "NODE-02", True).json()["store"] == "software_probe"
        assert c.get(base + "/status", headers=b).json()["count"] == 0
        assert c.get(base + "/status", headers=other).json()["count"] == 2
        assert c.delete(path + "/" + kid, headers=manager).status_code == 200
        assert (
            send(c, a, "NODE-03").status_code == 401
            and c.get(base + "/status", headers=a).status_code == 401
        )
        assert all(
            "key" not in r and "digest" not in r
            for r in c.get(path, headers=manager).json()
        )


def test_management_permissions_and_public_projection(tmp_path):
    base = "/api/v1/edge/"
    password = "local-test-password"

    def auth(token):
        return {"Authorization": "Bearer " + token}

    with TestClient(make_app(tmp_path / "data.db", "legacy-" * 8, password)) as c:

        def login(name):
            return auth(
                c.post(base + "login", json=dict(name=name, password=password)).json()[
                    "token"
                ]
            )

        admin = login("admin")

        def post(path, body, headers=admin, code=200):
            r = c.post(base + path, json=body, headers=headers)
            assert r.status_code == code, (path, r.status_code)
            return r.json()

        for role in ("guest", "ops", "member"):
            post("users", dict(name=role, password=password, role=role))
            h = login(role)
            post("keys", dict(gateway="g"), h, 403)
            post("keys/missing/delete", {}, h, 403)
            assert c.get(base + "downloads/windows-x64", headers=h).status_code == 403
            post("pairing-code", dict(hardware="N01-02aabbcc0006"), h, 403)
            post("users", dict(name=role, role="admin"), h, 403)
            post("sites", dict(site="a", name="a", public=True), h, 403)
        member = login("member")
        guest = login("guest")
        post("users", dict(name="ops", role="ops", enabled=False))
        p = json.loads(
            (Path(__file__).parents[1] / "windows/software-probe.json").read_text()
        )
        site = p["site_id"]
        station = dict(site=site, name="山站")
        post("sites", station, member)
        data = dict(gateway="mini", site=site, permissions=["upload", "heartbeat"])
        post("keys", dict(**data, expires="2000-01-01T00:00:00Z"), code=422)
        k = post("keys", data)
        h = auth(k["key"])
        path = "keys/" + k["id"] + "/"
        assert c.get(base + "status", headers=h).status_code == 403
        assert c.get(base + "identity", headers=h).json()["site"] == site
        post("heartbeat", dict(Gateway="wrong"), h, 403)
        post("heartbeat", dict(Gateway="mini", Pending=5), h)
        envelope = dict(
            topic=real_test.TOPIC, edge_received_at="2026-12-06T10:00:00Z", payload=p
        )
        post(
            "telemetry",
            dict(
                envelope,
                topic=real_test.TOPIC.replace(site, "other"),
                payload=dict(p, site_id="other"),
            ),
            h,
            403,
        )
        post("telemetry?probe=true", envelope, h)
        post("telemetry", envelope, h)

        def visible(headers):
            return c.get(
                base + "streams",
                params=dict(site=site, gateway="mini", device=p["device_id"]),
                headers=headers,
            ).json()["samples"]

        assert not visible({}) and not visible(guest) and len(visible(member)) == 1
        post("sites", dict(station, public=True))
        assert visible({})[0]["soil"] == p["soil"] and len(visible({})) == 1
        post("sites", station)
        assert not visible({})
        post(path + "disable", {})
        post("telemetry", envelope, h, 401)
        post(path + "enable", {})
        new = post(path + "rotate", {})
        post("telemetry", envelope, h, 401)
        assert post("telemetry", envelope, auth(new["key"]))["status"] == "duplicate"
        console = c.get(base + "console", headers=admin).json()
        assert (
            console["gateways"][0]["online"]
            and console["gateways"][0]["report"]["Pending"] == 5
        )
        assert new["key"] not in json.dumps(console)
        post("logout", {})
        assert c.get(base + "console", headers=admin).status_code == 401


def test_pairing_window_code_and_access(tmp_path, monkeypatch):
    url = "/api/v1/edge/pairing-code"
    monkeypatch.delenv("EDGE_FIELD_PAIRING_KEY", raising=False)
    valid = {"hardware": "N01-02aabbcc0006"}
    with TestClient(make_app(tmp_path / "pair.db", "dev-only" * 5, "test-admin")) as c:
        admin = {"Authorization": "Bearer test-admin"}
        assert c.post(url, json=valid).status_code == 401
        assert (
            c.post(
                url, json=valid, headers={"Authorization": "Bearer zfg_test"}
            ).status_code
            == 401
        )
        assert c.post(url, json=valid, headers=admin).status_code == 503
        monkeypatch.setenv("EDGE_FIELD_PAIRING_KEY", bytes(range(32)).hex())
        for hardware in (
            " N01-02aabbcc0006 ",
            "02:AA:BB:CC:00:06",
            "02-AA-BB-CC-00-06",
            "02aabbcc0006",
        ):
            result = c.post(url, json={"hardware": hardware}, headers=admin)
            assert result.status_code == 200
            assert result.json() == {**valid, "code": "01090545"}
            assert result.headers["cache-control"] == "no-store"
        for hardware in ("NODE-01-REAL-TEST", "1234", "02::aabbcc0006", None):
            assert (
                c.post(url, json={"hardware": hardware}, headers=admin).status_code
                == 422
            )
        audit = c.get("/api/v1/edge/console", headers=admin).json()["audit"]
        assert audit[0]["target"] == valid["hardware"]
        assert "01090545" not in json.dumps(audit)


def test_windows_v311_download_requires_admin(tmp_path, monkeypatch):
    import management

    filename = "Zhishao-FieldGateway-3.1.1-Windows-x64.7z"
    archive = tmp_path / filename
    monkeypatch.setattr(management, "WINDOWS_PACKAGE_V311", archive)
    base = "/api/v1/edge/"
    url = base + "downloads/windows-x64/3.1.1"
    with TestClient(make_app(tmp_path / "field.db", "dev-only" * 5, "test-admin")) as c:
        def login(name, password):
            response = c.post(base + "login", json={"name": name, "password": password})
            assert response.status_code == 200
            return {"Authorization": "Bearer " + response.json()["token"]}

        admin = login("admin", "test-admin")
        assert c.get(url).status_code == 401
        assert c.get(url, headers=admin).status_code == 503

        archive.write_bytes(b"test encrypted archive")
        user = {"name": "operator", "role": "ops", "password": "local-test-password"}
        assert c.post(base + "users", headers=admin, json=user).status_code == 200
        assert c.get(url, headers=login(user["name"], user["password"])).status_code == 403
        assert c.get(url).status_code == 401

        download = c.get(url, headers=admin)
        assert download.status_code == 200
        assert download.content == archive.read_bytes()
        assert download.headers["content-type"] == "application/x-7z-compressed"
        assert download.headers["content-disposition"] == f'attachment; filename="{filename}"'
        assert download.headers["cache-control"] == "private, no-store"
        assert c.post(base + "logout", headers=admin, json={}).status_code == 200
        assert c.get(url, headers=admin).status_code == 401


def test_delete_key_and_download_access(tmp_path, monkeypatch):
    import management

    archive = tmp_path / "field.zip"
    archive.write_bytes(b"test package")
    monkeypatch.setattr(management, "WINDOWS_PACKAGE", archive)
    base = "/api/v1/edge/"
    admin = {"Authorization": "Bearer test-admin"}
    with TestClient(make_app(tmp_path / "field.db", "dev-only" * 5, "test-admin")) as c:
        url = base + "downloads/windows-x64"
        assert c.get(url).status_code == 401
        assert c.get(url, headers=admin).content == archive.read_bytes()
        for revoked in (False, True):
            k = c.post(base + "keys", headers=admin, json={"gateway": "mini"}).json()
            h = {"Authorization": "Bearer " + k["key"]}
            path = base + "keys/" + k["id"]
            assert c.get(base + "identity", headers=h).status_code == 200
            assert c.get(url, headers=h).status_code == 401
            if revoked:
                assert c.post(path + "/revoke", headers=admin).status_code == 200
            assert c.post(path + "/delete", headers=admin).status_code == 200
            assert c.post(path + "/enable", headers=admin).status_code == 404
            assert c.get(base + "identity", headers=h).status_code == 401
            assert c.get(base + "status", headers=h).status_code == 401
            assert (
                c.post(
                    base + "heartbeat", headers=h, json={"Gateway": "mini"}
                ).status_code
                == 401
            )
            assert c.post(base + "telemetry", headers=h, json={}).status_code == 401
            console = c.get(base + "console", headers=admin).json()
            assert not console["keys"]
            assert console["audit"][0]["target"] == k["id"]
            assert console["audit"][0]["action"] == "删除密钥"
