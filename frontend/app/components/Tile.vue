<!-- eslint-disable vue/multi-word-component-names -- the plan names it so -->
<script setup lang="ts">
import { NuxtLink } from '#components'
import type { RouteLocationRaw } from 'vue-router'

const TONES = {
  blue: 'bg-blue text-on-blue',
  green: 'bg-tile-green text-ink',
  orange: 'bg-tile-orange text-ink',
  sky: 'bg-tile-sky text-ink',
  mint: 'bg-tile-mint text-ink',
  peach: 'bg-tile-peach text-ink',
  lemon: 'bg-tile-lemon text-ink',
  panel: 'bg-panel text-ink'
}

defineProps<{
  title: string
  value: string
  note?: string
  icon?: string
  tone: keyof typeof TONES
  // makes the whole tile one link
  to?: RouteLocationRaw
  // the hero
  large?: boolean
  // data-testid of the value
  valueId?: string
}>()
</script>

<template>
  <component
    :is="to ? NuxtLink : 'section'"
    :to="to"
    class="flex min-w-0 flex-col rounded-md"
    :class="[TONES[tone], large ? 'p-4 sm:p-[26px]' : 'min-h-[122px] p-4 sm:min-h-[150px] sm:p-[22px] lg:max-xl:p-4']"
  >
    <!-- Half a phone is too narrow for the title and the icon. -->
    <div class="flex items-start justify-between gap-2">
      <h2 class="min-w-0 hyphens-auto break-words text-[16px] font-semibold">{{ title }}</h2>
      <UIcon v-if="icon" :name="icon" class="size-5 shrink-0 max-sm:hidden" />
    </div>
    <p
      class="break-words font-bold"
      :data-testid="valueId"
      :class="large ? 'text-[42px] leading-[1.1] tracking-[-0.03em] sm:text-[52px]' : 'mt-auto text-[21px] tracking-tight sm:text-[27px] lg:max-xl:text-[21px]'"
    >
      {{ value }}
    </p>
    <p v-if="note" :class="{ 'mt-2': large }">{{ note }}</p>
  </component>
</template>
