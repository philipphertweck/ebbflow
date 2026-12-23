<!-- eslint-disable vue/multi-word-component-names -- the plan names it so -->
<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

defineProps<{
  title: string
  link?: { to: RouteLocationRaw, text: string }
  // content reaches the edges of the panel (PaymentsBoard)
  flush?: boolean
}>()
</script>

<template>
  <section class="min-w-0 overflow-hidden rounded-md bg-panel" :class="flush ? 'pt-4 sm:pt-[22px]' : 'p-4 sm:p-[22px]'">
    <div class="mb-2 flex justify-between gap-3" :class="[$slots.actions ? 'items-center' : 'items-baseline', { 'px-4 sm:px-[22px]': flush }]">
      <h2 class="min-w-0 break-words text-[16px] font-semibold">{{ title }}</h2>
      <NuxtLink v-if="link" :to="link.to" class="touch-link shrink-0 font-bold text-link hover:underline">{{ link.text }}</NuxtLink>
      <slot name="actions" />
    </div>
    <slot />
  </section>
</template>
