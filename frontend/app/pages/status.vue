<script setup lang="ts">
const { health } = await useHealth()
const { t } = useI18n()
useHead({ title: () => t('nav.status') })
const label = computed(() => healthLabel(t, health.value ?? null))
</script>

<template>
  <div>
    <PageHeader :title="t('nav.status')" />
    <UAlert :color="label.tone" :title="label.text" />
  </div>
</template>
