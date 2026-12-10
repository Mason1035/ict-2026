<script setup lang="ts">
import { computed, ref } from "vue";
import { Mountain, LayoutDashboard, Radio, Camera, Bell, Database, Settings2, CircleHelp, Clock3, MapPin, ImageOff, RefreshCw, Box, Pause, Play, SkipForward, RotateCcw, ShieldCheck, TriangleAlert, X, Check, Cable, ExternalLink, Activity } from "lucide-vue-next";
import TerrainScene from "./components/TerrainScene.vue";
import AuthMedia from "./platform/AuthMedia.vue";
import ConnectorPanel from "./platform/ConnectorPanel.vue";
import VisionPanel from "./platform/VisionPanel.vue";
import TinyQuakePanel from "./platform/TinyQuakePanel.vue";
import RawReplayTrend from "./platform/RawReplayTrend.vue";
import ProvisionalRiskPanel from "./platform/ProvisionalRiskPanel.vue";
import PlatformTrend from "./platform/PlatformTrend.vue";
import { RISK_LABELS as demoIndexLabels } from "./simulation/scenarios";
import { usePlatform } from "./platform/usePlatform";
import { readExperimentTerrain } from "./platform/terrainReadings";
import { connectionSettings, errorMessage, saveConnection } from "./platform/api";
import { dateTime, deviceKey, levelNames, reading, sensorFields, normalizeLevel, type Alarm, type Device, type Level, type SensorKey, type Source, type TelemetryRow } from "./platform/types";
import "./styles/platform.css";
const emit = defineEmits<{ localDemo: []; research: []; realTest: [] }>();
const { predictions, predictionError, dashboard, health, devices, selectedKey, selected, history, historyCursor, historyLoading, moreHistory, connection, error, actionError, updatedAt, busy, reconnect, select, action } = usePlatform();
const aclState = computed(() => health.value?.capabilities?.atlas_acl || "not_connected");
const aclLabel = computed(() => ({ connected: "已连接", degraded: "已降级", not_connected: "未连接" }[aclState.value] || "未连接"));
const page = ref("overview");
const settings = ref<HTMLDialogElement>();
const resetConfirmation = ref<HTMLDialogElement>();
const guide = ref<HTMLDialogElement>();
const apiBase = ref(connectionSettings.base);
const apiToken = ref(connectionSettings.token);
const settingsError = ref("");
const historyExpanded = ref<string | null>(null);
const latest = computed(() => dashboard.value?.latest);
const replayRow = computed(() => dashboard.value?.replay_latest || history.value[0]);
const isReplay = computed(() => selected.value?.source === "REAL" && String((replayRow.value?.payload?.experiment as { run_id?: string } | undefined)?.run_id || "").startsWith("REAL_REPLAY|"));
const derivedDisplay = computed(() => isReplay.value && ((replayRow.value?.payload?.imu as { tilt_deg?: number | null; vibration_rms?: number | null }[] | undefined) || []).some(i => i.tilt_deg != null || i.vibration_rms != null));
const fresh = computed(() => connection.value === "online" && !!latest.value && !latest.value.stale);
const risk = computed(() => fresh.value ? latest.value?.risk : null);
const level = computed(() => risk.value?.final_score == null ? "unknown" : normalizeLevel(risk.value.level));
const riskColor = (value: Level) => `var(--risk-${value})`;
const color = computed(() => riskColor(level.value));
const riskReason = computed(() => connection.value === "offline" ? "后端连接已断开，当前读数已清空。" : latest.value?.stale ? "数据已过期，等待设备发送新的有效采样。" : risk.value?.final_score == null ? "当前没有可用的已标定分数。" : risk.value.reason);
const isDemo = computed(() => selected.value?.site_id === "DEMO" && selected.value?.device_id === "DEMO-NODE-01" && selected.value?.source === "MOCK");
const sourceName = computed(() => selected.value?.source === "REAL" ? "真实接入" : selected.value?.source === "MOCK" ? isDemo.value ? "后端演示（非真实设备）" : "模拟接入（非真实设备）" : "尚未选择来源");
const conciseIdentity = computed(() => {
  if (!selected.value) return "等待设备接入";
  if (selected.value.device_id === "NODE-01-REAL-TEST") return "NODE-01 · 实采测试";
  if (isDemo.value) return "DEMO-NODE-01 · 模拟演示";
  return `${selected.value.device_id} · ${selected.value.source === "REAL" ? "真实设备" : "模拟来源"}`;
});
const hasCoreSensorReadings = computed(() => fresh.value && (sensors.value.moisture != null || sensors.value.tilt != null || sensors.value.vibration != null));
const visibleSensorFields = computed(() => isMock.value ? sensorFields : sensorFields.filter(field => field.key !== "rain" && field.key !== "crack"));
const demoOnlySensorFields = sensorFields.filter(field => field.key === "rain" || field.key === "crack");
const freshnessTone = computed(() => connection.value === "offline" ? "offline" : latest.value?.stale ? "stale" : fresh.value ? "fresh" : "waiting");
const freshnessLabel = computed(() => {
  if (connection.value === "offline") return "连接中断";
  if (connection.value === "loading") return "读取中";
  if (!selected.value) return "等待设备";
  if (latest.value?.stale) return `最近收包于 ${Math.floor(latest.value.age_seconds)}s 前（已过期）`;
  if (fresh.value) return `最近收到上报 · ${Math.floor(latest.value?.age_seconds ?? 0)}s 前`;
  return isReplay.value ? "回放 · 非实时" : "等待首包";
});
const elapsed = computed(() => dashboard.value?.demo?.elapsed_seconds || 0);
const sensors = computed(() => ({ moisture: fresh.value ? latest.value?.sensors.moisture ?? null : null, tilt: fresh.value ? latest.value?.sensors.tilt ?? null : null, vibration: fresh.value ? latest.value?.sensors.vibration ?? null : null, rain: fresh.value ? latest.value?.sensors.rain ?? null : null, crack: fresh.value ? latest.value?.sensors.crack ?? null : null }));
const nav = [
  { id: "overview", label: "监测总览", icon: LayoutDashboard },
  { id: "vision", label: "视觉证据", icon: Camera },
  { id: "alarms", label: "告警与事件", icon: Bell },
  { id: "history", label: "历史数据", icon: Database },
  { id: "connectors", label: "配置与接入", icon: Cable },
  { id: "tinyquake", label: "TinyQuake 实验", icon: Activity },
];
const views = [
  { id: "research", label: "研究回放", icon: Activity },
  { id: "real-test", label: "NODE-01 真实测试", icon: Radio },
  { id: "local", label: "进入独立本地演示", icon: ExternalLink },
];
const pageDescriptions: Record<string, string> = {
  tinyquake: "核查 ESP32 模型输出、参考波形与实采数据。",
  connectors: "查看数据入口、连接器配置与接入状态。",
  vision: "比较同一相机的图像，核查采集质量与变化指标。",
  history: "按入库时间核查原始遥测与来源。",
  alarms: "核查告警来源、人工确认和平台事件。",
};
const pageName = computed(() => nav.find((x) => x.id === page.value)?.label || "监测总览");
const sampleSpan = ref(0);
const plotChannel = ref<SensorKey>("moisture");
const selectedProbe = ref<string | null>(null);
const probeConfig = {
  "soil-top": { kind: "soil" as const, pos: "top" as const, title: "山顶 · 土壤探针 AIN0", unit: "指数", decimals: 2, color: "var(--series-1)" },
  "soil-middle": { kind: "soil" as const, pos: "middle" as const, title: "山腰 · 土壤探针 AIN1", unit: "指数", decimals: 2, color: "var(--series-2)" },
  "soil-toe": { kind: "soil" as const, pos: "toe" as const, title: "山脚 · 土壤探针 AIN2", unit: "指数", decimals: 2, color: "var(--series-3)" },
  "imu-top": { kind: "imu" as const, pos: "top" as const, title: "山顶 · 惯性传感器 IMU-TOP", unit: "°", decimals: 2, color: "var(--series-1)" },
  "imu-toe": { kind: "imu" as const, pos: "toe" as const, title: "山脚 · 惯性传感器 IMU-TOE", unit: "°", decimals: 2, color: "var(--series-3)" },
};
function handleSelectDevice(key: string) {
  selectedProbe.value = null;
  select(key);
}
function selectTerrainChannel(node: string) {
  selectedProbe.value = node ? node : null;
  if (node.startsWith("soil-")) plotChannel.value = "moisture";
  if (node.startsWith("imu-")) plotChannel.value = "tilt";
}
const timeRanges = [{ seconds: 60, label: "1 分钟" }, { seconds: 300, label: "5 分钟" }, { seconds: 0, label: "全部" }];
const samples = computed(() => {
  const rows = dashboard.value?.history ?? [];
  const newest = rows.at(-1);
  if (!sampleSpan.value || !newest) return rows;
  const start = Date.parse(newest.time) - sampleSpan.value * 1000;
  return rows.filter(row => Date.parse(row.time) >= start);
});
const plotField = computed(() => sensorFields.find(field => field.key === plotChannel.value)!);
const focusedProbe = computed(() => {
  if (!selectedProbe.value || !(selectedProbe.value in probeConfig)) return null;
  const key = selectedProbe.value as keyof typeof probeConfig;
  const cfg = probeConfig[key];
  if (cfg.kind === "soil") {
    const soil = terrainReadings.value.soil[cfg.pos];
    const provRows = dashboard.value?.provisional_history ?? [];
    const perProbeProv = provRows
      .map(r => ({ time: r.received_at, score: r.features?.soil_w_rel_pct?.[cfg.pos] ?? null }))
      .filter(p => p.score != null);
    let points: { time: string; score: number | null }[] = [];
    let isPerProbe = false;
    let unit = cfg.unit;
    let decimals = cfg.decimals;
    let range: [number, number] | undefined = [0, 100];
    if (perProbeProv.length) {
      points = provRows.map(r => ({ time: r.received_at, score: r.features?.soil_w_rel_pct?.[cfg.pos] ?? null }));
      isPerProbe = true;
    } else {
      const chronological = [...history.value].reverse();
      const rawKey = `${cfg.pos}_raw`;
      const pctKey = `${cfg.pos}_pct`;
      const hasPct = chronological.some(r => (r.payload?.soil as Record<string, number | null> | undefined)?.[pctKey] != null);
      const hasRaw = chronological.some(r => (r.payload?.soil as Record<string, number | null> | undefined)?.[rawKey] != null);
      if (hasPct) {
        points = chronological.map(r => ({ time: r.received_at, score: (r.payload?.soil as Record<string, number | null> | undefined)?.[pctKey] ?? null }));
        isPerProbe = true;
      } else if (hasRaw) {
        points = chronological.map(r => ({ time: r.received_at, score: (r.payload?.soil as Record<string, number | null> | undefined)?.[rawKey] ?? null }));
        isPerProbe = true;
        unit = "ADC";
        decimals = 0;
        range = undefined;
      } else {
        points = samples.value.map(r => ({ time: r.time, score: r.moisture }));
      }
    }
    const newest = points.at(-1)?.time;
    if (sampleSpan.value && newest) {
      const start = Date.parse(newest) - sampleSpan.value * 1000;
      points = points.filter(p => Date.parse(p.time) >= start);
    }
    if (!range) {
      const vals = points.map(p => p.score).filter((v): v is number => v != null && Number.isFinite(v));
      if (vals.length) {
        const lo = Math.min(...vals), hi = Math.max(...vals);
        range = lo === hi ? [Math.max(0, lo - 10), hi + 10] : [lo, hi];
      }
    }
    return {
      ...cfg,
      readingText: `相对指数 ${reading(soil.relativeIndex, 2)} · ADC ${reading(soil.raw, 0)}`,
      points,
      range,
      unit,
      decimals,
      scopeNote: isPerProbe ? "逐探针实测序列" : "设备级湿润度趋势（当前历史无独立分路，单探针最新值见上方）",
    };
  }
  const imu = terrainReadings.value.imu[cfg.pos];
  const chronological = [...history.value].reverse();
  const perImu = chronological.map(r => {
    const found = (r.payload?.imu as { id?: string; valid?: boolean; tilt_deg?: number | null }[] | undefined)?.find(i => i.id === cfg.pos && i.valid);
    return { time: r.received_at, score: found?.tilt_deg ?? null };
  });
  const hasPerImu = perImu.some(p => p.score != null);
  let points = hasPerImu ? perImu : samples.value.map(r => ({ time: r.time, score: r.tilt }));
  const newest = points.at(-1)?.time;
  if (sampleSpan.value && newest) {
    const start = Date.parse(newest) - sampleSpan.value * 1000;
    points = points.filter(p => Date.parse(p.time) >= start);
  }
  const vals = points.map(p => p.score).filter((v): v is number => v != null && Number.isFinite(v));
  const lo = vals.length ? Math.min(...vals) : 0;
  const hi = vals.length ? Math.max(...vals) : 10;
  const range: [number, number] | undefined = vals.length ? (lo === hi ? [Math.max(0, lo - 0.5), hi + 0.5] : [lo, hi]) : undefined;
  return {
    ...cfg,
    readingText: `倾角 ${reading(imu?.tilt_deg, 2)}° · 振动 RMS ${reading(imu?.vibration_rms, 3)} m/s²`,
    points,
    range,
    unit: "°",
    decimals: 2,
    scopeNote: hasPerImu ? "逐节点 IMU 倾角序列" : "设备级倾角趋势（单节点读数见上方）",
  };
});
const plotPoints = computed(() => focusedProbe.value ? focusedProbe.value.points : samples.value.map(row => ({ time: row.time, score: row[plotChannel.value] })));
const plotRange = computed<[number, number] | undefined>(() => {
  if (focusedProbe.value) return focusedProbe.value.range;
  if (plotChannel.value === "moisture") return [0, 100];
  const values = plotPoints.value.map(row => row.score).filter((value): value is number => value != null && Number.isFinite(value));
  if (!values.length) return undefined;
  const low = Math.min(...values);
  const high = Math.max(...values);
  if (low !== high) return [low, high];
  const padding = Math.max(Math.abs(low) * .05, 10 ** -plotField.value.decimals);
  return [Math.max(0, low - padding), high + padding];
});
const activePlotColor = computed(() => focusedProbe.value ? focusedProbe.value.color : "var(--series-1)");
const activePlotUnit = computed(() => focusedProbe.value ? focusedProbe.value.unit : plotField.value.unit);
const activePlotDecimals = computed(() => focusedProbe.value ? focusedProbe.value.decimals : plotField.value.decimals);
const activePlotTitle = computed(() => focusedProbe.value ? `${focusedProbe.value.title} · 观测时间轴` : "观测时间轴");
const kpiSoilRows = computed(() => ([
  { key: "top" as const, label: "坡顶", data: terrainReadings.value.soil.top },
  { key: "middle" as const, label: "坡中", data: terrainReadings.value.soil.middle },
  { key: "toe" as const, label: "坡脚", data: terrainReadings.value.soil.toe },
]));
function soilBarWidth(row: { relativeIndex: number | null; raw: number | null }) {
  if (row.relativeIndex != null) return `${Math.max(0, Math.min(100, row.relativeIndex))}%`;
  if (row.raw != null) return `${Math.max(0, Math.min(100, (row.raw / 32767) * 100))}%`;
  return "0%";
}
const evidence = computed(() => dashboard.value?.vision?.evidence?.[0]);
const isMock = computed(() => (selected.value?.source ?? dashboard.value?.source) === "MOCK");
const isTestOnly = computed(() => selected.value?.scope === "TEST_ONLY" || dashboard.value?.scope === "TEST_ONLY");
const nonFormalIndex = computed(() => isMock.value ? "演示指数" : isTestOnly.value ? "测试指数" : null);
const terrainReplay = computed(() =>
  connection.value === "online" && !latest.value && isReplay.value
    ? dashboard.value?.replay_latest
    : undefined,
);
const terrainSample = computed(() => fresh.value ? latest.value : terrainReplay.value);
const terrainReadings = computed(() =>
  readExperimentTerrain(terrainSample.value, dashboard.value?.provisional_risk, isDemo.value),
);
const terrainSource = computed(() => {
  if (connection.value === "offline") return "连接中断";
  if (latest.value?.stale) return "数据已过期";
  if (!terrainSample.value) return "暂无样本";
  if (terrainReplay.value) return "REAL · TEST_ONLY 回放";
  if (isMock.value) return "MOCK · 模拟数据";
  return isTestOnly.value ? "REAL · TEST_ONLY" : "REAL";
});
const riskTitle = computed(() => isMock.value ? "演示风险" : isTestOnly.value ? "测试风险" : "正式风险");
const testAlarmView = computed(() => isTestOnly.value && !isMock.value);
const testIndexLabels = {
  low: "测试指数偏低",
  moderate: "测试指数中等",
  high: "测试指数偏高",
  critical: "测试指数极高",
};
const alarms = computed(() =>
  (dashboard.value?.alarms ?? [])
    // REAL 仪表盘的响应可能包含正式历史告警，与当前 TEST_ONLY 数据流的范围不同。
    .filter(alarm => !isTestOnly.value || alarm.scope !== "OPERATIONAL")
    .map(alarm => {
      const source = alarm.source ?? selected.value?.source ?? dashboard.value?.source;
      const scope = alarm.scope ?? (isTestOnly.value ? "TEST_ONLY" : undefined);
      const level = alarm.score == null ? "unknown" : normalizeLevel(alarm.level);
      const levelLabel = alarmLevelLabel(level, source, scope);
      return { ...alarm, source, scope, levelLabel, color: riskColor(levelLabel ? level : "unknown") };
    }),
);
const alarmsTitle = computed(() => {
  if (isMock.value) return "演示风险告警";
  if (testAlarmView.value) return "测试告警记录";
  if (alarms.value.some(alarm => alarm.scope !== "OPERATIONAL" || alarm.source === "MOCK")) return "告警记录";
  return selected.value?.scope === "OPERATIONAL" ? "正式风险告警" : "告警记录";
});
const unacknowledged = computed(() => alarms.value.filter(alarm => !alarm.acknowledged).length);
const alarmCount = computed(() =>
  testAlarmView.value && dashboard.value ? alarms.value.length : dashboard.value?.stats.alarm_count,
);
const scenarios = [{ id: "A", label: "稳定监测" }, { id: "B", label: "持续暴雨" }, { id: "C", label: "位移异常" }, { id: "D", label: "极端灾害" }];
const systemFields = [{ key: "edge_online", name: "边缘节点" }, { key: "wifi_up", name: "Wi-Fi" }, { key: "mqtt_up", name: "MQTT 上报" }, { key: "lora_ready", name: "LoRa 就绪" }, { key: "sd_ok", name: "本地存储" }];
function openSettings() { apiBase.value = connectionSettings.base; apiToken.value = connectionSettings.token; settingsError.value = ""; settings.value?.showModal(); }
function applySettings() {
  try { saveConnection(apiBase.value, apiToken.value); settings.value?.close(); }
  catch (cause) { settingsError.value = errorMessage(cause); }
}
function navigate(id: string) {
  if (id === "local") { emit("localDemo"); return; }
  if (id === "research") { emit("research"); return; }
  if (id === "real-test") { emit("realTest"); return; }
  page.value = id;
  window.scrollTo({ top: 0, behavior: "instant" });
}
function confirmReset() {
  if (!isDemo.value || busy.value) return;
  resetConfirmation.value?.close();
  void action("/demo/reset");
}
function alarmLevelLabel(level: Level, source: Source | undefined, scope: Alarm["scope"]) {
  if (level === "unknown" || scope === "LEGACY_UNKNOWN") return null;
  if (source === "MOCK") return demoIndexLabels[level];
  if (scope === "TEST_ONLY") return testIndexLabels[level];
  return scope === "OPERATIONAL" ? levelNames[level] : null;
}
const deviceGroups = computed(() => {
  const groups = new Map<string, Device[]>();
  for (const device of devices.value) {
    const label = `${device.site_id} / ${device.source}`;
    const group = groups.get(label);
    if (group) group.push(device);
    else groups.set(label, [device]);
  }
  return [...groups];
});
function deviceOptionLabel(device: Device) {
  return `${device.device_id} / ${device.site_id} / ${device.source}`;
}
function inspect(row: TelemetryRow) { historyExpanded.value = historyExpanded.value === row.id ? null : row.id; }
const numberCount = (value: number | undefined) => value == null ? "—" : value.toLocaleString("zh-CN");
function stateLabel(key: string) { const value = fresh.value ? latest.value?.system?.[key] : null; return value == null ? "未知" : value ? "就绪" : "未就绪"; }
</script>
<template>
  <div class="app-shell platform-shell" :style="{ '--risk-color': color }">
    <header class="platform-masthead">
      <a class="platform-brand" href="#" aria-label="智哨防灾平台首页" @click.prevent="navigate('overview')">
        <span class="platform-brand-mark"><Mountain :size="24" :stroke-width="1.65" /></span>
        <span><strong>智哨防灾</strong><small>ICT 2026 · 多模态监测平台</small></span>
      </a>
      <div class="platform-masthead-tools">
        <span :class="['connection-pill', { online: connection === 'online', offline: connection === 'offline' }]" data-testid="backend-status" role="status">
          <i :class="['status-dot', { offline: connection === 'offline', muted: connection === 'loading' }]" />
          {{ connection === 'online' ? '后端已连接' : connection === 'offline' ? '后端失联' : '连接中…' }}
        </span>
        <button class="icon-button" aria-label="刷新后端数据" title="刷新后端数据" @click="reconnect"><RefreshCw :size="16" /></button>
        <button class="secondary-button settings-trigger" @click="openSettings"><Settings2 :size="15" />连接设置</button>
        <button class="icon-button" aria-label="平台使用说明" title="平台使用说明" @click="guide?.showModal()"><CircleHelp :size="18" /></button>
      </div>
    </header>
    <nav class="platform-navigation" aria-label="平台导航">
      <button v-for="item in nav" :key="item.id" type="button" :aria-current="page === item.id ? 'page' : undefined" @click="navigate(item.id)">
        <component :is="item.icon" :size="16" />{{ item.label }}
        <span v-if="item.id === 'alarms' && unacknowledged" class="platform-nav-count" :aria-label="`${unacknowledged} 条待确认`">{{ unacknowledged }}</span>
      </button>
    </nav>
    <div class="platform-workspace">
      <main id="platform-main">
        <div class="command-summary-bar">
          <div class="command-summary-primary">
            <div class="command-summary-row">
              <h1>{{ page === 'overview' ? conciseIdentity : pageName }}</h1>
              <span v-if="selected?.source" :class="['source-badge', selected.source.toLowerCase()]">{{ selected.source }}</span>
              <span v-if="selected?.scope" :class="['source-badge', selected.scope === 'TEST_ONLY' && 'test-only']">{{ selected.scope }}</span>
              <span v-if="nonFormalIndex" class="source-badge quality-uncalibrated">未标定展示</span>
              <span :class="['freshness-badge', freshnessTone]"><i class="status-dot" />{{ freshnessLabel }}</span>
            </div>
            <div class="command-summary-sub">
              <span>{{ pageDescriptions[page] || `站点 ${selected?.site_id || '—'} · 设备 ${selected?.device_id || '—'}` }}</span>
              <span v-if="unacknowledged" class="source-badge quality-stale">{{ unacknowledged }} 条待确认</span>
            </div>
          </div>
          <div class="command-summary-tools">
            <span :class="['acl-badge', aclState]" data-testid="atlas-acl-status">昇腾 NPU：{{ aclLabel }}</span>
            <button v-if="page === 'overview'" class="secondary-button" type="button" @click="navigate('real-test')"><Radio :size="14" />NODE-01 现场测试</button>
            <div class="command-clock-chip" title="最近平台同步时间">
              <Clock3 :size="14" />
              <time :datetime="updatedAt || undefined">{{ dateTime(updatedAt) }}</time>
            </div>
          </div>
        </div>

        <div v-if="connection === 'offline'" class="backend-alert" role="alert">
          <TriangleAlert :size="20" />
          <div><strong>无法连接后端，实时读数已清空</strong><p>{{ error }}。请确认服务已启动，或检查连接设置。</p></div>
          <button class="secondary-button" @click="openSettings">检查连接</button>
        </div>
        <div v-else-if="connection === 'loading'" class="backend-alert neutral" role="status">
          <RefreshCw :size="18" /><div><strong>正在读取后端</strong></div>
        </div>
        <div v-if="isReplay" class="backend-alert neutral" role="status" data-testid="real-replay-badge">
          <TriangleAlert :size="20" />
          <div><strong>真实数据回放 · 未标定 · 非实时预警</strong><p>设备时间使用 uptime。<span v-if="derivedDisplay">倾角与振动为未标定显示值。</span></p></div>
        </div>
        <p v-if="actionError" class="inline-error" role="alert">{{ actionError }}</p>

        <section v-if="page === 'overview'" class="command-kpi-strip" aria-label="关键运行指标">
          <div class="kpi-card" :style="{ '--kpi-accent': color }">
            <div class="kpi-head"><span>{{ riskTitle }}</span><span class="source-badge quality-uncalibrated">{{ risk?.final_score == null || level === 'unknown' ? '未标定' : levelNames[level] }}</span></div>
            <div class="kpi-main">
              <div class="kpi-value" data-testid="platform-risk-score">{{ risk?.final_score == null ? '—' : Math.floor(risk.final_score) }}<small v-if="risk?.final_score != null">/ 100</small></div>
            </div>
            <div class="kpi-foot"><span>{{ nonFormalIndex || '正式评级' }} · {{ risk?.mode === 'sensor_only' ? '仅传感器' : '等待特征' }}</span></div>
          </div>
          <div class="kpi-card" style="--kpi-accent: var(--series-1);">
            <div class="kpi-head"><span>三路土壤探针</span><span>AIN0 / AIN1 / AIN2</span></div>
            <div class="kpi-soil-bars">
              <div v-for="row in kpiSoilRows" :key="row.key" class="kpi-soil-row">
                <span>{{ row.label }}</span>
                <div class="kpi-bar-track"><div class="kpi-bar-fill" :style="{ width: soilBarWidth(row.data) }" /></div>
                <strong>{{ row.data.relativeIndex != null ? `${reading(row.data.relativeIndex, 1)}%` : row.data.raw != null ? reading(row.data.raw, 0) : '—' }}</strong>
              </div>
            </div>
          </div>
          <div class="kpi-card" style="--kpi-accent: var(--series-2);">
            <div class="kpi-head"><span>边坡姿态 / 振动</span><span>IMU 融合展示</span></div>
            <div class="kpi-main">
              <div class="kpi-value">{{ reading(sensors.tilt, 2) }}<small v-if="sensors.tilt != null">°</small></div>
              <div class="kpi-value" style="font-size: 18px;">{{ reading(sensors.vibration, 3) }}<small v-if="sensors.vibration != null">g</small></div>
            </div>
            <div class="kpi-foot"><span>最大地表倾角</span><span>振动 RMS</span></div>
          </div>
          <div class="kpi-card" style="--kpi-accent: var(--status-normal);">
            <div class="kpi-head"><span>边缘入库与链路</span><span>{{ selected?.source || '—' }}</span></div>
            <div class="kpi-main">
              <div class="kpi-value">{{ numberCount(dashboard?.stats.telemetry_count) }}<small>条</small></div>
            </div>
            <div class="kpi-foot"><span>存储 {{ stateLabel('sd_ok') }}</span><span>MQTT {{ stateLabel('mqtt_up') }}</span></div>
          </div>
        </section>

        <div class="platform-body">
          <aside class="platform-rail" aria-label="站点与工作区">
            <section v-if="page !== 'tinyquake'" class="panel platform-station" aria-labelledby="station-heading">
              <div class="console-panel-heading"><MapPin :size="17" /><h2 id="station-heading">站点与设备</h2></div>
              <div class="platform-device-selector">
                <label for="platform-device">设备</label>
                <select id="platform-device" :value="selectedKey" aria-label="选择设备与数据来源"
                  aria-describedby="platform-device-identity" :title="selected ? deviceOptionLabel(selected) : undefined"
                  @change="handleSelectDevice(($event.target as HTMLSelectElement).value)">
                  <option v-if="!devices.length" value="">等待设备接入</option>
                  <optgroup v-for="[label, group] in deviceGroups" :key="label" :label="label">
                    <option v-for="device in group" :key="deviceKey(device)" :value="deviceKey(device)">{{ device.device_id }}</option>
                  </optgroup>
                </select>
              </div>
              <div class="platform-context">
                <strong id="platform-device-identity">{{ selected?.site_id || '—' }} <span>/</span> {{ selected?.device_id || '—' }}</strong>
                <div class="platform-source-row">
                  <span v-if="selected?.source" :class="['source-badge', selected.source.toLowerCase()]">{{ selected.source }}</span>
                  <span v-if="selected?.scope" :class="['source-badge', selected.scope === 'TEST_ONLY' && 'test-only']">{{ selected.scope }}</span>
                </div>
                <p>{{ sourceName }}</p>
                <span :class="['freshness-badge', freshnessTone]"><i class="status-dot" />{{ freshnessLabel }}</span>
                <dl class="station-metadata">
                  <div><dt>最近入库</dt><dd><time :datetime="latest?.received_at">{{ dateTime(latest?.received_at) }}</time></dd></div>
                  <div><dt>存储</dt><dd>{{ health?.storage?.durable ? 'SQLite 持久化' : '—' }}</dd></div>
                </dl>
              </div>
            </section>
            <section class="panel platform-view-links" aria-labelledby="views-heading">
              <div class="console-panel-heading"><h2 id="views-heading">独立工作区</h2></div>
              <button v-for="view in views" :key="view.id" type="button" @click="navigate(view.id)">
                <component :is="view.icon" :size="15" /><span>{{ view.label }}</span>
              </button>
            </section>
            <span :class="['acl-badge', aclState]">昇腾推理：{{ aclLabel }}</span>
          </aside>

          <div class="platform-workarea">
        <template v-if="page === 'overview'">
          <section v-if="isDemo" class="panel platform-demo-bar" aria-label="后端演示控制">
            <div class="simulation-status"><Radio :size="15" /><strong>后端演示</strong><span>{{ dashboard?.demo?.running ? '运行中' : '已暂停' }} · {{ elapsed }} 秒</span></div>
            <div class="platform-scenarios" role="group" aria-label="后端演示场景">
              <button v-for="scenario in scenarios" :key="scenario.id" :class="{ selected: dashboard?.demo?.scenario === scenario.id }" :aria-pressed="dashboard?.demo?.scenario === scenario.id" :disabled="busy || connection !== 'online'" @click="action('/demo/scenario', { scenario: scenario.id })">{{ scenario.label }}</button>
            </div>
            <div class="playback-controls">
              <button class="playback-button" :disabled="busy || connection !== 'online'" :aria-label="dashboard?.demo?.running ? '暂停后端演示' : '继续后端演示'" @click="action('/demo/control', { running: !dashboard?.demo?.running })">
                <Pause v-if="dashboard?.demo?.running" :size="14" /><Play v-else :size="14" />{{ dashboard?.demo?.running ? '暂停' : '继续' }}
              </button>
              <button class="icon-button" aria-label="后端演示推进一步" title="推进一步" :disabled="busy || connection !== 'online'" @click="action('/demo/step')"><SkipForward :size="16" /></button>
              <button class="icon-button" aria-label="重置后端演示" title="重置演示" :disabled="busy || connection !== 'online'" @click="resetConfirmation?.showModal()"><RotateCcw :size="15" /></button>
            </div>
          </section>
          <div class="platform-overview-grid">
            <div class="platform-scene-column">
              <section class="panel terrain-panel console-terrain">
                <div class="console-panel-heading">
                  <Box :size="17" /><h2>边坡三维沙盘</h2><span class="mini-badge">示意地形 / 非现场 DEM</span>
                </div>
                <div class="terrain-viewport">
                  <TerrainScene :score="risk?.final_score ?? 0" :unknown="risk?.final_score == null" :sensors="sensors"
                    :platform-risk-color="color" :running="fresh && isDemo && !!dashboard?.demo?.running" :elapsed="elapsed"
                    :experiment-readings="terrainReadings" :experiment-source="terrainSource" :selected-node-id="selectedProbe"
                    platform :device-label="selected?.device_id || '未选择设备'" :reset-key="selectedKey" @select="selectTerrainChannel" />
                </div>
                <div class="terrain-disclosure"><Mountain :size="14" />实验布点示意 · 点击山体探针可直接联动下方趋势图与实时读数。</div>
              </section>

              <section class="panel console-plot" aria-labelledby="timeline-heading">
                <div class="console-panel-heading"><Clock3 :size="17" /><h2 id="timeline-heading">{{ activePlotTitle }}</h2><span class="console-sample-count">{{ dashboard ? `${plotPoints.length} 个已载入样本` : '样本未载入' }}</span></div>
                <div v-if="focusedProbe" class="probe-focus-banner">
                  <div class="probe-focus-meta">
                    <strong>{{ focusedProbe.title }}</strong>
                    <span class="probe-focus-values">{{ focusedProbe.readingText }}</span>
                    <span class="source-badge quality-ready">{{ focusedProbe.scopeNote }}</span>
                  </div>
                  <button class="text-button" type="button" @click="selectedProbe = null">恢复设备总览通道</button>
                </div>
                <div class="console-plot-controls">
                  <label for="plot-channel">观测通道<select id="plot-channel" v-model="plotChannel" :disabled="!!focusedProbe"><option v-for="field in sensorFields" :key="field.key" :value="field.key">{{ field.label }}</option></select></label>
                  <div class="console-time-range" role="group" aria-label="距最近样本的时间范围">
                    <button v-for="range in timeRanges" :key="range.seconds" type="button" :aria-pressed="sampleSpan === range.seconds" @click="sampleSpan = range.seconds">{{ range.label }}</button>
                  </div>
                </div>
                <PlatformTrend :points="plotPoints" :range="plotRange" :color="activePlotColor" :decimals="activePlotDecimals"
                  :chart-label="`${activePlotTitle}，${activePlotUnit}，缺测处断线`" :unit="activePlotUnit" empty-label="此时间范围内暂无有效读数" />
              </section>
            </div>
            <div class="platform-observation-column">
              <section class="panel console-telemetry" aria-labelledby="telemetry-heading">
                <div class="console-panel-heading"><Activity :size="17" /><h2 id="telemetry-heading">传感器遥测</h2><span v-if="isMock" class="source-badge mock">MOCK</span></div>
                <div v-if="connection === 'online' && !hasCoreSensorReadings" class="telemetry-unified-empty">
                  <strong>{{ latest?.stale ? '设备当前无新鲜传感器读数' : '已收到设备上报，但本次报文无可展示的传感器读数' }}</strong>
                  <p>{{ latest ? `最近报文接收于 ${dateTime(latest.received_at)}（${Math.floor(latest.age_seconds)} 秒前），传感器有效数值均为空。` : '尚未收到设备首条遥测报文。' }}</p>
                  <button class="secondary-button" type="button" @click="navigate('history')"><Database :size="14" />查看原始报文</button>
                </div>
                <template v-else>
                  <dl class="console-readings">
                    <div v-for="field in visibleSensorFields" :key="field.key">
                      <dt>{{ field.label }}<small v-if="field.key === 'rain' || field.key === 'crack'">演示通道</small></dt>
                      <dd :data-testid="`reading-${field.key}`"><strong>{{ reading(sensors[field.key], field.decimals) }}</strong><span v-if="sensors[field.key] != null">{{ field.unit }}</span></dd>
                      <dd v-if="sensors[field.key] == null" :class="['source-badge', latest?.stale ? 'quality-stale' : 'quality-missing']">{{ latest?.stale ? '过期' : '缺测' }}</dd>
                      <dd v-else-if="field.key === 'moisture'" class="source-badge quality-uncalibrated">未标定</dd>
                    </div>
                  </dl>
                  <details v-if="!isMock" class="demo-channels-disclosure">
                    <summary>演示通道（降雨 / 裂缝 · 真实板卡默认留空）</summary>
                    <dl class="console-readings">
                      <div v-for="field in demoOnlySensorFields" :key="field.key">
                        <dt>{{ field.label }}<small>演示通道</small></dt>
                        <dd :data-testid="`reading-${field.key}`"><strong>{{ reading(sensors[field.key], field.decimals) }}</strong></dd>
                      </div>
                    </dl>
                  </details>
                </template>
                <div class="console-sampled">采集 <time>{{ dateTime(fresh ? latest?.source_time : null) }}</time></div>
              </section>

              <section class="panel console-vision" aria-labelledby="field-image-heading">
                <div class="console-panel-heading"><Camera :size="17" /><h2 id="field-image-heading">现场画面</h2></div>
                <div v-if="evidence?.file_url" class="console-vision-preview">
                  <AuthMedia :url="evidence.file_url" :alt="`${evidence.camera_id} 最近保存的图像`" />
                  <div><strong>{{ evidence.camera_id }}</strong><span :class="['source-badge', evidence.source.toLowerCase()]">{{ evidence.source }}</span><time>{{ dateTime(evidence.capture_time || evidence.captured_at) }}</time></div>
                </div>
                <div v-else class="console-no-image"><ImageOff :size="22" /><span>{{ connection === 'offline' ? '画面暂不可用' : '暂无已保存图像' }}</span></div>
                <div class="console-vision-footer"><span>图像变化观测</span><button class="text-button" @click="navigate('vision')">查看视觉证据 <ExternalLink :size="13" /></button></div>
              </section>
            </div>
          </div>

          <section class="panel platform-section console-risk" aria-labelledby="risk-heading">
            <div class="console-panel-heading">
              <ShieldCheck :size="17" /><h2 id="risk-heading">{{ riskTitle }}</h2>
              <span v-if="isMock" class="source-badge mock">MOCK</span>
              <span v-if="isTestOnly" class="source-badge test-only">TEST_ONLY</span>
              <span v-if="nonFormalIndex && risk?.final_score != null" class="source-badge quality-uncalibrated">未标定</span>
            </div>
            <div class="console-risk-body">
              <div class="console-risk-status">
                <div class="console-risk-value" :data-testid="risk?.final_score == null ? undefined : 'platform-risk-score'">{{ risk?.final_score == null ? '—' : Math.floor(risk.final_score) }}<span v-if="risk?.final_score != null">/ 100</span></div>
                <span v-if="latest?.stale" class="source-badge quality-stale">数据已过期</span>
                <span v-else-if="risk?.final_score == null" class="source-badge quality-uncalibrated">未标定 / 暂无评分</span>
                <span v-else-if="nonFormalIndex" class="muted">{{ nonFormalIndex }}，非正式评级</span>
                <span v-else-if="level !== 'unknown'" class="console-risk-level"><i />{{ levelNames[level] }}</span>
                <span v-else class="source-badge quality-missing">暂无等级</span>
                <p>{{ riskReason }}</p>
                <button v-if="level === 'high' || level === 'critical'" class="text-button" @click="navigate('alarms')">查看{{ isMock ? '演示' : testAlarmView ? '测试' : '' }}告警 <ExternalLink :size="13" /></button>
              </div>
              <dl class="console-risk-inputs">
                <div><dt>传感器</dt><dd>{{ reading(risk?.sensor_score) }}</dd></div>
                <div><dt>视觉</dt><dd>{{ reading(risk?.vision_score) }}</dd><dd v-if="risk?.vision_score == null" class="source-badge quality-uncalibrated">未标定</dd></div>
                <div><dt>融合状态</dt><dd>{{ risk?.mode === 'sensor_only' ? '仅传感器' : '不可用' }}</dd></div>
              </dl>
              <div class="console-risk-plot">
                <div class="trend-header"><span>{{ nonFormalIndex || riskTitle }}历史（0–100）</span><span>{{ dashboard ? samples.length : '—' }} 个样本</span></div>
                <PlatformTrend :points="samples" :color="color"
                  :chart-label="nonFormalIndex ? `${nonFormalIndex}历史（0–100），非正式评级，缺测处断线` : undefined"
                  :empty-label="nonFormalIndex ? `暂无${nonFormalIndex}记录` : undefined" />
              </div>
            </div>
          </section>
          <ProvisionalRiskPanel :latest="dashboard?.provisional_risk || null" :history="dashboard?.provisional_history || []" :stale="connection !== 'online' || (!isReplay && !fresh)" :replay="isReplay" />
          <RawReplayTrend v-if="selected?.source === 'REAL'" :rows="history" />
          <div class="platform-operations"><section class="panel platform-section"><div class="platform-panel-heading"><div><Radio :size="18" /><div><h2>设备链路状态</h2><p>由上报消息中的系统状态提供。</p></div></div></div><div class="device-health-grid"><div v-for="field in systemFields" :key="field.key"><i :class="['status-dot', { paused: !!latest?.stale, muted: !latest?.stale && (!fresh || !latest?.system?.[field.key]) }]" /><span>{{ field.name }}</span><strong>{{ stateLabel(field.key) }}</strong></div></div><p class="system-note">{{ fresh && latest?.system.sensor_degraded ? '设备报告传感器降级，请检查原始遥测。' : '链路就绪状态以设备上报为准；不表示平台主动完成了端到端探测。' }}</p></section><section class="panel platform-section"><div class="platform-panel-heading"><div><Database :size="18" /><div><h2>当前数据流</h2><p>{{ selected?.site_id || '—' }} / {{ selected?.device_id || '—' }}</p></div></div><button class="text-button" @click="navigate('history')">查看历史</button></div><div class="platform-counts"><div><strong>{{ numberCount(dashboard?.stats.telemetry_count) }}</strong><span>遥测记录</span></div><div><strong>{{ numberCount(alarmCount) }}</strong><span>{{ testAlarmView ? '已载入测试告警' : '告警记录' }}</span></div><div><strong>{{ numberCount(dashboard?.stats.evidence_count) }}</strong><span>视觉证据</span></div></div></section></div>
          <section class="panel platform-section inference-section" aria-label="昇腾预测（研究模型 · 未校准）">
            <div class="platform-panel-heading"><div><Activity :size="18" /><div><h2>昇腾预测（研究模型 · 未校准）</h2><p>趋势增量仅供研究，不参与风险融合。土壤模型趋势和运动通道均属于未校准研究输出。</p></div></div></div>
            <p v-if="predictionError" class="inline-error">预测读取失败：{{ predictionError }}</p>
            <p v-else-if="!predictions.length" class="system-note">暂无预测，等待有效窗口与 NPU 推理成功。</p>
            <div v-else class="platform-table-scroll"><table class="platform-table"><thead><tr><th>模型</th><th>predicted_delta（未校准）</th><th>时间</th><th>设备 / 来源</th></tr></thead><tbody><tr v-for="item in predictions" :key="item.id"><td>{{ item.model }}</td><td>{{ item.predicted_delta.map((value) => value.toPrecision(5)).join(', ') }}</td><td>{{ dateTime(item.window_end_at) }}</td><td>{{ item.device_id }} · {{ item.source }} / {{ item.scope }}</td></tr></tbody></table></div>
          </section>
        </template>
        <ConnectorPanel v-else-if="page === 'connectors'" :connectors="dashboard?.connectors || []" :statuses="health?.mqtt || []" :connected="connection === 'online'" @refresh="reconnect" />
        <TinyQuakePanel v-else-if="page === 'tinyquake'" :connected="connection === 'online'" :revision="updatedAt" />
        <VisionPanel v-else-if="page === 'vision'" :device="selected" :connected="connection === 'online'" :revision="updatedAt" @refresh="reconnect" />
        <template v-else-if="page === 'alarms'">
          <section class="panel platform-section">
            <div class="platform-panel-heading">
              <div>
                <Bell :size="19" />
                <div>
                  <h2>{{ alarmsTitle }}</h2>
                  <p>{{ testAlarmView ? '测试记录仅供核查。人工确认会保存到数据库。' : '人工确认会保存到数据库，刷新或重启后保留。' }}</p>
                </div>
              </div>
              <div>
                <span v-if="isMock" class="source-badge mock">MOCK</span>
                <span v-if="isTestOnly" class="source-badge test-only">TEST_ONLY</span>
                <span class="source-badge">{{ connection === 'online' ? unacknowledged : '—' }} {{ testAlarmView ? '条测试记录待确认' : '条待确认' }}</span>
              </div>
            </div>
            <div v-if="!alarms.length" class="platform-empty">
              <ShieldCheck :size="30" />
              <h3>{{ connection !== 'online' ? '告警数据不可用' : testAlarmView ? '当前未载入测试告警记录' : '当前数据流暂无告警' }}</h3>
              <p v-if="connection !== 'online'">恢复后端连接后读取已保存的告警。</p>
              <p v-else-if="testAlarmView">此处显示已载入的 TEST_ONLY 记录。</p>
              <p v-else>切换设备或等待已标定通道触发风险条件。</p>
            </div>
            <div v-for="alarm in alarms" :key="alarm.id" class="platform-alarm">
              <div class="alarm-severity" :style="{ '--alarm-color': alarm.color }"><TriangleAlert :size="19" /></div>
              <div>
                <strong :style="{ color: alarm.color }"><template v-if="alarm.levelLabel">{{ alarm.levelLabel }} · </template>{{ reading(alarm.score) }}</strong>
                <span v-if="!alarm.levelLabel" class="source-badge quality-missing">暂无评级</span>
                <p>{{ alarm.reason }}</p>
                <small>
                  {{ dateTime(alarm.created_at) }}<template v-if="alarm.source"> · {{ alarm.source }}</template>
                  <span v-if="alarm.scope === 'TEST_ONLY'" class="source-badge test-only">TEST_ONLY</span>
                </small>
              </div>
              <span v-if="alarm.acknowledged" class="acknowledged"><Check :size="14" />已确认</span>
              <button v-else class="secondary-button" :disabled="busy" @click="action(`/alarms/${encodeURIComponent(alarm.id)}/ack`)">
                <Check :size="14" />{{ testAlarmView ? '确认测试告警' : '确认告警' }}
              </button>
            </div>
          </section>
          <section class="panel platform-section"><div class="platform-panel-heading"><div><Activity :size="18" /><div><h2>事件记录</h2><p>接入、演示控制与风险变化。</p></div></div></div><div v-if="!dashboard?.events?.length" class="platform-empty compact-empty">暂无事件</div><div v-for="event in dashboard?.events || []" :key="event.id" class="platform-event"><time>{{ dateTime(event.created_at) }}</time><span class="source-badge">{{ event.kind }}</span><p>{{ event.message }}</p></div></section>
        </template>
        <section v-else-if="page === 'history'" class="panel platform-section history-panel"><div class="platform-panel-heading"><div><Database :size="19" /><div><h2>遥测入库记录</h2><p>已加载 {{ history.length }} 条 · {{ selected?.site_id || '—' }} / {{ selected?.device_id || '—' }} / {{ selected?.source || '—' }}</p></div></div><button class="secondary-button" @click="reconnect"><RefreshCw :size="14" />刷新历史</button></div><div v-if="!history.length" class="platform-empty"><Database :size="30" /><h3>暂无遥测记录</h3><p>有效消息接入后，原始数据会保存到数据库。</p></div><div v-else class="platform-table-scroll"><table class="platform-table"><thead><tr><th>入库时间</th><th>数据来源</th><th>记录 ID</th><th>原始消息</th></tr></thead><tbody><template v-for="row in history" :key="row.id"><tr><td>{{ dateTime(row.received_at) }}</td><td><span :class="['source-badge', String(row.source || selected?.source).toLowerCase()]">{{ row.source || selected?.source }}</span></td><td><code>{{ row.id }}</code></td><td><button class="text-button" @click="inspect(row)">{{ historyExpanded === row.id ? '收起' : '查看 JSON' }}</button></td></tr><tr v-if="historyExpanded === row.id"><td colspan="4"><pre class="payload-view">{{ JSON.stringify(row.payload || row, null, 2) }}</pre></td></tr></template></tbody></table><div v-if="historyCursor" class="history-more"><button class="secondary-button" :disabled="historyLoading" @click="moreHistory">{{ historyLoading ? '读取中…' : '加载更早记录' }}</button></div></div></section>
          </div>
        </div>
      </main>
    </div>
    <dialog ref="resetConfirmation" class="modal native-modal platform-modal" aria-labelledby="reset-demo-title" aria-describedby="reset-demo-description"><h2 id="reset-demo-title">重置后端演示？</h2><p id="reset-demo-description">这会清空 DEMO / DEMO-NODE-01 的模拟遥测、告警与事件记录，并恢复正常场景。其它设备的数据会保留。</p><div class="form-actions"><button class="secondary-button" autofocus @click="resetConfirmation?.close()">取消</button><button class="primary-button compact" :disabled="busy" @click="confirmReset">重置演示</button></div></dialog>
    <dialog ref="settings" class="modal native-modal platform-modal" aria-labelledby="connection-settings-title"><button class="modal-close icon-button" aria-label="关闭连接设置" @click="settings?.close()"><X :size="18" /></button><h2 id="connection-settings-title">后端连接设置</h2><p>默认连接同源后端。开发环境会将 /api 转发至本机 8000 端口。</p><form @submit.prevent="applySettings"><label>API 地址<input v-model="apiBase" required placeholder="/api/v1" autocomplete="off" /></label><label>访问密钥（可选）<input v-model="apiToken" type="password" autocomplete="off" placeholder="与后端配置的 API 密钥保持一致" /></label><p class="connection-note">密钥仅保存在当前浏览器会话，通过 Authorization 请求头发送。关闭此会话后清除。</p><p v-if="settingsError" class="inline-error" role="alert">{{ settingsError }}</p><button class="primary-button" type="submit">保存并连接</button></form></dialog>
    <dialog ref="guide" class="modal native-modal platform-modal" aria-labelledby="platform-guide-title"><button class="modal-close icon-button" aria-label="关闭平台说明" @click="guide?.close()"><X :size="18" /></button><span class="modal-brand"><Mountain :size="25" /></span><h2 id="platform-guide-title">从数据接入，到证据核查。</h2><p>平台默认读取 FastAPI 后端，遥测、配置、图像和告警存入数据库。设备选择器按站点、设备和 MOCK / REAL 来源区分数据流。</p><div class="guide-steps"><div><span>01</span><p><strong>先验证流程</strong>后端演示生成明确标记为 MOCK 的样本，支持场景、暂停和单步。</p></div><div><span>02</span><p><strong>接入真实设备</strong>配置 MQTT 连接器，按仓库 v2 协议接收遥测。</p></div><div><span>03</span><p><strong>关联视觉证据</strong>上传图像，比较同相机前后变化，保留质量指标与叠加图。</p></div></div><p class="disclosure">真实遥测在正式标定配置交付前可能没有风险分数；图像指标尚未标定为灾害概率。三维场景为示意地形。后端失联时不会自动以模拟数据替代。</p><button class="primary-button" @click="guide?.close()">了解</button></dialog>
  </div>
</template>
