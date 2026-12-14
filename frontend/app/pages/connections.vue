<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const { data: connections, refresh } = await useFetch<ConnectionOut[]>('/api/connections', {
  default: () => []
})
const { data: connectors } = await useFetch<ConnectorOut[]>('/api/connectors', {
  default: () => []
})

const connecting = ref(false)
const syncing = ref<ConnectionOut | null>(null)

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
      <h1 class="text-3xl font-bold">Connections</h1>
      <UButton @click="connecting = true">Connect a bank</UButton>
    </div>
    <p v-if="!connections.length" class="text-muted">No bank connected yet.</p>
    <ul class="space-y-3">
      <li
        v-for="c in connections"
        :key="c.id"
        class="flex items-center justify-between rounded-lg border border-default p-4"
      >
        <div>
          <div class="font-semibold">{{ c.label }}</div>
          <div v-if="c.fields.login" class="text-sm text-muted">Login: {{ c.fields.login }}</div>
          <div class="text-sm text-muted">
            {{ c.last_run ? syncStatusLabel(c.last_run).text : 'Never synced' }}
          </div>
        </div>
        <UButton @click="syncing = c">Sync</UButton>
      </li>
    </ul>
    <ConnectDialog
      v-if="connecting"
      :connectors="connectors"
      @close="connecting = false"
      @created="connecting = false; refresh()"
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
