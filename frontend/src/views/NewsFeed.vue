<template>
  <div>
    <section class="tile-light">
      <div class="container">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--s-xl)">
          <h1 class="t-display">资讯</h1>
          <div style="display:flex;gap:8px">
            <button class="btn btn-ghost" :disabled="refreshing" @click="refreshNews">
              {{ refreshing ? '刷新中...' : '🔄 刷新' }}
            </button>
            <button class="btn btn-primary" :disabled="!selectedIds.length" @click="analyzeSelected">分析选中 ({{ selectedIds.length }})</button>
          </div>
        </div>

        <!-- Analysis destination dialog -->
        <el-dialog v-model="showAnalyzeDialog" title="分析 {{ selectedIds.length }} 条资讯" width="420px">
          <p class="t-caption" style="margin-bottom:12px">选择分析结果的存放位置：</p>
          <el-radio-group v-model="analyzeToChat" style="display:flex;flex-direction:column;gap:8px;width:100%">
            <el-radio :value="true" size="large" style="width:100%">💬 发送到 AI 对话（可在对话中追问）</el-radio>
            <el-radio :value="false" size="large" style="width:100%">📊 在 AI 助手页面流式分析</el-radio>
          </el-radio-group>
          <div v-if="analyzeToChat" style="margin-top:12px">
            <label class="t-caption" style="display:block;margin-bottom:4px">选择对话（留空则创建新对话）</label>
            <el-select v-model="analyzeChatId" placeholder="创建新对话" clearable size="large" style="width:100%">
              <el-option v-for="s in chatSessions" :key="s.id" :label="s.title" :value="s.id" />
            </el-select>
          </div>
          <template #footer>
            <button class="btn btn-ghost" @click="showAnalyzeDialog = false">取消</button>
            <button class="btn btn-primary" @click="confirmAnalyze">确认</button>
          </template>
        </el-dialog>

        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:var(--s-lg)">
          <span class="chip" :class="{ active: !activeSector }" @click="activeSector='';fetchNews()">全部</span>
          <span v-for="s in sectors" :key="s" class="chip" :class="{ active: activeSector === s }" @click="activeSector = activeSector === s ? '' : s;fetchNews()">{{ s }}</span>
        </div>

        <div v-loading="loading">
          <div v-if="!articles.length" style="text-align:center;padding:var(--s-xxl)" class="t-caption">暂无资讯</div>

          <div v-for="group in groupedArticles" :key="group.label">
            <!-- Time group header -->
            <p class="t-fine" style="font-weight:600;color:var(--ink-faint);padding:var(--s-sm) 0;margin:0;border-bottom:1px solid var(--divider);margin-bottom:4px">
              🕐 {{ group.label }}
            </p>

            <div v-for="a in group.articles" :key="a.id" class="card"
              :class="{ 'analyzed': analyzedIds.has(a.id) }"
              style="margin-bottom:8px;padding:var(--s-md) var(--s-lg);cursor:pointer;display:flex;gap:var(--s-md);align-items:flex-start"
              :style="!analyzedIds.has(a.id) && selectedIds.includes(a.id) ? { borderColor: 'var(--blue)' } : {}"
              @click="!analyzedIds.has(a.id) && toggleSelect(a.id)">
              <el-checkbox :model-value="selectedIds.includes(a.id)" :disabled="analyzedIds.has(a.id)" @click.stop />
              <div style="flex:1">
                <p class="t-body" style="font-weight:600;margin-bottom:4px">
                  {{ a.title }}
                  <span v-if="analyzedIds.has(a.id)" class="chip" style="font-size:10px;padding:1px 6px;background:var(--hairline);color:var(--ink-faint);margin-left:6px">已分析</span>
                </p>
                <p class="t-fine" style="display:flex;gap:var(--s-sm);flex-wrap:wrap">
                  <span>{{ a.source }}</span>
                  <span v-if="a.published_at">{{ new Date(a.published_at).toLocaleDateString('zh-CN') }}</span>
                  <span v-for="s in a.sectors" :key="s" class="chip" style="font-size:11px;padding:2px 8px">{{ s }}</span>
                  <span v-for="f in a.matched_funds" :key="f" class="chip" style="font-size:11px;padding:2px 8px;color:var(--blue);border-color:var(--blue)">{{ f }}</span>
                </p>
              </div>
            </div>
          </div>
        </div>

        <div style="text-align:center;margin-top:var(--s-xl)" v-if="total > pageSize">
          <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" layout="prev,next" @current-change="fetchNews" />
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getNews, getSectors } from '@/api/news'
import type { NewsArticle } from '@/types'
import api from '@/api'

const router = useRouter()
const articles = ref<NewsArticle[]>([])
const sectors = ref<string[]>([])
const loading = ref(false), page = ref(1), pageSize = 20, total = ref(0)
const activeSector = ref(''), selectedIds = ref<string[]>([])
const analyzedIds = ref<Set<string>>(new Set())

