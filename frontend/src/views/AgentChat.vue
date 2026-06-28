<template>
  <section class="tile-light">
    <div class="container">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--s-lg)">
        <h1 class="t-display anim-fade-up" style="margin-bottom:0">AI 助手</h1>
        <router-link to="/news" class="btn btn-primary anim-fade-up">📋 新分析</router-link>
      </div>

      <!-- ═══════ Streaming progress (new analysis in-flight) ═══════ -->
      <div v-if="streaming" class="card anim-fade-up" style="padding:var(--s-md) var(--s-lg);margin-bottom:16px">
        <p class="t-body" style="font-weight:600;margin-bottom:8px">🧠 正在分析 {{ streamArticleIds.length }} 条资讯...</p>
        <div v-for="s in streamSteps" :key="s.step" class="step-row" :class="{ done: s.status === 'done', active: s.status === 'active' }">
          <span class="step-icon">{{ s.status === 'done' ? '✅' : s.status === 'active' ? '⏳' : '⬜' }}</span>
          <span class="step-label">{{ s.label }}</span>
          <span class="step-msg" v-if="s.message">{{ s.message }}</span>
        </div>
        <div v-if="streamTokens.length" class="card-parch" style="padding:var(--s-sm) var(--s-md);margin-top:8px;max-height:200px;overflow-y:hidden;border-radius:8px">
          <pre class="json-out" v-html="highlightedStream"></pre>
        </div>
        <p v-if="streamError" style="color:var(--down);margin-top:8px">{{ streamError }}</p>
      </div>

      <!-- ═══════ Sector filter tabs ═══════ -->
      <div class="sector-tabs anim-fade-up" v-if="sectorTabs.length" style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:var(--s-lg)">
        <span class="chip" :class="{ active: activeSector === '' }" @click="activeSector = ''">
          全部 ({{ history.length }})
        </span>
        <span v-for="tab in sectorTabs" :key="tab.name"
          class="chip" :class="{ active: activeSector === tab.name }"
          @click="activeSector = tab.name">
          {{ tab.name }} ({{ tab.count }})
        </span>
      </div>

      <!-- ═══════ Empty state ═══════ -->
      <div v-if="!history.length && !histLoading && !streaming" class="card anim-fade-up" style="padding:var(--s-xxl);text-align:center">
        <p class="t-caption">暂无分析记录</p>
        <router-link to="/news" class="btn btn-primary" style="margin-top:var(--s-lg);display:inline-block">前往资讯页选择文章分析</router-link>
      </div>

      <div v-loading="histLoading">
        <!-- ═══════ Analysis feed cards ═══════ -->
        <div v-for="entry in filteredEntries" :key="entry.analysis.id" class="card anim-fade-up feed-card" style="margin-bottom:12px;padding:0;overflow:hidden">

          <!-- Card surface -->
          <div @click="currentId === entry.analysis.id ? closeDetail() : loadDetail(entry.analysis)"
            style="padding:var(--s-md) var(--s-lg);cursor:pointer">

            <!-- Row 1: sentiment + sector chips -->
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap">
              <span :class="entry.sentiment === 'bullish' ? 'up' : entry.sentiment === 'bearish' ? 'down' : ''" style="font-weight:700;font-size:13px">
                {{ entry.sentiment === 'bullish' ? '📈 利好' : entry.sentiment === 'bearish' ? '📉 利空' : '➖ 中性' }}
              </span>
              <span v-for="s in (entry.analysis.raw_response?.parsed?.affected_sectors || [])" :key="s" class="chip" style="font-size:10px;padding:1px 6px">{{ s }}</span>
            </div>

            <!-- Row 2: AI summary -->
            <p class="t-body" style="margin-bottom:6px;line-height:1.5">{{ entry.summary }}</p>

            <!-- Row 3: fund impact scores (compact) -->
            <div v-if="entry.impacts.length" style="display:flex;flex-wrap:wrap;gap:12px;margin-bottom:6px">
              <span v-for="imp in entry.impacts.slice(0, 5)" :key="imp.fund_type"
                class="t-fine" style="white-space:nowrap">
                <span style="font-weight:500">{{ imp.fund_type }}</span>
                <span :class="imp.sentiment === 'bullish' ? 'up' : imp.sentiment === 'bearish' ? 'down' : ''" style="font-weight:700;margin-left:4px">
                  {{ imp.sentiment === 'bullish' ? '📈' : imp.sentiment === 'bearish' ? '📉' : '➖' }}
                  {{ imp.score > 0 ? '+' : '' }}{{ imp.score.toFixed(2) }}
                </span>
              </span>
              <span v-if="entry.impacts.length > 5" class="t-fine" style="color:var(--ink-faint)">+{{ entry.impacts.length - 5 }}</span>
            </div>

            <!-- Row 4: article titles -->
            <div v-if="entry.articles.length" style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:4px">
              <span v-for="(art, ai) in entry.articles.slice(0, 3)" :key="ai"
                class="t-fine" style="color:var(--ink-faint);font-size:12px">
                · {{ art.title || '无标题' }}
              </span>
              <span v-if="entry.articles.length > 3" class="t-fine" style="color:var(--blue);font-size:11px">+{{ entry.articles.length - 3 }}</span>
            </div>

            <!-- Row 5: meta bar -->
            <div style="display:flex;align-items:center;gap:12px;font-size:11px;color:var(--ink-faint)">
              <span>{{ fmtDate(entry.date) }}</span>
              <span>{{ entry.articleCount }} 条资讯</span>
              <span>{{ entry.fundCount }} 只匹配基金</span>
              <span style="margin-left:auto;transition:transform 0.3s" :style="{ transform: currentId === entry.analysis.id ? 'rotate(180deg)' : '' }">▾</span>
            </div>
          </div>

          <!-- ═══════ Expanded: fund details ═══════ -->
          <div v-if="currentId === entry.analysis.id" style="border-top:1px solid var(--divider);padding:var(--s-md) var(--s-lg);background:var(--parchment)">
            <div v-for="imp in entry.impacts" :key="imp.fund_type" style="margin-bottom:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:2px">
                <span style="font-weight:600;font-size:13px">{{ imp.fund_type }}</span>
                <span :class="imp.sentiment === 'bullish' ? 'up' : imp.sentiment === 'bearish' ? 'down' : ''" style="font-weight:700;font-size:13px">
                  {{ imp.sentiment === 'bullish' ? '📈' : imp.sentiment === 'bearish' ? '📉' : '➖' }}
                  {{ imp.score > 0 ? '+' : '' }}{{ imp.score.toFixed(2) }}
                </span>
              </div>
              <p class="t-fine" style="margin:2px 0;color:var(--ink)">{{ imp.reasoning }}</p>
              <p class="t-fine" style="font-size:11px;color:var(--ink-faint);margin-bottom:6px">预期波动：{{ imp.volatility }}</p>
              <div v-if="imp.matched_funds?.length" style="display:flex;flex-wrap:wrap;gap:4px">
                <span v-for="f in imp.matched_funds.slice(0, 10)" :key="f.code"
                  class="chip fund-chip" @click.stop="$router.push(`/fund/${f.code}`)">
                  {{ f.code }} {{ f.name }}
                </span>
                <span v-if="imp.matched_funds.length > 10" class="t-fine" style="color:var(--ink-faint)">…+{{ imp.matched_funds.length - 10 }}</span>
              </div>
              <p v-else class="t-fine" style="color:var(--ink-faint);font-size:11px">未匹配到具体基金</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getAnalysisHistory, streamAnalysis } from '@/api/news'
