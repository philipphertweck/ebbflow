<script setup lang="ts">
const { data: health } = await useFetch<HealthResponse | null>('/api/health', {
  // Only 200 and 503 carry a HealthResponse body; anything else (e.g. 502) means "no backend".
  ignoreResponseError: true,
  onResponse({ response }) {
    if (![200, 503].includes(response.status)) response._data = null
  }
})
const { t } = useI18n()
const label = computed(() => healthLabel(t, health.value ?? null))
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">Ebbflow</h1>
    <UAlert :color="label.tone" :title="label.text" />
  </UContainer>
</template>
