<template>
  <div>
    <!-- Hero tile — white -->
    <section class="tile-light">
      <div class="container">
        <h1 class="t-display anim-fade-up" style="margin-bottom:var(--s-xxl)">持仓</h1>

        <!-- Stat cards — 3-col -->
        <div class="grid-3 stagger">
          <div class="card stat-card" style="text-align:center;padding:var(--s-xl)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">总资产</p>
            <p class="t-number count-up">&yen;{{ store.totalAssets.toLocaleString() }}</p>
            <p class="t-caption" style="margin-top:var(--s-xs)" :class="store.totalPL >= 0 ? 'up' : 'down'">
              累计 {{ store.totalPL >= 0 ? '+' : '' }}&yen;{{ store.totalPL.toFixed(2) }}
              <span style="font-weight:700">({{ (store.summary?.total_pl_pct ?? 0) >= 0 ? '+' : '' }}{{ (store.summary?.total_pl_pct ?? 0).toFixed(2) }}%)</span>
            </p>
          </div>
          <div class="card stat-card" style="padding:var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-xs);text-align:center">今日盈亏</p>
            <p class="t-number" :class="store.todayPL >= 0 ? 'up' : 'down'" style="text-align:center">
              {{ store.todayPL >= 0 ? '+' : '' }}&yen;{{ store.todayPL.toFixed(2) }}
            </p>
            <p class="t-caption" style="margin-bottom:var(--s-sm);text-align:center">
              交易日盘中估算
              <span v-if="todayChangePct !== null" :class="todayChangePct >= 0 ? 'up' : 'down'" style="font-weight:600;margin-left:4px">
                {{ todayChangePct >= 0 ? '+' : '' }}{{ todayChangePct.toFixed(2) }}%
              </span>
            </p>
            <div v-if="store.summary?.holdings?.length" style="border-top:1px solid var(--divider);padding-top:var(--s-sm);margin-top:var(--s-sm)">
              <div v-for="h in store.summary.holdings" :key="h.fund_code"
                style="display:flex;justify-content:space-between;align-items:center;padding:3px 0;font-size:12px">
                <span style="color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:140px">
                  {{ (h.fund_name || h.fund_code).length > 10 ? (h.fund_name || h.fund_code).slice(0,10)+'...' : (h.fund_name || h.fund_code) }}
                </span>
                <span :class="(h.today_change_pct ?? 0) >= 0 ? 'up' : 'down'" style="font-weight:600;white-space:nowrap">
                  {{ (h.today_change_pct ?? 0) >= 0 ? '+' : '' }}{{ (h.today_change_pct ?? 0).toFixed(2) }}%
                  <span style="font-weight:400;margin-left:4px;font-size:11px;color:var(--ink-faint)">&yen;{{ (h.today_change_pct ?? 0) >= 0 ? '+' : '' }}{{ Math.abs(Math.round((h.current_value ?? 0) * (h.today_change_pct ?? 0) / 100)).toLocaleString() }}</span>
                </span>
              </div>
            </div>
          </div>
          <div class="card stat-card" style="text-align:center;padding:var(--s-xl)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">持仓基金</p>
            <p class="t-number">{{ store.summary?.holding_count ?? 0 }}<span style="font-size:20px;font-weight:400;color:var(--ink-faint)"> 只</span></p>
            <p class="t-caption" style="margin-top:var(--s-xs)">
              总成本 &yen;{{ Number(store.summary?.total_cost ?? 0).toLocaleString() }}
            </p>
            <div v-if="profitCount > 0 || lossCount > 0" style="display:flex;justify-content:center;gap:16px;margin-top:8px;font-size:12px">
              <span class="up">🟢 盈利 {{ profitCount }} 只</span>
              <span class="down">🔴 亏损 {{ lossCount }} 只</span>
            </div>
          </div>
        </div>

        <!-- Second row: Asset allocation + mini chart -->
        <div v-if="store.summary?.holdings?.length" class="grid-2 anim-fade-up" style="margin-top:20px">
          <div class="card" style="padding:var(--s-md) var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">资产配置</p>
            <v-chart :option="allocationOption" style="height:180px" autoresize />
          </div>
          <div class="card" style="padding:var(--s-md) var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">持仓占比</p>
            <v-chart :option="weightBarOption" style="height:180px" autoresize />
          </div>
        </div>
      </div>
    </section>

    <!-- ═══════ DCA Plans ═══════ -->
    <section class="tile-parch">
      <div class="container">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--s-lg);cursor:pointer" @click="dcaExpanded = !dcaExpanded">
          <h2 class="t-tagline" style="margin-bottom:0">
            <span style="transition:transform 0.3s;display:inline-block" :style="{ transform: dcaExpanded ? 'rotate(90deg)' : '' }">▸</span>
            💰 定投计划
            <span v-if="dcaPlans.length" class="chip" style="margin-left:8px;font-size:11px">{{ dcaPlans.length }} 个</span>
          </h2>
          <button class="btn btn-primary" @click.stop="showDcaDialog = true" style="min-width:120px">+ 新建计划</button>
        </div>
        <div v-show="dcaExpanded">
          <div v-if="dcaPlans.length" class="grid-2" style="margin-bottom:var(--s-md)">
            <div v-for="p in dcaPlans" :key="p.id" class="card" style="padding:var(--s-md) var(--s-lg)">
              <div style="display:flex;justify-content:space-between;align-items:flex-start">
                <div>
                  <p style="font-weight:600;font-size:14px">{{ p.fund_name || p.fund_code }}</p>
                  <p style="font-size:11px;color:var(--ink-faint)">{{ p.fund_code }} · {{ freqLabel(p.frequency) }} ¥{{ p.amount_per_period.toLocaleString() }}</p>
                  <p style="font-size:12px;margin-top:4px">
                    已投 {{ p.execution_count }} 次 · 累计 ¥{{ p.total_invested.toLocaleString() }}
                  </p>
                </div>
                <div style="text-align:right">
                  <span :class="p.overdue ? 'chip chip-danger' : 'chip'" style="font-size:12px">
                    {{ p.overdue ? '⚠️ 待执行' : '📅 ' + p.next_date }}
                  </span>
                  <div style="margin-top:8px;display:flex;gap:6px;justify-content:flex-end">
                    <button v-if="p.overdue" class="btn btn-primary" @click="executePlan(p)" style="font-size:12px;padding:4px 12px">执行</button>
                    <button class="btn btn-ghost" @click="deletePlan(p)" style="font-size:12px;padding:4px 8px">✕</button>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="card" style="padding:var(--s-lg);text-align:center;margin-bottom:var(--s-md)">
            <p class="t-caption">暂无定投计划，点击「新建计划」设置自动定投</p>
          </div>
        </div>
      </div>
    </section>

    <!-- DCA Create Dialog -->
    <el-dialog v-model="showDcaDialog" title="新建定投计划" width="440px">
      <div style="display:flex;flex-direction:column;gap:12px">
        <div>
          <label class="t-caption" style="display:block;margin-bottom:2px">基金代码</label>
          <el-autocomplete v-model="dcaForm.fund_code" :fetch-suggestions="searchFundsForDca"
            placeholder="输入6位代码或名称搜索" :debounce="300" size="large" style="width:100%"
            @select="onDcaFundSelect">
            <template #default="{ item }">
              <span style="font-weight:600">{{ item.code }}</span>
              <span style="font-size:13px;color:var(--ink-faint);margin-left:8px">{{ item.name }}</span>
            </template>
          </el-autocomplete>
        </div>
        <div>
          <label class="t-caption" style="display:block;margin-bottom:2px">每次金额 (¥)</label>
          <el-input-number v-model="dcaForm.amount" :min="100" :step="500" size="large" style="width:100%" />
        </div>
        <div>
          <label class="t-caption" style="display:block;margin-bottom:2px">定投频率</label>
          <el-radio-group v-model="dcaForm.frequency" size="large">
            <el-radio-button value="monthly">每月</el-radio-button>
            <el-radio-button value="weekly">每周</el-radio-button>
            <el-radio-button value="daily">每日</el-radio-button>
          </el-radio-group>
        </div>
        <div>
          <label class="t-caption" style="display:block;margin-bottom:2px">下次定投日期</label>
          <el-date-picker v-model="dcaForm.next_date" type="date" size="large" style="width:100%" />
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" @click="showDcaDialog = false">取消</button>
        <button class="btn btn-primary" @click="createPlan" :disabled="!dcaForm.fund_code">创建计划</button>
      </template>
    </el-dialog>

    <!-- ═══════ AI Portfolio Analysis ═══════ -->
    <section class="tile-parch">
      <div class="container">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--s-lg);cursor:pointer" @click="aiExpanded = !aiExpanded">
          <h2 class="t-tagline" style="margin-bottom:0">
            <span style="transition:transform 0.3s;display:inline-block" :style="{ transform: aiExpanded ? 'rotate(90deg)' : '' }">▸</span>
            🧠 AI 持仓分析
            <span v-if="aiResult && !aiExpanded" class="chip" :class="aiResult.overall_sentiment === 'bullish' ? 'up' : aiResult.overall_sentiment === 'bearish' ? 'down' : ''" style="margin-left:8px;font-size:11px">
              {{ aiResult.overall_sentiment === 'bullish' ? '📈 偏多' : aiResult.overall_sentiment === 'bearish' ? '📉 偏空' : '➖ 中性' }}
            </span>
          </h2>
          <div style="display:flex;gap:8px">
            <button class="btn btn-ghost" @click.stop="openPrefs" style="min-width:110px">⚙️ 偏好设置</button>
            <button class="btn btn-primary" @click.stop="triggerAIAnalysis" :disabled="aiAnalyzing" style="min-width:140px">
              <span v-if="aiAnalyzing" class="spinner" style="width:16px;height:16px;border-width:2px;margin-right:6px"></span>
              {{ aiAnalyzing ? '分析中...' : aiResult ? '🔄 重新分析' : '开始分析' }}
            </button>
          </div>
        </div>

        <!-- Preferences Dialog -->
        <el-dialog v-model="showPrefs" title="⚙️ 投资偏好设置" width="560px">
          <!-- Step 1: Text input + templates -->
          <p class="t-caption" style="margin-bottom:8px">用你自己的话描述投资偏好，AI 将自动解析</p>
          <el-input v-model="prefText" type="textarea" :rows="3"
            placeholder="例如：我喜欢科技股和新能源，能接受20%左右的回撤，长期投资3年以上，不太喜欢银行地产那些慢的…" />

          <!-- Templates -->
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin:10px 0">
            <span v-for="t in prefTemplates" :key="t.label"
              class="chip" style="cursor:pointer;font-size:11px" @click="prefText = t.text">
              📋 {{ t.label }}
            </span>
          </div>

          <button class="btn btn-primary" @click="doParsePrefs" :disabled="!prefText.trim() || parseLoading" style="width:100%;margin-bottom:12px">
            <span v-if="parseLoading" class="spinner" style="width:14px;height:14px;border-width:2px;margin-right:6px"></span>
            🤖 {{ parseLoading ? 'AI 解析中...' : 'AI 解析' }}
          </button>

          <!-- AI confidence note -->
          <div v-if="parseNote" class="card-parch" style="padding:8px 12px;margin-bottom:12px;border-radius:8px;font-size:12px">
            💡 {{ parseNote }}
          </div>

          <!-- Step 2: Review & tweak parsed result -->
          <div v-if="parseDone" style="display:flex;flex-direction:column;gap:12px">
            <p class="t-caption" style="font-weight:600;border-top:1px solid var(--divider);padding-top:12px">📋 解析结果（可手动调整）</p>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:2px">风险承受</label>
              <el-radio-group v-model="prefForm.risk_tolerance" size="small">
                <el-radio-button value="conservative">🛡️ 保守</el-radio-button>
                <el-radio-button value="moderate">⚖️ 稳健</el-radio-button>
                <el-radio-button value="aggressive">🚀 激进</el-radio-button>
              </el-radio-group>
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:2px">投资风格</label>
              <el-radio-group v-model="prefForm.investment_style" size="small">
                <el-radio-button value="growth">📈 成长</el-radio-button>
                <el-radio-button value="value">💎 价值</el-radio-button>
                <el-radio-button value="dividend">💰 红利</el-radio-button>
                <el-radio-button value="balanced">⚖️ 均衡</el-radio-button>
              </el-radio-group>
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:2px">偏好板块</label>
              <div style="display:flex;flex-wrap:wrap;gap:4px">
                <span v-for="s in allSectors" :key="s"
                  class="chip" :class="{ active: prefForm.preferred_sectors.includes(s) }"
                  style="cursor:pointer;font-size:12px;padding:2px 10px"
                  @click="toggleSector(s)">{{ s }}</span>
              </div>
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:2px">投资期限</label>
              <el-radio-group v-model="prefForm.investment_horizon" size="small">
                <el-radio-button value="short">短期</el-radio-button>
                <el-radio-button value="medium">中期</el-radio-button>
                <el-radio-button value="long">长期</el-radio-button>
              </el-radio-group>
            </div>
            <div>
              <label class="t-caption" style="display:block;margin-bottom:2px">
                单只仓位上限：{{ prefForm.max_single_position_pct }}%
              </label>
              <el-slider v-model="prefForm.max_single_position_pct" :min="10" :max="50" :step="5" show-stops size="small" />
            </div>
          </div>

          <template #footer>
            <button class="btn btn-ghost" @click="showPrefs = false">取消</button>
            <button class="btn btn-primary" @click="savePrefs" :disabled="!parseDone">确认保存</button>
          </template>
        </el-dialog>

        <div v-show="aiExpanded">

        <!-- Streaming progress -->
        <div v-if="aiAnalyzing" class="card anim-fade-up" style="padding:var(--s-md) var(--s-lg);margin-bottom:var(--s-md)">
          <p class="t-body" style="font-weight:600;margin-bottom:var(--s-sm)">正在分析你的持仓组合...</p>
          <div v-for="s in aiSteps" :key="s.step" class="step-row" :class="{ done: s.status === 'done', active: s.status === 'active' }">
            <span class="step-icon">{{ s.status === 'done' ? '✅' : s.status === 'active' ? '⏳' : '⬜' }}</span>
            <span class="step-label">{{ s.label }}</span>
            <span class="step-msg" v-if="s.message">{{ s.message }}</span>
          </div>
          <div v-if="aiTokens.length" class="card-parch" style="padding:var(--s-sm) var(--s-md);margin-top:8px;max-height:150px;overflow-y:auto;border-radius:8px;font-size:12px;line-height:1.5;white-space:pre-wrap;word-break:break-all;">{{ aiTokens.join('') }}</div>
          <p v-if="aiError" style="color:var(--down);margin-top:8px">{{ aiError }}</p>
        </div>

        <!-- Results -->
        <div v-if="aiResult && !aiAnalyzing" class="anim-fade-up" style="margin-bottom:var(--s-md)">
          <!-- Portfolio Overview Card -->
          <div class="card" style="padding:var(--s-md) var(--s-lg);margin-bottom:12px">
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px">
              <span :class="aiResult.overall_sentiment === 'bullish' ? 'up' : aiResult.overall_sentiment === 'bearish' ? 'down' : ''" style="font-weight:700;font-size:15px">
                {{ sentimentEmoji(aiResult.overall_sentiment) }}
                {{ aiResult.overall_sentiment === 'bullish' ? '整体偏多' : aiResult.overall_sentiment === 'bearish' ? '整体偏空' : '整体中性' }}
              </span>
              <span class="chip" style="font-size:11px">{{ aiResult.portfolio_data.holding_count }} 只基金</span>
              <span class="chip" style="font-size:11px">总资产 ¥{{ aiResult.portfolio_data.total_assets.toLocaleString() }}</span>
            </div>
            <p class="t-body" style="margin-bottom:4px">{{ aiResult.portfolio_summary }}</p>
            <p class="t-body" style="margin-bottom:4px;color:var(--ink-faint)">📋 {{ aiResult.overall_strategy }}</p>
            <p v-if="aiResult.concentration_warning" style="color:var(--orange);font-size:12px;margin-bottom:0">⚠️ {{ aiResult.concentration_warning }}</p>
            <p v-if="aiResult.portfolio_risk" style="color:var(--ink-faint);font-size:12px;margin-bottom:0;margin-top:4px">🛡️ {{ aiResult.portfolio_risk }}</p>
          </div>

          <!-- Per-Fund Analysis Cards -->
          <div class="grid-2" style="margin-bottom:12px">
            <div v-for="fa in aiResult.fund_analyses" :key="fa.fund_code" class="card" style="padding:var(--s-md) var(--s-lg);cursor:pointer" @click="$router.push(`/fund/${fa.fund_code}`)">
              <!-- Header: fund name + recommendation badge -->
              <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px;gap:8px">
                <div style="flex:1;min-width:0">
                  <p style="font-weight:700;font-size:14px;margin-bottom:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{{ fa.fund_name }}</p>
                  <p style="font-size:11px;color:var(--ink-faint)">{{ fa.fund_code }}</p>
                </div>
                <div style="text-align:right;flex-shrink:0">
                  <span :class="'badge ' + recBadgeClass(fa.recommendation)" style="font-size:13px;padding:4px 12px;margin-bottom:4px;display:inline-block">
                    {{ fa.recommendation }}
                    <span v-if="fa.suggested_action_ratio !== 0" style="margin-left:4px">
                      ({{ fa.suggested_action_ratio > 0 ? '+' : '' }}{{ (fa.suggested_action_ratio * 100).toFixed(0) }}%)
                    </span>
                  </span>
                  <div v-if="fa.suggested_amount" style="font-size:11px;color:var(--ink-faint);margin-top:2px">
                    ≈ {{ fa.suggested_action_ratio > 0 ? '+' : '' }}{{ fmtAmount(fa.suggested_amount) }}
                  </div>
                </div>
              </div>

              <!-- Sentiment + Score + Risk -->
              <div style="display:flex;gap:16px;align-items:center;margin-bottom:8px;flex-wrap:wrap">
                <span :class="fa.sentiment === 'bullish' ? 'up' : fa.sentiment === 'bearish' ? 'down' : ''" style="font-weight:700;font-size:13px">
                  {{ sentimentEmoji(fa.sentiment) }} 评分 {{ fa.score > 0 ? '+' : '' }}{{ fa.score.toFixed(2) }}
                </span>
                <span class="chip" :class="fa.risk_level === '高' ? 'chip-danger' : fa.risk_level === '低' ? 'chip-safe' : ''" style="font-size:11px">
                  {{ fa.risk_level === '高' ? '🔴' : fa.risk_level === '低' ? '🟢' : '🟡' }} 风险{{ fa.risk_level }}
                </span>
              </div>

              <!-- Reasoning -->
              <p class="t-fine" style="margin-bottom:8px;line-height:1.5">{{ fa.reasoning }}</p>

              <!-- Key signals -->
              <p class="t-fine" style="font-size:11px;color:var(--blue);margin-bottom:8px">{{ fa.key_signals }}</p>

              <!-- Quant data bar -->
              <div v-if="fa.quant_signals" style="display:flex;flex-wrap:wrap;gap:8px;font-size:11px;color:var(--ink-faint);border-top:1px solid var(--divider);padding-top:8px">
                <span v-if="fa.quant_signals.trend_5d_pct != null" :class="fa.quant_signals.trend_5d_pct >= 0 ? 'up' : 'down'">
                  5日 {{ fmtPct(fa.quant_signals.trend_5d_pct) }}
                </span>
                <span v-if="fa.quant_signals.trend_20d_pct != null" :class="fa.quant_signals.trend_20d_pct >= 0 ? 'up' : 'down'">
                  20日 {{ fmtPct(fa.quant_signals.trend_20d_pct) }}
                </span>
                <span v-if="fa.quant_signals.return_1m != null" :class="fa.quant_signals.return_1m >= 0 ? 'up' : 'down'">
                  1月 {{ fmtPct(fa.quant_signals.return_1m) }}
                </span>
                <span v-if="fa.quant_signals.annual_volatility_pct != null">
                  波动 {{ fa.quant_signals.annual_volatility_pct.toFixed(0) }}%
                </span>
                <span v-if="fa.position_weight_pct != null">
                  占比 {{ fa.position_weight_pct }}%
                </span>
                <span :class="(fa.profit_loss_pct ?? 0) >= 0 ? 'up' : 'down'">
                  盈亏 {{ fmtPct(fa.profit_loss_pct) }}
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- Empty state: no analysis yet -->
        <div v-if="!aiResult && !aiAnalyzing" class="card" style="padding:var(--s-lg) var(--s-xl);text-align:center">
          <p class="t-caption" style="margin-bottom:0">点击上方按钮，AI 将读取你的持仓数据并结合最新资讯，为每只基金提供加减仓建议</p>
        </div>
        </div><!-- /v-show=aiExpanded -->
      </div>
    </section>

    <!-- Holdings — parchment tile -->
    <section class="tile-parch">
      <div class="container">
        <!-- Health Score -->
        <div v-if="healthData" class="grid-2 anim-fade-up" style="margin-bottom:var(--s-lg)">
          <div class="card" style="text-align:center;padding:var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-xs)">持仓健康度</p>
            <p class="t-number" :class="healthColor(healthData.overall_score)">
              {{ healthData.overall_score.toFixed(0) }}
              <span style="font-size:16px;font-weight:400">/100</span>
            </p>
            <span class="chip" :style="{background:healthBg(healthData.overall_score),color:'#fff',fontSize:'14px',padding:'4px 16px'}">
              {{ healthData.grade }}
            </span>
            <div style="margin-top:8px;font-size:11px;color:var(--ink-faint)">
              {{ healthData.portfolio_stats?.holdings }} 只 · {{ healthData.portfolio_stats?.win_count }} 盈 {{ healthData.portfolio_stats?.loss_count }} 亏
            </div>
          </div>
          <div class="card" style="padding:var(--s-sm) var(--s-md)">
            <v-chart :option="healthRadarOption" style="height:240px" autoresize />
          </div>
        </div>

        <!-- Penetration analysis -->
        <h2 class="t-tagline" style="margin-bottom:var(--s-sm);display:flex;align-items:center;gap:12px">
          穿透持仓
          <button class="btn btn-ghost" @click="loadPenetration" :disabled="penLoading" style="font-size:12px;padding:4px 12px">
            {{ penData ? '🔄 刷新' : '🔍 分析' }}
          </button>
        </h2>
        <div v-if="penData" class="grid-2 anim-fade-up" style="margin-bottom:var(--s-lg)">
          <div class="card" style="padding:var(--s-md) var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">前 10 大重仓股</p>
            <div v-for="(s, i) in penData.top_stocks?.slice(0, 10)" :key="s.code"
              style="display:flex;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--divider)">
              <span style="font-size:11px;color:var(--ink-faint);width:18px">{{ Number(i) + 1 }}</span>
              <span style="flex:1;font-size:13px;font-weight:500">{{ s.name }}</span>
              <span class="chip" style="font-size:10px;padding:1px 6px">{{ s.sector }}</span>
              <span style="font-size:12px;font-weight:600;white-space:nowrap">{{ s.pct }}%</span>
            </div>
            <div v-if="penData.concentration" style="margin-top:8px;font-size:11px;color:var(--ink-faint);display:flex;gap:12px">
              <span>Top3: {{ penData.concentration.top3_pct }}%</span>
              <span>Top5: {{ penData.concentration.top5_pct }}%</span>
              <span>Top10: {{ penData.concentration.top10_pct }}%</span>
              <span>共 {{ penData.concentration.unique_stocks }} 只</span>
            </div>
          </div>
          <div class="card" style="padding:var(--s-md) var(--s-lg)">
            <p class="t-caption" style="margin-bottom:var(--s-sm)">行业分布</p>
            <v-chart v-if="penSectorOption" :option="penSectorOption" style="height:220px" autoresize />
          </div>
        </div>

        <!-- Daily P&L Calendar -->
        <div v-if="calData" class="card anim-fade-up" style="padding:var(--s-md) var(--s-lg);margin-bottom:var(--s-lg)">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:var(--s-sm)">
            <p class="t-caption">每日市值走势 — 分基金（近 90 天）</p>
            <button class="btn btn-ghost" @click="loadCalendar" style="font-size:11px;padding:2px 8px">🔄</button>
          </div>
          <v-chart :option="calendarOption" style="height:280px" autoresize />
        </div>

        <h2 class="t-tagline" style="margin-bottom:var(--s-lg)">持仓明细</h2>
        <div class="card" style="padding:0;overflow:hidden">
          <!-- Skeleton loading -->
          <template v-if="store.loading">
            <div v-for="i in 3" :key="i" style="padding:var(--s-md) var(--s-lg);border-bottom:1px solid var(--divider)">
              <el-skeleton :rows="1" animated />
            </div>
          </template>
          <el-table v-else :data="store.summary?.holdings ?? []"
            @row-click="handleRowClick" :row-class-name="tableRowClass">
            <el-table-column prop="fund_name" label="基金名称" min-width="180">
              <template #default="{row}">
                <div>
                  <span style="font-weight:600;font-size:14px">{{ row.fund_name || row.fund_code }}</span>
                  <span style="font-size:11px;color:var(--ink-faint);margin-left:6px">{{ row.fund_code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="占比" width="100">
              <template #default="{row}">
                <div style="display:flex;align-items:center;gap:6px">
                  <div style="flex:1;height:6px;border-radius:3px;background:var(--divider);overflow:hidden">
                    <div :style="{width: weightPct(row) + '%', height:'100%', borderRadius:'3px', background: (row.profit_loss_pct ?? 0) >= 0 ? 'var(--up)' : 'var(--down)'}" />
                  </div>
                  <span style="font-size:12px;color:var(--ink-faint);min-width:36px">{{ weightPct(row) }}%</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="市值 / 成本" width="160">
              <template #default="{row}">
                <div style="font-size:13px;font-weight:500">&yen;{{ (row.current_value ?? 0).toLocaleString() }}</div>
                <div style="font-size:11px;color:var(--ink-faint)">成本 &yen;{{ Number(row.buy_amount).toLocaleString() }}</div>
              </template>
            </el-table-column>
            <el-table-column label="累计盈亏" width="150" sortable prop="profit_loss_pct">
              <template #default="{row}">
                <span :class="(row.profit_loss_pct ?? 0) >= 0 ? 'up' : 'down'" style="font-weight:700;font-size:13px">
                  {{ (row.profit_loss_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.profit_loss_pct ?? 0).toFixed(2) }}%
                </span>
                <span style="font-size:11px;color:var(--ink-faint);margin-left:4px">&yen;{{ (row.profit_loss ?? 0).toFixed(2) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="今日" width="90">
              <template #default="{row}">
                <span :class="(row.today_change_pct ?? 0) >= 0 ? 'up' : 'down'" style="font-weight:600;font-size:13px">
                  {{ (row.today_change_pct ?? 0) >= 0 ? '+' : '' }}{{ (row.today_change_pct ?? 0).toFixed(2) }}%
                </span>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>
    </section>

    <!-- Operations — collapsible -->
    <section class="tile-parch" v-if="store.summary?.holdings?.length" style="padding-top:0">
      <div class="container">
        <h2 class="t-tagline" style="margin-bottom:var(--s-lg);cursor:pointer" @click="opsExpanded = !opsExpanded">
          <span style="transition:transform 0.3s;display:inline-block" :style="{ transform: opsExpanded ? 'rotate(90deg)' : '' }">▸</span>
          ⚙️ 调仓操作
        </h2>
        <div v-show="opsExpanded">
          <!-- Conversion -->
          <h3 class="t-caption" style="margin-bottom:var(--s-sm)">转换</h3>
          <div class="card" style="padding:var(--s-lg);margin-bottom:var(--s-md)">
            <div style="display:flex;align-items:flex-end;gap:var(--s-md);flex-wrap:wrap">
              <div style="flex:1;min-width:180px">
                <label class="t-caption" style="display:block;margin-bottom:4px">转出基金</label>
                <el-select v-model="convFrom" placeholder="选择转出基金" size="large" style="width:100%">
                  <el-option v-for="h in store.summary.holdings" :key="h.fund_code"
                    :label="`${h.fund_name || h.fund_code}`" :value="h.fund_code" />
                </el-select>
              </div>
              <span style="font-size:20px;padding-bottom:8px">→</span>
              <div style="width:140px">
                <label class="t-caption" style="display:block;margin-bottom:4px">转入基金代码</label>
                <el-input v-model="convTo" placeholder="6位代码" maxlength="6" size="large" />
              </div>
              <div style="width:140px">
                <label class="t-caption" style="display:block;margin-bottom:4px">转换金额 (¥)</label>
                <el-input-number v-model="convAmount" :min="0" :step="1000" size="large" style="width:100%" />
              </div>
              <div style="width:160px">
                <label class="t-caption" style="display:block;margin-bottom:4px">日期</label>
                <el-date-picker v-model="convDate" type="date" size="large" style="width:100%" />
              </div>
              <div>
                <label class="t-caption" style="display:block;margin-bottom:4px">时间</label>
                <el-radio-group v-model="convBefore3pm" size="large">
                  <el-radio-button :value="true">三点前</el-radio-button>
                  <el-radio-button :value="false">三点后</el-radio-button>
                </el-radio-group>
              </div>
              <button class="btn btn-primary" @click="doConvert" :disabled="!convFrom || !convTo || !convAmount">确认转换</button>
            </div>
          </div>

          <!-- Adjustment -->
          <h3 class="t-caption" style="margin-bottom:var(--s-sm);margin-top:var(--s-lg)">加减仓</h3>
          <div class="card" style="padding:var(--s-lg);margin-bottom:var(--s-md)">
            <div style="display:flex;align-items:flex-end;gap:var(--s-md);flex-wrap:wrap">
              <div style="flex:1;min-width:200px">
                <label class="t-caption" style="display:block;margin-bottom:4px">选择基金</label>
                <el-select v-model="adjFund" placeholder="选择要操作的基金" size="large" style="width:100%" @change="onAdjFundChange">
                  <el-option v-for="h in store.summary.holdings" :key="h.fund_code"
                    :label="`${h.fund_name || h.fund_code} (持有 ¥${Number(h.buy_amount).toLocaleString()})`"
                    :value="h.fund_code" />
                </el-select>
              </div>
              <div style="width:140px">
                <label class="t-caption" style="display:block;margin-bottom:4px">金额 (¥)</label>
                <el-input-number v-model="adjAmount" :min="0" :step="1000" size="large" style="width:100%" placeholder="金额" />
              </div>
              <div style="width:160px">
                <label class="t-caption" style="display:block;margin-bottom:4px">日期</label>
                <el-date-picker v-model="adjDate" type="date" size="large" style="width:100%" />
              </div>
              <div>
                <label class="t-caption" style="display:block;margin-bottom:4px">时间</label>
                <el-radio-group v-model="adjBefore3pm" size="large">
                  <el-radio-button :value="true">三点前</el-radio-button>
                  <el-radio-button :value="false">三点后</el-radio-button>
                </el-radio-group>
              </div>
              <div style="display:flex;gap:8px">
                <button class="btn btn-primary" @click="doAdjust('add')" :disabled="!adjFund || !adjAmount">加仓</button>
                <button class="btn btn-ghost" @click="doAdjust('reduce')" :disabled="!adjFund || !adjAmount">减仓</button>
              </div>
            </div>
          </div>
        </div><!-- /v-show=opsExpanded -->
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useHoldingsStore } from '@/stores/holdings'
import { streamMultiAgentAnalysis } from '@/api/news'
import { getProfile, updateProfile } from '@/api/profile'
import type { PortfolioAnalysisResult, UserProfile } from '@/types'
import api from '@/api'

// ── ECharts ──
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { PieChart, BarChart, RadarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
use([CanvasRenderer, PieChart, BarChart, RadarChart, GridComponent, TooltipComponent])

const router = useRouter()
const store = useHoldingsStore()

// ── Derived metrics ──
const profitCount = computed(() =>
  store.summary?.holdings?.filter((h: any) => (h.profit_loss_pct ?? 0) >= 0).length ?? 0
)
const lossCount = computed(() =>
  store.summary?.holdings?.filter((h: any) => (h.profit_loss_pct ?? 0) < 0).length ?? 0
)
const todayChangePct = computed(() => {
  const total = store.summary?.total_assets ?? 0
  if (!total) return null
  return (store.todayPL / total) * 100
})

// ── Asset allocation ring chart ──
const allocationOption = computed(() => {
  const holdings = store.summary?.holdings ?? []
  // Group by fund_type equivalent: use fund_name prefix or just classify by name keywords
  const typeMap: Record<string, number> = {}
  const colors: Record<string, string> = {
    '科技': '#0066cc', '新能源': '#34c759', '医药': '#ff3b30',
    '消费': '#ff9f0a', '金融': '#af52de', '混合': '#5ac8fa',
    '债券': '#ffd60a', '指数': '#8e8e93', '其他': '#c0c0c0',
  }
  for (const h of holdings) {
    let cat = '其他'
    const name = (h.fund_name || '') as string
    if (/科技|半导体|芯片|AI|信息|创新|成长/.test(name)) cat = '科技'
    else if (/新能源|光伏|锂电|电池|汽车|低碳/.test(name)) cat = '新能源'
    else if (/医药|医疗|健康|生物|创新药/.test(name)) cat = '医药'
    else if (/消费|食品|白酒|饮料|家电/.test(name)) cat = '消费'
    else if (/金融|银行|证券|保险|券商/.test(name)) cat = '金融'
    else if (/债券|债|纯债|信用债/.test(name)) cat = '债券'
    else if (/指数|ETF|联接/.test(name)) cat = '指数'
    else if (/混合|灵活|平衡/.test(name)) cat = '混合'
    typeMap[cat] = (typeMap[cat] || 0) + (h.current_value ?? 0)
  }
  const data = Object.entries(typeMap)
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => ({ name: k, value: Math.round(v), itemStyle: { color: colors[k] || colors['其他'] } }))

  return {
    tooltip: { trigger: 'item' as const, formatter: '{b}: ¥{c} ({d}%)' },
    series: [{
      type: 'pie', radius: ['55%', '80%'], center: ['50%', '50%'],
      data, label: { show: false },
      emphasis: { label: { show: true, fontSize: 13, fontWeight: 'bold' } },
    }],
  }
})

// ── Position weight bar chart ──
const weightBarOption = computed(() => {
  const holdings = (store.summary?.holdings ?? []).map((h: any) => ({
    name: (h.fund_name || h.fund_code) as string,
    value: h.current_value ?? 0,
    pct: h.profit_loss_pct ?? 0,
  })).sort((a, b) => b.value - a.value)

  return {
    tooltip: { trigger: 'axis' as const, formatter: (p: any) => {
      const d = p[0]; return `${d.name}<br/>市值: ¥${d.value.toLocaleString()}<br/>盈亏: ${(holdings.find(h => h.name === d.name)?.pct ?? 0).toFixed(2)}%`
    }},
    grid: { left: 8, right: 16, top: 4, bottom: 4, containLabel: true },
    xAxis: { type: 'value' as const, show: false },
    yAxis: { type: 'category' as const, data: holdings.map(h => h.name).reverse(), axisLabel: { fontSize: 11, width: 80, overflow: 'truncate' } },
    series: [{
      type: 'bar', data: holdings.map(h => ({
        value: h.value,
        itemStyle: { color: h.pct >= 0 ? '#34c759' : '#ff3b30', borderRadius: [0, 4, 4, 0] },
      })).reverse(),
      barMaxWidth: 18,
    }],
  }
})

// ── Table helpers ──
const totalAssets = computed(() => store.summary?.total_assets ?? 1)
function weightPct(row: any) {
  if (!totalAssets.value) return 0
  return Math.round(((row.current_value ?? 0) / totalAssets.value) * 100)
}
function tableRowClass({ row }: { row: any }) {
  return (row.profit_loss_pct ?? 0) >= 0 ? 'row-profit' : 'row-loss'
}

// ── Health Score ──
const healthData = ref<any>(null)
async function loadHealth() {
  try { const r = await api.get('/holdings/health'); healthData.value = r.data.data } catch {}
}
function healthColor(s: number) {
  if (s >= 80) return 'up'; if (s >= 65) return 'up'; if (s >= 50) return ''; return 'down'
}
function healthBg(s: number) {
  if (s >= 80) return '#34c759'; if (s >= 65) return '#5ac8fa'; if (s >= 50) return '#ff9f0a'; return '#ff3b30'
}
const healthRadarOption = computed(() => {
  if (!healthData.value?.dimensions) return {}
  const dims = healthData.value.dimensions as Record<string, any>
  const keys = Object.keys(dims)
  return {
    tooltip: {},
    radar: {
      indicator: keys.map(k => ({ name: dims[k].label, max: 100 })),
      center: ['50%', '50%'], radius: '65%',
    },
    series: [{
      type: 'radar',
      data: [{ value: keys.map(k => dims[k].score), name: '健康度', areaStyle: { color: 'rgba(0,102,204,0.15)' } }],
    }],
  }
})

// ── Penetration Analysis ──
const penData = ref<any>(null)
const penLoading = ref(false)
async function loadPenetration() {
  penLoading.value = true
  try {
    const r = await api.get('/holdings/analysis')
    penData.value = r.data.data
  } catch {} finally { penLoading.value = false }
}
const penSectorOption = computed(() => {
  if (!penData.value?.sectors) return null
  const data = penData.value.sectors as any[]
  const colors: Record<string, string> = {
    '半导体': '#0066cc', 'AI/人工智能': '#5ac8fa', '光通信': '#2997ff', 'PCB/半导体': '#0071e3',
    '新能源': '#34c759', '光伏': '#30d158', '电力设备': '#34c759', '汽车': '#ff9f0a',
    '消费': '#ff6b35', '白酒': '#ff3b30', '家电': '#ff9f0a',
    '医药': '#af52de', '金融': '#5ac8fa', '银行': '#0066cc', '保险': '#0071e3',
    '有色金属': '#ffd60a', '煤炭': '#8e8e93', '石油': '#48484a',
    '农林牧渔': '#34c759', '地产': '#8e8e93', '建材': '#aeaeb2',
    '电力': '#34c759', '安防': '#5ac8fa', '券商': '#0066cc', '自动化': '#ff9f0a',
  }
  return {
    tooltip: { trigger: 'item' as const, formatter: '{b}: {c}%' },
    series: [{
      type: 'pie', radius: ['45%', '72%'], center: ['50%', '50%'],
      data: data.map((s: any) => ({
        name: s.sector, value: s.pct,
        itemStyle: { color: colors[s.sector] || '#c0c0c0' },
      })),
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 12 } },
    }],
  }
})

const calData = ref<{ funds: any[]; total: any[] } | null>(null)
async function loadCalendar() {
  try {
    const r = await api.get('/holdings/calendar')
    calData.value = r.data.data
  } catch {}
}
const FUND_COLORS = ['#0066cc', '#34c759', '#ff9f0a', '#af52de', '#ff3b30', '#5ac8fa']
const calendarOption = computed(() => {
  if (!calData.value?.funds?.length) return {}
  const funds = calData.value.funds as any[]
  const dates = funds[0]?.daily?.map((d: any) => d.date.slice(5)) ?? []
  const series = funds.map((f: any, i: number) => ({
    name: f.name.length > 10 ? f.name.slice(0, 10) + '...' : f.name,
    type: 'line' as const,
    stack: 'total',
    data: f.daily?.map((d: any) => d.value) ?? [],
    smooth: true, symbol: 'none',
    lineStyle: { width: 1 },
    areaStyle: { opacity: 0.5 },
    itemStyle: { color: FUND_COLORS[i % FUND_COLORS.length] },
    emphasis: { focus: 'series' as const },
  }))
  return {
    tooltip: {
      trigger: 'axis' as const,
      formatter: (params: any) => {
        if (!Array.isArray(params)) return ''
        const total = params.reduce((s: number, p: any) => s + (p.data ?? 0), 0)
        return params.map((p: any) =>
          `${p.marker} ${p.seriesName}: ¥${(p.data ?? 0).toLocaleString()}`
        ).join('<br/>') + `<br/><b>合计: ¥${total.toLocaleString()}</b>`
      },
    },
    legend: { bottom: 0, textStyle: { fontSize: 10 } },
    grid: { left: '3%', right: '3%', top: 8, bottom: 35, containLabel: true },
    xAxis: { type: 'category' as const, data: dates, axisLabel: { fontSize: 9, interval: 8 } },
    yAxis: { type: 'value' as const, axisLabel: { fontSize: 10, formatter: (v: number) => '¥' + (v / 10000).toFixed(1) + '万' } },
    series,
  }
})
// ── DCA Plans ──
const dcaExpanded = ref(true)
const dcaPlans = ref<any[]>([])
const showDcaDialog = ref(false)
const dcaForm = ref({ fund_code: '', amount: 1000, frequency: 'monthly', next_date: new Date() })
async function loadDcaPlans() {
  try { const r = await api.get('/dca'); dcaPlans.value = r.data.data } catch {}
}
function freqLabel(f: string) { return { daily: '每日', weekly: '每周', monthly: '每月' }[f] || f }
let dcaFundName = ''
async function searchFundsForDca(query: string, cb: (results: any[]) => void) {
  if (!query || query.trim().length < 2) { cb([]); return }
  try { const r = await api.get('/funds', { params: { search: query, page_size: 8 } }); cb(r.data.data.items || []) } catch { cb([]) }
}
function onDcaFundSelect(item: any) {
  dcaForm.value.fund_code = item.code
  dcaFundName = item.name
}
async function createPlan() {
  try {
    const h = store.summary?.holdings?.find((x: any) => x.fund_code === dcaForm.value.fund_code)
    await api.post('/dca', {
      fund_code: dcaForm.value.fund_code,
      fund_name: h?.fund_name || dcaFundName || dcaForm.value.fund_code,
      amount_per_period: dcaForm.value.amount,
      frequency: dcaForm.value.frequency,
      next_date: dcaForm.value.next_date instanceof Date ? dcaForm.value.next_date.toISOString().slice(0, 10) : dcaForm.value.next_date,
    })
    ElMessage.success('定投计划已创建')
    showDcaDialog.value = false
    dcaForm.value = { fund_code: '', amount: 1000, frequency: 'monthly', next_date: new Date() }
    loadDcaPlans()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '创建失败') }
}
async function executePlan(p: any) {
  try {
    const r = await api.post(`/dca/${p.id}/execute`)
    ElMessage.success(`定投执行: ${r.data.message}`)
    store.fetchSummary()
    loadDcaPlans()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '执行失败') }
}
async function deletePlan(p: any) {
  try { await api.delete(`/dca/${p.id}`); ElMessage.success('已删除'); loadDcaPlans() }
  catch { ElMessage.error('删除失败') }
}