import type { AgentAnalysis } from '@/types'

const route = useRoute()
const router = useRouter()

// ── History ──
const history = ref<AgentAnalysis[]>([])
const histLoading = ref(false)
const currentId = ref('')
const activeSector = ref('')

// ── Streaming ──
const streaming = ref(false)
const streamArticleIds = ref<string[]>([])
const streamSteps = ref<Array<{step:string;label:string;status:string;message:string}>>([
  { step: 'fetch', label: '检索资讯', status: 'waiting', message: '' },
  { step: 'read', label: '读取内容', status: 'waiting', message: '' },
  { step: 'analyze', label: 'AI 分析', status: 'waiting', message: '' },
  { step: 'match', label: '匹配基金', status: 'waiting', message: '' },
])
const streamTokens = ref<string[]>([])
const streamError = ref('')

function fmtDate(d?: string) { return d ? new Date(d).toLocaleString('zh-CN') : '' }

// ── JSON highlighting for streaming ──
function highlightJson(text: string) {
  if (!text) return ''
  return text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"([^"\\]*(\\.[^"\\]*)*)"/g, '<span style="color:#34c759">"$1"</span>')
    .replace(/\b(true|false|null)\b/g, '<span style="color:#af52de">$1</span>')
    .replace(/\b(-?\d+\.?\d*)\b/g, '<span style="color:#ff9f0a">$1</span>')
    .replace(/"(\w+)"\s*:/g, '<span style="color:#0066cc">"$1"</span>:')
}
const highlightedStream = computed(() => highlightJson(streamTokens.value.join('')))

