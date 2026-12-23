<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const { data: connections, refresh } = await useFetch<ConnectionOut[]>('/api/connections', {
  default: () => []
})
const { data: accounts, refresh: refreshAccounts } = await useFetch<AccountOut[]>('/api/accounts', {
  default: () => []
})
const { data: connectors } = await useFetch<ConnectorOut[]>('/api/connectors', {
  default: () => []
})

const { t } = useI18n()
const connecting = ref(false)
const syncing = ref<ConnectionOut | null>(null)
const deleting = ref<ConnectionOut | null>(null)
// 'new': a new CSV account; a connection: another file for its account.
const importing = ref<ConnectionOut | 'new' | null>(null)

const accountOf = (c: ConnectionOut) => accounts.value.find(a => a.connection_id === c.id)
const reload = () => Promise.all([refresh(), refreshAccounts()])

function closeImport() {
  importing.value = null
  reload()
}

// Reopening the page during a live run resumes it inside the sync dialog (first live run only).
onMounted(() => {
  syncing.value = connections.value.find(c => liveRun(c)) ?? null
})

const initialRun = computed(() => (syncing.value ? liveRun(syncing.value) : null))

function closeSync() {
  syncing.value = null
  reload()
}
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-3xl font-bold">{{ t('connections.title') }}</h1>
      <div class="flex flex-wrap gap-2">
        <UButton variant="outline" @click="importing = 'new'">{{ t('connections.importFile') }}</UButton>
        <UButton @click="connecting = true">{{ t('connections.connect') }}</UButton>
      </div>
    </div>
    <p v-if="!connections.length" class="text-muted">{{ t('connections.empty') }}</p>
    <ul class="space-y-3">
      <li
        v-for="c in connections"
        :key="c.id"
        class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-default p-4"
      >
        <div class="min-w-0 flex-1 basis-60">
          <div class="font-semibold break-words">{{ c.label }}</div>
          <div v-if="c.fields.login" class="text-sm text-muted">{{ t('connections.login', { login: c.fields.login }) }}</div>
          <template v-if="c.connector_id === 'csv'">
            <div class="text-sm text-muted">{{ t('connections.csv') }}</div>
            <div v-if="accountOf(c)?.balance === null" class="text-sm text-warning">{{ t('connections.noBalance') }}</div>
          </template>
          <div v-else class="text-sm text-muted">
            {{ c.last_run ? syncStatusLabel(t, c.last_run).text : t('connections.neverSynced') }}
          </div>
        </div>
        <div class="flex gap-2">
          <UButton
            v-if="c.connector_id === 'csv'"
            :aria-label="`${t('connections.importFile')}: ${c.label}`"
            @click="importing = c"
          >
            {{ t('connections.importFile') }}
          </UButton>
          <UButton v-else @click="syncing = c">{{ t('connections.sync') }}</UButton>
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
      @created="connecting = false; reload()"
    />
    <DeleteConnectionDialog
      v-if="deleting"
      :connection="deleting"
      @close="deleting = null; reload()"
      @deleted="deleting = null; reload()"
    />
    <SyncDialog
      v-if="syncing"
      :key="syncing.id"
      :connection="syncing"
      :connector="connectors.find(k => k.id === syncing!.connector_id)"
      :initial-run="initialRun"
      @close="closeSync"
      @finished="reload()"
    />
    <ImportDialog
      v-if="importing"
      :connection="importing === 'new' ? null : importing"
      :account="importing === 'new' ? undefined : accountOf(importing)"
      @close="closeImport"
    />
  </UContainer>
</template>