// ── Time grouping ──
interface TimeGroup {
  label: string
  articles: NewsArticle[]
}

const groupedArticles = computed<TimeGroup[]>(() => {
  const groups = new Map<string, NewsArticle[]>()
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterday = new Date(today.getTime() - 86400000)
  const weekAgo = new Date(today.getTime() - 7 * 86400000)

  for (const a of articles.value) {
    const d = a.published_at ? new Date(a.published_at) : new Date()
    const hour = d.getHours()
    const dayStart = new Date(d.getFullYear(), d.getMonth(), d.getDate())

    let key: string
    if (dayStart.getTime() === today.getTime()) {
      key = `今天 ${String(hour).padStart(2, '0')}:00`
    } else if (dayStart.getTime() === yesterday.getTime()) {
      key = `昨天 ${String(hour).padStart(2, '0')}:00`
    } else if (dayStart >= weekAgo) {
      const weekDays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
      key = `${weekDays[d.getDay()]} ${String(hour).padStart(2, '0')}:00`
    } else {
      key = `${d.getMonth() + 1}月${d.getDate()}日 ${String(hour).padStart(2, '0')}:00`
    }

    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(a)
  }

  // Maintain insertion order by first occurrence in original list
  const seen = new Set<string>()
  const result: TimeGroup[] = []
  for (const a of articles.value) {
    const d = a.published_at ? new Date(a.published_at) : new Date()
    const hour = d.getHours()
    const dayStart = new Date(d.getFullYear(), d.getMonth(), d.getDate())
    let key: string
    if (dayStart.getTime() === today.getTime()) {
      key = `今天 ${String(hour).padStart(2, '0')}:00`
    } else if (dayStart.getTime() === yesterday.getTime()) {
      key = `昨天 ${String(hour).padStart(2, '0')}:00`
    } else {
      const weekDays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
      if (dayStart >= weekAgo) {
        key = `${weekDays[d.getDay()]} ${String(hour).padStart(2, '0')}:00`
      } else {
        key = `${d.getMonth() + 1}月${d.getDate()}日 ${String(hour).padStart(2, '0')}:00`
      }
    }
    if (!seen.has(key)) {
      seen.add(key)
      result.push({ label: key, articles: groups.get(key)! })
    }
  }
  return result
})

const refreshing = ref(false)

async function fetchNews() {
  loading.value = true
  try {
    const p: any = { page: page.value, page_size: pageSize }; if (activeSector.value) p.sector = activeSector.value
    const r = await getNews(p); articles.value = r.data.data.items; total.value = r.data.data.total
  } finally { loading.value = false }
}
function toggleSelect(id: string) { const i = selectedIds.value.indexOf(id); i >= 0 ? selectedIds.value.splice(i, 1) : selectedIds.value.push(id) }

async function refreshNews() {
  refreshing.value = true
  try {
    await api.post('/sync/news')
    ElMessage.success('资讯刷新成功')
    page.value = 1
    await fetchNews()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '刷新失败')
  } finally { refreshing.value = false }
}

const showAnalyzeDialog = ref(false)
const analyzeToChat = ref(true)  // true=send to chat, false=stream in AgentChat
const analyzeChatId = ref('')
const chatSessions = ref<any[]>([])

async function analyzeSelected() {
  const ids = [...selectedIds.value]
  if (!ids.length) return

  // Load chat sessions for the dialog
  try { const r = await api.get('/chat/sessions'); chatSessions.value = r.data.data } catch {}
  showAnalyzeDialog.value = true
}

async function confirmAnalyze() {
  const ids = [...selectedIds.value]
  selectedIds.value = []
  showAnalyzeDialog.value = false

  if (analyzeToChat.value) {
    // Create new chat session or use existing, then send analysis
    let chatId = analyzeChatId.value
    if (!chatId) {
      try {
        const r = await api.post('/chat/sessions', { title: '资讯分析 ' + new Date().toLocaleDateString('zh-CN') })
        chatId = r.data.data.id
      } catch { ElMessage.error('创建对话失败'); return }
    }
    // Send analysis to chat as a system message, then trigger AI analysis via chat
    router.push({ path: '/chat', query: { session: chatId, analyze_ids: ids.join(',') } })
  } else {
    router.push({ path: '/agent', query: { stream: ids.join(',') } })
  }
}
onMounted(async () => {
  await fetchNews()
  try { sectors.value = ((await getSectors()).data.data || []).map((s: any) => s.name) } catch {}
  // Load analyzed article IDs
  try { const r = await api.get('/agent/analyzed-articles'); analyzedIds.value = new Set(r.data.data || []) } catch {}
})
</script>

<style scoped>
.card.analyzed { background: var(--parchment); opacity: 0.7; cursor: default; }
.card.analyzed:hover { background: var(--parchment); }
</style>
