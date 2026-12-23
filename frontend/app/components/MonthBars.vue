<script setup lang="ts">
const props = defineProps<{
  months: { month: string, income: string, expenses: string }[]
  currency: string
  selected: string
}>()
const emit = defineEmits<{ select: [month: string] }>()
const { t, locale } = useI18n()

const max = computed(() => Math.max(0, ...props.months.flatMap(m => [Number(m.income), Number(m.expenses)])))
// On a narrow block only every second label fits, counted from the selected month.
const selectedIndex = computed(() => props.months.findIndex(m => m.month === props.selected))
const height = (amount: string) => `${barPercent(Number(amount), max.value)}%`
const describe = (m: (typeof props.months)[number]) => t('overview.monthBar', {
  month: formatMonth(m.month, locale.value, 'long'),
  income: formatMoney(m.income, props.currency, locale.value),
  expenses: formatMoney(m.expenses, props.currency, locale.value)
})
</script>

<template>
  <div class="@container">
    <ul class="mb-3 flex gap-4 text-sm text-muted">
      <li class="flex items-center gap-1.5"><span class="size-2.5 rounded-sm bg-(--chart-income)" />{{ t('overview.income') }}</li>
      <li class="flex items-center gap-1.5"><span class="size-2.5 rounded-sm bg-(--chart-expenses)" />{{ t('overview.expenses') }}</li>
    </ul>
    <div class="flex" role="group" :aria-label="t('overview.monthsChart')">
      <button
        v-for="(m, i) in months"
        :key="m.month"
        type="button"
        class="min-w-0 flex-1 cursor-pointer rounded-md border px-px pt-2 pb-1 hover:bg-line"
        :class="m.month === selected ? 'border-inverted bg-page font-bold' : 'border-transparent text-muted'"
        :aria-pressed="m.month === selected"
        :aria-label="describe(m)"
        :title="describe(m)"
        :data-testid="`month-${m.month}`"
        @click="emit('select', m.month)"
      >
        <span class="flex h-32 items-end justify-center gap-0.5 border-b border-line">
          <span class="w-2/5 max-w-6 rounded-t bg-(--chart-income)" :style="{ height: height(m.income) }" />
          <span class="w-2/5 max-w-6 rounded-t bg-(--chart-expenses)" :style="{ height: height(m.expenses) }" />
        </span>
        <!-- The label may be wider than its column: centred over it, the neighbours are hidden then. -->
        <span class="mt-1 flex justify-center text-sm whitespace-nowrap" :class="{ '@max-md:invisible': (i - selectedIndex) % 2 }">
          {{ formatMonth(m.month, locale, 'short', false) }}
        </span>
      </button>
    </div>
  </div>
</template>
