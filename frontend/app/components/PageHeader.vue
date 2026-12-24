<script setup lang="ts">
// Slots: title (replaces the h1, e.g. MonthSwitch heading), default (next to it), actions (right).
defineProps<{ title?: string }>()
</script>

<template>
  <header class="mb-4 flex flex-wrap items-center gap-2.5 sm:mb-6">
    <slot name="title">
      <h1 class="min-w-0 break-words text-[26px] font-bold leading-tight tracking-tight sm:text-[32px]">{{ title }}</h1>
    </slot>
    <slot />
    <div v-if="$slots.actions" class="ml-auto flex flex-wrap items-center gap-2.5">
      <slot name="actions" />
    </div>
  </header>
</template>
