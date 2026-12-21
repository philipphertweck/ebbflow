<script setup lang="ts">
const { t, locale } = useI18n()
const PAGE = 50
const ALL = 'all'
const { data: accounts } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })

const accountId = ref<string>(ALL)
const NONE = 'none'
const categoryId = ref<string>(ALL)
const offset = ref(0)
const { data: categories } = await useFetch<CategoryOut[]>('/api/categories', { default: () => [] })
const { data: page, refresh } = await useFetch<TransactionPage>('/api/transactions', {
  query: computed(() => ({
    limit: PAGE,
    offset: offset.value,
    ...(accountId.value === ALL ? {} : { account_id: accountId.value }),
    ...(categoryId.value === ALL
      ? {}
      : categoryId.value === NONE ? { uncategorized: true } : { category_id: categoryId.value })
  })),
  default: () => ({ items: [], total: 0 })
})

const accountItems = computed(() => [
  { label: t('transactions.allAccounts'), value: ALL },
  ...accounts.value.map(a => ({ label: a.name, value: String(a.id) }))
])
const categoryFilterItems = computed(() => categoryItems(t, categories.value, locale.value, [
  { label: t('transactions.allCategories'), value: ALL },
  { label: t('transactions.uncategorized'), value: NONE }
]))
const names = computed(() => new Map(categories.value.map(c => [c.id, categoryName(t, c)])))
const editing = ref<TransactionOut | null>(null)
const categoryLabel = (tx: TransactionOut) =>
  (tx.category_id !== null && names.value.get(tx.category_id)) || t('transactions.uncategorized')

async function saved() {
  editing.value = null
  await refresh()
  offset.value = clampOffset(offset.value, page.value.total, PAGE)
}
const from = computed(() => (page.value.total ? offset.value + 1 : 0))
const to = computed(() => Math.min(offset.value + PAGE, page.value.total))

watch([accountId, categoryId], () => (offset.value = 0))
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-3xl font-bold">{{ t('transactions.title') }}</h1>
      <div class="flex flex-wrap gap-2">
        <USelect v-model="accountId" :items="accountItems" :aria-label="t('transactions.accountFilter')" class="w-64" />
        <USelect v-model="categoryId" :items="categoryFilterItems" :aria-label="t('transactions.categoryFilter')" class="w-64" />
      </div>
    </div>
    <p v-if="!accounts.length" class="text-muted">{{ t('transactions.noAccounts') }}</p>
    <p v-else-if="!page.items.length" class="text-muted">{{ t('transactions.empty') }}</p>
    <div v-else class="overflow-x-auto">
      <table class="w-full min-w-3xl text-left text-sm">
        <thead class="text-muted">
          <tr>
            <th class="py-2">{{ t('transactions.date') }}</th>
            <th>{{ t('transactions.account') }}</th>
            <th>{{ t('transactions.counterparty') }}</th>
            <th>{{ t('transactions.purpose') }}</th>
            <th>{{ t('transactions.category') }}</th>
            <th class="text-right">{{ t('transactions.amount') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="tx in page.items" :key="tx.id" class="border-t border-default">
            <td class="py-2">{{ formatBalanceDate(tx.booking_date, locale) }}</td>
            <td>{{ tx.account_name }}</td>
            <td>{{ tx.counterparty_name ?? '' }}</td>
            <td>{{ tx.purpose ?? '' }}</td>
            <td>
              <UButton
                color="neutral"
                variant="ghost"
                  :class="{ 'text-muted': tx.category_id === null }"
                :data-testid="`category-${tx.id}`"
                :aria-label="t('transactions.categoryFor', { name: tx.counterparty_name ?? tx.purpose ?? formatMoney(tx.amount, tx.currency, locale), category: categoryLabel(tx) })"
                @click="editing = tx"
              >
                {{ categoryLabel(tx) }}
              </UButton>
            </td>
            <td class="whitespace-nowrap text-right" :class="{ 'text-red-600': tx.amount.startsWith('-') }">
              {{ formatMoney(tx.amount, tx.currency, locale) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="mt-4 flex flex-wrap items-center justify-end gap-3">
      <span class="text-sm text-muted">{{ page.total ? t('transactions.range', { from, to, total: page.total }) : t('transactions.none') }}</span>
      <UButton variant="outline" :disabled="offset === 0" @click="offset -= PAGE">{{ t('transactions.previous') }}</UButton>
      <UButton variant="outline" :disabled="offset + PAGE >= page.total" @click="offset += PAGE">{{ t('transactions.next') }}</UButton>
    </div>
    <CategoryDialog
      v-if="editing"
      :key="editing.id"
      :transaction="editing"
      :categories="categories"
      @close="editing = null"
      @saved="saved"
    />
  </UContainer>
</template>
