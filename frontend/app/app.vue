<script setup lang="ts">
import { de, en } from '@nuxt/ui/locale'
import type { AppLocale } from '~/utils/i18n'

const { t, locale, locales, setLocale } = useI18n()
const links = computed(() => [
  { label: t('nav.overview'), to: '/' },
  { label: t('nav.budgets'), to: '/budgets' },
  { label: t('nav.forecast'), to: '/forecast' },
  { label: t('nav.contracts'), to: '/contracts' },
  { label: t('nav.depot'), to: '/depot' },
  { label: t('nav.transactions'), to: '/transactions' },
  { label: t('nav.categories'), to: '/categories' },
  { label: t('nav.accounts'), to: '/accounts' },
  { label: t('nav.connections'), to: '/connections' },
  { label: t('nav.status'), to: '/status' }
])
const langItems = computed(() => locales.value.map((l) => {
  const code = typeof l === 'string' ? l : l.code
  return {
    label: t(`lang.${code}`),
    code,
    icon: locale.value === code ? 'i-lucide-check' : undefined,
    onSelect: () => setLocale(code as AppLocale)
  }
}))
const api = useApi()
const toast = useToast()
const auth = useAuth()
const changingPassword = ref(false)
const accountItems = computed(() => [
  { label: t('auth.changePassword'), onSelect: () => (changingPassword.value = true) },
  { label: t('auth.logout'), onSelect: logout }
])
async function logout() {
  try {
    await api.logout()
    // A full load: nothing of this session stays in memory.
    window.location.replace('/login')
  } catch {
    toast.add({ title: t('auth.logoutFailed'), color: 'error' })
  }
}
// Below lg the ten entries live behind a menu button.
const menuOpen = ref(false)
const route = useRoute()
watch(() => route.path, () => (menuOpen.value = false))
const onLogin = computed(() => route.path === '/login')
useHead({ htmlAttrs: { lang: computed(() => locale.value) } })
</script>

<template>
  <UApp :locale="locale === 'en' ? en : de">
    <UContainer class="flex items-center justify-between gap-2 pt-4">
      <template v-if="!onLogin">
        <UNavigationMenu :items="links" :ui="{ list: 'flex-wrap' }" class="hidden min-w-0 lg:flex" />
        <UButton
          class="lg:hidden"
          color="neutral"
          variant="outline"
          :label="t('nav.menu')"
          :aria-expanded="menuOpen"
          aria-controls="mobile-nav"
          @click="menuOpen = !menuOpen"
        />
      </template>
      <div class="ml-auto flex items-center gap-1">
        <UDropdownMenu :items="langItems">
          <UButton data-testid="lang-switch" :aria-label="t('lang.switch', { code: locale.toUpperCase() })" color="neutral" variant="ghost" icon="i-lucide-languages" :label="locale.toUpperCase()" />
          <template #item-label="{ item }">
            <span :lang="item.code" :data-testid="`lang-${item.code}`">{{ item.label }}</span>
          </template>
        </UDropdownMenu>
        <UDropdownMenu v-if="!onLogin && auth?.logged_in" :items="accountItems">
          <UButton color="neutral" variant="ghost" :label="t('auth.profile')" />
        </UDropdownMenu>
      </div>
    </UContainer>
    <!-- The click closes the menu also for the current page, where the route does not change. -->
    <UContainer v-show="menuOpen && !onLogin" id="mobile-nav" class="pt-2 lg:hidden" @click="menuOpen = false">
      <UNavigationMenu :items="links" orientation="vertical" />
    </UContainer>
    <ChangePasswordDialog v-if="changingPassword" @close="changingPassword = false" />
    <NuxtPage />
  </UApp>
</template>
