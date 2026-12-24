<script setup lang="ts">
import type { components } from '~/types/api'

type PositionsOut = components['schemas']['PositionsOut']
type DepotOut = components['schemas']['DepotOut']

const { t, locale } = useI18n()
useHead({ title: () => t('depot.title') })
const { data, error } = await useFetch<PositionsOut>('/api/positions')
const depots = computed(() => data.value?.accounts ?? [])

// Positions carry no currency: depots are in euros.
const money = (amount: string) => formatMoney(amount, 'EUR', locale.value)
const price = (amount: string) => formatPrice(amount, 'EUR', locale.value)
const quantity = (amount: string) => formatQuantity(amount, locale.value)
const gainMoney = (amount: string | null) => amount === null ? '–' : formatGain(amount, 'EUR', locale.value)
const percent = (value: string | null) => value === null ? '' : formatPercent(value, locale.value)
// A loss is not a problem: it reads by its sign, only gains are coloured.
const tone = (amount: string | null) => !amount || Number(amount) === 0 || amount.startsWith('-') ? '' : 'text-pos'
const missing = (d: DepotOut) => d.positions.filter(p => p.value === null).length
// A sync replaces all positions of an account at once, so any of them has its time.
const asOf = (d: DepotOut) => formatDateTime(d.positions[0]!.as_of, locale.value)
</script>

<template>
  <div>
    <PageHeader :title="t('depot.title')">
      <template #actions>
        <UButton to="/capital-income" color="neutral" variant="outline" icon="i-lucide-coins">{{ t('capital.title') }}</UButton>
      </template>
    </PageHeader>
    <UAlert v-if="error" color="error" :title="t('depot.failed')" />
    <p v-else-if="!depots.length" class="text-muted">
      {{ t('depot.empty') }}
      <NuxtLink to="/connections" class="text-link underline">{{ t('depot.toConnections') }}</NuxtLink>
    </p>
    <div v-else class="space-y-8">
      <section v-for="d in depots" :key="d.account_id" class="space-y-2.5 sm:space-y-4" :data-testid="`depot-${d.account_id}`">
        <div>
          <h2 class="text-[16px] font-semibold break-words">{{ d.name }}</h2>
          <p class="text-sm text-muted">{{ t('depot.asOf', { date: asOf(d) }) }}</p>
        </div>
        <div class="grid grid-cols-2 gap-2.5 sm:gap-4">
          <Tile
            :title="t('depot.total')"
            :value="d.value === null ? '–' : money(d.value)"
            tone="green"
            icon="i-lucide-wallet"
            data-testid="depot-total"
          />
          <Tile
            :title="t('depot.gain')"
            :value="gainMoney(d.gain)"
            :note="percent(d.gain_percent)"
            tone="mint"
            icon="i-lucide-trending-up"
            data-testid="depot-gain"
          />
        </div>
        <p v-if="d.value === null" class="text-warning">{{ t('depot.incomplete', missing(d)) }}</p>
        <DepotHistory :account-id="d.account_id" :name="d.name" :synced-at="d.positions[0]!.as_of" />

        <Block :title="t('depot.positions')" flush>
          <table class="hidden w-full md:table">
            <caption class="sr-only">{{ d.name }}</caption>
            <thead class="text-sm text-muted">
              <tr class="h-8">
                <th scope="col" class="pl-[22px] text-left font-normal">{{ t('depot.name') }}</th>
                <th
                  v-for="key in ['quantity', 'averagePrice', 'price', 'value', 'gain']"
                  :key="key"
                  scope="col"
                  class="pl-3 text-right font-normal last:pr-[22px]"
                >
                  {{ t(`depot.${key}`) }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in d.positions" :key="p.isin" class="border-t border-line">
                <th scope="row" class="py-2 pl-[22px] text-left font-normal">
                  <span class="block font-semibold break-words">{{ p.name }}</span>
                  <span class="text-sm text-muted">{{ p.isin }}</span>
                </th>
                <td class="py-2 pl-3 text-right whitespace-nowrap">{{ quantity(p.quantity) }}</td>
                <td class="py-2 pl-3 text-right whitespace-nowrap">{{ price(p.average_price) }}</td>
                <td class="py-2 pl-3 text-right whitespace-nowrap">{{ p.price === null ? t('depot.noPrice') : price(p.price) }}</td>
                <td class="py-2 pl-3 text-right font-bold whitespace-nowrap">{{ p.value === null ? '–' : money(p.value) }}</td>
                <td class="py-2 pr-[22px] pl-3 text-right whitespace-nowrap" :class="tone(p.gain)">
                  <span class="block">{{ gainMoney(p.gain) }}</span>
                  <span class="block text-sm">{{ percent(p.gain_percent) }}</span>
                </td>
              </tr>
            </tbody>
          </table>

          <ul class="md:hidden">
            <li v-for="p in d.positions" :key="p.isin" class="border-t border-line px-4 py-3 sm:px-[22px]" data-testid="position-item">
              <div class="flex items-start justify-between gap-3">
                <span class="min-w-0 font-semibold break-words">{{ p.name }}</span>
                <span class="font-bold whitespace-nowrap">{{ p.value === null ? '–' : money(p.value) }}</span>
              </div>
              <div class="flex flex-wrap justify-between gap-x-3 text-sm">
                <span class="text-muted">{{ p.isin }}</span>
                <span v-if="p.gain !== null" :class="tone(p.gain)">{{ gainMoney(p.gain) }} ({{ percent(p.gain_percent) || '–' }})</span>
              </div>
              <dl class="mt-1 grid grid-cols-[auto_1fr] gap-x-3 text-sm text-muted">
                <dt>{{ t('depot.quantity') }}</dt>
                <dd class="text-right">{{ quantity(p.quantity) }}</dd>
                <dt>{{ t('depot.averagePrice') }}</dt>
                <dd class="text-right">{{ price(p.average_price) }}</dd>
                <dt>{{ t('depot.price') }}</dt>
                <dd class="text-right">{{ p.price === null ? t('depot.noPrice') : price(p.price) }}</dd>
              </dl>
            </li>
          </ul>
        </Block>
      </section>
    </div>
  </div>
</template>
