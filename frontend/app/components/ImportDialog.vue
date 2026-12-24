<script setup lang="ts">
// The file content lives only in this component: closing the dialog drops it.
const props = defineProps<{
  // null: a new CSV account
  connection: ConnectionOut | null
  account: AccountOut | undefined
}>()
const emit = defineEmits<{ close: [] }>()

const NONE = '\u0000' // select value for "no column"; a file with NUL bytes is refused
const { t, locale } = useI18n()
const api = useApi()
const nextPreview = createSequence()

const step = ref<'file' | 'columns' | 'done'>('file')
const file = shallowRef<File | null>(null)
const content = shallowRef('')
const label = ref('')
const kind = ref<AccountKind>('current')
const currency = ref('EUR')

const preview = shallowRef<ImportPreviewOut | null>(null)
const mapping = ref<ColumnMapping>({})
const split = ref(false) // debit and credit instead of one amount column
// Only what the user chose is sent; otherwise the backend's remembered or guessed value applies.
const mappingChanged = ref(false)
const dateFormat = ref<DateFormat>()
const decimal = ref<DecimalMark>()

const balance = ref('')
const balanceDate = ref(localToday())
const loading = ref(false)
const submitting = ref(false)
const error = ref('')
const refused = shallowRef<RowError[]>([])
const result = shallowRef<ImportOut | null>(null)

// camt, MT940 and OFX: no column step, and the file may bring currency and balance
const statement = computed(() => (preview.value && preview.value.format !== 'csv' ? preview.value : null))
const fileCurrency = computed(() => (props.connection ? null : statement.value?.currency ?? null))
// The backend stores the file's balance when none is sent, so the fields must not be left empty.
const fileBalance = computed(() => statement.value?.balance != null)
const balanceError = computed(() => {
  if (parsedBalance.value === null) return t('import.balanceInvalid')
  return fileBalance.value && parsedBalance.value === undefined ? t('import.balanceRequired') : undefined
})
const rowCurrency = (row: ImportPreviewOut['rows'][number]) =>
  props.account?.currency ?? (statement.value ? statement.value.currency ?? currency.value.toUpperCase() : row.currency)

const parsedBalance = computed(() => (balance.value.trim() ? parseBalance(balance.value) : undefined))
const errors = computed(() => (refused.value.length ? refused.value : preview.value?.errors ?? []))
const ready = computed(() =>
  !loading.value && !error.value && !refused.value.length && !balanceError.value
  && preview.value !== null && canImport(preview.value, mapping.value)
)

const kindItems = computed(() => ACCOUNT_KINDS.map(value => ({ value, label: accountKindLabel(t, value) })))
const columnItems = computed(() => [
  { value: NONE, label: t('import.unused') },
  ...(preview.value?.columns ?? []).map(c => ({ value: c, label: c }))
])
const fields = computed<ColumnField[]>(() => [
  'date', ...(split.value ? ['debit', 'credit'] as const : ['amount'] as const),
  'counterparty', 'value_date', 'iban', 'currency'
])
const dateItems = computed(() =>
  Object.entries(DATE_FORMATS).map(([value, key]) => ({ value: value as DateFormat, label: t(`import.dateFormat.${key}`) }))
)
const decimalItems = computed(() => [
  { value: ',' as const, label: t('import.decimal.comma') },
  { value: '.' as const, label: t('import.decimal.point') }
])

function failureText(e: unknown) {
  return importMessage(t, errorDetail(e, t('import.failed')))
}

async function runPreview() {
  const current = nextPreview()
  loading.value = true
  refused.value = []
  try {
    const answer = await api.previewImport({
      content: content.value,
      connection_id: props.connection?.id,
      mapping: mappingChanged.value ? mapping.value : undefined,
      date_format: dateFormat.value,
      decimal: decimal.value
    })
    if (!current()) return
    preview.value = answer
    if (!mappingChanged.value) {
      mapping.value = { ...answer.mapping }
      split.value = !answer.mapping?.amount && Boolean(answer.mapping?.debit || answer.mapping?.credit)
    }
    error.value = ''
  } catch (e) {
    if (current()) error.value = failureText(e)
  } finally {
    if (current()) loading.value = false
  }
}

function chooseFile(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null
  if (fileBalance.value) { // the balance belonged to the previous file
    balance.value = ''
    balanceDate.value = localToday()
  }
  preview.value = null
  error.value = ''
}

