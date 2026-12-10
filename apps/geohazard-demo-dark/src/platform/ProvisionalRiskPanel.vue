<script setup lang="ts">
import { computed } from "vue";
import PlatformTrend from "./PlatformTrend.vue";
import { dateTime, reading, type ProvisionalRisk, type HistoryPoint } from "./types";

const props = defineProps<{ latest: ProvisionalRisk | null; history: ProvisionalRisk[]; stale: boolean; replay: boolean }>();
const levels = {
  NORMAL: { label: "NORMAL · 未触发演示阈值", color: "var(--risk-low)" },
  ATTENTION: { label: "ATTENTION · 关注", color: "var(--risk-moderate)" },
  WARNING: { label: "WARNING · 警示", color: "var(--risk-critical)" },
};
const level = computed(() => props.latest?.level ? levels[props.latest.level] : null);
const points = computed<HistoryPoint[]>(() => props.history.map(row => ({
  time: row.received_at, score: row.score, moisture: null, tilt: null, vibration: null, rain: null, crack: null,
})));
const soilChannels = [
  { key: "top", label: "AIN0", position: "坡顶", color: "var(--series-1)" },
  { key: "middle", label: "AIN1", position: "坡中", color: "var(--series-2)" },
  { key: "toe", label: "AIN2", position: "坡脚", color: "var(--series-3)" },
];
function soilPoints(key: string): HistoryPoint[] {
  return props.history.map((row, index) => {
    const previous = props.history[index - 1];
    const boundary = previous && (row.boot_id !== previous.boot_id || row.soil_calibration?.version !== previous.soil_calibration?.version);
    return {
      time: row.received_at,
      score: boundary ? null : row.features.soil_w_rel_pct?.[key] ?? null,
      moisture: null, tilt: null, vibration: null, rain: null, crack: null,
    };
  });
}
</script>

<template>
  <section class="panel platform-section provisional-panel" data-testid="provisional-risk">
    <div class="platform-panel-heading">
      <div>
        <div>
          <h2>暂定风险 · 非正式告警</h2>
          <p>试验分级独立于正式风险。NORMAL 仅表示当前试验阈值未触发。</p>
        </div>
      </div>
      <div class="provisional-tags">
        <span class="source-badge calibration-tag">未标定</span>
        <span v-if="latest || replay" :class="['source-badge', replay ? 'real' : latest?.source.toLowerCase()]">{{ replay ? '真实回放' : latest?.source }}</span>
        <span v-if="latest || replay" :class="['source-badge', replay || latest?.scope === 'TEST_ONLY' ? 'test-only' : 'scope-badge']">{{ replay ? 'TEST_ONLY' : latest?.scope }}</span>
      </div>
    </div>
    <div class="provisional-body">
      <template v-if="latest">
        <div class="provisional-status-row">
          <strong :style="{ color: level?.color }">{{ level?.label ?? '数据不足，暂不分级' }}</strong>
          <span v-if="stale" class="source-badge provisional-stale">数据已过期</span>
          <span v-else>{{ replay ? '回放采样' : '最新采样' }}</span>
          <time class="provisional-time" :datetime="latest.received_at">{{ dateTime(latest.received_at) }} · boot {{ latest.boot_id }}</time>
        </div>
        <ul v-if="latest.reasons.length" class="provisional-reasons">
          <li v-for="reason in latest.reasons" :key="reason.feature">{{ reason.feature }} = {{ reading(reason.value, 4) }} → {{ reason.level }}</li>
        </ul>
        <p v-else>未触发 IMU 演示阈值或数据不足。土壤指数仅供观测。</p>
        <div v-if="Object.keys(latest.features.imu).length" class="feature-grid">
          <div v-for="(metrics, sensor) in latest.features.imu" :key="sensor" class="feature-item">
            <strong>IMU {{ sensor }}</strong>
            <p>倾角（°）{{ reading(metrics.tilt_deg, 2) }} · 相对初始方向（°）{{ reading(metrics.direction_angle_deg, 2) }}</p>
            <p>振动 RMS（m/s²）{{ reading(metrics.vibration_rms_mps2, 4) }} · 陀螺 RMS（°/s）{{ reading(metrics.gyro_rms_dps, 3) }}</p>
          </div>
        </div>
        <details><summary>质量标记 / 预热状态</summary><p>{{ latest.quality_flags.join(' · ') || '—' }}</p></details>
      </template>
      <p v-else>所选数据流暂无暂定风险结果。</p>

      <section class="provisional-trend" aria-label="暂定风险历史">
        <div class="trend-header"><span>暂定风险历史 · 0 / 50 / 100 为序数分级</span><span>{{ history.length }} 条</span></div>
        <PlatformTrend :points="points" :color="level?.color ?? 'var(--risk-unknown)'" empty-label="等待暂定风险有效特征" chart-label="暂定风险历史，0 / 50 / 100 为序数分级，缺测处断线" />
      </section>

      <section class="relative-index" aria-labelledby="relative-index-heading">
        <h3 id="relative-index-heading">Air–Water 相对湿润度指数 <span>0–100 · 非体积含水率（VWC）</span></h3>
        <p v-if="latest?.soil_calibration">
          相对指数参数版本 <code>{{ latest.soil_calibration.version }}</code> · {{ latest.soil_calibration.applicable ? '参数与操作者固件声明匹配，待设备和会话验收' : '当前固件声明或会话无法确认参数适用' }}。
        </p>
        <p v-else-if="latest">此记录使用旧参数，保留原始计算结果。</p>
        <dl class="relative-values" data-testid="air-water-values">
          <div v-for="channel in soilChannels" :key="channel.key">
            <dt>{{ channel.label }} · {{ channel.position }}</dt>
            <dd>{{ reading(latest?.features.soil_w_rel_pct?.[channel.key], 2) }}</dd>
          </div>
        </dl>
        <div class="feature-grid" data-testid="air-water-trends">
          <div v-for="channel in soilChannels" :key="channel.key" class="feature-item">
            <strong>{{ channel.label }} 指数趋势</strong>
            <PlatformTrend :points="soilPoints(channel.key)" :color="channel.color" empty-label="缺少适用的相对指数数据" :chart-label="`${channel.label} Air–Water 相对湿润度指数（0–100），缺测、会话和参数版本变化处断线`" />
          </div>
        </div>
      </section>
      <p class="provisional-footnote">土壤指数仅供观测。IMU 初始方向使用前 10 个有效样本，采样为 1 Hz，标定修正尚未应用。</p>
    </div>
  </section>