let refreshTimer: any = null
onMounted(() => {
  store.fetchSummary(); loadCalendar(); loadDcaPlans(); loadPenetration(); loadHealth()
  // Auto-refresh holdings every 60 seconds for real-time P&L
  refreshTimer = setInterval(() => { store.fetchSummary(); loadCalendar() }, 60000)
})
onUnmounted(() => { if (refreshTimer) clearInterval(refreshTimer) })
const aiExpanded = ref(true)
const opsExpanded = ref(true)
const aiAnalyzing = ref(false)
const aiSteps = ref<Array<{step:string;label:string;status:string;message:string}>>([
  { step: 'fetch', label: '获取持仓', status: 'waiting', message: '' },
  { step: 'quant', label: '量化计算', status: 'waiting', message: '' },
  { step: 'read', label: '构建分析', status: 'waiting', message: '' },
  { step: 'analyze', label: 'AI 深度分析', status: 'waiting', message: '' },
  { step: 'done_step', label: '保存结果', status: 'waiting', message: '' },
])
const aiTokens = ref<string[]>([])
const aiError = ref('')
const aiResult = ref<PortfolioAnalysisResult | null>(null)

async function triggerAIAnalysis() {
  if (aiAnalyzing.value) return
  aiAnalyzing.value = true
  aiError.value = ''
  aiTokens.value = []
  aiResult.value = null
  aiSteps.value = [
    { step: 'fetch', label: '获取持仓', status: 'waiting', message: '' },
    { step: 'quant', label: '量化计算', status: 'waiting', message: '' },
    { step: 'read', label: '构建分析', status: 'waiting', message: '' },
    { step: 'analyze', label: 'AI 深度分析', status: 'waiting', message: '' },
    { step: 'done_step', label: '保存结果', status: 'waiting', message: '' },
  ]

  try {
    await streamMultiAgentAnalysis(
      { article_ids: [] },
      {
        onStep(step: string, status: string, _label: string, message: string) {
          const s = aiSteps.value.find(s => s.step === step)
          if (s) { s.status = status; if (message) s.message = message }
        },
        onAgent(agent: string, status: string, summary: string) {
          aiTokens.value.push(`\n[${agent}] ${summary}\n`)
          // Update step indicators based on agent progress
          const agentStepMap: Record<string, string> = { research: 'quant', quant: 'quant', advisor: 'analyze', critic: 'done_step' }
          const stepName = agentStepMap[agent]
          if (stepName) {
            const s = aiSteps.value.find(s => s.step === stepName)
            if (s) { s.status = status === 'done' ? 'done' : 'active'; s.message = summary.slice(0, 60) }
          }
        },
        onDone(result: any) {
          aiResult.value = result.result || result
          aiAnalyzing.value = false
          ElMessage.success('Multi-Agent 分析完成')
        },
        onError(msg: string) {
          aiError.value = msg
          setTimeout(() => { aiAnalyzing.value = false }, 3000)
        },
      }
    )
  } catch (e: any) {
    aiError.value = e.message || '分析失败'
    setTimeout(() => { aiAnalyzing.value = false }, 3000)
  }
}

