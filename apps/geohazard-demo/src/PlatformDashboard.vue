<script setup lang="ts">
import { computed, ref } from "vue";
import { Mountain, LayoutDashboard, Radio, Camera, Bell, Database, Settings2, CircleHelp, Clock3, MapPin, ImageOff, RefreshCw, Box, Pause, Play, SkipForward, RotateCcw, ShieldCheck, TriangleAlert, X, Check, Cable, ExternalLink, Activity, Layers } from "lucide-vue-next";
import BrandMark from "./components/BrandMark.vue";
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
function switchSource(event: Event) {
  const mode = (event.target as HTMLSelectElement).value;
  if (mode !== 'platform') window.location.assign('/?mode=' + mode);
}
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
const freshnessTone = computed(() => connection.value === "offline" ? "offline" : latest.value?.stale ? "stale" : fresh.value ? "fresh" : "waiting");
const freshnessLabel = computed(() => connection.value === "offline" ? "连接中断" : connection.value === "loading" ? "读取中" : !selected.value ? "等待设备" : latest.value?.stale ? `已过期 ${Math.floor(latest.value.age_seconds)}s` : fresh.value ? "数据新鲜" : isReplay.value ? "回放 · 非实时" : "等待首包");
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
function selectTerrainChannel(node: string) {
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
const plotPoints = computed(() => samples.value.map(row => ({ time: row.time, score: row[plotChannel.value] })));
const plotRange = computed<[number, number] | undefined>(() => {
  if (plotChannel.value === "moisture") return [0, 100];
  const values = plotPoints.value.map(row => row.score).filter((value): value is number => value != null && Number.isFinite(value));
  if (!values.length) return undefined;
  const low = Math.min(...values);
  const high = Math.max(...values);
  if (low !== high) return [low, high];
  const padding = Math.max(Math.abs(low) * .05, 10 ** -plotField.value.decimals);
  return [Math.max(0, low - padding), high + padding];
});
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
const showcaseCatalog = [
  { scenario: "A", deviceId: "MOCK-SLOPE-01", code: "STAGE A", label: "稳定基线站", band: "指数 17–21", note: "低含水率 · 坡体稳定基准", tone: "var(--risk-low)" },
  { scenario: "B", deviceId: "MOCK-SLOPE-02", code: "STAGE B", label: "持续暴雨入渗", band: "指数 44–52", note: "强降水冲刷 · 坡脚滞后渗流", tone: "var(--risk-moderate)" },
  { scenario: "C", deviceId: "MOCK-SLOPE-03", code: "STAGE C", label: "位移加速预警", band: "指数 70–77", note: "土体饱和 · 倾角裂缝陡增", tone: "var(--risk-high)" },
  { scenario: "D", deviceId: "MOCK-SLOPE-04", code: "STAGE D", label: "极端滑坡演练", band: "指数 89–94", note: "多模态临界 · 三维滑移响应", tone: "var(--risk-critical)" },
] as const;
const showcaseStations = computed(() =>
  showcaseCatalog
    .map((meta) => {
      const device = devices.value.find(
        (d) => d.site_id === "DEMO-OBS" && d.device_id === meta.deviceId && d.source === "MOCK",
      );
      return device ? { ...meta, device, key: deviceKey(device) } : null;
    })
    .filter((item): item is NonNullable<typeof item> => item !== null),
);
const activeShowcase = computed(() =>
  showcaseStations.value.find((item) => item.key === selectedKey.value) ?? null,
);
const showcaseNotice = ref("");
async function triggerScenario(scenarioId: string) {
  showcaseNotice.value = "";
  await action("/demo/scenario", { scenario: scenarioId });
  if (actionError.value && /404|405/.test(actionError.value)) {
    const fallbackStation = showcaseStations.value.find((item) => item.scenario === scenarioId);
    if (fallbackStation) {
      actionError.value = "";
      select(fallbackStation.key);
      showcaseNotice.value = `公网只读展示模式：已切换至 ${fallbackStation.code} · ${fallbackStation.label}（${fallbackStation.device.site_id} / ${fallbackStation.device.device_id} · MOCK / TEST_ONLY）`;
    }
  }
}
function chooseShowcase(key: string) {
  showcaseNotice.value = "";
  actionError.value = "";
  select(key);
}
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
        <span class="platform-brand-mark"><BrandMark :size="40" /></span>
        <span class="platform-brand-copy">
          <span class="platform-brand-title">
            <strong>智哨防灾</strong>
            <span class="competition-badge">华为 ICT 大赛 · 创新赛赛题一</span>
          </span>
          <small>HUAWEI ICT COMPETITION · 多模态地质灾害监测科研平台</small>
        </span>
      </a>
      <div class="platform-masthead-tools">
        <span :class="['connection-pill', { online: connection === 'online', offline: connection === 'offline' }]" data-testid="backend-status" role="status">
          <i :class="['status-dot', { offline: connection === 'offline', muted: connection === 'loading' }]" />
          {{ connection === 'online' ? '后端已连接' : connection === 'offline' ? '后端失联' : '连接中…' }}
        </span>
        <button class="icon-button" aria-label="刷新后端数据" title="刷新后端数据" @click="reconnect"><RefreshCw :size="16" /></button>
        <a class="secondary-button" href="/gateway-keys">设备与网关管理</a>
        <button class="secondary-button settings-trigger" @click="openSettings"><Settings2 :size="15" />连接设置</button>
        <button class="icon-button" aria-label="平台使用说明" title="平台使用说明" @click="guide?.showModal()"><CircleHelp :size="18" /></button>
      </div>
    </header>
    <nav class="platform-navigation" aria-label="平台导航">
      <select aria-label="数据源" class="secondary-button" value="platform" @change="switchSource">
        <option value="platform">{{ isReplay ? 'REPLAY · 平台回放' : isMock ? 'MOCK · 演示大屏' : '平台监测' }}</option>
        <option value="field">REAL · 现场接入</option>
        <option value="research">REPLAY · 研究回放</option>
      </select>
      <button v-for="item in nav" :key="item.id" type="button" :aria-current="page === item.id ? 'page' : undefined" @click="navigate(item.id)">
        <component :is="item.icon" :size="16" />{{ item.label }}
        <span v-if="item.id === 'alarms' && unacknowledged" class="platform-nav-count" :aria-label="`${unacknowledged} 条待确认`">{{ unacknowledged }}</span>
      </button>
    </nav>
    <div class="platform-workspace">
      <main id="platform-main">
        <div class="platform-page-heading">
          <div>
            <h1>{{ pageName }}</h1>
            <p v-if="pageDescriptions[page]">{{ pageDescriptions[page] }}</p>
          </div>
          <div class="platform-updated">
            <Clock3 :size="17" />
            <div><span>{{ connection === 'online' ? '更新于' : updatedAt ? '上次成功更新' : '更新于' }} / Updated</span><time :datetime="updatedAt || undefined">{{ dateTime(updatedAt) }}</time></div>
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

        <div class="platform-body">
          <aside class="platform-rail" aria-label="站点与工作区">
            <section v-if="page !== 'tinyquake'" class="panel platform-station" aria-labelledby="station-heading">
              <div class="console-panel-heading"><MapPin :size="17" /><h2 id="station-heading">站点与设备</h2></div>
              <div class="platform-device-selector">
                <label for="platform-device">设备</label>
                <select id="platform-device" :value="selectedKey" aria-label="选择设备与数据来源"
                  aria-describedby="platform-device-identity" :title="selected ? deviceOptionLabel(selected) : undefined"
                  @change="select(($event.target as HTMLSelectElement).value)">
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
                <p v-if="activeShowcase" class="muted">{{ activeShowcase.code }} · {{ activeShowcase.label }}（{{ activeShowcase.note }}）</p>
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
            <span :class="['acl-badge', aclState]" data-testid="atlas-acl-status">昇腾推理：{{ aclLabel }}</span>
          </aside>

          <div class="platform-workarea">
        <template v-if="page === 'overview'">
          <section v-if="showcaseStations.length && (isDemo || activeShowcase)" class="panel showcase-strip" aria-label="多站点分阶段科研工况演示">
            <div class="showcase-strip-head">
              <div class="showcase-strip-title">
                <Layers :size="15" />
                <strong>多站点工况演示矩阵</strong>
                <span>4 组典型演化阶段实时模拟流 · 支持公网只读切换</span>
              </div>
              <div class="platform-source-row">
                <span class="source-badge mock">MOCK</span>
                <span class="source-badge test-only">TEST_ONLY</span>
              </div>
            </div>
            <div class="showcase-grid" role="group" aria-label="切换典型演示工况站点">
              <button
                v-for="station in showcaseStations"
                :key="station.key"
                type="button"
                :class="['showcase-card', { selected: selectedKey === station.key }]"
                :style="{ '--station-tone': station.tone }"
                :aria-pressed="selectedKey === station.key"
                @click="chooseShowcase(station.key)"
              >
                <span class="showcase-card-top">
                  <span class="showcase-card-code">{{ station.code }}</span>
                  <span class="showcase-card-band">{{ station.band }}</span>
                </span>
                <strong>{{ station.label }}</strong>
                <small>{{ station.note }}</small>
              </button>
            </div>
          </section>
          <p v-if="showcaseNotice" class="showcase-notice" role="status">{{ showcaseNotice }}</p>
          <section v-if="isDemo" class="panel platform-demo-bar" aria-label="后端演示控制">
            <div class="simulation-status"><Radio :size="15" /><strong>后端演示</strong><span>{{ dashboard?.demo?.running ? '运行中' : '已暂停' }} · {{ elapsed }} 秒</span></div>
            <div class="platform-scenarios" role="group" aria-label="后端演示场景">
              <button v-for="scenario in scenarios" :key="scenario.id" :class="{ selected: dashboard?.demo?.scenario === scenario.id }" :aria-pressed="dashboard?.demo?.scenario === scenario.id" :disabled="busy || connection !== 'online'" @click="triggerScenario(scenario.id)">{{ scenario.label }}</button>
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
                    :experiment-readings="terrainReadings" :experiment-source="terrainSource"
                    platform :device-label="selected?.device_id || '未选择设备'" :reset-key="selectedKey" @select="selectTerrainChannel" />
                </div>
                <div class="terrain-disclosure"><Mountain :size="14" />实验布点示意 · 3 路土壤探针、2 枚 IMU。降雨与裂缝为演示通道。</div>
              </section>

              <section class="panel console-plot" aria-labelledby="timeline-heading">
                <div class="console-panel-heading"><Clock3 :size="17" /><h2 id="timeline-heading">观测时间轴</h2><span class="console-sample-count">{{ dashboard ? `${samples.length} 个已载入样本` : '样本未载入' }}</span></div>
                <div class="console-plot-controls">
                  <label for="plot-channel">观测通道<select id="plot-channel" v-model="plotChannel"><option v-for="field in sensorFields" :key="field.key" :value="field.key">{{ field.label }}</option></select></label>
                  <div class="console-time-range" role="group" aria-label="距最近样本的时间范围">
                    <button v-for="range in timeRanges" :key="range.seconds" type="button" :aria-pressed="sampleSpan === range.seconds" @click="sampleSpan = range.seconds">{{ range.label }}</button>
                  </div>
                </div>
                <PlatformTrend :points="plotPoints" :range="plotRange" color="var(--series-1)" :decimals="plotField.decimals"
                  :chart-label="`${plotField.label}入库趋势，${plotField.unit}，缺测处断线`" :unit="plotField.unit" empty-label="此时间范围内暂无有效读数" />
              </section>
            </div>
            <div class="platform-observation-column">
              <section class="panel console-telemetry" aria-labelledby="telemetry-heading">
                <div class="console-panel-heading"><Activity :size="17" /><h2 id="telemetry-heading">传感器遥测</h2><span v-if="isMock" class="source-badge mock">MOCK</span></div>
                <dl class="console-readings">
                  <div v-for="field in sensorFields" :key="field.key">
                    <dt>{{ field.label }}<small v-if="field.key === 'rain' || field.key === 'crack'">演示通道</small></dt>
                    <dd :data-testid="`reading-${field.key}`"><strong>{{ reading(sensors[field.key], field.decimals) }}</strong><span v-if="sensors[field.key] != null">{{ field.unit }}</span></dd>
                    <dd v-if="sensors[field.key] == null" :class="['source-badge', latest?.stale ? 'quality-stale' : 'quality-missing']">{{ latest?.stale ? '过期' : '缺测' }}</dd>
                    <dd v-else-if="field.key === 'moisture'" class="source-badge quality-uncalibrated">未标定</dd>
                  </div>
                </dl>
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
                <div class="console-risk-value" data-testid="platform-risk-score">{{ risk?.final_score == null ? '—' : Math.floor(risk.final_score) }}<span v-if="risk?.final_score != null">/ 100</span></div>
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
        <footer class="platform-footer" aria-label="赛事与构建信息">
          <div class="platform-footer-brand">
            <BrandMark :size="24" />
            <div>
              <strong>智哨防灾 · 华为 ICT 大赛创新赛赛题一参赛项目</strong>
              <p>面向边坡地质灾害的多模态监测、边缘推理与三维数字孪生演示平台（部署于华为云）</p>
            </div>
          </div>
          <div class="platform-footer-meta">
            <p class="platform-footer-codearts">
              本网页由
              <a href="https://codearts.huaweicloud.com/" target="_blank" rel="noopener noreferrer">华为云码道 CodeArts 代码智能体<ExternalLink :size="12" aria-hidden="true" /></a>
              辅助构建
            </p>
            <small>HUAWEI ICT COMPETITION · INNOVATION TRACK 1 · 公网展示 MOCK / TEST_ONLY 演示遥测</small>
          </div>
        </footer>
      </main>
    </div>
    <dialog ref="resetConfirmation" class="modal native-modal platform-modal" aria-labelledby="reset-demo-title" aria-describedby="reset-demo-description"><h2 id="reset-demo-title">重置后端演示？</h2><p id="reset-demo-description">这会清空 DEMO / DEMO-NODE-01 的模拟遥测、告警与事件记录，并恢复正常场景。其它设备的数据会保留。</p><div class="form-actions"><button class="secondary-button" autofocus @click="resetConfirmation?.close()">取消</button><button class="primary-button compact" :disabled="busy" @click="confirmReset">重置演示</button></div></dialog>
    <dialog ref="settings" class="modal native-modal platform-modal" aria-labelledby="connection-settings-title"><button class="modal-close icon-button" aria-label="关闭连接设置" @click="settings?.close()"><X :size="18" /></button><h2 id="connection-settings-title">后端连接设置</h2><p>默认连接同源后端。开发环境会将 /api 转发至本机 8000 端口。</p><form @submit.prevent="applySettings"><label>API 地址<input v-model="apiBase" required placeholder="/api/v1" autocomplete="off" /></label><label>访问密钥（可选）<input v-model="apiToken" type="password" autocomplete="off" placeholder="与后端配置的 API 密钥保持一致" /></label><p class="connection-note">密钥仅保存在当前浏览器会话，通过 Authorization 请求头发送。关闭此会话后清除。</p><p v-if="settingsError" class="inline-error" role="alert">{{ settingsError }}</p><button class="primary-button" type="submit">保存并连接</button></form></dialog>
    <dialog ref="guide" class="modal native-modal platform-modal" aria-labelledby="platform-guide-title"><button class="modal-close icon-button" aria-label="关闭平台说明" @click="guide?.close()"><X :size="18" /></button><span class="modal-brand"><BrandMark :size="40" /></span><h2 id="platform-guide-title">从数据接入，到证据核查。</h2><p>平台默认读取 FastAPI 后端，遥测、配置、图像和告警存入数据库。设备选择器按站点、设备和 MOCK / REAL 来源区分数据流。</p><div class="guide-steps"><div><span>01</span><p><strong>先验证流程</strong>后端演示生成明确标记为 MOCK 的样本，支持场景、暂停和单步。</p></div><div><span>02</span><p><strong>接入真实设备</strong>配置 MQTT 连接器，按仓库 v2 协议接收遥测。</p></div><div><span>03</span><p><strong>关联视觉证据</strong>上传图像，比较同相机前后变化，保留质量指标与叠加图。</p></div></div><p class="disclosure">真实遥测在正式标定配置交付前可能没有风险分数；图像指标尚未标定为灾害概率。三维场景为示意地形。后端失联时不会自动以模拟数据替代。</p><button class="primary-button" @click="guide?.close()">了解</button></dialog>
  </div>
</template>
