import api from './index'
import type { APIResponse, PriceAlert, AlertTriggered } from '@/types'

export const getAlerts = () =>
  api.get<APIResponse<PriceAlert[]>>('/alerts')

export const createAlert = (data: { fund_code: string; fund_name?: string; threshold_pct?: number }) =>
  api.post<APIResponse<PriceAlert>>('/alerts', data)

export const updateAlert = (id: string, data: { threshold_pct?: number; enabled?: boolean }) =>
  api.put<APIResponse<PriceAlert>>(`/alerts/${id}`, data)

export const deleteAlert = (id: string) =>
  api.delete<APIResponse<null>>(`/alerts/${id}`)

export const checkAlerts = () =>
  api.post<APIResponse<{ triggered: AlertTriggered[]; checked: number }>>('/alerts/check')
