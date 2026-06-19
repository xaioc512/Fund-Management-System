import api from './index'
import type { APIResponse, PaginatedData, NewsArticle, AgentAnalysis } from '@/types'

export const getNews = (params?: Record<string, any>) =>
  api.get<APIResponse<PaginatedData<NewsArticle>>>('/news', { params })

export const getSectors = () =>
  api.get<APIResponse<{ id: string; name: string; keywords: string[] }[]>>('/news/sectors')

export const runAnalysis = (data: { article_ids: string[]; fund_code: string }) =>
  api.post<APIResponse<AgentAnalysis>>('/agent/analyze', data)

export const getAnalysisHistory = (params?: Record<string, any>) =>
  api.get<APIResponse<PaginatedData<AgentAnalysis>>>('/agent/history', { params })
