export default defineEventHandler(async (event) => {
  const { backendUrl } = useRuntimeConfig(event)
  try {
    return await proxyRequest(event, `${backendUrl}${event.path}`)
  } catch {
    throw createError({ statusCode: 502, statusMessage: 'Backend is not reachable' })
  }
})
