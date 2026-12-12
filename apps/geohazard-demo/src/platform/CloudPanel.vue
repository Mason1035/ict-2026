<script setup lang="ts">
import { computed, ref } from "vue";
import { Activity, ArrowRight, Clipboard, Database, Layers, RefreshCw, Server, Terminal } from "lucide-vue-next";
import { dateTime, reading, type CloudSnapshot, type CloudStatus } from "./types";
import PlatformTrend from "./PlatformTrend.vue";

const props = defineProps<{
  status?: CloudStatus;
  snapshot?: CloudSnapshot;
  catalog: readonly { deviceId: string; label: string; tone: string }[];
}>();
defineEmits<{ refresh: [] }>();
const device = ref("");
const metric = ref<"moisture" | "tilt" | "score">("moisture");
const metrics = { moisture: "相对湿润度", tilt: "地表倾斜", score: "演示指数" } as const;
const local = computed(() => props.status?.mode === "local");
const active = computed(() => props.status && props.status.state !== "not_connected");
const lastRead = computed(() => props.snapshot?.via);
const stations = computed(() => (props.snapshot?.stations ?? []).map(s => ({
  ...s, meta: props.catalog.find(m => m.deviceId === s.device_id), latest: s.points.at(-1),
})));
const station = computed(() => stations.value.find(s => s.device_id === device.value) ?? stations.value[0]);
const series = computed(() => (station.value?.points ?? []).map(p => ({ time: p.received_at, score: p[metric.value] })));
const range = computed<[number, number]>(() => {
  const data = series.value.flatMap(p => p.score == null ? [] : [p.score]);
  if (!data.length) return [0, 100];
  const padding = metric.value === "tilt" ? 0.2 : 1;
  return [Math.min(...data) - padding, Math.max(...data) + padding];
});
const agents = ["华为云码道", "Codex"] as const;
const agent = ref<(typeof agents)[number]>("华为云码道");
const prompts = [
  { title: "开通云服务", skill: "zhishao-cloud-services", text: "先盘点现有 ECS 同一 VPC 的 PostgreSQL 和 Redis，再预览 RDS、DCS 按需计划。停在付费确认前。", fallback: "缺少云身份时仅做模拟验收，说明未查询真实实例。" },
  { title: "部署应用", skill: "zhishao-cloud-deploy", text: "保留线上首页和现场网关，检查 ECS 候选版。有绑定时验证四站归档与 Redis 命中。禁止切换现网。", fallback: "没有 SSH 权限时仅做本机联调，说明未在 ECS 验证。" },
];
const message = ref("");
function selectAgent(value: typeof agent.value) {
  agent.value = value;
  message.value = "";
}
async function copyPrompt(item: typeof prompts[number]) {
  const target = agent.value;
  const instruction = target === "Codex" ? `$${item.skill}` : `使用 ${item.skill} 技能，`;
  const text = `${instruction} ${item.text}${item.fallback}只报告脱敏结果，不显示密钥。`;
  try {
    await navigator.clipboard.writeText(text);
    message.value = `已复制「${item.title}」。请在 ${target} 中打开项目根目录后粘贴。`;
  } catch {
    message.value = text;
  }
}
</script>

