<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

// Three blocks: every regular expense, or those of one built-in category.
const KINDS = {
  subscriptions: { category: 'entertainment', tone: 'sky' },
  insurances: { category: 'insurance', tone: 'mint' },
  contracts: { category: null, tone: 'panel' }
} as const

const props = defineProps<BlockProps>()
const { t, locale } = useI18n()
const kind = computed(() => KINDS[props.type as keyof typeof KINDS])
const { data: recurring, error: recurringError } = useDashRecurring()
const { data: categories, error: categoriesError } = useDashCategories()

const items = computed(() => {
  const key = kind.value.category
  const id = key ? categories.value.find(c => c.key === key)?.id : null
  return (recurring.value?.items ?? []).filter(i => !i.dismissed && i.direction === 'out'
    && i.currency === props.currency && (!key || i.category_id === id))
})
const failed = computed(() => !!(recurringError.value || (kind.value.category && categoriesError.value)))
const total = computed(() => formatMoney(negate(sumMoney(items.value.map(i => i.monthly_amount))), props.currency, locale.value))
</script>

<template>
  <Tile
    v-if="items.length && !failed"
    :title="t(`dashboard.count.${type}`, items.length)"
    :value="total"
    :note="t('dashboard.perMonth')"
    icon="i-lucide-repeat"
    :tone="kind.tone"
    to="/contracts"
    :data-testid="`tile-${type}`"
  />
  <DashboardEmpty
    v-else
    :title="t(`dashboard.block.${type}`)"
    :failed="failed"
    :keys="['dash-recurring', 'dash-categories']"
    :text="recurring ? t(`dashboard.none.${type}`) : undefined"
    :link="recurring ? { to: '/contracts', text: t('forecast.contracts') } : undefined"
  />
</template>
