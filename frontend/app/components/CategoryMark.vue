<script setup lang="ts">
// null: uncategorized. The name always stands next to the icon.
const props = defineProps<{
  category: CategoryOut | null
  // the split transaction: its own icon and name
  split?: boolean
  // in a line of small text on every screen
  small?: boolean
}>()
const { t } = useI18n()
const color = computed(() => categoryColor(props.split ? null : props.category))
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-2">
    <span
      aria-hidden="true"
      data-testid="category-icon"
      class="grid size-5 shrink-0 place-items-center rounded-md"
      :class="{ 'md:size-7': !small }"
      :style="{ color, background: `color-mix(in srgb, ${color} var(--cat-tint), var(--bg))` }"
    >
      <UIcon :name="split ? `i-lucide-${OTHER_ICONS.split}` : categoryIcon(category)" class="size-3.5" :class="{ 'md:size-4': !small }" />
    </span>
    <span class="min-w-0 hyphens-auto break-words">{{ split ? t('transactions.split') : category ? categoryName(t, category) : t('transactions.uncategorized') }}</span>
  </span>
</template>