// ── Preferences ──
import { parseProfile } from '@/api/profile'
const showPrefs = ref(false)
const prefText = ref('')
const parseLoading = ref(false)
const parseDone = ref(false)
const parseNote = ref('')
const prefForm = ref<UserProfile>({
  risk_tolerance: 'moderate',
  investment_style: 'balanced',
  preferred_sectors: [],
  max_single_position_pct: 30,
  investment_horizon: 'medium',
})
const allSectors = ['科技', '新能源', '医药', '消费', '金融', '红利', '军工', '周期', '债券']

const prefTemplates = [
  { label: '激进科技', text: '我偏好高成长的科技和新能源板块，能接受20-30%的回撤，长期投资追求高收益，不太在意短期波动' },
  { label: '稳健红利', text: '我喜欢红利和价值类基金，注重稳定分红和低波动，风险偏好保守，希望资产稳健增值' },
  { label: '均衡长期', text: '我偏好均衡配置，科技和消费各配一些，能接受适度波动，投资期限3年以上，希望跑赢通胀' },
  { label: '医药消费', text: '我偏好医药和消费板块，相信长期价值，风险偏好稳健偏成长，能接受15%左右的回撤' },
]

function toggleSector(s: string) {
  const arr = prefForm.value.preferred_sectors
  const i = arr.indexOf(s)
  if (i >= 0) arr.splice(i, 1)
  else arr.push(s)
}
async function openPrefs() {
  // Load existing profile
  try {
    const r = await getProfile()
    if (r.data.data) {
      prefForm.value = { ...prefForm.value, ...r.data.data } as UserProfile
    }
  } catch {}
  parseDone.value = false
  parseNote.value = ''
  prefText.value = ''
  showPrefs.value = true
}
async function doParsePrefs() {
  if (!prefText.value.trim()) return
  parseLoading.value = true
  parseNote.value = ''
  try {
    const r = await parseProfile(prefText.value.trim())
    const d = r.data.data
    prefForm.value.risk_tolerance = d.risk_tolerance
    prefForm.value.investment_style = d.investment_style
    prefForm.value.preferred_sectors = d.preferred_sectors
    prefForm.value.max_single_position_pct = d.max_single_position_pct
    prefForm.value.investment_horizon = d.investment_horizon
    parseNote.value = d.confidence_note || ''
    parseDone.value = true
    ElMessage.success('AI 解析完成，请审查后保存')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || 'AI 解析失败，请重试')
  } finally { parseLoading.value = false }
}
async function savePrefs() {
  try {
    await updateProfile(prefForm.value)
    ElMessage.success('投资偏好已保存，下次 AI 分析时将自动应用')
    showPrefs.value = false
  } catch (e: any) { ElMessage.error('保存失败') }
}

