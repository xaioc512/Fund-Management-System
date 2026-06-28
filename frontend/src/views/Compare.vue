<template>
  <div>
    <section class="tile-light">
      <div class="container">
        <h1 class="t-display anim-fade-up" style="margin-bottom:var(--s-xxl)">基金对比</h1>

        <!-- Select funds -->
        <div class="card anim-fade-up" style="padding:var(--s-lg);margin-bottom:20px">
          <div style="display:flex;align-items:flex-end;gap:var(--s-md);flex-wrap:wrap">
            <div v-for="(code, i) in selectedCodes" :key="i" style="width:180px">
              <label class="t-caption" style="display:block;margin-bottom:2px">基金 {{ i + 1 }}</label>
              <el-autocomplete v-model="selectedCodes[i]" :fetch-suggestions="searchFunds"
                placeholder="代码或名称" :debounce="300" size="large"
                @select="(item) => selectedCodes[i] = item.code">
                <template #default="{ item }">
                  <span style="font-weight:600">{{ item.code }}</span>
                  <span style="font-size:13px;color:var(--ink-faint);margin-left:8px">{{ item.name }}</span>
                </template>
              </el-autocomplete>
            </div>
            <button v-if="selectedCodes.length < 5" class="btn btn-ghost" @click="selectedCodes.push('')" style="font-size:24px;padding:8px 16px">+</button>
            <button class="btn btn-primary" @click="doCompare" :disabled="loading || selectedCodes.filter(Boolean).length < 2">
              {{ loading ? '对比中...' : '开始对比' }}
            </button>
          </div>
          <!-- Quick: compare all holdings -->
          <div v-if="holdings.length >= 2" style="margin-top:10px">
            <span class="chip" style="cursor:pointer;font-size:11px" @click="compareHoldings">📊 对比全部持仓</span>
          </div>
        </div>

        <!-- Results -->
        <div v-if="result" class="anim-fade-up">
          <!-- Returns comparison table -->
          <div class="card" style="padding:0;overflow:auto;margin-bottom:20px">
            <table class="compare-table">
              <thead>
                <tr>
                  <th style="min-width:140px">指标</th>
                  <th v-for="f in result.funds" :key="f.code" style="min-width:140px">
                    <div style="font-weight:700">{{ f.name.length > 12 ? f.name.slice(0,12)+'...' : f.name }}</div>
                    <div style="font-size:11px;color:var(--ink-faint)">{{ f.code }}</div>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>类型</td>
                  <td v-for="f in result.funds" :key="f.code">{{ f.fund_type }}</td>
                </tr>
                <tr>
                  <td>最新净值</td>
                  <td v-for="f in result.funds" :key="f.code">{{ f.current_nav?.toFixed(4) ?? '-' }}</td>
                </tr>
                <tr>
                  <td>近1月</td>
                  <td v-for="f in result.funds" :key="f.code" :class="(f.returns?.['1m']??0) >= 0 ? 'up' : 'down'" style="font-weight:600">
                    {{ fmtPct(f.returns?.['1m']) }}
                  </td>
                </tr>
                <tr>
                  <td>近3月</td>
                  <td v-for="f in result.funds" :key="f.code" :class="(f.returns?.['3m']??0) >= 0 ? 'up' : 'down'" style="font-weight:600">
                    {{ fmtPct(f.returns?.['3m']) }}
                  </td>
                </tr>
                <tr>
                  <td>近6月</td>
                  <td v-for="f in result.funds" :key="f.code" :class="(f.returns?.['6m']??0) >= 0 ? 'up' : 'down'" style="font-weight:600">
                    {{ fmtPct(f.returns?.['6m']) }}
                  </td>
                </tr>
                <tr>
                  <td>近1年</td>
                  <td v-for="f in result.funds" :key="f.code" :class="(f.returns?.['1y']??0) >= 0 ? 'up' : 'down'" style="font-weight:600">
                    {{ fmtPct(f.returns?.['1y']) }}
                  </td>
                </tr>
                <tr>
                  <td>年化波动率</td>
                  <td v-for="f in result.funds" :key="f.code">{{ f.volatility_pct?.toFixed(1) ?? '-' }}%</td>
                </tr>
                <tr>
                  <td>最大回撤</td>
                  <td v-for="f in result.funds" :key="f.code" class="down">-{{ f.max_drawdown_pct?.toFixed(1) ?? '-' }}%</td>
                </tr>
                <tr>
                  <td>夏普比率</td>
                  <td v-for="f in result.funds" :key="f.code">{{ f.sharpe_ratio?.toFixed(2) ?? '-' }}</td>
                </tr>
                <tr>
                  <td>同类排名</td>
                  <td v-for="f in result.funds" :key="f.code">
                    {{ f.rank_percentile != null ? '前' + f.rank_percentile.toFixed(0) + '%' : '-' }}
                  </td>
                </tr>
                <tr>
                  <td>基金经理</td>
                  <td v-for="f in result.funds" :key="f.code">
                    {{ f.manager_name || '-' }}
                    <span v-if="f.manager_star">· {{ '⭐'.repeat(f.manager_star) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Returns bar chart -->
          <div class="card" style="padding:var(--s-md) var(--s-lg);margin-bottom:20px">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">各阶段收益对比</p>
            <v-chart :option="returnChartOption" style="height:280px" autoresize />
          </div>
        </div>

        <!-- Empty -->
        <div v-if="!result && !loading" class="card" style="padding:var(--s-xxl);text-align:center">
          <p class="t-caption">选择 2-5 只基金进行对比分析</p>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api'
import { useHoldingsStore } from '@/stores/holdings'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
use([CanvasRenderer, BarChart, GridComponent, TooltipComponent, LegendComponent])

const store = useHoldingsStore()
const selectedCodes = ref(['', ''])
const loading = ref(false)
const result = ref<any>(null)

const holdings = computed(() => store.summary?.holdings ?? [])

async function searchFunds(query: string, cb: (r: any[]) => void) {
  if (!query || query.trim().length < 2) { cb([]); return }
  try { const r = await api.get('/funds', { params: { search: query, page_size: 8 } }); cb(r.data.data.items || []) } catch { cb([]) }
}
function compareHoldings() {
  selectedCodes.value = holdings.value.map((h: any) => h.fund_code)
  if (selectedCodes.value.length < 2) selectedCodes.value.push('')
}
function fmtPct(v?: number) { return v != null ? (v >= 0 ? '+' : '') + v.toFixed(2) + '%' : '-' }

async function doCompare() {
  const codes = selectedCodes.value.filter(Boolean)
  if (codes.length < 2) { ElMessage.warning('至少选择2只基金'); return }
  loading.value = true; result.value = null
  try {
    const r = await api.get('/compare', { params: { codes: codes.join(',') } })
    result.value = r.data.data
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '对比失败')
  } finally { loading.value = false }
}

const PERIOD_LABELS = ['近1月', '近3月', '近6月', '近1年']
const PERIOD_KEYS = ['1m', '3m', '6m', '1y']
const BAR_COLORS = ['#0066cc', '#34c759', '#ff9f0a', '#af52de', '#ff3b30']

const returnChartOption = computed(() => {
  if (!result.value?.funds) return {}
  const funds = result.value.funds as any[]
  return {
    tooltip: { trigger: 'axis' as const },
    legend: { bottom: 0 },
    grid: { left: '3%', right: '3%', top: 10, bottom: 30, containLabel: true },
    xAxis: { type: 'category' as const, data: PERIOD_LABELS },
    yAxis: { type: 'value' as const, axisLabel: { formatter: (v: number) => v.toFixed(0) + '%' } },
    series: funds.map((f: any, i: number) => ({
      name: f.name.length > 10 ? f.name.slice(0, 10) + '...' : f.name,
      type: 'bar' as const,
      data: PERIOD_KEYS.map(k => f.returns?.[k] ?? 0),
      itemStyle: { color: BAR_COLORS[i % BAR_COLORS.length], borderRadius: [4, 4, 0, 0] },
    })),
  }
})

onMounted(() => store.fetchSummary())
</script>

<style scoped>
.compare-table { width:100%;border-collapse:collapse;font-size:13px }
.compare-table th,.compare-table td { padding:10px 14px;text-align:center;border-bottom:1px solid var(--divider) }
.compare-table thead th { background:var(--parchment);position:sticky;top:0;z-index:1 }
.compare-table td:first-child { text-align:left;font-weight:500;color:var(--ink-faint) }
</style>
