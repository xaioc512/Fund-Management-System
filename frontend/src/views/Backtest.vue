<template>
  <div>
    <section class="tile-light">
      <div class="container">
        <h1 class="t-display anim-fade-up" style="margin-bottom:var(--s-xxl)">定投回测</h1>

        <!-- Params card -->
        <div class="card anim-fade-up" style="padding:var(--s-lg);margin-bottom:20px">
          <div style="display:flex;align-items:flex-end;gap:var(--s-md);flex-wrap:wrap">
            <div style="width:140px">
              <label class="t-caption" style="display:block;margin-bottom:4px">基金代码</label>
              <el-input v-model="form.fund_code" placeholder="6位代码" maxlength="6" size="large" />
            </div>
            <div style="width:140px">
              <label class="t-caption" style="display:block;margin-bottom:4px">每次金额 (¥)</label>
              <el-input-number v-model="form.amount" :min="100" :step="500" size="large" style="width:100%" />
            </div>
            <div style="width:120px">
              <label class="t-caption" style="display:block;margin-bottom:4px">定投频率</label>
              <el-select v-model="form.frequency" size="large" style="width:100%">
                <el-option label="每月" value="monthly" />
                <el-option label="每周" value="weekly" />
                <el-option label="每日" value="daily" />
              </el-select>
            </div>
            <div style="width:150px">
              <label class="t-caption" style="display:block;margin-bottom:4px">开始日期</label>
              <el-date-picker v-model="form.start_date" type="date" size="large" style="width:100%" />
            </div>
            <div style="width:150px">
              <label class="t-caption" style="display:block;margin-bottom:4px">结束日期</label>
              <el-date-picker v-model="form.end_date" type="date" size="large" style="width:100%" />
            </div>
            <button class="btn btn-primary" @click="runBacktest" :disabled="loading" style="margin-bottom:0">
              <span v-if="loading" class="spinner" style="width:14px;height:14px;border-width:2px;margin-right:6px"></span>
              {{ loading ? '计算中...' : '开始回测' }}
            </button>
          </div>
          <!-- Quick presets -->
          <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
            <span class="t-fine" style="color:var(--ink-faint);padding-top:2px">快捷：</span>
            <span v-for="p in presets" :key="p.label" class="chip" style="cursor:pointer;font-size:11px" @click="applyPreset(p)">
              {{ p.label }}
            </span>
          </div>
        </div>

        <!-- Error -->
        <p v-if="error" style="color:var(--down);margin-bottom:16px">{{ error }}</p>

        <!-- Results -->
        <div v-if="result" class="anim-fade-up">
          <!-- Stat cards -->
          <div class="grid-3" style="margin-bottom:20px">
            <div class="card" style="text-align:center;padding:var(--s-lg)">
              <p class="t-caption">总投入</p>
              <p class="t-number">&yen;{{ result.total_invested.toLocaleString() }}</p>
            </div>
            <div class="card" style="text-align:center;padding:var(--s-lg)">
              <p class="t-caption">最终市值</p>
              <p class="t-number">&yen;{{ result.final_value.toLocaleString() }}</p>
            </div>
            <div class="card" style="text-align:center;padding:var(--s-lg)">
              <p class="t-caption">总收益</p>
              <p class="t-number" :class="result.total_return >= 0 ? 'up' : 'down'">
                {{ result.total_return >= 0 ? '+' : '' }}{{ result.total_return_pct.toFixed(2) }}%
              </p>
              <p class="t-caption">({{ result.total_return >= 0 ? '+' : '' }}&yen;{{ result.total_return.toLocaleString() }})</p>
            </div>
          </div>

          <!-- Key metrics -->
          <div class="grid-4" style="margin-bottom:20px">
            <div class="card" style="text-align:center;padding:var(--s-md)">
              <p class="t-fine" style="color:var(--ink-faint)">年化收益</p>
              <p class="t-caption" style="font-weight:700" :class="result.annual_return_pct >= 0 ? 'up' : 'down'">
                {{ result.annual_return_pct >= 0 ? '+' : '' }}{{ result.annual_return_pct.toFixed(2) }}%
              </p>
            </div>
            <div class="card" style="text-align:center;padding:var(--s-md)">
              <p class="t-fine" style="color:var(--ink-faint)">最大回撤</p>
              <p class="t-caption down" style="font-weight:700">-{{ result.max_drawdown_pct.toFixed(2) }}%</p>
            </div>
            <div class="card" style="text-align:center;padding:var(--s-md)">
              <p class="t-fine" style="color:var(--ink-faint)">夏普比率</p>
              <p class="t-caption" style="font-weight:700">{{ result.sharpe_ratio?.toFixed(2) ?? '--' }}</p>
            </div>
            <div class="card" style="text-align:center;padding:var(--s-md)">
              <p class="t-fine" style="color:var(--ink-faint)">年化波动</p>
              <p class="t-caption" style="font-weight:700">{{ result.volatility_pct?.toFixed(1) ?? '--' }}%</p>
            </div>
          </div>

          <!-- Chart: total invested vs market value -->
          <div class="card" style="padding:var(--s-md) var(--s-lg);margin-bottom:20px">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">市值走势 vs 累计投入</p>
            <v-chart :option="chartOption" style="height:320px" autoresize />
          </div>

          <!-- Purchase history table -->
          <div class="card" style="padding:0;overflow:hidden">
            <p class="t-caption" style="padding:var(--s-md) var(--s-lg);margin-bottom:0">最近 {{ result.purchases?.length ?? 0 }} 次买入（共 {{ result.purchase_count }} 次）</p>
            <el-table :data="result.purchases ?? []" size="small">
              <el-table-column prop="date" label="日期" width="120" />
              <el-table-column prop="nav" label="买入净值" width="120" />
              <el-table-column prop="shares_bought" label="买入份额" width="120" />
              <el-table-column prop="cumulative_shares" label="累计份额" width="120" />
              <el-table-column prop="cumulative_invested" label="累计投入" width="140">
                <template #default="{row}">&yen;{{ row.cumulative_invested.toLocaleString() }}</template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <!-- Empty state -->
        <div v-if="!result && !loading" class="card" style="padding:var(--s-xxl);text-align:center">
          <p class="t-caption">输入基金代码和定投参数，查看历史回测结果</p>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import api from '@/api'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])

