<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { ArrowLeft, Clock3, RefreshCw } from "lucide-vue-next";
import BrandMark from "../components/BrandMark.vue";
import CloudPanel from "./CloudPanel.vue";
import { api } from "./api";
import { dateTime, type CloudSnapshot, type CloudStatus, type Dashboard, type Health } from "./types";
import { showcaseCatalog } from "./showcase";

const status = ref<CloudStatus>();
const snapshot = ref<CloudSnapshot>();
const updatedAt = ref<string>();
const connection = ref<"loading" | "online" | "offline">("loading");
let controller: AbortController | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;

function cancel() {
  clearTimeout(timer);
  controller?.abort();
}
async function refresh() {
  cancel();
  if (document.hidden) return;
  controller = new AbortController();
  const { signal } = controller;
  try {
    const [health, dashboard] = await Promise.all([
      api.get<Health>("/health", signal),
      api.get<Dashboard>("/dashboard?include_cloud=true", signal),
    ]);
    if (signal.aborted) return;
    status.value = health.cloud;
    snapshot.value = dashboard.cloud;
    updatedAt.value = new Date().toISOString();
    connection.value = "online";
  } catch {
    if (signal.aborted) return;
    status.value = snapshot.value = undefined;
    connection.value = "offline";
  } finally {
    if (!signal.aborted) timer = setTimeout(refresh, 4000);
  }
}
onMounted(() => { void refresh(); document.addEventListener("visibilitychange", refresh); });
onBeforeUnmount(() => { cancel(); document.removeEventListener("visibilitychange", refresh); });
</script>

<template>
  <div class="platform-shell">
    <header class="platform-masthead">
      <a class="platform-brand" href="/">
        <BrandMark :size="40" />
        <span class="platform-brand-copy"><strong>智哨防灾</strong><small>多模态地质灾害监测科研平台</small></span>
      </a>
      <div class="platform-masthead-tools"><a href="/" class="secondary-button"><ArrowLeft :size="16" />返回监测平台</a></div>
    </header>
    <div class="platform-workspace">
      <main>
        <div class="platform-page-heading">
          <div>
            <h1>云服务与四站观测</h1>
            <p>仅归档演示站的遥测摘要，现场数据与网关密钥不参与同步。</p>
          </div>
          <div class="platform-updated" v-if="updatedAt"><Clock3 :size="17" />
            <div><span>上次成功读取</span><time :datetime="updatedAt">{{ dateTime(updatedAt) }}</time></div>
          </div>
        </div>
        <p v-if="connection === 'loading'" class="backend-alert neutral" role="status">正在获取四站读数…</p>
        <div v-else-if="connection === 'offline'" class="backend-alert" role="alert">
          <span>读取失败，已清空读数。请检查网络和监测平台的连接设置。</span>
          <button type="button" class="secondary-button" @click="refresh"><RefreshCw :size="14" />重试</button>
        </div>
        <CloudPanel v-else :status="status" :snapshot="snapshot" :catalog="showcaseCatalog" @refresh="refresh" />
      </main>
    </div>
  </div>
</template>

<style>
/* Keep the public site's warm palette local to this independent entry. */
:root {
  --background: #efe9d6;
  --surface: #fbf8ef;
  --surface-secondary: #e8e0ca;
  --surface-subtle: #f4efe0;
  --text-primary: #151c2f;
  --text-secondary: #3e475e;
  --text-muted: #565f73;
  --border: #c5bba0;
  --border-subtle: #dfd7c0;
  --accent: #122b7d;
  --accent-soft: #e5eaf5;
  --accent-border: #8495c9;
  --masthead-bg: #122354;
  --masthead-ink: #faf6eb;
  --masthead-border: #2a407e;
}
.platform-shell .platform-workspace main { margin-inline: auto; }
</style>
