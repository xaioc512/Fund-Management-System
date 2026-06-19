import api from './index'
import type { APIResponse, Holding, HoldingSummary } from '@/types'

export const getHoldings = () => api.get<APIResponse<Holding[]>>('/holdings')

export const getHoldingsSummary = () =>
  api.get<APIResponse<HoldingSummary>>('/holdings/summary')

export const createHolding = (data: any) =>
  api.post<APIResponse>('/holdings', data)

export const deleteHolding = (id: string) =>
  api.delete<APIResponse>(`/holdings/${id}`)
