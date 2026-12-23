<script setup lang="ts">
const props = defineProps<{ connection: ConnectionOut }>()
const emit = defineEmits<{ close: [], deleted: [] }>()

const { t } = useI18n()
const api = useApi()
const error = ref('')
const busy = ref(false)

async function confirm() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await api.deleteConnection(props.connection.id)
    emit('deleted')
  } catch (e) {
    error.value = deleteErrorText(t, errorStatus(e))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal
    :open="true"
    :title="t('connections.deleteTitle')"
    :dismissible="!busy"
    @update:open="emit('close')"
  >
    <template #body>
      <div class="space-y-4">
        <p>{{ t('connections.deleteText', { label: connection.label }) }}</p>
        <UAlert v-if="error" color="error" :title="error" />
        <div class="flex justify-end gap-2">
          <UButton color="neutral" variant="outline" :disabled="busy" @click="emit('close')">
            {{ t('connections.cancel') }}
          </UButton>
          <UButton color="error" :loading="busy" @click="confirm">
            {{ t('connections.delete') }}
          </UButton>
        </div>
      </div>
    </template>
  </UModal>
</template>
