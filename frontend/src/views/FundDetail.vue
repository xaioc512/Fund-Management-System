<template>
  <div v-loading="loading">
    <!-- Header tile -->
    <section class="tile-light">
      <div class="container">
        <el-page-header @back="$router.back()" style="margin-bottom:var(--s-xl)">
          <template #content>
            <span class="t-tagline">{{ fund?.name }} <span class="t-caption" style="margin-left:8px">{{ fund?.code }}</span></span>
          </template>
        </el-page-header>

        <!-- Quick actions -->
        <div v-if="fund" style="display:flex;gap:10px;margin-bottom:var(--s-lg);flex-wrap:wrap">
          <button class="btn btn-primary" @click="showAddHolding = true">📥 加入持仓</button>
          <button class="btn btn-ghost" @click="showAlertDialog = true">🔔 设置提醒</button>
        </div>

        <!-- Add to holdings dialog -->
        <el-dialog v-model="showAddHolding" title="加入持仓" width="420px">
          <div style="display:flex;flex-direction:column;gap:12px">
            <div>
              <label class="t-caption" style="display:block;margin-bottom:4px">基金</label>
              <p style="font-weight:600">{{ fund?.name }} ({{ fund?.code }})</p>
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:4px">买入金额 (¥)</label>
              <el-input-number v-model="newHoldingAmount" :min="0" :step="1000" size="large" style="width:100%" />
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:4px">买入日期</label>
              <el-date-picker v-model="newHoldingDate" type="date" size="large" style="width:100%" />
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:4px">时间</label>
              <el-radio-group v-model="newHoldingBefore3pm" size="large">
                <el-radio-button :value="true">三点前</el-radio-button>
                <el-radio-button :value="false">三点后</el-radio-button>
              </el-radio-group>
            </div>
          </div>
          <template #footer>
            <button class="btn btn-ghost" @click="showAddHolding = false">取消</button>
            <button class="btn btn-primary" @click="doAddHolding" :disabled="!newHoldingAmount">确认添加</button>
          </template>
        </el-dialog>

        <!-- Alert dialog -->
        <el-dialog v-model="showAlertDialog" title="设置净值提醒" width="420px">
          <div style="display:flex;flex-direction:column;gap:12px">
            <p>当 <b>{{ fund?.name }}</b> 单日涨跌幅超过以下阈值时通知你：</p>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:4px">提醒阈值 (%)</label>
              <el-input-number v-model="alertThreshold" :min="0.5" :max="10" :step="0.5" size="large" style="width:100%" />
            </div>
            <p class="t-fine" style="color:var(--ink-faint)">系统每 5 分钟检查一次实时估值，触发后记录到日志</p>
          </div>
          <template #footer>
            <button class="btn btn-ghost" @click="showAlertDialog = false">取消</button>
            <button class="btn btn-primary" @click="doSetAlert">确认设置</button>
          </template>
        </el-dialog>

        <!-- Stat row -->
        <div class="grid-2" style="margin-bottom:20px">
          <div class="card" style="text-align:center;padding:var(--s-xl)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">最新净值</p>
            <p class="t-number">{{ fund?.nav_current?.toFixed(4) ?? '-' }}</p>
            <p class="t-caption" style="margin-top:var(--s-xs)">{{ fund?.fund_type }} &middot; {{ fund?.company }}</p>
          </div>
          <div class="card" style="text-align:center;padding:var(--s-xl)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">同类排名</p>
            <p class="t-number" v-if="fund?.rank_info?.rank">
              {{ fund.rank_info.rank }}<span style="font-size:20px;font-weight:400;color:var(--ink-faint)"> / {{ fund.rank_info.total }}</span>
            </p>
            <p class="t-caption" style="margin-top:var(--s-xs)" v-if="fund?.rank_info?.percentile">超越 {{ (100 - fund.rank_info.percentile).toFixed(0) }}% 同类</p>
          </div>
        </div>

        <!-- Period returns + cost + sectors -->
        <div class="grid-3" style="margin-bottom:20px">
          <div class="card" style="text-align:center;padding:var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">阶段收益</p>
            <div class="grid-4" style="gap:12px;margin-top:8px">
              <div v-for="p in periodList" :key="p.key">
                <p class="t-fine" style="color:var(--ink-faint)">{{ p.key }}</p>
                <p class="t-caption" style="font-weight:600" :class="(fund?.period_returns?.[p.key] ?? 0) >= 0 ? 'up' : 'down'">
                  {{ (fund?.period_returns?.[p.key] ?? 0) >= 0 ? '+' : '' }}{{ (fund?.period_returns?.[p.key] ?? 0).toFixed(1) }}%
                </p>
              </div>
            </div>
          </div>
          <div class="card" style="text-align:center;padding:var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">买入成本</p>
            <el-input-number v-model="buyCost" :precision="4" :step="0.01" :min="0"
              size="small" controls-position="right" style="width:140px" @change="saveBuyCost" />
            <p class="t-caption" style="margin-top:8px" v-if="buyCost > 0 && fund?.nav_current">
              盈亏 <span :class="costPLPct >= 0 ? 'up' : 'down'" style="font-weight:600">{{ costPLPct >= 0 ? '+' : '' }}{{ costPLPct.toFixed(2) }}%</span>
            </p>
          </div>
          <div class="card" style="text-align:center;padding:var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">关联板块</p>
            <div style="display:flex;flex-wrap:wrap;gap:4px;justify-content:center;margin-top:8px">
              <span v-for="s in matchedSectors" :key="s" class="chip">{{ s }}</span>
              <span v-if="!matchedSectors.length" class="t-caption">基于重仓股匹配</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Chart — parchment tile -->
    <section class="tile-parch">
      <div class="container">
        <h2 class="t-tagline" style="margin-bottom:var(--s-lg)">净值走势</h2>
        <div style="display:flex;gap:8px;margin-bottom:var(--s-md)">
          <button v-for="p in ['1M','3M','6M','1Y','3Y','all']" :key="p"
            class="chip" :class="{ active: period === p }" @click="period = p">{{ p === 'all' ? '全部' : '近' + p.replace('M','月').replace('Y','年') }}</button>
        </div>
        <div class="card" style="padding:var(--s-lg)" v-if="chartDates.length">
          <v-chart :option="navChartOption" autoresize style="height:340px" />
        </div>
      </div>
    </section>

    <!-- Holdings + allocation — parchment tile continued -->
    <section class="tile-parch" style="padding-top:0">
      <div class="container">
        <div class="grid-2">
          <div class="card" style="padding:0;overflow:hidden">
            <div style="padding:var(--s-md) var(--s-lg);border-bottom:1px solid var(--divider)">
              <h3 class="t-caption" style="font-weight:600;color:var(--ink)">前十大重仓股</h3>
            </div>
            <el-table :data="fund?.top_stocks ?? []" size="small" max-height="340">
              <el-table-column type="index" width="36" />
              <el-table-column prop="code" label="代码" width="72" />
              <el-table-column prop="name" label="名称" min-width="100" />
              <el-table-column label="占比" width="72">
                <template #default="{row}">{{ row.ratio_pct ? row.ratio_pct.toFixed(1) + '%' : '-' }}</template>
              </el-table-column>
            </el-table>
          </div>
          <div class="card" style="padding:0;overflow:hidden">
            <div style="padding:var(--s-md) var(--s-lg);border-bottom:1px solid var(--divider)">
              <h3 class="t-caption" style="font-weight:600;color:var(--ink)">资产配置</h3>
            </div>
            <div style="padding:var(--s-lg)" v-if="Object.keys(assetData).length">
              <v-chart :option="pieOption" autoresize style="height:280px" />
            </div>
            <div v-else style="padding:40px;text-align:center" class="t-caption">暂无数据</div>
          </div>
        </div>
      </div>
    </section>

    <!-- Manager + table — parchment continued -->
    <section class="tile-parch" style="padding-top:0">
      <div class="container">
        <div class="card" style="padding:0;overflow:hidden;margin-bottom:var(--s-xl)" v-if="fund?.fund_manager?.name">
          <div style="padding:var(--s-md) var(--s-lg);border-bottom:1px solid var(--divider)">
            <h3 class="t-caption" style="font-weight:600;color:var(--ink)">基金经理</h3>
          </div>
          <div style="padding:var(--s-lg);display:flex;gap:var(--s-xxl)">
            <div><span class="t-fine" style="color:var(--ink-faint)">姓名</span><p class="t-body" style="font-weight:600">{{ fund.fund_manager.name }}</p></div>
            <div><span class="t-fine" style="color:var(--ink-faint)">从业时间</span><p class="t-body">{{ fund.fund_manager.work_time }}</p></div>
            <div><span class="t-fine" style="color:var(--ink-faint)">管理规模</span><p class="t-body">{{ fund.fund_manager.fund_size }}</p></div>
          </div>
        </div>

        <div class="card" style="padding:0;overflow:hidden">
          <div style="padding:var(--s-md) var(--s-lg);border-bottom:1px solid var(--divider);display:flex;align-items:center;justify-content:space-between">
            <h3 class="t-caption" style="font-weight:600;color:var(--ink)">涨跌明细</h3>
            <span class="t-fine">{{ growthTable.length }} 个交易日</span>
          </div>

          <!-- Custom daily change list -->
          <div style="max-height:440px;overflow-y:auto" class="daily-list">
            <div v-for="(row, i) in growthTable" :key="i"
              class="daily-row"
              :class="{ 'daily-up': row.growth_rate > 0, 'daily-down': row.growth_rate < 0 }"
              :style="{ animationDelay: `${Math.min(i * 0.015, 0.6)}s` }">
              <!-- Date -->
              <span class="daily-date">{{ row.date }}</span>
              <!-- Nav value -->
              <span class="daily-nav">{{ row.nav.toFixed(4) }}</span>
              <!-- Change bar + percentage -->
              <span class="daily-change">
                <span class="daily-bar" :style="barStyle(row.growth_rate)"></span>
                <span>{{ formatGrowth(row.growth_rate) }}</span>
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getFund } from '@/api/funds'
import { getHoldings } from '@/api/holdings'
import type { FundDetail as FD } from '@/types'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
use([CanvasRenderer, LineChart, PieChart, GridComponent, TooltipComponent, LegendComponent])

