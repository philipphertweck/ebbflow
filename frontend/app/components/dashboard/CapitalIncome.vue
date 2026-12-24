<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const props = defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data, error } = useFetch<CapitalIncomeOut>('/api/capital-income', { key: 'dash-capital-income' })

const money = (amount: string) => formatMoney(amount, data.value?.currency ?? props.currency, locale.value)
const note = computed(() => data.value
  ? [
      t('dashboard.withheld', { tax: money(data.value.tax) }),
      data.value.unknown_tax ? t('capital.unknownIncome', data.value.unknown_tax) : '',
      data.value.unknown_other_tax ? t('capital.unknownSales', data.value.unknown_other_tax) : ''
    ].filter(Boolean).join(' ')
  : '')
</script>

<template>
  <Tile
    v-if="data?.accounts.length"
    :title="t('dashboard.capitalTitle', { year: data.year })"
    :value="money(data.received)"
    :note="note"
    icon="i-lucide-trending-up"
    tone="mint"
    to="/capital-income"
  />
  <DashboardEmpty
    v-else
    :title="t('capital.title')"
    :failed="!!error"
    :keys="['dash-capital-income']"
    :text="data ? t('capital.empty', { year: data.year }) : undefined"
    :link="data ? { to: '/capital-income', text: t('capital.title') } : undefined"
  />
</template>
