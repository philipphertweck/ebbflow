// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  modules: ['@nuxt/ui', '@nuxt/eslint'],
  css: ['~/assets/css/main.css'],
  runtimeConfig: {
    // Overridden by NUXT_BACKEND_URL
    backendUrl: 'http://127.0.0.1:8010',
    // Hosts the browser may use (DNS-rebinding guard); overridden by NUXT_ALLOWED_HOSTS
    allowedHosts: 'localhost,127.0.0.1'
  }
})