const STOCK_SECTOR: Record<string, { sector: string; namePat?: RegExp }[]> = {
  '300502': [{ sector: 'CPO/光通信', namePat: /新易盛/ }],
  '300308': [{ sector: 'CPO/光通信', namePat: /中际旭创/ }],
  '300394': [{ sector: 'CPO/光通信', namePat: /天孚通信/ }],
  '688498': [{ sector: 'CPO/光通信', namePat: /源杰科技/ }],
  '688313': [{ sector: '半导体' }, { sector: 'CPO/光通信' }],
  '002371': [{ sector: '半导体', namePat: /北方华创/ }],
  '688981': [{ sector: '半导体', namePat: /中芯国际/ }],
  '603986': [{ sector: '半导体', namePat: /兆易创新/ }, { sector: '存储芯片' }],
  '688256': [{ sector: 'AI/人工智能', namePat: /寒武纪/ }],
  '300750': [{ sector: '新能源', namePat: /宁德时代/ }],
  '002594': [{ sector: '新能源', namePat: /比亚迪/ }],
  '601012': [{ sector: '新能源', namePat: /隆基绿能/ }],
  '600519': [{ sector: '消费/白酒', namePat: /贵州茅台/ }],
  '000858': [{ sector: '消费/白酒', namePat: /五粮液/ }],
  '300760': [{ sector: '医药', namePat: /迈瑞医疗/ }],
  '603259': [{ sector: '医药', namePat: /药明康德/ }],
  '002475': [{ sector: '消费电子', namePat: /立讯精密/ }],
  '601899': [{ sector: '周期/资源', namePat: /紫金矿业/ }],
  '601138': [{ sector: '消费电子', namePat: /工业富联/ }],
  '688183': [{ sector: '半导体', namePat: /生益电子/ }, { sector: 'PCB' }],
  '600498': [{ sector: 'CPO/光通信', namePat: /烽火通信/ }],
  '688041': [{ sector: '半导体', namePat: /海光信息/ }],
}

