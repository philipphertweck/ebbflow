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

const api = useApi()
const run = ref<SyncRunOut | null>(props.initialRun)
const secrets = reactive<Record<string, string>>({})
const answerText = ref('')
const startError = ref('')
const answerError = ref('')
const busy = ref(false)

const secretFields = computed(() => props.connector?.fields.filter(f => f.secret) ?? [])
const status = computed(() => (run.value ? syncStatusLabel(run.value) : null))

function clearSecrets() {
  for (const key of Object.keys(secrets)) secrets[key] = ''
}

let timer: ReturnType<typeof setInterval> | undefined
let inflight = false

function stopPolling() {
  clearInterval(timer)
  timer = undefined
}

async function poll() {
  if (inflight || !run.value) return
  inflight = true
  try {
    run.value = await api.syncRun(run.value.id)
    if (!isLive(run.value.status)) {
      stopPolling()
      emit('finished')
    }
  } catch (e) {
    if (errorStatus(e) === 404) stopPolling() // run is gone; other errors are transient
  } finally {
    inflight = false
  }
}

function startPolling() {
  timer ??= setInterval(poll, 1000)
}

async function start() {
  busy.value = true
  startError.value = ''
  try {
    const { run_id } = await api.startSync(props.connection.id, { secrets: { ...secrets } })
    run.value = await api.syncRun(run_id)
    if (isLive(run.value.status)) startPolling()
  } catch (e) {
    startError.value = startErrorText(errorStatus(e))
  } finally {
    clearSecrets() // the PIN is never kept, whether the start worked or not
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
    answerError.value = errorStatus(e) === 409 ? 'No question is pending' : 'Could not send the answer'
  } finally {
    answerText.value = ''
    busy.value = false
  }
}

function close() {
  clearSecrets()
  emit('close')
}

onMounted(() => {
  if (run.value && isLive(run.value.status)) startPolling()
})
onBeforeUnmount(() => {
  stopPolling()
  clearSecrets()
})
</script>

<template>
  <UModal :open="true" :title="`Sync ${connection.label}`" @update:open="close">
    <template #body>
      <div class="space-y-4">
        <form v-if="!run" class="space-y-4" @submit.prevent="start">
          <UFormField v-for="f in secretFields" :key="f.name" :label="f.label">
            <UInput
              v-model="secrets[f.name]"
              type="password"
              autocomplete="off"
              required
              class="w-full"
            />
          </UFormField>
          <UAlert v-if="startError" color="error" :title="startError" />
          <UButton type="submit" :loading="busy">Start sync</UButton>
        </form>
        <template v-else>
          <UAlert v-if="status" :color="status.tone" :title="status.text" />
          <form
            v-if="run.status === 'awaiting_input'"
            class="space-y-2"
            @submit.prevent="sendAnswer"
          >
            <UInput v-model="answerText" autocomplete="off" required class="w-full" />
            <UAlert v-if="answerError" color="error" :title="answerError" />
            <UButton type="submit" :loading="busy">Send</UButton>
          </form>
        </template>
      </div>
    </template>
  </UModal>
</template>
