"""Explicit MOCK/TEST_ONLY source, persisted independently of operational devices."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
from threading import RLock
from uuid import uuid4

from .database import Database, utc_now
from .telemetry import ingest_telemetry

SITE = "DEMO"
DEVICE = "DEMO-NODE-01"
SHOWCASE_SITE = "DEMO-OBS"
SHOWCASE_HISTORY_POINTS = 48
SHOWCASE_MAX_ROWS = 240
SHOWCASE_TICK_STRIDE = 3
GRAVITY = 9.80665

SCENARIOS = {
    "A": {"moisture": 42.0, "tilt": 6.5, "vibration": .18, "rain": 8.0, "crack": 1.2},
    "B": {"moisture": 71.0, "tilt": 10.8, "vibration": .27, "rain": 43.0, "crack": 2.4},
    "C": {"moisture": 78.0, "tilt": 18.6, "vibration": .52, "rain": 36.0, "crack": 5.8},
    "D": {"moisture": 91.0, "tilt": 26.4, "vibration": .94, "rain": 67.0, "crack": 11.2},
}
RANGES = {"moisture": 100, "tilt": 45, "vibration": 2, "rain": 100, "crack": 20}
WEIGHTS = {"moisture": .16, "tilt": .28, "vibration": .20, "rain": .12, "crack": .24}

# Four dedicated MOCK/TEST_ONLY showcase stations so public read-only observers
# can inspect every typical geological evolution stage with live physical curves.
SHOWCASE_STATIONS = (
    {
        "device_id": "MOCK-SLOPE-01",
        "scenario": "A",
        "run_id": "DEMO-SHOWCASE-A-BASELINE",
        "start": {"moisture": 40.4, "tilt": 6.1, "vibration": 0.16, "rain": 6.0, "crack": 1.05},
        "target": {"moisture": 42.6, "tilt": 6.6, "vibration": 0.19, "rain": 8.4, "crack": 1.22},
        "amp": {"moisture": 1.9, "tilt": 0.36, "vibration": 0.028, "rain": 2.2, "crack": 0.09},
        "phase": 0.4,
        "alarms": (),
    },
    {
        "device_id": "MOCK-SLOPE-02",
        "scenario": "B",
        "run_id": "DEMO-SHOWCASE-B-RAIN",
        "start": {"moisture": 56.5, "tilt": 8.1, "vibration": 0.20, "rain": 26.0, "crack": 1.65},
        "target": {"moisture": 72.4, "tilt": 11.0, "vibration": 0.29, "rain": 45.5, "crack": 2.52},
        "amp": {"moisture": 2.3, "tilt": 0.58, "vibration": 0.042, "rain": 6.4, "crack": 0.18},
        "phase": 1.7,
        "alarms": (),
    },
    {
        "device_id": "MOCK-SLOPE-03",
        "scenario": "C",
        "run_id": "DEMO-SHOWCASE-C-DISPLACEMENT",
        "start": {"moisture": 70.5, "tilt": 13.4, "vibration": 0.34, "rain": 31.0, "crack": 3.55},
        "target": {"moisture": 79.2, "tilt": 18.9, "vibration": 0.54, "rain": 37.5, "crack": 5.95},
        "amp": {"moisture": 2.1, "tilt": 0.88, "vibration": 0.075, "rain": 4.2, "crack": 0.34},
        "phase": 3.1,
        "alarms": (
            (
                "WARNING",
                73.4,
                "MOCK 演示预警：饱和土体叠加坡顶 IMU 倾角持续攀升与微振动脉冲，演示指数进入偏高区间（非正式告警）。",
            ),
        ),
    },
    {
        "device_id": "MOCK-SLOPE-04",
        "scenario": "D",
        "run_id": "DEMO-SHOWCASE-D-CRITICAL",
        "start": {"moisture": 82.0, "tilt": 20.4, "vibration": 0.64, "rain": 51.0, "crack": 7.60},
        "target": {"moisture": 91.6, "tilt": 26.8, "vibration": 0.96, "rain": 68.5, "crack": 11.45},
        "amp": {"moisture": 2.0, "tilt": 1.15, "vibration": 0.095, "rain": 6.8, "crack": 0.55},
        "phase": 4.6,
        "alarms": (
            (
                "WARNING",
                76.2,
                "MOCK 演示预警：强降雨引发坡体倾角与裂缝协同突增，进入偏高预警阶段（TEST_ONLY）。",
            ),
            (
                "EMERGENCY",
                91.8,
                "MOCK 极端演练告警：多模态指标同时突破演示临界阈值，触发三维滑移与极高演示预警（非真实灾害）。",
            ),
        ),
    },
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _adc_raw(pct: float) -> int:
    # Realistic SEN0193 + ADS1115 inverse linear response (~21200 dry to ~10400 wet)
    return int(round(_clamp(21200.0 - pct * 108.0, 9000.0, 24000.0)))


def demo_risk(sensors: dict) -> float:
    def weighted(values):
        return sum(max(0, min(1, values[key] / RANGES[key])) * WEIGHTS[key] for key in RANGES)
    points = [(0, 0), *[(weighted(v), score) for v, score in zip(SCENARIOS.values(), (18, 46, 72, 91))], (1, 100)]
    value = weighted(sensors)
    for lower, upper in zip(points, points[1:]):
        if value <= upper[0]:
            return max(0, min(100, lower[1] + (value - lower[0]) / (upper[0] - lower[0]) * (upper[1] - lower[1])))
    return 100.0


def _wave(step: int, phase: float) -> float:
    return (
        0.55 * math.sin(step * 0.23 + phase)
        + 0.30 * math.cos(step * 0.51 + phase * 1.7)
        + 0.15 * math.sin(step * 0.97 + phase * 0.6)
    )


def showcase_sensors(station: dict, step: int, *, ramp_steps: int = SHOWCASE_HISTORY_POINTS) -> tuple[dict, float]:
    progress = min(1.0, step / max(1, ramp_steps - 1))
    # Smooth S-curve hydrological/geomechanical progression
    eased = progress * progress * (3.0 - 2.0 * progress)
    phase = station["phase"]
    sensors = {}
    for index, key in enumerate(("moisture", "tilt", "vibration", "rain", "crack")):
        base = station["start"][key] + (station["target"][key] - station["start"][key]) * eased
        # Secondary burst component on vibration & tilt for C/D stations
        wave = _wave(step, phase + index * 1.15)
        if key == "vibration" and station["scenario"] in {"C", "D"}:
            pulse = max(0.0, math.sin(step * 0.37 + phase)) ** 4
            wave += 0.55 * pulse
        decimals = 2 if key == "vibration" else 1
        sensors[key] = round(_clamp(base + station["amp"][key] * wave, 0.0, float(RANGES[key])), decimals)
    growth = round((station["target"]["moisture"] - station["start"]["moisture"]) / max(1.0, ramp_steps / 30.0) * (1.0 - 0.5 * eased), 2)
    return sensors, growth


def _live_demo_sensors(base_sensors: dict, scenario: str, step: int) -> dict:
    """Gentle physical micro-variation for live background ticks on DEMO-NODE-01.

    Explicit /demo/scenario, /demo/step and /demo/reset calls keep exact fixture
    values; background ticks add subtle realistic waves while preserving scenario
    score band integrity (including floor(score)==18 for Scenario A).
    """
    w1 = 0.5 + 0.5 * math.sin(step * 0.27)
    w2 = 0.5 + 0.5 * math.cos(step * 0.43 + 0.8)
    w3 = 0.5 + 0.5 * math.sin(step * 0.61 + 1.9)
    scale = 0.55 if scenario == "A" else 1.0
    return {
        "moisture": round(_clamp(base_sensors["moisture"] + (w1 * 1.8 - 0.15) * scale, 0.0, 100.0), 1),
        "tilt": round(_clamp(base_sensors["tilt"] + (w2 * 0.24 - 0.02) * scale, 0.0, 45.0), 2),
        "vibration": round(_clamp(base_sensors["vibration"] + (w3 * 0.025) * scale, 0.0, 2.0), 3),
        "rain": round(_clamp(base_sensors["rain"] + (w1 * 1.4 - 0.1) * scale, 0.0, 100.0), 1),
        "crack": round(_clamp(base_sensors["crack"] + (w2 * 0.06) * scale, 0.0, 20.0), 2),
    }


def fixture_payload(
    state: dict,
    *,
    site_id: str = SITE,
    device_id: str = DEVICE,
    run_id: str = "BACKEND-DEMO",
    growth_pct_min: float = 0.0,
) -> dict:
    sensors = state["sensors"]
    score = demo_risk(sensors)
    level = "NORMAL" if score < 30 else "WATCH" if score < 60 else "WARNING" if score < 80 else "EMERGENCY"
    moisture = _clamp(float(sensors["moisture"]), 0.0, 100.0)
    # Stratified slope moisture: toe slightly wetter than crest; average equals moisture exactly.
    spread = min(2.6, moisture, 100.0 - moisture)
    top_pct = round(moisture - spread, 2)
    middle_pct = round(moisture, 2)
    toe_pct = round(moisture + spread, 2)

    top_tilt = _clamp(float(sensors["tilt"]), 0.0, 45.0)
    toe_tilt = _clamp(top_tilt * 0.84, 0.0, 45.0)
    top_vib = max(0.0, float(sensors["vibration"])) * GRAVITY
    toe_vib = top_vib * 0.82
    step = int(state.get("seq", 0))

    imu_rows = []
    for name, tilt_val, vib_val, azimuth in (
        ("top", top_tilt, top_vib, 0.58),
        ("toe", toe_tilt, toe_vib, 0.44),
    ):
        tilt_rad = math.radians(tilt_val)
        ax = round(GRAVITY * math.sin(tilt_rad) * math.cos(azimuth), 4)
        ay = round(GRAVITY * math.sin(tilt_rad) * math.sin(azimuth), 4)
        az = round(GRAVITY * math.cos(tilt_rad), 4)
        rate = round((0.12 + vib_val * 0.18) * math.sin(step * 0.35 + azimuth), 4)
        imu_rows.append(
            {
                "id": name,
                "valid": True,
                "ax": ax,
                "ay": ay,
                "az": az,
                "gx": round(rate * 0.65, 4),
                "gy": round(-rate * 0.45, 4),
                "gz": round(rate * 0.25, 4),
                "tilt_deg": round(tilt_val, 3),
                "tilt_rate_dps": abs(rate),
                "vibration_rms": round(vib_val, 5),
            }
        )

    rain_val = float(sensors.get("rain", 0.0))
    rain_level = 0 if rain_val < 12 else 1 if rain_val < 30 else 2 if rain_val < 55 else 3
    return {
        "schema": "zhifang.telemetry.v2",
        "site_id": site_id,
        "device_id": device_id,
        "boot_id": state["boot_id"],
        "seq": state["seq"],
        "timestamp_ms": None,
        "time_synced": False,
        "uptime_ms": state["elapsed_seconds"] * 1000,
        "imu": imu_rows,
        "soil": {
            "top_raw": _adc_raw(top_pct),
            "middle_raw": _adc_raw(middle_pct),
            "toe_raw": _adc_raw(toe_pct),
            "top_pct": top_pct,
            "middle_pct": middle_pct,
            "toe_pct": toe_pct,
            "avg_pct": round(moisture, 2),
            "growth_pct_min": round(growth_pct_min, 2),
        },
        "experiment": {"run_id": run_id, "rain_level": rain_level},
        "risk": {"sensor_score": score, "level": level, "reason_mask": None},
        # These flags describe the MOCK producer; actual broker status is separate.
        "system": {
            "wifi_up": False,
            "mqtt_up": False,
            "lora_ready": False,
            "sd_ok": False,
            "edge_online": False,
            "sensor_degraded": False,
        },
    }


class BackendDemo:
    def __init__(self, db: Database, enabled=True, *, ingest=ingest_telemetry):
        self._ingest = ingest
        self.db, self.enabled, self._lock = db, enabled, RLock()
        with db.connection() as c:
            c.execute("CREATE TABLE IF NOT EXISTS platform_settings(key TEXT PRIMARY KEY,value_json TEXT NOT NULL)")
        if self._load() is None:
            self._save({
                "running": bool(enabled),
                "scenario": "A",
                "elapsed_seconds": 0,
                "boot_id": 1,
                "seq": 0,
                "sensors": dict(SCENARIOS["A"]),
            })

    def _load(self):
        with self.db.connection() as c:
            row = c.execute("SELECT value_json FROM platform_settings WHERE key='demo'").fetchone()
        return json.loads(row[0]) if row else None

    def _save(self, value):
        with self.db.connection() as c:
            c.execute(
                "INSERT INTO platform_settings VALUES('demo',?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                (json.dumps(value),),
            )

    def _load_showcase(self) -> dict:
        with self.db.connection() as c:
            row = c.execute("SELECT value_json FROM platform_settings WHERE key='demo_showcase'").fetchone()
        return json.loads(row[0]) if row else {}

    def _save_showcase(self, value: dict) -> None:
        with self.db.connection() as c:
            c.execute(
                "INSERT INTO platform_settings VALUES('demo_showcase',?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                (json.dumps(value),),
            )

    def state(self):
        return {**self._load(), "enabled": self.enabled, "source": "MOCK", "scope": "TEST_ONLY"}

    def sample(self, *, advance=False, live_wave=False):
        with self._lock:
            state = self._load()
            if not self.enabled:
                return self.state()
            state["seq"] += 1
            if advance:
                state["elapsed_seconds"] += 1
            self._save(state)
            emit_sensors = (
                _live_demo_sensors(state["sensors"], state["scenario"], state["seq"])
                if live_wave
                else state["sensors"]
            )
            emit_state = {**state, "sensors": emit_sensors}
            self._ingest(
                self.db,
                fixture_payload(emit_state),
                source="MOCK",
                scope="TEST_ONLY",
                transport="backend_demo",
                context={"demo_sensors": emit_sensors, "scenario": state["scenario"], "risk_model": "DEMO_ONLY_piecewise_v1"},
            )
            return self.state()

    def ensure_showcase(self) -> None:
        """Seed 4 typical-condition MOCK/TEST_ONLY stations on first startup.

        Idempotent across restarts and completely isolated from REAL/OPERATIONAL
        data and from DEMO-NODE-01's deterministic scenario tests.
        """
        if not self.enabled:
            return
        with self._lock:
            meta = self._load_showcase()
            now = datetime.now(timezone.utc)
            updated = False
            for station in SHOWCASE_STATIONS:
                device_id = station["device_id"]
                with self.db.connection() as c:
                    exists = c.execute(
                        "SELECT boot_id, seq, uptime_ms FROM telemetry WHERE site_id=? AND device_id=? AND source='MOCK' AND is_current=1",
                        (SHOWCASE_SITE, device_id),
                    ).fetchone()
                if exists is not None:
                    if device_id not in meta:
                        meta[device_id] = {
                            "boot_id": int(exists["boot_id"]),
                            "seq": int(exists["seq"]),
                            "elapsed_seconds": int(exists["uptime_ms"] // 1000),
                            "step": int(exists["seq"]),
                        }
                        updated = True
                    continue

                inserted_ids: list[str] = []
                last_id: str | None = None
                for idx in range(SHOWCASE_HISTORY_POINTS):
                    seq = idx + 1
                    elapsed = idx * 2
                    sensors, growth = showcase_sensors(station, idx)
                    payload = fixture_payload(
                        {"boot_id": 1, "seq": seq, "elapsed_seconds": elapsed, "sensors": sensors},
                        site_id=SHOWCASE_SITE,
                        device_id=device_id,
                        run_id=station["run_id"],
                        growth_pct_min=growth,
                    )
                    receipt = ingest_telemetry(
                        self.db,
                        payload,
                        source="MOCK",
                        scope="TEST_ONLY",
                        transport="backend_demo",
                        context={
                            "demo_sensors": sensors,
                            "scenario": station["scenario"],
                            "risk_model": "DEMO_ONLY_piecewise_v1",
                            "showcase_station": True,
                        },
                    )
                    inserted_ids.append(receipt["telemetry_id"])
                    last_id = receipt["telemetry_id"]

                # Space historical seed timestamps across the past ~96 seconds so charts
                # display immediate smooth evolution with fresh latest sample.
                with self.db.connection() as c:
                    for idx, telemetry_id in enumerate(inserted_ids):
                        stamp = (
                            (now - timedelta(seconds=(SHOWCASE_HISTORY_POINTS - 1 - idx) * 2))
                            .isoformat(timespec="milliseconds")
                            .replace("+00:00", "Z")
                        )
                        c.execute("UPDATE telemetry SET received_at=? WHERE id=?", (stamp, telemetry_id))
                    for alarm_idx, (level, score, reason) in enumerate(station["alarms"]):
                        alarm_stamp = (
                            (now - timedelta(seconds=max(4, (len(station["alarms"]) - alarm_idx) * 18)))
                            .isoformat(timespec="milliseconds")
                            .replace("+00:00", "Z")
                        )
                        c.execute(
                            """INSERT INTO alarms
                               (id,site_id,device_id,source,scope,level,score,reason,source_message_id,created_at)
                               VALUES(?,?,?,?,?,?,?,?,?,?)""",
                            (
                                str(uuid4()),
                                SHOWCASE_SITE,
                                device_id,
                                "MOCK",
                                "TEST_ONLY",
                                level,
                                score,
                                reason,
                                last_id,
                                alarm_stamp,
                            ),
                        )

                meta[device_id] = {
                    "boot_id": 1,
                    "seq": SHOWCASE_HISTORY_POINTS,
                    "elapsed_seconds": (SHOWCASE_HISTORY_POINTS - 1) * 2,
                    "step": SHOWCASE_HISTORY_POINTS,
                }
                updated = True
            if updated:
                meta.setdefault("ticks", 0)
                self._save_showcase(meta)

    def tick_showcase(self) -> None:
        """Advance the 4 showcase stations smoothly and bound showcase row growth."""
        if not self.enabled:
            return
        with self._lock:
            meta = self._load_showcase()
            if not meta:
                self.ensure_showcase()
                meta = self._load_showcase()
            meta["ticks"] = int(meta.get("ticks", 0)) + 1
            if meta["ticks"] % SHOWCASE_TICK_STRIDE != 0:
                self._save_showcase(meta)
                return
            for station in SHOWCASE_STATIONS:
                device_id = station["device_id"]
                st = meta.get(device_id)
                if not st:
                    continue
                st["seq"] += 1
                st["elapsed_seconds"] += SHOWCASE_TICK_STRIDE * 2
                st["step"] += 1
                sensors, growth = showcase_sensors(station, st["step"])
                payload = fixture_payload(
                    {
                        "boot_id": st["boot_id"],
                        "seq": st["seq"],
                        "elapsed_seconds": st["elapsed_seconds"],
                        "sensors": sensors,
                    },
                    site_id=SHOWCASE_SITE,
                    device_id=device_id,
                    run_id=station["run_id"],
                    growth_pct_min=growth,
                )
                ingest_telemetry(
                    self.db,
                    payload,
                    source="MOCK",
                    scope="TEST_ONLY",
                    transport="backend_demo",
                    context={
                        "demo_sensors": sensors,
                        "scenario": station["scenario"],
                        "risk_model": "DEMO_ONLY_piecewise_v1",
                        "showcase_station": True,
                    },
                )
                # Keep showcase telemetry history bounded so long-lived demo DB stays compact.
                with self.db.connection() as c:
                    c.execute(
                        """DELETE FROM telemetry
                           WHERE site_id=? AND device_id=? AND source='MOCK' AND is_current=0
                             AND id NOT IN (
                                 SELECT id FROM telemetry
                                 WHERE site_id=? AND device_id=? AND source='MOCK'
                                 ORDER BY received_at DESC, id DESC
                                 LIMIT ?
                             )""",
                        (SHOWCASE_SITE, device_id, SHOWCASE_SITE, device_id, SHOWCASE_MAX_ROWS),
                    )
            self._save_showcase(meta)

    def tick(self):
        if self.enabled and self._load()["running"]:
            result = self.sample(advance=True, live_wave=True)
            self.tick_showcase()
            return result

    def scenario(self, name: str):
        with self._lock:
            state = self._load()
            state.update(scenario=name, sensors=dict(SCENARIOS[name]))
            self._save(state)
            return self.sample()

    def control(self, running: bool):
        with self._lock:
            state = self._load()
            state["running"] = running
            self._save(state)
            return self.state()

    def reset(self):
        with self._lock:
            previous = self._load()
            with self.db.connection() as c:
                for table in ("telemetry", "alarms", "events"):
                    c.execute(f"DELETE FROM {table} WHERE device_id=? AND source='MOCK'", (DEVICE,))
                c.execute("DELETE FROM boot_sessions WHERE device_id=?", (DEVICE,))
            self._save({
                "running": self.enabled,
                "scenario": "A",
                "elapsed_seconds": 0,
                "boot_id": previous["boot_id"] + 1,
                "seq": 0,
                "sensors": dict(SCENARIOS["A"]),
            })
            return self.sample()
