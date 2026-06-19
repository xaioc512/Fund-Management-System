<template>
  <div class="dashboard">
    <el-row :gutter="16" class="stat-row">
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">总资产</div>
          <div class="stat-value">&yen;{{ store.totalAssets.toLocaleString() }}</div>
          <div class="stat-sub">
            <span :class="store.totalPL >= 0 ? 'up' : 'down'">
              累计 {{ store.totalPL >= 0 ? '+' : '' }}&yen;{{ store.totalPL.toFixed(2) }}
              ({{ store.summary ? (store.summary.total_pl_pct >= 0 ? '+' : '') + store.summary.total_pl_pct.toFixed(2) : '0.00' }}%)
            </span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">今日盈亏</div>
          <div class="stat-value" :class="store.todayPL >= 0 ? 'up' : 'down'">
            {{ store.todayPL >= 0 ? '+' : '' }}&yen;{{ store.todayPL.toFixed(2) }}
          </div>
          <div class="stat-sub">交易日盘中估算</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">持仓基金</div>
          <div class="stat-value">{{ store.summary?.holding_count ?? 0 }}只</div>
          <div class="stat-sub">总成本 &yen;{{ Number(store.summary?.total_cost ?? 0).toLocaleString() }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="section-card">
      <template #header>持仓明细</template>
      <el-table :data="store.summary?.holdings ?? []" stripe v-loading="store.loading"
        @row-click="handleRowClick" style="cursor:pointer">
        <el-table-column prop="fund_name" label="基金名称" min-width="180" />
        <el-table-column prop="fund_code" label="代码" width="90" />
        <el-table-column label="持有金额" width="130">
          <template #default="{row}">&yen;{{ Number(row.buy_amount).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="当前市值" width="130">
          <template #default="{row}">&yen;{{ (row.current_value ?? 0).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="累计盈亏" width="180" sortable prop="profit_loss_pct">
          <template #default="{row}">
            <span :class="(row.profit_loss_pct ?? 0) >= 0 ? 'up' : 'down'">
              {{ (row.profit_loss_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.profit_loss_pct ?? 0).toFixed(2) }}%
              (&yen;{{ (row.profit_loss ?? 0).toFixed(2) }})
            </span>
          </template>
        </el-table-column>
        <el-table-column label="今日涨跌" width="110">
          <template #default="{row}">
            <span :class="(row.today_change_pct ?? 0) >= 0 ? 'up' : 'down'">
              {{ (row.today_change_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.today_change_pct ?? 0).toFixed(2) }}%
            </span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never" class="section-card" v-if="store.summary?.holdings?.length">
      <template #header><span>收益走势</span></template>
      <div style="height:300px;display:flex;align-items:center;justify-content:center;color:#a8acb3;">
        图表区域 &mdash; 接入 ECharts 展示收益曲线与沪深300对比
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useHoldingsStore } from '@/stores/holdings'

const router = useRouter()
const store = useHoldingsStore()

function handleRowClick(row: any) {
  router.push(`/fund/${row.fund_code}`)
}

onMounted(() => store.fetchSummary())
</script>

<style scoped>
.stat-row { margin-bottom: 16px; }
.stat-card { border: 1px solid var(--color-hairline); }
.stat-label { font-size: 13px; color: var(--color-body); }
.stat-value { font-size: 28px; font-weight: 600; margin: 4px 0; }
.stat-sub { font-size: 13px; }
.up { color: var(--color-up); font-weight: 600; }
.down { color: var(--color-down); font-weight: 600; }
.section-card { margin-bottom: 16px; border: 1px solid var(--color-hairline); }
</style>
