<script setup lang="ts">
const { t, locale } = useI18n()
const PAGE = 50
const ALL = 'all'
const ALL_TAGS = ' all' // tags are trimmed, so none can be this
const route = useRoute()
const router = useRouter()
const { data: accounts } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })

// The filters live in the URL, so that a reload or a link from the overview keeps them.
const filters = computed(() => parseFilters(route.query))
const setFilter = (patch: Partial<TransactionFilters>) =>
  router.replace({ query: filterQuery({ ...filters.value, ...patch }) })
const accountId = computed({
  get: () => filters.value.account || ALL,
  set: v => setFilter({ account: v === ALL ? '' : v })
})
const categoryId = computed({
  get: () => filters.value.category || ALL,
  set: v => setFilter({ category: v === ALL ? '' : v })
})
const tagFilter = computed({
  get: () => filters.value.tag || ALL_TAGS,
  set: v => setFilter({ tag: v === ALL_TAGS ? '' : v })
})
const setDate = (key: 'from' | 'to', value: string) => {
  // A date field reports half-typed years like 0002; those are not a filter yet.
  if (value === '' || isDate(value)) setFilter({ [key]: value })
}

const search = ref(filters.value.q)
let timer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(timer)
  if (value !== filters.value.q) timer = setTimeout(() => setFilter({ q: value }), 300)
})
watch(() => filters.value.q, q => (search.value = q))
onBeforeUnmount(() => clearTimeout(timer))
const filtered = computed(() => Object.keys(filterQuery(filters.value)).length > 0)
function resetFilters() {
  clearTimeout(timer)
  search.value = ''
  router.replace({ query: {} })
}

const offset = ref(0)
const { data: categories } = await useFetch<CategoryOut[]>('/api/categories', { default: () => [] })
const { data: page, refresh } = await useFetch<TransactionPage>('/api/transactions', {
  query: computed(() => ({ limit: PAGE, offset: offset.value, ...apiQuery(filters.value) })),
  default: () => ({ items: [], total: 0 })
})

const { data: tags, refresh: refreshTags } = await useFetch<string[]>('/api/tags', { default: () => [] })
// A tag from the URL stays selectable even when no transaction carries it any more.
const tagItems = computed(() => [
  { label: t('transactions.allTags'), value: ALL_TAGS },
  ...[...new Set([...tags.value, filters.value.tag].filter(Boolean))].map(tag => ({ label: tag, value: tag }))
])
const accountItems = computed(() => [
  { label: t('transactions.allAccounts'), value: ALL },
  ...accounts.value.map(a => ({ label: a.name, value: String(a.id) }))
])
const categoryFilterItems = computed(() => categoryItems(t, categories.value, locale.value, [
  { label: t('transactions.allCategories'), value: ALL },
  { label: t('transactions.uncategorized'), value: 'none' }
]))
const names = computed(() => new Map(categories.value.map(c => [c.id, categoryName(t, c)])))
const editing = ref<TransactionOut | null>(null)
const categoryLabel = (tx: TransactionOut) =>
  (tx.category_id !== null && names.value.get(tx.category_id)) || t('transactions.uncategorized')
const splitNames = (tx: TransactionOut) =>
  tx.splits.map(s => (s.category_id !== null && names.value.get(s.category_id)) || t('transactions.uncategorized')).join(', ')
const buttonLabel = (tx: TransactionOut) => t('transactions.categoryFor', {
  name: tx.counterparty_name ?? tx.purpose ?? formatMoney(tx.amount, tx.currency, locale.value),
  category: tx.splits.length ? `${t('transactions.split')} (${splitNames(tx)})` : categoryLabel(tx)
})

async function saved() {
  editing.value = null
  await Promise.all([refresh(), refreshTags()])
  offset.value = clampOffset(offset.value, page.value.total, PAGE)
}
const from = computed(() => (page.value.total ? offset.value + 1 : 0))
const to = computed(() => Math.min(offset.value + PAGE, page.value.total))

watch(() => JSON.stringify(filters.value), () => (offset.value = 0))
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-4 text-3xl font-bold">{{ t('transactions.title') }}</h1>
    <div class="mb-6 flex flex-wrap items-end gap-2">
      <USelect v-model="accountId" :items="accountItems" :aria-label="t('transactions.accountFilter')" class="w-full sm:w-56" />
      <USelect v-model="categoryId" :items="categoryFilterItems" :aria-label="t('transactions.categoryFilter')" class="w-full sm:w-56" />
      <USelect
        v-if="tags.length || filters.tag"
        v-model="tagFilter"
        :items="tagItems"
        :aria-label="t('transactions.tagFilter')"
        class="w-full sm:w-44"
      />
      <UInput
        v-model="search"
        type="search"
        maxlength="100"
        :aria-label="t('transactions.search')"
        :placeholder="t('transactions.search')"
        class="w-full sm:w-56"
      />
      <label class="flex flex-1 items-center gap-2 text-sm text-muted sm:flex-none">
        {{ t('transactions.from') }}
        <UInput type="date" :model-value="filters.from" class="flex-1" @update:model-value="setDate('from', String($event))" />
      </label>
      <label class="flex flex-1 items-center gap-2 text-sm text-muted sm:flex-none">
        {{ t('transactions.to') }}
        <UInput type="date" :model-value="filters.to" class="flex-1" @update:model-value="setDate('to', String($event))" />
      </label>
      <UButton v-if="filtered" color="neutral" variant="ghost" @click="resetFilters">{{ t('transactions.reset') }}</UButton>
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
            <td>
              {{ tx.purpose ?? '' }}
              <p v-if="tx.note" class="max-w-xs whitespace-pre-line break-words text-muted" data-testid="note">{{ tx.note }}</p>
              <div v-if="tx.tags.length" class="flex max-w-xs flex-wrap gap-1">
                <UButton
                  v-for="tag in tx.tags"
                  :key="tag"
                  size="xs"
                  color="neutral"
                  variant="soft"
                  :aria-label="t('transactions.filterByTag', { tag })"
                  @click="setFilter({ tag })"
                >
                  {{ tag }}
                </UButton>
              </div>
            </td>
            <td>
              <UButton
                color="neutral"
                variant="ghost"
                :class="{ 'text-muted': !tx.splits.length && tx.category_id === null }"
                :data-testid="`category-${tx.id}`"
                :aria-label="buttonLabel(tx)"
                :title="tx.splits.length ? splitNames(tx) : undefined"
                @click="editing = tx"
              >
                {{ tx.splits.length ? t('transactions.split') : categoryLabel(tx) }}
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
