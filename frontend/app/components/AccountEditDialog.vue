<script setup lang="ts">
const props = defineProps<{ account: AccountOut }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const { t } = useI18n()
const api = useApi()
const name = ref(props.account.display_name ?? '')
const kind = ref<AccountKind>(props.account.kind)
const error = ref('')
const busy = ref(false)

const kindItems = computed(() => ACCOUNT_KINDS.map(value => ({ value, label: accountKindLabel(t, value) })))

async function submit() {
  busy.value = true
  error.value = ''
  const body = accountPatch(props.account, name.value, kind.value)
  try {
    if (Object.keys(body).length) await api.patchAccount(props.account.id, body)
    emit('saved')
  } catch (e) {
    error.value = errorDetail(e, t('accounts.saveFailed'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t('accounts.editTitle')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('accounts.name')">
          <UInput v-model="name" :placeholder="account.bank_name" maxlength="100" class="w-full" />
        </UFormField>
        <UFormField :label="t('accounts.kind')" :hint="account.kind_set_by_user ? t('accounts.kindSetByUser') : undefined">
          <USelect v-model="kind" :items="kindItems" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy">{{ t('accounts.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
