<script setup lang="ts">
const emit = defineEmits<{ close: [] }>()

const { t } = useI18n()
const api = useApi()
const toast = useToast()
const oldPassword = ref('')
const newPassword = ref('')
const repeat = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  const invalid = newPasswordProblem(newPassword.value, repeat.value)
  error.value = invalid ? t(invalid) : ''
  busy.value = true
  try {
    if (!invalid) {
      await api.changePassword({ old_password: oldPassword.value, new_password: newPassword.value })
      toast.add({ title: t('auth.changed'), color: 'success' })
      emit('close')
    }
  } catch (e) {
    error.value = errorStatus(e) === 401 ? t('auth.wrongOldPassword') : authErrorText(t, e)
  } finally {
    oldPassword.value = newPassword.value = repeat.value = ''
    busy.value = false
  }
}
</script>

<template>
  <UModal :open="true" :title="t('auth.changePassword')" @update:open="emit('close')">
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UFormField :label="t('auth.oldPassword')">
          <UInput v-model="oldPassword" type="password" autocomplete="current-password" required autofocus maxlength="200" class="w-full" />
        </UFormField>
        <UFormField :label="t('auth.newPassword')" :help="t('auth.minLength')">
          <UInput v-model="newPassword" type="password" autocomplete="new-password" required maxlength="200" class="w-full" />
        </UFormField>
        <UFormField :label="t('auth.repeat')">
          <UInput v-model="repeat" type="password" autocomplete="new-password" required maxlength="200" class="w-full" />
        </UFormField>
        <UAlert v-if="error" color="error" :title="error" role="alert" />
        <UButton type="submit" class="max-sm:w-full" :loading="busy" :disabled="busy">{{ t('auth.save') }}</UButton>
      </form>
    </template>
  </UModal>
</template>
