<script setup lang="ts">
import type { DropdownMenuItem } from '@nuxt/ui'

// The "..." menu of a row. `label` must contain the row's name.
defineProps<{ label: string, items: DropdownMenuItem[], disabled?: boolean }>()
</script>

<template>
  <UDropdownMenu :items="items" :content="{ align: 'end' }">
    <UButton
      color="neutral"
      variant="ghost"
      square
      icon="i-lucide-ellipsis"
      class="shrink-0 hover:bg-line"
      :aria-label="label"
      :disabled="disabled"
    />
  </UDropdownMenu>
</template>
