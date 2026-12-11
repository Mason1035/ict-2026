<script setup lang="ts">
import { BellOff, VolumeX } from "lucide-vue-next";
import { computed, onMounted, onUnmounted, ref } from "vue";

type AlarmStatus = "sounding" | "pending" | "muted" | "offline" | "timeout";
type Alarm = {
  site: string;
  gateway: string;
  device: string;
  episode: string;
  status: AlarmStatus;
};
const props = defineProps<{ site: string; gateway: string; device: string }>();
const path = "/api/v1/edge/field-alarms";
const alarms = ref<Alarm[]>([]);
const unavailable = ref(false);
const sending = ref<Alarm>();
const awaitingReceipt = ref<Alarm>();
const failure = ref<{ alarm: Alarm; message: string }>();
const current = computed(() =>
  alarms.value.find((alarm) =>
    alarm.site === props.site && alarm.gateway === props.gateway && alarm.device === props.device,
  ),
);
function sameAlarm(a?: Alarm, b?: Alarm) {
  return !!a && !!b && a.site === b.site && a.gateway === b.gateway &&
    a.device === b.device && a.episode === b.episode;
}
const phase = computed(() => {
  const alarm = current.value;
  if (!alarm) return;
  if (unavailable.value) return "stale";
  if (sameAlarm(sending.value, alarm) || sameAlarm(awaitingReceipt.value, alarm)) return "pending";
  return alarm.status;
});
const muted = computed(() => phase.value === "muted");
const blinking = computed(() => phase.value === "sounding" || phase.value === "pending" || phase.value === "timeout");
const canMute = computed(() => !sending.value && (phase.value === "sounding" || phase.value === "timeout"));
const views = {
  sounding: ["现场告警", "主板蜂鸣器正在响", "云端已收到告警。可在此关闭现场蜂鸣器。", "立即消音"],
  pending: ["正在请求消音", "等待主板确认", "收到主板回执后，警灯停止闪烁。", "确认中…"],
  muted: ["告警仍有效", "主板已消音", "云端已收到主板回执，请继续查看现场情况。", "已消音"],
  offline: ["连接中断", "主板或网关离线", "恢复连接后可查看蜂鸣器状态。", "暂不可消音"],
  timeout: ["现场告警", "消音未获主板确认", "现场蜂鸣器可能仍在响，可以重试消音。", "重试消音"],
  stale: ["连接中断", "暂无法确认蜂鸣器状态", "系统正在重新连接云端。", "暂不可消音"],
} as const;
const view = computed(() => phase.value ? views[phase.value] : undefined);
const error = computed(() => sameAlarm(failure.value?.alarm, current.value) ? failure.value?.message : undefined);
let timer: number;
let poll: AbortController | undefined;
let muteRequest: AbortController | undefined;

async function refresh(replace = false) {
  if (poll && !replace) return;
  poll?.abort();
  const token = sessionStorage.getItem("edgeSession");
  if (!token) {
    alarms.value = [];
    unavailable.value = false;
    return;
  }
  const request = new AbortController();
  poll = request;
  try {
    const response = await fetch(path, {
      headers: { Authorization: "Bearer " + token },
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(6000)]),
      cache: "no-store",
    });
    if (request.signal.aborted) return;
    if (response.status === 401 || response.status === 403) {
      alarms.value = [];
      awaitingReceipt.value = undefined;
      unavailable.value = false;
      return;
    }
    if (!response.ok) throw Error();
    const { items }: { items: Alarm[] } = await response.json();
    if (request.signal.aborted) return;
    alarms.value = items;
    // The POST can finish just before the next poll sees the pending state.
    if (awaitingReceipt.value && !items.some((alarm) =>
      sameAlarm(alarm, awaitingReceipt.value) && alarm.status === "sounding",
    )) awaitingReceipt.value = undefined;
    if (failure.value && !items.some((alarm) =>
      sameAlarm(alarm, failure.value?.alarm) && (alarm.status === "sounding" || alarm.status === "timeout"),
    )) failure.value = undefined;
    unavailable.value = false;
  } catch {
    if (!request.signal.aborted) unavailable.value = true;
  } finally {
    if (poll === request) poll = undefined;
  }
}

