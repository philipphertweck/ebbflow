<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const { data: connections, refresh } = await useFetch<ConnectionOut[]>('/api/connections', {
  default: () => []
})
const { data: connectors } = await useFetch<ConnectorOut[]>('/api/connectors', {
  default: () => []
})

const { t } = useI18n()
const connecting = ref(false)
const syncing = ref<ConnectionOut | null>(null)
const deleting = ref<ConnectionOut | null>(null)

// Reopening the page during a live run resumes it inside the sync dialog (first live run only).
onMounted(() => {
  syncing.value = connections.value.find(c => liveRun(c)) ?? null
})

const initialRun = computed(() => (syncing.value ? liveRun(syncing.value) : null))

function closeSync() {
  syncing.value = null
  refresh()
}
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-3xl font-bold">{{ t('connections.title') }}</h1>
      <UButton @click="connecting = true">{{ t('connections.connect') }}</UButton>
    </div>
    <p v-if="!connections.length" class="text-muted">{{ t('connections.empty') }}</p>
    <ul class="space-y-3">
      <li
        v-for="c in connections"
        :key="c.id"
        class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-default p-4"
      >
        <div>
          <div class="font-semibold">{{ c.label }}</div>
          <div v-if="c.fields.login" class="text-sm text-muted">{{ t('connections.login', { login: c.fields.login }) }}</div>
          <div class="text-sm text-muted">
            {{ c.last_run ? syncStatusLabel(t, c.last_run).text : t('connections.neverSynced') }}
          </div>
        </div>
        <div class="flex gap-2">
          <UButton @click="syncing = c">{{ t('connections.sync') }}</UButton>
          <UButton
            color="error"
            variant="soft"
            :data-testid="`delete-${c.id}`"
            :aria-label="`${t('connections.delete')}: ${c.label}`"
            @click="deleting = c"
          >
            {{ t('connections.delete') }}
          </UButton>
        </div>
      </li>
    </ul>
    <ConnectDialog
      v-if="connecting"
      :connectors="connectors"
      @close="connecting = false"
      @created="connecting = false; refresh()"
    />
    <DeleteConnectionDialog
      v-if="deleting"
      :connection="deleting"
      @close="deleting = null; refresh()"
      @deleted="deleting = null; refresh()"
    />
    <SyncDialog
      v-if="syncing"
      :key="syncing.id"
      :connection="syncing"
      :connector="connectors.find(k => k.id === syncing!.connector_id)"
      :initial-run="initialRun"
      @close="closeSync"
      @finished="refresh()"
    />
  </UContainer>
</template>
