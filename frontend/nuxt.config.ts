import { CATEGORY_ICONS, OTHER_ICONS } from './app/utils/categoryColors'

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  modules: ['@nuxt/ui', '@nuxt/eslint', '@nuxtjs/i18n'],
  i18n: {
    locales: [
      { code: 'de', language: 'de-DE', file: 'de.json' },
      { code: 'en', language: 'en-GB', file: 'en.json' }
    ],
    defaultLocale: 'de',
    strategy: 'no_prefix',
    // The module's cookie lasts 365 days; it has no max-age option
    detectBrowserLanguage: { useCookie: true, cookieKey: 'ebbflow_lang', fallbackLocale: 'de' }
  },
  css: ['~/assets/css/main.css'],
  // Archivo comes bundled from @fontsource; @nuxt/fonts would ask font servers at build time
  ui: { fonts: false },
  // Self-hosted: every icon ships in the bundle, the browser never asks a public icon server. Category icons are
  // picked at runtime from a .ts map, which the scan does not read, hence the list.
  icon: {
    fallbackToApi: false,
    clientBundle: { scan: true, icons: [...Object.values(CATEGORY_ICONS), ...Object.values(OTHER_ICONS)].map(name => `lucide:${name}`) }
  },
  app: {
    head: {
      // viewport-fit: the bottom bar needs env(safe-area-inset-bottom) on iOS
      viewport: 'width=device-width, initial-scale=1, viewport-fit=cover',
      link: [
        { rel: 'manifest', href: '/manifest.webmanifest' },
        { rel: 'apple-touch-icon', href: '/apple-touch-icon.png' }
      ],
      meta: [
        { name: 'mobile-web-app-capable', content: 'yes' }
      ]
    }
  },
  runtimeConfig: {
    // Overridden by NUXT_BACKEND_URL
    backendUrl: 'http://127.0.0.1:8010',
    // Hosts the browser may use (DNS-rebinding guard); overridden by NUXT_ALLOWED_HOSTS
    allowedHosts: 'localhost,127.0.0.1'
  }
})