async function mute() {
  const alarm = current.value;
  const token = sessionStorage.getItem("edgeSession");
  if (!alarm || !canMute.value || !token) return;
  sending.value = alarm;
  failure.value = undefined;
  const request = new AbortController();
  muteRequest = request;
  const unconfirmed = "消音请求未获云端确认，请查看状态后重试。";
  try {
    const response = await fetch(
      `${path}/${encodeURIComponent(alarm.gateway)}/${encodeURIComponent(alarm.device)}/mute`,
      {
        method: "POST",
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
        body: JSON.stringify({ episode: alarm.episode }),
        signal: AbortSignal.any([request.signal, AbortSignal.timeout(6000)]),
      },
    );
    if (response.status === 202) awaitingReceipt.value = alarm;
    else if (response.status === 401 || response.status === 403) {
      throw Error("当前会话没有消音权限，请重新登录。");
    } else if (response.status === 409) throw Error("告警状态已变化，正在刷新。");
    else throw Error(unconfirmed);
  } catch (cause) {
    if (!request.signal.aborted) {
      failure.value = {
        alarm,
        message: cause instanceof Error && cause.name === "Error" ? cause.message : unconfirmed,
      };
    }
  } finally {
    muteRequest = undefined;
    sending.value = undefined;
    if (!request.signal.aborted) void refresh(true);
  }
}

onMounted(() => {
  void refresh();
  timer = window.setInterval(() => void refresh(), 2000);
});
onUnmounted(() => {
  window.clearInterval(timer);
  poll?.abort();
  muteRequest?.abort();
});
</script>

<template>
  <div class="field-buzzer-live" aria-live="polite" aria-atomic="true">
    <div v-if="view" class="field-buzzer" :data-phase="phase">
      <div v-if="!muted" class="field-beacon-frame" :class="{ 'is-sweeping': blinking }" aria-hidden="true">
        <div class="field-beacon-sweep"></div>
        <div class="field-beacon-corners"></div>
      </div>
      <div class="field-beacon-symbol" aria-hidden="true">
        <BellOff v-if="muted" :size="30" />
        <span v-else class="field-beacon-lamp" :class="{ 'is-pulsing': blinking }"><i></i></span>
      </div>
      <div class="field-buzzer-copy">
        <strong class="field-buzzer-status">{{ view[0] }}</strong>
        <h2>{{ view[1] }}</h2>
        <p>{{ view[2] }}</p>
        <p v-if="error">{{ error }}</p>
      </div>
      <button type="button" :aria-disabled="!canMute" @click="mute">
        <VolumeX :size="18" aria-hidden="true" /> {{ view[3] }}
      </button>
    </div>
  </div>
</template>

<style scoped>
@property --field-beacon-angle {
  syntax: "<angle>";
  inherits: false;
  initial-value: 0deg;
}

.field-buzzer {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0,1fr) auto;
  align-items: center;
  gap: clamp(12px,2.2vw,22px);
  margin: 16px 0;
  padding: clamp(16px,2.8vw,27px);
  border: 1px solid #a8383d;
  border-radius: 10px;
  background: radial-gradient(ellipse at left center,#63161e,transparent 67%),#310d17;
  color: #fff5f2;
  box-shadow: 0 2px 12px #e7262940;
}

