<template>
  <main class="user-shell">
    <AppHeader />
    <section class="page-shell">
      <router-view />
    </section>
  </main>
</template>

<script setup>
import AppHeader from "@/components/layout/AppHeader.vue";
</script>

<style scoped>
.user-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(circle at top left, rgba(68, 128, 247, 0.14), transparent 28%),
    radial-gradient(circle at top right, rgba(32, 201, 151, 0.12), transparent 24%),
    var(--page-bg);
}

.page-shell {
  flex: 1;
  padding: 0 24px 24px;
}

@media (max-width: 900px) {
  .page-shell {
    padding: 0 16px 16px;
  }
}
</style>
