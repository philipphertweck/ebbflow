<script setup lang="ts">
// null: uncategorized. The name always stands next to the colour.
defineProps<{ category: CategoryOut | null }>()
const { t } = useI18n()
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-2">
    <span aria-hidden="true" class="size-2.5 shrink-0 rounded-xs" :style="{ background: categoryColor(category) }" />
    <span class="min-w-0 break-words">{{ category ? categoryName(t, category) : t('transactions.uncategorized') }}</span>
  </span>
</template>
