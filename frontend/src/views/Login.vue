<template>
  <div style="display:flex;align-items:center;justify-content:center;min-height:100vh;background:var(--parchment)">
    <div class="card" style="width:400px;padding:var(--s-xxl)">
      <h2 class="t-heading" style="text-align:center;margin-bottom:var(--s-xl)">FundMgr</h2>

      <div style="display:flex;gap:0;margin-bottom:var(--s-lg);border-radius:var(--r-md);overflow:hidden;border:1px solid var(--hairline)">
        <button @click="isLogin = true" :style="{flex:1,padding:'10px',border:'none',cursor:'pointer',fontSize:'14px',fontWeight:600,background:isLogin?'var(--blue)':'var(--white)',color:isLogin?'#fff':'var(--ink)'}">登录</button>
        <button @click="isLogin = false" :style="{flex:1,padding:'10px',border:'none',cursor:'pointer',fontSize:'14px',fontWeight:600,background:!isLogin?'var(--blue)':'var(--white)',color:!isLogin?'#fff':'var(--ink)'}">注册</button>
      </div>

      <div style="display:flex;flex-direction:column;gap:12px">
        <el-input v-model="username" placeholder="用户名" size="large" />
        <el-input v-model="password" type="password" placeholder="密码" size="large" show-password @keyup.enter="submit" />
        <el-input v-if="!isLogin" v-model="email" placeholder="邮箱（选填）" size="large" />
        <button class="btn btn-primary" @click="submit" :disabled="loading" style="width:100%;padding:12px;font-size:15px">
          <span v-if="loading" class="spinner" style="width:14px;height:14px;border-width:2px;margin-right:6px"></span>
          {{ isLogin ? '登录' : '注册' }}
        </button>
        <p v-if="error" style="color:var(--down);font-size:13px;text-align:center">{{ error }}</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '@/api'

const router = useRouter()
const isLogin = ref(true)
const username = ref('')
const password = ref('')
const email = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  if (!username.value || !password.value) { error.value = '请输入用户名和密码'; return }
  loading.value = true; error.value = ''
  try {
    const path = isLogin.value ? '/auth/login' : '/auth/register'
    const body: any = { username: username.value, password: password.value }
    if (!isLogin.value) body.email = email.value
    const r = await api.post(path, body)
    const { access_token, username: uname } = r.data.data
    localStorage.setItem('token', access_token)
    localStorage.setItem('username', uname)
    ElMessage.success(isLogin.value ? '登录成功' : '注册成功')
    router.push('/')
  } catch (e: any) {
    error.value = e?.response?.data?.detail || '操作失败'
  } finally { loading.value = false }
}
</script>

<style scoped>
.spinner { display:inline-block;border:3px solid rgba(255,255,255,0.3);border-top-color:#fff;border-radius:50%;animation:spin 0.6s linear infinite;vertical-align:middle }
@keyframes spin { to { transform:rotate(360deg) } }
</style>
