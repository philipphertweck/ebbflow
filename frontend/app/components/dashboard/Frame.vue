<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import { BLOCK_WIDTHS, type BlockWidth, type DashboardBlock } from '~/utils/dashboard'

// One cell of the grid; while editing it carries the bar, and its content cannot be used.
const props = defineProps<{ block: DashboardBlock, editing: boolean, first: boolean, last: boolean }>()
const emit = defineEmits<{
  move: [step: -1 | 1, button: HTMLElement]
  resize: [width: BlockWidth]
  remove: []
  drag: []
  drop: []
}>()
const { t } = useI18n()

// Phone: S takes half, the rest the whole row. 640-1023px: S half. From 1024px: 12 columns.
const SPANS: Record<BlockWidth, string> = {
  s: 'sm:col-span-6 lg:col-span-3',
  m: 'col-span-2 sm:col-span-12 lg:col-span-4',
  l: 'col-span-2 sm:col-span-12 lg:col-span-6',
  xl: 'col-span-2 sm:col-span-12 lg:col-span-8',
  full: 'col-span-2 sm:col-span-12'
}
const name = computed(() => t(`dashboard.block.${props.block.type}`))
const widths = computed(() => BLOCK_WIDTHS[props.block.type].map(value => ({ value, label: t(`dashboard.width.${value}`) })))
const move = (step: -1 | 1, event: Event) => emit('move', step, event.currentTarget as HTMLElement)

const cell = useTemplateRef('cell')
function dragStart(event: DragEvent) {
  event.dataTransfer!.setData('text/plain', props.block.type) // Firefox drags only with data
  event.dataTransfer!.setDragImage(cell.value!, 20, 20)
  emit('drag')
}
</script>

<template>
  <div
    ref="cell"
    class="flex min-w-0 flex-col"
    :class="SPANS[block.width]"
    :data-testid="`block-${block.type}`"
    :data-width="block.width"
    @dragover="editing && $event.preventDefault()"
    @drop.prevent="editing && emit('drop')"
  >
    <div v-if="editing" role="group" :aria-label="name" class="mb-1.5 flex flex-wrap items-center gap-1">
      <span
        aria-hidden="true"
        draggable="true"
        class="flex h-[42px] w-6 cursor-grab items-center justify-center pointer-coarse:hidden"
        data-testid="drag-handle"
        @dragstart="dragStart"
      >
        <UIcon name="i-lucide-grip-vertical" class="size-5" />
      </span>
      <!-- aria-disabled, not disabled: the focus stays on the button when the block reaches an end. -->
      <UButton
        color="neutral"
        variant="outline"
        square
        icon="i-lucide-arrow-up"
        :class="{ 'opacity-50': first }"
        :aria-disabled="first"
        :aria-label="t('dashboard.earlier', { name })"
        @click="move(-1, $event)"
      />
      <UButton
        color="neutral"
        variant="outline"
        square
        icon="i-lucide-arrow-down"
        :class="{ 'opacity-50': last }"
        :aria-disabled="last"
        :aria-label="t('dashboard.later', { name })"
        @click="move(1, $event)"
      />
      <UButton
        color="neutral"
        variant="outline"
        square
        icon="i-lucide-x"
        class="ml-auto"
        :aria-label="t('dashboard.remove', { name })"
        data-remove
        @click="emit('remove')"
      />
      <!-- On a line of its own in every block, so that the tiles of a row start at the same height. -->
      <div class="basis-full">
        <USelect
          :model-value="block.width"
          :items="widths"
          :aria-label="t('dashboard.widthOf', { name })"
          class="w-full max-w-55"
          @update:model-value="emit('resize', $event as BlockWidth)"
        />
      </div>
    </div>
    <div class="flex flex-1 flex-col *:flex-1" :inert="editing || undefined">
      <slot />
    </div>
  </div>
</template>
