<script setup lang="ts">
const { t } = useI18n()
const route = useRoute()
const api = useApi()
const auth = useAuth()
const { health } = await useHealth()

const password = ref('')
const repeat = ref('')
const error = ref('')
const busy = ref(false)
// Until then a submit would be the browser's own, not ours.
const ready = ref(false)
const first = useTemplateRef('first')

const setting = computed(() => auth.value?.password_set === false)
const title = computed(() => t(setting.value ? 'auth.setTitle' : 'auth.loginTitle'))
useHead({ title: () => title.value })
const problem = computed(() => {
  if (health.value?.status !== 'ok') return healthLabel(t, health.value ?? null)
  return auth.value ? null : { tone: 'error' as const, text: t('auth.failed') }
})

// A full load, so that the next page starts with the new session and nothing else.
const leave = () => window.location.replace(safeNext(route.query.next))

onMounted(async () => {
  ready.value = true
  // SameSite=Strict: a visit coming from another site renders this page despite a session.
  if ((await fetchAuthStatus())?.logged_in) leave()
})

async function submit() {
  const invalid = setting.value ? newPasswordProblem(password.value, repeat.value) : null
  error.value = invalid ? t(invalid) : ''
  busy.value = true
  try {
    if (!invalid) {
      const body = { password: password.value }
      await (setting.value ? api.setup(body) : api.login(body))
      leave()
    }
  } catch (e) {
    error.value = authErrorText(t, e)
    // Set or reset elsewhere in the meantime: show the matching form.
    if (errorStatus(e) === 409) auth.value = await fetchAuthStatus()
  } finally {
    // like the PIN: never kept, whether it worked or not
    password.value = repeat.value = ''
    busy.value = false
    first.value?.inputRef?.focus()
  }
}
</script>

<template>
  <div>
    <div class="mx-auto max-w-sm pt-6">
      <div class="mb-8 flex items-center gap-3 text-xl font-bold">
        <img src="/icons/icon.svg" alt="" width="34" height="34">
        Ebbflow
      </div>
      <PageHeader :title="title" />
      <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
      <form v-else class="space-y-4" method="post" @submit.prevent="submit">
        <p v-if="setting" class="text-muted">{{ t('auth.setIntro') }}</p>
        <UFormField :label="t('auth.password')" :help="setting ? t('auth.minLength') : undefined">
          <UInput
            ref="first"
            v-model="password"
            type="password"
            :autocomplete="setting ? 'new-password' : 'current-password'"
            required
            autofocus
            maxlength="200"
            class="w-full"
          />
        </UFormField>
        <UFormField v-if="setting" :label="t('auth.repeat')">
          <UInput v-model="repeat" type="password" autocomplete="new-password" required maxlength="200" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" role="alert" />
        <UButton type="submit" block :loading="busy" :disabled="!ready || busy">{{ title }}</UButton>
      </form>
      <ShellSettings language-only class="mt-6 justify-center" />
    </div>
  </div>
</template>
