// The one place for a lost session: useFetch and $fetch both end up in window.fetch.
// A full page load drops all loaded data and stops every timer.
export default defineNuxtPlugin(() => {
  const plain = window.fetch.bind(window)
  window.fetch = async (...args) => {
    const response = await plain(...args)
    if (location.pathname !== '/login' && await isSessionLost(response)) {
      location.assign(loginPath(location.pathname + location.search + location.hash))
    }
    return response
  }
  // A page brought back from the back/forward cache may be from before a logout.
  window.addEventListener('pageshow', event => event.persisted && location.reload())
})
