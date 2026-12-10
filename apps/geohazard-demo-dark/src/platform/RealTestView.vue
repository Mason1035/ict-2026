<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { ArrowLeft, Clock3 } from "lucide-vue-next";
import { api, errorMessage } from "./api";
import PlatformTrend from "./PlatformTrend.vue";

const emit = defineEmits<{ back: [] }>();
const acceleration = ["ax", "ay", "az"] as const;
const angularRate = ["gx", "gy", "gz"] as const;
const soilChannels = [
  { key: "top_raw", label: "坡顶", color: "var(--series-1)" },
  { key: "middle_raw", label: "坡中", color: "var(--series-2)" },
  { key: "toe_raw", label: "坡脚", color: "var(--series-3)" },
] as const;
type Imu = { id: "top" | "toe"; valid: boolean } & Record<
  (typeof acceleration)[number] | (typeof angularRate)[number], number | null
>;
type Sample = {
  telemetry_id: string;
  arrival_order: number;
  received_at: string;
  boot_id: number;
  seq: number;
  uptime_ms: number;
  time_synced: boolean;
  timestamp_ms: number | null;
  imu: Imu[];
  soil_raw: Record<(typeof soilChannels)[number]["key"], number | null>;
};
type BootObservation = {
  boot_id: number;
  source: string;
  scope: string;
  samples: number;
  store: "test_store" | "platform_db";
  first_received_at: string;
  last_received_at: string;
};
type StorageDescriptor = {
  engine: string;
  store_id: string;
  isolated: boolean;
  path_kind: string;
  store_name: string;
  platform_db_shared: boolean;
};
type PlatformDbProbe = {
  performed: boolean;
  mode: string;
  unexpected_rows_detected: boolean;
  warning: string | null;
  counts: Record<string, number>;
};
type Status = {
  latest: Sample | null;
  recent: Sample[];
  observed_at: string;
  arrival_age_seconds: number | null;
  stale: boolean;
  telemetry_count: number;
  soil_window: { status: "INSUFFICIENT_WINDOW" };
  formal_alarm_count: number;
  storage?: StorageDescriptor;
  observed_boot_ids?: BootObservation[];
  platform_db_probe?: PlatformDbProbe;
};

const data = ref<Status | null>(null);
const error = ref("");
const browserObservedAt = ref("");
const browserTimeFormat = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit",
  hourCycle: "h23", timeZoneName: "shortOffset",
});
const latest = computed(() => data.value?.latest);
const storage = computed(() => data.value?.storage);
const probe = computed(() => data.value?.platform_db_probe);
const isDedicatedStorage = computed(() => storage.value?.isolated === true && storage.value.platform_db_shared === false);
const probeSummary = computed(() => {
  const result = probe.value;
  if (!result) return "—";
  if (result.unexpected_rows_detected) return "发现既有验收身份记录";
  if (!result.performed) return "未执行探测";
  if (result.mode === "read_only_missing") return "主库文件不存在";
  if (result.mode === "read_only_uninitialized") return "主库尚未初始化";
  return result.mode === "read_only" ? "未发现既有验收身份记录" : "已返回探测状态";
});
const stale = computed(() => !!error.value || !!data.value?.stale);
const statusTone = computed(() => (error.value ? "offline" : !data.value || !latest.value ? "waiting" : stale.value ? "stale" : "fresh"));
function soilRawSeries(key: (typeof soilChannels)[number]["key"]) {
  const rows = [...(data.value?.recent ?? [])].reverse();
  return rows.map((row) => ({ time: row.received_at, score: row.soil_raw[key] ?? null }));
}
function soilRawRange(key: (typeof soilChannels)[number]["key"]): [number, number] | undefined {
  const vals = (data.value?.recent ?? []).map((row) => row.soil_raw[key]).filter((v): v is number => v != null && Number.isFinite(v));
  if (!vals.length) return undefined;
  const lo = Math.min(...vals), hi = Math.max(...vals);
  return lo === hi ? [Math.max(0, lo - 25), hi + 25] : [lo, hi];
}
const controller = new AbortController();
let nextPoll: ReturnType<typeof setTimeout> | undefined;

