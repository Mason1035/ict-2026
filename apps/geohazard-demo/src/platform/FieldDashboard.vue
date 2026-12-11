<script setup lang="ts">
import { ChevronRight, Network } from "lucide-vue-next";
import { computed, onMounted, onUnmounted, ref } from "vue";
import BrandMark from "../components/BrandMark.vue";
import FieldBuzzerAlert from "./FieldBuzzerAlert.vue";
type Stream = {
  site: string;
  name: string;
  gateway: string;
  device: string;
  total: number;
};
type Sample = {
  edge: string;
  cloud: string;
  seq: number;
  boot_id: number;
  time_synced: boolean;
  timestamp_ms: number | null;
  soil: Record<string, number | null>;
  imu: Array<{
    id: string;
    valid: boolean;
    tilt_deg: number | null;
    vibration_rms: number | null;
  }>;
  system: Record<string, boolean>;
};
function switchSource(e: Event) {
  const v = (e.target as HTMLSelectElement).value;
  if (v !== "field") window.location.assign(v);
}
const streams = ref<Stream[]>([]),
  samples = ref<Sample[]>([]),
  site = ref(""),
  gateway = ref(""),
  device = ref(""),
  error = ref(""),
  loading = ref(true);
const sites = computed(() => [...new Set(streams.value.map((s) => s.site))]);
const gateways = computed(() => [
  ...new Set(
    streams.value.filter((s) => s.site === site.value).map((s) => s.gateway),
  ),
]);
const nodes = computed(() =>
  streams.value.filter(
    (s) => s.site === site.value && s.gateway === gateway.value,
  ),
);
const current = computed(() =>
    nodes.value.find((s) => s.device === device.value),
  ),
  latest = computed(() => samples.value[0]);
const positions = [
  ["top", "坡顶"],
  ["middle", "坡中"],
  ["toe", "坡脚"],
];
const time = (t: string | number) => new Date(t).toLocaleString();
const query = () =>
  new URLSearchParams({
    site: site.value,
    gateway: gateway.value,
    device: device.value,
  }).toString();
let timer: number, controller: AbortController | undefined;
async function load(clear = false) {
  if (clear) samples.value = [];
  controller?.abort();
  const request = new AbortController();
  controller = request;
  const params = query();
  try {
    const token = sessionStorage.edgeSession;
    const res = await fetch("/api/v1/edge/streams?" + params, {
      headers: token ? { Authorization: "Bearer " + token } : {},
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(8000)]),
      cache: "no-store",
    });
    if (res.status === 401) {
      sessionStorage.removeItem("edgeSession");
      throw Error("登录已过期，正在恢复公开视图");
    }
    if (!res.ok) throw Error("现场接口暂时不可用");
    const data = await res.json();
    if (request.signal.aborted) return;
    streams.value = data.streams;
    if (!sites.value.includes(site.value)) site.value = sites.value[0] || "";
    if (!gateways.value.includes(gateway.value))
      gateway.value = gateways.value[0] || "";
    if (!current.value) device.value = nodes.value[0]?.device || "";
    if (params !== query()) {
      void load(true);
      return;
    }
    samples.value = data.samples;
    error.value = "";
    loading.value = false;
  } catch (e) {
    if (!request.signal.aborted) {
      samples.value = [];
      streams.value = [];
      error.value = String(e);
      loading.value = false;
    }
  }
}
onMounted(() => {
  void load();
  timer = window.setInterval(() => load(), 10000);
});
onUnmounted(() => {
  clearInterval(timer);
  controller?.abort();
});
</script>
<template>
  <main class="field">
    <header>
      <BrandMark :size="38" />
      <h1>智哨防灾 · 现场监测</h1>
      <a class="management-link" href="/gateway-keys">
        <span class="management-icon"><Network :size="17" aria-hidden="true" /></span>
        <span>设备与网关管理</span>
        <ChevronRight class="management-chevron" :size="15" aria-hidden="true" />
      </a>
    </header>
    <section class="filters">
      <label
        >数据源<select value="field" @change="switchSource">
          <option value="/">MOCK · 演示大屏</option>
          <option value="field">REAL · 现场接入</option>
          <option value="/?mode=research">REPLAY · 研究回放</option>
        </select></label
      >
      <label
        >监测站<select v-model="site" @change="load(true)">
          <option v-for="s in sites" :key="s" :value="s">
            {{ streams.find((x) => x.site === s)?.name || s }} · {{ s }}
          </option>
        </select></label
      >
      <label
        >网关<select v-model="gateway" @change="load(true)">
          <option v-for="g in gateways" :key="g">{{ g }}</option>
        </select></label
      >
      <label
        >节点<select v-model="device" @change="load(true)">
          <option v-for="s in nodes" :key="s.device">{{ s.device }}</option>
        </select></label
      >
    </section>
    <FieldBuzzerAlert :site="site" :gateway="gateway" :device="device" />
    <p>REAL / TEST_ONLY · 每 10 秒刷新 · 现场实验数据仅供核查</p>
    <section v-if="error" role="alert">{{ error }}</section>
    <section v-else-if="!latest" role="status">
      {{
        loading || current
          ? "正在读取现场数据…"
          : "暂无可见现场数据。内部站点请先登录设备与网关管理，等待已批准节点上传首包。"
      }}
    </section>
    <template v-else
      ><section>
        <h2>{{ current?.name || site }} · {{ device }}</h2>
        <p>
          累计 {{ current?.total }} 条　最近入库
          {{ time(latest.cloud) }}　网关接收 {{ time(latest.edge) }}
        </p>
        <p>
          设备时间
          {{
            latest.time_synced && latest.timestamp_ms != null
              ? time(latest.timestamp_ms)
              : "未对时"
          }}　启动号 {{ latest.boot_id }}　序号 {{ latest.seq }}
        </p>
        <strong
          >{{ latest.system?.sensor_degraded ? "传感器降级 · " : ""
          }}{{ latest.system?.sd_ok === false ? "存储异常 · " : ""
          }}{{
            Date.now() - Date.parse(latest.cloud) > 90000
              ? "超过 90 秒未入库"
              : "最近 90 秒有数据入库"
          }}</strong
        >
      </section>
      <div class="cards">
        <section v-for="[id, title] in positions" :key="id">
          <h2>{{ title }}土壤</h2>
          <b>{{ latest.soil?.[id + "_raw"] ?? "—" }}</b> ADC 原始值
          <p>含水率 {{ latest.soil?.[id + "_pct"] ?? "—" }} %</p>
        </section>
      </div>
      <section>
        <h2>惯性传感器</h2>
        <p v-for="m in latest.imu" :key="m.id">
          {{ m.id }} · {{ m.valid ? "有效" : "异常" }}　倾角
          {{ m.tilt_deg ?? "—" }} °　振动 RMS {{ m.vibration_rms ?? "—" }}
        </p>
      </section>
      <section>
        <h2>最近 {{ samples.length }} 条入库记录</h2>
        <table>
          <thead>
            <tr>
              <th>云端入库</th>
              <th>序号</th>
              <th v-for="[id, title] in positions" :key="id">
                {{ title }} ADC
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in samples" :key="s.boot_id + '-' + s.seq">
              <td>{{ time(s.cloud) }}</td>
              <td>{{ s.seq }}</td>
              <td v-for="[id] in positions" :key="id">
                {{ s.soil?.[id + "_raw"] ?? "—" }}
              </td>
            </tr>
          </tbody>
        </table>
      </section></template
    >
  </main>
