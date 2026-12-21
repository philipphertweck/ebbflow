<script setup lang="ts">
import { de, en } from '@nuxt/ui/locale'
import type { AppLocale } from '~/utils/i18n'

const { t, locale, locales, setLocale } = useI18n()
const links = computed(() => [
  { label: t('nav.overview'), to: '/' },
  { label: t('nav.connections'), to: '/connections' },
  { label: t('nav.accounts'), to: '/accounts' },
  { label: t('nav.transactions'), to: '/transactions' },
  { label: t('nav.categories'), to: '/categories' },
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
useHead({ htmlAttrs: { lang: computed(() => locale.value) } })
</script>

<template>
  <UApp :locale="locale === 'en' ? en : de">
    <UContainer class="flex items-center justify-between pt-4">
      <UNavigationMenu :items="links" :ui="{ list: 'flex-wrap' }" class="min-w-0" />
      <UDropdownMenu :items="langItems">
        <UButton data-testid="lang-switch" :aria-label="t('lang.switch', { code: locale.toUpperCase() })" color="neutral" variant="ghost" icon="i-lucide-languages" :label="locale.toUpperCase()" />
        <template #item-label="{ item }">
          <span :lang="item.code" :data-testid="`lang-${item.code}`">{{ item.label }}</span>
        </template>
      </UDropdownMenu>
    </UContainer>
    <NuxtPage />
  </UApp>
</template>
