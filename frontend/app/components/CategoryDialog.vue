<script setup lang="ts">
const props = defineProps<{ transaction: TransactionOut, categories: CategoryOut[] }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const { t, locale } = useI18n()
const api = useApi()
const toast = useToast()
const AUTO = 'auto'
const initial = props.transaction.category_id === null ? AUTO : String(props.transaction.category_id)

// What the server has: each request updates its part, so that saving again sends only the rest.
const stored = { ...props.transaction, category: initial }
const selected = ref(initial)
const always = ref(true)
const note = ref(props.transaction.note ?? '')
const tags = ref([...props.transaction.tags])
const rows = ref(props.transaction.splits.map(part => splitRow(part, locale.value)))
const error = ref('')
const busy = ref(false)
let changed = false

const items = computed(() => categoryItems(t, props.categories, locale.value, [
  { label: t('categoryDialog.automatic'), value: AUTO }
]))
const partItems = computed(() => categoryItems(t, props.categories, locale.value, [
  { label: t('transactions.uncategorized'), value: 'none' }
]))
// Only for a new choice: saving a note must not turn the automatic category into a rule.
const canLearn = computed(() => props.transaction.learnable && selected.value !== AUTO && selected.value !== initial)

const splitting = computed(() => rows.value.length > 0)
const parts = computed(() => splitParts(props.transaction.amount, rows.value))
const remainder = computed(() => splitRemainder(props.transaction.amount, rows.value))
const money = (amount: string) => formatMoney(amount, props.transaction.currency, locale.value)
const name = props.transaction.counterparty_name ?? props.transaction.purpose
const incoming = !props.transaction.amount.startsWith('-') && toCents(props.transaction.amount) > 0n

function split() {
  const category = selected.value === AUTO ? 'none' : selected.value
  rows.value = [{ category, amount: '' }, { category: 'none', amount: '' }]
}

async function submit() {
  if (busy.value || (splitting.value && !parts.value)) return
  busy.value = true
  error.value = ''
  const failed: { what: string, detail: string }[] = []
  async function attempt(what: string, request: () => Promise<void>) {
    try {
      await request()
      changed = true
    } catch (e) {
      failed.push({ what: t(`categoryDialog.${what}`), detail: errorDetail(e, '') })
    }
  }

  const id = props.transaction.id
  const newParts = splitting.value ? parts.value! : []
  if (!sameParts(newParts, stored.splits)) {
    await attempt('splitPart', async () => {
      stored.splits = (await api.setSplits(id, { parts: newParts })).splits
    })
  }
  const patch = transactionPatch(stored, note.value, tags.value)
  if (Object.keys(patch).length) {
    await attempt('detailsPart', async () => {
      const result = await api.patchTransaction(id, patch)
      stored.note = result.note
      stored.tags = result.tags
      note.value = result.note ?? ''
      tags.value = [...result.tags]
    })
  }
  if (!splitting.value && selected.value !== stored.category) {
    const category = selected.value
    const learn = canLearn.value && always.value
    await attempt('category', async () => {
      const result = await api.setTransactionCategory(id, {
        category_id: category === AUTO ? null : Number(category),
        learn
      })
      stored.category = category
      if (learn) toast.add({ title: t('categoryDialog.updated', result.others_updated), color: 'success' })
    })
  }

  busy.value = false
  if (!failed.length) return finish()
  error.value = [
    t('categoryDialog.saveFailed', { what: failed.map(f => f.what).join(', ') }),
    ...new Set(failed.map(f => f.detail).filter(Boolean)),
    ...(changed ? [t('categoryDialog.restSaved')] : [])
  ].join(' ')
}

// The table reloads whenever something was saved, also after a partial failure.
function finish() {
  if (changed) emit('saved')
  else emit('close')
}
</script>

<template>
  <UModal :open="true" :title="name ?? t('categoryDialog.title')" :ui="{ title: 'min-w-0 break-words pe-10' }" @update:open="busy || finish()">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <div>
          <p class="text-[21px] font-bold" :class="{ 'text-pos': incoming }">
            {{ formatGain(transaction.amount, transaction.currency, locale) }}
          </p>
          <p class="break-words text-sm text-muted">{{ formatBalanceDate(transaction.booking_date, locale) }} · {{ transaction.account_name }}</p>
        </div>
        <p v-if="transaction.counterparty_name && transaction.purpose" class="break-words">{{ transaction.purpose }}</p>

        <fieldset v-if="splitting" class="min-w-0 space-y-2">
          <legend class="mb-1 text-sm font-medium">{{ t('categoryDialog.splitPart') }}</legend>
          <div v-for="(row, i) in rows" :key="i" class="flex gap-2">
            <USelect
              v-model="row.category"
              :items="partItems"
              :aria-label="t('categoryDialog.partCategory', { n: i + 1 })"
              class="min-w-0 flex-1"
            />
            <UInput
              v-model="row.amount"
              inputmode="decimal"
              :aria-label="t('categoryDialog.partAmount', { n: i + 1 })"
              :aria-invalid="row.amount.trim() !== '' && parsePart(row.amount) === null"
              :color="row.amount.trim() !== '' && parsePart(row.amount) === null ? 'error' : 'primary'"
              :highlight="row.amount.trim() !== '' && parsePart(row.amount) === null"
              class="w-28"
            />
            <UButton
              icon="i-lucide-x"
              color="neutral"
              variant="ghost"
              :disabled="rows.length <= MIN_PARTS"
              :aria-label="t('categoryDialog.removeRow', { n: i + 1 })"
              @click="rows.splice(i, 1)"
            />
          </div>
          <p class="text-sm" :class="remainder.startsWith('-') ? 'text-error' : 'text-muted'" aria-live="polite" data-testid="split-remainder">
            {{ t('categoryDialog.remainder', { amount: money(remainder) }) }}
          </p>
          <div class="flex flex-wrap gap-2">
            <UButton color="neutral" variant="outline" :disabled="rows.length >= MAX_PARTS" @click="rows.push({ category: 'none', amount: '' })">
              {{ t('categoryDialog.addRow') }}
            </UButton>
            <UButton color="neutral" variant="ghost" @click="rows = []">{{ t('categoryDialog.removeSplit') }}</UButton>
          </div>
        </fieldset>
        <template v-else>
          <UFormField :label="t('categoryDialog.category')">
            <USelect v-model="selected" :items="items" class="w-full" />
          </UFormField>
          <UCheckbox
            v-if="canLearn"
            v-model="always"
            :label="t('categoryDialog.always', { name: transaction.counterparty_name })"
          />
          <UButton v-if="Number(transaction.amount) !== 0" color="neutral" variant="outline" @click="split">
            {{ t('categoryDialog.split') }}
          </UButton>
        </template>

        <UFormField :label="t('categoryDialog.note')">
          <UTextarea v-model="note" :maxlength="1000" :rows="2" autoresize class="w-full" />
        </UFormField>
        <UFormField :label="t('categoryDialog.tags')" :help="t('categoryDialog.tagsHelp')">
          <UInputTags v-model="tags" :max="20" :max-length="50" add-on-blur add-on-paste class="w-full" />
        </UFormField>

        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy" :disabled="splitting && !parts">{{ t('categoryDialog.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
