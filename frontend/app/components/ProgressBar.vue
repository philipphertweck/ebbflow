<script setup lang="ts">
// percent may exceed 100: the bar is then full.
const props = defineProps<{ percent: number, label: string, valueText: string, barClass: string }>()
const width = computed(() => Math.min(100, Math.max(0, props.percent)))
</script>

<template>
  <div
    class="h-2 overflow-hidden rounded-xs bg-line"
    role="progressbar"
    :aria-label="label"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.floor(width)"
    :aria-valuetext="valueText"
  >
    <div class="h-full rounded-xs" :class="barClass" :style="{ width: `${width}%` }" />
  </div>
</template>
