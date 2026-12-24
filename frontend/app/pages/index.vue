<script setup lang="ts">
import type { BlockType, DashboardBlock, DashboardOut } from '~/utils/dashboard'
import BalanceAhead from '~/components/dashboard/BalanceAhead.vue'
import BalanceHistory from '~/components/dashboard/BalanceHistory.vue'
import Budgets from '~/components/dashboard/Budgets.vue'
import CapitalIncome from '~/components/dashboard/CapitalIncome.vue'
import Categories from '~/components/dashboard/Categories.vue'
import Depot from '~/components/dashboard/Depot.vue'
import Frame from '~/components/dashboard/Frame.vue'
import Goals from '~/components/dashboard/Goals.vue'
import MonthEnd from '~/components/dashboard/MonthEnd.vue'
import Months from '~/components/dashboard/Months.vue'
import NetWorth from '~/components/dashboard/NetWorth.vue'
import PerDay from '~/components/dashboard/PerDay.vue'
import Recent from '~/components/dashboard/Recent.vue'
import Recurring from '~/components/dashboard/Recurring.vue'
import Spent from '~/components/dashboard/Spent.vue'
import Uncategorized from '~/components/dashboard/Uncategorized.vue'
import Upcoming from '~/components/dashboard/Upcoming.vue'

const BLOCKS: Record<BlockType, Component> = {
  month_end: MonthEnd,
  net_worth: NetWorth,
  spent: Spent,
  upcoming: Upcoming,
  categories: Categories,
  balance_history: BalanceHistory,
  months: Months,
  budgets: Budgets,
  goals: Goals,
  subscriptions: Recurring,
  insurances: Recurring,
  contracts: Recurring,
  depot: Depot,
  capital_income: CapitalIncome,
  recent: Recent,
  uncategorized: Uncategorized,
  per_day: PerDay,
  balance_ahead: BalanceAhead
}

const { t, locale } = useI18n()
useHead({ title: () => t('overview.title') })

const { health } = await useHealth()
const { data: accounts, error: accountsError } = await useDashAccounts()
const { data: layout, error: layoutError } = await useFetch<DashboardOut>('/api/dashboard')
const { data: months } = await useDashMonths()

const list = computed(() => months.value?.months ?? [])
const { index, month, select } = useMonth(list)
const currency = computed(() => months.value?.currency ?? 'EUR')

const problem = computed(() => {
  if (health.value?.status !== 'ok') return healthLabel(t, health.value ?? null)
  // Without the stored layout nothing is shown: saving the default over it would lose it.
  return accountsError.value || layoutError.value ? { tone: 'error' as const, text: t('overview.failed') } : null
})
const ready = computed(() => !problem.value && accounts.value.length > 0 && !!layout.value)

// null: not editing
const draft = ref<DashboardBlock[] | null>(null)
const blocks = computed(() => draft.value ?? layout.value?.blocks ?? [])
const saving = ref(false)
const saveError = ref('')
const adding = ref(false)
const announcement = ref('')
const grid = useTemplateRef('grid')
const name = (type: BlockType) => t(`dashboard.block.${type}`)

function edit() {
  draft.value = [...layout.value!.blocks]
  saveError.value = ''
  announcement.value = ''
}
function cancel() {
  draft.value = null
  saveError.value = ''
}
async function save() {
  if (saving.value) return
  saving.value = true
  saveError.value = ''
  try {
    layout.value = await $fetch<DashboardOut>('/api/dashboard', { method: 'PUT', body: { blocks: draft.value } })
    draft.value = null
  } catch (e) {
    saveError.value = errorDetail(e, t('dashboard.saveFailed'))
    // The buttons stay in reach on the phone, the message is at the top.
    window.scrollTo({ top: 0 })
  } finally {
    saving.value = false
  }
}

