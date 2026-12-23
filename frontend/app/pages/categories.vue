<script setup lang="ts">
const { data: categories, refresh: refreshCategories } = await useFetch<CategoryOut[]>('/api/categories', {
  default: () => []
})
const { data: rules, refresh: refreshRules } = await useFetch<CategoryRuleOut[]>('/api/category-rules', {
  default: () => []
})

const { t, locale } = useI18n()
useHead({ title: () => t('categories.title') })
const api = useApi()
const toast = useToast()
const busy = ref(false)

const newName = ref('')
const newKind = ref<CategoryKind>('expense')
const pattern = ref('')
const ruleCategory = ref<string>()
const renaming = ref<number | null>(null)
const renameTo = ref('')
const deleting = ref<CategoryOut | null>(null)

const kindItems = computed(() => CATEGORY_KINDS.map(value => ({ value, label: t(`categoryKind.${value}`) })))
const selectItems = computed(() => categoryItems(t, categories.value, locale.value))
const rowActions = (c: CategoryOut) => [
  { label: t('categories.rename'), icon: 'i-lucide-pencil', onSelect: () => startRename(c) },
  ...(c.key !== null && c.name !== null
    ? [{ label: t('categories.reset'), icon: 'i-lucide-rotate-ccw', onSelect: () => change(() => api.patchCategory(c.id, { name: null })) }]
    : []),
  ...(c.key === null
    ? [{ label: t('categories.delete'), icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => (deleting.value = c) }]
    : [])
]
const sections = computed(() => {
  const sorted = sortCategories(t, categories.value, locale.value)
  return [
    { title: t('categories.own'), items: sorted.filter(c => c.key === null) },
    ...CATEGORY_KINDS.map(kind => ({
      title: t('categories.builtIn', { kind: t(`categoryKind.${kind}`) }),
      items: sorted.filter(c => c.key !== null && c.kind === kind)
    }))
  ]
})

function ruleText(r: CategoryRuleOut) {
  return t(`categories.${r.match}Rule`, { pattern: r.pattern })
}
const ruleTarget = (r: CategoryRuleOut) => categories.value.find(c => c.id === r.category_id) ?? null

// Runs a change, reloads both lists and reports a failure as a toast.
async function change(action: () => Promise<unknown>): Promise<boolean> {
  if (busy.value) return false
  busy.value = true
  try {
    await action()
    await Promise.all([refreshCategories(), refreshRules()])
    return true
  } catch (e) {
    toast.add({ title: errorDetail(e, t('categories.failed')), color: 'error' })
    return false
  } finally {
    busy.value = false
  }
}

async function addCategory() {
  if (await change(() => api.createCategory({ name: newName.value, kind: newKind.value }))) newName.value = ''
}

async function addRule() {
  const body = { pattern: pattern.value, category_id: Number(ruleCategory.value) }
  if (await change(() => api.createCategoryRule(body))) pattern.value = ''
}

function startRename(c: CategoryOut) {
  renaming.value = c.id
  renameTo.value = categoryName(t, c)
}

async function rename(c: CategoryOut) {
  // An unchanged built-in name must stay translatable, so it is not stored.
  if (renameTo.value === categoryName(t, c) || await change(() => api.patchCategory(c.id, { name: renameTo.value }))) {
    renaming.value = null
  }
}

async function confirmDelete() {
  const id = deleting.value!.id
  if (await change(() => api.deleteCategory(id))) {
    deleting.value = null
    if (ruleCategory.value === String(id)) ruleCategory.value = undefined
  }
}
</script>

