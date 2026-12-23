<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const SHOWN = 3
defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: goals, error } = useFetch<GoalOut[]>('/api/goals', { key: 'dash-goals' })

const rows = computed(() => (goals.value ?? []).map((g) => {
  const money = (amount: string) => formatMoney(amount, g.currency, locale.value)
  const state = g.state === 'open' ? '' : t(`goals.state.${g.state}`)
  return {
    ...g,
    value: g.saved === null ? '–' : money(g.saved),
    of: t('dashboard.goalOf', { target: money(g.target) }),
    state,
    text: g.saved === null
      ? t('goals.targetOnly', { target: money(g.target) })
      : t('goals.savedOf', { saved: money(g.saved), target: money(g.target) })
  }
}))
</script>

<template>
  <Tile
    v-if="rows.length === 1"
    :title="rows[0]!.name"
    :value="rows[0]!.value"
    :note="[rows[0]!.of, rows[0]!.percent === null ? '' : `(${rows[0]!.percent} %)`, rows[0]!.state].filter(Boolean).join(' ')"
    icon="i-lucide-target"
    tone="lemon"
    to="/budgets"
  />
  <section v-else-if="rows.length" class="min-w-0 rounded-md bg-tile-lemon p-4 text-ink sm:p-[22px] lg:max-xl:p-4">
    <h2 class="mb-2 text-[16px] font-semibold">
      <NuxtLink to="/budgets" class="hover:underline">{{ t('goals.title') }}</NuxtLink>
    </h2>
    <ul class="space-y-2">
      <li v-for="row in rows.slice(0, SHOWN)" :key="row.id" class="space-y-1 text-sm">
        <p class="break-words font-semibold">{{ row.name }}</p>
        <ProgressBar v-if="row.percent !== null" :percent="row.percent" :label="row.name" :value-text="row.text" bar-class="bg-ink" />
        <p class="break-words">{{ row.text }}<template v-if="row.state">, {{ row.state }}</template></p>
      </li>
    </ul>
    <NuxtLink v-if="rows.length > SHOWN" to="/budgets" class="mt-2 inline-block text-sm font-bold underline">
      {{ t('dashboard.moreGoals', rows.length - SHOWN) }}
    </NuxtLink>
  </section>
  <DashboardEmpty
    v-else
    :title="t('goals.title')"
    :failed="!!error"
    :text="goals ? t('goals.empty') : undefined"
    :link="goals ? { to: '/budgets', text: t('goals.add') } : undefined"
  />
</template>
