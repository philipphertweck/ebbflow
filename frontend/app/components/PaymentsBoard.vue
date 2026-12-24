<script setup lang="ts">
import type { BoardRow } from '~/utils/board'
import { toCents } from '~/utils/money'

// Meant for <Block flush>. Narrow (phones, small blocks): date, name and amount only.
const props = defineProps<{ rows: BoardRow[], currency: string }>()
const { t, locale } = useI18n()
const marked = computed(() => signalRow(props.rows))
</script>

<template>
  <div class="@container">
    <table class="w-full table-fixed text-left">
      <thead class="text-sm text-muted">
        <tr class="h-8">
          <th scope="col" class="w-[82px] pl-4 font-normal sm:pl-[22px] @xl:w-[80px]">{{ t('transactions.date') }}</th>
          <th scope="col" class="font-normal">{{ t('board.name') }}</th>
          <th scope="col" class="hidden w-[112px] font-normal @xl:table-cell">{{ t('transactions.account') }}</th>
          <th scope="col" class="w-[126px] text-right font-normal @max-xl:pr-4 sm:@max-xl:pr-[22px] @xl:w-[112px]">{{ t('transactions.amount') }}</th>
          <th scope="col" class="hidden w-[118px] pr-[22px] text-right font-normal @xl:table-cell">{{ t('board.after') }}</th>
        </tr>
      </thead>
      <tbody>
        <!-- Two payments can share every field, hence the index as key. -->
        <tr
          v-for="(row, i) in rows"
          :key="i"
          class="h-[50px] border-t border-line"
          data-testid="upcoming-row"
          :class="{ 'bg-signal text-on-signal': i === marked }"
        >
          <td class="pl-4 whitespace-nowrap sm:pl-[22px]">{{ formatDayMonth(row.date, locale) }}</td>
          <td class="py-1 pr-2 font-semibold wrap-anywhere">
            {{ row.name }}<span v-if="i === marked" class="sr-only">, {{ t('board.nextIncome') }}</span>
          </td>
          <td class="hidden truncate pr-2 @xl:table-cell" :title="row.account" :class="{ 'text-muted': i !== marked }">{{ row.account }}</td>
          <!-- On the amber row green would lack contrast. -->
          <td
            class="text-right font-bold whitespace-nowrap @max-xl:pr-4 sm:@max-xl:pr-[22px]"
            :class="{ 'text-pos': i !== marked && toCents(row.amount) > 0n }"
          >
            {{ formatGain(row.amount, currency, locale) }}
          </td>
          <td class="hidden pr-[22px] text-right whitespace-nowrap @xl:table-cell">
            {{ row.after === null ? '–' : formatMoney(row.after, currency, locale) }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
