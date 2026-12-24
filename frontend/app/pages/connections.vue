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

const { t, locale } = useI18n()
useHead({ title: () => t('connections.title') })
const connecting = ref(false)
const syncing = ref<ConnectionOut | null>(null)
const deleting = ref<ConnectionOut | null>(null)
// 'new': a new CSV account; a connection: another file for its account.
const importing = ref<ConnectionOut | 'new' | null>(null)

const rowActions = (c: ConnectionOut) => [
  { label: t('connections.delete'), icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => (deleting.value = c) }
]
const STATE = {
  info: { icon: 'i-lucide-loader-circle', class: 'text-muted' },
  warning: { icon: 'i-lucide-clock', class: 'text-warning' },
  success: { icon: 'i-lucide-circle-check', class: 'text-muted' },
  error: { icon: 'i-lucide-circle-alert', class: 'text-error' }
}
function lastRun(c: ConnectionOut) {
  if (!c.last_run) return null
  const { text, tone } = syncStatusLabel(t, c.last_run)
  const at = c.last_run.finished_at ?? c.last_run.started_at
  return { text, ...STATE[tone], date: formatDateTime(at, locale.value) }
}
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
  <div>
    <PageHeader :title="t('connections.title')">
      <!-- Not the actions slot: on the phone the buttons take a row of their own, in equal columns. -->
      <div class="grid w-full auto-cols-fr grid-flow-col gap-2.5 sm:ml-auto sm:flex sm:w-auto">
        <UButton color="neutral" variant="outline" icon="i-lucide-upload" :ui="{ leadingIcon: 'max-sm:hidden' }" @click="importing = 'new'">{{ t('connections.importFile') }}</UButton>
        <UButton v-if="connections.length" icon="i-lucide-plus" :ui="{ leadingIcon: 'max-sm:hidden' }" @click="connecting = true">{{ t('connections.connect') }}</UButton>
      </div>
    </PageHeader>
    <div v-if="!connections.length" class="flex flex-col items-start gap-3">
      <p class="text-muted">{{ t('connections.empty') }}</p>
      <UButton icon="i-lucide-plus" @click="connecting = true">{{ t('connections.connect') }}</UButton>
    </div>
    <ul class="grid gap-2.5 sm:gap-4 xl:grid-cols-2">
      <li v-for="c in connections" :key="c.id" class="flex min-w-0 flex-col gap-3 rounded-md bg-panel p-4 sm:p-[22px]">
        <div class="flex items-start justify-between gap-2">
          <h2 class="min-w-0 text-[16px] font-semibold break-words">{{ c.label }}</h2>
          <div class="-mt-2.5 -mr-2 shrink-0">
            <RowMenu :label="t('connections.actions', { label: c.label })" :items="rowActions(c)" />
          </div>
        </div>
        <div class="min-w-0 flex-1 text-sm">
          <p v-if="c.fields.login" class="break-words text-muted">{{ t('connections.login', { login: c.fields.login }) }}</p>
          <template v-if="c.connector_id === 'csv'">
            <p class="text-muted">{{ t('connections.csv') }}</p>
            <p v-if="accountOf(c)?.balance === null" class="flex gap-1.5 text-warning">
              <UIcon name="i-lucide-triangle-alert" class="mt-0.5 size-4 shrink-0" />{{ t('connections.noBalance') }}
            </p>
          </template>
          <template v-else-if="lastRun(c)">
            <p class="text-muted">{{ t('connections.lastSync', { date: lastRun(c)!.date }) }}</p>
            <p class="flex gap-1.5 break-words" :class="lastRun(c)!.class">
              <UIcon :name="lastRun(c)!.icon" class="mt-0.5 size-4 shrink-0" /><span class="min-w-0">{{ lastRun(c)!.text }}</span>
            </p>
          </template>
          <p v-else class="text-muted">{{ t('connections.neverSynced') }}</p>
        </div>
        <UButton
          v-if="c.connector_id === 'csv'"
          class="self-start"
          icon="i-lucide-upload"
          :aria-label="`${t('connections.importFile')}: ${c.label}`"
          @click="importing = c"
        >
          {{ t('connections.importFile') }}
        </UButton>
        <UButton v-else class="self-start" icon="i-lucide-refresh-cw" @click="syncing = c">{{ t('connections.sync') }}</UButton>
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
  </div>
</template>