function recBadgeClass(rec: string) {
  if (rec === '加仓') return 'badge-up'
  if (rec === '减仓') return 'badge-down'
  return 'badge-hold'
}
function sentimentEmoji(s: string) {
  if (s === 'bullish') return '📈'
  if (s === 'bearish') return '📉'
  return '➖'
}
function fmtPct(v: number | null | undefined) {
  if (v == null) return '--'
  return (v >= 0 ? '+' : '') + v.toFixed(2) + '%'
}
function fmtAmount(v: number) {
  return '¥' + Math.abs(v).toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

// Conversion form
const convFrom = ref('')
const convTo = ref('')
const convAmount = ref(0)
const convDate = ref(new Date())
const convBefore3pm = ref(true)

async function doConvert() {
  if (!convFrom.value || !convTo.value || convTo.value.length !== 6) { ElMessage.warning('请完善转换信息'); return }
  if (!convAmount.value) { ElMessage.warning('请输入转换金额'); return }
  try {
    await api.post('/holdings/convert', {
      from_code: convFrom.value, to_code: convTo.value,
      amount: convAmount.value, date: fmtDate(convDate.value), before_3pm: convBefore3pm.value,
    })
    ElMessage.success('转换成功')
    convFrom.value = ''; convTo.value = ''; convAmount.value = 0
    store.fetchSummary()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '转换失败') }
}

