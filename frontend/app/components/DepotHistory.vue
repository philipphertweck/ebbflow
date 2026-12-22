<script setup lang="ts">
const props = defineProps<{ accountId: number, name: string, syncedAt: string }>()
const { t } = useI18n()

// An extra: the depot page works without it.
const { data } = await useFetch<BalancesOut>('/api/overview/balances', {
  query: { account_id: props.accountId, days: 365 }
})

const PERIODS = [{ days: 92, label: 'overview.months3' }, { days: 365, label: 'overview.months12' }]
const days = ref(365)
const curve = computed(() => depotCurve(data.value?.points ?? [], data.value?.complete_from ?? null, props.syncedAt))
const points = computed(() => curve.value.slice(-days.value))
</script>

<template>
  <div v-if="data && points.length" class="my-4" data-testid="depot-history">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h3 class="text-sm text-muted">{{ t('depot.history') }}</h3>
      <div class="flex gap-1">
        <UButton
          v-for="p in PERIODS"
          :key="p.days"
          size="sm"
          color="neutral"
          :variant="days === p.days ? 'solid' : 'outline'"
          :aria-pressed="days === p.days"
          @click="days = p.days"
        >
          {{ t(p.label) }}
        </UButton>
      </div>
    </div>
    <BalanceChart :points="points" :currency="data.currency" :label="t('depot.historyChart', { name })" />
  </div>
</template>
