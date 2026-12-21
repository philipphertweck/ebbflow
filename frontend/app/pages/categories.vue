<script setup lang="ts">
const { data: categories, refresh: refreshCategories } = await useFetch<CategoryOut[]>('/api/categories', {
  default: () => []
})
const { data: rules, refresh: refreshRules } = await useFetch<CategoryRuleOut[]>('/api/category-rules', {
  default: () => []
})

const { t, locale } = useI18n()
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
function ruleTarget(r: CategoryRuleOut) {
  const category = categories.value.find(c => c.id === r.category_id)
  return category ? categoryName(t, category) : ''
}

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
  <UContainer class="py-10">
    <h1 class="mb-2 text-3xl font-bold">{{ t('categories.title') }}</h1>
    <p class="mb-8 text-muted">{{ t('categories.how') }}</p>

    <section class="mb-10">
      <h2 class="mb-3 text-xl font-semibold">{{ t('categories.rules') }}</h2>
      <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="addRule">
        <UFormField :label="t('categories.pattern')">
          <UInput v-model="pattern" required maxlength="255" class="w-64" />
        </UFormField>
        <UFormField :label="t('transactions.category')">
          <USelect v-model="ruleCategory" :items="selectItems" :placeholder="t('categories.choose')" class="w-64" />
        </UFormField>
        <UButton type="submit" :disabled="!ruleCategory">{{ t('categories.addRule') }}</UButton>
      </form>
      <p v-if="!rules.length" class="text-muted">{{ t('categories.noRules') }}</p>
      <ul class="divide-y divide-default">
        <li v-for="r in rules" :key="r.id" class="flex items-center justify-between gap-2 py-1">
          <span class="min-w-0 break-words">{{ ruleText(r) }} → {{ ruleTarget(r) }}</span>
          <UButton
            color="error"
            variant="ghost"
            :aria-label="t('categories.deleteRule', { rule: ruleText(r) })"
            @click="change(() => api.deleteCategoryRule(r.id))"
          >
            {{ t('categories.delete') }}
          </UButton>
        </li>
      </ul>
    </section>

    <section v-for="(section, index) in sections" :key="section.title" class="mb-10">
      <h2 class="mb-3 text-xl font-semibold">{{ section.title }}</h2>
      <template v-if="index === 0">
        <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="addCategory">
          <UFormField :label="t('categories.name')">
            <UInput v-model="newName" required maxlength="100" class="w-64" />
          </UFormField>
          <UFormField :label="t('categories.kind')">
            <USelect v-model="newKind" :items="kindItems" class="w-64" />
          </UFormField>
          <UButton type="submit">{{ t('categories.add') }}</UButton>
        </form>
        <p v-if="!section.items.length" class="text-muted">{{ t('categories.noOwn') }}</p>
      </template>
      <ul class="divide-y divide-default">
        <li
          v-for="c in section.items"
          :key="c.id"
          :data-testid="`category-row-${c.id}`"
          class="flex flex-wrap items-center justify-between gap-2 py-1"
        >
          <form v-if="renaming === c.id" class="flex flex-wrap gap-2" @submit.prevent="rename(c)">
            <UInput v-model="renameTo" :aria-label="t('categories.name')" required maxlength="100" autofocus />
            <UButton type="submit">{{ t('categories.save') }}</UButton>
            <UButton color="neutral" variant="outline" @click="renaming = null">{{ t('categories.cancel') }}</UButton>
          </form>
          <template v-else>
            <span class="min-w-0 break-words">
              {{ categoryName(t, c) }}
              <span v-if="c.key === null" class="text-sm text-muted">· {{ t(`categoryKind.${c.kind}`) }}</span>
            </span>
            <div class="ml-auto flex gap-1">
              <UButton
                color="neutral"
                variant="ghost"
                :aria-label="`${t('categories.rename')}: ${categoryName(t, c)}`"
                @click="startRename(c)"
              >
                {{ t('categories.rename') }}
              </UButton>
              <UButton
                v-if="c.key !== null && c.name !== null"
                color="neutral"
                variant="ghost"
                :aria-label="`${t('categories.reset')}: ${categoryName(t, c)}`"
                @click="change(() => api.patchCategory(c.id, { name: null }))"
              >
                {{ t('categories.reset') }}
              </UButton>
              <UButton
                v-if="c.key === null"
                color="error"
                variant="ghost"
                :aria-label="`${t('categories.delete')}: ${categoryName(t, c)}`"
                @click="deleting = c"
              >
                {{ t('categories.delete') }}
              </UButton>
            </div>
          </template>
        </li>
      </ul>
    </section>

    <UModal v-if="deleting" :open="true" :title="t('categories.deleteTitle')" @update:open="deleting = null">
      <template #body>
        <p class="mb-4">{{ t('categories.deleteText', { name: categoryName(t, deleting) }) }}</p>
        <div class="flex justify-end gap-2">
          <UButton color="neutral" variant="outline" @click="deleting = null">{{ t('categories.cancel') }}</UButton>
          <UButton color="error" :loading="busy" @click="confirmDelete">{{ t('categories.delete') }}</UButton>
        </div>
      </template>
    </UModal>
  </UContainer>
</template>