async function poll() {
  try {
    data.value = await api.get<Status>("/real-test/status", controller.signal);
    browserObservedAt.value = browserTimeFormat.format(new Date());
    error.value = "";
  } catch (cause) {
    if (!controller.signal.aborted) error.value = errorMessage(cause);
  } finally {
    if (!controller.signal.aborted) nextPoll = setTimeout(poll, 1000);
  }
}
onMounted(poll);
onUnmounted(() => {
  controller.abort();
  clearTimeout(nextPoll);
});
</script>

<template>
  <main class="real-test-view" data-testid="real-test-view">
    <header class="real-test-header">
      <div class="rt-title-group">
        <p class="rt-workspace">智哨防灾 / NODE-01 现场测试</p>
        <h1>NODE-01 现场测试</h1>
        <div class="rt-identifiers">
          <span class="rt-site-code" title="设备与站点标识">NODE-01-REAL-TEST · NODE01-STAGE23-TEST</span>
          <span class="source-badge real">REAL</span>
          <span class="source-badge test-only">TEST_ONLY</span>
        </div>
      </div>
      <div class="rt-heading-tools">
        <button class="secondary-button" @click="emit('back')"><ArrowLeft :size="15" />返回平台</button>
        <div class="rt-updated">
          <Clock3 :size="14" aria-hidden="true" />
          <span>更新于</span><strong>{{ browserObservedAt || '—' }}</strong>
        </div>
      </div>
    </header>

    <div :class="['rt-status-bar', statusTone]" data-testid="real-test-status">
      <div class="rt-status-main" role="status">
        <i class="rt-status-dot" aria-hidden="true" />
        <strong>{{ error ? '平台连接中断，保留最后一次观测' : !data ? '正在读取真实测试状态' :
          !latest ? '等待首条有效测试遥测' : stale ? '数据已过期' : '测试遥测新鲜' }}</strong>
      </div>
      <dl class="rt-status-meta">
        <div><dt>累计有效收包</dt><dd>{{ data?.telemetry_count ?? '—' }}</dd></div>
        <div><dt>{{ error ? '上次观测到达年龄' : '到达年龄' }}</dt><dd>{{ data?.arrival_age_seconds == null ? '—' : `${Math.floor(data.arrival_age_seconds)} 秒` }}</dd></div>
        <div><dt>正式告警</dt><dd data-testid="real-test-formal-alarm-count">{{ data?.formal_alarm_count ?? '—' }}</dd></div>
      </dl>
    </div>

    <p v-if="error" class="inline-error">{{ error }}</p>
    <p v-if="probe?.unexpected_rows_detected" role="alert" class="rt-probe-warning">
      主库 platform.sqlite3 存在既有 NODE-01-REAL-TEST / NODE01-STAGE23-TEST 记录。主库历史仅供下方来源核对。
    </p>

    <section :class="['rt-readings', { 'stale-readings': stale }]" aria-label="最近一次测试读数">
      <div class="panel rt-section">
        <div class="rt-card-head">
          <div>
            <h2>土壤 ADC raw · 实时示波与通道均值</h2>
            <p>仅展示原始 ADC 数值及最近入库波动，不换算绝对 %VWC。</p>
          </div>
          <span class="source-badge rt-uncalibrated">{{ data?.soil_window.status ?? '等待状态' }}</span>
        </div>
        <dl class="rt-soil-grid">
          <div v-for="channel in soilChannels" :key="channel.key" class="rt-soil-cell">
            <dt>{{ channel.label }} <code>{{ channel.key }}</code></dt>
            <dd class="rt-soil-val">{{ latest?.soil_raw[channel.key] ?? '—' }}</dd>
            <dd class="rt-soil-state">{{ !latest ? '等待收包' : latest.soil_raw[channel.key] != null ? '有值' : '缺样' }}</dd>
          </div>
        </dl>
        <div v-if="data?.recent?.length" class="rt-live-soil-trends">
          <div v-for="channel in soilChannels" :key="`${channel.key}-trend`" class="rt-soil-trend-item">
            <strong>{{ channel.label }}（最近 {{ data.recent.length }} 包 ADC 曲线）</strong>
            <PlatformTrend :points="soilRawSeries(channel.key)" :range="soilRawRange(channel.key)" :color="channel.color" :decimals="0" unit="ADC" empty-label="等待 ADC 读数" />
          </div>
        </div>
      </div>

      <div class="panel rt-section">
        <div class="rt-card-head">
          <div>
            <h2>IMU 原始物理量 · 未校准 / 轴未映射</h2>
            <p>保留原始三轴加速度与角速度读数，缺测显示为「—」，不补零。</p>
          </div>
          <span class="source-badge rt-uncalibrated">RAW · 未校准</span>
        </div>
        <div class="platform-table-scroll">
          <table class="platform-table">
            <thead><tr><th>位置</th><th>有效性</th><th v-for="axis in acceleration" :key="axis" class="num">{{ axis }} (m/s²)</th><th v-for="axis in angularRate" :key="axis" class="num">{{ axis }} (°/s)</th></tr></thead>
            <tbody>
              <tr v-for="imu in latest?.imu" :key="imu.id">
                <th scope="row">{{ imu.id }}</th><td>{{ imu.valid ? '有效' : '无效' }}</td>
                <td v-for="axis in acceleration" :key="axis" class="num">{{ imu[axis] ?? '—' }}</td>
                <td v-for="axis in angularRate" :key="axis" class="num">{{ imu[axis] ?? '—' }}</td>
              </tr>
              <tr v-if="!latest"><td colspan="8" class="rt-empty-cell">等待有效 IMU 读数</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <details class="panel rt-section rt-details-drawer" aria-label="验收详情与存储隔离">
      <summary>
        验收详情：存储隔离、多时钟核对与 boot_id 记录
        <span>{{ isDedicatedStorage && storage ? `${storage.store_name} 已隔离` : '展开核对底层审计细节' }}</span>
      </summary>
      <dl class="rt-spec-grid">
        <div>
          <dt>数据存储隔离</dt>
          <dd data-testid="real-test-storage">{{ isDedicatedStorage && storage ? `专用实测库（${storage.store_name} · ${storage.path_kind}）` : '未确认隔离' }}</dd>
          <dd v-if="storage" class="rt-storage-flags">
            {{ storage.isolated === true ? '报告为隔离' : storage.isolated === false ? '未隔离' : '隔离状态未知' }} · {{ storage.platform_db_shared === true ? '与平台主库共享' : storage.platform_db_shared === false ? '平台主库独立' : '主库共享状态未知' }}
          </dd>
        </div>
        <div>
          <dt>平台主库探测</dt>
          <dd>{{ probeSummary }}</dd>
          <dd v-if="probe" class="rt-storage-flags">{{ probe.performed ? '已执行' : '已跳过' }} · <code>{{ probe.mode }}</code></dd>
        </div>
        <div>
          <dt>最新 seq / 收包顺序</dt>
          <dd>{{ latest ? `seq ${latest.seq} · 第 ${latest.arrival_order} 包 · boot ${latest.boot_id} · uptime ${latest.uptime_ms} ms` : '—' }}</dd>
        </div>
        <div>
          <dt>最近有效收包（平台主机 UTC）</dt>
          <dd>{{ latest?.received_at ?? '—' }}</dd>
        </div>
        <div>
          <dt>服务端观察时间（平台主机 UTC）</dt>
          <dd>{{ data?.observed_at ?? '—' }}</dd>
        </div>
        <div>
          <dt>浏览器本机对照时间（收到状态时）</dt>
          <dd>{{ browserObservedAt || '—' }}</dd>
        </div>
        <div>
          <dt>设备时钟</dt>
          <dd>{{ latest ? (latest.time_synced ? latest.timestamp_ms ?? '—' : '未同步 · timestamp_ms=null') : '—' }}</dd>
        </div>
      </dl>

      <div v-if="data?.observed_boot_ids?.length" class="platform-table-scroll" style="border-top: 1px solid var(--border-subtle);">
        <table class="platform-table">
          <thead><tr><th>来源库</th><th class="num">boot_id</th><th>source</th><th>scope</th><th class="num">样本数</th><th>最近接收（UTC）</th></tr></thead>
          <tbody>
            <tr v-for="item in data.observed_boot_ids" :key="`${item.store}-${item.boot_id}-${item.source}-${item.scope}`">
              <td>{{ item.store === 'test_store' ? '专用测试库 (test_store)' : '主库只读历史 (platform_db)' }}</td>
              <td class="num">{{ item.boot_id }}</td>
              <td><span :class="['source-badge', item.source.toLowerCase()]">{{ item.source }}</span></td>
              <td><span :class="['source-badge', item.scope === 'TEST_ONLY' ? 'test-only' : 'scope-badge']">{{ item.scope }}</span></td>
              <td class="num">{{ item.samples }}</td>
              <td>{{ item.last_received_at }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>

    <section class="panel rt-section">
      <div class="rt-card-head">
        <div>
          <h2>最近接收记录</h2>
          <p>按平台首次入库顺序倒排，首行是最近有效收包。</p>
        </div>
        <span class="rt-count-tag">{{ data?.recent?.length ?? '—' }} 条</span>
      </div>
      <div class="platform-table-scroll">
        <table class="platform-table">
          <thead><tr><th class="num">收包顺序</th><th class="num">boot_id</th><th class="num">seq</th><th class="num">uptime_ms</th><th>平台接收时间（UTC）</th></tr></thead>
          <tbody>
            <tr v-for="row in data?.recent" :key="row.telemetry_id">
              <td class="num">{{ row.arrival_order }}</td><td class="num">{{ row.boot_id }}</td><td class="num">{{ row.seq }}</td>
              <td class="num">{{ row.uptime_ms }}</td><td>{{ row.received_at }}</td>
            </tr>
            <tr v-if="!data?.recent?.length"><td colspan="5" class="rt-empty-cell">尚无有效测试收包</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<style scoped>
.real-test-view {
  width: min(100%, 1240px);
  margin: 0 auto;
  padding: 24px 24px 40px;
}
.real-test-header {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 12px 24px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.rt-title-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.rt-title-group h1 {
  margin: 0;
  color: var(--text-primary);
  font-size: clamp(22px, 3vw, 32px);
  line-height: 1.2;
}
.rt-workspace {
  color: var(--text-secondary);
  font-size: 12px;
}
.rt-identifiers {
  display: flex;
  align-items: center;
  gap: 4px 8px;
  flex-wrap: wrap;
}
.rt-site-code {
  font-family: var(--font-data, monospace);
  font-size: 11px;
  font-weight: 600;
  color: var(--text-primary);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-badge);
  padding: 2px 7px;
}
.rt-heading-tools {
  display: flex;
  align-items: flex-end;
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
}
.rt-updated {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--text-secondary);
  font-size: 12px;
}
.rt-updated strong {
  color: var(--text-primary);
  font-family: var(--font-data, monospace);
  font-weight: 500;
}
.rt-status-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
  flex-wrap: wrap;
  padding: 12px 16px;
  border-radius: var(--radius-card);
  border: 1px solid var(--border);
  background: var(--surface);
  margin-bottom: 16px;
  font-size: 13px;
}
.rt-status-main {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-badge);
  background: var(--accent-soft);
  color: var(--accent);
}
.rt-status-main .rt-status-dot {
  width: 6px;
  height: 6px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: currentColor;
}
.rt-status-bar.stale .rt-status-main,
.rt-probe-warning {
  border-color: var(--quality-stale-border, var(--border));
  background: var(--quality-stale-bg, var(--surface-secondary));
  color: var(--quality-stale-ink, var(--text-secondary));
}
.rt-status-bar.offline .rt-status-main {
  border-color: var(--quality-offline-border, var(--border));
  background: var(--quality-offline-bg, var(--surface-secondary));
  color: var(--quality-offline-ink, var(--text-secondary));
}
.rt-status-bar.waiting .rt-status-main {
  border-color: var(--quality-missing-border, var(--border));
  background: var(--quality-missing-bg, var(--surface-secondary));
  color: var(--quality-missing-ink, var(--text-secondary));
}
.rt-status-meta {
  display: flex;
  align-items: baseline;
  gap: 12px 24px;
  flex-wrap: wrap;
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
}
.rt-status-meta div { display: flex; align-items: baseline; gap: 6px; }
.rt-status-meta dd {
  margin: 0;
  color: var(--text-primary);
  font-family: var(--font-data, monospace);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.rt-probe-warning {
  margin-bottom: 16px;
  padding: 8px 12px;
  border-width: 1px;
  border-style: solid;
  border-radius: var(--radius-control);
  font-size: 13px;
}
.rt-section {
  margin-bottom: 16px;
}
.rt-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-wrap: wrap;
}
.rt-card-head h2 {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}
.rt-card-head p {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 3px;
  line-height: 1.45;
}
.rt-count-tag {
  font-size: 12px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}
