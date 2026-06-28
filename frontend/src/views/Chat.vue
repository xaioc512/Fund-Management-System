<template>
  <div class="chat-layout">
    <!-- Sidebar -->
    <aside class="chat-sidebar">
      <button class="btn btn-primary" @click="newChat" style="width:100%;margin-bottom:12px;padding:10px">+ 新对话</button>
      <div v-for="s in sessions" :key="s.id"
        class="chat-session-item" :class="{ active: activeSession === s.id }"
        @click="openSession(s.id)">
        <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px">{{ s.title }}</span>
        <span @click.stop="deleteSession(s.id)" style="cursor:pointer;opacity:0.4;font-size:14px">✕</span>
      </div>
    </aside>

    <!-- Main chat area -->
    <main class="chat-main">
      <div v-if="!activeSession" style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--ink-faint)">
        <div style="text-align:center">
          <p style="font-size:28px;margin-bottom:8px">💬</p>
          <p>选择对话或创建新对话</p>
        </div>
      </div>

      <template v-else>
        <!-- Messages -->
        <div class="chat-messages" ref="msgContainer">
          <div v-for="m in messages" :key="m.id" class="chat-msg" :class="m.role">
            <div class="chat-bubble">{{ m.content }}</div>
          </div>
          <div v-if="streaming" class="chat-msg assistant">
            <div class="chat-bubble">{{ streamText }}<span class="cursor-blink">|</span></div>
          </div>
        </div>

        <!-- Input -->
        <div class="chat-input-area">
          <el-input v-model="inputText" type="textarea" :rows="2" placeholder="输入消息..." @keyup.enter.ctrl="send" />
          <button class="btn btn-primary" @click="send" :disabled="!inputText.trim() || streaming" style="margin-top:8px;float:right">
            {{ streaming ? '回复中...' : '发送' }}
          </button>
        </div>
      </template>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api'

const sessions = ref<any[]>([])
const activeSession = ref('')
const messages = ref<any[]>([])
const inputText = ref('')
const streaming = ref(false)
const streamText = ref('')
const msgContainer = ref<HTMLElement | null>(null)

async function loadSessions() {
  try { const r = await api.get('/chat/sessions'); sessions.value = r.data.data } catch {}
}
async function newChat() {
  try {
    const r = await api.post('/chat/sessions', { title: '新对话' })
    sessions.value.unshift(r.data.data)
    activeSession.value = r.data.data.id
    messages.value = []
  } catch { ElMessage.error('创建失败') }
}
async function openSession(id: string) {
  activeSession.value = id
  try { const r = await api.get(`/chat/sessions/${id}/messages`); messages.value = r.data.data } catch {}
  scrollDown()
}
async function deleteSession(id: string) {
  try { await api.delete(`/chat/sessions/${id}`); sessions.value = sessions.value.filter(s => s.id !== id); if (activeSession.value === id) { activeSession.value = ''; messages.value = [] } } catch {}
}

async function send() {
  if (!inputText.value.trim() || streaming.value) return
  const text = inputText.value; inputText.value = ''
  messages.value.push({ id: 'temp', role: 'user', content: text })
  streaming.value = true; streamText.value = ''
  await nextTick(); scrollDown()

  try {
    const resp = await fetch(`/api/chat/sessions/${activeSession.value}/messages`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: text }),
    })
    const reader = resp.body!.getReader(); const decoder = new TextDecoder(); let buf = ''
    while (true) {
      const { done, value } = await reader.read(); if (done) break
      buf += decoder.decode(value, { stream: true })
      for (const block of buf.split('\n\n')) {
        if (!block.trim()) continue
        for (const line of block.split('\n')) {
          if (!line.startsWith('data: ')) continue
          try {
            const evt = JSON.parse(line.slice(6))
            if (evt.type === 'token') streamText.value += evt.text
            else if (evt.type === 'done') {
              messages.value.push({ id: evt.message_id, role: 'assistant', content: streamText.value })
              streamText.value = ''; streaming.value = false
            }
            else if (evt.type === 'error') { ElMessage.error(evt.message); streaming.value = false }
          } catch {}
        }
      }
    }
    loadSessions(); scrollDown()
  } catch { streaming.value = false; ElMessage.error('发送失败') }
}