<template>
  <div class="cloud-view">
    <section class="panel">
      <header class="console-panel-heading">
        <Server :size="17" /><h2>{{ local ? '本机联调' : '华为云服务' }}{{ status?.preview ? ' · 候选版' : '' }}</h2>
        <span class="source-badge mock">MOCK</span><span class="source-badge test-only">TEST_ONLY</span>
        <button type="button" class="secondary-button" @click="$emit('refresh')"><RefreshCw :size="14" />刷新读数</button>
      </header>
      <div class="flow">
        <div>
          <h3><Activity :size="18" />{{ local || status?.mode !== 'huaweicloud' ? '演示平台' : 'ECS 应用' }}</h3>
          <strong>{{ active ? stations.length + ' / 4 站' : '本地存储' }}</strong>
          <small>原始遥测保留在 SQLite</small>
        </div>
        <ArrowRight class="arrow" aria-hidden="true" />
        <div>
          <h3><Database :size="18" />{{ local ? 'PostgreSQL' : 'RDS PostgreSQL' }}</h3>
          <strong :class="{ warn: status?.error === 'postgresql' }">
            {{ !active ? '未启用' : status?.error === 'postgresql' ? '归档中断' : !snapshot?.synced_at ? '等待读取' : '已归档' }}
          </strong>
          <small>最近提交 {{ dateTime(snapshot?.synced_at) }}</small>
        </div>
        <ArrowRight class="arrow" aria-hidden="true" />
        <div>
          <h3><Layers :size="18" />{{ local ? 'Redis' : 'DCS Redis' }}</h3>
          <strong data-testid="cloud-read" :class="{ warn: status?.error || lastRead === 'postgresql_snapshot' }">
            {{ !active ? '未启用' : lastRead === 'redis' ? '缓存命中' : lastRead === 'postgresql_snapshot' ? '回退至数据库快照' : '无可用缓存' }}
          </strong>
          <small>{{ active ? '缓存有效期 ' + status?.ttl + ' 秒' : '缓存各站最近 24 条摘要' }}</small>
        </div>
      </div>
      <p v-if="local || status?.state !== 'connected' || lastRead !== 'redis'" class="notice" role="status">
        <template v-if="local">本机数据库联调，未连接华为云托管实例。</template>
        <template v-if="!active">云端归档未启用。可在码道中预览开通计划，确认后再部署。</template>
        <template v-else-if="status?.state === 'starting'">正在同步四站演示数据。</template>
        <template v-else-if="lastRead === 'postgresql_snapshot'">缓存不可用，当前显示上次从数据库读取的结果。</template>
        <template v-else-if="lastRead !== 'redis'">未取得有效快照，已清空展示。平台将自动重试。</template>
      </p>
    </section>

    <div v-if="station" class="observation">
      <section class="panel">
        <header class="console-panel-heading"><Layers :size="17" /><h2>四站读数</h2><small>选择站点查看趋势</small></header>
        <button v-for="s in stations" :key="s.device_id" class="station" type="button"
          :aria-pressed="station.device_id === s.device_id" @click="device = s.device_id">
          <span><b>{{ s.meta?.label ?? s.device_id }}</b><small>{{ s.device_id }}</small></span>
          <span>湿润度 <b>{{ reading(s.latest?.moisture) }}</b></span>
          <span>倾斜 <b>{{ reading(s.latest?.tilt, 2) }}°</b></span>
        </button>
      </section>
      <section class="panel console-plot">
        <header class="console-panel-heading"><Activity :size="17" /><h2>{{ station.meta?.label }} · {{ metrics[metric] }}</h2><small>{{ series.length }} 条摘要</small></header>
        <div class="console-plot-controls">
          <div class="console-time-range" role="group" aria-label="趋势指标">
            <button v-for="(label, key) in metrics" :key="key" type="button" :aria-pressed="metric === key" @click="metric = key">{{ label }}</button>
          </div>
          <small>序号 {{ station.latest?.seq }} · {{ dateTime(station.latest?.received_at) }}</small>
        </div>
        <PlatformTrend :points="series" :range="range" :color="station.meta?.tone ?? 'var(--accent)'"
          :decimals="metric === 'tilt' ? 2 : 1" :unit="metric === 'tilt' ? '°' : '指数'" :chart-label="metrics[metric] + '归档趋势'" />
      </section>
    </div>

    <section class="panel">
      <header class="console-panel-heading skills-heading">
        <Terminal :size="17" /><h2>项目技能</h2>
        <div class="console-time-range" role="group" aria-label="选择智能体">
          <button v-for="value in agents" :key="value" type="button" :aria-pressed="agent === value" @click="selectAgent(value)">{{ value }}</button>
        </div>
        <small>复制提示词不会创建资源或发布应用</small>
      </header>
      <div v-for="item in prompts" :key="item.skill" class="prompt">
        <strong>{{ item.title }}</strong><code>{{ item.skill }}</code><span>{{ item.text }}</span>
        <button type="button" class="secondary-button" :aria-label="'复制' + item.title + '提示词'" @click="copyPrompt(item)"><Clipboard :size="14" />复制提示词</button>
      </div>
      <p v-if="message" class="notice" role="status">{{ message }}</p>
    </section>
  </div>
</template>

<style scoped>
.cloud-view, .observation { display: grid; gap: var(--space-4); grid-template-columns: minmax(0, 1fr); }
.skills-heading { flex-wrap: wrap; }
.skills-heading .console-time-range { margin-inline-start: var(--space-2); }
.skills-heading small { margin-left: auto; }
.notice { overflow-wrap: anywhere; }
.flow, .prompt, .station { display: grid; align-items: center; gap: var(--space-2); padding: var(--space-3) var(--space-4); }
.flow { padding: var(--space-4) var(--space-5); }
.flow h3 { display: flex; align-items: center; gap: var(--space-2); font: 600 14px var(--font-ui); }
.flow strong { display: block; margin: var(--space-1) 0; font-size: clamp(18px, 2vw, 24px); color: var(--accent); }
.flow .warn { color: var(--status-warn); }
.arrow { color: var(--text-muted); transform: rotate(90deg); }
small, .prompt span, .notice { font-size: 12px; color: var(--text-secondary); }
.notice { padding: var(--space-3) var(--space-4); background: var(--surface-subtle); }
.prompt + .prompt, .station + .station { border-top: 1px solid var(--border-subtle); }
.prompt code { font: 12px var(--font-data); color: var(--accent); overflow-wrap: anywhere; }
.prompt button { justify-self: start; }
.station { width: 100%; text-align: left; grid-template-columns: 1fr 1fr; color: var(--text-secondary); font-size: 12px; }
.station:hover { background: var(--surface-subtle); }
.station[aria-pressed=true] { background: var(--accent-soft); box-shadow: inset 3px 0 var(--accent); }
.station span:first-child { grid-column: 1/-1; }
.station small { display: block; font: 11px var(--font-data); }
.station b { font-size: 14px; color: var(--text-primary); font-variant-numeric: tabular-nums; }
@media (min-width: 510px) {
  .station { grid-template-columns: minmax(130px, 1.2fr) 1fr 1fr; }
  .station span:first-child { grid-column: auto; }
}
@media (min-width: 760px) {
  .flow { grid-template-columns: 1fr auto 1fr auto 1fr; gap: var(--space-5); }
  .arrow { transform: none; }
  .prompt { grid-template-columns: 7em 190px 1fr auto; }
}
@media (min-width: 980px) {
  .observation { grid-template-columns: minmax(408px, 2fr) minmax(0, 3fr); }
}
</style>
