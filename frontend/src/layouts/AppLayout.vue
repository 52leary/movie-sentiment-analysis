<template>
  <div class="app-shell">
    <AppSidebar />
    <main class="content-shell">
      <AppHeader />
      <section class="page-shell">
        <router-view />
      </section>
    </main>
  </div>
</template>

<script setup>
import AppHeader from "@/components/layout/AppHeader.vue";
import AppSidebar from "@/components/layout/AppSidebar.vue";
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  background: var(--page-bg);
}

.content-shell {
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.page-shell {
  padding: 24px;
}

@media (max-width: 900px) {
  .app-shell {
    grid-template-columns: 88px minmax(0, 1fr);
  }

  .page-shell {
    padding: 16px;
  }
}
</style>
