<script setup lang="ts">
const { data: accounts, refresh } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { t, locale } = useI18n()
const editing = ref<AccountOut | null>(null)
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">{{ t('accounts.title') }}</h1>
    <p v-if="!accounts.length" class="text-muted">{{ t('accounts.empty') }}</p>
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
            {{ accountKindLabel(t, a.kind) }}<template v-if="accountNote(t, a)"> · {{ accountNote(t, a) }}</template><template v-if="a.kind === 'depot'"> · <NuxtLink to="/depot" class="text-primary underline">{{ t('depot.toDepot') }}</NuxtLink></template>
          </div>
        </div>
        <div class="flex items-center gap-4">
          <div class="text-right">
            <div class="font-semibold">{{ a.balance === null ? '–' : formatMoney(a.balance, a.currency, locale) }}</div>
            <div v-if="a.balance !== null && a.balance_date" class="text-xs text-muted">
              {{ t('accounts.asOf', { date: formatBalanceDate(a.balance_date, locale) }) }}
            </div>
          </div>
          <UButton variant="outline" @click="editing = a">{{ t('accounts.edit') }}</UButton>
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
