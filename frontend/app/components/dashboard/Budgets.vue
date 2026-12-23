<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import BudgetRing from './BudgetRing.vue'
import DashboardEmpty from './Empty.vue'

const props = defineProps<BlockProps>()
const { t } = useI18n()
const route = useRoute()
const { data: categories } = useDashCategories()
const { data: budgets, error } = useFetch<BudgetsOut>('/api/budgets', {
  key: computed(() => `dash-budgets-${props.month ?? ''}`),
  query: computed(() => (props.month ? { month: props.month } : {}))
})

const closest = computed(() => {
  const byId = new Map(categories.value.map(c => [c.id, c]))
  // Below the ring of a medium block there is room for two.
  return closestBudgets(budgets.value?.items ?? [], props.width === 'm' ? 2 : 3).map(item => ({
    ...item,
    category: byId.get(item.category_id),
    name: byId.has(item.category_id) ? categoryName(t, byId.get(item.category_id)!) : '',
    to: { path: '/transactions', query: { category: String(item.category_id), ...monthRange(budgets.value!.month) } }
  }))
})
const all = computed(() => ({
  to: { path: '/budgets', query: route.query.month ? { month: props.month } : {} },
  text: t('budgets.all')
}))
</script>

<template>
  <Block v-if="budgets?.items.length" :title="t('budgets.title')" :link="all" data-testid="budget-block">
    <!-- The rows stand beside the ring in a wide block, else below it. -->
    <div class="@container">
      <div class="flex flex-col gap-4 @md:flex-row @md:items-center">
        <BudgetRing
          class="shrink-0"
          :amount="budgets.amount"
          :spent="budgets.spent"
          :remaining="budgets.remaining"
          :currency="budgets.currency"
          :month="budgets.month"
        />
        <ul class="min-w-0 flex-1 space-y-3">
          <li v-for="row in closest" :key="row.category_id">
            <BudgetRow
              :name="row.name"
              :category="row.category"
              :amount="row.amount"
              :spent="row.spent"
              :remaining="row.remaining"
              :currency="budgets.currency"
              :to="row.to"
            />
          </li>
        </ul>
      </div>
    </div>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('budgets.title')"
    :failed="!!error"
    :keys="[`dash-budgets-${month ?? ''}`]"
    :text="budgets ? t('budgets.empty') : undefined"
    :link="budgets ? { to: '/budgets', text: t('dashboard.addBudget') } : undefined"
  />
</template>
