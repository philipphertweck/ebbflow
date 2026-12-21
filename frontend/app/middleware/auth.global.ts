export default defineNuxtRouteMiddleware(async (to) => {
  const auth = useAuth()
  // Financial data must not be kept by the browser, nor restored after a logout.
  if (import.meta.server) useRequestEvent()?.node.res.setHeader('cache-control', 'no-store')
  // In the browser, a session that was seen once is trusted until an API call says otherwise;
  // hydration takes over what the server saw.
  if (import.meta.server || !(auth.value?.logged_in || useNuxtApp().isHydrating)) {
    auth.value = await fetchAuthStatus()
  }
  const target = authRedirect(to, auth.value)
  if (target) return navigateTo(target)
})
