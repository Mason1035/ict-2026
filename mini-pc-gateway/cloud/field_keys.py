"""Revocable SHA-256 digests for high-entropy gateway keys and tenant-isolated field telemetry."""

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi import HTTPException

LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class FieldStore:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def initialize(self):
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS keys(id TEXT PRIMARY KEY, gateway TEXT NOT NULL, digest BLOB UNIQUE NOT NULL, created TEXT NOT NULL, revoked TEXT);
            CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY, gateway TEXT NOT NULL, site TEXT NOT NULL, device TEXT NOT NULL, boot INTEGER NOT NULL, seq INTEGER NOT NULL, payload TEXT NOT NULL, edge_at TEXT NOT NULL, cloud_at TEXT NOT NULL, probe INTEGER NOT NULL, UNIQUE(gateway,probe,site,device,boot,seq));
            CREATE INDEX IF NOT EXISTS last_upload ON samples(gateway,probe,id);
            """)

            from management import SCHEMA

            db.executescript(SCHEMA)

    def owner(self, secret, db):
        from management import authorize

        return authorize(db, secret)["gateway"]

    def receive(self, secret, sample, observed, probe, expected=None):
        body = json.dumps(
            sample, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        identity = {
            key: sample[key] for key in ("site_id", "device_id", "boot_id", "seq")
        }
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            from management import authorize

            key = authorize(db, secret, "upload", sample["site_id"], expected)
            gateway = key["gateway"]
            args = (gateway, int(probe), *identity.values())
            row = db.execute(
                "SELECT id,payload FROM samples WHERE gateway=? AND probe=? AND site=? AND device=? AND boot=? AND seq=?",
                args,
            ).fetchone()
            if row and row["payload"] != body:
                raise HTTPException(409, "同一设备和采样编号已存在不同内容")
            rid = (
                row["id"]
                if row
                else db.execute(
                    "INSERT INTO samples(gateway,probe,site,device,boot,seq,payload,edge_at,cloud_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (*args, body, observed, now()),
                ).lastrowid
            )
            if not row and key["site"] and not probe:
                db.execute("INSERT INTO bound_samples VALUES(?)", (rid,))
        return dict(
            durable=True,
            store="software_probe" if probe else "device",
            status="duplicate" if row else "accepted",
            telemetry_id=str(rid),
            identity=identity,
            scope="TEST_ONLY",
            node_cleanup_authorized=False,
        )

    def status(self, secret):
        with self.connection() as db:
            db.execute("BEGIN")
            from management import authorize

            key = authorize(db, secret, "read")
            gateway = key["gateway"]
            count = db.execute(
                "SELECT count(*) FROM samples WHERE gateway=? AND probe=0 AND (? IS NULL OR site=?)",
                (gateway, key["site"], key["site"]),
            ).fetchone()[0]
            row = db.execute(
                "SELECT * FROM samples WHERE gateway=? AND probe=0 AND (? IS NULL OR site=?) ORDER BY id DESC LIMIT 1",
                (gateway, key["site"], key["site"]),
            ).fetchone()
        last = (
            None
            if row is None
            else dict(
                cloud_received_at=row["cloud_at"],
                edge_received_at=row["edge_at"],
                payload=json.loads(row["payload"]),
            )
        )
        return dict(
            gateway_id=gateway,
            count=count,
            last_uploaded=last,
            scope="TEST_ONLY",
            source="REAL",
        )