</template>
<style scoped>
.field {
  max-width: 1240px;
  margin: auto;
  padding: clamp(14px, 3vw, 38px);
  color: #173748;
  overflow-wrap: anywhere;
}
header,
.filters,
.cards {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}
h1 {
  font-size: 23px;
}
.management-link {
  display: inline-flex;
  align-items: center;
  flex: none;
  gap: 10px;
  margin-left: auto;
  min-height: 44px;
  padding: 5px 11px 5px 6px;
  border: 1px solid #bed1dd;
  border-radius: 9px;
  background: #fff;
  color: #173748;
  box-shadow: 0 1px 2px #17374812;
  text-decoration: none;
  font-weight: 600;
  white-space: nowrap;
}
.management-link:hover {
  border-color: #7ea99f;
  background: #f5faf9;
  color: #00695f;
}
.management-link:focus-visible {
  outline: 2px solid #007367;
  outline-offset: 3px;
}
.management-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 6px;
  background: #e7f2ef;
  color: #00695f;
}
.management-chevron {
  color: #557484;
}
@media (max-width: 560px) {
  header {
    gap: 8px 12px;
  }
  header h1 {
    flex: 1;
    font-size: clamp(18px, 5vw, 23px);
  }
  .management-link {
    margin-left: 0;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .management-link {
    transition: background-color 0.15s, border-color 0.15s, color 0.15s;
  }
}
section {
  background: white;
  border: 1px solid #d4e0e5;
  padding: 20px;
  margin: 16px 0;
  border-radius: 12px;
  overflow: auto;
}
label,
.cards section {
  flex: 1 1 210px;
  min-width: 0;
}
.cards section {
  margin: 0;
}
select {
  display: block;
  width: 100%;
  margin-top: 6px;
  padding: 10px;
  border: 1px solid #b6c7ce;
  border-radius: 6px;
  background: white;
  color: inherit;
}
b {
  font-size: 32px;
  color: #007367;
}
h2 {
  font-size: 18px;
  margin: 0 0 12px;
}
table {
  width: 100%;
  white-space: nowrap;
  text-align: left;
}
td,
th {
  padding: 8px;
  border-bottom: 1px solid #e1e8ec;
}
p {
  margin: 10px 0;
}
</style>
