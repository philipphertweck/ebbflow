<script setup lang="ts">
// A money curve over days. `label` names the chart for assistive technology.
const props = defineProps<{
  points: { date: string, balance: string }[]
  currency: string
  label: string
  // the curve is dashed (estimated) from this date on
  estimatedFrom?: string
  // `below` puts the label under the point, unless the point is at the bottom of the plot.
  marks?: { date: string, label: string, below?: boolean }[]
}>()
const { locale } = useI18n()

const values = computed(() => props.points.map(p => Number(p.balance)))
const ticks = computed(() => niceTicks(Math.min(0, ...values.value), Math.max(0, ...values.value)))
const low = computed(() => ticks.value[0]!)
const high = computed(() => ticks.value.at(-1)!)
const months = computed(() => monthTicks(props.points.map(p => p.date), 5))
const y = (v: number) => yPercent(v, low.value, high.value)

const split = computed(() => {
  const i = props.points.findIndex(p => p.date === props.estimatedFrom)
  return i === -1 ? props.points.length - 1 : i
})
const solid = computed(() => split.value > 0 || !props.estimatedFrom)
const marked = computed(() => (props.marks ?? []).flatMap((mark) => {
  const i = props.points.findIndex(p => p.date === mark.date)
  return i === -1 ? [] : [{ ...mark, x: xPercent(i, props.points.length), y: y(values.value[i]!) }]
}))

const active = ref<number | null>(null)
const current = computed(() => {
  const i = active.value
  const point = i === null ? undefined : props.points[i]
  return point && { point, x: xPercent(i!, props.points.length), y: y(Number(point.balance)) }
})
watch(() => props.points, () => (active.value = null))

function point(e: PointerEvent) {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  active.value = nearestIndex((e.clientX - box.left) / box.width, props.points.length)
}
// Arrows step a day, PageUp/PageDown about a month.
function key(e: KeyboardEvent) {
  const last = props.points.length - 1
  const from = active.value ?? last
  const to = {
    ArrowLeft: from - 1, ArrowRight: from + 1, PageUp: from - 30, PageDown: from + 30, Home: 0, End: last
  }[e.key]
  if (e.key === 'Escape') active.value = null
  if (to === undefined) return
  e.preventDefault()
  active.value = Math.min(last, Math.max(0, to))
}
</script>

<template>
  <!-- The plot is at least 192px high and takes what its container has left. -->
  <div class="flex flex-col">
    <div class="flex min-h-48 flex-1 gap-2 text-xs text-muted tabular-nums">
      <div class="relative w-16 shrink-0" aria-hidden="true">
        <span v-for="v in ticks" :key="v" class="absolute right-0 -translate-y-1/2 whitespace-nowrap" :style="{ top: `${y(v)}%` }">
          {{ formatAxis(v, currency, locale) }}
        </span>
      </div>
      <div
        class="relative min-w-0 flex-1 touch-pan-y outline-offset-4"
        role="group"
        tabindex="0"
        :aria-label="label"
        data-testid="balance-chart"
        @pointermove="point"
        @pointerdown="point"
        @pointerleave="active = null"
        @keydown="key"
        @blur="active = null"
      >
        <div
          v-for="v in ticks"
          :key="v"
          class="absolute inset-x-0 border-t"
          :class="v === 0 && low < 0 ? 'border-(--ui-text-muted)' : 'border-default'"
          :data-testid="v === 0 && low < 0 ? 'zero-line' : undefined"
          :style="{ top: `${y(v)}%` }"
        />
        <svg class="absolute inset-0 size-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <path :d="areaPath(values, low, high)" class="fill-(--chart-income) opacity-10" />
          <path
            v-if="solid"
            :d="linePath(values.slice(0, split + 1), low, high, 0, values.length)"
            class="fill-none stroke-(--chart-income)"
            stroke-width="2"
            stroke-linejoin="round"
            vector-effect="non-scaling-stroke"
          />
          <path
            v-if="estimatedFrom && split < values.length - 1"
            :d="linePath(values.slice(split), low, high, split, values.length)"
            class="fill-none stroke-(--chart-income)"
            data-testid="estimated-line"
            stroke-width="2"
            stroke-dasharray="5 4"
            stroke-linejoin="round"
            vector-effect="non-scaling-stroke"
          />
        </svg>
        <!-- The words are repeated in the text next to the chart. -->
        <div v-for="mark in marked" :key="mark.label" class="pointer-events-none" aria-hidden="true" data-testid="chart-mark">
          <div
            class="absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink bg-page"
            :style="{ left: `${mark.x}%`, top: `${mark.y}%` }"
          />
          <span
            class="absolute px-1 whitespace-nowrap text-ink"
            :style="{
              left: `${mark.x}%`,
              top: `calc(${mark.y}% ${mark.below && mark.y < 87 ? '+' : '-'} 7px)`,
              transform: `translate(-${mark.x}%, ${mark.below && mark.y < 87 ? '0' : '-100%'})`
            }"
          >{{ mark.label }}</span>
        </div>
        <template v-if="current">
          <div class="absolute inset-y-0 w-px bg-(--ui-text-muted)" :style="{ left: `${current.x}%` }" />
          <div
            class="absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-(--chart-income) ring-2 ring-(--ui-bg)"
            :style="{ left: `${current.x}%`, top: `${current.y}%` }"
          />
        </template>
        <div aria-live="polite">
          <div
            v-if="current"
            class="pointer-events-none absolute top-0 whitespace-nowrap rounded-md border border-default bg-default px-2 py-1 shadow-sm"
            :style="{ left: `${current.x}%`, transform: `translateX(-${current.x}%)` }"
            data-testid="balance-tooltip"
          >
            <span class="text-sm font-semibold text-default">{{ formatMoney(current.point.balance, currency, locale) }}</span>
            · {{ formatBalanceDate(current.point.date, locale) }}
          </div>
        </div>
      </div>
    </div>
    <div class="relative ml-18 mt-1 h-4 shrink-0 text-xs text-muted" aria-hidden="true">
      <span
        v-for="i in months"
        :key="i"
        class="absolute whitespace-nowrap"
        :style="{ left: `${xPercent(i, points.length)}%`, transform: `translateX(-${xPercent(i, points.length)}%)` }"
      >
        {{ formatMonth(points[i]!.date, locale, 'short', false) }}
      </span>
    </div>
    <div class="sr-only">
      <table>
        <caption>{{ label }}</caption>
        <tbody>
          <tr v-for="p in monthEnds(points)" :key="p.date">
            <th scope="row">{{ formatBalanceDate(p.date, locale) }}</th>
            <td>{{ formatMoney(p.balance, currency, locale) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
