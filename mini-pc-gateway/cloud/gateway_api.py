"""Authenticated MQTT-to-HTTPS relay for the Windows bench gateway."""

import json
import os
import management
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from field_keys import FieldStore, LABEL
from fastapi.concurrency import run_in_threadpool
from geohazard_platform import real_test
from geohazard_platform.telemetry import (
    IngestionError,
    ingest_telemetry,
    validate_telemetry,
)

PREFIX = "/api/v1/edge"
MAX_BODY = 32768


def make_app(db_path, token, admin=None):
    if len(token) < 32 or not token.isascii():
        raise ValueError("Configure a dedicated gateway credential")
    field = FieldStore(Path(db_path).with_name("field_gateways.sqlite3"))
    store = real_test.RealTestDatabase(db_path)
    probe_store = real_test.RealTestDatabase(
        Path(db_path).with_name("software_probe.sqlite3")
    )

    @asynccontextmanager
    async def lifespan(_):
        store.initialize()
        field.initialize()
        probe_store.initialize()
        try:
            yield
        finally:
            store.close()
            probe_store.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def authenticate(request):
        supplied = request.headers.get("authorization", "").encode("latin-1")
        if supplied.startswith(b"Bearer zfg_"):
            secret = supplied[7:]
            with field.connection() as db:
                field.owner(secret, db)
            return secret
        if not secrets.compare_digest(supplied, ("Bearer " + token).encode("ascii")):
            raise HTTPException(
                401,
                "Gateway credential required",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @app.get("/gateway-keys")
    def page():
        return FileResponse(
            Path(__file__).with_name("keys.html"),
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
            },
        )

    management.register(app, field, admin, PREFIX)

    def store_message(envelope, probe, secret, expected):
        names = {"topic", "edge_received_at", "payload"}
        if (
            not isinstance(envelope, dict)
            or set(envelope) != names
            or not isinstance(envelope["topic"], str)
            or (secret is None and envelope["topic"] != real_test.TOPIC)
        ):
            raise HTTPException(
                422,
                "Expected the configured NODE-01 topic, edge_received_at and payload",
            )
        try:
            observed = datetime.fromisoformat(
                envelope["edge_received_at"].replace("Z", "+00:00")
            )
            if observed.utcoffset() is None:
                raise ValueError()
            observed = observed.astimezone(timezone.utc).isoformat(
                timespec="milliseconds"
            )
        except (ValueError, TypeError, AttributeError, OverflowError):
            raise HTTPException(
                422, "Invalid edge_received_at, expected timezone-aware ISO 8601"
            )
        payload = envelope["payload"]
        if not isinstance(payload, dict) or any(
            not isinstance(payload.get(k), str) or not LABEL.fullmatch(payload[k])
            for k in ("site_id", "device_id")
        ):
            raise HTTPException(422, "站点或设备编号无效")
        errors = validate_telemetry(payload, topic=envelope["topic"])
        if errors:
            raise HTTPException(422, errors[:8])
        if secret is not None:
            return field.receive(secret, payload, observed, probe, expected)
        try:
            target = probe_store if probe else store
            receipt = ingest_telemetry(
                target,
                envelope["payload"],
                source="REAL",
                scope="TEST_ONLY",
                transport="mqtt",
                topic=real_test.TOPIC,
                connector_id="windows-mini-01",
                context={
                    "edge_received_at": observed,
                    "uplink": "https",
                    "gateway_id": "windows-mini-01",
                    "software_probe": probe,
                },
            )
            return {**receipt, "store": "software_probe" if probe else "device"}
        except IngestionError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc

    @app.post(PREFIX + "/telemetry")
    async def receive(request: Request, probe: bool = False):
        secret = await run_in_threadpool(authenticate, request)
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            raise HTTPException(415, "Expected application/json")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY:
                raise HTTPException(413, "Packet too large")
            body.extend(chunk)
        try:
            envelope = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            raise HTTPException(422, "Invalid UTF-8 JSON")
        return await run_in_threadpool(
            store_message, envelope, probe, secret, request.headers.get("x-gateway-id")
        )

    @app.get(PREFIX + "/status")
    def status(request: Request):
        secret = authenticate(request)
        if secret is not None:
            return field.status(secret)
        with store.connection() as conn:
            count = conn.execute("SELECT count(*) FROM telemetry").fetchone()[0]
            row = conn.execute(
                "SELECT received_at, context_json, payload_json FROM telemetry ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        latest = (
            None
            if row is None
            else {
                "cloud_received_at": row["received_at"],
                "edge_received_at": json.loads(row["context_json"])["edge_received_at"],
                "payload": json.loads(row["payload_json"]),
            }
        )
        return {
            "gateway_id": "windows-mini-01",
            "source": "REAL",
            "scope": "TEST_ONLY",
            "count": count,
            "last_uploaded": latest,
        }

    return app


def factory():
    return make_app(
        Path(os.environ["EDGE_DATA_DIR"]) / "real_test.sqlite3",
        os.environ["EDGE_TOKEN"],
        os.environ.get("EDGE_ADMIN"),
    )
