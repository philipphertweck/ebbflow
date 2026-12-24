<script setup lang="ts">
// The filters of the Transactions page: `main` are account and category, `more` everything else.
const props = defineProps<{
  filters: TransactionFilters
  accounts: AccountOut[]
  categories: CategoryOut[]
  tags: string[]
  main?: boolean
  more?: boolean
}>()
const emit = defineEmits<{ change: [patch: Partial<TransactionFilters>] }>()

const { t, locale } = useI18n()
const ALL = 'all'
const ALL_TAGS = ' all' // tags are trimmed, so none can be this

const model = (key: 'account' | 'category' | 'tag', all: string) => computed({
  get: () => props.filters[key] || all,
  set: value => emit('change', { [key]: value === all ? '' : value })
})
const accountId = model('account', ALL)
const categoryId = model('category', ALL)
const tag = model('tag', ALL_TAGS)
const setDate = (key: 'from' | 'to', value: string) => {
  // A date field reports half-typed years like 0002; those are not a filter yet.
  if (value === '' || isDate(value)) emit('change', { [key]: value })
}

const accountItems = computed(() => [
  { label: t('transactions.allAccounts'), value: ALL },
  ...props.accounts.map(a => ({ label: a.name, value: String(a.id) }))
])
const categoryFilterItems = computed(() => categoryItems(t, props.categories, locale.value, [
  { label: t('transactions.allCategories'), value: ALL },
  { label: t('transactions.uncategorized'), value: 'none' }
]))
const tagItems = computed(() => [
  { label: t('transactions.allTags'), value: ALL_TAGS },
  ...props.tags.map(value => ({ label: value, value }))
])
</script>

<template>
  <div class="min-w-0 flex-wrap items-center gap-2.5">
    <template v-if="main">
      <USelect v-model="accountId" :items="accountItems" :aria-label="t('transactions.accountFilter')" class="max-w-full min-w-40 sm:max-w-56" />
      <USelect v-model="categoryId" :items="categoryFilterItems" :aria-label="t('transactions.categoryFilter')" class="max-w-full min-w-40 sm:max-w-56" />
    </template>
    <template v-if="more">
      <USelect v-if="tags.length" v-model="tag" :items="tagItems" :aria-label="t('transactions.tagFilter')" class="max-w-full min-w-40" />
      <label v-for="key in (['from', 'to'] as const)" :key="key" class="flex items-center gap-2 text-sm text-muted">
        <span class="w-8 shrink-0">{{ t(`transactions.${key}`) }}</span>
        <UInput type="date" :model-value="filters[key]" class="flex-1" @update:model-value="setDate(key, String($event))" />
      </label>
    </template>
  </div>
</template>
