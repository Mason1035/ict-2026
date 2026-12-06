<script setup lang="ts">
withDefaults(
  defineProps<{
    size?: number;
  }>(),
  { size: 36 },
);
</script>

<template>
  <svg
    class="brand-emblem"
    :width="size"
    :height="size"
    viewBox="0 0 64 64"
    fill="none"
    aria-hidden="true"
  >
    <rect
      x="2"
      y="2"
      width="60"
      height="60"
      rx="5"
      fill="#0f2035"
      stroke="currentColor"
      stroke-opacity="0.55"
      stroke-width="1.6"
    />
    <!-- Corner instrument calibration ticks -->
    <path
      d="M9 15.5V9h6.5M48.5 9H55v6.5M55 48.5V55h-6.5M15.5 55H9v-6.5"
      stroke="#56b0eb"
      stroke-width="1.6"
      stroke-linecap="square"
    />
    <!-- Azimuth & elevation reticle axes -->
    <path
      d="M12 32h40M32 11v42"
      stroke="#365c80"
      stroke-width="1"
      stroke-dasharray="2 3"
    />
    <!-- Topographic slope strata contour lines -->
    <path
      d="M11 45.5C18.5 39 23.2 23 32 23c8.8 0 13.5 16 21 22.5"
      stroke="#2d648a"
      stroke-width="1.5"
      stroke-linecap="round"
    />
    <path
      d="M14.5 49.5C21 42.5 25.2 29.5 32.5 29.5c7.3 0 11.5 13 17.5 20"
      stroke="#4da3d9"
      stroke-width="1.75"
      stroke-linecap="round"
    />
    <path
      d="M18.5 52.5c5-6 8.5-15.5 14-15.5s9 9.5 13.5 15.5"
      stroke="#96d7f7"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <!-- Scale graduations along baseline -->
    <path
      d="M16 53.5h32M20 51.5v2M26 51.5v2M32 50.5v3M38 51.5v2M44 51.5v2"
      stroke="#5a7f9e"
      stroke-width="1"
      stroke-linecap="square"
    />
    <!-- Crest sentinel monitoring target reticle -->
    <circle cx="32" cy="23" r="5.4" stroke="#e5b244" stroke-width="1.4" />
    <circle cx="32" cy="23" r="2.1" fill="#f2c86b" />
    <path
      d="M32 13.2v3.6M32 26.8v3.4M22.4 23h3.6M38 23h3.6"
      stroke="#e5b244"
      stroke-width="1.2"
      stroke-linecap="square"
    />
  </svg>
</template>

<style scoped>
.brand-emblem {
  display: block;
  flex-shrink: 0;
  color: #4a78a0;
}
</style>
