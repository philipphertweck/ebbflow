<script setup lang="ts">
const { data: accounts, refresh } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { locale } = useI18n()
const editing = ref<AccountOut | null>(null)
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">Accounts</h1>
    <p v-if="!accounts.length" class="text-muted">No accounts yet — connect a bank on the Connections page.</p>
    <ul class="space-y-3">
      <li
        v-for="a in accounts"
        :key="a.id"
        :data-testid="`account-${a.id}`"
        class="flex items-center justify-between rounded-lg border border-default p-4"
      >
        <div>
          <div class="font-semibold">{{ a.name }}</div>
          <div class="text-sm text-muted">
            {{ ACCOUNT_KIND_LABELS[a.kind] }}<template v-if="accountNote(a)"> · {{ accountNote(a) }}</template>
          </div>
        </div>
        <div class="flex items-center gap-4">
          <div class="text-right">
            <div class="font-semibold">{{ a.balance === null ? '–' : formatMoney(a.balance, a.currency, locale) }}</div>
            <div v-if="a.balance !== null && a.balance_date" class="text-xs text-muted">
              as of {{ formatBalanceDate(a.balance_date, locale) }}
            </div>
          </div>
          <UButton variant="outline" @click="editing = a">Edit</UButton>
        </div>
      </li>
    </ul>
    <AccountEditDialog
      v-if="editing"
      :key="editing.id"
      :account="editing"
      @close="editing = null"
      @saved="editing = null; refresh()"
    />
  </UContainer>
</template>