const route = useRoute()
const code = route.params.code as string
const fund = ref<FD | null>(null)
const loading = ref(false)
const buyCost = ref(0)
const period = ref('6M')

const periodList = [{ key: '1M', label: '近1月' }, { key: '3M', label: '近3月' }, { key: '6M', label: '近6月' }, { key: '1Y', label: '近1年' }]
const periodDays: Record<string, number> = { '1M': 22, '3M': 66, '6M': 132, '1Y': 252, '3Y': 756, 'all': Infinity }

const filteredHistory = computed(() => {
  const hist = fund.value?.nav_history ?? []
  return hist.slice(-(periodDays[period.value] ?? 132))
})

const chartDates = computed(() => filteredHistory.value.map((h: any) => {
  const d = Number(h.date) > 1e12 ? new Date(Number(h.date)) : new Date(Number(h.date) * 1000)
  return `${d.getMonth() + 1}/${d.getDate()}`
}))

const navChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '2%', top: 10, bottom: 30, containLabel: true },
  xAxis: { type: 'category', data: chartDates.value, axisLabel: { fontSize: 10 } },
  yAxis: { type: 'value', scale: true },
  series: [{
    name: '净值', type: 'line', data: filteredHistory.value.map((h: any) => h.nav),
    smooth: false, symbol: 'none', lineStyle: { color: '#0066cc', width: 1.5 },
    areaStyle: { color: 'rgba(0,102,204,0.06)' }
  }]
}))