function scrollDown() { nextTick(() => { if (msgContainer.value) msgContainer.value.scrollTop = msgContainer.value.scrollHeight }) }

// Handle query params for analysis results
import { useRoute, useRouter } from 'vue-router'
const route = useRoute()
const router = useRouter()

async function initFromQuery() {
  await loadSessions()
  const q = route.query
  if (q.session) {
    await openSession(q.session as string)
    if (q.analyze_ids) {
      const ids = (q.analyze_ids as string).split(',').filter(Boolean)
      // Fetch article contents + holdings + profile for context
      let context = `请分析以下 ${ids.length} 篇资讯对我持仓基金的影响，给出加减仓建议。\n\n`
      try {
        const newsResp = await api.get('/news', { params: { page_size: 50 } })
        const allArticles = newsResp.data.data?.items || []
        const selected = allArticles.filter((a: any) => ids.includes(a.id))
        if (selected.length > 0) {
          context += '## 待分析资讯\n\n'
          selected.forEach((a: any, i: number) => {
            context += `### 资讯${i + 1}：${a.title}\n${a.content || a.title}\n\n`
          })
        }
        // Fetch holdings context
        try {
          const hResp = await api.get('/holdings/summary')
          const h = hResp.data.data
          if (h?.holdings?.length) {
            context += '## 我的持仓\n'
            h.holdings.forEach((x: any) => {
              context += `- ${x.fund_name || x.fund_code}(${x.fund_code}) 市值¥${(x.current_value||0).toLocaleString()} 盈亏${(x.profit_loss_pct||0).toFixed(1)}% 占比${((x.current_value||0)/h.total_assets*100).toFixed(0)}%\n`
            })
            context += `\n总资产 ¥${h.total_assets.toLocaleString()} 累计盈亏 ${h.total_pl_pct.toFixed(2)}%\n`
          }
        } catch {}
        // Fetch profile
        try {
          const pResp = await api.get('/profile')
          const p = pResp.data.data
          if (p) {
            context += `\n## 投资偏好\n风险承受：${p.risk_tolerance} | 投资风格：${p.investment_style} | 偏好板块：${(p.preferred_sectors||[]).join('、') || '无'} | 投资期限：${p.investment_horizon}\n`
          }
        } catch {}
      } catch {}
      inputText.value = context
      router.replace({ query: {} })
      await send()
    }
    router.replace({ query: {} })
  }
}

initFromQuery()
</script>

<style scoped>
.chat-layout { display:flex;height:calc(100vh - 44px) }
.chat-sidebar { width:260px;background:var(--parchment);border-right:1px solid var(--hairline);padding:var(--s-md);overflow-y:auto }
.chat-session-item { display:flex;align-items:center;gap:8px;padding:10px 12px;border-radius:8px;cursor:pointer;margin-bottom:4px;transition:background 0.15s }
.chat-session-item:hover,.chat-session-item.active { background:var(--divider) }
.chat-main { flex:1;display:flex;flex-direction:column;overflow:hidden }
.chat-messages { flex:1;overflow-y:auto;padding:var(--s-lg) var(--s-xl) }
.chat-msg { margin-bottom:16px;display:flex }
.chat-msg.user { justify-content:flex-end }
.chat-bubble { max-width:75%;padding:10px 16px;border-radius:16px;font-size:14px;line-height:1.6;white-space:pre-wrap }
.chat-msg.user .chat-bubble { background:var(--blue);color:#fff;border-bottom-right-radius:4px }
.chat-msg.assistant .chat-bubble { background:var(--parchment);border-bottom-left-radius:4px }
.chat-input-area { padding:var(--s-md) var(--s-xl);border-top:1px solid var(--hairline) }
.cursor-blink { animation:blink 1s infinite }
@keyframes blink { 0%,100%{opacity:1} 50%{opacity:0} }
</style>