async function openFile() {
  if (!file.value) return
  if (file.value.size > MAX_FILE_BYTES) {
    error.value = t('import.message.tooLarge')
    return
  }
  preview.value = null
  mapping.value = {}
  mappingChanged.value = false
  dateFormat.value = undefined
  decimal.value = undefined
  error.value = ''
  loading.value = true
  try {
    content.value = await readBase64(file.value)
  } catch {
    error.value = t('import.message.unreadable')
    loading.value = false
    return
  }
  await runPreview()
  // runPreview has set it; TypeScript only sees the null from above
  const answer = preview.value as ImportPreviewOut | null
  if (!answer) return
  if (answer.balance !== null && answer.balance_date) {
    balance.value = formatAmountInput(answer.balance, locale.value)
    balanceDate.value = answer.balance_date
  }
  step.value = 'columns'
}

function back() {
  nextPreview() // drop an answer that is still on its way
  loading.value = false
  error.value = ''
  refused.value = []
  step.value = 'file'
}

function change(patch: Partial<ColumnMapping>) {
  mapping.value = { ...mapping.value, ...patch }
  mappingChanged.value = true
  runPreview()
}

function setSplit(value: boolean) {
  split.value = value
  change(value ? { amount: null } : { debit: null, credit: null })
}

function setDateFormat(value: DateFormat) {
  dateFormat.value = value
  runPreview()
}

function setDecimal(value: DecimalMark) {
  decimal.value = value
  runPreview()
}

