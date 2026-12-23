<script setup lang="ts">
const { data: accounts, refresh } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { t, locale } = useI18n()
useHead({ title: () => t('accounts.title') })
const editing = ref<AccountOut | null>(null)
const groups = computed(() => groupAccounts(accounts.value))
</script>

<template>
  <div class="max-w-4xl">
    <PageHeader :title="t('accounts.title')" />
    <p v-if="!accounts.length" class="text-muted">{{ t('accounts.empty') }}</p>
    <section v-for="group in groups" :key="group.kind" :aria-labelledby="`kind-${group.kind}`" class="mb-8">
      <div class="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line pb-2">
        <h2 :id="`kind-${group.kind}`" class="text-[16px] font-semibold">{{ accountKindLabel(t, group.kind) }}</h2>
        <p v-if="group.sums.length" class="ml-auto text-right font-semibold" :data-testid="`sum-${group.kind}`">
          <span class="sr-only">{{ t('accounts.sum') }}: </span>
          <span v-for="sum in group.sums" :key="sum.currency" class="ml-4 whitespace-nowrap">{{ formatMoney(sum.total, sum.currency, locale) }}</span>
        </p>
        <p v-if="group.sums.length && group.missing" class="w-full text-right text-sm text-muted">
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
