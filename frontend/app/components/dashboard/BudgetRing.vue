<script setup lang="ts">
// The spent share of all budgets as a ring, the amounts in words in its middle and below it.
const props = defineProps<{ amount: string, spent: string, remaining: string, currency: string, month: string }>()
const { t, locale } = useI18n()

const money = (value: string) => formatMoney(value, props.currency, locale.value)
const over = computed(() => isOver(props))
const percent = computed(() => Math.min(100, usedPercent(props.spent, props.amount)))
const rest = computed(() => over.value
  ? t('budgets.over', { amount: money(props.remaining.slice(1)) })
  : t('budgets.left', { amount: money(props.remaining) }))
// Taken over from the server render, so that hydration agrees.
const today = useState('today', () => new Date().toLocaleDateString('sv-SE'))
// Including today; only the current month has days left.
const daysLeft = computed(() => today.value.startsWith(props.month)
  ? Number(monthRange(props.month).to.slice(8)) - Number(today.value.slice(8)) + 1
  : null)
</script>

<template>
  <div class="flex flex-col items-center gap-2 text-center">
    <div
      class="relative grid size-44 place-items-center"
      role="progressbar"
      :aria-label="t('budgets.total')"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuenow="Math.floor(percent)"
      :aria-valuetext="`${t('budgets.spentOf', { spent: money(spent), amount: money(amount) })}, ${rest}`"
    >
      <svg class="absolute inset-0 size-full -rotate-90" viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r="45" fill="none" stroke-width="9" class="stroke-line" />
        <circle
          v-if="percent > 0"
          cx="50"
          cy="50"
          r="45"
          fill="none"
          stroke-width="9"
          pathLength="100"
          :stroke-dasharray="`${percent} 100`"
          :class="over ? 'stroke-red' : 'stroke-(--chart-income)'"
        />
      </svg>
      <p class="max-w-32">
        <span class="block text-[21px] leading-tight font-bold">{{ money(spent) }}</span>
        <span class="block text-sm text-muted">{{ t('dashboard.ringOf', { amount: money(amount) }) }}</span>
        <span v-if="daysLeft !== null" class="block text-sm text-muted">{{ t('dashboard.daysLeft', daysLeft) }}</span>
      </p>
    </div>
    <p :class="over ? 'font-semibold text-error' : ''">{{ rest }}</p>
  </div>
</template>
