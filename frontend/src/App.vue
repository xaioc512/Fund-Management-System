<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <div class="header-left">
        <span class="logo">📊 FundMgr</span>
        <el-menu
          mode="horizontal"
          :default-active="route.path"
          router
          class="nav-menu"
        >
          <el-menu-item index="/">持仓</el-menu-item>
          <el-menu-item index="/news">资讯</el-menu-item>
          <el-menu-item index="/agent">AI助手</el-menu-item>
          <el-menu-item index="/import">导入</el-menu-item>
        </el-menu>
      </div>
      <div class="header-right">
        <el-input
          v-model="searchQuery"
          placeholder="搜索基金..."
          size="small"
          style="width: 220px"
          clearable
          @keyup.enter="searchFund"
        />
      </div>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const searchQuery = ref('')

function searchFund() {
  if (searchQuery.value.trim()) {
    router.push(`/fund/${searchQuery.value.trim()}`)
  }
}
</script>

<style scoped>
.app-container {
  min-height: 100vh;
  background: var(--color-canvas);
}

.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--color-hairline);
  background: var(--color-surface-card);
  padding: 0 24px;
  height: 60px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 32px;
}

.logo {
  font-size: 20px;
  font-weight: 700;
  color: var(--color-primary);
}

.nav-menu {
  border-bottom: none !important;
}

.app-main {
  padding: 24px;
  max-width: 1280px;
  margin: 0 auto;
  width: 100%;
}
</style>
