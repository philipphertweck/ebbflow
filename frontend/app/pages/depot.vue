<script setup lang="ts">
import type { components } from '~/types/api'

type PositionsOut = components['schemas']['PositionsOut']
type DepotOut = components['schemas']['DepotOut']

const { t, locale } = useI18n()
const { data, error } = await useFetch<PositionsOut>('/api/positions')
const depots = computed(() => data.value?.accounts ?? [])

// Positions carry no currency: depots are in euros.
const money = (amount: string) => formatMoney(amount, 'EUR', locale.value)
const price = (amount: string) => formatPrice(amount, 'EUR', locale.value)
const quantity = (amount: string) => formatQuantity(amount, locale.value)
const gainMoney = (amount: string | null) => amount === null ? '–' : formatGain(amount, 'EUR', locale.value)
const percent = (value: string | null) => value === null ? '' : formatPercent(value, locale.value)
const tone = (amount: string | null) => !amount || Number(amount) === 0 ? '' : amount.startsWith('-') ? 'text-error' : 'text-success'
const missing = (d: DepotOut) => d.positions.filter(p => p.value === null).length
// A sync replaces all positions of an account at once, so any of them has its time.
const asOf = (d: DepotOut) => formatDateTime(d.positions[0]!.as_of, locale.value)
</script>

<template>
  <UContainer class="py-10">
    <div class="mb-6 flex flex-wrap items-baseline justify-between gap-2">
      <h1 class="text-3xl font-bold">{{ t('depot.title') }}</h1>
      <NuxtLink to="/capital-income" class="text-sm text-primary underline">{{ t('capital.title') }}</NuxtLink>
    </div>
    <UAlert v-if="error" color="error" :title="t('depot.failed')" />
    <p v-else-if="!depots.length" class="text-muted">
      {{ t('depot.empty') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('depot.toConnections') }}</NuxtLink>
    </p>
    <div v-else class="space-y-4">
      <section v-for="d in depots" :key="d.account_id" class="rounded-lg border border-default p-4" :data-testid="`depot-${d.account_id}`">
        <h2 class="font-semibold break-words">{{ d.name }}</h2>
        <p class="text-xs text-muted">{{ t('depot.asOf', { date: asOf(d) }) }}</p>
        <dl class="my-3 flex flex-wrap gap-x-10 gap-y-2">
          <div>
            <dt class="text-sm text-muted">{{ t('depot.total') }}</dt>
            <dd class="text-2xl font-semibold tabular-nums" data-testid="depot-total">{{ d.value === null ? '–' : money(d.value) }}</dd>
          </div>
          <div>
            <dt class="text-sm text-muted">{{ t('depot.gain') }}</dt>
            <dd class="text-2xl font-semibold tabular-nums" :class="tone(d.gain)" data-testid="depot-gain">
              {{ gainMoney(d.gain) }} <span class="text-base">{{ percent(d.gain_percent) }}</span>
            </dd>
          </div>
        </dl>
        <p v-if="d.value === null" class="mb-3 text-sm text-warning">{{ t('depot.incomplete', missing(d)) }}</p>
        <DepotHistory :account-id="d.account_id" :name="d.name" :synced-at="d.positions[0]!.as_of" />

        <table class="hidden w-full text-sm md:table">
          <thead class="text-muted">
            <tr class="border-b border-default">
              <th scope="col" class="py-2 text-left font-medium">{{ t('depot.name') }}</th>
              <th v-for="key in ['quantity', 'averagePrice', 'price', 'value', 'gain']" :key="key" scope="col" class="py-2 pl-3 text-right font-medium">
                {{ t(`depot.${key}`) }}
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-default tabular-nums">
            <tr v-for="p in d.positions" :key="p.isin">
              <th scope="row" class="py-2 text-left font-normal">
                <span class="block font-semibold break-words">{{ p.name }}</span>
                <span class="text-muted">{{ p.isin }}</span>
              </th>
              <td class="py-2 pl-3 text-right whitespace-nowrap">{{ quantity(p.quantity) }}</td>
              <td class="py-2 pl-3 text-right whitespace-nowrap">{{ price(p.average_price) }}</td>
              <td class="py-2 pl-3 text-right whitespace-nowrap">{{ p.price === null ? t('depot.noPrice') : price(p.price) }}</td>
              <td class="py-2 pl-3 text-right font-semibold whitespace-nowrap">{{ p.value === null ? '–' : money(p.value) }}</td>
              <td class="py-2 pl-3 text-right whitespace-nowrap" :class="tone(p.gain)">
                <span class="block">{{ gainMoney(p.gain) }}</span>
                <span class="block">{{ percent(p.gain_percent) }}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <ul class="divide-y divide-default text-sm md:hidden">
          <li v-for="p in d.positions" :key="p.isin" class="py-3" data-testid="position-item">
            <div class="flex items-start justify-between gap-3">
              <span class="min-w-0 font-semibold break-words">{{ p.name }}</span>
              <span class="font-semibold whitespace-nowrap tabular-nums">{{ p.value === null ? '–' : money(p.value) }}</span>
            </div>
            <div class="flex flex-wrap justify-between gap-x-3">
              <span class="text-muted">{{ p.isin }}</span>
              <span v-if="p.gain !== null" class="tabular-nums" :class="tone(p.gain)">{{ gainMoney(p.gain) }} ({{ percent(p.gain_percent) || '–' }})</span>
            </div>
            <dl class="mt-1 grid grid-cols-[auto_1fr] gap-x-3 text-muted tabular-nums">
              <dt>{{ t('depot.quantity') }}</dt>
              <dd class="text-right">{{ quantity(p.quantity) }}</dd>
              <dt>{{ t('depot.averagePrice') }}</dt>
              <dd class="text-right">{{ price(p.average_price) }}</dd>
              <dt>{{ t('depot.price') }}</dt>
              <dd class="text-right">{{ p.price === null ? t('depot.noPrice') : price(p.price) }}</dd>
            </dl>
          </li>
        </ul>
      </section>
    </div>
  </UContainer>
</template>
