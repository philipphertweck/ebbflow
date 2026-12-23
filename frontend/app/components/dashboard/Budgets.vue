<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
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
  const names = new Map(categories.value.map(c => [c.id, categoryName(t, c)]))
  return closestBudgets(budgets.value?.items ?? []).map(item => ({
    ...item,
    name: names.get(item.category_id) ?? '',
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
    <div class="space-y-3">
      <BudgetRow
        :name="t('budgets.total')"
        :amount="budgets.amount"
        :spent="budgets.spent"
        :remaining="budgets.remaining"
        :currency="budgets.currency"
      />
      <ul class="space-y-3 border-t border-line pt-3">
        <li v-for="row in closest" :key="row.category_id">
          <BudgetRow
            :name="row.name"
            :amount="row.amount"
            :spent="row.spent"
            :remaining="row.remaining"
            :currency="budgets.currency"
            :to="row.to"
          />
        </li>
      </ul>
    </div>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('budgets.title')"
    :failed="!!error"
    :text="budgets ? t('budgets.empty') : undefined"
    :link="budgets ? { to: '/budgets', text: t('dashboard.addBudget') } : undefined"
  />
</template>