const assetData = computed(() => fund.value?.asset_allocation ?? {})
const pieOption = computed(() => {
  const alloc = assetData.value; if (!Object.keys(alloc).length) return {}
  const colors: Record<string, string> = { '股票占净比': '#0066cc', '债券占净比': '#ff9f0a', '现金占净比': '#34c759', '净资产': '#aeaeb2' }
  return {
    tooltip: { trigger: 'item', formatter: '{b}: {c}%' },
    legend: { bottom: 0 },
    series: [{ type: 'pie', radius: ['45%', '68%'], center: ['50%', '43%'],
      data: Object.entries(alloc).map(([k, v]) => ({ name: k, value: v, itemStyle: { color: colors[k] || '#d2d2d7' } })),
      label: { formatter: '{b}\n{c}%' } }]
  }
})

const matchedSectors = computed(() => {
  const stocks = fund.value?.top_stocks ?? []; const sectors = new Set<string>()
  for (const s of stocks) {
    const rules = STOCK_SECTOR[s.code]
    if (rules) for (const r of rules) { if (r.namePat && s.name) { if (r.namePat.test(s.name)) sectors.add(r.sector) } else if (!r.namePat) sectors.add(r.sector) }
  }
  return Array.from(sectors).slice(0, 8)
})

const growthTable = computed(() => {
  return [...filteredHistory.value].reverse().map((h: any) => ({
    date: (() => { const d = Number(h.date) > 1e12 ? new Date(Number(h.date)) : new Date(Number(h.date) * 1000); return `${d.getMonth() + 1}/${d.getDate()}` })(),
    nav: h.nav, growth_rate: h.growth_rate ?? 0,
  }))
})

const costPLPct = computed(() => { if (!buyCost.value || !fund.value?.nav_current) return 0; return (fund.value.nav_current - buyCost.value) / buyCost.value * 100 })

function saveBuyCost() { localStorage.setItem(`fund_buy_cost_${code}`, String(buyCost.value)) }

