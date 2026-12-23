<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

const props = defineProps<{
  items: { key: string, category: CategoryOut | null, color: string, total: string, to: RouteLocationRaw }[]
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
  <!-- In a narrow block the share gives way to the name. -->
  <ul class="@container">
    <li v-for="row in rows" :key="row.key">
      <NuxtLink :to="row.to" class="-mx-2 flex min-h-11 flex-col justify-center rounded-md px-2 py-1.5 hover:bg-line" :data-testid="`total-${side}-${row.key}`">
        <span class="flex items-center gap-3 @max-[15rem]:gap-2 @max-[15rem]:text-sm">
          <span class="flex min-w-0 flex-1 hyphens-auto"><CategoryMark :category="row.category" small /></span>
          <span class="whitespace-nowrap font-semibold tabular-nums">{{ formatMoney(row.total, currency, locale) }}</span>
          <span class="w-10 text-right text-sm text-muted tabular-nums @max-[15rem]:hidden">{{ row.share }}</span>
        </span>
        <span class="mt-1 block h-2.5 bg-line" aria-hidden="true">
          <span class="block h-full" :style="{ width: `${row.width}%`, background: row.color }" />
        </span>
      </NuxtLink>
    </li>
  </ul>
</template>
