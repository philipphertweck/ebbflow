<script setup lang="ts">
const props = defineProps<{ transaction: TransactionOut, categories: CategoryOut[] }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const { t, locale } = useI18n()
const api = useApi()
const toast = useToast()
const AUTO = 'auto'
const selected = ref(props.transaction.category_id === null ? AUTO : String(props.transaction.category_id))
const always = ref(true)
const error = ref('')
const busy = ref(false)

const items = computed(() => categoryItems(t, props.categories, locale.value, [
  { label: t('categoryDialog.automatic'), value: AUTO }
]))
const canLearn = computed(() => props.transaction.learnable && selected.value !== AUTO)

async function submit() {
  busy.value = true
  error.value = ''
  const learn = canLearn.value && always.value
  try {
    const result = await api.setTransactionCategory(props.transaction.id, {
      category_id: selected.value === AUTO ? null : Number(selected.value),
      learn
    })
    if (learn) toast.add({ title: t('categoryDialog.updated', result.others_updated), color: 'success' })
    emit('saved')
  } catch (e) {
    error.value = errorDetail(e, t('categoryDialog.saveFailed'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t('categoryDialog.title')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('categoryDialog.category')">
          <USelect v-model="selected" :items="items" class="w-full" />
        </UFormField>
        <UCheckbox
          v-if="canLearn"
          v-model="always"
          :label="t('categoryDialog.always', { name: transaction.counterparty_name })"
        />
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" :loading="busy">{{ t('categoryDialog.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
