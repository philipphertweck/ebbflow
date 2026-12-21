<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

const props = defineProps<{
  items: { key: string, name: string, total: string, to: RouteLocationRaw }[]
  currency: string
  side: 'income' | 'expense'
}>()
const { locale } = useI18n()

const rows = computed(() => {
  const totals = props.items.map(i => Number(i.total))
  const max = Math.max(0, ...totals)
  const share = shares(totals)
  const percent = new Intl.NumberFormat(intlLocale(locale.value), { style: 'percent', maximumFractionDigits: 0 })
  return props.items.map((item, i) => ({
    ...item,
    width: barPercent(totals[i]!, max),
    share: share[i] == null ? '' : percent.format(share[i]!)
  }))
})
</script>

<template>
  <ul>
    <li v-for="row in rows" :key="row.key">
      <NuxtLink :to="row.to" class="block rounded-md px-2 py-1.5 hover:bg-elevated" :data-testid="`total-${side}-${row.key}`">
        <span class="flex items-baseline gap-3 text-sm">
          <span class="min-w-0 flex-1 break-words">{{ row.name }}</span>
          <span class="whitespace-nowrap font-semibold tabular-nums">{{ formatMoney(row.total, currency, locale) }}</span>
          <span class="w-10 text-right text-muted tabular-nums">{{ row.share }}</span>
        </span>
        <span class="mt-1 block h-2" aria-hidden="true">
          <span
            class="block h-full rounded-r"
            :class="side === 'income' ? 'bg-(--chart-income)' : 'bg-(--chart-expenses)'"
            :style="{ width: `${row.width}%` }"
          />
        </span>
      </NuxtLink>
    </li>
  </ul>
</template>
