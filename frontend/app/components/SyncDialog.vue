<script setup lang="ts">
import type { components } from '~/types/api'

type ConnectorOut = components['schemas']['ConnectorOut']

const props = defineProps<{
  connection: ConnectionOut
  connector: ConnectorOut | undefined
  // A run that was already live when the page opened: resume polling instead of asking for secrets.
  initialRun: SyncRunOut | null
}>()
const emit = defineEmits<{ close: [], finished: [] }>()

const { t } = useI18n()
const api = useApi()
const run = ref<SyncRunOut | null>(props.initialRun)
const secrets = reactive<Record<string, string>>({})
const answerText = ref('')
const startError = ref('')
const answerError = ref('')
const busy = ref(false)

const secretFields = computed(() => props.connector?.fields.filter(f => f.secret) ?? [])
const status = computed(() => (run.value ? syncStatusLabel(t, run.value) : null))

function clearSecrets() {
  for (const key of Object.keys(secrets)) secrets[key] = ''
}

const poller = createRunPoller({
  fetchRun: () => api.syncRun(run.value!.id),
  onUpdate: (r) => {
    run.value = r
    if (!isLive(r.status)) emit('finished')
  }
})

async function resumeLiveRun() {
  // Another tab or an earlier dialog already started a sync: pick up its live run.
  try {
    const live = (await api.connections()).find(c => c.id === props.connection.id)
    const r = live ? liveRun(live) : null
    if (r) {
      run.value = r
      poller.start()
    }
  } catch {
    // keep the 409 message
  }
}

async function start() {
  busy.value = true
  startError.value = ''
  try {
    // the PIN is never kept, whether the start worked or not
    const { run_id } = await startSyncAndClear(secrets, body =>
      api.startSync(props.connection.id, { secrets: body })
    )
    run.value = await api.syncRun(run_id)
    if (isLive(run.value.status)) poller.start() // no-op when the dialog was closed meanwhile
  } catch (e) {
    startError.value = startErrorText(t, errorStatus(e))
    if (errorStatus(e) === 409) await resumeLiveRun()
  } finally {
    busy.value = false
  }
}

async function sendAnswer() {
  if (!run.value) return
  busy.value = true
  answerError.value = ''
  try {
    await api.answer(run.value.id, { text: answerText.value })
  } catch (e) {
    answerError.value = t(errorStatus(e) === 409 ? 'sync.noQuestion' : 'sync.answerFailed')
  } finally {
    answerText.value = ''
    busy.value = false
  }
}

function close() {
  clearSecrets()
  emit('close')
}

watch(() => run.value?.status, () => {
  answerError.value = ''
})

onMounted(() => {
  if (run.value && isLive(run.value.status)) poller.start()
})
onBeforeUnmount(() => {
  poller.stop()
  clearSecrets()
})
</script>

<template>
  <UModal :open="true" :title="t('sync.title', { label: connection.label })" @update:open="close">
    <template #body>
      <div class="space-y-4">
        <form v-if="!run" class="space-y-4" @submit.prevent="start">
          <UFormField v-for="f in secretFields" :key="f.name" :label="fieldLabel(t, f)">
            <UInput
              v-model="secrets[f.name]"
              type="password"
              autocomplete="off"
              v-bind="fieldAttrs(connection.connector_id, f.name)"
              required
              class="w-full"
            />
          </UFormField>
          <UAlert v-if="startError" color="error" :title="startError" />
          <UButton type="submit" class="max-sm:w-full" :loading="busy">{{ t('sync.start') }}</UButton>
        </form>
        <template v-else>
          <UAlert v-if="status" :color="status.tone" :title="status.text" />
          <form
            v-if="run.status === 'awaiting_input'"
            class="space-y-2"
            @submit.prevent="sendAnswer"
          >
            <UInput v-model="answerText" autocomplete="off" required :disabled="busy" class="w-full" />
            <UAlert v-if="answerError" color="error" :title="answerError" />
            <UButton type="submit" class="max-sm:w-full" :loading="busy" :disabled="busy">{{ t('sync.send') }}</UButton>
          </form>
        </template>
      </div>
    </template>
  </UModal>
</template>
