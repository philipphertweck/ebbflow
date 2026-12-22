<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

const props = defineProps<{
  name: string
  amount: string
  spent: string
  remaining: string
  currency: string
  to?: RouteLocationRaw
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
  <div class="space-y-1">
    <div class="flex flex-wrap items-baseline justify-between gap-x-3">
      <NuxtLink v-if="to" :to="to" class="min-w-0 break-words font-semibold hover:underline">{{ name }}</NuxtLink>
      <span v-else class="min-w-0 break-words font-semibold">{{ name }}</span>
      <span class="text-sm tabular-nums" :class="over ? 'font-semibold text-error' : 'text-muted'">{{ rest }}</span>
    </div>
    <ProgressBar
      :percent="usedPercent(spent, amount)"
      :label="name"
      :value-text="`${used}, ${rest}`"
      :bar-class="over ? 'bg-error' : 'bg-(--chart-expenses)'"
    />
    <p class="text-sm text-muted tabular-nums">{{ used }}</p>
  </div>
</template>