<template>
  <div>
    <PageHeader :title="t('categories.title')" />
    <p class="mb-6 max-w-3xl text-muted">{{ t('categories.how') }}</p>

    <!-- Own categories and rules side by side, then the built-in groups; the DOM order is the phone order. -->
    <div class="grid items-start gap-x-10 gap-y-8 md:grid-cols-2 lg:grid-cols-6">
      <template v-for="(section, index) in sections" :key="section.title">
        <section class="min-w-0" :class="index === 0 ? 'md:col-span-2 lg:col-span-3' : 'lg:col-span-2'">
          <h2 class="border-b border-line pb-2 text-[16px] font-semibold">{{ section.title }}</h2>
          <template v-if="index === 0">
            <form class="my-3 flex flex-wrap items-end gap-2.5" @submit.prevent="addCategory">
              <UFormField :label="t('categories.name')" class="min-w-40 flex-1">
                <UInput v-model="newName" required maxlength="100" class="w-full" />
              </UFormField>
              <UFormField :label="t('categories.kind')">
                <USelect v-model="newKind" :items="kindItems" class="w-40" />
              </UFormField>
              <UButton type="submit">{{ t('categories.add') }}</UButton>
            </form>
            <p v-if="!section.items.length" class="text-muted">{{ t('categories.noOwn') }}</p>
          </template>
          <ul>
            <li
              v-for="c in section.items"
              :key="c.id"
              :data-testid="`category-row-${c.id}`"
              class="flex min-w-0 items-center justify-between gap-2 border-b border-line py-1"
            >
              <form v-if="renaming === c.id" class="flex min-w-0 flex-1 flex-wrap gap-2" @submit.prevent="rename(c)">
                <UInput v-model="renameTo" :aria-label="t('categories.name')" required maxlength="100" autofocus class="min-w-32 flex-1" />
                <UButton type="submit">{{ t('categories.save') }}</UButton>
                <UButton color="neutral" variant="outline" @click="renaming = null">{{ t('categories.cancel') }}</UButton>
              </form>
              <template v-else>
                <span class="flex min-w-0 flex-wrap items-center gap-x-2">
                  <CategoryMark :category="c" />
                  <span v-if="c.key === null" class="text-sm text-muted">{{ t(`categoryKind.${c.kind}`) }}</span>
                </span>
                <RowMenu :label="t('categories.actions', { name: categoryName(t, c) })" :items="rowActions(c)" />
              </template>
            </li>
          </ul>
        </section>
        <section v-if="index === 0" class="min-w-0 md:col-span-2 lg:col-span-3">
          <h2 class="border-b border-line pb-2 text-[16px] font-semibold">{{ t('categories.rules') }}</h2>
          <form class="my-3 flex flex-wrap items-end gap-2.5" @submit.prevent="addRule">
            <UFormField :label="t('categories.pattern')" class="min-w-40 flex-1">
              <UInput v-model="pattern" required maxlength="255" class="w-full" />
            </UFormField>
            <UFormField :label="t('transactions.category')">
              <USelect v-model="ruleCategory" :items="selectItems" :placeholder="t('categories.choose')" class="w-52" />
            </UFormField>
            <UButton type="submit" :disabled="!ruleCategory">{{ t('categories.addRule') }}</UButton>
          </form>
          <p v-if="!rules.length" class="text-muted">{{ t('categories.noRules') }}</p>
          <ul>
            <li v-for="r in rules" :key="r.id" data-testid="rule" class="flex items-center justify-between gap-2 border-b border-line py-1.5">
              <div class="min-w-0">
                <p class="break-words">{{ ruleText(r) }}</p>
                <CategoryMark :category="ruleTarget(r)" small class="text-sm text-muted" />
              </div>
              <UButton
                color="neutral"
                variant="ghost"
                square
                icon="i-lucide-trash-2"
                :aria-label="t('categories.deleteRule', { rule: ruleText(r) })"
                @click="change(() => api.deleteCategoryRule(r.id))"
              />
            </li>
          </ul>
        </section>
      </template>
    </div>

    <UModal v-if="deleting" :open="true" :title="t('categories.deleteTitle')" @update:open="deleting = null">
      <template #body>
        <p class="mb-4">{{ t('categories.deleteText', { name: categoryName(t, deleting) }) }}</p>
        <div class="flex justify-end gap-2">
          <UButton color="neutral" variant="outline" @click="deleting = null">{{ t('categories.cancel') }}</UButton>
          <UButton color="error" :loading="busy" @click="confirmDelete">{{ t('categories.delete') }}</UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