// Adjustment form
const adjFund = ref('')
const adjAmount = ref(0)
const adjDate = ref(new Date())
const adjBefore3pm = ref(true)

function onAdjFundChange(code: string) {
  const h = store.summary?.holdings?.find((x: any) => x.fund_code === code)
  if (h) adjAmount.value = 0  // reset amount
}

function fmtDate(d: any) { return d ? new Date(d).toISOString().slice(0, 10) : '' }

async function doAdjust(type: 'add' | 'reduce') {
  if (!adjFund.value) { ElMessage.warning('请选择基金'); return }
  if (!adjAmount.value) { ElMessage.warning('请输入金额'); return }
  const amount = type === 'add' ? adjAmount.value : -adjAmount.value
  try {
    await api.post('/holdings/adjust', [{
      fund_code: adjFund.value,
      amount_change: amount,
      date: fmtDate(adjDate.value),
      before_3pm: adjBefore3pm.value,
    }])
    ElMessage.success(type === 'add' ? '加仓成功' : '减仓成功')
    adjFund.value = ''; adjAmount.value = 0
    store.fetchSummary()  // refresh
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '操作失败')
  }
}

function handleRowClick(row: any) { router.push(`/fund/${row.fund_code}`) }
</script>

<style scoped>
/* ── AI Analysis ── */
.step-row { display:flex;align-items:center;gap:10px;padding:6px 0;border-bottom:1px solid var(--divider) }
.step-row:last-child { border-bottom:none }
.step-row:not(.done):not(.active) { opacity:0.4 }
.step-row.active .step-label { color:var(--blue);font-weight:600 }
.step-icon { font-size:16px;width:24px;text-align:center }
.step-label { font-size:13px;font-weight:500;flex:1 }
.step-msg { font-size:11px;color:var(--ink-faint) }

/* ── Recommendation badges ── */
.badge {
  display:inline-block;padding:2px 10px;border-radius:12px;
  font-weight:700;font-size:12px;line-height:1.6;
}
.badge-up { background:#e6f9ed;color:var(--up) }
.badge-down { background:#fde8ec;color:var(--down) }
.badge-hold { background:#f0f0f0;color:var(--ink-faint) }

.chip-danger { background:#fde8ec;color:var(--down);border-color:var(--down) }
.chip-safe { background:#e6f9ed;color:var(--up);border-color:var(--up) }

/* ── Spinner ── */
.spinner {
  display:inline-block;border:3px solid rgba(255,255,255,0.3);
  border-top-color:#fff;border-radius:50%;
  animation:spin 0.6s linear infinite;vertical-align:middle;
}
@keyframes spin { to { transform:rotate(360deg) } }

/* ── Grid responsive ── */
@media (max-width:768px) { .grid-2 { grid-template-columns:1fr } }
</style>