function place(from: number, to: number) {
  const next = moveBlock(blocks.value, from, to)
  if (next === blocks.value) return false
  draft.value = next
  announcement.value = t('dashboard.moved', { name: name(next[to]!.type), position: to + 1, total: next.length })
  return true
}
async function move(from: number, step: -1 | 1, button: HTMLElement) {
  if (!place(from, from + step)) return
  // Reordering the elements takes the focus away.
  await nextTick()
  button.focus()
}
async function remove(type: BlockType, at: number) {
  draft.value = removeBlock(blocks.value, type)
  announcement.value = t('dashboard.removed', { name: name(type) })
  await nextTick()
  const buttons = grid.value?.querySelectorAll<HTMLElement>('[data-remove]')
  const next = buttons?.[Math.min(at, buttons.length - 1)]
  if (next) next.focus()
  else document.querySelector<HTMLElement>('[data-testid="add-block"]')?.focus()
}
function add(type: BlockType) {
  draft.value = addBlock(blocks.value, type)
  adding.value = false
  announcement.value = t('dashboard.added', { name: name(type) })
}

const dragged = ref(-1)
function drop(to: number) {
  if (dragged.value !== -1) place(dragged.value, to)
  dragged.value = -1
}
</script>

<template>
  <div>
    <PageHeader :title="t('overview.title')">
      <template v-if="month && !problem" #title>
        <MonthSwitch heading :months="list" :index="index" @select="select" />
      </template>
      <template v-if="ready" #actions>
        <template v-if="draft">
          <UButton color="neutral" variant="outline" icon="i-lucide-plus" data-testid="add-block" @click="adding = true">
            {{ t('dashboard.add') }}
          </UButton>
          <UButton color="neutral" variant="outline" @click="draft = [...DEFAULT_BLOCKS]">{{ t('dashboard.reset') }}</UButton>
          <!-- On phones and tablets these two stay above the tab bar while scrolling. -->
          <div class="flex gap-2.5 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-[calc(72px+env(safe-area-inset-bottom))] max-lg:z-30 max-lg:border-t max-lg:border-line max-lg:bg-page max-lg:px-4 max-lg:py-2 max-lg:*:flex-1">
            <UButton color="neutral" variant="outline" :disabled="saving" @click="cancel">{{ t('dashboard.cancel') }}</UButton>
            <UButton :loading="saving" @click="save">{{ t('dashboard.done') }}</UButton>
          </div>
        </template>
        <template v-else>
          <UButton color="neutral" variant="outline" @click="edit">{{ t('dashboard.customize') }}</UButton>
          <UButton to="/connections">{{ t('dashboard.sync') }}</UButton>
        </template>
      </template>
    </PageHeader>

    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <div v-else-if="layout" class="space-y-4" :class="{ 'max-lg:pb-16': draft }">
      <UAlert v-if="saveError" role="alert" color="error" :title="saveError" />
      <p v-if="months?.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency, others: months.other_currencies.join(', ') }) }}
      </p>
      <p v-if="!blocks.length" class="text-muted">{{ t('dashboard.empty') }}</p>
      <div ref="grid" class="grid grid-cols-2 gap-2.5 sm:grid-cols-12 sm:gap-4" :lang="locale">
        <Frame
          v-for="(block, i) in blocks"
          :key="block.type"
          :block="block"
          :editing="!!draft"
          :first="i === 0"
          :last="i === blocks.length - 1"
          @move="(step, button) => move(i, step, button)"
          @resize="width => draft = resizeBlock(blocks, block.type, width)"
          @remove="remove(block.type, i)"
          @drag="dragged = i"
          @drop="drop(i)"
        >
          <component :is="BLOCKS[block.type]" :type="block.type" :width="block.width" :month="month?.month" :currency="currency" />
        </Frame>
      </div>
    </div>

    <p class="sr-only" aria-live="polite" data-testid="announcement">{{ announcement }}</p>

    <UModal v-model:open="adding" :title="t('dashboard.add')" :description="t('dashboard.addHint')">
      <template #body>
        <p v-if="!unusedBlocks(blocks).length" class="text-muted">{{ t('dashboard.allShown') }}</p>
        <ul v-else class="space-y-1.5">
          <li v-for="type in unusedBlocks(blocks)" :key="type">
            <button
              type="button"
              class="min-h-11 w-full cursor-pointer rounded-md bg-panel px-3 py-2 text-left hover:bg-line"
              :data-testid="`add-${type}`"
              @click="add(type)"
            >
              <span class="block font-semibold">{{ name(type) }}</span>
              <span class="block text-sm text-muted">{{ t(`dashboard.about.${type}`) }}</span>
            </button>
          </li>
        </ul>
      </template>
    </UModal>
  </div>
</template>
