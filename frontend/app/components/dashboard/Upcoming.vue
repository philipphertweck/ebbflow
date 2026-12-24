<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const props = defineProps<BlockProps>()
const { t } = useI18n()
const { data: forecast, error: forecastError } = useDashForecast()
const { data: accounts, error: accountsError } = useDashAccounts()

const rows = computed(() => forecast.value
  ? boardRows(forecast.value, accounts.value).slice(0, props.width === 'xl' || props.width === 'full' ? 8 : 5)
  : [])
</script>

<template>
  <Block v-if="rows.length && !accountsError" flush :title="t('dashboard.block.upcoming')" :link="{ to: '/forecast', text: t('forecast.title') }">
    <PaymentsBoard :rows="rows" :currency="forecast!.currency" />
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.upcoming')"
    :failed="!!(forecastError || accountsError)"
    :keys="['dash-forecast', 'dash-accounts']"
    :text="forecast ? t('forecast.noUpcoming') : undefined"
    :link="forecast ? { to: '/contracts', text: t('forecast.contracts') } : undefined"
  />
</template>
