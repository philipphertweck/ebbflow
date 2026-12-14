<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const props = defineProps<{ connectors: ConnectorOut[] }>()
const emit = defineEmits<{ close: [], created: [] }>()

const api = useApi()
const connectorId = ref(props.connectors[0]?.id ?? '')
const label = ref('')
const values = reactive<Record<string, string>>({})
const error = ref('')
const busy = ref(false)

const plainFields = computed(
  () => props.connectors.find(c => c.id === connectorId.value)?.fields.filter(f => !f.secret) ?? []
)

async function submit() {
  busy.value = true
  error.value = ''
  try {
    const fields = Object.fromEntries(plainFields.value.map(f => [f.name, values[f.name] ?? '']))
    await api.createConnection({ connector_id: connectorId.value, label: label.value, fields })
    emit('created')
  } catch (e) {
    error.value = errorDetail(e, 'Could not connect the bank')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" title="Connect a bank" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField label="Bank">
          <USelect
            v-model="connectorId"
            :items="connectors.map(c => ({ label: c.name, value: c.id }))"
            class="w-full"
          />
        </UFormField>
        <UFormField label="Label">
          <UInput v-model="label" required class="w-full" />
        </UFormField>
        <UFormField v-for="f in plainFields" :key="f.name" :label="f.label">
          <UInput v-model="values[f.name]" :type="f.type" required class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" :loading="busy">Connect</UButton>
      </form>
    </template>
  </UModal>
</template>
