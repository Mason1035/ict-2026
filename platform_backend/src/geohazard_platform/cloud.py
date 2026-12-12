"""Optional cloud projection of the four public demo stations.

SQLite stays authoritative. The writer never holds the ingestion lock during
network IO. A candidate uses session-local PostgreSQL tables and a separate TTL key.
"""
from __future__ import annotations

import json
import logging
import os
import time
from uuid import uuid4

from .dashboard import project
from .database import Database, utc_now
from .demo import SHOWCASE_SITE, SHOWCASE_STATIONS, SHOWCASE_MAX_ROWS

DEVICES = tuple(s["device_id"] for s in SHOWCASE_STATIONS)
TTL = 30
INTERVAL = 4
logger = logging.getLogger(__name__)


class CloudShowcase:
    def __init__(self, db: Database, demo_enabled: bool):
        self.db = db
        self.mode = os.getenv("GEOHAZARD_CLOUD_MODE", "off")
        self.preview = os.getenv("GEOHAZARD_CLOUD_PREVIEW") == "1"
        self.enabled = demo_enabled and self.mode in ("local", "huaweicloud")
        self.key = "zhishao:showcase:v1:" + ("check-" + uuid4().hex if self.preview else "latest")
        self.pg = self.cache = None
        self._since = ""
        self._committed: str | None = None
        self._synced = 0.0
        self._last_error = None
        self._state = "starting" if self.enabled else "not_connected"
        if self.mode not in ("local", "huaweicloud", "off"):
            raise ValueError("GEOHAZARD_CLOUD_MODE must be off, local or huaweicloud")

    def status(self) -> dict:
        expired = self._committed is not None and time.monotonic() - self._synced >= TTL
        state = "stale" if expired and self._state == "connected" else self._state
        return {"state": state, "mode": self.mode, "preview": self.preview, "ttl": TTL,
                "last_sync": self._since or None, "error": self._last_error}

    def _samples(self):
        # Never copy credentials, field data, arbitrary MOCK injections or raw payloads.
        with self.db.connection() as c:
            rows = c.execute(
                """SELECT * FROM telemetry WHERE site_id=? AND source='MOCK' AND scope='TEST_ONLY'
                   AND transport='backend_demo' AND device_id IN (?,?,?,?) AND received_at>=?
                   AND json_extract(context_json,'$.showcase_station')=1
                   ORDER BY received_at DESC, id DESC LIMIT ?""",
                (SHOWCASE_SITE, *DEVICES, self._since, len(DEVICES) * SHOWCASE_MAX_ROWS),
            ).fetchall()
        for row in rows:
            reading = project(row)
            yield (row["id"], row["device_id"], row["seq"], row["received_at"],
                   reading["sensors"]["moisture"], reading["sensors"]["tilt"],
                   reading["risk"]["final_score"])

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        env = os.environ
        self.pg = psycopg.connect(
            host=env["GEOHAZARD_RDS_HOST"], port=int(env.get("GEOHAZARD_RDS_PORT", "5432")),
            dbname=env["GEOHAZARD_RDS_DATABASE"], user=env["GEOHAZARD_RDS_USER"],
            password=env["GEOHAZARD_RDS_PASSWORD"], connect_timeout=3,
            sslmode="require" if self.mode == "huaweicloud" else "prefer",
            options="-c statement_timeout=4000 -c lock_timeout=2000", row_factory=dict_row,
        )
        with self.pg.transaction():
            kind = "TEMP" if self.preview else ""
            self.pg.execute(f"""CREATE {kind} TABLE IF NOT EXISTS zhishao_showcase_v1 (
                id text PRIMARY KEY, device_id text NOT NULL, seq bigint NOT NULL,
                received_at timestamptz NOT NULL, moisture real, tilt real, score real)""")
            self.pg.execute("""CREATE INDEX IF NOT EXISTS zhishao_showcase_time
                               ON zhishao_showcase_v1 (device_id, received_at DESC, id DESC)""")

    def _archive(self, rows: list[tuple]) -> str:
        if self.pg is None or self.pg.closed:
            self._connect()
        stations = []
        with self.pg.transaction(), self.pg.cursor() as cur:
            if rows:
                cur.executemany(
                    """INSERT INTO zhishao_showcase_v1
                       (id, device_id, seq, received_at, moisture, tilt, score)
                       VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""", rows)
            for device in DEVICES:
                cur.execute(
                    """SELECT seq, received_at, moisture, tilt, score FROM zhishao_showcase_v1
                       WHERE device_id=%s ORDER BY received_at DESC, id DESC LIMIT 24""", (device,))
                recent = cur.fetchall()
                if recent:
                    for point in recent:
                        point["received_at"] = point["received_at"].isoformat()
                    stations.append({"device_id": device, "points": recent[::-1]})
        return json.dumps({"stations": stations, "synced_at": utc_now()}, allow_nan=False)

    def _cache(self):
        if self.cache is None:
            from redis import Redis
            from redis.backoff import NoBackoff
            from redis.retry import Retry

            self.cache = Redis(
                host=os.environ["GEOHAZARD_DCS_HOST"], port=int(os.getenv("GEOHAZARD_DCS_PORT", "6379")),
                password=os.environ["GEOHAZARD_DCS_PASSWORD"], decode_responses=True,
                socket_connect_timeout=0.5, socket_timeout=0.5, retry=Retry(NoBackoff(), 0),
            )
        return self.cache

    def _failed(self, service: str, exc: Exception):
        # Driver messages may contain internal addresses and connection details.
        if self._last_error != service:
            logger.warning("Showcase %s unavailable (%s)", service, type(exc).__name__)
        self._last_error = service
        self._state = "degraded"

    def sync(self):
        if not self.enabled:
            return
        try:
            # A fresh PostgreSQL session lost its temporary table. Rebuild
            # the whole bounded preview window, not just the latest reading.
            if self.preview and (self.pg is None or self.pg.closed):
                self._since = ""
            rows = list(self._samples())
            committed = self._archive(rows)
            self._committed = committed
            self._synced = time.monotonic()
            if rows:
                self._since = rows[0][3]
        except Exception as exc:
            self._failed("postgresql", exc)
            if self.pg is not None:
                self.pg.close()
                self.pg = None
            if self.preview:
                self._since = ""
            return
        try:
            cache = self._cache()
            cache.set(self.key, committed, ex=TTL)
            if cache.get(self.key) != committed:
                raise ValueError("Cache read-back mismatch")
        except Exception as exc:
            self._failed("redis", exc)
            return
        self._last_error = None
        self._state = "connected"

    def read(self) -> dict:
        # Only an explicit request for the cloud tab touches the cache.
        expected = self._committed
        if not expected or time.monotonic() - self._synced >= TTL:
            return {"via": "none", "stations": [], "synced_at": None}
        if self._state == "connected":
            try:
                cached = self._cache().get(self.key)
                if cached == expected:
                    return {"via": "redis", **json.loads(cached)}
            except Exception as exc:
                self._failed("redis", exc)
        # Never expose an unchecked cache value. Show the last committed query
        # result until its TTL, even if the next archive transaction has failed.
        return {"via": "postgresql_snapshot", **json.loads(expected)}

    def close(self):
        if self.pg is not None:
            self.pg.close()
        if self.cache is not None:
            self.cache.close()
