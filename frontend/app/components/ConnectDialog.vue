<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const props = defineProps<{ connectors: ConnectorOut[] }>()
const emit = defineEmits<{ close: [], created: [] }>()

const { t } = useI18n()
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
    error.value = errorDetail(e, t('connect.failed'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t('connect.title')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('connect.bank')">
          <USelect
            v-model="connectorId"
            :items="connectors.map(c => ({ label: c.name, value: c.id }))"
            class="w-full"
          />
        </UFormField>
        <p v-if="connectorId === 'trade_republic'" class="text-sm text-muted">{{ t('connect.tradeRepublicNote') }}</p>
        <UFormField :label="t('connect.label')">
          <UInput v-model="label" required class="w-full" />
        </UFormField>
        <UFormField v-for="f in plainFields" :key="f.name" :label="fieldLabel(t, f)">
          <UInput v-model="values[f.name]" :type="f.type" v-bind="fieldAttrs(connectorId, f.name)" required class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy">{{ t('connect.submit') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
