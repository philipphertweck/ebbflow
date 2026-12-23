<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data, error } = useFetch<TransactionPage>('/api/transactions', {
  key: 'dash-uncategorized', query: { uncategorized: true, limit: 1 }
})
</script>

<template>
  <Tile
    v-if="data"
    :title="t('dashboard.block.uncategorized')"
    :value="data.total.toLocaleString(intlLocale(locale))"
    :note="t(data.total ? 'dashboard.toSort' : 'dashboard.allSorted')"
    icon="i-lucide-tag"
    tone="peach"
    :to="{ path: '/transactions', query: { category: 'none' } }"
    data-testid="tile-uncategorized"
  />
  <DashboardEmpty v-else :title="t('dashboard.block.uncategorized')" :failed="!!error" :keys="['dash-uncategorized']" />
</template>
