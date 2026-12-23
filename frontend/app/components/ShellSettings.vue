<script setup lang="ts">
import type { AppLocale } from '~/utils/i18n'

// Language and profile menu: foot of the sidebar and of the "Mehr" sheet, and the login page.
defineProps<{ languageOnly?: boolean }>()
const emit = defineEmits<{ changePassword: [] }>()

const { t, locale, locales, setLocale } = useI18n()
const api = useApi()
const toast = useToast()
const auth = useAuth()
const colorMode = useColorMode()

const langItems = computed(() => locales.value.map((l) => {
  const code = typeof l === 'string' ? l : l.code
  return {
    label: t(`lang.${code}`),
    code,
    icon: locale.value === code ? 'i-lucide-check' : undefined,
    onSelect: () => setLocale(code as AppLocale)
  }
}))

async function logout() {
  try {
    await api.logout()
    // A full load: nothing of this session stays in memory.
    window.location.replace('/login')
  } catch {
    toast.add({ title: t('auth.logoutFailed'), color: 'error' })
  }
}

// The menu renders only when open, so the stored preference cannot cause a hydration mismatch.
const profileItems = computed(() => [
  [
    { type: 'label' as const, label: t('appearance.title') },
    ...['system', 'light', 'dark'].map(value => ({
      type: 'checkbox' as const,
      label: t(`appearance.${value}`),
      checked: colorMode.preference === value,
      onUpdateChecked: () => (colorMode.preference = value)
    }))
  ],
  [
    { label: t('nav.status'), to: '/status' },
    ...(auth.value?.logged_in
      ? [
          { label: t('auth.changePassword'), onSelect: () => emit('changePassword') },
          { label: t('auth.logout'), onSelect: logout }
        ]
      : [])
  ]
])
</script>

<template>
  <div class="flex items-center gap-1">
    <UDropdownMenu :items="langItems">
      <UButton
        data-testid="lang-switch"
        :aria-label="t('lang.switch', { code: locale.toUpperCase() })"
        color="neutral"
        variant="link"
        class="font-normal text-ink"
        :label="locale.toUpperCase()"
      />
      <template #item-label="{ item }">
        <span :lang="item.code" :data-testid="`lang-${item.code}`">{{ item.label }}</span>
      </template>
    </UDropdownMenu>
    <UDropdownMenu v-if="!languageOnly" :items="profileItems">
      <UButton color="neutral" variant="link" class="font-normal text-ink" :label="t('auth.profile')" />
    </UDropdownMenu>
  </div>
</template>
