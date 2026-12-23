<script setup lang="ts">
const { data: accounts, refresh } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { t, locale } = useI18n()
useHead({ title: () => t('accounts.title') })
const editing = ref<AccountOut | null>(null)
const groups = computed(() => groupAccounts(accounts.value))

// The same request and figure as the dashboard's net worth block.
const { data: balances, error } = await useDashBalances()
const total = computed(() => balances.value?.complete_from ? balances.value.points.at(-1)?.balance : undefined)
const totalNote = computed(() => {
  const members = accounts.value.filter(a => a.currency === balances.value?.currency)
  const missing = members.filter(a => a.balance === null).length
  const others = balances.value?.other_currencies ?? []
  return [
    t('dashboard.accounts', { n: members.length }),
    missing && t('accounts.withoutBalance', { n: missing }),
    others.length && t('overview.otherCurrencies', { currency: balances.value!.currency, others: others.join(', ') })
  ].filter(Boolean).join(' · ')
})
</script>

<template>
  <div>
    <PageHeader :title="t('accounts.title')" />
    <p v-if="!accounts.length" class="text-muted">{{ t('accounts.empty') }}</p>
    <template v-else>
      <Tile
        v-if="total !== undefined"
        class="mb-6"
        :title="t('dashboard.block.net_worth')"
        :value="formatMoney(total, balances!.currency, locale)"
        :note="totalNote"
        value-id="accounts-total"
        icon="i-lucide-credit-card"
        tone="green"
      />
      <UAlert v-else-if="error" class="mb-6" color="error" :title="t('dashboard.failed')" />
      <p v-else class="mb-6 text-muted">{{ t('overview.noBalance') }}</p>
    </template>
    <section v-for="group in groups" :key="group.kind" :aria-labelledby="`kind-${group.kind}`" class="mb-8">
      <div class="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line pb-2">
        <h2 :id="`kind-${group.kind}`" class="text-[16px] font-semibold">{{ accountKindLabel(t, group.kind) }}</h2>
        <!-- The padding is the edit button and its gap, so that the sum ends where the amounts do. -->
        <p v-if="group.accounts.length > 1 && group.sums.length" class="ml-auto pr-14 text-right font-semibold lg:pr-[54px]" :data-testid="`sum-${group.kind}`">
          <span class="sr-only">{{ t('accounts.sum') }}: </span>
          <span v-for="sum in group.sums" :key="sum.currency" class="ml-4 whitespace-nowrap">{{ formatMoney(sum.total, sum.currency, locale) }}</span>
        </p>
        <p v-if="group.accounts.length > 1 && group.sums.length && group.missing" class="w-full pr-14 text-right text-sm text-muted lg:pr-[54px]">
          {{ t('accounts.withoutBalance', group.missing) }}
        </p>
      </div>
      <ul>
        <li
          v-for="a in group.accounts"
          :key="a.id"
          :data-testid="`account-${a.id}`"
          class="flex items-center gap-3 border-b border-line py-2.5"
        >
          <div class="min-w-0 flex-1">
            <p class="font-semibold break-words">{{ a.name }}</p>
            <p v-if="accountNote(t, a)" class="text-sm text-muted">{{ accountNote(t, a) }}</p>
            <NuxtLink v-if="a.kind === 'depot'" to="/depot" class="inline-flex min-h-11 items-center text-sm font-semibold text-link hover:underline lg:min-h-0">
              {{ t('depot.toDepot') }}
            </NuxtLink>
          </div>
          <div class="text-right">
            <p class="font-semibold whitespace-nowrap">{{ a.balance === null ? '–' : formatMoney(a.balance, a.currency, locale) }}</p>
            <p v-if="a.balance !== null && a.balance_date" class="text-sm text-muted">
              {{ t('accounts.asOf', { date: formatBalanceDate(a.balance_date, locale) }) }}
            </p>
          </div>
          <UButton
            color="neutral"
            variant="outline"
            square
            icon="i-lucide-pencil"
            :aria-label="`${t('accounts.edit')}: ${a.name}`"
            @click="editing = a"
          />
        </li>
      </ul>
    </section>
    <AccountEditDialog
      v-if="editing"
      :key="editing.id"
      :account="editing"
      @close="editing = null"
      @saved="editing = null; refresh()"
    />
  </div>
</template>