.rt-spec-grid {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.rt-spec-grid > div {
  padding: 10px 14px;
  border-right: 1px solid var(--border-subtle);
  border-bottom: 1px solid var(--border-subtle);
  min-width: 0;
}
.rt-spec-grid > div:nth-child(3n) {
  border-right: 0;
}
.rt-spec-grid dt {
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 4px;
}
.rt-spec-grid dd {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.rt-spec-grid dd.rt-storage-flags {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 400;
}
.rt-uncalibrated {
  color: var(--quality-uncalibrated-ink, var(--text-secondary));
  background: var(--quality-uncalibrated-bg, var(--surface-secondary));
  border-color: var(--quality-uncalibrated-border, var(--border));
}
.rt-readings {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) minmax(0, 1.8fr);
  gap: 16px;
}
.rt-readings .rt-section { min-width: 0; }
.rt-soil-grid {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.rt-soil-cell {
  padding: 14px 16px;
  border-right: 1px solid var(--border-subtle);
}
.rt-soil-cell:last-child {
  border-right: 0;
}
.rt-soil-cell dt {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}
.rt-soil-cell code {
  font-size: 11px;
  font-weight: 400;
  color: var(--text-muted);
}
.rt-soil-val {
  margin: 6px 0 4px;
  font-family: var(--font-data, monospace);
  font-size: 20px;
  font-weight: 600;
  line-height: 1.2;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}
.real-test-view :is(.num, code) { font-family: var(--font-data, monospace); }
.rt-soil-state {
  margin: 0;
  font-size: 11px;
  color: var(--text-muted);
}
.rt-empty-cell {
  text-align: center;
  color: var(--text-muted);
  padding: 18px 12px;
}
.stale-readings,
.stale-readings :is(dt, dd, td, th, .rt-soil-val) {
  color: var(--text-muted);
}
@media (max-width: 900px) {
  .rt-readings { grid-template-columns: 1fr; gap: 0; }
  .rt-spec-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .rt-spec-grid > div:nth-child(3n) {
    border-right: 1px solid var(--border-subtle);
  }
  .rt-spec-grid > div:nth-child(2n) {
    border-right: 0;
  }
}
@media (max-width: 640px) {
  .real-test-view {
    padding: 14px 12px 32px;
  }
  .rt-spec-grid,
  .rt-soil-grid {
    grid-template-columns: 1fr;
  }
  .rt-heading-tools { width: 100%; flex-direction: row; align-items: center; flex-wrap: wrap; }
  .rt-status-meta { gap: 6px 12px; }
  .rt-spec-grid > div,
  .rt-soil-cell {
    border-right: 0;
    border-bottom: 1px solid var(--border-subtle);
  }
  .rt-soil-cell:last-child {
    border-bottom: 0;
  }
}
</style>