</template>

<style scoped>
.provisional-body { padding: 12px 16px 16px; display: grid; gap: 12px; }
.provisional-tags { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 4px; }
.calibration-tag {
  color: var(--quality-uncalibrated-ink, var(--text-secondary));
  background: var(--quality-uncalibrated-bg, var(--surface-secondary));
  border-color: var(--quality-uncalibrated-border, var(--border));
}
.provisional-status-row { display: flex; align-items: center; gap: 6px 12px; flex-wrap: wrap; }
.provisional-status-row strong { font-size: 15px; font-weight: 600; }
.provisional-body :is(p, li, details, .provisional-status-row span:not(.source-badge), time) {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.provisional-status-row .provisional-stale {
  color: var(--quality-stale-ink, var(--text-secondary));
  background: var(--quality-stale-bg, var(--surface-secondary));
  border-color: var(--quality-stale-border, var(--border));
}
.provisional-time { margin-inline-start: auto; }
.provisional-time, .relative-values dd, .relative-index code { font-family: var(--font-data, monospace); }
.provisional-reasons { margin: 0; padding-left: 18px; }
.feature-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 208px), 1fr)); gap: 8px; }
.feature-item {
  min-width: 0;
  padding: 8px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface-subtle);
  font-variant-numeric: tabular-nums;
}
.feature-item > strong { display: block; font-size: 12px; font-weight: 600; color: var(--text-primary); margin-bottom: 4px; }
.provisional-body summary { cursor: pointer; font-weight: 500; color: var(--text-primary); }
.relative-index, .provisional-footnote { padding-top: 12px; border-top: 1px solid var(--border-subtle); }
.relative-index h3 { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; font-size: 14px; }
.relative-index h3 span { color: var(--text-secondary); font-size: 12px; font-weight: 400; }
.relative-values { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 8px 0; }
.relative-values div { border-inline-start: 2px solid var(--border); padding-inline-start: 8px; }
.relative-values dt { color: var(--text-muted); font-size: 12px; }
.relative-values dd { margin: 0; font-size: 17px; font-weight: 600; font-variant-numeric: tabular-nums; }
</style>