const loading = ref(false)
const error = ref('')
const result = ref<any>(null)

const form = ref({
  fund_code: '',
  amount: 1000,
  frequency: 'monthly',
  start_date: new Date(Date.now() - 365 * 3 * 86400000),
  end_date: new Date(),
})

const presets = [
  { label: '近1年每月', start: subYears(1), end: new Date(), freq: 'monthly' },
  { label: '近3年每月', start: subYears(3), end: new Date(), freq: 'monthly' },
  { label: '近5年每月', start: subYears(5), end: new Date(), freq: 'monthly' },
  { label: '近1年每周', start: subYears(1), end: new Date(), freq: 'weekly' },
]

function subYears(n: number) { const d = new Date(); d.setFullYear(d.getFullYear() - n); return d }
function fmtDate(d: any) { return d ? new Date(d).toISOString().slice(0, 10) : '' }

function applyPreset(p: any) {
  form.value.start_date = p.start
  form.value.end_date = p.end
  form.value.frequency = p.freq
}

async function runBacktest() {
  if (!form.value.fund_code || form.value.fund_code.length !== 6) { ElMessage.warning('请输入6位基金代码'); return }
  loading.value = true; error.value = ''; result.value = null
  try {
    const r = await api.post('/backtest', {
      fund_code: form.value.fund_code,
      amount_per_period: form.value.amount,
      frequency: form.value.frequency,
      start_date: fmtDate(form.value.start_date),
      end_date: fmtDate(form.value.end_date),
    })
    result.value = r.data.data
  } catch (e: any) {
    error.value = e?.response?.data?.detail || '回测失败'
  } finally { loading.value = false }
}

const chartOption = computed(() => {
  if (!result.value?.daily_values) return {}
  const data = result.value.daily_values as any[]
  return {
    tooltip: { trigger: 'axis' as const },
    legend: { data: ['持仓市值', '累计投入'], bottom: 0 },
    grid: { left: '3%', right: '3%', top: 10, bottom: 30, containLabel: true },
    xAxis: { type: 'category' as const, data: data.map((d: any) => d.date.slice(0, 10)), axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value' as const, axisLabel: { formatter: (v: number) => '¥' + (v / 10000).toFixed(0) + '万' } },
    series: [
      {
        name: '持仓市值', type: 'line', data: data.map((d: any) => d.total_value),
        smooth: true, symbol: 'none', lineStyle: { color: '#0066cc', width: 2 },
        areaStyle: { color: 'rgba(0,102,204,0.08)' },
      },
      {
        name: '累计投入', type: 'line', data: data.map((d: any) => d.total_invested),
        smooth: false, symbol: 'none', lineStyle: { color: '#aeaeb2', width: 1.5, type: 'dashed' as any },
      },
    ],
  }
})
</script>

<style scoped>
.spinner { display:inline-block;border:3px solid rgba(255,255,255,0.3);border-top-color:#fff;border-radius:50%;animation:spin 0.6s linear infinite;vertical-align:middle }
@keyframes spin { to { transform:rotate(360deg) } }
</style>
