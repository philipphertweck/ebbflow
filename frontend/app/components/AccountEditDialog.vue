<script setup lang="ts">
const props = defineProps<{ account: AccountOut }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const api = useApi()
const name = ref(props.account.display_name ?? '')
const kind = ref<AccountKind>(props.account.kind)
const error = ref('')
const busy = ref(false)

const kindItems = Object.entries(ACCOUNT_KIND_LABELS).map(([value, label]) => ({ value, label }))

async function submit() {
  busy.value = true
  error.value = ''
  const body = accountPatch(props.account, name.value, kind.value)
  try {
    if (Object.keys(body).length) await api.patchAccount(props.account.id, body)
    emit('saved')
  } catch (e) {
    error.value = errorDetail(e, 'Could not save the account')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" title="Edit account" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField label="Name">
          <UInput v-model="name" :placeholder="account.bank_name" maxlength="100" class="w-full" />
        </UFormField>
        <UFormField label="Kind" :hint="account.kind_set_by_user ? 'Kind set by you' : undefined">
          <USelect v-model="kind" :items="kindItems" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" :loading="busy">Save</UButton>
      </form>
    </template>
  </UModal>
</template>
