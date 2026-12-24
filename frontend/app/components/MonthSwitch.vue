<script setup lang="ts">
const props = defineProps<{
  months: { month: string }[]
  index: number
  // as the page's header (inside PageHeader's title slot): the month is the h1, the arrows follow it
  heading?: boolean
}>()
const emit = defineEmits<{ select: [month: string] }>()
const { t, locale } = useI18n()
const go = (step: number) => emit('select', props.months[props.index + step]!.month)
</script>

<template>
  <div :class="heading ? 'contents' : 'flex items-center justify-between gap-2'">
    <component
      :is="heading ? 'h1' : 'h2'"
      class="font-bold"
      :class="heading ? 'text-[26px] leading-tight tracking-tight sm:text-[32px]' : 'order-2 text-xl'"
      data-testid="month-title"
    >
      {{ formatMonth(months[index]!.month, locale, 'long') }}
    </component>
    <div :class="heading ? 'ml-2 flex gap-2.5 max-sm:ml-auto' : 'contents'">
      <UButton
        class="order-1"
        color="neutral"
        variant="outline"
        icon="i-lucide-chevron-left"
        :disabled="index <= 0"
        :aria-label="t('overview.previousMonth')"
        @click="go(-1)"
      />
      <UButton
        class="order-3"
        color="neutral"
        variant="outline"
        icon="i-lucide-chevron-right"
        :disabled="index >= months.length - 1"
        :aria-label="t('overview.nextMonth')"
        @click="go(1)"
      />
    </div>
  </div>
</template>
