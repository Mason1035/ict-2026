<script setup lang="ts">
import { computed, ref } from "vue";
import { dateTime, reading } from "./types";

const props = defineProps<{
  points: { time: string; score: number | null }[];
  color: string;
  emptyLabel?: string;
  chartLabel?: string;
  range?: [number, number];
  unit?: string;
  decimals?: number;
}>();
const cursor = ref<number | null>(null);
const extent = computed(() => props.range ?? [0, 100]);
const ticks = computed(() => {
  if (props.unit && !props.range) return [];
  const [min, max] = extent.value;
  const format = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: props.decimals ?? 0 });
  return [max, (max + min) / 2, min].map(value => format.format(value));
});
const points = computed(() => {
  const [minimum, maximum] = extent.value;
  const start = Date.parse(props.points[0]?.time ?? "");
  const duration = Date.parse(props.points.at(-1)?.time ?? "") - start;
  return props.points.map(point => ({
    ...point,
    x: duration > 0 ? 6 + (Date.parse(point.time) - start) / duration * 308 : 160,
    y: point.score == null || !Number.isFinite(point.score) ? null : 94 - (point.score - minimum) / (maximum - minimum) * 88,
  }));
});
const line = computed(() => points.value.map((point, index) => {
  if (point.y == null) return "";
  const previous = points.value[index - 1];
  return `${previous?.y == null ? "M" : "L"}${point.x.toFixed(2)},${point.y.toFixed(2)}`;
}).join(" "));
const singlePoints = computed(() => points.value.flatMap((point, index, all) =>
  point.y != null && all[index - 1]?.y == null && all[index + 1]?.y == null ? [{ x: point.x, y: point.y, index }] : []));
const current = computed(() => cursor.value == null ? null : points.value[Math.min(cursor.value, points.value.length - 1)]);
const hasScores = computed(() => points.value.some(point => point.y != null));
const stamp = (value: string | undefined) => value ? new Date(value).toLocaleTimeString("zh-CN", { hour12: false }) : "—";

function track(event: PointerEvent) {
  const box = (event.currentTarget as SVGElement).getBoundingClientRect();
  const x = (event.clientX - box.left) / box.width * 320;
  let nearest = 0;
  points.value.forEach((point, index) => {
    if (Math.abs(point.x - x) < Math.abs(points.value[nearest].x - x)) nearest = index;
  });
  cursor.value = nearest;
}
function step(offset: number) {
  const index = cursor.value ?? points.value.length - 1;
  cursor.value = Math.max(0, Math.min(points.value.length - 1, index + offset));
}
</script>

<template>
  <div class="risk-chart platform-chart">
    <div class="chart-axis" aria-hidden="true"><span v-for="(tick, index) in ticks" :key="index">{{ tick }}</span></div>
    <svg viewBox="0 0 320 100" preserveAspectRatio="none" role="img"
      :aria-label="chartLabel || '后端保存的风险历史趋势，缺测处断线'"
      :tabindex="hasScores ? 0 : undefined"
      @pointermove="track" @pointerleave="cursor = null" @blur="cursor = null"
      @focus="step(0)" @keydown.left.prevent="step(-1)" @keydown.right.prevent="step(1)">
      <path d="M0 6H320 M0 50H320 M0 94H320" stroke="var(--border)" stroke-dasharray="3 4" fill="none" />
      <path :d="line" :stroke="color" stroke-width="2" fill="none" vector-effect="non-scaling-stroke" stroke-linejoin="round" />
      <circle v-for="point in singlePoints" :key="point.index" :cx="point.x" :cy="point.y" r="2.5" :fill="color" />
      <template v-if="current && hasScores">
        <path :d="`M${current.x} 0V100`" stroke="var(--text-muted)" stroke-dasharray="3 3" />
        <circle v-if="current.y != null" :cx="current.x" :cy="current.y" r="3" :fill="color" />
      </template>
    </svg>
    <div v-if="!hasScores" class="chart-empty">{{ emptyLabel || (points.length ? '尚无已标定的风险分数' : '等待后端采样') }}</div>
    <div v-if="current && hasScores" class="chart-tooltip">{{ dateTime(current.time) }}<strong>{{ reading(current.score, decimals) }}{{ current.score != null && unit ? ` ${unit}` : '' }}</strong></div>
    <div class="chart-time"><span>{{ stamp(points[0]?.time) }}</span><span>{{ unit ? `入库时间 / ${unit}` : '入库时间' }}</span><span>{{ stamp(points.at(-1)?.time) }}</span></div>
  </div>
</template>
