<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

const props = defineProps<{
  name: string
  amount: string
  spent: string
  remaining: string
  currency: string
  to?: RouteLocationRaw
  // shows the name with the category's colour
  category?: CategoryOut | null
}>()
const { t, locale } = useI18n()

const money = (value: string) => formatMoney(value, props.currency, locale.value)
const over = computed(() => isOver(props))
const used = computed(() => t('budgets.spentOf', { spent: money(props.spent), amount: money(props.amount) }))
const rest = computed(() => over.value
  ? t('budgets.over', { amount: money(props.remaining.slice(1)) })
  : t('budgets.left', { amount: money(props.remaining) }))
</script>

<template>
  <!-- Narrow: the rest always under the name, not depending on how long the name is. -->
  <div class="@container space-y-1">
    <div class="flex flex-col items-start @sm:flex-row @sm:items-center @sm:justify-between @sm:gap-x-3">
      <NuxtLink v-if="to" :to="to" class="inline-flex min-w-0 items-center break-words font-semibold hover:underline max-lg:min-h-11">
        <CategoryMark v-if="category" :category="category" />
        <template v-else>{{ name }}</template>
      </NuxtLink>
      <span v-else class="min-w-0 break-words font-semibold">
        <CategoryMark v-if="category" :category="category" />
        <template v-else>{{ name }}</template>
      </span>
      <span class="text-sm tabular-nums @sm:shrink-0 @sm:text-right" :class="over ? 'font-semibold text-error' : 'text-muted'">{{ rest }}</span>
    </div>
    <ProgressBar
      :percent="usedPercent(spent, amount)"
      :label="name"
      :value-text="`${used}, ${rest}`"
      :bar-class="over ? 'bg-error' : 'bg-(--chart-income)'"
    />
    <p class="text-sm text-muted tabular-nums">{{ used }}</p>
  </div>
</template>
