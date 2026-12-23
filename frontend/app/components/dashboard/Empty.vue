<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

// A block that has nothing to show: still loading (no text), failed, or without data.
const props = defineProps<{
  title: string
  text?: string
  link?: { to: RouteLocationRaw, text: string }
  failed?: boolean
  // the keys of the block's requests, repeated by "try again"
  keys?: string[]
}>()
const { t } = useI18n()
const sentence = computed(() => props.failed ? t('dashboard.failed') : props.text)
</script>

<template>
  <Block :title="title">
    <p v-if="sentence" :class="failed ? 'text-error' : 'text-muted'">{{ sentence }}</p>
    <button v-if="failed" type="button" class="min-h-11 cursor-pointer font-bold text-link hover:underline" @click="refreshNuxtData(keys)">
      {{ t('dashboard.retry') }}
    </button>
    <NuxtLink v-if="link && !failed" :to="link.to" class="inline-flex min-h-11 items-center font-bold text-link hover:underline">
      {{ link.text }}
    </NuxtLink>
  </Block>
</template>
