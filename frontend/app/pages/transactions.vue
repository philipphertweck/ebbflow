<script setup lang="ts">
const { t, locale } = useI18n()
useHead({ title: () => t('transactions.title') })
const PAGE = 50
const route = useRoute()
const router = useRouter()
const { data: accounts } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })

// The filters live in the URL, so that a reload or a link from the overview keeps them.
const filters = computed(() => parseFilters(route.query))
const setFilter = (patch: Partial<TransactionFilters>) =>
  router.replace({ query: filterQuery({ ...filters.value, ...patch }) })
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
const tagNames = computed(() => [...new Set([...tags.value, filters.value.tag].filter(Boolean))])
const fields = computed(() => ({
  filters: filters.value, accounts: accounts.value, categories: categories.value, tags: tagNames.value
}))
const byId = computed(() => new Map(categories.value.map(c => [c.id, c])))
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

// Shared with the server, so that "today" reads the same before and after hydration.
const today = useState('today', () => new Date().toLocaleDateString('sv-SE'))
const days = computed(() => groupByDay(page.value.items))
const rowName = (tx: TransactionOut) => tx.counterparty_name ?? tx.purpose ?? '–'
const incoming = (tx: TransactionOut) => !tx.amount.startsWith('-') && toCents(tx.amount) > 0n

