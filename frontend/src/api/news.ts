import api from './index'
import type { APIResponse, PaginatedData, NewsArticle, AgentAnalysis, SSEAnalysisEvent } from '@/types'

export const getNews = (params?: Record<string, any>) =>
  api.get<APIResponse<PaginatedData<NewsArticle>>>('/news', { params })

export const getSectors = () =>
  api.get<APIResponse<{ id: string; name: string; keywords: string[] }[]>>('/news/sectors')

export const runAnalysis = (data: { article_ids: string[]; fund_code: string }) =>
  api.post<APIResponse<AgentAnalysis>>('/agent/analyze', data)

export const getAnalysisHistory = (params?: Record<string, any>) =>
  api.get<APIResponse<PaginatedData<AgentAnalysis>>>('/agent/history', { params })

/** Consume POST /api/agent/analyze-stream via fetch + ReadableStream. */
export async function streamAnalysis(
  data: { article_ids: string[] },
  handlers: {
    onStep?: (step: string, status: string, label: string, message: string) => void
    onToken?: (text: string) => void
    onDone?: (result: any) => void
    onError?: (message: string) => void
  }
): Promise<void> {
  const resp = await fetch('/api/agent/analyze-stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!resp.ok) {
    handlers.onError?.(`HTTP ${resp.status}`)
    return
  }
  const reader = resp.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''
    for (const block of blocks) {
      if (!block.trim()) continue
      for (const line of block.split('\n')) {
        if (!line.startsWith('data: ')) continue
        try {
          const evt: SSEAnalysisEvent = JSON.parse(line.slice(6))
          if (evt.type === 'step') handlers.onStep?.(evt.step!, evt.status!, evt.label!, evt.message || '')
          else if (evt.type === 'token') handlers.onToken?.(evt.text || '')
          else if (evt.type === 'done') handlers.onDone?.(evt.data)
          else if (evt.type === 'error') handlers.onError?.(evt.message || 'Unknown error')
        } catch { /* skip malformed */ }
      }
    }
  }
  // Flush remaining
  if (buffer.trim()) {
    for (const line of buffer.split('\n')) {
      if (!line.startsWith('data: ')) continue
      try {
        const evt: SSEAnalysisEvent = JSON.parse(line.slice(6))
        if (evt.type === 'done') handlers.onDone?.(evt.data)
        else if (evt.type === 'error') handlers.onError?.(evt.message || 'Unknown error')
      } catch { /* skip */ }
    }
  }
}

/** Consume POST /api/agent/analyze-multi-agent via fetch + ReadableStream. */
export async function streamMultiAgentAnalysis(
  data: { article_ids?: string[] },
  handlers: {
    onStep?: (step: string, status: string, label: string, message: string) => void
    onAgent?: (agent: string, status: string, summary: string) => void
    onDone?: (result: any) => void
    onError?: (message: string) => void
  }
): Promise<void> {
  const resp = await fetch('/api/agent/analyze-multi-agent', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!resp.ok) { handlers.onError?.(`HTTP ${resp.status}`); return }
  const reader = resp.body!.getReader(); const decoder = new TextDecoder(); let buf = ''
  while (true) {
    const { done, value } = await reader.read(); if (done) break
    buf += decoder.decode(value, { stream: true })
    for (const block of buf.split('\n\n')) {
      if (!block.trim()) continue
      for (const line of block.split('\n')) {
        if (!line.startsWith('data: ')) continue
        try {
          const evt = JSON.parse(line.slice(6))
          if (evt.type === 'step') handlers.onStep?.(evt.step!, evt.status!, evt.label!, evt.message || '')
          else if (evt.type === 'agent') handlers.onAgent?.(evt.agent!, evt.status!, evt.summary || '')
          else if (evt.type === 'done') handlers.onDone?.(evt.data)
          else if (evt.type === 'error') handlers.onError?.(evt.message || '')
        } catch {}
      }
    }
  }
}

/** Consume POST /api/agent/portfolio-analysis via fetch + ReadableStream. */
export async function streamPortfolioAnalysis(
  data: { article_ids?: string[] },
  handlers: {
    onStep?: (step: string, status: string, label: string, message: string) => void
    onToken?: (text: string) => void
    onDone?: (result: any) => void
    onError?: (message: string) => void
  }
): Promise<void> {
  const resp = await fetch('/api/agent/portfolio-analysis', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!resp.ok) {
    handlers.onError?.(`HTTP ${resp.status}`)
    return
  }
  const reader = resp.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''
    for (const block of blocks) {
      if (!block.trim()) continue
      for (const line of block.split('\n')) {
        if (!line.startsWith('data: ')) continue
        try {
          const evt: SSEAnalysisEvent = JSON.parse(line.slice(6))
          if (evt.type === 'step') handlers.onStep?.(evt.step!, evt.status!, evt.label!, evt.message || '')
          else if (evt.type === 'token') handlers.onToken?.(evt.text || '')
          else if (evt.type === 'done') handlers.onDone?.(evt.data)
          else if (evt.type === 'error') handlers.onError?.(evt.message || 'Unknown error')
        } catch { /* skip */ }
      }
    }
  }
  if (buffer.trim()) {
    for (const line of buffer.split('\n')) {
      if (!line.startsWith('data: ')) continue
      try {
        const evt: SSEAnalysisEvent = JSON.parse(line.slice(6))
        if (evt.type === 'done') handlers.onDone?.(evt.data)
        else if (evt.type === 'error') handlers.onError?.(evt.message || 'Unknown error')
      } catch { /* skip */ }
    }
  }
}
