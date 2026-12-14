<script setup lang="ts">
const links = [
  { label: 'Status', to: '/' },
  { label: 'Connections', to: '/connections' },
  { label: 'Accounts', to: '/accounts' },
  { label: 'Transactions', to: '/transactions' }
]
</script>

<template>
  <UApp>
    <UContainer class="pt-4">
      <UNavigationMenu :items="links" />
    </UContainer>
    <NuxtPage />
  </UApp>
</template>
