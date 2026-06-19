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
}

export interface NavHistory {
  date: string
  nav: number
  growth_rate?: number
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

export interface AgentAnalysis {
  id: string
  article_ids: string[]
  fund_code: string
  sentiment: 'bullish' | 'bearish' | 'neutral'
  sentiment_score: number
  volatility_estimate: string
  reasoning: string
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
