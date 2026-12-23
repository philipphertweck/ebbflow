<script setup lang="ts">
import { de, en } from '@nuxt/ui/locale'

const { t, locale } = useI18n()
const route = useRoute()

const entry = (key: string, to: string, icon: string) => ({ to, icon: `i-lucide-${icon}`, label: t(`nav.${key}`) })
const overview = computed(() => entry('overview', '/', 'house'))
const groups = computed(() => [
  { key: 'money', items: [entry('transactions', '/transactions', 'list'), entry('accounts', '/accounts', 'credit-card'), entry('depot', '/depot', 'trending-up')] },
  { key: 'plan', items: [entry('budgets', '/budgets', 'target'), entry('contracts', '/contracts', 'repeat'), entry('forecast', '/forecast', 'chart-line')] },
  { key: 'setup', items: [entry('categories', '/categories', 'tag'), entry('connections', '/connections', 'link')] }
])
// Below 1024px: these in the bar, everything else behind "Mehr".
const tabs = computed(() => [
  overview.value,
  entry('transactions', '/transactions', 'list'),
  entry('budgetsShort', '/budgets', 'target'),
  entry('contracts', '/contracts', 'repeat')
])
const more = computed(() => groups.value.flatMap(g => g.items).filter(i => !tabs.value.some(tab => tab.to === i.to)))

// Capital income is a sub-page of the depot.
const current = (to: string) => route.path === to || (to === '/depot' && route.path === '/capital-income')
const inMore = computed(() => route.path === '/status' || more.value.some(i => current(i.to)))

const moreOpen = ref(false)
watch(() => route.path, () => (moreOpen.value = false))
const changingPassword = ref(false)
function changePassword() {
  moreOpen.value = false
  changingPassword.value = true
}

const onLogin = computed(() => route.path === '/login')
const main = useTemplateRef('main')

const ITEM = 'flex min-h-[42px] items-center gap-3 rounded-md px-3'
const itemClass = (to: string) => [ITEM, current(to) ? 'bg-ink font-semibold text-page' : 'hover:bg-line']
const TAB = 'grid min-w-0 flex-1 cursor-pointer justify-items-center gap-[3px] rounded-md py-[7px] text-[12px]'
const tabClass = (on: boolean) => [TAB, on ? 'bg-ink font-semibold text-page' : 'text-muted']

// The browser bar follows the chosen appearance; "system" leaves it to the two media queries.
// Here and not in nuxt.config, or a head update would write the static colours back.
const colorMode = useColorMode()
const themeColor = (scheme: 'light' | 'dark') => ({
  name: 'theme-color',
  media: `(prefers-color-scheme: ${scheme})`,
  // the page backgrounds
  content: (colorMode.preference === 'system' ? scheme : colorMode.preference) === 'dark' ? '#0f171c' : '#ffffff'
})

useHead({
  htmlAttrs: { lang: computed(() => locale.value) },
  titleTemplate: '%s · Ebbflow',
  meta: computed(() => [themeColor('light'), themeColor('dark')])
})
</script>

<template>
  <UApp :locale="locale === 'en' ? en : de">
    <a
      href="#main"
      class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-ink focus:px-4 focus:py-2 focus:text-page"
      @click.prevent="main?.focus()"
    >{{ t('nav.skip') }}</a>
    <div class="lg:flex lg:min-h-dvh">
      <div v-if="!onLogin" class="hidden w-[236px] shrink-0 bg-panel lg:block">
        <div class="sticky top-0 flex h-dvh flex-col overflow-y-auto px-3.5 pt-[26px] pb-4">
          <div class="flex items-center gap-3 px-2.5 pb-[22px] text-xl font-bold">
            <img src="/icons/icon.svg" alt="" width="34" height="34">
            Ebbflow
          </div>
          <nav :aria-label="t('nav.main')">
            <NuxtLink :to="overview.to" :class="itemClass(overview.to)" :aria-current="current(overview.to) ? 'page' : undefined">
              <UIcon :name="overview.icon" class="size-5 shrink-0" />{{ overview.label }}
            </NuxtLink>
            <template v-for="group in groups" :key="group.key">
              <p :id="`nav-${group.key}`" class="px-3 pt-5 pb-1.5 text-sm text-muted">{{ t(`nav.${group.key}`) }}</p>
              <ul :aria-labelledby="`nav-${group.key}`">
                <li v-for="item in group.items" :key="item.to">
                  <NuxtLink :to="item.to" :class="itemClass(item.to)" :aria-current="current(item.to) ? 'page' : undefined">
                    <UIcon :name="item.icon" class="size-5 shrink-0" />{{ item.label }}
                  </NuxtLink>
                </li>
              </ul>
            </template>
          </nav>
          <ShellSettings class="mt-auto pt-4" @change-password="changePassword" />
        </div>
      </div>

      <main
        id="main"
        ref="main"
        tabindex="-1"
        class="min-w-0 max-w-[1360px] flex-1 px-4 pt-[18px] outline-none sm:px-6 lg:px-11 lg:pt-[34px] lg:pb-11"
        :class="onLogin ? 'pb-6' : 'pb-[calc(96px+env(safe-area-inset-bottom))]'"
      >
        <NuxtPage />
      </main>
    </div>

    <nav
      v-if="!onLogin"
      :aria-label="t('nav.main')"
      class="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-page px-1 pt-1.5 pb-[calc(10px+env(safe-area-inset-bottom))] lg:hidden"
    >
      <NuxtLink
        v-for="item in tabs"
        :key="item.to"
        :to="item.to"
        :class="tabClass(current(item.to))"
        :aria-current="current(item.to) ? 'page' : undefined"
      >
        <UIcon :name="item.icon" class="size-5" />{{ item.label }}
      </NuxtLink>
      <USlideover v-model:open="moreOpen" side="bottom" :title="t('nav.more')" :description="t('nav.main')" :ui="{ description: 'sr-only' }">
        <button type="button" data-testid="nav-more" :class="tabClass(inMore)" :aria-current="inMore ? 'true' : undefined">
          <UIcon name="i-lucide-ellipsis" class="size-5" />{{ t('nav.more') }}
        </button>
        <template #body>
          <!-- The click closes the sheet also for the current page, where the route does not change. -->
          <ul @click="moreOpen = false">
            <li v-for="item in more" :key="item.to">
              <NuxtLink :to="item.to" :class="itemClass(item.to)" :aria-current="current(item.to) ? 'page' : undefined">
                <UIcon :name="item.icon" class="size-5 shrink-0" />{{ item.label }}
              </NuxtLink>
            </li>
          </ul>
          <ShellSettings class="mt-3 border-t border-line pt-3" @change-password="changePassword" />
        </template>
      </USlideover>
    </nav>
    <ChangePasswordDialog v-if="changingPassword" @close="changingPassword = false" />
  </UApp>
</template>
