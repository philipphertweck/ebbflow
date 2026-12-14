<script setup lang="ts">
const { t, locale } = useI18n()
const PAGE = 50
const ALL = 'all'
const { data: accounts } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })

const accountId = ref<string>(ALL)
const offset = ref(0)
const { data: page } = await useFetch<TransactionPage>('/api/transactions', {
  query: computed(() => ({
    limit: PAGE,
    offset: offset.value,
    ...(accountId.value === ALL ? {} : { account_id: accountId.value })
  })),
  default: () => ({ items: [], total: 0 })
})

const accountItems = computed(() => [
  { label: t('transactions.allAccounts'), value: ALL },
  ...accounts.value.map(a => ({ label: a.name, value: String(a.id) }))
])
const from = computed(() => (page.value.total ? offset.value + 1 : 0))
const to = computed(() => Math.min(offset.value + PAGE, page.value.total))

watch(accountId, () => (offset.value = 0))
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-3xl font-bold">{{ t('transactions.title') }}</h1>
      <USelect v-model="accountId" :items="accountItems" class="w-64" />
    </div>
    <p v-if="!accounts.length" class="text-muted">{{ t('transactions.noAccounts') }}</p>
    <p v-else-if="!page.items.length" class="text-muted">{{ t('transactions.empty') }}</p>
    <table v-else class="w-full text-left text-sm">
      <thead class="text-muted">
        <tr>
          <th class="py-2">{{ t('transactions.date') }}</th>
          <th>{{ t('transactions.account') }}</th>
          <th>{{ t('transactions.counterparty') }}</th>
          <th>{{ t('transactions.purpose') }}</th>
          <th class="text-right">{{ t('transactions.amount') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="tx in page.items" :key="tx.id" class="border-t border-default">
          <td class="py-2">{{ formatBalanceDate(tx.booking_date, locale) }}</td>
          <td>{{ tx.account_name }}</td>
          <td>{{ tx.counterparty_name ?? '' }}</td>
          <td>{{ tx.purpose ?? '' }}</td>
          <td class="text-right" :class="{ 'text-red-600': tx.amount.startsWith('-') }">
            {{ formatMoney(tx.amount, tx.currency, locale) }}
          </td>
        </tr>
      </tbody>
    </table>
    <div class="mt-4 flex items-center justify-end gap-3">
      <span class="text-sm text-muted">{{ page.total ? t('transactions.range', { from, to, total: page.total }) : t('transactions.none') }}</span>
      <UButton variant="outline" :disabled="offset === 0" @click="offset -= PAGE">{{ t('transactions.previous') }}</UButton>
      <UButton variant="outline" :disabled="offset + PAGE >= page.total" @click="offset += PAGE">{{ t('transactions.next') }}</UButton>
    </div>
  </UContainer>
</template>
