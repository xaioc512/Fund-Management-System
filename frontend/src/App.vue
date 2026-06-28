<template>
  <div class="app-root">
    <!-- Apple global-nav: black, 44px, 12px links -->
    <nav class="global-nav">
      <span class="nav-logo">FundMgr</span>
      <router-link to="/" :class="{ active: route.path === '/' }">📊 持仓</router-link>
      <router-link to="/news" :class="{ active: route.path === '/news' }">📰 资讯</router-link>
      <router-link to="/agent" :class="{ active: route.path === '/agent' }">🧠 AI</router-link>
      <router-link to="/chat" :class="{ active: route.path === '/chat' }">💬 对话</router-link>
      <router-link to="/compare" :class="{ active: route.path === '/compare' }">📊 对比</router-link>
      <router-link to="/backtest" :class="{ active: route.path === '/backtest' }">📈 回测</router-link>
      <div style="flex:1"></div>
      <span v-if="username" style="color:#fff;font-size:12px;opacity:0.7;margin-right:8px">{{ username }}</span>
      <button v-if="username" @click="logout" style="background:none;border:none;color:#fff;font-size:12px;cursor:pointer;opacity:0.5;margin-right:12px">退出</button>
      <button v-if="!username" @click="$router.push('/login')" style="background:none;border:none;color:#2997ff;font-size:12px;cursor:pointer;margin-right:12px">登录</button>
      <button @click="toggleDark" class="btn-dark-toggle" :title="isDark ? '切换浅色模式' : '切换深色模式'">
        {{ isDark ? '☀️' : '🌙' }}
      </button>
      <el-autocomplete
        v-model="searchQuery"
        :fetch-suggestions="searchFunds"
        placeholder="搜索"
        :debounce="300"
        value-key="code"
        @select="handleSelect"
        @keyup.enter="handleEnter"
        style="width:200px"
      >
        <template #default="{ item }">
          <span style="font-weight:600;font-size:14px">{{ item.code }}</span>
          <span style="font-size:13px;color:var(--ink-faint);margin-left:8px">{{ item.name }}</span>
        </template>
      </el-autocomplete>
    </nav>

    <!-- Page -->
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getFunds } from '@/api/funds'

const route = useRoute()
const router = useRouter()
const searchQuery = ref('')
const isDark = ref(false)
const username = ref(localStorage.getItem('username') || '')

function logout() {
  localStorage.removeItem('token'); localStorage.removeItem('username')
  username.value = ''; router.push('/login')
}

function toggleDark() {
  isDark.value = !isDark.value
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}
onMounted(() => {
  const saved = localStorage.getItem('theme')
  if (saved === 'dark' || (!saved && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    isDark.value = true
    document.documentElement.setAttribute('data-theme', 'dark')
  }
})

async function searchFunds(query: string, cb: (results: any[]) => void) {
  if (!query || query.trim().length < 2) { cb([]); return }
  try { const res = await getFunds({ search: query, page_size: 6 }); cb(res.data.data.items || []) } catch { cb([]) }
}
function handleSelect(item: any) { searchQuery.value = ''; router.push(`/fund/${item.code}`) }
function handleEnter() { const q = searchQuery.value.trim(); if (q && /^\d{6}$/.test(q)) { searchQuery.value = ''; router.push(`/fund/${q}`) } }
</script>

<style>
/* global-nav search input dark mode */
.global-nav .el-input__wrapper {
  background: rgba(255,255,255,0.12) !important; border: none !important; box-shadow: none !important; height: 28px;
}
.global-nav .el-input__inner { color: #fff !important; font-size: 12px !important; }
.global-nav .el-input__inner::placeholder { color: rgba(255,255,255,0.48) !important; }
</style>
