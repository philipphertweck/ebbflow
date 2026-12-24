<script setup lang="ts">
const { t, locale } = useI18n()
useHead({ title: () => t('capital.title') })
const route = useRoute()
const router = useRouter()

// The year lives in the URL; without a usable one the backend picks the current year.
const year = computed(() => yearParam(route.query.year, new Date().getFullYear()))
const { data, error } = await useFetch<CapitalIncomeOut>('/api/capital-income', {
  query: computed(() => (year.value ? { year: year.value } : {}))
})

const years = computed(() => data.value
  ? [...new Set([...data.value.years, data.value.year])].sort((a, b) => b - a)
  : [])
const select = (value: number) => router.replace({ query: { year: String(value) } })

const money = (amount: string | null) =>
  amount === null ? '–' : formatMoney(amount, data.value!.currency, locale.value)
const tiles = computed(() => data.value
  ? [
      { key: 'received', value: data.value.received, tone: 'green' },
      { key: 'tax', value: data.value.tax, tone: 'peach' },
      { key: 'beforeTax', value: data.value.before_tax, tone: 'sky' },
      { key: 'otherTax', value: data.value.other_tax, tone: 'lemon' }
    ] as const
  : [])
function notes(sums: { unknown_tax: number, unknown_other_tax: number }) {
  return [
    sums.unknown_tax ? t('capital.unknownIncome', sums.unknown_tax) : '',
    sums.unknown_other_tax ? t('capital.unknownSales', sums.unknown_other_tax) : ''
  ].filter(Boolean)
}
</script>

<template>
  <div>
    <PageHeader :title="t('capital.title')">
      <template v-if="data" #actions>
        <USelect
          :model-value="data.year"
          :items="years"
          :aria-label="t('capital.year')"
          class="w-28"
          @update:model-value="select"
        />
      </template>
    </PageHeader>
    <UAlert v-if="error" color="error" :title="t('capital.failed')" />
    <div v-else-if="data" class="space-y-2.5 sm:space-y-4">
      <p v-if="data.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency: data.currency, others: data.other_currencies.join(', ') }) }}
      </p>

      <p v-if="!data.accounts.length" class="text-muted">{{ t('capital.empty', { year: data.year }) }}</p>
      <template v-else>
        <div class="grid grid-cols-2 gap-2.5 sm:gap-4 lg:grid-cols-4">
          <Tile
            v-for="tile in tiles"
            :key="tile.key"
            :title="t(`capital.${tile.key}`)"
            :value="money(tile.value)"
            :tone="tile.tone"
            :data-testid="`capital-${tile.key}`"
          />
        </div>
        <p v-for="note in notes(data)" :key="note" class="text-warning">{{ note }}</p>

        <Block v-for="a in data.accounts" :key="a.account_id" :title="a.name" flush :data-testid="`capital-account-${a.account_id}`">
          <table v-if="a.payers.length" class="w-full text-sm sm:text-base">
            <caption class="sr-only">{{ a.name }}</caption>
            <thead class="text-sm text-muted">
              <tr class="h-8">
                <th scope="col" class="pl-4 text-left font-normal sm:pl-[22px]">{{ t('capital.payer') }}</th>
                <th v-for="key in ['received', 'taxShort', 'beforeTax']" :key="key" scope="col" class="pl-2 text-right font-normal last:pr-4 sm:pl-3 sm:last:pr-[22px]">
                  {{ t(`capital.${key}`) }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in a.payers" :key="p.name ?? ''" class="h-[50px] border-t border-line">
                <th scope="row" class="py-2 pl-4 text-left font-semibold wrap-anywhere sm:pl-[22px]">{{ p.name ?? t('capital.noName') }}</th>
                <td v-for="(amount, i) in [p.received, p.tax, p.before_tax]" :key="i" class="py-2 pl-2 text-right whitespace-nowrap last:pr-4 sm:pl-3 sm:last:pr-[22px]">
                  {{ money(amount) }}
                </td>
              </tr>
            </tbody>
            <tfoot class="font-bold">
              <tr class="h-[50px] border-t border-line">
                <th scope="row" class="py-2 pl-4 text-left sm:pl-[22px]">{{ t('capital.total') }}</th>
                <td v-for="(amount, i) in [a.received, a.tax, a.before_tax]" :key="i" class="py-2 pl-2 text-right whitespace-nowrap last:pr-4 sm:pl-3 sm:last:pr-[22px]">
                  {{ money(amount) }}
                </td>
              </tr>
            </tfoot>
          </table>
          <div
            v-if="Number(a.other_tax) !== 0 || a.unknown_other_tax || notes(a).length"
            class="space-y-1 border-t border-line px-4 py-3 sm:px-[22px]"
          >
            <p v-if="Number(a.other_tax) !== 0 || a.unknown_other_tax">
              {{ t('capital.otherTax') }}: <span class="font-bold">{{ money(a.other_tax) }}</span>
            </p>
            <p v-for="note in notes(a)" :key="note" class="text-warning">{{ note }}</p>
          </div>
        </Block>
      </template>

      <p class="text-sm text-muted">{{ t('capital.hint') }}</p>
    </div>
  </div>
</template>
