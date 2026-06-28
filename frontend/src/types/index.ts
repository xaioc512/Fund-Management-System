export interface Fund {
  id: string
  code: string
  name: string
  fund_type: '公募' | 'ETF'
  company?: string
  nav_current: number
  nav_estimate?: number
}

export interface FundDetail extends Fund {
  nav_history: NavHistory[]
  period_returns?: Record<string, number>
  top_stocks?: TopStock[]
  stock_ratio_history?: StockRatioPoint[]
  rank_info?: RankInfo
  fund_manager?: FundManager
  asset_allocation?: Record<string, number>
}

export interface NavHistory {
  date: string
  nav: number
  growth_rate?: number
}

export interface TopStock {
  code: string
  name: string
  ratio_pct: number
}

export interface StockRatioPoint {
  date: string
  ratio: number
}

export interface RankInfo {
  rank: number
  total: number
  percentile: number
}

export interface FundManager {
  name: string
  star: number
  work_time: string
  fund_size: string
}

export interface Holding {
  id: string
  fund_code: string
  fund_name?: string
  buy_amount: number
  buy_cost: number
  buy_date: string
  current_shares: number
  current_value?: number
  profit_loss?: number
  profit_loss_pct?: number
  today_change_pct?: number
}

export interface HoldingSummary {
  total_assets: number
  total_cost: number
  total_pl: number
  total_pl_pct: number
  today_pl: number
  holding_count: number
  holdings: Holding[]
}

export interface NewsArticle {
  id: string
  title: string
  content: string
  source?: string
  source_url?: string
  published_at?: string
  sectors: string[]
  matched_funds: string[]
}

export interface FundImpact {
  fund_type: string
  match_keywords: string[]
  sentiment: 'bullish' | 'bearish' | 'neutral'
  score: number
  volatility: string
  reasoning: string
  matched_funds?: Array<{ code: string; name: string; fund_type: string; nav_current: number }>
}

export interface AgentAnalysis {
  id: string
  article_ids: string[]
  fund_code: string
  sentiment: 'bullish' | 'bearish' | 'neutral'
  sentiment_score: number
  volatility_estimate: string
  reasoning: string
  raw_response?: {
    text: string
    parsed: {
      summary: string
      affected_sectors: string[]
      sentiment: string
      fund_impacts: FundImpact[]
      overall_reasoning: string
    }
  }
  article_titles?: string[]
  created_at?: string
}

export interface APIResponse<T = any> {
  code: number
  data: T
  message: string
}

export interface PaginatedData<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface SSEAnalysisEvent {
  type: 'step' | 'token' | 'done' | 'error'
  step?: string
  status?: string
  label?: string
  message?: string
  text?: string
  data?: any
}

// ── Portfolio Analysis ──

export interface QuantSignals {
  trend_5d_pct: number | null
  trend_20d_pct: number | null
  annual_volatility_pct: number | null
  return_1m: number | null
  return_3m: number | null
  return_1y: number | null
  rank_percentile: number | null
  manager_star: number | null
}

export interface FundAnalysis {
  fund_code: string
  fund_name: string
  sentiment: 'bullish' | 'bearish' | 'neutral'
  score: number
  recommendation: string       // "加仓" | "减仓" | "持有"
  suggested_action_ratio: number
  risk_level: string           // "低" | "中" | "高"
  reasoning: string
  key_signals: string
  current_value?: number
  profit_loss_pct?: number
  position_weight_pct?: number
  today_change_pct?: number
  quant_signals?: QuantSignals
  suggested_amount?: number
}

// ── Price Alerts ──

export interface PriceAlert {
  id: string
  fund_code: string
  fund_name: string
  threshold_pct: number
  enabled: boolean
  last_triggered_at?: string
  created_at?: string
}

export interface AlertTriggered {
  alert_id: string
  fund_code: string
  fund_name: string
  threshold_pct: number
  current_change_pct: number
  nav_estimate: number
  direction: 'up' | 'down'
}

export interface UserProfile {
  id?: string
  risk_tolerance: 'conservative' | 'moderate' | 'aggressive'
  investment_style: 'growth' | 'value' | 'dividend' | 'balanced'
  preferred_sectors: string[]
  max_single_position_pct: number
  investment_horizon: 'short' | 'medium' | 'long'
  updated_at?: string
}

export interface PortfolioAnalysisResult {
  id: string
  portfolio_summary: string
  overall_sentiment: 'bullish' | 'bearish' | 'neutral'
  fund_analyses: FundAnalysis[]
  portfolio_risk: string
  concentration_warning: string
  overall_strategy: string
  portfolio_data: {
    total_assets: number
    total_pl_pct: number
    holding_count: number
  }
  created_at?: string
}
