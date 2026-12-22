<script setup lang="ts">
const { t, locale } = useI18n()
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
      { key: 'received', value: data.value.received },
      { key: 'tax', value: data.value.tax },
      { key: 'beforeTax', value: data.value.before_tax },
      { key: 'otherTax', value: data.value.other_tax }
    ]
  : [])
function notes(sums: { unknown_tax: number, unknown_other_tax: number }) {
  return [
    sums.unknown_tax ? t('capital.unknownIncome', sums.unknown_tax) : '',
    sums.unknown_other_tax ? t('capital.unknownSales', sums.unknown_other_tax) : ''
  ].filter(Boolean)
}
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">{{ t('capital.title') }}</h1>
    <UAlert v-if="error" color="error" :title="t('capital.failed')" />
    <div v-else-if="data" class="space-y-4">
      <p v-if="data.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency: data.currency, others: data.other_currencies.join(', ') }) }}
      </p>
      <UFormField :label="t('capital.year')">
        <USelect :model-value="data.year" :items="years" class="w-32" @update:model-value="select" />
      </UFormField>

      <p v-if="!data.accounts.length" class="text-muted">{{ t('capital.empty', { year: data.year }) }}</p>
      <template v-else>
        <dl class="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div v-for="tile in tiles" :key="tile.key" class="rounded-lg border border-default p-4">
            <dt class="text-sm text-muted">{{ t(`capital.${tile.key}`) }}</dt>
            <dd class="text-xl font-semibold tabular-nums" :data-testid="`capital-${tile.key}`">{{ money(tile.value) }}</dd>
          </div>
        </dl>
        <p v-for="note in notes(data)" :key="note" class="text-sm text-warning">{{ note }}</p>

        <section
          v-for="a in data.accounts"
          :key="a.account_id"
          class="rounded-lg border border-default p-4"
          :data-testid="`capital-account-${a.account_id}`"
        >
          <h2 class="mb-2 font-semibold break-words">{{ a.name }}</h2>
          <table v-if="a.payers.length" class="w-full text-xs tabular-nums sm:text-sm">
            <caption class="sr-only">{{ a.name }}</caption>
            <thead class="text-muted">
              <tr class="border-b border-default">
                <th scope="col" class="py-2 text-left font-medium">{{ t('capital.payer') }}</th>
                <th v-for="key in ['received', 'taxShort', 'beforeTax']" :key="key" scope="col" class="py-2 pl-2 text-right font-medium sm:pl-3">
                  {{ t(`capital.${key}`) }}
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-default">
              <tr v-for="p in a.payers" :key="p.name ?? ''">
                <th scope="row" class="py-2 text-left font-normal wrap-anywhere">{{ p.name ?? t('capital.noName') }}</th>
                <td v-for="(amount, i) in [p.received, p.tax, p.before_tax]" :key="i" class="py-2 pl-2 text-right whitespace-nowrap sm:pl-3">
                  {{ money(amount) }}
                </td>
              </tr>
            </tbody>
            <tfoot class="border-t border-default font-semibold">
              <tr>
                <th scope="row" class="py-2 text-left">{{ t('capital.total') }}</th>
                <td v-for="(amount, i) in [a.received, a.tax, a.before_tax]" :key="i" class="py-2 pl-2 text-right whitespace-nowrap sm:pl-3">
                  {{ money(amount) }}
                </td>
              </tr>
            </tfoot>
          </table>
          <p v-if="Number(a.other_tax) !== 0 || a.unknown_other_tax" class="mt-2 text-sm">
            {{ t('capital.otherTax') }}: <span class="font-semibold tabular-nums">{{ money(a.other_tax) }}</span>
          </p>
          <p v-for="note in notes(a)" :key="note" class="mt-1 text-sm text-warning">{{ note }}</p>
        </section>
      </template>

      <p class="text-sm text-muted">{{ t('capital.hint') }}</p>
    </div>
  </UContainer>
</template>
