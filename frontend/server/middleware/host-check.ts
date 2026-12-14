// Blocks DNS rebinding: behind the proxy the backend only ever sees Host=backend.
export default defineEventHandler((event) => {
  const { allowedHosts } = useRuntimeConfig(event)
  if (!isAllowedHost(getRequestHeader(event, 'host'), allowedHosts)) {
    throw createError({ statusCode: 400, statusMessage: 'Invalid host' })
  }
})