async function submit() {
  if (!ready.value || !preview.value) return
  submitting.value = true
  error.value = ''
  try {
    result.value = await api.importCsv({
      content: content.value,
      ...(statement.value
        ? {}
        : { mapping: mapping.value, date_format: preview.value.date_format, decimal: preview.value.decimal }),
      ...(props.connection
        ? { connection_id: props.connection.id }
        : { account: { label: label.value.trim(), kind: kind.value, currency: fileCurrency.value ?? currency.value.toUpperCase() } }),
      ...(parsedBalance.value ? { balance: parsedBalance.value, balance_date: balanceDate.value || null } : {})
    })
    content.value = ''
    step.value = 'done'
  } catch (e) {
    refused.value = rowErrors(e)
    if (!refused.value.length) error.value = failureText(e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <UModal
    :open="true"
    :title="connection ? t('import.titleFor', { label: connection.label }) : t('import.title')"
    :dismissible="step !== 'columns'"
    :close="!submitting"
    :ui="{ content: 'sm:max-w-3xl' }"
    @update:open="emit('close')"
  >
    <template #body>
      <form v-show="step === 'file'" class="space-y-4" @submit.prevent="openFile">
        <p class="text-sm text-muted">{{ t('import.intro') }}</p>
        <UFormField :label="t('import.file')">
          <UInput type="file" accept=".csv,.xml,.sta,.mt940,.940,.txt,.ofx,.qfx,text/csv" required class="w-full" @change="chooseFile" />
        </UFormField>
        <p v-if="connection && account" class="text-sm">
          {{ connection.label }} · {{ accountKindLabel(t, account.kind) }} · {{ account.currency }}
        </p>
        <template v-else-if="!connection">
          <UFormField :label="t('import.label')">
            <UInput v-model="label" required maxlength="255" pattern=".*\S.*" class="w-full" />
          </UFormField>
          <div class="grid gap-4 sm:grid-cols-2">
            <UFormField :label="t('import.kind')">
              <USelect v-model="kind" :items="kindItems" class="w-full" />
            </UFormField>
            <UFormField :label="t('import.currency')">
              <UInput v-model="currency" required maxlength="3" pattern="[A-Za-z]{3}" class="w-full" />
            </UFormField>
          </div>
        </template>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="loading">{{ t('import.next') }}</UButton>
      </form>

      <form v-if="step === 'columns' && preview" class="space-y-4" @submit.prevent="submit">
        <p class="text-sm text-muted">{{ t(statement ? 'import.sameDaysStatement' : 'import.sameDays') }}</p>
        <template v-if="statement">
          <p class="font-semibold" data-testid="import-format">
            {{ t('import.detected', { format: FORMAT_NAMES[statement.format] }) }}
          </p>
          <UFormField v-if="fileCurrency" :label="t('import.currency')" :help="t('import.currencyFromFile')">
            <UInput :model-value="fileCurrency" disabled class="w-full" />
          </UFormField>
        </template>
        <div v-else class="grid gap-3 sm:grid-cols-2">
          <UFormField :label="t('import.amountMode')" class="sm:col-span-2">
            <USelect
              :model-value="split ? 'split' : 'single'"
              :items="[{ value: 'single', label: t('import.oneColumn') }, { value: 'split', label: t('import.twoColumns') }]"
              class="w-full"
              @update:model-value="setSplit($event === 'split')"
            />
          </UFormField>
          <UFormField v-for="f in fields" :key="f" :label="t(`import.field.${f}`)">
            <USelect
              :model-value="mapping[f] ?? NONE"
              :items="columnItems"
              class="w-full"
              @update:model-value="change({ [f]: $event === NONE ? null : $event })"
            />
          </UFormField>
          <UFormField :label="t('import.field.purpose')">
            <USelect
              :model-value="mapping.purpose ?? []"
              :items="preview.columns"
              :placeholder="t('import.unused')"
              multiple
              class="w-full"
              @update:model-value="change({ purpose: $event })"
            />
          </UFormField>
          <UFormField :label="t('import.dateFormatLabel')">
            <USelect
              :model-value="preview.date_format ?? undefined"
              :items="dateItems"
              class="w-full"
              @update:model-value="setDateFormat"
            />
          </UFormField>
          <UFormField :label="t('import.decimalLabel')">
            <USelect
              :model-value="decimal ?? preview.decimal ?? undefined"
              :items="decimalItems"
              :placeholder="t('import.choose')"
              class="w-full"
              @update:model-value="setDecimal"
            />
          </UFormField>
        </div>

        <UAlert
          v-if="!statement && !mappingComplete(mapping)"
          color="info"
          variant="soft"
          :title="t('import.incomplete')"
        />
        <UAlert v-else-if="preview.decimal_ambiguous" color="warning" variant="soft" :title="t('import.ambiguous')" />

        <section v-if="statement || preview.total" class="space-y-2" :aria-busy="loading">
          <h3 class="font-semibold">{{ t('import.preview') }}</h3>
          <p class="text-sm text-muted" data-testid="import-counts">
            <template v-if="statement">
              {{ t('import.entries', preview.total) }}, {{ t('import.skippedPending', preview.skipped) }}
            </template>
            <template v-else>{{ t('import.rows', preview.total) }}, {{ t('import.skipped', preview.skipped) }}</template>
          </p>
          <div v-if="preview.rows.length" class="overflow-x-auto">
            <table class="w-full text-sm" data-testid="import-preview">
              <thead>
                <tr class="border-b border-line text-left">
                  <th class="py-1 pr-3">{{ t('transactions.date') }}</th>
                  <th class="py-1 pr-3">{{ t('transactions.counterparty') }}</th>
                  <th class="hidden py-1 pr-3 sm:table-cell">{{ t('transactions.purpose') }}</th>
                  <th class="py-1 text-right">{{ t('transactions.amount') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, i) in preview.rows" :key="i" class="border-b border-line align-top">
                  <td class="py-1 pr-3 whitespace-nowrap">{{ formatBalanceDate(row.booking_date, locale) }}</td>
                  <td class="py-1 pr-3 wrap-anywhere">
                    {{ row.counterparty_name }}
                    <!-- Narrow screens: the purpose below the name, so the amount stays in view. -->
                    <div class="text-muted sm:hidden">{{ row.purpose }}</div>
                  </td>
                  <td class="hidden py-1 pr-3 wrap-anywhere sm:table-cell">{{ row.purpose }}</td>
                  <td class="py-1 text-right whitespace-nowrap">{{ formatMoney(row.amount, rowCurrency(row), locale) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <UAlert v-if="errors.length" color="error" variant="soft" :title="t('import.errors')">
          <template #description>
            <ul>
              <li v-for="(e, i) in errors" :key="i">{{ rowErrorText(t, e) }}</li>
            </ul>
          </template>
        </UAlert>

        <div class="grid gap-3 sm:grid-cols-2">
          <UFormField
            :label="t(fileBalance ? 'import.balanceFromFile' : 'import.balance')"
            :help="t(fileBalance ? 'import.balanceFileHint' : 'import.balanceHint')"
            :error="balanceError"
          >
            <UInput v-model="balance" autocomplete="off" class="w-full" />
          </UFormField>
          <UFormField :label="t('import.balanceDate')">
            <UInput v-model="balanceDate" type="date" :max="localToday()" :required="fileBalance" class="w-full" />
          </UFormField>
        </div>

        <UAlert v-if="error" color="error" :title="error" />
        <div class="flex gap-2 max-sm:flex-col">
          <UButton type="submit" :disabled="!ready" :loading="submitting">{{ t('import.submit') }}</UButton>
          <UButton color="neutral" variant="outline" :disabled="submitting" @click="back">{{ t('import.back') }}</UButton>
        </div>
      </form>

      <div v-if="step === 'done' && result" class="space-y-4">
        <ul data-testid="import-result">
          <li>{{ t('import.new', result.new) }}</li>
          <li>{{ t('import.duplicates', result.duplicates) }}</li>
          <li>{{ t(statement ? 'import.skippedPending' : 'import.skippedRows', result.skipped) }}</li>
        </ul>
        <UButton class="max-sm:w-full" @click="emit('close')">{{ t('import.done') }}</UButton>
      </div>
    </template>
  </UModal>
</template>
