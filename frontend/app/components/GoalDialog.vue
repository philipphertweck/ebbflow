<script setup lang="ts">
const props = defineProps<{
  // null: a new goal
  goal: GoalOut | null
  accounts: AccountOut[]
}>()
const emit = defineEmits<{ close: [], saved: [] }>()

const MANUAL = 'manual'
const { t, locale } = useI18n()
const api = useApi()
const input = (value: string | null | undefined) => (value ? amountInput(value, locale.value) : '')

const name = ref(props.goal?.name ?? '')
const target = ref(input(props.goal?.target))
const date = ref(props.goal?.target_date ?? '')
const source = ref(props.goal?.account_id ? String(props.goal.account_id) : MANUAL)
// With a linked account, `saved` is its balance and must not become a typed amount unnoticed.
const saved = ref(props.goal?.account_id ? '' : input(props.goal?.saved))
const error = ref('')
const busy = ref(false)

const sourceItems = computed(() => [
  { label: t('goals.manual'), value: MANUAL },
  ...props.accounts.map(a => ({ label: a.name, value: String(a.id) }))
])
const manual = computed(() => source.value === MANUAL)
const parsedTarget = computed(() => parseAmount(target.value))
const parsedSaved = computed(() => parseAmount(saved.value, true))
const ready = computed(() => !!parsedTarget.value && (!manual.value || parsedSaved.value !== null))
const invalid = (text: string, parsed: string | null) => text.trim() !== '' && parsed === null

async function submit() {
  if (!ready.value) return
  busy.value = true
  error.value = ''
  const body = {
    name: name.value,
    target: parsedTarget.value!,
    target_date: date.value || null,
    account_id: manual.value ? null : Number(source.value),
    saved: manual.value ? parsedSaved.value : null
  }
  try {
    if (props.goal) await api.putGoal(props.goal.id, body)
    else await api.createGoal(body)
    emit('saved')
  } catch (e) {
    error.value = goalErrorText(t, errorStatus(e))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t(goal ? 'goals.editTitle' : 'goals.addTitle')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('goals.name')">
          <UInput v-model="name" required maxlength="100" pattern=".*\S.*" class="w-full" />
        </UFormField>
        <UFormField :label="t('goals.target')" :error="invalid(target, parsedTarget) ? t('budgets.amountInvalid') : undefined">
          <UInput v-model="target" required inputmode="decimal" autocomplete="off" class="w-full" />
        </UFormField>
        <UFormField :label="t('goals.date')">
          <UInput v-model="date" type="date" class="w-full" />
        </UFormField>
        <UFormField :label="t('goals.source')">
          <USelect v-model="source" :items="sourceItems" class="w-full" />
        </UFormField>
        <UFormField
          v-if="manual"
          :label="t('goals.saved')"
          :error="invalid(saved, parsedSaved) ? t('goals.savedInvalid') : undefined"
        >
          <UInput v-model="saved" required inputmode="decimal" autocomplete="off" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy" :disabled="!ready">{{ t('budgets.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
