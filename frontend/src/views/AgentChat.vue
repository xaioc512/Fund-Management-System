<template>
  <div class="agent-page">
    <el-row :gutter="16">
      <el-col :span="8">
        <el-card shadow="never">
          <template #header>分析历史</template>
          <div v-loading="loading">
            <div v-for="item in history" :key="item.id"
              class="history-item" :class="{ active: currentId === item.id }"
              @click="selectAnalysis(item)">
              <div style="font-weight:600">{{ item.fund_code }}</div>
              <div>
                <el-tag
                  :type="item.sentiment === 'bullish' ? 'success' : item.sentiment === 'bearish' ? 'danger' : 'info'"
                  size="small">
                  {{ item.sentiment === 'bullish' ? '📈 利好' : item.sentiment === 'bearish' ? '📉 利空' : '➖ 中性' }}
                  {{ item.sentiment_score }}
                </el-tag>
              </div>
              <div style="font-size:12px;color:var(--color-body);margin-top:4px">
                {{ item.created_at ? new Date(item.created_at).toLocaleDateString('zh-CN') : '' }}
              </div>
            </div>
            <el-empty v-if="!loading && history.length === 0" description="暂无分析记录" />
          </div>
        </el-card>
      </el-col>
      <el-col :span="16">
        <el-card shadow="never" v-if="currentAnalysis">
          <template #header>
            <span>分析结果</span>
            <el-tag
              :type="currentAnalysis.sentiment === 'bullish' ? 'success' : currentAnalysis.sentiment === 'bearish' ? 'danger' : 'info'"
              style="margin-left:12px">
              {{ currentAnalysis.sentiment === 'bullish' ? '📈 利好' : currentAnalysis.sentiment === 'bearish' ? '📉 利空' : '➖ 中性' }}
            </el-tag>
          </template>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="关联基金">{{ currentAnalysis.fund_code }}</el-descriptions-item>
            <el-descriptions-item label="情感评分">
              <span style="font-size:24px;font-weight:700"
                :style="{ color: currentAnalysis.sentiment_score >= 0 ? 'var(--color-up)' : 'var(--color-down)' }">
                {{ currentAnalysis.sentiment_score }}
              </span>
            </el-descriptions-item>
            <el-descriptions-item label="预估波动">{{ currentAnalysis.volatility_estimate }}</el-descriptions-item>
            <el-descriptions-item label="时间">{{ currentAnalysis.created_at }}</el-descriptions-item>
          </el-descriptions>
          <el-divider />
          <div>
            <h4>推理过程</h4>
            <p style="line-height:1.8;color:var(--color-body)">{{ currentAnalysis.reasoning }}</p>
          </div>
        </el-card>
        <el-empty v-else description="从资讯页选择文章进行分析，或从左侧选择历史记录" />
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getAnalysisHistory } from '@/api/news'
import type { AgentAnalysis } from '@/types'

const route = useRoute()
const history = ref<AgentAnalysis[]>([])
const loading = ref(false)
const currentAnalysis = ref<AgentAnalysis | null>(null)
const currentId = ref('')

function selectAnalysis(item: AgentAnalysis) {
  currentAnalysis.value = item
  currentId.value = item.id
}

onMounted(async () => {
  loading.value = true
  try {
    const res = await getAnalysisHistory({ page_size: 50 })
    history.value = res.data.data.items
    const id = route.query.id as string
    if (id) {
      const found = history.value.find(h => h.id === id)
      if (found) selectAnalysis(found)
    }
  } catch {
    // Analysis history failure is non-critical
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.agent-page { min-height: calc(100vh - 120px); }
.history-item { padding:10px 8px; border-bottom:1px solid var(--color-hairline); cursor:pointer; border-radius:4px; }
.history-item:hover { background:var(--color-surface-soft); }
.history-item.active { background:#f0f5ff; border-left:3px solid var(--color-primary); }
</style>
