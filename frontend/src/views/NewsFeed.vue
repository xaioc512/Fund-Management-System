<template>
  <div class="news-feed">
    <div class="feed-header">
      <h2>资讯</h2>
      <el-button type="primary" @click="analyzeSelected" :disabled="selectedIds.length === 0 || !currentFund">
        分析选中 ({{ selectedIds.length }})
      </el-button>
      <el-select v-model="currentFund" placeholder="选择关联基金" clearable style="width:200px;margin-left:12px">
        <el-option v-for="h in holdings" :key="h.fund_code" :label="h.fund_name" :value="h.fund_code" />
      </el-select>
    </div>

    <div class="sector-tabs">
      <el-tag v-for="s in sectors" :key="s"
        :type="activeSector === s ? 'primary' : 'info'"
        style="margin-right:8px;cursor:pointer"
        @click="activeSector = activeSector === s ? '' : s">
        {{ s }}
      </el-tag>
    </div>

    <div v-loading="loading">
      <div v-if="articles.length === 0" style="text-align:center;padding:60px">
        <el-empty description="暂无资讯，请先同步数据" />
      </div>
      <div v-else v-for="article in articles" :key="article.id"
        class="article-card"
        :class="{ selected: selectedIds.includes(article.id) }"
        @click="toggleSelect(article.id)">
        <el-checkbox :model-value="selectedIds.includes(article.id)" @click.stop />
        <div style="flex:1">
          <div style="font-weight:600;margin-bottom:4px">{{ article.title }}</div>
          <div style="font-size:12px;color:var(--color-body);display:flex;gap:12px;flex-wrap:wrap">
            <span>{{ article.source }}</span>
            <span v-if="article.published_at">{{ new Date(article.published_at).toLocaleDateString('zh-CN') }}</span>
            <el-tag v-for="s in article.sectors" :key="s" size="small" type="info">{{ s }}</el-tag>
            <el-tag v-for="f in article.matched_funds" :key="f" size="small" type="warning">{{ f }}</el-tag>
          </div>
        </div>
      </div>
    </div>

    <div class="pagination" v-if="total > pageSize">
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total"
        layout="prev,pager,next" @current-change="fetchNews" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getNews, getSectors, runAnalysis } from '@/api/news'
import { getHoldings } from '@/api/holdings'
import type { NewsArticle, Holding } from '@/types'

const router = useRouter()
const articles = ref<NewsArticle[]>([])
const holdings = ref<Holding[]>([])
const sectors = ref<string[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const total = ref(0)
const activeSector = ref('')
const selectedIds = ref<string[]>([])
const currentFund = ref('')

async function fetchNews() {
  loading.value = true
  try {
    const params: Record<string, any> = { page: page.value, page_size: pageSize }
    if (activeSector.value) params.sector = activeSector.value
    const res = await getNews(params)
    articles.value = res.data.data.items
    total.value = res.data.data.total
  } finally {
    loading.value = false
  }
}

function toggleSelect(id: string) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else selectedIds.value.push(id)
}

async function analyzeSelected() {
  if (!currentFund.value) {
    ElMessage.warning('请先选择关联基金')
    return
  }
  try {
    const res = await runAnalysis({ article_ids: selectedIds.value, fund_code: currentFund.value })
    ElMessage.success('分析完成')
    selectedIds.value = []
    router.push(`/agent?id=${res.data.data.id}`)
  } catch (e: any) {
    ElMessage.error('分析失败: ' + (e?.message || '未知错误'))
  }
}

onMounted(async () => {
  await fetchNews()
  try {
    const [hRes, sRes] = await Promise.all([getHoldings(), getSectors()])
    holdings.value = hRes.data.data || []
    sectors.value = (sRes.data.data || []).map((s: any) => s.name)
  } catch {
    // Holdings and sectors are optional enhancements
  }
})
</script>

<style scoped>
.feed-header { display:flex; align-items:center; gap:12px; margin-bottom:16px; }
.feed-header h2 { margin:0; font-size:22px; }
.sector-tabs { margin-bottom:16px; }
.article-card { display:flex; gap:12px; align-items:flex-start; padding:12px 16px;
  border:1px solid var(--color-hairline); border-radius:6px; margin-bottom:8px; cursor:pointer; }
.article-card:hover { background:var(--color-surface-soft); }
.article-card.selected { border-color:var(--color-primary); background:#f0f5ff; }
.pagination { margin-top:16px; display:flex; justify-content:center; }
</style>