// ── Add to holdings ──
import api from '@/api'
import { ElMessage } from 'element-plus'
const showAddHolding = ref(false)
const newHoldingAmount = ref(0)
const newHoldingDate = ref(new Date())
const newHoldingBefore3pm = ref(true)

async function doAddHolding() {
  if (!newHoldingAmount.value || !fund.value) { ElMessage.warning('请输入买入金额'); return }
  const buyCostVal = fund.value.nav_current || 1
  const dateStr = newHoldingDate.value.toISOString().slice(0, 10)
  try {
    await api.post('/holdings', {
      fund_code: fund.value.code,
      buy_amount: newHoldingAmount.value,
      buy_cost: buyCostVal,
      buy_date: dateStr,
    })
    ElMessage.success('已加入持仓')
    showAddHolding.value = false
    newHoldingAmount.value = 0
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '添加失败') }
}

// ── Set alert ──
import { createAlert } from '@/api/alerts'
const showAlertDialog = ref(false)
const alertThreshold = ref(3.0)

async function doSetAlert() {
  if (!fund.value) return
  try {
    await createAlert({ fund_code: fund.value.code, fund_name: fund.value.name, threshold_pct: alertThreshold.value })
    ElMessage.success(`已为 ${fund.value.name} 设置 ±${alertThreshold.value}% 涨跌提醒`)
    showAlertDialog.value = false
  } catch (e: any) {
    if (e?.response?.status === 400) ElMessage.warning('该基金已有提醒')
    else ElMessage.error('设置失败')
  }
}

watch(() => route.params.code, (c) => { if (c) loadFund(c as string) })

async function loadFund(fc: string) {
  loading.value = true
  try { fund.value = (await getFund(fc)).data.data; loadBuyCost() } catch {} finally { loading.value = false }
}
async function loadBuyCost() {
  try { const m = ((await getHoldings()).data.data ?? []).find((h: any) => h.fund_code === code); if (m?.buy_cost) { buyCost.value = Number(m.buy_cost); return } } catch {}
  const s = localStorage.getItem(`fund_buy_cost_${code}`); if (s) buyCost.value = Number(s)
}
onMounted(() => loadFund(code))

function formatGrowth(v?: number) { if (v == null) return '-'; return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%` }
function barStyle(v: number) {
  const pct = Math.min(Math.abs(v) * 8, 100)
  return { width: `${pct}%`, background: v >= 0 ? 'var(--up)' : 'var(--down)', opacity: 0.18 + Math.abs(v) * 0.12 }
}
</script>

<style scoped>
/* Daily change list */
.daily-list { font-variant-numeric: tabular-nums; }
.daily-row {
  display: flex; align-items: center; gap: var(--s-md);
  padding: 9px var(--s-lg); border-bottom: 1px solid var(--divider);
  animation: fade-up 0.3s ease-out both;
  transition: background 0.15s;
}
.daily-row:hover { background: var(--parchment); }
.daily-row.daily-up { background: rgba(52,199,89,0.03); }
.daily-row.daily-down { background: rgba(255,59,48,0.03); }
.daily-row.daily-up:hover { background: rgba(52,199,89,0.07); }
.daily-row.daily-down:hover { background: rgba(255,59,48,0.07); }

.daily-date { width: 56px; font-size: 13px; font-weight: 500; color: var(--ink-faint); flex-shrink: 0; }
.daily-nav  { width: 80px; font-size: 15px; font-weight: 600; color: var(--ink); text-align: right; flex-shrink: 0; }
.daily-change { flex: 1; display: flex; align-items: center; gap: 10px; }
.daily-bar { height: 3px; border-radius: 4px; min-width: 40px; transition: width 0.4s ease; }
.daily-change span:last-child { font-size: 14px; font-weight: 600; min-width: 68px; text-align: right; }
.daily-up .daily-nav, .daily-up .daily-change span:last-child { color: var(--up); }
.daily-down .daily-nav, .daily-down .daily-change span:last-child { color: var(--down); }
</style>
