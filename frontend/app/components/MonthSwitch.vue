<script setup lang="ts">
const props = defineProps<{ months: { month: string }[], index: number }>()
const emit = defineEmits<{ select: [month: string] }>()
const { t, locale } = useI18n()
const go = (step: number) => emit('select', props.months[props.index + step]!.month)
</script>

<template>
  <div class="flex items-center justify-between gap-2">
    <UButton
      color="neutral"
      variant="outline"
      :disabled="index <= 0"
      :aria-label="t('overview.previousMonth')"
      @click="go(-1)"
    >
      ←
    </UButton>
    <h2 class="text-xl font-semibold" data-testid="month-title">{{ formatMonth(months[index]!.month, locale, 'long') }}</h2>
    <UButton
      color="neutral"
      variant="outline"
      :disabled="index >= months.length - 1"
      :aria-label="t('overview.nextMonth')"
      @click="go(1)"
    >
      →
    </UButton>
  </div>
</template>
