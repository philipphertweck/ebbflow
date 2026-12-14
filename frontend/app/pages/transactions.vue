<script setup lang="ts">
const { locale } = useI18n()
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
  { label: 'All accounts', value: ALL },
  ...accounts.value.map(a => ({ label: a.name, value: String(a.id) }))
])
const from = computed(() => (page.value.total ? offset.value + 1 : 0))
const to = computed(() => Math.min(offset.value + PAGE, page.value.total))

watch(accountId, () => (offset.value = 0))
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-3xl font-bold">Transactions</h1>
      <USelect v-model="accountId" :items="accountItems" class="w-64" />
    </div>
    <p v-if="!accounts.length" class="text-muted">No accounts yet — connect a bank on the Connections page.</p>
    <p v-else-if="!page.items.length" class="text-muted">No transactions.</p>
    <table v-else class="w-full text-left text-sm">
      <thead class="text-muted">
        <tr>
          <th class="py-2">Date</th>
          <th>Account</th>
          <th>Counterparty</th>
          <th>Purpose</th>
          <th class="text-right">Amount</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="t in page.items" :key="t.id" class="border-t border-default">
          <td class="py-2">{{ formatBalanceDate(t.booking_date, locale) }}</td>
          <td>{{ t.account_name }}</td>
          <td>{{ t.counterparty_name ?? '' }}</td>
          <td>{{ t.purpose ?? '' }}</td>
          <td class="text-right" :class="{ 'text-red-600': t.amount.startsWith('-') }">
            {{ formatMoney(t.amount, t.currency, locale) }}
          </td>
        </tr>
      </tbody>
    </table>
    <div class="mt-4 flex items-center justify-end gap-3">
      <span class="text-sm text-muted">{{ page.total ? `${from}–${to} of ${page.total}` : '0 of 0' }}</span>
      <UButton variant="outline" :disabled="offset === 0" @click="offset -= PAGE">Previous</UButton>
      <UButton variant="outline" :disabled="offset + PAGE >= page.total" @click="offset += PAGE">Next</UButton>
    </div>
  </UContainer>
</template>
