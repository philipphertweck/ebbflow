// The month lives in the URL; anything outside the loaded months means the current one.
export function useMonth<T extends { month: string }>(months: Ref<T[]>) {
  const route = useRoute()
  const router = useRouter()
  const index = computed(() => {
    const i = months.value.findIndex(m => m.month === route.query.month)
    return i === -1 ? months.value.length - 1 : i
  })
  const month = computed(() => months.value[index.value])
  const select = (value: string) =>
    router.replace({ query: value === months.value.at(-1)?.month ? {} : { month: value } })
  return { index, month, select }
}