const showMore = ref(false)
const active = computed(() => activeFilters(filters.value))
const hidden = computed(() => active.value.filter(key => key !== 'account' && key !== 'category'))
const filterLabel = (n: number) => n ? t('transactions.filterActive', { n }) : t('transactions.filter')
function chipLabel(key: (typeof active.value)[number]) {
  const value = filters.value[key]
  switch (key) {
    case 'account':
      return `${t('transactions.account')}: ${accounts.value.find(a => String(a.id) === value)?.name ?? value}`
    case 'category':
      return `${t('transactions.category')}: ${value === 'none'
        ? t('transactions.uncategorized')
        : names.value.get(Number(value)) ?? value}`
    case 'tag':
      return `${t('categoryDialog.tags')}: ${value}`
    default:
      return `${t(`transactions.${key}`)} ${formatBalanceDate(value, locale.value)}`
  }
}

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
  <div>
    <PageHeader :title="t('transactions.title')" />
    <div class="mb-4 flex flex-wrap items-center gap-2.5">
      <UInput
        v-model="search"
        type="search"
        maxlength="100"
        :aria-label="t('transactions.search')"
        :placeholder="t('transactions.search')"
        class="min-w-0 flex-1 basis-40"
      />
      <TransactionFilterFields v-bind="fields" main class="hidden sm:flex" @change="setFilter" />
      <UButton
        color="neutral"
        variant="outline"
        class="hidden sm:inline-flex"
        :aria-expanded="showMore"
        aria-controls="more-filters"
        @click="showMore = !showMore"
      >
        {{ filterLabel(hidden.length) }}
      </UButton>
      <USlideover side="bottom" :title="t('transactions.filter')" :description="t('transactions.title')" :ui="{ description: 'sr-only' }">
        <UButton color="neutral" variant="outline" class="sm:hidden">
          {{ filterLabel(active.length) }}
        </UButton>
        <template #body>
          <TransactionFilterFields v-bind="fields" main more class="grid" @change="setFilter" />
        </template>
      </USlideover>
      <div v-show="showMore" id="more-filters" class="hidden w-full sm:block">
        <TransactionFilterFields v-if="showMore" v-bind="fields" more class="flex" @change="setFilter" />
      </div>
    </div>
    <ul v-if="filtered" :aria-label="t('transactions.activeFilters')" class="mb-4 flex flex-wrap items-center gap-2">
      <li v-for="key in active" :key="key" class="min-w-0">
        <UButton
          color="neutral"
          variant="outline"
          trailing-icon="i-lucide-x"
          class="max-w-full text-left text-sm break-words"
          :aria-label="t('transactions.removeFilter', { filter: chipLabel(key) })"
          @click="setFilter({ [key]: '' })"
        >
          {{ chipLabel(key) }}
        </UButton>
      </li>
      <li>
        <UButton color="neutral" variant="link" class="text-link" @click="resetFilters">{{ t('transactions.reset') }}</UButton>
      </li>
    </ul>

    <p v-if="!accounts.length" class="text-muted">{{ t('transactions.noAccounts') }}</p>
    <p v-else-if="!page.items.length" class="text-muted">{{ t('transactions.empty') }}</p>
    <template v-else>
      <section v-for="day in days" :key="day.date" class="mt-6">
        <h2 class="border-b border-line pb-2 text-[16px] font-semibold">{{ dayHeading(t, day.date, today, locale) }}</h2>
        <ul>
          <!-- The category button's ::after covers the row, so the whole row opens the dialog. -->
          <li
            v-for="tx in day.items"
            :key="tx.id"
            data-testid="tx-row"
            class="relative grid grid-cols-[minmax(0,1fr)_auto] content-center gap-x-4 gap-y-0.5 border-b border-line py-2.5 hover:bg-panel md:grid-cols-[minmax(0,1fr)_minmax(0,9rem)_minmax(0,13rem)_8rem] has-[[data-row]:focus-visible]:bg-panel"
          >
            <p class="col-start-1 row-start-1 min-w-0 font-semibold break-words">{{ rowName(tx) }}</p>
            <div class="col-span-2 row-start-2 min-w-0 md:col-span-1">
              <p v-if="tx.counterparty_name && tx.purpose" class="break-words text-muted">{{ tx.purpose }}</p>
              <p v-if="tx.note" class="whitespace-pre-line break-words text-muted" data-testid="note">{{ tx.note }}</p>
              <!-- 26px chips; the pseudo-element makes the touch area 44px, the gaps keep two areas apart. -->
              <div v-if="tx.tags.length" class="my-[9px] flex flex-wrap gap-x-2 gap-y-[18px]">
                <button
                  v-for="tag in tx.tags"
                  :key="tag"
                  type="button"
                  class="relative z-10 min-h-[26px] max-w-full min-w-11 cursor-pointer rounded-md border border-line bg-page px-2 text-left text-sm break-all text-ink before:absolute before:inset-x-0 before:-inset-y-[10px] hover:bg-line"
                  :aria-label="t('transactions.filterByTag', { tag })"
                  @click="setFilter({ tag })"
                >
                  {{ tag }}
                </button>
              </div>
            </div>
            <div class="col-span-2 row-start-3 flex min-w-0 flex-wrap items-center gap-x-4 text-sm md:contents md:text-[15px]">
              <button
                type="button"
                data-row
                class="min-w-0 cursor-pointer rounded-md text-left after:absolute after:inset-0 md:col-start-3 md:row-span-2 md:row-start-1 md:self-center md:justify-self-start"
                :data-testid="`category-${tx.id}`"
                :aria-label="buttonLabel(tx)"
                :title="tx.splits.length ? splitNames(tx) : undefined"
                @click="editing = tx"
              >
                <CategoryMark :category="byId.get(tx.category_id!) ?? null" :split="!!tx.splits.length" />
              </button>
              <span class="min-w-0 break-words text-muted md:col-start-2 md:row-span-2 md:row-start-1 md:self-center">{{ tx.account_name }}</span>
            </div>
            <p
              class="col-start-2 row-start-1 text-right font-semibold whitespace-nowrap md:col-start-4 md:row-span-2 md:self-center"
              :class="{ 'text-pos': incoming(tx) }"
            >
              {{ formatGain(tx.amount, tx.currency, locale) }}
            </p>
          </li>
        </ul>
      </section>
    </template>
    <div class="mt-4 flex flex-wrap items-center justify-end gap-3">
      <span class="text-sm text-muted">{{ page.total ? t('transactions.range', { from, to, total: page.total }) : t('transactions.none') }}</span>
      <UButton color="neutral" variant="outline" :disabled="offset === 0" @click="offset -= PAGE">{{ t('transactions.previous') }}</UButton>
      <UButton color="neutral" variant="outline" :disabled="offset + PAGE >= page.total" @click="offset += PAGE">{{ t('transactions.next') }}</UButton>
    </div>
    <CategoryDialog
      v-if="editing"
      :key="editing.id"
      :transaction="editing"
      :categories="categories"
      @close="editing = null"
      @saved="saved"
    />
  </div>
</template>