.field-buzzer::after {
  content: "";
  position: absolute;
  inset: auto 0 0;
  height: 4px;
  border-radius: 0 0 9px 9px;
  background: repeating-linear-gradient(130deg,#f64a42 0 9px,#711c2b 9px 18px);
}

.field-beacon-frame {
  position: fixed;
  z-index: 1000;
  inset: 0;
  border: 2px solid #ff393f;
  box-shadow: inset 0 0 12px #ff312d,inset 0 0 35px #fb312b9c;
  opacity: .64;
  pointer-events: none;
}

.field-beacon-frame.is-sweeping, .field-beacon-lamp.is-pulsing::before {
  animation: field-beacon-pulse 2.2s ease-in-out infinite;
}

.field-beacon-sweep {
  position: absolute;
  inset: -2px;
  padding: 6px;
  -webkit-mask: linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);
  mask: linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  background: conic-gradient(from var(--field-beacon-angle),transparent 0deg 241deg,#ff302f 299deg,#ff7954 331deg,#fff1bf 347deg,#ff302f 353deg,transparent 360deg);
}

.is-sweeping .field-beacon-sweep {
  animation: field-beacon-sweep 2.2s linear infinite;
}

.field-beacon-corners {
  position: absolute;
  inset: 8px;
  background: conic-gradient(from 90deg at 2px 2px,transparent 90deg,#ffc39d 0) top left,conic-gradient(from 180deg at calc(100% - 2px) 2px,transparent 90deg,#ffc39d 0) top right,conic-gradient(from 0deg at 2px calc(100% - 2px),transparent 90deg,#ffc39d 0) bottom left,conic-gradient(from 270deg at calc(100% - 2px) calc(100% - 2px),transparent 90deg,#ffc39d 0) bottom right;
  background-size: 16px 16px;
  background-repeat: no-repeat;
}

@keyframes field-beacon-sweep {
  to {
    --field-beacon-angle: 360deg;
  }
}

@keyframes field-beacon-pulse {
  0%, to {
    opacity: .5;
  }
  45%, 59% {
    opacity: .96;
  }
}

.field-beacon-symbol {
  display: grid;
  place-items: center;
  width: 76px;
  height: 76px;
}

.field-beacon-lamp {
  position: relative;
  display: grid;
  place-items: center;
}

.field-beacon-lamp::before {
  content: "";
  position: absolute;
  inset: -28px;
  background: radial-gradient(ellipse,#ff7962 0%,#ff252560 38%,transparent 70%);
  opacity: .75;
}

.field-beacon-lamp i {
  position: relative;
  width: 33px;
  height: 29px;
  border: 1px solid #ff9983;
  border-radius: 14px 14px 4px 4px;
  background: linear-gradient(90deg,transparent 14%,#ffd5b099 22%,transparent 27% 38%,#fbb4a246 42%,transparent 49%),repeating-linear-gradient(0deg,#88142542 0 1px,transparent 1px 4px),radial-gradient(ellipse at 55% 40%,#fff2be,#ff6e4b 41%,#db152c 73%,#a50f24);
  box-shadow: 0 0 15px #ff5036cf,inset 0 -4px 7px #960f30;
}

.field-beacon-lamp i::after {
  content: "";
  position: absolute;
  inset: auto -5px -7px;
  height: 8px;
  border: 1px solid #f09386;
  border-radius: 3px;
  background: linear-gradient(#74303c,#380f1b);
}

.field-buzzer-copy h2 {
  margin: 3px 0 0;
  font-size: clamp(19px,3.15vw,29px);
}

.field-buzzer-copy p {
  margin: 4px 0 0;
  color: #f8ccc7;
}

.field-buzzer-status {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #ffb4a6;
  font-size: 12px;
  letter-spacing: .08em;
}

.field-buzzer-status::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 7px currentColor;
}

.field-buzzer button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 44px;
  padding: 9px 17px;
  border: 1px solid #ffb6a6;
  border-radius: 7px;
  background: #ffe3db;
  color: #691522;
  font: inherit;
  font-weight: 650;
}

.field-buzzer button[aria-disabled=false] {
  cursor: pointer;
}

.field-buzzer button[aria-disabled=false]:hover {
  background: #fff5ef;
}

.field-buzzer button[aria-disabled=true] {
  opacity: .7;
}

.field-buzzer[data-phase=muted] {
  border-color: #d5ad6c;
  background: #fff5dc;
  color: #614019;
  box-shadow: none;
}

.field-buzzer[data-phase=muted]::after {
  content: none;
}

.field-buzzer[data-phase=muted] :is(p, .field-buzzer-status) {
  color: #614019;
}

.field-buzzer[data-phase=muted] .field-buzzer-status::before {
  box-shadow: none;
}

.field-buzzer[data-phase=muted] button {
  border-color: #d5ad6c;
  background: #fff5dc;
  color: #614019;
  opacity: 1;
}

@media (max-width:600px) {
  .field-buzzer {
    grid-template-columns: auto minmax(0,1fr);
  }
  .field-buzzer button {
    grid-column: 2;
    justify-self: start;
  }
  .field-beacon-symbol {
    width: 49px;
    height: 49px;
    align-self: start;
  }
}

@media (prefers-reduced-motion:reduce) {
  .field-beacon-frame.is-sweeping, .is-sweeping .field-beacon-sweep, .field-beacon-lamp.is-pulsing::before {
    animation: none;
  }
}
</style>
