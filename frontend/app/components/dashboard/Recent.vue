<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data, error } = useFetch<TransactionPage>('/api/transactions', { key: 'dash-recent', query: { limit: 5 } })
</script>

<template>
  <Block v-if="data?.items.length" flush :title="t('dashboard.block.recent')" :link="{ to: '/transactions', text: t('transactions.title') }">
    <ul data-testid="recent-list">
      <li v-for="row in data.items" :key="row.id" class="flex min-h-[50px] items-center gap-3 border-t border-line px-4 py-1 sm:px-[22px]">
        <span class="w-12 shrink-0">{{ formatDayMonth(row.booking_date, locale) }}</span>
        <span class="min-w-0 flex-1 font-semibold wrap-anywhere">{{ row.counterparty_name || row.purpose || '–' }}</span>
        <span class="font-bold whitespace-nowrap" :class="{ 'text-pos': toCents(row.amount) > 0n }">
          {{ formatGain(row.amount, row.currency, locale) }}
        </span>
      </li>
    </ul>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.recent')"
    :failed="!!error"
    :keys="['dash-recent']"
    :text="data ? t('transactions.empty') : undefined"
    :link="data ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
