<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const SHOWN = 3
const props = defineProps<BlockProps>()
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
// A narrow block is one tile: the goal that is due first, else the first one.
const single = computed(() => props.width === 's' || rows.value.length === 1
  ? [...rows.value].sort((a, b) => (a.target_date ?? '9').localeCompare(b.target_date ?? '9'))[0]
  : undefined)
const note = computed(() => [
  single.value?.of,
  single.value?.state,
  rows.value.length > 1 ? t('dashboard.andMoreGoals', rows.value.length - 1) : ''
].filter(Boolean).join(' '))
</script>

<template>
  <Tile
    v-if="single"
    :title="single.name"
    :value="single.value"
    :note="note"
    icon="i-lucide-target"
    tone="lemon"
    to="/budgets"
  />
  <section v-else-if="rows.length" class="min-w-0 rounded-md bg-tile-lemon p-4 text-ink sm:p-[22px] lg:max-xl:p-4">
    <h2 class="mb-2 text-[16px] font-semibold">
      <NuxtLink to="/budgets" class="touch-link hover:underline">{{ t('goals.title') }}</NuxtLink>
    </h2>
    <ul class="space-y-2">
      <li v-for="row in rows.slice(0, SHOWN)" :key="row.id" class="space-y-1 text-sm">
        <p class="break-words font-semibold">{{ row.name }}</p>
        <ProgressBar v-if="row.percent !== null" :percent="row.percent" :label="row.name" :value-text="row.text" bar-class="bg-ink" />
        <p class="break-words">{{ row.text }}<template v-if="row.state">, {{ row.state }}</template></p>
      </li>
    </ul>
    <NuxtLink v-if="rows.length > SHOWN" to="/budgets" class="touch-link mt-2 inline-block text-sm font-bold underline">
      {{ t('dashboard.moreGoals', rows.length - SHOWN) }}
    </NuxtLink>
  </section>
  <DashboardEmpty
    v-else
    :title="t('goals.title')"
    :failed="!!error"
    :keys="['dash-goals']"
    :text="goals ? t('goals.empty') : undefined"
    :link="goals ? { to: '/budgets', text: t('goals.add') } : undefined"
  />
</template>
