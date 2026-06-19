<template>
  <div class="fund-detail" v-loading="loading">
    <el-page-header @back="$router.back()" :content="fund?.name" />

    <el-row :gutter="16" style="margin-top:16px">
      <el-col :span="6"><el-statistic title="最新净值" :value="fund?.nav_current" :precision="4" /></el-col>
      <el-col :span="6"><el-statistic title="盘中估值" :value="fund?.nav_estimate ?? '-'" /></el-col>
      <el-col :span="6"><el-statistic title="基金类型" :value="fund?.fund_type ?? '-'" /></el-col>
      <el-col :span="6"><el-statistic title="基金公司" :value="fund?.company ?? '-'" /></el-col>
    </el-row>

    <el-card shadow="never" style="margin-top:16px">
      <template #header>历史净值走势</template>
      <div v-if="fund?.nav_history?.length" style="height:300px">
        <v-chart :option="chartOption" autoresize style="height:300px" />
      </div>
      <el-empty v-else description="暂无净值数据" />
    </el-card>

    <el-card shadow="never" style="margin-top:16px">
      <template #header>相关资讯</template>
      <div v-if="relatedNews.length === 0">
        <el-empty description="暂无相关资讯" />
      </div>
      <div v-else v-for="n in relatedNews" :key="n.id" style="padding:10px 0;border-bottom:1px solid var(--color-hairline)">
        <div style="font-weight:600">{{ n.title }}</div>
        <div style="font-size:12px;color:var(--color-body);margin-top:4px">
          {{ n.source }} · {{ n.published_at ? new Date(n.published_at).toLocaleDateString('zh-CN') : '' }}
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getFund } from '@/api/funds'
import { getNews } from '@/api/news'
import type { FundDetail, NewsArticle } from '@/types'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
use([CanvasRenderer, LineChart, GridComponent, TooltipComponent])

const route = useRoute()
const code = route.params.code as string
const fund = ref<FundDetail | null>(null)
const relatedNews = ref<NewsArticle[]>([])
const loading = ref(false)

const chartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '5%', containLabel: true },
  xAxis: { type: 'category', data: fund.value?.nav_history?.map(h => h.date) ?? [] },
  yAxis: { type: 'value', scale: true },
  series: [{
    name: '净值', type: 'line',
    data: fund.value?.nav_history?.map(h => h.nav) ?? [],
    smooth: true,
    lineStyle: { color: '#0052ff' },
    itemStyle: { color: '#0052ff' },
    areaStyle: { color: 'rgba(0,82,255,0.08)' }
  }]
}))

onMounted(async () => {
  loading.value = true
  try {
    const [fRes, nRes] = await Promise.all([
      getFund(code),
      getNews({ fund_code: code, page_size: 10 })
    ])
    fund.value = fRes.data.data
    relatedNews.value = nRes.data.data?.items ?? []
  } catch {} finally { loading.value = false }
})
</script>
