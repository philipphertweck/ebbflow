<script setup lang="ts">
const props = defineProps<{
  // null: a new budget, the category is chosen here
  budget: BudgetStatusOut | null
  // the categories offered for a new budget, or the one of the budget
  categories: CategoryOut[]
}>()
const emit = defineEmits<{ close: [], saved: [] }>()

const { t, locale } = useI18n()
const api = useApi()
const category = ref(props.budget ? String(props.budget.category_id) : undefined)
const amount = ref(props.budget ? amountInput(props.budget.amount, locale.value) : '')
const error = ref('')
const busy = ref(false)

const items = computed(() => categoryItems(t, props.categories, locale.value))
const parsed = computed(() => parseAmount(amount.value))
const invalid = computed(() => amount.value.trim() !== '' && parsed.value === null)

async function submit() {
  if (!category.value || !parsed.value) return
  busy.value = true
  error.value = ''
  try {
    await api.putBudget(Number(category.value), { amount: parsed.value })
    emit('saved')
  } catch {
    error.value = t('budgets.saveFailed')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t(budget ? 'budgets.editTitle' : 'budgets.addTitle')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('transactions.category')">
          <USelect v-model="category" :items="items" :disabled="!!budget" :placeholder="t('categories.choose')" class="w-full" />
        </UFormField>
        <UFormField
          :label="t('budgets.amount')"
          :help="t('budgets.amountHint')"
          :error="invalid ? t('budgets.amountInvalid') : undefined"
        >
          <UInput v-model="amount" required inputmode="decimal" autocomplete="off" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy" :disabled="!category || !parsed">{{ t('budgets.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
