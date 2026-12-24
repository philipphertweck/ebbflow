<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t } = useI18n()
const { data: months, error } = useDashMonths()
const list = computed(() => months.value?.months ?? [])
const { select } = useMonth(list)
</script>

<template>
  <Block v-if="month && list.length" :title="t('dashboard.block.months')">
    <MonthBars :months="list" :currency="currency" :selected="month" @select="select" />
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.months')"
    :failed="!!error"
    :keys="['dash-months']"
    :text="months ? t('transactions.empty') : undefined"
    :link="months ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
