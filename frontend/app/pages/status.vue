<script setup lang="ts">
const { health } = await useHealth()
const { t } = useI18n()
const label = computed(() => healthLabel(t, health.value ?? null))
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">Ebbflow</h1>
    <UAlert :color="label.tone" :title="label.text" />
  </UContainer>
</template>
