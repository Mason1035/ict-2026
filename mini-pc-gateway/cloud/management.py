"""Site registration, short-lived operator sessions and gateway authorization."""

import threading
import time
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from field_keys import LABEL, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS bound_samples(id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sites(site TEXT PRIMARY KEY,name TEXT,public INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS policy(id TEXT PRIMARY KEY,site TEXT,name TEXT,owner TEXT,permissions TEXT,expires TEXT,enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS gateways(gateway TEXT PRIMARY KEY,site TEXT,beat TEXT,report TEXT);
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,role TEXT,salt BLOB,password BLOB,enabled INTEGER);
CREATE TABLE IF NOT EXISTS sessions(digest BLOB PRIMARY KEY,name TEXT,expires TEXT);
CREATE TABLE IF NOT EXISTS audit(at TEXT,actor TEXT,action TEXT,target TEXT);
CREATE TABLE IF NOT EXISTS field_alarms(
    gateway TEXT NOT NULL, device TEXT NOT NULL, site TEXT NOT NULL,
    episode TEXT NOT NULL, state TEXT NOT NULL, seen REAL NOT NULL,
    present INTEGER NOT NULL, mute_until REAL,
    PRIMARY KEY(gateway, device)
);
CREATE TABLE IF NOT EXISTS field_alarm_events(
    id INTEGER PRIMARY KEY, gateway TEXT NOT NULL, device TEXT NOT NULL, site TEXT NOT NULL,
    episode TEXT NOT NULL, received TEXT NOT NULL, UNIQUE(gateway,device,episode)
);
CREATE INDEX IF NOT EXISTS stream ON samples(site,gateway,device,probe,id);
CREATE INDEX IF NOT EXISTS recent ON samples(gateway,probe,cloud_at);
INSERT OR IGNORE INTO gateways(gateway) SELECT DISTINCT gateway FROM keys;
"""
PERMS = ["upload", "heartbeat", "read"]
ALARM_PERMISSION = "alarm"
ALARM_FRESH_SECONDS = 6
MUTE_WINDOW_SECONDS = 8
EPISODE = re.compile(r"[0-9a-f]{32}\Z")
ROLES = ["admin", "member", "ops", "guest"]
WINDOWS_PACKAGE = Path(__file__).with_name("zhishao-field-3.0-windows-x64.zip")
WINDOWS_PACKAGE_V311 = Path(__file__).with_name("Zhishao-FieldGateway-3.1.1-Windows-x64.7z")


def check(condition, detail="参数无效", code=422):
    if not condition:
        raise HTTPException(code, detail)


def label(value):
    check(
        isinstance(value, str) and LABEL.fullmatch(value),
        "编号限 1–64 位字母、数字、点、横线和下划线",
    )
    return value


def text(value):
    check(isinstance(value, str) and 0 < len(value.strip()) <= 100)
    return value.strip()


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def expiry(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        check(dt.tzinfo and dt > datetime.now(timezone.utc), "有效期须晚于现在")
        return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds")
    except (ValueError, AttributeError, OverflowError):
        raise HTTPException(422, "有效期格式错误")


def audit(db, actor, action, target):
    db.execute("INSERT INTO audit VALUES(?,?,?,?)", (now(), actor, action, target))


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]

def record_buzzer_event(db, gateway, site, device, episode):
    inserted = db.execute("INSERT OR IGNORE INTO field_alarm_events(gateway,device,site,episode,received)"
                          " VALUES(?,?,?,?,?)", (gateway, device, site, episode, now())).rowcount
    if inserted:
        audit(db, gateway, "field_buzzer_triggered", f"{gateway}/{device}/{episode}")


def authorize(db, secret, permission=None, site=None, expected=None):
    row = db.execute(
        """SELECT gateway,site,permissions FROM keys LEFT JOIN policy USING(id)
        WHERE digest=? AND revoked IS NULL AND COALESCE(enabled,1)=1 AND (expires IS NULL OR expires>?)""",
        (hashlib.sha256(secret).digest(), now()),
    ).fetchone()
    check(row, "密钥无效、已停用或已过期", 401)
    check(not expected or expected == row["gateway"], "网关编号不匹配", 403)
    check(not site or not row["site"] or site == row["site"], "站点不匹配", 403)
    check(
        not permission
        or not row["permissions"]
        or permission in row["permissions"].split(","),
        "密钥权限不足",
        403,
    )
    return row


def issue(db, b, actor):
    gateway = label(b.get("gateway"))
    site = label(b["site"]) if b.get("site") else None
    existing = db.execute(
        "SELECT site FROM gateways WHERE gateway=?", (gateway,)
    ).fetchone()
    if existing and existing[0]:
        check(not site or site == existing[0], "网关已绑定其他站点", 409)
        site = existing[0]
    if site:
        check(
            db.execute("SELECT 1 FROM sites WHERE site=?", (site,)).fetchone(),
            "请先登记监测站",
        )
    permissions = b.get("permissions", PERMS)
    check(
        isinstance(permissions, list)
        and permissions
        and all(p in (*PERMS, ALARM_PERMISSION) for p in permissions)
    )
    check(ALARM_PERMISSION not in permissions or site, "告警控制密钥必须绑定站点")
    expires = expiry(b.get("expires"))
    kid = secrets.token_hex(8)
    key = "zfg_" + secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO gateways(gateway,site) VALUES(?,?) ON CONFLICT(gateway) DO UPDATE SET site=excluded.site",
        (gateway, site),
    )
    db.execute(
        "INSERT INTO keys VALUES(?,?,?,?,NULL)", (kid, gateway, digest(key), now())
    )
    db.execute(
        "INSERT INTO policy VALUES(?,?,?,?,?,?,1)",
        (
            kid,
            site,
            text(b.get("name", gateway)),
            text(b.get("owner", actor)),
            ",".join(permissions),
            expires,
        ),
    )
    audit(db, actor, "issue", gateway + "/" + kid)
    return dict(id=kid, gateway=gateway, site=site, key=key)


def register(app, field, admin, prefix):
    def root(value):
        return bool(admin and hmac.compare_digest(value.encode(), admin.encode()))

    def identity(db, request, roles):
        auth = request.headers.get("authorization", "")
        check(auth.startswith("Bearer "), "请登录", 401)
        token = auth[7:]
        if root(token):
            return "admin", "admin"
        row = db.execute(
            """SELECT sessions.name,CASE WHEN sessions.name='admin' THEN 'admin' ELSE role END
            FROM sessions LEFT JOIN users USING(name) WHERE digest=? AND expires>? AND (sessions.name='admin' OR enabled=1)""",
            (digest(token), now()),
        ).fetchone()
        check(row, "请重新登录", 401)
        check(row[1] in roles, "当前账号权限不足", 403)
        return tuple(row)

    @app.get(prefix + "/field-alarms")
    def field_alarms(request: Request):
        with field.connection() as db:
            identity(db, request, ("admin", "ops"))
            entries = rows(db, """SELECT a.* FROM field_alarms a JOIN gateways g USING(gateway)
                WHERE a.state IN ('A','M') AND a.site=g.site ORDER BY a.seen DESC LIMIT 100""")
            events = rows(db, """SELECT e.* FROM field_alarm_events e JOIN gateways g USING(gateway)
                WHERE e.site=g.site ORDER BY e.id DESC LIMIT 20""")
        clock = time.time()
        for entry in entries:
            seen = entry.pop("seen")
            entry["online"] = bool(entry.pop("present") and clock - seen < ALARM_FRESH_SECONDS)
            mute_until = entry.pop("mute_until")
            entry["status"] = (
                "offline" if not entry["online"] else
                "muted" if entry["state"] == "M" else
                "pending" if mute_until and mute_until > clock else
                "timeout" if mute_until else "sounding"
            )
        return {"items": entries, "events": events}

    @app.post(prefix + "/field-alarms/{gateway}/{device}/mute", status_code=202)
    def request_mute(gateway: str, device: str, request: Request, body: dict):
        episode = body.get("episode")
        check(isinstance(episode, str) and EPISODE.fullmatch(episode))
        with field.connection() as db:
            actor, _ = identity(db, request, ("admin", "ops"))
            db.execute("BEGIN IMMEDIATE")
            alarm = db.execute("""SELECT a.* FROM field_alarms a JOIN gateways g USING(gateway)
                WHERE gateway=? AND device=? AND a.site=g.site""", (label(gateway), label(device))).fetchone()
            clock = time.time()
            check(alarm and alarm["episode"] == episode and alarm["state"] == "A"
                  and alarm["present"] and clock - alarm["seen"] < ALARM_FRESH_SECONDS,
                  "当前告警已变化或设备离线，请刷新", 409)
            if not alarm["mute_until"] or alarm["mute_until"] <= clock:
                db.execute("UPDATE field_alarms SET mute_until=? WHERE gateway=? AND device=?",
                           (clock + MUTE_WINDOW_SECONDS, gateway, device))
                audit(db, actor, "field_mute_requested", f"{gateway}/{device}/{episode}")
        return {"status": "pending"}

    @app.post(prefix + "/field-alarms/sync")
    def sync_field_alarms(request: Request, body: dict):
        observations = body.get("alarms")
        events = body.get("events", [])
        check(isinstance(observations, list) and len(observations) <= 8)
        check(isinstance(events, list) and len(events) <= 64)
        for event in events:
            check(isinstance(event, dict))
            label(event.get("device"))
            episode = event.get("episode")
            check(isinstance(episode, str) and EPISODE.fullmatch(episode))
        devices = {}
        for item in observations:
            check(isinstance(item, dict))
            device = label(item.get("device"))
            state, episode = item.get("state"), item.get("episode")
            check(device not in devices and
                  ((state == "I" and episode == "") or
                   (state in ("A", "M") and isinstance(episode, str) and EPISODE.fullmatch(episode))))
            devices[device] = (state, episode)
        commands = []
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            key = authorize(db, bearer(request), ALARM_PERMISSION, expected=label(body.get("gateway")))
            gateway, site = key["gateway"], key["site"]
            check(site and ALARM_PERMISSION in (key["permissions"] or "").split(","), "缺少现场告警权限", 403)
            clock = time.time()
            for event in events:
                record_buzzer_event(db, gateway, site, event["device"], event["episode"])
            db.execute("UPDATE field_alarms SET present=0 WHERE gateway=? AND present=1", (gateway,))
            for device, (state, episode) in devices.items():
                previous = db.execute("SELECT * FROM field_alarms WHERE gateway=? AND device=?",
                                      (gateway, device)).fetchone()
                if state == "I":
                    if previous and previous["state"] != "I":
                        db.execute("""UPDATE field_alarms SET state='I',mute_until=NULL,seen=?
                            WHERE gateway=? AND device=?""", (clock, gateway, device))
                    continue
                same = previous and previous["episode"] == episode and previous["site"] == site
                # A delayed active observation cannot undo a device-confirmed mute.
                if same and previous["state"] == "M":
                    state = "M"
                if not same:
                    record_buzzer_event(db, gateway, site, device, episode)
                if state == "M" and (not same or previous["state"] != "M"):
                    audit(db, gateway, "field_buzzer_muted", f"{gateway}/{device}/{episode}")
                deadline = previous["mute_until"] if same and state == "A" else None
                db.execute("""INSERT INTO field_alarms VALUES(?,?,?,?,?,?,1,?)
                    ON CONFLICT(gateway,device) DO UPDATE SET site=excluded.site,episode=excluded.episode,
                    state=excluded.state,seen=excluded.seen,present=1,mute_until=excluded.mute_until""",
                           (gateway, device, site, episode, state, clock, deadline))
                if deadline and deadline > clock:
                    commands.append(dict(device=device, episode=episode, ttl_ms=int((deadline - clock) * 1000)))
        return {"commands": commands}

    attempts = {}
    lock = threading.Lock()

    @app.post(prefix + "/login")
    def login(request: Request, body: dict):
        address = request.headers.get("x-real-ip") or request.client.host
        with lock:
            clock = time.monotonic()
            for ip, (_, end) in list(attempts.items()):
                if end <= clock:
                    del attempts[ip]
            count, end = attempts.get(address, (0, clock + 60))
            check(count < 15, "登录过于频繁，请稍后重试", 429)
            attempts[address] = (count + 1, end)
        name = label(body.get("name", "admin"))
        password = body.get("password")
        check(isinstance(password, str) and len(password) <= 256)
        with field.connection() as db:
            user = db.execute(
                "SELECT * FROM users WHERE name=? AND enabled=1", (name,)
            ).fetchone()
            candidate = password_hash(password, user["salt"] if user else bytes(16))
            check(
                root(password)
                if name == "admin"
                else user and hmac.compare_digest(candidate, user["password"]),
                "账号或密码错误",
                401,
            )
            token = secrets.token_urlsafe(36)
            end = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
            db.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), name, end))
            audit(db, name, "login", name)
            return {"token": token}

    @app.post(prefix + "/logout")
    def logout(request: Request):
        with field.connection() as db:
            db.execute(
                "DELETE FROM sessions WHERE digest=?",
                (digest(request.headers.get("authorization", "")[7:]),),
            )
        return {"ok": True}

    def windows_package(request, path, media_type):
        with field.connection() as db:
            identity(db, request, ["admin"])
        check(path.is_file(), "现场网关安装包暂不可用", 503)
        return FileResponse(
            path,
            media_type=media_type,
            filename=path.name,
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get(prefix + "/downloads/windows-x64")
    def download_windows(request: Request):
        return windows_package(request, WINDOWS_PACKAGE, "application/zip")

    @app.get(prefix + "/downloads/windows-x64/3.1.1")
    def download_windows_v311(request: Request):
        return windows_package(request, WINDOWS_PACKAGE_V311, "application/x-7z-compressed")

    @app.post(prefix + "/pairing-code")
    def pairing_code(request: Request, body: dict):
        with field.connection() as db:
            actor, _ = identity(db, request, ["admin"])
            value = body.get("hardware")
            check(
                isinstance(value, str) and len(value) <= 64,
                "请输入 ESP32 板号或 Wi-Fi STA MAC",
            )
            mac = value.strip().lower().removeprefix("n01-")
            check(
                re.fullmatch(
                    r"[0-9a-f]{12}|(?:[0-9a-f]{2}:){5}[0-9a-f]{2}|(?:[0-9a-f]{2}-){5}[0-9a-f]{2}",
                    mac,
                ),
                "请核对板号，示例格式为 N01- 后接 12 位十六进制字符",
            )
            hardware = "N01-" + mac.replace(":", "").replace("-", "")
            key = os.environ.get("EDGE_FIELD_PAIRING_KEY", "")
            check(
                re.fullmatch(r"[0-9a-fA-F]{64}", key),
                "此服务器尚未配置现场配对密钥",
                503,
            )
            signature = hmac.digest(
                bytes.fromhex(key), ("label-v1/" + hardware).encode("ascii"), "sha256"
            )
            code = int.from_bytes(signature[:4], "big") % 100_000_000
            audit(db, actor, "查询机器码", hardware)
        return JSONResponse(
            {"hardware": hardware, "code": f"{code:08d}"},
            headers={"Cache-Control": "no-store"},
        )

    @app.post(prefix + "/users")
    def account(request: Request, body: dict):
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            actor, _ = identity(db, request, ["admin"])
            name = label(body.get("name"))
            role = body.get("role")
            check(name != "admin" and role in ROLES)
            enabled = body.get("enabled", True)
            check(type(enabled) is bool)
            password = body.get("password")
            if password:
                check(
                    isinstance(password, str) and 12 <= len(password) <= 256,
                    "密码需 12–256 字符",
                )
                salt = secrets.token_bytes(16)
                db.execute(
                    "INSERT OR REPLACE INTO users VALUES(?,?,?,?,?)",
                    (name, role, salt, password_hash(password, salt), enabled),
                )
            else:
                check(
                    db.execute(
                        "UPDATE users SET role=?,enabled=? WHERE name=?",
                        (role, enabled, name),
                    ).rowcount,
                    "新账号需要密码",
                )
            db.execute("DELETE FROM sessions WHERE name=?", (name,))
            audit(db, actor, "account", f"{name} {role} enabled={enabled}")
        return {"ok": True}

    @app.post(prefix + "/sites")
    def site(request: Request, body: dict):
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            actor, role = identity(db, request, ["admin", "member"])
            site = label(body.get("site"))
            public = body.get("public", False)
            check(type(public) is bool)
            old = db.execute(
                "SELECT public FROM sites WHERE site=?", (site,)
            ).fetchone()
            check(
                role == "admin" or public == bool(old and old[0]),
                "仅管理员可更改公开范围",
                403,
            )
            db.execute(
                "INSERT OR REPLACE INTO sites VALUES(?,?,?)",
                (site, text(body.get("name")), public),
            )
            audit(db, actor, "site", f"{site} public={public}")
        return {"ok": True}

    def key_list(db):
        return rows(
            db,
            """SELECT id,gateway,created,revoked,site,name,owner,permissions,expires,COALESCE(enabled,1) enabled
            FROM keys LEFT JOIN policy USING(id) ORDER BY keys.rowid DESC""",
        )

    @app.get(prefix + "/keys")
    def keys(request: Request):
        with field.connection() as db:
            identity(db, request, ["admin"])
            return key_list(db)

    @app.post(prefix + "/keys")
    def create(request: Request, body: dict):
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            actor, _ = identity(db, request, ["admin"])
            return issue(db, body, actor)

    @app.delete(prefix + "/keys/{kid}")
    def revoke(request: Request, kid: str):
        return change(request, kid, "revoke")

    @app.post(prefix + "/keys/{kid}/{action}")
    def change(request: Request, kid: str, action: str):
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            actor, _ = identity(db, request, ["admin"])
            row = next((k for k in key_list(db) if k["id"] == kid), None)
            check(row, "密钥不存在", 404)
            if action == "delete":
                db.execute("DELETE FROM keys WHERE id=?", (kid,))
                db.execute("DELETE FROM policy WHERE id=?", (kid,))
                audit(db, actor, "删除密钥", kid)
                return {"deleted": True}
            check(action in ("revoke", "rotate", "enable", "disable"))
            check(not row["revoked"] or action == "revoke", "已撤销", 409)
            audit(db, actor, action, kid)
            if action in ("enable", "disable"):
                db.execute(
                    "INSERT INTO policy(id,enabled) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
                    (kid, action == "enable"),
                )
                return {"enabled": action == "enable"}
            db.execute(
                "UPDATE keys SET revoked=COALESCE(revoked,?) WHERE id=?", (now(), kid)
            )
            if action == "rotate":
                check(row["enabled"], "请先启用密钥")
                row.update(
                    name=row["name"] or row["gateway"],
                    owner=row["owner"] or actor,
                    permissions=(row["permissions"] or ",".join(PERMS)).split(","),
                )
                return issue(db, row, actor)
            return {"revoked": True}

    @app.get(prefix + "/identity")
    def who(request: Request):
        with field.connection() as db:
            row = authorize(db, bearer(request))
            return dict(
                gateway_id=row["gateway"],
                site=row["site"],
                permissions=(row["permissions"] or ",".join(PERMS)).split(","),
            )

    @app.post(prefix + "/heartbeat")
    def heartbeat(request: Request, body: dict):
        report = {}
        for k in ("Pending", "Uploaded", "Rejected", "Remaining", "Batch"):
            n = body.get(k, 0)
            check(type(n) is int and 0 <= n < 2**63)
            report[k] = n
        check(report["Remaining"] <= report["Batch"])
        report["Version"] = text(body.get("Version", "unknown"))
        devices = body.get("Devices", [])
        check(isinstance(devices, list) and len(devices) <= 512)
        report["Devices"] = []
        for d in devices:
            check(
                isinstance(d, dict)
                and d.get("Decision") in ("approved", "blocked", "pending")
                and type(d.get("Online")) is bool
            )
            report["Devices"].append(
                dict(
                    Client=label(d.get("Client")),
                    Decision=d["Decision"],
                    Online=d["Online"],
                    Seen=text(d.get("Seen", "—")),
                )
            )
        with field.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            key = authorize(
                db, bearer(request), "heartbeat", expected=label(body.get("Gateway"))
            )
            db.execute(
                "UPDATE gateways SET beat=?,report=? WHERE gateway=?",
                (now(), json.dumps(report), key["gateway"]),
            )
        return {"ok": True}

    @app.get(prefix + "/console")
    def console(request: Request):
        with field.connection() as db:
            actor, role = identity(db, request, ROLES)
            result = dict(actor=actor, role=role)
            if role == "guest":
                return result
            result["sites"] = rows(db, "SELECT * FROM sites ORDER BY site")
            clock = datetime.now(timezone.utc)
            cutoff = (clock - timedelta(minutes=1)).isoformat()
            gateways = rows(
                db,
                """SELECT g.*,count(s.id) total,max(s.cloud_at) last,count(CASE WHEN s.cloud_at>=? THEN 1 END) rate
                FROM gateways g LEFT JOIN samples s ON s.gateway=g.gateway AND s.probe=0 GROUP BY g.gateway
                HAVING count(s.id)>0 OR g.beat IS NOT NULL OR EXISTS (SELECT 1 FROM keys k WHERE k.gateway=g.gateway AND k.revoked IS NULL)""",
                (cutoff,),
            )
            for g in gateways:
                g["online"] = bool(
                    g["beat"]
                    and (clock - datetime.fromisoformat(g["beat"])).total_seconds() < 90
                )
                g["report"] = json.loads(g["report"] or "{}")
            result["gateways"] = gateways
            if role == "admin":
                result.update(
                    keys=key_list(db),
                    users=rows(db, "SELECT name,role,enabled FROM users"),
                    audit=rows(db, "SELECT * FROM audit ORDER BY rowid DESC LIMIT 200"),
                )
            return result

    @app.get(prefix + "/streams")
    def streams(request: Request, site: str = "", gateway: str = "", device: str = ""):
        with field.connection() as db:
            db.execute("BEGIN")
            private = (
                bool(request.headers.get("authorization"))
                and identity(db, request, ROLES)[1] != "guest"
            )
            catalog = rows(
                db,
                """SELECT s.site,sites.name,s.gateway,s.device,count(*) total FROM samples s LEFT JOIN sites USING(site)
                WHERE probe=0 AND (? OR (public=1 AND s.id IN (SELECT id FROM bound_samples)))
                AND COALESCE(json_extract(payload,'$.experiment.run_id'),'') NOT LIKE 'REAL_REPLAY|%'
                GROUP BY s.site,s.gateway,s.device ORDER BY s.site,s.gateway,s.device""",
                (private,),
            )
            samples = []
            if any(
                (r["site"], r["gateway"], r["device"]) == (site, gateway, device)
                for r in catalog
            ):
                for r in db.execute(
                    """SELECT edge_at,cloud_at,payload FROM samples WHERE site=? AND gateway=? AND device=? AND probe=0 AND (? OR id IN (SELECT id FROM bound_samples))
                    AND COALESCE(json_extract(payload,'$.experiment.run_id'),'') NOT LIKE 'REAL_REPLAY|%' ORDER BY id DESC LIMIT 60""",
                    (site, gateway, device, private),
                ):
                    p = json.loads(r["payload"])
                    samples.append(
                        dict(
                            edge=r["edge_at"],
                            cloud=r["cloud_at"],
                            **{
                                k: p.get(k)
                                for k in (
                                    "seq",
                                    "boot_id",
                                    "timestamp_ms",
                                    "time_synced",
                                    "soil",
                                    "imu",
                                    "system",
                                )
                            },
                        )
                    )
            return dict(
                source="REAL", scope="TEST_ONLY", streams=catalog, samples=samples
            )


def bearer(request):
    auth = request.headers.get("authorization", "")
    check(auth.startswith("Bearer "), "需要网关密钥", 401)
    return auth[7:].encode()
