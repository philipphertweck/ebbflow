<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const props = defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: balances, error } = useDashBalances()
const { data: accounts } = useDashAccounts()

const total = computed(() => balances.value?.complete_from ? balances.value.points.at(-1)?.balance : undefined)
const count = computed(() => accounts.value.filter(a => a.currency === props.currency).length)
</script>

<template>
  <Tile
    v-if="total !== undefined"
    :title="t('dashboard.block.net_worth')"
    :value="formatMoney(total, balances!.currency, locale)"
    :note="t('dashboard.accounts', count)"
    value-id="balance-total"
    icon="i-lucide-credit-card"
    tone="green"
    to="/accounts"
  />
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.net_worth')"
    :failed="!!error"
    :keys="['dash-balances']"
    :text="balances ? t('overview.noBalance') : undefined"
    :link="balances ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