// ── Sector tabs ──
const sectorTabs = computed(() => {
  const counts = new Map<string, number>()
  for (const item of history.value) {
    const sectors = item.raw_response?.parsed?.affected_sectors ?? []
    if (sectors.length === 0) {
      counts.set('其他', (counts.get('其他') || 0) + 1)
    } else {
      for (const s of sectors) counts.set(s, (counts.get(s) || 0) + 1)
    }
  }
  return Array.from(counts.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
})

// ── Build feed entries from history ──
interface FeedEntry {
  analysis: AgentAnalysis
  summary: string
  sentiment: string
  date: string
  articles: Array<{ title: string }>
  articleCount: number
  fundCount: number
  impacts: Array<{
    fund_type: string
    sentiment: string
    score: number
    volatility: string
    reasoning: string
    matched_funds: Array<{ code: string; name: string; fund_type: string; nav_current: number }>
  }>
}

const allEntries = computed<FeedEntry[]>(() => {
  return history.value.map(item => {
    const parsed = item.raw_response?.parsed
    const impacts = (parsed?.fund_impacts || []).map((imp: any) => ({
      fund_type: imp.fund_type || '',
      sentiment: imp.sentiment || 'neutral',
      score: imp.score || 0,
      volatility: imp.volatility || 'N/A',
      reasoning: imp.reasoning || '',
      matched_funds: imp.matched_funds || [],
    }))

    // Count unique funds
    const fundCodes = new Set<string>()
    for (const imp of impacts) {
      for (const f of imp.matched_funds) fundCodes.add(f.code)
    }

    return {
      analysis: item,
      summary: parsed?.summary || item.reasoning || '',
      sentiment: parsed?.sentiment || item.sentiment,
      date: item.created_at || '',
      articles: (item.article_ids ?? []).map((aid: string, i: number) => ({
        title: (item.article_titles?.[i]) ?? aid.slice(0, 8) + '...',
      })),
      articleCount: (item.article_ids || []).length,
      fundCount: fundCodes.size,
      impacts,
    }
  })
})

const filteredEntries = computed<FeedEntry[]>(() => {
  if (!activeSector.value) return allEntries.value
  return allEntries.value.filter(entry => {
    const sectors = entry.analysis.raw_response?.parsed?.affected_sectors ?? []
    if (activeSector.value === '其他' && sectors.length === 0) return true
    return sectors.includes(activeSector.value)
  })
})

// ── Detail ──
function loadDetail(item: AgentAnalysis) {
  currentId.value = item.id
}
function closeDetail() {
  currentId.value = ''
}

// ── Streaming ──
async function startStreaming(ids: string[]) {
  streaming.value = true
  streamArticleIds.value = ids
  streamSteps.value = [
    { step: 'fetch', label: '检索资讯', status: 'waiting', message: '' },
    { step: 'read', label: '读取内容', status: 'waiting', message: '' },
    { step: 'analyze', label: 'AI 分析', status: 'waiting', message: '' },
    { step: 'match', label: '匹配基金', status: 'waiting', message: '' },
  ]
  streamTokens.value = []
  streamError.value = ''

  try {
    await streamAnalysis(
      { article_ids: ids },
      {
        onStep(step: string, status: string, _label: string, message: string) {
          void _label
          const s = streamSteps.value.find(s => s.step === step)
          if (s) { s.status = status; if (message) s.message = message }
        },
        onToken(text: string) { streamTokens.value.push(text) },
        onDone(result: any) {
          streaming.value = false
          // Prepend to history and expand it
          const newItem: AgentAnalysis = {
            id: result.id,
            article_ids: result.article_ids || [],
            article_titles: result.article_titles || [],
            fund_code: '__broad__',
            sentiment: result.sentiment,
            sentiment_score: 0,
            volatility_estimate: 'N/A',
            reasoning: result.overall_reasoning || '',
            raw_response: {
              text: result.raw_output || '',
              parsed: {
                summary: result.summary || '',
                affected_sectors: result.affected_sectors || [],
                sentiment: result.sentiment || 'neutral',
                fund_impacts: result.fund_impacts || [],
                overall_reasoning: result.overall_reasoning || '',
              },
            },
            created_at: result.created_at || new Date().toISOString(),
          }
          history.value.unshift(newItem)
          currentId.value = newItem.id
          router.replace({ query: {} })
        },
        onError(msg: string) {
          streamError.value = msg
          setTimeout(() => { streaming.value = false }, 3000)
        },
      }
    )
  } catch (e: any) {
    streamError.value = e.message || '连接失败'
    setTimeout(() => { streaming.value = false }, 3000)
  }
}

// ── Init ──
async function loadHistory() {
  histLoading.value = true
  try {
    const r = await getAnalysisHistory({ page_size: 50 })
    history.value = r.data.data.items || []
  } catch {} finally { histLoading.value = false }
}

watch(() => route.query, (q) => {
  if (q.stream) {
    const ids = (q.stream as string).split(',').filter(Boolean)
    startStreaming(ids)
  } else if (q.id) {
    loadHistory().then(() => {
      const f = history.value.find(h => h.id === q.id)
      if (f) currentId.value = f.id
    })
  } else {
    // Force reload to pick up any new analyses
    loadHistory()
    closeDetail()
  }
}, { immediate: true })
</script>

<style scoped>
/* ── Sector tabs ── */
.sector-tabs .chip { cursor:pointer;transition:all 0.2s;user-select:none }
.sector-tabs .chip:hover { border-color:var(--blue) }
.sector-tabs .chip.active { background:var(--blue);color:#fff;border-color:var(--blue) }

/* ── Feed cards ── */
.feed-card { transition:all 0.2s }
.feed-card:hover { border-color:var(--blue) }

/* ── Step rows ── */
.step-row { display:flex;align-items:center;gap:10px;padding:6px 0;border-bottom:1px solid var(--divider) }
.step-row:last-child { border-bottom:none }
.step-row:not(.done):not(.active) { opacity:0.4 }
.step-row.active .step-label { color:var(--blue);font-weight:600 }
.step-icon { font-size:16px;width:24px;text-align:center }
.step-label { font-size:13px;font-weight:500;flex:1 }
.step-msg { font-size:11px;color:var(--ink-faint) }

/* ── Fund chips ── */
.fund-chip { font-size:11px;padding:2px 8px;cursor:pointer;transition:all 0.15s }
.fund-chip:hover { background:var(--blue);color:#fff;border-color:var(--blue) }

/* ── JSON ── */
.json-out { font-size:11px;line-height:1.6;white-space:pre-wrap;word-break:break-all;margin:0 }
</style>
